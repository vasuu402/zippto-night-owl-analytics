"""
Peek at every file in Cleaned_Data so we know exact column names,
dtypes, row counts and a couple of sample rows before writing the
analysis script.  Read-only — nothing is modified.
"""
import pandas as pd
import os

BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")
SEP     = "=" * 70

files = [
    "cleaned_delivered_orders.csv",
    "cleaned_refunds.csv",
    "cleaned_all_orders.csv",
    "data_quality_summary.csv",
]

for fname in files:
    path = os.path.join(CLEANED, fname)
    df   = pd.read_csv(path, nrows=200)          # read a small slice first
    full = pd.read_csv(path)                      # then full for row count
    print(SEP)
    print(f"FILE    : {fname}")
    print(f"ROWS    : {len(full):,}   COLS: {len(full.columns)}")
    print("\nColumns & dtypes:")
    for col, dt in full.dtypes.items():
        print(f"  {col:<40} {dt}")
    print("\nFirst 3 rows:")
    print(full.head(3).to_string())
    print()

# also peek at experiment_assignment in root
exp_path = os.path.join(BASE, "experiment_assignment.csv")
exp = pd.read_csv(exp_path)
print(SEP)
print(f"FILE    : experiment_assignment.csv  (root)")
print(f"ROWS    : {len(exp):,}   COLS: {len(exp.columns)}")
for col, dt in exp.dtypes.items():
    print(f"  {col:<40} {dt}")
print("\nFirst 3 rows:")
print(exp.head(3).to_string())
print()

# cost_rider_by_hour
crh_path = os.path.join(BASE, "cost_rider_by_hour.csv")
crh = pd.read_csv(crh_path)
print(SEP)
print("FILE    : cost_rider_by_hour.csv  (root)")
print(crh.to_string())
print()
