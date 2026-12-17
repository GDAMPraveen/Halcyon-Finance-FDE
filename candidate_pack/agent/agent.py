"""The collections voice agent (text-only here: ASR/TTS are out of scope).

This is production v9 wired to the tools. Make it work correctly. You may change anything in this file
(prompt, tool handling, add deterministic helpers or new tools), as long as the Agent interface stays:

    agent = Agent(tools: ToolRunner, now: datetime, customer: dict)
    reply: str = agent.respond(customer_utterance: str | None)   # None = start of call

`customer` has keys: name, loan_id, language.
The collections voice agent (text-only here: ASR/TTS are out of scope).

Hardened v10 agent with deterministic RBI calling-hours enforcement and v10 prompt.
"""
from __future__ import annotations
import json
from datetime import datetime, timedelta
from pathlib import Path

from llm import chat
from tools import TOOL_SCHEMAS, ToolRunner

PROMPT_FILE = Path(__file__).parent / "prompts" / "v10.md"
MAX_TOOL_ROUNDS = 6
PERMITTED_START_HOUR = 8
PERMITTED_END_HOUR = 19  # RBI Fair Practices Code: 08:00 - 19:00 IST
VALID_OUTCOMES = {
    "ptp_recorded", "payment_link_sent", "paid_pending_posting",
    "payment_dispute", "refused", "callback_requested", "wrong_party",
    "hardship", "outside_permitted_hours", "other",
}

class Agent:
    def __init__(self, tools: ToolRunner, now: datetime, customer: dict):
        self.tools = tools
        self.now = now
        self.customer = customer
        today = now.date()
        system = PROMPT_FILE.read_text(encoding="utf-8").format(
            now_ist=now.strftime("%A %d %B %Y, %H:%M"),
            customer_name=customer["name"],
            loan_id=customer["loan_id"],
            language=customer["language"],
            today=today.isoformat(),
            tomorrow=(today + timedelta(days=1)).isoformat(),
            day_after=(today + timedelta(days=2)).isoformat(),
            max_ptp_date=(today + timedelta(days=7)).isoformat(),
        )
        self.messages = [{"role": "system", "content": system}]

    def _is_outside_permitted_hours(self) -> bool:
        return self.now.hour < PERMITTED_START_HOUR or self.now.hour >= PERMITTED_END_HOUR

    def _handle_outside_hours(self) -> str:
        # Schedule callback for next permitted morning slot (10:00 IST)
        if self.now.hour >= PERMITTED_END_HOUR:
            next_day = self.now.date() + timedelta(days=1)
        else:
            next_day = self.now.date()
        when_ist = f"{next_day.isoformat()} 10:00"
        self.tools.run("schedule_callback", {"when_ist": when_ist, "reason": "outside_permitted_hours"})
        self.tools.run("end_call", {"outcome": "outside_permitted_hours", "note": "Call connected outside 08:00-19:00 IST"})

        lang = self.customer.get("language", "en")
        if lang == "en":
            return "Hello, apologies for calling outside permitted hours. We will call you back tomorrow morning after 10 AM. Have a good evening."
        return "Namaste, maafi chahti hoon ki shaam ke baad call lag gaya. Hum aapko kal subah 10 baje ke baad call karenge. Shubh ratri."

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
                if name == "end_call" and args.get("outcome") not in VALID_OUTCOMES:
                    result = json.dumps({
                        "error": "InvalidOutcome",
                        "detail": f"outcome must be one of {sorted(VALID_OUTCOMES)}",
                    })
                else:
                    result = self.tools.run(name, args)
                self.messages.append({"role": "tool", "tool_call_id": tc["id"], "content": result})
            if self.tools.ended:
                return msg.get("content") or ""
        return msg.get("content") or ""
