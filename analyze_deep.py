import json
import pandas as pd

DATA = "candidate_pack/data"
calls = pd.read_csv(f"{DATA}/calls.csv", parse_dates=["call_start"])
payments = pd.read_csv(f"{DATA}/payments.csv", parse_dates=["paid_at", "posted_to_lms_at"])
complaints = pd.read_csv(f"{DATA}/complaints.csv", parse_dates=["received_at"])
tools = pd.DataFrame([json.loads(line) for line in open(f"{DATA}/tool_calls.jsonl")])

calls["week"] = calls["call_start"].dt.to_period("W-SUN")
calls["hour"] = calls["call_start"].dt.hour
calls["call_date"] = calls["call_start"].dt.date

# 1. COMPLAINTS CLASSIFICATION
def classify_complaint(txt):
    t = str(txt).lower()
    if any(k in t for k in ["already paid", "paid", "payment done", "still calling"]):
        return "called_after_paying"
    if any(k in t for k in ["night", "evening", "late", "dinner", "8 pm", "7 pm", "after 7", "timing", "odd hour", "rbi"]):
        return "late_evening_call"
    if any(k in t for k in ["promise", "broken", "kal", "yesterday", "wrong date", "never promised", "vaada"]):
        return "false_broken_ptp"
    return "other"

complaints["week"] = complaints["received_at"].dt.to_period("W-SUN")
complaints["cat"] = complaints["text"].apply(classify_complaint)
print("=== 1. COMPLAINTS BY CATEGORY & WEEK ===")
print(complaints.groupby(["week", "cat"]).size().unstack(fill_value=0))
print("\nSample 'other' complaints:")
print(complaints[complaints["cat"] == "other"]["text"].head(10).tolist())

# 2. CALLS TO ALREADY-PAID CUSTOMERS (paid_at < call_start)
merged_pay = calls.merge(payments, on="loan_id", how="inner")
paid_before_call = merged_pay[merged_pay["paid_at"] < merged_pay["call_start"]]
unposted_at_call = paid_before_call[paid_before_call["call_start"] < paid_before_call["posted_to_lms_at"]]
print("\n=== 2. CALLS AFTER PAYMENT (UNIQUE CALLS) ===")
print("Paid before call, NOT YET posted to LMS:")
print(unposted_at_call.drop_duplicates("call_id").groupby("week").size())
print("Paid before call, ALREADY posted to LMS:")
already_posted = paid_before_call[paid_before_call["call_start"] >= paid_before_call["posted_to_lms_at"]]
print(already_posted.drop_duplicates("call_id").groupby("week").size())

# 3. PTP DATE BUGS (promised_date < call_date)
ptps = tools[tools["tool"] == "record_promise_to_pay"].copy()
ptps["promised_date"] = pd.to_datetime(ptps["args"].apply(lambda x: x.get("promised_date"))).dt.date
ptps = ptps.merge(calls[["call_id", "loan_id", "call_start", "call_date", "week", "language", "agent_version", "hour"]], on="call_id", how="left")
ptps["days_diff"] = (pd.to_datetime(ptps["promised_date"]) - pd.to_datetime(ptps["call_date"])).dt.days
ptps["is_past"] = ptps["days_diff"] < 0

print("\n=== 3. PAST-DATED PTPs (days_diff < 0) ===")
print("By week & agent_version:")
print(ptps.groupby(["week", "agent_version"])["is_past"].agg(["count", "sum"]))
print("\nIn W4 (v9) by language:")
print(ptps[ptps["agent_version"] == "v9"].groupby("language")["is_past"].agg(["count", "sum", "mean"]))
print("\nDays diff distribution for past PTPs:")
print(ptps[ptps["is_past"]]["days_diff"].value_counts())

# 4. EVENING CALLS vs DAYTIME CALLS (Testing Head of Collections' hypothesis)
ptp_pay = ptps.merge(payments[["loan_id", "paid_at"]], on="loan_id", how="left")
ptp_pay["kept"] = (
    ptp_pay["paid_at"].notna()
    & (ptp_pay["paid_at"].dt.date >= ptp_pay["call_date"])
    & (ptp_pay["paid_at"].dt.date <= (pd.to_datetime(ptp_pay["promised_date"]) + pd.Timedelta(days=1)).dt.date)
)
ptp_status = ptp_pay.groupby("call_id").agg(
    kept=("kept", "any"),
    week=("week", "first"),
    hour=("hour", "first"),
    language=("language", "first"),
    is_past=("is_past", "first"),
    promised_date=("promised_date", "first")
).reset_index()

due_ptps = ptp_status[ptp_status["promised_date"] <= pd.to_datetime("2026-10-31").date()].copy()
due_ptps["slot"] = due_ptps["hour"].apply(lambda h: "evening (>=18:00)" if h >= 18 else "daytime (<18:00)")
print("\n=== 4. PTP KEPT RATE: DAYTIME vs EVENING (W4) ===")
w4_due = due_ptps[due_ptps["week"] == "2026-10-26/2026-11-01"]
print(w4_due.groupby(["slot", "is_past"])["kept"].agg(["count", "sum", "mean"]))
print("\nW4 PTP kept rate by language (excluding vs including past-dated):")
print(w4_due.groupby(["language", "is_past"])["kept"].agg(["count", "sum", "mean"]))

# 5. TOOL ERRORS & LATENCY (Check Oct 30 timeout change)
tools["ts_dt"] = pd.to_datetime(tools["ts"])
tools["date"] = tools["ts_dt"].dt.date
print("\n=== 5. TOOL HTTP STATUS COUNTS ===")
print(tools.groupby(["tool", "http_status"]).size())
print("\nNon-200 tool calls by date:")
print(tools[tools["http_status"] != 200].groupby(["date", "tool", "http_status"]).size())
