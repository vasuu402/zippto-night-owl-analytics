"""
Pre-audit checks — read only, no modifications.
Verifies raw UTC count, customers.csv structure,
and experiment_assignment join quality.
"""
import os, pandas as pd

BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")

# 1. Raw UTC count from orders.csv BEFORE any cleaning
raw = pd.read_csv(os.path.join(BASE, "orders.csv"))
raw_utc = int((raw["source_system"] == "legacy_pos").sum())
print(f"Raw orders.csv rows              : {len(raw):,}")
print(f"source_system == legacy_pos      : {raw_utc:,}")
print()

# 2. customers.csv
cust = pd.read_csv(os.path.join(BASE, "customers.csv"))
print(f"customers.csv rows               : {len(cust):,}")
print(f"customer_id unique               : {cust['customer_id'].nunique():,}")
print()

# 3. experiment_assignment
exp = pd.read_csv(os.path.join(BASE, "experiment_assignment.csv"))
print(f"experiment_assignment rows       : {len(exp):,}")
print(f"experiment groups                : {exp['experiment_group'].value_counts().to_dict()}")
print()

# 4. Cross-checks
exp_ids  = set(exp["customer_id"])
cust_ids = set(cust["customer_id"])
exp_not_in_cust  = exp_ids  - cust_ids
cust_not_in_exp  = cust_ids - exp_ids
print(f"Exp IDs not in customers.csv     : {len(exp_not_in_cust)}")
print(f"Customer IDs not in exp          : {len(cust_not_in_exp)}")
print()

# 5. Order customer IDs vs experiment
del_ord = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
ord_ids = set(del_ord["customer_id"])
ord_not_in_exp   = ord_ids - exp_ids
ord_not_in_cust  = ord_ids - cust_ids
print(f"Order customer IDs not in exp    : {len(ord_not_in_exp)}")
print(f"Order customer IDs not in cust   : {len(ord_not_in_cust)}")
print()

# 6. Since-launch night orders to understand experiment table size
sl_night = del_ord[(del_ord["since_launch"]==True) &
                   (del_ord["hour"]>=0) & (del_ord["hour"]<4)]
print(f"Since-launch night orders        : {len(sl_night):,}")

# 7. Assigned customers with zero since-launch night orders
exp_night_counts = (sl_night.groupby("customer_id")["order_id"]
                   .count().rename("night_orders"))
exp_full = exp[["customer_id","experiment_group"]].merge(
    exp_night_counts, on="customer_id", how="left")
exp_full["night_orders"] = exp_full["night_orders"].fillna(0).astype(int)
zero_night = (exp_full["night_orders"] == 0).sum()
print(f"Assigned customers total         : {len(exp_full):,}")
print(f"Assigned with zero night orders  : {zero_night:,}")
print(exp_full.groupby("experiment_group")["night_orders"].describe())
print()

# 8. Pre-launch GMV including zero-order customers
pre_launch_gmv = (del_ord[del_ord["since_launch"]==False]
                  .groupby("customer_id")["gmv"].sum().rename("pre_gmv"))
exp_pre = exp[["customer_id","experiment_group"]].merge(
    pre_launch_gmv, on="customer_id", how="left")
exp_pre["pre_gmv"] = exp_pre["pre_gmv"].fillna(0)
print("Pre-launch GMV per group (all assigned, incl zero-order):")
print(exp_pre.groupby("experiment_group")["pre_gmv"].describe())
