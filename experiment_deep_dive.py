# -*- coding: utf-8 -*-
"""
Zippto Night Owl - Experiment Deep Dive
========================================
Inputs  (read-only - nothing modified):
  Cleaned_Data/cleaned_delivered_orders.csv
  Cleaned_Data/experiment_customer_level.csv
  experiment_assignment.csv   (project root)
  cost_rider_by_hour.csv      (project root)
  cost_sheet.json             (project root)
  stores.csv                  (project root)

Outputs:
  Cleaned_Data/experiment_overall_comparison.csv
  Cleaned_Data/experiment_weekly_effect.csv
  Cleaned_Data/experiment_segment_analysis.csv

Definitions (from questions.md):
  Night        = hour >= 0 AND hour < 4  (IST)
  Day          = hour >= 4
  Since launch = since_launch == True  (on or after 28 Sep 2026 00:00 IST)
  Week 1       = 28 Sep 2026 (days 0-6 after launch date)
  Week n       = floor((date - launch_date).days / 7) + 1

Contribution margin per night order:
  Net revenue = 0.22 * (GMV - discount) + delivery_fee
  CM          = Net revenue - rider_cost - Rs 7 packaging
                - night_store_cost allocated to this order
  Night store cost = Rs 2,300 per night-enabled store per calendar night,
                     spread equally across all night delivered orders
                     in the same store x calendar-night cell.
"""

import os, json, warnings
import sys
import numpy  as np
import pandas as pd

warnings.filterwarnings("ignore")

# Force stdout to UTF-8 so Unicode prints safely on Windows
sys.stdout.reconfigure(encoding="utf-8")

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")

# ── Load files ────────────────────────────────────────────────────────────────
print("Loading files ...")

del_ord  = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
ecl      = pd.read_csv(os.path.join(CLEANED, "experiment_customer_level.csv"))
exp_asgn = pd.read_csv(os.path.join(BASE, "experiment_assignment.csv"))
stores   = pd.read_csv(os.path.join(BASE, "stores.csv"))
crh_df   = pd.read_csv(os.path.join(BASE, "cost_rider_by_hour.csv"))

with open(os.path.join(BASE, "cost_sheet.json")) as f:
    cs = json.load(f)

GROSS_MARGIN     = cs["gross_margin_on_goods"]                     # 0.22
PACKAGING        = cs["packaging_cost_per_order"]                  # 7.0
NIGHT_STORE_COST = cs["night_store_cost_per_store_per_night_inr"]  # 2300.0

crh = crh_df.set_index("hour")["rider_cost_per_order"].to_dict()

# ── Constants ─────────────────────────────────────────────────────────────────
LAUNCH         = pd.Timestamp("2026-09-28")
last_date      = pd.to_datetime(del_ord["order_date"]).max()
TOTAL_NIGHTS   = (last_date - LAUNCH).days + 1   # 56
N_NIGHT_STORES = int(stores["night_enabled"].sum())  # 16
TOTAL_FIXED_NIGHT_COST = N_NIGHT_STORES * TOTAL_NIGHTS * NIGHT_STORE_COST  # 2,060,800

# ── Build since-launch subsets ────────────────────────────────────────────────
del_ord["order_date_dt"] = pd.to_datetime(del_ord["order_date"])

sl       = del_ord[del_ord["since_launch"] == True].copy()
sl_night = sl[(sl["hour"] >= 0) & (sl["hour"] < 4)].copy()
sl_day   = sl[(sl["hour"] >= 4)].copy()

# Week number relative to launch (1-indexed)
for df in [sl, sl_night, sl_day]:
    df["week_num"] = ((df["order_date_dt"] - LAUNCH).dt.days // 7 + 1).astype(int)

print(f"  Since-launch delivered : {len(sl):,}")
print(f"    Night orders         : {len(sl_night):,}  "
      f"(weeks {sl_night['week_num'].min()}-{sl_night['week_num'].max()})")
print(f"    Day orders           : {len(sl_day):,}")
print(f"  Total calendar nights  : {TOTAL_NIGHTS}")
print(f"  Night-enabled stores   : {N_NIGHT_STORES}")
print()

# ── Rider cost ────────────────────────────────────────────────────────────────
sl_night["rider_cost"] = sl_night["hour"].map(crh)
sl_day  ["rider_cost"] = sl_day  ["hour"].map(crh)

# ── Net revenue helper ────────────────────────────────────────────────────────
def net_rev(df):
    """Net revenue = 22% of (GMV - discount) + delivery_fee"""
    return GROSS_MARGIN * (df["gmv"] - df["discount"]) + df["delivery_fee"]

# ── Night store cost: per store x calendar-night cell ────────────────────────
# Rs 2,300 split equally across all night orders at that store on that date.
# Night-disabled stores carry Rs 0.
night_store_ids = set(stores.loc[stores["night_enabled"], "store_id"])

cell_counts = (
    sl_night[sl_night["store_id"].isin(night_store_ids)]
    .groupby(["store_id", "order_date"])["order_id"]
    .count()
    .rename("orders_in_cell")
    .reset_index()
)
cell_counts["night_store_cost_per_order"] = NIGHT_STORE_COST / cell_counts["orders_in_cell"]

sl_night = sl_night.merge(
    cell_counts[["store_id", "order_date", "night_store_cost_per_order"]],
    on=["store_id", "order_date"], how="left"
)
sl_night["night_store_cost_per_order"] = sl_night["night_store_cost_per_order"].fillna(0.0)

# ── Per-order contribution margin ─────────────────────────────────────────────
sl_night["cm_per_order"] = (
    net_rev(sl_night)
    - sl_night["rider_cost"]
    - PACKAGING
    - sl_night["night_store_cost_per_order"]
)
sl_day["cm_per_order"] = net_rev(sl_day) - sl_day["rider_cost"] - PACKAGING

# ── Join experiment groups ────────────────────────────────────────────────────
exp_map      = exp_asgn[["customer_id", "experiment_group"]].drop_duplicates("customer_id")
sl_night_exp = sl_night.merge(exp_map, on="customer_id", how="inner")
sl_day_exp   = sl_day  .merge(exp_map, on="customer_id", how="inner")

print(f"  Night orders matched to experiment : {len(sl_night_exp):,}")
print(f"  Day   orders matched to experiment : {len(sl_day_exp):,}")
print()

# ── Assigned group sizes ──────────────────────────────────────────────────────
n_ctrl  = int((exp_map["experiment_group"] == "control")      .sum())
n_freed = int((exp_map["experiment_group"] == "free_delivery").sum())


# ════════════════════════════════════════════════════════════════════════════
# SECTION 1 — OVERALL EXPERIMENT COMPARISON
# ════════════════════════════════════════════════════════════════════════════
print("=" * 68)
print("SECTION 1 - OVERALL EXPERIMENT COMPARISON")
print("=" * 68)

def overall_metrics(group_name, n_asgn, night_df):
    n_cust_night  = night_df["customer_id"].nunique()
    conv_rate     = round(n_cust_night / n_asgn * 100, 2)
    total_orders  = len(night_df)
    orders_p_user = round(total_orders / n_asgn, 4)
    avg_gmv       = round(night_df["gmv"].mean(), 2)
    total_cm      = night_df["cm_per_order"].sum()
    avg_cm        = round(total_cm / max(total_orders, 1), 2)
    return {
        "experiment_group"           : group_name,
        "assigned_customers"         : n_asgn,
        "customers_with_night_order" : n_cust_night,
        "night_conversion_rate_pct"  : conv_rate,
        "total_night_orders"         : total_orders,
        "night_orders_per_assigned"  : orders_p_user,
        "avg_night_gmv_per_order"    : avg_gmv,
        "avg_cm_per_night_order"     : avg_cm,
        "total_night_cm"             : round(total_cm, 2),
    }

ctrl_night  = sl_night_exp[sl_night_exp["experiment_group"] == "control"]
freed_night = sl_night_exp[sl_night_exp["experiment_group"] == "free_delivery"]

row_ctrl  = overall_metrics("control",       n_ctrl,  ctrl_night)
row_freed = overall_metrics("free_delivery", n_freed, freed_night)

overall_df = pd.DataFrame([row_ctrl, row_freed])

rate_ctrl  = row_ctrl ["night_orders_per_assigned"]
rate_freed = row_freed["night_orders_per_assigned"]
lift_pct   = round((rate_freed - rate_ctrl) / rate_ctrl * 100, 2) if rate_ctrl > 0 else np.nan
overall_df["pct_lift_vs_control"] = [0.0, lift_pct]

# Save
overall_path = os.path.join(CLEANED, "experiment_overall_comparison.csv")
overall_df.to_csv(overall_path, index=False)
print(f"Saved: {overall_path}\n")

# Print table
CW = 36
print(f"  {'Metric':<{CW}}  {'Control':>14}  {'Free-delivery':>14}  {'Lift':>8}")
print(f"  {'-'*CW}  {'-'*14}  {'-'*14}  {'-'*8}")

rows_to_print = [
    ("Assigned customers",             "assigned_customers",         ",d",    ",d",   ""),
    ("Customers with >=1 night order", "customers_with_night_order", ",d",    ",d",   ""),
    ("Night conversion rate (%)",      "night_conversion_rate_pct",  ".2f",   ".2f",  ""),
    ("Total night orders",             "total_night_orders",         ",d",    ",d",   ""),
    ("Night orders / assigned user",   "night_orders_per_assigned",  ".4f",   ".4f",  f"{lift_pct:+.2f}%"),
    ("Avg GMV per night order (Rs)",   "avg_night_gmv_per_order",    ",.2f",  ",.2f", ""),
    ("Avg CM per night order (Rs)",    "avg_cm_per_night_order",     ",.2f",  ",.2f", ""),
    ("Total night CM (Rs)",            "total_night_cm",             ",.2f",  ",.2f", ""),
]
for label, key, fc, ff, lift_str in rows_to_print:
    vc = row_ctrl [key]
    vf = row_freed[key]
    print(f"  {label:<{CW}}  {format(vc, fc):>14}  {format(vf, ff):>14}  {lift_str:>8}")

print(f"\n  Total fixed night store cost (16 stores x {TOTAL_NIGHTS} nights): "
      f"Rs {TOTAL_FIXED_NIGHT_COST:,.0f}")
print("  Night store cost method: allocated per store x calendar-night cell.")
print()


# ════════════════════════════════════════════════════════════════════════════
# SECTION 2 — WEEKLY NOVELTY-EFFECT ANALYSIS
# ════════════════════════════════════════════════════════════════════════════
print("=" * 68)
print("SECTION 2 - WEEKLY NOVELTY-EFFECT ANALYSIS")
print("=" * 68)

weeks_sorted = sorted(sl_night_exp["week_num"].unique())
weekly_rows  = []

for wk in weeks_sorted:
    wk_night = sl_night_exp[sl_night_exp["week_num"] == wk]
    wk_start = LAUNCH + pd.Timedelta(days=(wk - 1) * 7)
    wk_end   = wk_start + pd.Timedelta(days=6)

    for grp_name, n_grp in [("control", n_ctrl), ("free_delivery", n_freed)]:
        grp_wk = wk_night[wk_night["experiment_group"] == grp_name]
        weekly_rows.append({
            "week_num"                 : wk,
            "week_start"               : str(wk_start.date()),
            "week_end"                 : str(wk_end.date()),
            "experiment_group"         : grp_name,
            "assigned_customers"       : n_grp,
            "night_orders"             : len(grp_wk),
            "active_customers"         : grp_wk["customer_id"].nunique(),
            "night_orders_per_assigned": round(len(grp_wk) / n_grp, 4),
        })

weekly_df = pd.DataFrame(weekly_rows)

# Pivot for lift calculation
wp = weekly_df.pivot_table(
    index=["week_num", "week_start", "week_end"],
    columns="experiment_group",
    values=["night_orders", "active_customers",
            "night_orders_per_assigned", "assigned_customers"],
    aggfunc="first"
).reset_index()

wp.columns = [
    "_".join(str(c) for c in col).strip("_") if isinstance(col, tuple) else col
    for col in wp.columns
]

wp["weekly_lift_pct"] = (
    (wp["night_orders_per_assigned_free_delivery"] -
     wp["night_orders_per_assigned_control"]) /
    wp["night_orders_per_assigned_control"].replace(0, np.nan) * 100
).round(2)

# Trend direction via linear slope of weekly lift
lifts = wp["weekly_lift_pct"].dropna().values
if len(lifts) >= 2:
    slope = np.polyfit(range(len(lifts)), lifts, 1)[0]
    if   slope >  0.5: trend = "INCREASING  - effect growing over time"
    elif slope < -0.5: trend = "DECREASING  - novelty effect fading"
    else:              trend = "STABLE      - effect relatively constant"
else:
    trend = "INSUFFICIENT WEEKS TO DETERMINE TREND"

wp["trend_note"] = trend

# Save long-form weekly CSV
weekly_path = os.path.join(CLEANED, "experiment_weekly_effect.csv")
weekly_df.to_csv(weekly_path, index=False)
print(f"Saved: {weekly_path}\n")

# Print weekly table
print(f"  {'Wk':<4} {'Period':<23} "
      f"{'Ctrl ord/user':>14} {'FD ord/user':>12} {'Lift%':>7} "
      f"{'Ctrl orders':>12} {'FD orders':>10}")
print(f"  {'-'*4} {'-'*23} {'-'*14} {'-'*12} {'-'*7} {'-'*12} {'-'*10}")

for _, row in wp.iterrows():
    ctrl_r  = row.get("night_orders_per_assigned_control", 0)
    fd_r    = row.get("night_orders_per_assigned_free_delivery", 0)
    ctrl_o  = int(row.get("night_orders_control", 0))
    fd_o    = int(row.get("night_orders_free_delivery", 0))
    lift    = row.get("weekly_lift_pct", np.nan)
    l_str   = f"{lift:+.1f}%" if not np.isnan(lift) else "n/a"
    period  = f"{row['week_start']} to {row['week_end']}"
    print(f"  {int(row['week_num']):<4} {period:<23} "
          f"{ctrl_r:>14.4f} {fd_r:>12.4f} {l_str:>7} "
          f"{ctrl_o:>12,} {fd_o:>10,}")

print(f"\n  Overall trend  : {trend}")
print(f"  Denominator    : all assigned customers each week "
      f"(control={n_ctrl:,}, free_delivery={n_freed:,})")
print()


# ════════════════════════════════════════════════════════════════════════════
# SECTION 3 — DAYTIME BEHAVIOUR ANALYSIS
# ════════════════════════════════════════════════════════════════════════════
print("=" * 68)
print("SECTION 3 - DAYTIME BEHAVIOUR ANALYSIS")
print("=" * 68)

# night_user = customer placed >=1 night order since launch (from ecl)
# day_only_user = customer placed 0 night orders since launch
ecl_map = ecl.set_index("customer_id")["night_orders"]

sl_day_exp["night_user_flag"] = (
    sl_day_exp["customer_id"].map(ecl_map).fillna(0).gt(0)
    .map({True: "night_user", False: "day_only_user"})
)

# Day orders per customer grouped by (experiment_group, night_user_flag)
day_by_cust = (
    sl_day_exp
    .groupby(["customer_id", "experiment_group", "night_user_flag"])["order_id"]
    .count().rename("day_orders").reset_index()
)

# Denominator: ALL assigned customers with their segment flags
exp_full = exp_asgn[["customer_id", "experiment_group"]].copy()
exp_full["night_orders_since_launch"] = exp_full["customer_id"].map(ecl_map).fillna(0).astype(int)
exp_full["night_user_flag"] = (
    exp_full["night_orders_since_launch"].gt(0)
    .map({True: "night_user", False: "day_only_user"})
)

denom = (
    exp_full
    .groupby(["experiment_group", "night_user_flag"])["customer_id"]
    .count().rename("assigned_customers").reset_index()
)

day_sum = (
    day_by_cust
    .groupby(["experiment_group", "night_user_flag"])["day_orders"]
    .agg(total_day_orders="sum", customers_with_day_orders="count")
    .reset_index()
)

seg_df = denom.merge(day_sum, on=["experiment_group", "night_user_flag"], how="left")
seg_df["total_day_orders"]          = seg_df["total_day_orders"].fillna(0).astype(int)
seg_df["customers_with_day_orders"] = seg_df["customers_with_day_orders"].fillna(0).astype(int)
seg_df["day_orders_per_assigned_customer"] = (
    seg_df["total_day_orders"] / seg_df["assigned_customers"]
).round(4)
seg_df = seg_df.sort_values(["night_user_flag", "experiment_group"]).reset_index(drop=True)

# Save
seg_path = os.path.join(CLEANED, "experiment_segment_analysis.csv")
seg_df.to_csv(seg_path, index=False)
print(f"Saved: {seg_path}\n")

# Print
print(f"  {'Segment':<15} {'Group':<15} {'Assigned':>9} "
      f"{'Day orders':>11} {'Day ord/cust':>13} {'Cust w/day ord':>15}")
print(f"  {'-'*15} {'-'*15} {'-'*9} {'-'*11} {'-'*13} {'-'*15}")
for _, row in seg_df.iterrows():
    print(f"  {row['night_user_flag']:<15} "
          f"{row['experiment_group']:<15} "
          f"{row['assigned_customers']:>9,} "
          f"{row['total_day_orders']:>11,} "
          f"{row['day_orders_per_assigned_customer']:>13.4f} "
          f"{row['customers_with_day_orders']:>15,}")

nu  = seg_df[seg_df["night_user_flag"] == "night_user"]["day_orders_per_assigned_customer"].mean()
dou = seg_df[seg_df["night_user_flag"] == "day_only_user"]["day_orders_per_assigned_customer"].mean()
print(f"\n  Avg day orders/customer - night users    : {nu:.4f}")
print(f"  Avg day orders/customer - day-only users : {dou:.4f}")
if dou > 0:
    print(f"  Night users place {nu/dou:.2f}x as many day orders as day-only users.")
print()


# ════════════════════════════════════════════════════════════════════════════
# FINAL SUMMARY
# ════════════════════════════════════════════════════════════════════════════
print("=" * 68)
print("EXPERIMENT DEEP DIVE - FINAL SUMMARY")
print("=" * 68)
print()
print("  SECTION 1: OVERALL COMPARISON")
print("  " + "-" * 40)
print(f"  Control        : {n_ctrl:,} assigned | "
      f"{row_ctrl['total_night_orders']:,} night orders | "
      f"{row_ctrl['night_orders_per_assigned']:.4f} orders/user")
print(f"                   Avg GMV Rs {row_ctrl['avg_night_gmv_per_order']:,.2f} | "
      f"Avg CM Rs {row_ctrl['avg_cm_per_night_order']:,.2f}/order | "
      f"Total CM Rs {row_ctrl['total_night_cm']:,.2f}")
print(f"  Free-delivery  : {n_freed:,} assigned | "
      f"{row_freed['total_night_orders']:,} night orders | "
      f"{row_freed['night_orders_per_assigned']:.4f} orders/user")
print(f"                   Avg GMV Rs {row_freed['avg_night_gmv_per_order']:,.2f} | "
      f"Avg CM Rs {row_freed['avg_cm_per_night_order']:,.2f}/order | "
      f"Total CM Rs {row_freed['total_night_cm']:,.2f}")
print(f"  Lift           : {lift_pct:+.2f}%")
print()
print("  SECTION 2: WEEKLY TREND")
print("  " + "-" * 40)
print(f"  Weeks analysed : {len(weeks_sorted)}")
print(f"  Trend          : {trend}")
print()
print("  SECTION 3: DAYTIME BEHAVIOUR")
print("  " + "-" * 40)
print(f"  Night users    : {nu:.4f} day orders/customer")
print(f"  Day-only users : {dou:.4f} day orders/customer")
if dou > 0:
    print(f"  Ratio          : {nu/dou:.2f}x  (night users are more active overall)")
print()
print("  OUTPUT FILES")
print("  " + "-" * 40)
print("  Cleaned_Data/experiment_overall_comparison.csv")
print("  Cleaned_Data/experiment_weekly_effect.csv")
print("  Cleaned_Data/experiment_segment_analysis.csv")
print()
