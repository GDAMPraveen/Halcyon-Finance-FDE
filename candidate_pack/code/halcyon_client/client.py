"""LoanClient: the tool layer our voice agent uses to talk to Halcyon.

Fixed to satisfy ../REQUIREMENTS.md and ../API.md.
"""
from __future__ import annotations
import time
import uuid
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
        return (self.fetched_at - self.status_as_of).total_seconds() / 60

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
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _format_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class LoanClient:
    def __init__(self, transport, clock=None, max_retries: int = 2, sleep=time.sleep, max_ptp_days: int = 7):
        self.t = transport
        self.clock = clock or (lambda: datetime.now(IST))
        self.max_retries = max_retries
        self.sleep = sleep
        self.max_ptp_days = max_ptp_days

    # ------------------------------------------------------------------
    def _request(self, method, path, params=None, json=None, headers=None):
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.t.request(method, path, params=params, json=json, headers=headers)
            except TransportTimeout:
                if attempt < self.max_retries:
                    self.sleep(0.5 * (2 ** attempt))
                    continue
                raise

            if 200 <= resp.status < 300:
                return resp.body

            if resp.status == 429:
                if attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
                    try:
                        delay = float(retry_after) if retry_after is not None else 0.5 * (2 ** attempt)
                    except ValueError:
                        delay = 0.5 * (2 ** attempt)
                    self.sleep(delay)
                    continue
                raise ApiError(resp.status, resp.body)

            if 400 <= resp.status < 500:
                raise ApiError(resp.status, resp.body)

            if resp.status >= 500:
                if attempt < self.max_retries:
                    self.sleep(0.5 * (2 ** attempt))
                    continue
                raise ApiError(resp.status, resp.body)

            raise ApiError(resp.status, resp.body)

        raise RuntimeError("Unreachable")

    # ------------------------------------------------------------------
    def get_loan_status(self, loan_id: str) -> LoanStatus:
        b = self._request("GET", f"/v1/loans/{loan_id}/status")
        return LoanStatus(
            loan_id=b["loan_id"],
            dpd=b["dpd"],
            overdue_amount=b["overdue_amount"],
            emi_amount=b["emi_amount"],
            last_payment_at=_parse_ts(b["last_payment_at"]),
            status_as_of=_parse_ts(b["status_as_of"]),
            fetched_at=self.clock(),
        )

    def record_promise_to_pay(self, loan_id: str, ptp_date: date, amount: int) -> dict:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError(f"amount must be a positive integer, got {amount!r}")

        today = self.clock().astimezone(IST).date()
        max_date = today + timedelta(days=self.max_ptp_days)
        if ptp_date < today or ptp_date > max_date:
            raise InvalidPromiseDate(
                f"ptp_date {ptp_date.isoformat()} must be between {today.isoformat()} and {max_date.isoformat()} (IST)"
            )

        idem_key = str(uuid.uuid4())
        return self._request(
            "POST",
            "/v1/ptp",
            json={"loan_id": loan_id, "ptp_date": ptp_date.isoformat(), "amount": amount},
            headers={"Idempotency-Key": idem_key},
        )

    def send_payment_link(self, loan_id: str, amount: int, channel: str = "sms") -> dict:
        if self.has_recent_payment(loan_id, hours=24):
            raise AlreadyPaid(f"Loan {loan_id} already has a captured payment in the last 24 hours")
        return self._request(
            "POST",
            "/v1/payment-links",
            json={"loan_id": loan_id, "amount": amount, "channel": channel},
        )

    def get_payment_events(self, loan_id: str, since: datetime) -> list[PaymentEvent]:
        """Captured payments for this loan from PayKaro's real-time events API, since `since`."""
        since_str = _format_utc(since)
        events: list[PaymentEvent] = []
        cursor: str | None = None

        while True:
            params = {"loan_id": loan_id, "since": since_str}
            if cursor is not None:
                params["cursor"] = cursor
            b = self._request("GET", "/v2/payment-events", params=params)
            for item in b.get("data", []):
                if item.get("status") == "captured":
                    events.append(
                        PaymentEvent(
                            event_id=item["event_id"],
                            loan_id=item["loan_id"],
                            amount=item["amount"],
                            status=item["status"],
                            captured_at=_parse_ts(item["captured_at"]),
                        )
                    )
            cursor = b.get("next_cursor")
            if not cursor:
                break

        events.sort(key=lambda e: e.captured_at)
        return events

    def has_recent_payment(self, loan_id: str, hours: int = 48) -> bool:
        since = self.clock().astimezone(IST) - timedelta(hours=hours)
        return len(self.get_payment_events(loan_id, since=since)) > 0
