# Halcyon Finance — Collections Voice Agent (v10) & Incident Audit

Forensic incident audit, hardened API client (`LoanClient`), policy-driven multilingual voice agent (`v10`), and interactive FastAPI + React/Vite demo for an outbound EMI collections workflow.

- **Live Demo (Frontend):** [https://frontend-rho-eight-49.vercel.app](https://frontend-rho-eight-49.vercel.app/)
- **API Health (Backend):** [`https://halcyon-finance-fde.onrender.com/api/health` ](https://halcyon-finance-fde.onrender.com/api/health)
- **Full Incident Report:** [`REPORT.md`](./REPORT.md)

---

## 1. Incident Forensics Summary (`REPORT.md`)

Analysis of 4 weeks of call logs, tool calls, payment ledgers, complaints, deployments, support tickets, and transcripts showed that the Week 3–4 complaint spike (5 → 61/week) and PTP kept-rate drop (67.8% → 53.4%) came from **three distinct issues—not evening calling performance** (clean evening kept rate was **74.2%** vs. **73.7%** daytime):

| Root Cause | Started | Evidence | Fix Implemented |
|---|---|---|---|
| **PayKaro LMS Posting Lag** (`HAL-1158`) | 19 Oct 2026 | Posting lag jumped from 6 min to **16.7h mean / 30h max**; **509** avoidable calls to already-paid customers | Paginated `/v2/payment-events` integration + 24h `AlreadyPaid` guard |
| **Prompt v9 Relative Dates** (`r2026.10.26`) | 26 Oct 2026 | **158 / 810 (19.5%)** W4 PTPs recorded in the past (100% Hindi/Hinglish; 0 in English) | Tense-aware `v10.md` prompt, 7-day calendar lookup table, strict IST validation |
| **20:30 IST Calling Window** (`HAL-1187`) | 26 Oct 2026 | **392** calls placed at/after 19:00 IST, breaching RBI Fair Practices Code (08:00–19:00 IST) | Deterministic pre-LLM calling-hour gate in `agent.py` + callback validation in `tools.py` |

**Direct 2-week cost (W3–W4):** ~₹42,435 gross (**~₹41,742 net** after deducting 77 overlapping already-paid and post-19:00 calls = ₹693), across ₹1.077 Cr in 4-week bot-driven collections.

---

## 2. Engineering Hardening

- **Hardened `LoanClient` (`candidate_pack/code/halcyon_client/client.py`)**
  - Timezone-aware UTC parsing and IST conversion (resolves the 330-minute offset bug).
  - Strict IST `[today, today + max_ptp_days]` promise-date validation and positive-integer amount checks.
  - `uuid4` `Idempotency-Key` generated once before the retry loop to prevent duplicate PTPs on `timeout_after_commit`.
  - Status-aware retries (`5xx`, `429` honoring `Retry-After`, and `TransportTimeout`; zero retries on other `4xx`).
  - Paginated PayKaro `/v2/payment-events` fetching and 24-hour `AlreadyPaid` guard on `send_payment_link`.
- **Policy-Driven Agent v10 (`candidate_pack/agent/`)**
  - Deterministic `08:00–19:00 IST` calling-hour gate (executes before calling the LLM) and RBI callback-window validation.
  - Strict Turn-1 identity confirmation before querying loan/payment data (prevents third-party disclosure).
  - Dynamic `end_call` outcome enum validation from `TOOL_SCHEMAS`.
  - Pre-computed calendar lookup table injected into `prompts/v10.md` to eliminate relative-date arithmetic errors.
  - Supports English, Hindi/Hinglish, Kannada, Telugu, Tamil, and Malayalam (`en`, `hi`, `hi-en`, `kn`, `te`, `ta`, `ml`) via `policy.json`.
- **Interactive Demo (`demo/`)**
  - **Backend:** FastAPI server exposing `/api/health`, `/api/policy`, `/api/analytics`, and `/api/sessions` with runtime policy overrides.
  - **Frontend:** React 18 + Vite UI with preset scenarios, live transcript, real-time Tool & Guardrail Inspector, and an Incident Forensics & Cost tab.

---

## 3. Verification

| Suite | Scope | Result |
|---|---|---|
| `pytest` | `LoanClient` contract & edge cases | **18 / 18 passed** |
| `run_eval.py` (core) | Scenarios `P1`–`P8` (3 trials each) | **24 / 24 passed** |
| `run_eval.py` (extended) | Multilingual & edge suite `M1`–`M6` | **6 / 6 passed** |

---

## 4. Repository Structure

```text
.
├── REPORT.md                         # Full incident audit, cost breakdown & action plan
├── analyze.py                        # Initial weekly/lag/call-reason exploration
├── analyze_deep2.py                  # Past-dated PTP, kept-rate & tool-status forensics
├── candidate_pack/
│   ├── agent/
│   │   ├── agent.py                  # Policy-driven Agent v10 + deterministic RBI gate
│   │   ├── tools.py                  # ToolRunner, schemas & callback-window guard
│   │   ├── llm.py                    # Dependency-free OpenAI-compatible HTTP client
│   │   ├── policy.json               # Tenant-configurable hours, PTP window & copy
│   │   ├── prompts/v10.md            # Multilingual, tense-aware system prompt
│   │   ├── sim/                      # Core (P1–P8) and extended (M1–M6) eval suites
│   │   └── run_eval.py               # Automated evaluation harness
│   ├── code/
│   │   ├── halcyon_client/client.py  # Hardened LoanClient
│   │   └── tests/test_client.py      # 18 unit & contract tests
│   └── data/                         # Raw CSV/JSONL logs and sample transcripts
└── demo/
    ├── backend/                      # FastAPI server + requirements.txt
    └── frontend/                     # React + Vite simulator UI
