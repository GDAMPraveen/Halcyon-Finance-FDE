"""Minimal OpenAI-compatible chat client (no SDK needed).

Works with any provider that exposes an OpenAI-compatible /chat/completions endpoint with tool calling.
Set three environment variables:

    LLM_BASE_URL      e.g. https://api.openai.com/v1
                           https://generativelanguage.googleapis.com/v1beta/openai   (Gemini, has a free tier)
                           https://api.groq.com/openai/v1                            (Groq, has a free tier)
                           https://openrouter.ai/api/v1                              (OpenRouter)
                           http://localhost:11434/v1                                 (Ollama, local)
    LLM_API_KEY       your key ("ollama" for Ollama)
    LLM_MODEL         a model that supports tool calling
    LLM_MIN_INTERVAL  optional seconds to sleep before each call (default 0; use 4.2 for Gemini free tier)
    LLM_PREFER_IPV4   set to "1" only if your network stalls on IPv6 (default: off, dual-stack)

You may replace this file with an SDK of your choice. Keep the chat() signature.
"""
from __future__ import annotations
import json
import os
import socket
import time
import urllib.error
import urllib.request

if os.environ.get("LLM_PREFER_IPV4") == "1":
    _orig_getaddrinfo = socket.getaddrinfo

    def _prefer_ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        if family in (0, socket.AF_UNSPEC):
            try:
                res = _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)
                if res:
                    return res
            except socket.gaierror:
                pass
        return _orig_getaddrinfo(host, port, family, type, proto, flags)

    socket.getaddrinfo = _prefer_ipv4_getaddrinfo


def chat(messages: list[dict], tools: list[dict] | None = None, temperature: float = 0.2) -> dict:
    """Send messages, return the assistant message dict: {"role":"assistant","content":..., "tool_calls":[...]}."""
    base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    key = os.environ["LLM_API_KEY"]
    model = os.environ["LLM_MODEL"]
    body = {"model": model, "messages": messages, "temperature": temperature}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    min_interval = float(os.environ.get("LLM_MIN_INTERVAL", "0"))
    for attempt in range(6):
        try:
            if min_interval > 0:
                time.sleep(min_interval)
            with urllib.request.urlopen(req, timeout=45) as r:
                data = json.loads(r.read())
            msg = data["choices"][0]["message"]
            msg.setdefault("content", None)
            return msg
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 5:
                wait = 15 * (attempt + 1)
                print(f"  [llm] 429 rate-limited, sleeping {wait}s...", flush=True)
                time.sleep(wait)
                continue
            if e.code in (500, 502, 503) and attempt < 5:
                wait = 2 * (attempt + 1)
                print(f"  [llm] HTTP {e.code}, retrying in {wait}s...", flush=True)
                time.sleep(wait)
                continue
            raise RuntimeError(f"LLM HTTP {e.code}: {e.read()[:500]!r}") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt < 5:
                wait = 2 * (attempt + 1)
                print(f"  [llm] network error ({e}), retrying in {wait}s...", flush=True)
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("LLM request failed after retries")
