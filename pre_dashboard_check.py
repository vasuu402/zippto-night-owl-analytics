"""
Pre-dashboard check - read-only peek at every source file.
Nothing is modified.
"""
import os, json
import pandas as pd
import sys
sys.stdout.reconfigure(encoding="utf-8")

BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")
SEP     = "=" * 65

def peek(label, df, n=2):
    print(SEP)
    print(f"FILE  : {label}")
    print(f"ROWS  : {len(df):,}   COLS: {len(df.columns)}")
    for col, dt in df.dtypes.items():
        nulls = df[col].isna().sum()
        print(f"  {col:<40} {str(dt):<12}  nulls={nulls:,}")
    print(f"Sample ({n} rows):")
    print(df.head(n).to_string())
    print()

# All files we will read in the dashboard script
files = {
    "cleaned_delivered_orders.csv" : CLEANED,
    "cleaned_refunds.csv"          : CLEANED,
    "cleaned_all_orders.csv"       : CLEANED,
    "experiment_overall_comparison.csv" : CLEANED,
    "experiment_weekly_effect.csv"      : CLEANED,
    "experiment_customer_level.csv"     : CLEANED,
    "experiment_segment_analysis.csv"   : CLEANED,
    "answers_12_questions.csv"          : CLEANED,
}

for fname, folder in files.items():
    path = os.path.join(folder, fname)
    if os.path.exists(path):
        df = pd.read_csv(path)
        peek(fname, df)
    else:
        print(f"MISSING: {fname}")

# Root files
root_files = ["stores.csv", "cost_rider_by_hour.csv",
              "cost_sheet.json", "experiment_assignment.csv"]
for fname in root_files:
    path = os.path.join(BASE, fname)
    if fname.endswith(".json"):
        with open(path) as f:
            d = json.load(f)
        print(SEP)
        print(f"FILE  : {fname}  (JSON)")
        print(json.dumps(d, indent=2))
        print()
    elif os.path.exists(path):
        df = pd.read_csv(path)
        peek(fname, df)
    else:
        print(f"MISSING: {fname}")

# Quick sanity checks on delivered orders
del_ord = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
print(SEP)
print("SANITY CHECKS - cleaned_delivered_orders.csv")
print(f"  date range   : {del_ord['order_date'].min()} to {del_ord['order_date'].max()}")
print(f"  cities       : {sorted(del_ord['city'].unique())}")
print(f"  since_launch : {del_ord['since_launch'].value_counts().to_dict()}")
print(f"  hour range   : {del_ord['hour'].min()} - {del_ord['hour'].max()}")
print(f"  period vals  : {del_ord['period'].value_counts().to_dict()}")

refunds = pd.read_csv(os.path.join(CLEANED, "cleaned_refunds.csv"))
print(f"\n  refunds rows : {len(refunds):,}")
print(f"  refund cities: {sorted(refunds['city'].unique())}")
print(f"  refund gmv sample: {refunds['gmv'].describe()}")
