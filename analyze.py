import json
import pandas as pd

DATA = "candidate_pack/data"
calls = pd.read_csv(f"{DATA}/calls.csv", parse_dates=["call_start"])
payments = pd.read_csv(f"{DATA}/payments.csv", parse_dates=["paid_at", "posted_to_lms_at"])
complaints = pd.read_csv(f"{DATA}/complaints.csv")

print("=== 1. COMPLAINTS BY CATEGORY & WEEK ===")
print(complaints.columns.tolist())
print(complaints.head(3))

print("\n=== 2. PAYMENT POSTING LAG (HOURS) BY WEEK ===")
payments["lag_hours"] = (payments["posted_to_lms_at"] - payments["paid_at"]).dt.total_seconds() / 3600
payments["week"] = payments["paid_at"].dt.to_period("W-SUN")
print(payments.groupby("week")["lag_hours"].agg(["count", "mean", "median", "max"]))

print("\n=== 3. CALLS AFTER 19:00 IST ===")
calls["hour"] = calls["call_start"].dt.hour
calls["week"] = calls["call_start"].dt.to_period("W-SUN")
print("Calls >= 19:00 IST by week:")
print(calls[calls["hour"] >= 19].groupby("week").size())

print("\n=== 4. CALLS BY OUTCOME & REASON (W3 vs W4) ===")
print(calls.groupby(["week", "call_reason"]).size().unstack(fill_value=0))

print("\n=== 5. TOOL CALLS SUMMARY ===")
tools = [json.loads(line) for line in open(f"{DATA}/tool_calls.jsonl")]
tdf = pd.DataFrame(tools)
print("Tool columns:", tdf.columns.tolist())
print("Tool counts:\n", tdf["tool"].value_counts() if "tool" in tdf.columns else tdf.head(2))
