import json
import pandas as pd

DATA = "candidate_pack/data"
calls = pd.read_csv(f"{DATA}/calls.csv", parse_dates=["call_start"])
payments = pd.read_csv(f"{DATA}/payments.csv", parse_dates=["paid_at", "posted_to_lms_at"])
tools = pd.DataFrame([json.loads(line) for line in open(f"{DATA}/tool_calls.jsonl")])

calls["week"] = calls["call_start"].dt.to_period("W-SUN")
calls["hour"] = calls["call_start"].dt.hour
calls["call_day"] = calls["call_start"].dt.normalize()

# 1. Inspect actual keys in record_promise_to_pay args
ptps = tools[tools["tool"] == "record_promise_to_pay"].copy()
print("=== SAMPLE PTP ARGS ===")
print(ptps["args"].head(3).tolist())

# Find the date key automatically
sample_keys = list(ptps["args"].iloc[0].keys())
date_key = next(k for k in sample_keys if "date" in k.lower())
print("Using date key:", date_key)

ptps["promised_day"] = pd.to_datetime(ptps["args"].apply(lambda x: x.get(date_key))).dt.normalize()
ptps = ptps.merge(
    calls[["call_id", "loan_id", "call_start", "call_day", "week", "language", "agent_version", "hour"]],
    on="call_id", how="left"
)
ptps["days_diff"] = (ptps["promised_day"] - ptps["call_day"]).dt.days
ptps["is_past"] = ptps["days_diff"] < 0

print("\n=== 2. PAST-DATED PTPs (days_diff < 0) ===")
print(ptps.groupby(["week", "agent_version"])["is_past"].agg(["count", "sum"]))
print("\nIn W4 (v9) by language:")
print(ptps[ptps["agent_version"] == "v9"].groupby("language")["is_past"].agg(["count", "sum", "mean"]))
print("\nDays diff distribution for past PTPs:")
print(ptps[ptps["is_past"]]["days_diff"].value_counts().sort_index())

# 3. EVENING vs DAYTIME PTP KEPT RATE (W4)
ptp_pay = ptps.merge(payments[["loan_id", "paid_at"]], on="loan_id", how="left")
ptp_pay["paid_day"] = ptp_pay["paid_at"].dt.normalize()
ptp_pay["kept"] = (
    ptp_pay["paid_day"].notna()
    & (ptp_pay["paid_day"] >= ptp_pay["call_day"])
    & (ptp_pay["paid_day"] <= ptp_pay["promised_day"] + pd.Timedelta(days=1))
)
ptp_status = ptp_pay.groupby("call_id").agg(
    kept=("kept", "any"),
    week=("week", "first"),
    hour=("hour", "first"),
    language=("language", "first"),
    is_past=("is_past", "first"),
    promised_day=("promised_day", "first"),
).reset_index()

due_w4 = ptp_status[(ptp_status["week"] == "2026-10-26/2026-11-01") & (ptp_status["promised_day"] <= pd.Timestamp("2026-10-31"))].copy()
due_w4["slot"] = due_w4["hour"].apply(lambda h: "evening (>=18:00)" if h >= 18 else "daytime (<18:00)")
print("\n=== 3. W4 PTP KEPT RATE: DAYTIME vs EVENING ===")
print(due_w4.groupby(["slot", "is_past"])["kept"].agg(["count", "sum", "mean"]))
print("\n=== 4. W4 PTP KEPT RATE BY LANGUAGE ===")
print(due_w4.groupby(["language", "is_past"])["kept"].agg(["count", "sum", "mean"]))

# 5. TOOL HTTP STATUS & TIMEOUTS
tools["date"] = pd.to_datetime(tools["ts"]).dt.date
print("\n=== 5. TOOL HTTP STATUS COUNTS ===")
print(tools.groupby(["tool", "http_status"]).size())
print("\nNon-200 tool calls by date:")
print(tools[tools["http_status"] != 200].groupby(["date", "tool", "http_status"]).size())
