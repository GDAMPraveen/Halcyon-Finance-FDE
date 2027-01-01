# Halcyon Finance — Collections Bot Incident Audit & Hardening Plan

## 1. Executive Summary (What Is Happening)
Analysis of 4 weeks of call logs (`calls.csv`), tool calls (`tool_calls.jsonl`), payment ledgers (`payments.csv`), complaints (`complaints.csv`), deployments (`deployments.csv`), support tickets (`support_tickets.csv`), and transcripts (`sample_transcripts.md`) proves that the W3–W4 meltdown was driven by **three distinct causes—NOT evening call performance**:

1. **PayKaro Migration Created a 16.7-Hour LMS Posting Lag (Started 19 Oct, `HAL-1158`)**
   - **Evidence:** Payment-to-LMS posting lag jumped from **6 minutes** (W1–W2) to **16.7 hours mean / 30 hours max** starting 19 Oct when settlement moved to daily reconciliation files.
   - **Impact:** Connected calls to customers who had already paid (but weren't posted to LMS yet) spiked from **1 (W1) & 2 (W2)** to **185 (W3) & 324 (W4)** — **509 avoidable calls**. "Called after paying" complaints jumped from **0–1/week** to **23 (W3)** and **53 (W4)**.
   - **Compounding bug:** When a customer says they already paid (Transcript #1, `HC-005798`), the v9 agent ignores them and sends a fresh payment link anyway.
   - **Missed fix:** Halcyon IT explicitly offered PayKaro's real-time `/v2/payment-events` API in `HAL-1158`, which was closed as "informational."

2. **Prompt v9 Trim Broke Hindi/Hinglish Relative Dates (`kal` / `parso`) (Deployed 26 Oct, `r2026.10.26`)**
   - **Evidence:** Trimming prompt `v8 -> v9` by ~30% removed disambiguation examples. In W1–W3 (`v8`), **0 / 1,802** PTPs were past-dated. In W4 (`v9`), **158 / 810 PTPs (19.5%)** were recorded in the past: **106 at `-1` day** (*kal*) and **52 at `-2` days** (*parso*).
   - **Language split in W4:** **100%** of past-dated PTPs occurred in **Hindi (`105/311 = 33.8%`)** and **Hinglish (`53/136 = 39.0%`)**; **English had 0 / 363 (0%)**.
   - **Transcript proof:** In Transcript #4 (`v8`, 20 Oct), *"Kal kar doonga"* mapped to `21 Oct` (`+1`). In Transcript #2 (`v9`, 26 Oct), *"Kal kar dunga pakka"* mapped to **`25 Oct` (`-1`)**. The very next morning (Transcript #6, `HC-005570`), Halcyon's system dialed the same customer accusing him of breaking his 25 Oct promise.
   - **Domino effect:** `broken_ptp_followup` calls jumped **191 (W3) -> 305 (W4)** and drove **14+ false-broken-PTP complaints**.
   - **Rebuttal to Head of Collections & Ops (`HAL-1198`):**
     - Evening calls did **not** cause the kept-rate drop: excluding the past-date bug, **evening calls (`>= 18:00`) had a 74.2% kept rate vs. 73.7% daytime**.
     - ASR did **not** mishear Hindi (`HAL-1198`): transcripts show *"Kal kar dunga pakka"* was transcribed accurately; the LLM prompt + missing API/client validation caused the bug.

3. **20:30 IST Calling Window Breached RBI Fair Practices Code (Deployed 26 Oct, `HAL-1187`)**
   - **Evidence:** Extending dialing from `18:00` to `20:30 IST` produced **392 calls at or after 19:00 IST** in W4, generating **8+ late-evening complaints** (e.g., Transcript #5 at 19:36) and triggering Compliance audit ticket `HAL-1205`.
   - **Nuance:** RBI Fair Practices Code permits recovery calls strictly between **08:00 and 19:00 IST**. The **18:00–19:00** slot is compliant and high-performing; **19:00–20:30** must stop immediately.

### Ruled-Out Red Herrings
- **`get_loan_status` timeout `5s -> 3s` (30 Oct):** 502/503/504 tool errors remained flat at 1–3/day across all 4 weeks.
- **ASR endpointing `600ms -> 450ms` (22 Oct, `HAL-1176`) & TTS `Meera v3` (5 Oct, `HAL-1121`):** No correlation with W3/W4 complaint or PTP-rate drops.
- **NACH 1-day holiday delay (23 Oct, `HAL-1180`):** One-day operational event, not a sustained 16.7-hour posting lag.

---

## 2. What It Is Costing
Using Halcyon's figures from `halcyon_weekly_report.csv` (**₹9/call**, **₹450/complaint**):

| Cost Component (W3 + W4) | Volume | Unit Cost | Total (INR) |
|---|---|---|---|
| Calls to already-paid (unposted) customers | 509 calls | ₹9 | ₹4,581 |
| Non-compliant calls after 19:00 IST (W4) | 392 calls | ₹9 | ₹3,528 |
| Excess `broken_ptp_followup` calls (305 − 191) | 114 calls | ₹9 | ₹1,026 |
| Excess complaints over 5/wk baseline (`(23-5) + (61-5)`) | 74 complaints | ₹450 | ₹33,300 |
| **Direct Measurable 2-Week Cost (Gross)** | | | **~₹42,435** *(~₹41,742 net after deducting 77 overlapping already-paid + post-19:00 calls = ₹693)* |


**What the rupee figure does NOT capture (the real risk):**
- **Regulatory & Audit Exposure (`HAL-1205`):** 392 RBI Fair Practices Code violations ahead of next month's internal compliance audit.
- **Account Churn Risk:** Halcyon collected **₹1.077 Cr** via the bot over 4 weeks (`₹23.59L + ₹24.28L + ₹25.55L + ₹34.28L`); the Head of Collections threatened to revert to a human calling agency.
- **Customer Trust & Brand Erosion:** Customers who paid on time were harassed with duplicate payment links and false broken-promise accusations.

---

## 3. Action Plan (Immediate vs. Next)

| Horizon | Action | Where | Owner |
|---|---|---|---|
| **Immediate (0–24h)** | Cap dialer window at **19:00 IST** (retain 18:00–19:00 slot) + enforce deterministic 08:00–19:00 gate in `agent.py` and `tools.py`. | Dialer + Agent | Blue Machines (Halcyon sign-off) |
| **Immediate (0–24h)** | Deploy client-side PTP guard (`today <= ptp_date <= today+7` IST) + `Idempotency-Key` in `LoanClient` + tense-aware prompt `v10.md`. | `LoanClient` + Agent | Blue Machines |
| **Immediate (0–24h)** | Suppress `broken_ptp_followup` calls on the **158 affected W4 loans** and clean erroneous broken-PTP flags in LMS. | LMS / Dialer list | Halcyon Ops + Blue Machines |
| **Immediate (24–48h)** | Integrate PayKaro real-time `/v2/payment-events` API into `LoanClient` and block `send_payment_link` if paid within 24h (`AlreadyPaid`). | `LoanClient` + API keys | Halcyon IT + Blue Machines |
| **Next (1–2 wks)** | Add pre-dial PayKaro suppression before dialing (especially on `retry` calls), CI regression evals on prompt changes, and 6-language support (`en`, `hi`/`hi-en`, `kn`, `te`, `ta`, `ml`, addressing `HAL-1163`). | Dialer + Agent CI | Blue Machines |
| **Next (1–2 wks)** | Change-management SLA with Halcyon IT so gateway/reconciliation changes are treated as breaking integration changes, not FYI tickets. | Account Governance | Joint (Blue Machines FDE + Halcyon IT) |

---

## 4. Update to Halcyon's Head of Collections

> **Subject:** Root Cause & 48-Hour Fix Plan — Halcyon EMI Calling Programme
>
> Hi [Name],
>
> We audited the last four weeks of calls, tool logs, payments, and complaints. The drop comes from **three specific causes—not evening call performance**:
>
> 1. **Calls after paying (509 calls, 76 complaints since 19 Oct):** After the PayKaro migration on 19 Oct, LMS posting lag moved from 6 minutes to 16.7 hours on average. Because our bot only reads the LMS, it missed same-day payments.
> 2. **PTP kept-rate drop (67.8% → 53.4%):** A prompt update on 26 Oct (`v9`) caused Hindi/Hinglish *"kal"* and *"parso"* to be logged as past dates (158 past-dated promises, 0 in English), triggering false broken-promise calls. Excluding that bug, **evening calls (74.2%) slightly outperformed daytime calls (73.7%)**.
> 3. **Compliance risk:** Extending calls to 20:30 IST placed 392 calls after 19:00 IST, breaching RBI Fair Practices Code hours.
>
> **Immediate fixes (next 48 hours):**
> - **Today:** Cap dialing at **19:00 IST** (keeping the strong 18:00–19:00 hour), block past-dated PTPs in code, deploy tense-aware prompt `v10`, and suppress follow-ups on the 158 affected loans.
> - **Within 48 hours:** Wire PayKaro's real-time `/v2/payment-events` API (offered in `HAL-1158`) so we never call or re-link customers who have already paid.
>
> **Needed from Halcyon today:** API credentials for `/v2/payment-events` from IT and your confirmation to cap calling at 19:00 IST.
>
> Best regards,  
> Praveen S  
> Forward Deployed Engineer, Blue Machines AI

---

## 5. Engineering Hardening Summary (Parts 2 & 3)
- **Part 2 (`LoanClient` — 18/18 pytest passing):** Timezone-aware UTC parsing (fixes 330-min IST/UTC offset bug), strict IST `[today, today+7]` PTP date + positive integer validation, `uuid4` `Idempotency-Key` preventing duplicate PTPs on `timeout_after_commit`, status-aware retries (`5xx`/`429` with `Retry-After`/`TransportTimeout`; zero retries on other `4xx`), paginated PayKaro `/v2/payment-events`, and 24h `AlreadyPaid` link guard.
- **Part 3 (`Agent v10` — 24/24 core evals + 6-language extended suite):** Deterministic RBI `08:00–19:00 IST` call gate in `agent.py`, RBI callback-window validation in `tools.py`, `end_call` enum validation preventing hallucinated outcomes, and 6-language tense-aware prompt (`en`, `hi`/`hi-en`, `kn`, `te`, `ta`, `ml`).
