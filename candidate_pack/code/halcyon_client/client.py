"""LoanClient: the tool layer our voice agent uses to talk to Halcyon.

This is the code running in production today (r2026.10.26). It has known problems.
See ../REQUIREMENTS.md for what it must do, and ../API.md for the APIs.
"""
from __future__ import annotations
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from .api_stub import TransportTimeout

IST = timezone(timedelta(hours=5, minutes=30))


class ApiError(Exception):
    def __init__(self, status, body=None):
        super().__init__(f"API error {status}: {body}")
        self.status = status
        self.body = body


class InvalidPromiseDate(ValueError):
    pass


class AlreadyPaid(Exception):
    pass


@dataclass
class LoanStatus:
    loan_id: str
    dpd: int
    overdue_amount: int
    emi_amount: int
    last_payment_at: datetime
    status_as_of: datetime
    fetched_at: datetime

    @property
    def age_minutes(self) -> float:
        """How old the status data is at the moment we fetched it."""
        return (self.fetched_at.replace(tzinfo=None) - self.status_as_of).total_seconds() / 60

    def is_stale(self, threshold_minutes: int = 60) -> bool:
        return self.age_minutes > threshold_minutes


@dataclass
class PaymentEvent:
    event_id: str
    loan_id: str
    amount: int
    status: str
    captured_at: datetime


def _parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", ""))


class LoanClient:
    def __init__(self, transport, clock=None, max_retries: int = 2, sleep=time.sleep):
        self.t = transport
        self.clock = clock or (lambda: datetime.now(IST))
        self.max_retries = max_retries
        self.sleep = sleep

    # ------------------------------------------------------------------
    def _request(self, method, path, params=None, json=None, headers=None):
        last = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.t.request(method, path, params=params, json=json, headers=headers)
                if resp.status == 200:
                    return resp.body
                last = ApiError(resp.status, resp.body)
            except Exception as e:  # noqa: BLE001
                last = e
        raise last

    # ------------------------------------------------------------------
    def get_loan_status(self, loan_id: str) -> LoanStatus:
        b = self._request("GET", f"/v1/loans/{loan_id}/status")
        return LoanStatus(loan_id=b["loan_id"], dpd=b["dpd"], overdue_amount=b["overdue_amount"],
                          emi_amount=b["emi_amount"], last_payment_at=_parse_ts(b["last_payment_at"]),
                          status_as_of=_parse_ts(b["status_as_of"]), fetched_at=self.clock())

    def record_promise_to_pay(self, loan_id: str, ptp_date: date, amount: int) -> dict:
        return self._request("POST", "/v1/ptp",
                             json={"loan_id": loan_id, "ptp_date": ptp_date.isoformat(), "amount": amount})

    def send_payment_link(self, loan_id: str, amount: int, channel: str = "sms") -> dict:
        return self._request("POST", "/v1/payment-links",
                             json={"loan_id": loan_id, "amount": amount, "channel": channel})

    def get_payment_events(self, loan_id: str, since: datetime) -> list[PaymentEvent]:
        """Captured payments for this loan from PayKaro's real-time events API, since `since`."""
        raise NotImplementedError("TODO: PayKaro /v2/payment-events, see API.md")

    def has_recent_payment(self, loan_id: str, hours: int = 48) -> bool:
        raise NotImplementedError
