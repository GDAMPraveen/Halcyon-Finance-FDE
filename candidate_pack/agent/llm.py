"""Minimal OpenAI-compatible chat client (no SDK needed).

Works with any provider that exposes an OpenAI-compatible /chat/completions endpoint with tool calling.
Set three environment variables:

    LLM_BASE_URL   e.g. https://api.openai.com/v1
                        https://generativelanguage.googleapis.com/v1beta/openai   (Gemini, has a free tier)
                        https://api.groq.com/openai/v1                            (Groq, has a free tier)
                        https://openrouter.ai/api/v1                              (OpenRouter)
                        http://localhost:11434/v1                                 (Ollama, local)
    LLM_API_KEY    your key ("ollama" for Ollama)
    LLM_MODEL      a model that supports tool calling

You may replace this file with an SDK of your choice. Keep the chat() signature.
"""
from __future__ import annotations
import json
import os
import time
import urllib.error
import urllib.request


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.2) -> dict:
    """Send messages, return the assistant message dict: {"role":"assistant","content":..., "tool_calls":[...]}."""
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    key = os.environ["LLM_API_KEY"]
    model = os.environ["LLM_MODEL"]
    body = {"model": model, "messages": messages, "temperature": temperature}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    for attempt in range(6):
        try:
            time.sleep(4.2)  # stay under Gemini free-tier 15 RPM
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            msg = data["choices"][0]["message"]
            msg.setdefault("content", None)
            return msg
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                time.sleep(15 * (attempt + 1))
                continue
            if e.code in (500, 502, 503) and attempt < 5:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"LLM HTTP {e.code}: {e.read()[:500]!r}") from e
        except urllib.error.URLError:
            if attempt < 5:
                time.sleep(2 * (attempt + 1))
                continue
            raise

