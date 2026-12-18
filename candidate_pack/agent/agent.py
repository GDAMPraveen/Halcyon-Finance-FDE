"""Policy-driven multilingual collections voice agent (v10).

Architecture:
- Tenant Policy (policy.json / runtime override): calling hours, PTP window, active languages, copy.
- Deterministic Guardrails (code): enforces calling hours & schema enums regardless of LLM output.
- Conversation & Tense Reasoning (LLM + prompts/v10.md): dynamic multilingual dialogue.
"""
from __future__ import annotations
import json
from datetime import datetime, timedelta
from pathlib import Path

from llm import chat
from tools import TOOL_SCHEMAS, ToolRunner, load_policy

PROMPT_FILE = Path(__file__).parent / "prompts" / "v10.md"
MAX_TOOL_ROUNDS = 6


def _extract_tool_enum(tool_name: str, param_name: str) -> set[str]:
    for schema in TOOL_SCHEMAS:
        fn = schema.get("function", {})
        if fn.get("name") == tool_name:
            return set(fn.get("parameters", {}).get("properties", {}).get(param_name, {}).get("enum", []))
    return set()


class Agent:
    def __init__(self, tools: ToolRunner, now: datetime, customer: dict, policy: dict | None = None):
        self.tools = tools
        self.now = now
        self.customer = customer
        self.policy = policy or getattr(tools, "policy", None) or load_policy()
        self._valid_outcomes = _extract_tool_enum("end_call", "outcome")

        today = now.date()
        max_ptp_days = int(self.policy["max_ptp_days"])
        hours = self.policy["calling_hours_ist"]
        langs_md = "\n".join(f"- `{code}`: {desc}" for code, desc in self.policy["supported_languages"].items())
        calendar_table = "\n".join(
            f"- +{d} days: {(today + timedelta(days=d)).isoformat()} ({(today + timedelta(days=d)).strftime('%a %d %b')})"
            for d in range(max_ptp_days + 1)
        )
        system = PROMPT_FILE.read_text(encoding="utf-8").format(
            brand_name=self.policy["brand_name"],
            now_ist=now.strftime("%A %d %B %Y, %H:%M"),
            customer_name=customer["name"],
            loan_id=customer["loan_id"],
            language=customer["language"],
            today=today.isoformat(),
            tomorrow=(today + timedelta(days=1)).isoformat(),
            day_after=(today + timedelta(days=2)).isoformat(),
            max_ptp_days=max_ptp_days,
            max_ptp_date=(today + timedelta(days=max_ptp_days)).isoformat(),
            calendar_table=calendar_table,
            calling_start=f"{int(hours['start']):02d}",
            calling_end=f"{int(hours['end']):02d}",
            payment_lookback_hours=int(self.policy["payment_lookback_hours"]),
            supported_languages_list=langs_md,
        )

        system = PROMPT_FILE.read_text(encoding="utf-8").format(
            brand_name=self.policy["brand_name"],
            now_ist=now.strftime("%A %d %B %Y, %H:%M"),
            customer_name=customer["name"],
            loan_id=customer["loan_id"],
            language=customer["language"],
            today=today.isoformat(),
            tomorrow=(today + timedelta(days=1)).isoformat(),
            day_after=(today + timedelta(days=2)).isoformat(),
            max_ptp_days=max_ptp_days,
            max_ptp_date=(today + timedelta(days=max_ptp_days)).isoformat(),
            calling_start=f"{int(hours['start']):02d}",
            calling_end=f"{int(hours['end']):02d}",
            payment_lookback_hours=int(self.policy["payment_lookback_hours"]),
            supported_languages_list=langs_md,
        )
        self.messages = [{"role": "system", "content": system}]

    def _is_outside_permitted_hours(self) -> bool:
        hours = self.policy["calling_hours_ist"]
        return self.now.hour < int(hours["start"]) or self.now.hour >= int(hours["end"])

    def _handle_outside_hours(self) -> str:
        hours = self.policy["calling_hours_ist"]
        cb_time = hours.get("default_callback_time", "10:00")
        next_day = self.now.date() + timedelta(days=1) if self.now.hour >= int(hours["end"]) else self.now.date()
        when_ist = f"{next_day.isoformat()} {cb_time}"

        self.tools.run("schedule_callback", {"when_ist": when_ist, "reason": "outside_permitted_hours"})
        self.tools.run(
            "end_call",
            {
                "outcome": "outside_permitted_hours",
                "note": f"Call connected outside {int(hours['start']):02d}:00-{int(hours['end']):02d}:00 IST",
            },
        )
        msgs = self.policy.get("outside_hours_messages", {})
        template = msgs.get(self.customer.get("language", "en")) or msgs.get("en", "Apologies for calling outside permitted hours.")
        return template.format(cb_time=cb_time)

    def respond(self, customer_utterance: str | None) -> str:
        if self._is_outside_permitted_hours():
            return self._handle_outside_hours()

        if customer_utterance is None:
            self.messages.append({"role": "user", "content": "[call connected]"})
        else:
            self.messages.append({"role": "user", "content": customer_utterance})

        msg = {"content": ""}
        for _ in range(MAX_TOOL_ROUNDS):
            msg = chat(self.messages, tools=TOOL_SCHEMAS)
            self.messages.append({k: v for k, v in msg.items() if k in ("role", "content", "tool_calls")})
            calls = msg.get("tool_calls") or []
            if not calls:
                return msg.get("content") or ""
            for tc in calls:
                args = json.loads(tc["function"].get("arguments") or "{}")
                name = tc["function"]["name"]
                if name == "end_call" and self._valid_outcomes and args.get("outcome") not in self._valid_outcomes:
                    result = json.dumps({
                        "error": "InvalidOutcome",
                        "detail": f"outcome must be one of {sorted(self._valid_outcomes)}",
                    })
                else:
                    result = self.tools.run(name, args)
                self.messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
            if self.tools.ended:
                return msg.get("content") or ""
        return msg.get("content") or ""
