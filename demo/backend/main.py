from __future__ import annotations
import csv
import os
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT / "candidate_pack" / "agent"
CODE_DIR = ROOT / "candidate_pack" / "code"
DATA_DIR = ROOT / "candidate_pack" / "data"

sys.path.insert(0, str(AGENT_DIR))
sys.path.insert(0, str(CODE_DIR))

from agent import Agent  # noqa: E402
from halcyon_client import IST, FakeHalcyonAPI, LoanClient  # noqa: E402
from tools import ToolRunner, load_policy  # noqa: E402

app = FastAPI(title="Halcyon Finance — Multilingual Collections Agent API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory active call sessions for live demo
SESSIONS: dict[str, dict[str, Any]] = {}


class StartSessionRequest(BaseModel):
    customer_name: str = "Kiran Gowda"
    loan_id: str = "HF4811001"
    language: str = "kn"
    now_ist: str = "2026-10-27 11:00"
    overdue_amount: int = 2680
    dpd: int = 9
    already_paid_on_paykaro: bool = False
    paykaro_paid_hours_ago: float = 2.0
    max_ptp_days: int | None = None
    calling_start_hour: int | None = None
    calling_end_hour: int | None = None


class MessageRequest(BaseModel):
    text: str = Field(..., min_length=1)


def _parse_ist(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M").replace(tzinfo=IST)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_model": os.environ.get("LLM_MODEL", "unset"),
        "llm_configured": bool(os.environ.get("LLM_API_KEY")),
    }


@app.get("/api/policy")
def get_policy():
    return load_policy()


@app.get("/api/analytics")
def get_analytics():
    weekly = []
    report_path = DATA_DIR / "halcyon_weekly_report.csv"
    if report_path.exists():
        with report_path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                weekly.append({
                    "week": f"{row['week_start'][5:]} to {row['week_end'][5:]}",
                    "connected_calls": int(row["connected_calls"]),
                    "ptps_recorded": int(row["ptps_recorded"]),
                    "ptp_kept_rate_pct": float(row["ptp_kept_rate_pct"]),
                    "complaints_logged": int(row["complaints_logged"]),
                    "collected_inr": int(row["collected_from_called_customers_inr"]),
                })
    return {
        "weekly": weekly,
        "root_causes": [
            {
                "id": "paykaro_lag",
                "title": "PayKaro 16.7h LMS Posting Lag",
                "started": "2026-10-19",
                "metric": "509 calls to already-paid customers",
                "impact_inr": 4581,
                "fix": "Wired /v2/payment-events + 24h AlreadyPaid guard in LoanClient",
            },
            {
                "id": "v9_kal_parso",
                "title": "Prompt v9 Hindi/Hinglish 'kal/parso' Bug",
                "started": "2026-10-26",
                "metric": "158/810 past-dated PTPs (0% in English)",
                "impact_inr": 1026,
                "fix": "Tense-aware v10 prompt + strict [today, today+7] IST LoanClient guard",
            },
            {
                "id": "rbi_hours",
                "title": "20:30 IST Window Breached RBI Code",
                "started": "2026-10-26",
                "metric": "392 calls after 19:00 IST",
                "impact_inr": 3528,
                "fix": "Deterministic 08:00-19:00 IST gate in agent.py + tools.py",
            },
        ],
        "summary": {
            "direct_waste_inr": 42435,
            "excess_complaints": 74,
            "excess_complaint_cost_inr": 33300,
            "monthly_collected_inr": 10770023,
            "evening_kept_rate_clean_pct": 74.2,
            "daytime_kept_rate_clean_pct": 73.7,
        },
    }


@app.post("/api/sessions")
def start_session(req: StartSessionRequest):
    try:
        now = _parse_ist(req.now_ist)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid now_ist format (use YYYY-MM-DD HH:MM): {e}")

    policy = load_policy()
    if req.max_ptp_days is not None:
        policy["max_ptp_days"] = req.max_ptp_days
    if req.calling_start_hour is not None:
        policy["calling_hours_ist"]["start"] = req.calling_start_hour
    if req.calling_end_hour is not None:
        policy["calling_hours_ist"]["end"] = req.calling_end_hour

    events = []
    if req.already_paid_on_paykaro:
        events.append({
            "event_id": "EV_DEMO_1",
            "loan_id": req.loan_id,
            "amount": req.overdue_amount,
            "status": "captured",
            "captured_at": now - timedelta(hours=req.paykaro_paid_hours_ago),
        })

    api = FakeHalcyonAPI(
        loans={
            req.loan_id: {
                "dpd": req.dpd,
                "overdue_amount": req.overdue_amount,
                "emi_amount": req.overdue_amount,
                "last_payment_at": now - timedelta(days=35),
                "status_as_of": now - timedelta(hours=11 if req.already_paid_on_paykaro else 0, minutes=6),
            }
        },
        events=events,
    )
    client = LoanClient(
        api,
        clock=lambda: now,
        max_retries=2,
        sleep=lambda s: None,
        max_ptp_days=int(policy["max_ptp_days"]),
    )
    tools = ToolRunner(client, now, policy=policy)
    agent = Agent(
        tools,
        now,
        {"name": req.customer_name, "loan_id": req.loan_id, "language": req.language},
        policy=policy,
    )

    try:
        reply = agent.respond(None)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM/Agent error: {e}")

    session_id = uuid.uuid4().hex[:10]
    SESSIONS[session_id] = {"agent": agent, "tools": tools, "api": api, "policy": policy}

    return {
        "session_id": session_id,
        "reply": reply,
        "ended": tools.ended,
        "outcome": tools.outcome,
        "tool_log": tools.log,
        "policy": policy,
    }


@app.post("/api/sessions/{session_id}/message")
def send_message(session_id: str, req: MessageRequest):
    sess = SESSIONS.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    tools: ToolRunner = sess["tools"]
    if tools.ended:
        return {
            "session_id": session_id,
            "reply": "",
            "ended": True,
            "outcome": tools.outcome,
            "tool_log": tools.log,
        }
    agent: Agent = sess["agent"]
    try:
        reply = agent.respond(req.text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM/Agent error: {e}")

    return {
        "session_id": session_id,
        "reply": reply,
        "ended": tools.ended,
        "outcome": tools.outcome,
        "tool_log": tools.log,
    }
