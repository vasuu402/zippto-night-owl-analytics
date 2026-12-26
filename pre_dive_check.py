"""
Pre-dive check — read-only peek at every input file needed for
experiment_deep_dive.py.  Nothing is modified.
"""
import os, json
import pandas as pd

BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")
SEP     = "=" * 70

def peek(label, df, n=2):
    print(SEP)
    print(f"FILE  : {label}")
    print(f"ROWS  : {len(df):,}   COLS: {len(df.columns)}")
    for col, dt in df.dtypes.items():
        nulls = df[col].isna().sum()
        print(f"  {col:<38} {str(dt):<12}  nulls={nulls:,}")
    print(f"\nFirst {n} rows:")
    print(df.head(n).to_string())
    print()

# cleaned delivered orders
del_ord = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
peek("cleaned_delivered_orders.csv", del_ord)

# experiment customer level
ecl = pd.read_csv(os.path.join(CLEANED, "experiment_customer_level.csv"))
peek("experiment_customer_level.csv", ecl)

# experiment assignment
exp = pd.read_csv(os.path.join(BASE, "experiment_assignment.csv"))
peek("experiment_assignment.csv", exp)

# cost_rider_by_hour
crh = pd.read_csv(os.path.join(BASE, "cost_rider_by_hour.csv"))
peek("cost_rider_by_hour.csv", crh, n=24)

# cost_sheet.json
with open(os.path.join(BASE, "cost_sheet.json")) as f:
    cs = json.load(f)
print(SEP)
print("FILE  : cost_sheet.json")
print(json.dumps(cs, indent=2))
print()

# stores
stores = pd.read_csv(os.path.join(BASE, "stores.csv"))
peek("stores.csv", stores, n=5)

# --- quick sanity checks ---
print(SEP)
print("SANITY CHECKS")
print(f"  Experiment groups      : {exp['experiment_group'].value_counts().to_dict()}")
print(f"  since_launch values    : {del_ord['since_launch'].value_counts().to_dict()}")
print(f"  period values          : {del_ord['period'].value_counts().to_dict()}")
print(f"  order_date dtype       : {del_ord['order_date'].dtype}")
print(f"  order_date sample      : {del_ord['order_date'].iloc[0]}")
print(f"  hour range             : {del_ord['hour'].min()} - {del_ord['hour'].max()}")

# Check for a week column or we derive it from order_date
print(f"  Columns with 'week'    : {[c for c in del_ord.columns if 'week' in c.lower()]}")

# Check date range
del_ord["order_date_dt"] = pd.to_datetime(del_ord["order_date"])
print(f"  Min order date         : {del_ord['order_date_dt'].min().date()}")
print(f"  Max order date         : {del_ord['order_date_dt'].max().date()}")

# Since-launch night orders with week derivation
sl_night = del_ord[(del_ord["since_launch"]==True) &
                   (del_ord["hour"]>=0) & (del_ord["hour"]<4)].copy()
launch = pd.Timestamp("2026-09-28")
sl_night["week_num"] = ((sl_night["order_date_dt"] - launch).dt.days // 7 + 1)
print(f"  Night order week range : {sl_night['week_num'].min()} - {sl_night['week_num'].max()}")
print(f"  Distinct weeks         : {sorted(sl_night['week_num'].unique())}")

# experiment_customer_level columns
print(f"  ecl columns            : {ecl.columns.tolist()}")
print(f"  ecl night_orders range : {ecl['night_orders'].min()} - {ecl['night_orders'].max()}")

# since-launch night store cost inputs
print(f"  Night-enabled stores   : {stores[stores['night_enabled']==True]['store_id'].tolist()}")
