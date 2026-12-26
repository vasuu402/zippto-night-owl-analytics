"""
Zippto Night Owl — Answer all 12 business questions
=====================================================
Version 2 — corrected per audit:
  • Q11  : UTC count from raw orders.csv BEFORE any cleaning
  • Q12  : customer-level frequency table (one row per assigned customer,
           zeros included); bootstrap CI; permutation test; correct
           customer-matching language
  • Rand  check: all assigned customers incl zero-order; explained correctly

Input  : orders.csv                              (project root — raw, unmodified)
         Cleaned_Data/cleaned_delivered_orders.csv
         Cleaned_Data/cleaned_refunds.csv
         Cleaned_Data/data_quality_summary.csv
         experiment_assignment.csv               (project root)
         customers.csv                           (project root)
         cost_rider_by_hour.csv                  (project root)
         cost_sheet.json                         (project root)
         stores.csv                              (project root)

Output : Cleaned_Data/answers_12_questions.csv
         Cleaned_Data/analysis_report.txt
         Cleaned_Data/experiment_customer_level.csv

Rules (from questions.md)
  Night        = hour >= 0 AND hour < 4  (IST)
  Day          = hour >= 4
  Since launch = since_launch == True  (on or after 28 Sep 2026 00:00 IST)
  Delivered    = cleaned_delivered_orders.csv rows
  Refunds      = cleaned_refunds.csv rows
"""

# ── 0. Imports ──────────────────────────────────────────────────────────────
import os, json, warnings
import numpy  as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")
rng = np.random.default_rng(seed=42)   # reproducible bootstrap / permutation

# ── 1. Paths ─────────────────────────────────────────────────────────────────
BASE    = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED = os.path.join(BASE, "Cleaned_Data")

# ── 2. Load files ─────────────────────────────────────────────────────────────
print("Loading data files …")

raw_orders = pd.read_csv(os.path.join(BASE, "orders.csv"))          # raw, never modified
del_orders = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
refunds    = pd.read_csv(os.path.join(CLEANED, "cleaned_refunds.csv"))
quality    = pd.read_csv(os.path.join(CLEANED, "data_quality_summary.csv"))
exp        = pd.read_csv(os.path.join(BASE, "experiment_assignment.csv"))
customers  = pd.read_csv(os.path.join(BASE, "customers.csv"))
stores     = pd.read_csv(os.path.join(BASE, "stores.csv"))

crh = (pd.read_csv(os.path.join(BASE, "cost_rider_by_hour.csv"))
         .set_index("hour")["rider_cost_per_order"]
         .to_dict())

with open(os.path.join(BASE, "cost_sheet.json")) as f:
    cost_sheet = json.load(f)

GROSS_MARGIN     = cost_sheet["gross_margin_on_goods"]                    # 0.22
PACKAGING_COST   = cost_sheet["packaging_cost_per_order"]                 # 7.0
NIGHT_STORE_COST = cost_sheet["night_store_cost_per_store_per_night_inr"] # 2300.0

print(f"  Raw orders (original file)  : {len(raw_orders):,}")
print(f"  Cleaned delivered orders    : {len(del_orders):,}")
print(f"  Cleaned refund rows         : {len(refunds):,}")
print(f"  Experiment assignments      : {len(exp):,}")
print()

# ── 3. Shared filters ─────────────────────────────────────────────────────────
sl       = del_orders[del_orders["since_launch"] == True].copy()
sl_night = sl[(sl["hour"] >= 0) & (sl["hour"] < 4)].copy()
sl_day   = sl[(sl["hour"] >= 4)].copy()

sl_ref       = refunds[refunds["since_launch"] == True].copy()
sl_ref_night = sl_ref[(sl_ref["hour"] >= 0) & (sl_ref["hour"] < 4)].copy()
sl_ref_day   = sl_ref[(sl_ref["hour"] >= 4)].copy()

print(f"Since-launch delivered : {len(sl):,}")
print(f"  Night orders         : {len(sl_night):,}")
print(f"  Day orders           : {len(sl_day):,}")
print(f"Since-launch refunds   : {len(sl_ref):,}")
print()

# ── 4. Rider cost ─────────────────────────────────────────────────────────────
def add_rider_cost(df):
    df = df.copy()
    df["rider_cost"] = df["hour"].map(crh)
    return df

sl       = add_rider_cost(sl)
sl_night = add_rider_cost(sl_night)
sl_day   = add_rider_cost(sl_day)

# ── 5. Net revenue helper ─────────────────────────────────────────────────────
def net_revenue(df):
    """Net revenue = 22% of (GMV - discount) + delivery_fee"""
    return GROSS_MARGIN * (df["gmv"] - df["discount"]) + df["delivery_fee"]

# ── 6. Night store fixed cost ─────────────────────────────────────────────────
# Every night-enabled store incurs Rs 2,300 for EVERY calendar night from
# launch through the last dataset date, including nights with zero orders.
night_enabled_stores = stores[stores["night_enabled"] == True]["store_id"].tolist()
last_date            = pd.to_datetime(del_orders["order_date"]).max()
launch_date          = pd.Timestamp("2026-09-28")
total_nights         = (last_date - launch_date).days + 1
total_fixed_night_cost = len(night_enabled_stores) * total_nights * NIGHT_STORE_COST

print(f"Night-enabled stores  : {len(night_enabled_stores)}")
print(f"Launch date           : {launch_date.date()}")
print(f"Last dataset date     : {last_date.date()}")
print(f"Total calendar nights : {total_nights}")
print(f"Total fixed night cost: Rs {total_fixed_night_cost:,.2f}")
print()

# ── 7. Contribution margin helper ─────────────────────────────────────────────
def contribution_margin(df, fixed_cost=0):
    rev      = net_revenue(df).sum()
    rider    = df["rider_cost"].sum()
    pack     = PACKAGING_COST * len(df)
    total_cm = rev - rider - pack - fixed_cost
    per_cm   = total_cm / len(df) if len(df) > 0 else np.nan
    return total_cm, per_cm

# ── 8. Bootstrap CI helper ────────────────────────────────────────────────────
def bootstrap_ci(a, b, n_boot=10_000, ci=95):
    """
    Bootstrap 95% CI on the difference in means (mean(b) - mean(a)).
    a, b are 1-D numpy arrays of per-customer values.
    Returns (observed_diff, ci_low, ci_high).
    """
    obs_diff = b.mean() - a.mean()
    boot_diffs = np.empty(n_boot)
    for i in range(n_boot):
        s_a = rng.choice(a, size=len(a), replace=True)
        s_b = rng.choice(b, size=len(b), replace=True)
        boot_diffs[i] = s_b.mean() - s_a.mean()
    alpha = (100 - ci) / 2
    lo = np.percentile(boot_diffs, alpha)
    hi = np.percentile(boot_diffs, 100 - alpha)
    return obs_diff, lo, hi

# ── 9. Permutation test helper ────────────────────────────────────────────────
def permutation_test(a, b, n_perm=10_000):
    """
    Two-sided permutation test on the difference in means.
    Returns (observed_diff, p_value).
    """
    obs_diff = b.mean() - a.mean()
    combined = np.concatenate([a, b])
    n_b      = len(b)
    count    = 0
    for _ in range(n_perm):
        rng.shuffle(combined)
        perm_diff = combined[:n_b].mean() - combined[n_b:].mean()
        if abs(perm_diff) >= abs(obs_diff):
            count += 1
    return obs_diff, count / n_perm

# ════════════════════════════════════════════════════════════════════════════════
#  ANSWERS
# ════════════════════════════════════════════════════════════════════════════════
answers = []
report  = []

def rec(q, metric, value):
    answers.append({"Question": q, "Metric": metric, "Value": str(value)})

def rpt(*lines):
    for line in lines:
        report.append(line)

rpt("=" * 72,
    "ZIPPTO NIGHT OWL — 12-QUESTION ANALYSIS REPORT  (v2 corrected)",
    "=" * 72, "")

# ────────────────────────────────────────────────────────────────────────────
# Q1: Total delivered orders after cleaning (all 16 weeks)
# ────────────────────────────────────────────────────────────────────────────
q1 = len(del_orders)
rec("Q1", "Total cleaned delivered orders (all 16 weeks)", q1)
rpt("Q1 — Total delivered orders after cleaning (all 16 weeks)",
    "-" * 60,
    f"  Delivered orders : {q1:,}",
    "  Source: cleaned_delivered_orders.csv row count",
    "")

# ────────────────────────────────────────────────────────────────────────────
# Q2: Net GMV by city since launch, ranked
# ────────────────────────────────────────────────────────────────────────────
del_gmv = sl.groupby("city")["gmv"].sum().rename("delivered_gmv")
ref_gmv = sl_ref.groupby("city")["gmv"].sum().rename("refund_gmv")
q2 = pd.concat([del_gmv, ref_gmv], axis=1).fillna(0)
q2["net_gmv"] = q2["delivered_gmv"] + q2["refund_gmv"]
q2 = q2.sort_values("net_gmv", ascending=False).reset_index()
q2["rank"] = range(1, len(q2) + 1)

for _, row in q2.iterrows():
    rec("Q2", f"Net GMV since launch — {row['city']} (Rank {int(row['rank'])})",
        f"Rs {row['net_gmv']:,.2f}")

rpt("Q2 — Net GMV by city since launch (ranked)", "-" * 60)
for _, row in q2.iterrows():
    rpt(f"  Rank {int(row['rank'])}: {row['city']:<15}"
        f"  Delivered GMV = Rs {row['delivered_gmv']:>14,.2f}"
        f"  Refund GMV = Rs {row['refund_gmv']:>12,.2f}"
        f"  Net GMV = Rs {row['net_gmv']:>14,.2f}")
rpt("")

# ────────────────────────────────────────────────────────────────────────────
# Q3: Share of night orders since launch
# ────────────────────────────────────────────────────────────────────────────
q3_total = len(sl)
q3_night = len(sl_night)
q3_pct   = round(q3_night / q3_total * 100, 2)
rec("Q3", "Night orders since launch", q3_night)
rec("Q3", "All delivered orders since launch", q3_total)
rec("Q3", "Night share (%)", f"{q3_pct}%")
rpt("Q3 — Night order share since launch", "-" * 60,
    f"  Night orders  : {q3_night:,}",
    f"  Total orders  : {q3_total:,}",
    f"  Night share   : {q3_pct}%", "")

# ────────────────────────────────────────────────────────────────────────────
# Q4: Average GMV — night vs day since launch
# ────────────────────────────────────────────────────────────────────────────
q4_night = round(sl_night["gmv"].mean(), 2)
q4_day   = round(sl_day["gmv"].mean(), 2)
rec("Q4", "Average GMV — night orders since launch", f"Rs {q4_night}")
rec("Q4", "Average GMV — day orders since launch",   f"Rs {q4_day}")
rpt("Q4 — Average order value (GMV) since launch", "-" * 60,
    f"  Night AOV : Rs {q4_night:,.2f}  (n={len(sl_night):,})",
    f"  Day AOV   : Rs {q4_day:,.2f}  (n={len(sl_day):,})", "")

# ────────────────────────────────────────────────────────────────────────────
# Q5: On-time % since launch
# ────────────────────────────────────────────────────────────────────────────
def ontime_pct(df):
    v = df.dropna(subset=["delivered_minutes"])
    return round((v["delivered_minutes"] <= v["promised_minutes"]).sum()
                 / len(v) * 100, 2) if len(v) > 0 else np.nan

q5_night = ontime_pct(sl_night)
q5_day   = ontime_pct(sl_day)
rec("Q5", "On-time % — night orders since launch", f"{q5_night}%")
rec("Q5", "On-time % — day orders since launch",   f"{q5_day}%")
rpt("Q5 — On-time delivery % since launch", "-" * 60,
    f"  Night on-time : {q5_night}%",
    f"  Day on-time   : {q5_day}%", "")

# ────────────────────────────────────────────────────────────────────────────
# Q6: Contribution margin per order — night vs day since launch
# ────────────────────────────────────────────────────────────────────────────
total_night_cm, night_cm_po = contribution_margin(sl_night, total_fixed_night_cost)
total_day_cm,   day_cm_po   = contribution_margin(sl_day, 0)
q6_night = round(night_cm_po, 2)
q6_day   = round(day_cm_po, 2)

rec("Q6", "Contribution margin per order — night since launch", f"Rs {q6_night}")
rec("Q6", "Contribution margin per order — day since launch",   f"Rs {q6_day}")
rec("Q6", "Total night contribution margin since launch", f"Rs {round(total_night_cm,2)}")
rec("Q6", "Total day contribution margin since launch",   f"Rs {round(total_day_cm,2)}")
rpt("Q6 — Contribution margin per order since launch", "-" * 60,
    "  Formula : Net Revenue = 0.22*(GMV-discount) + delivery_fee",
    "            CM = Net Revenue - rider_cost - Rs7 packaging - night_store_cost",
    f"  Night store cost : Rs {total_fixed_night_cost:,.2f} / {len(sl_night):,} orders"
    f"  = Rs {total_fixed_night_cost/max(len(sl_night),1):,.4f} per order",
    f"  Night CM/order : Rs {q6_night:,.2f}  (total Rs {total_night_cm:,.2f})",
    f"  Day   CM/order : Rs {q6_day:,.2f}  (total Rs {total_day_cm:,.2f})", "")

# ────────────────────────────────────────────────────────────────────────────
# Q7: City with most negative night CM per night order
# ────────────────────────────────────────────────────────────────────────────
stores_by_city = (stores[stores["night_enabled"] == True]
                  .groupby("city")["store_id"].count()
                  .rename("night_stores"))

city_rows = []
for city, grp in sl_night.groupby("city"):
    n_st     = stores_by_city.get(city, 0)
    c_fixed  = n_st * total_nights * NIGHT_STORE_COST
    t_cm, po = contribution_margin(grp, c_fixed)
    city_rows.append({"city": city, "night_orders": len(grp),
                      "night_stores": n_st, "fixed_cost": c_fixed,
                      "total_cm": round(t_cm, 2), "cm_per_order": round(po, 2)})

q7_df      = pd.DataFrame(city_rows).sort_values("cm_per_order")
worst_city = q7_df.iloc[0]["city"]
worst_cm   = q7_df.iloc[0]["cm_per_order"]

rec("Q7", "City with most negative night CM per order", worst_city)
rec("Q7", f"Night CM per order — {worst_city}", f"Rs {worst_cm}")
rpt("Q7 — City-wise night contribution margin per night order", "-" * 60)
for _, row in q7_df.iterrows():
    rpt(f"  {row['city']:<15} night_orders={row['night_orders']:>6,}  "
        f"night_stores={int(row['night_stores'])}  "
        f"fixed=Rs {row['fixed_cost']:>10,.0f}  "
        f"CM/order=Rs {row['cm_per_order']:>8,.2f}")
rpt(f"\n  WORST CITY : {worst_city}  (Rs {worst_cm:,.2f} per night order)", "")

# ────────────────────────────────────────────────────────────────────────────
# Q8: Night repeat rate since launch
# ────────────────────────────────────────────────────────────────────────────
night_cust         = sl_night.groupby("customer_id")["order_id"].count().rename("night_orders")
total_night_cust   = len(night_cust)
repeat_night_cust  = int((night_cust >= 2).sum())
q8_rate            = round(repeat_night_cust / total_night_cust * 100, 2)

rec("Q8", "Customers with >= 1 night order since launch", total_night_cust)
rec("Q8", "Customers with >= 2 night orders (repeat)",    repeat_night_cust)
rec("Q8", "Night repeat rate (%)",                        f"{q8_rate}%")
rpt("Q8 — Night repeat rate since launch", "-" * 60,
    f"  Customers with >= 1 night order : {total_night_cust:,}",
    f"  Customers with >= 2 night orders: {repeat_night_cust:,}",
    f"  Night repeat rate               : {q8_rate}%", "")

# ────────────────────────────────────────────────────────────────────────────
# Q9: Refund rate — night vs day since launch
# ────────────────────────────────────────────────────────────────────────────
# LIMITATION: Refund rows carry their own order IDs (suffix -R) and cannot
# be matched to the original delivered order. Night/Day classification uses
# the refund row's own IST timestamp — provisional.
del_night_gmv  = sl_night["gmv"].sum()
del_day_gmv    = sl_day["gmv"].sum()
ref_night_gmv  = abs(sl_ref_night["gmv"].sum())
ref_day_gmv    = abs(sl_ref_day["gmv"].sum())
q9_night_rate  = round(ref_night_gmv / del_night_gmv * 100, 2)
q9_day_rate    = round(ref_day_gmv   / del_day_gmv   * 100, 2)

rec("Q9", "Refund rate — night (refunded GMV / delivered GMV %)", f"{q9_night_rate}%")
rec("Q9", "Refund rate — day (refunded GMV / delivered GMV %)",   f"{q9_day_rate}%")
rec("Q9", "LIMITATION", "Classified by refund-row timestamp (provisional); order IDs do not overlap")
rpt("Q9 — Refund rate since launch", "-" * 60,
    "  LIMITATION: Refund rows carry separate IDs (e.g. O0306630-R).",
    "    Night/Day is based on the refund row's own IST timestamp — provisional.",
    f"  Night  delivered GMV : Rs {del_night_gmv:>14,.2f}",
    f"  Night  refunded GMV  : Rs {ref_night_gmv:>14,.2f}",
    f"  Night  refund rate   : {q9_night_rate}%",
    f"  Day    delivered GMV : Rs {del_day_gmv:>14,.2f}",
    f"  Day    refunded GMV  : Rs {ref_day_gmv:>14,.2f}",
    f"  Day    refund rate   : {q9_day_rate}%", "")

# ────────────────────────────────────────────────────────────────────────────
# Q10: Duplicate rows removed
# ────────────────────────────────────────────────────────────────────────────
quality_dict  = dict(zip(quality["Metric"], quality["Value"]))
q10_reported  = int(quality_dict.get("Duplicate rows removed", 0))
q10_expected  = 3702
q10_match     = "YES" if q10_reported == q10_expected else "NO — check cleaning step"

rec("Q10", "Duplicate rows removed (from cleaning summary)", q10_reported)
rec("Q10", "Expected per instructions",                      q10_expected)
rec("Q10", "Match",                                          q10_match)
rpt("Q10 — Duplicate rows removed", "-" * 60,
    f"  Reported in data_quality_summary.csv : {q10_reported:,}",
    f"  Expected per project instructions    : {q10_expected:,}",
    f"  Match                                : {q10_match}", "")

# ────────────────────────────────────────────────────────────────────────────
# Q11: Raw UTC rows — counted from original orders.csv BEFORE any cleaning
# ────────────────────────────────────────────────────────────────────────────
# This is the definitive count. We load the raw file and count
# source_system == 'legacy_pos' before deduplication, test-order
# exclusion or any other transformation.
q11_utc = int((raw_orders["source_system"] == "legacy_pos").sum())

rec("Q11", "Raw UTC rows (source_system == legacy_pos)", q11_utc)
rec("Q11", "Source", "orders.csv — raw, before deduplication or cleaning")
rpt("Q11 — Raw rows with UTC timestamps", "-" * 60,
    "  Counted directly from orders.csv (original file, unmodified).",
    "  source_system == 'legacy_pos' rows carry UTC timestamps.",
    "  These were converted to IST (+05:30) during cleaning.",
    f"  Raw UTC row count : {q11_utc:,}", "")

# ────────────────────────────────────────────────────────────────────────────
# Q12: Experiment — night orders per assigned user, % lift, bootstrap CI,
#      permutation test, customer matching verification
# ────────────────────────────────────────────────────────────────────────────

print("Q12: Building customer-level experiment table …")

exp_clean = exp[["customer_id", "experiment_group"]].drop_duplicates("customer_id")

# ── Customer matching verification ───────────────────────────────────────
# Every experiment customer ID must exist in customers.csv.
# Every order customer ID must exist in both customers.csv and experiment table.
cust_ids  = set(customers["customer_id"])
exp_ids   = set(exp_clean["customer_id"])
ord_ids   = set(sl["customer_id"].unique())          # since-launch orders

exp_not_in_cust  = len(exp_ids  - cust_ids)          # should be 0
ord_not_in_exp   = len(ord_ids  - exp_ids)            # should be 0
ord_not_in_cust  = len(ord_ids  - cust_ids)           # should be 0

# ── Customer-level table: one row per assigned customer ───────────────────
# Count since-launch NIGHT delivered orders per customer.
# Customers who placed zero night orders get 0, not NaN.
night_counts = (sl_night.groupby("customer_id")["order_id"]
                .count()
                .rename("night_orders")
                .reset_index())

# Left-join so every assigned customer is kept (zero-order customers included)
cust_level = exp_clean.merge(night_counts, on="customer_id", how="left")
cust_level["night_orders"] = cust_level["night_orders"].fillna(0).astype(int)

# Flag customers with zero night orders (assigned but did not use the feature)
cust_level["zero_night_orders"] = (cust_level["night_orders"] == 0).astype(int)

# Save experiment customer-level file
exp_cust_path = os.path.join(CLEANED, "experiment_customer_level.csv")
cust_level.to_csv(exp_cust_path, index=False)
print(f"  Saved: {exp_cust_path}")

# ── Group arrays for statistics ───────────────────────────────────────────
ctrl_arr  = cust_level.loc[cust_level["experiment_group"] == "control",
                            "night_orders"].values.astype(float)
freed_arr = cust_level.loc[cust_level["experiment_group"] == "free_delivery",
                            "night_orders"].values.astype(float)

n_ctrl   = len(ctrl_arr)
n_freed  = len(freed_arr)
mean_ctrl  = ctrl_arr.mean()
mean_freed = freed_arr.mean()
pct_lift   = round((mean_freed - mean_ctrl) / mean_ctrl * 100, 2) if mean_ctrl > 0 else np.nan

zero_ctrl  = int((ctrl_arr  == 0).sum())
zero_freed = int((freed_arr == 0).sum())

# ── Bootstrap 95% CI on the difference in means ──────────────────────────
print("  Running bootstrap CI (10,000 resamples) …")
obs_diff, ci_lo, ci_hi = bootstrap_ci(ctrl_arr, freed_arr, n_boot=10_000)

# ── Permutation test on difference in mean night-order counts ────────────
print("  Running permutation test (10,000 permutations) …")
_, perm_p = permutation_test(ctrl_arr, freed_arr, n_perm=10_000)

# ── Randomisation balance check ───────────────────────────────────────────
# Use ALL assigned customers (including zero-order customers).
# Metric: total pre-launch GMV per customer.
pre_launch_gmv = (del_orders[del_orders["since_launch"] == False]
                  .groupby("customer_id")["gmv"]
                  .sum()
                  .rename("pre_gmv")
                  .reset_index())

rand_check = exp_clean.merge(pre_launch_gmv, on="customer_id", how="left")
rand_check["pre_gmv"] = rand_check["pre_gmv"].fillna(0.0)

ctrl_pre  = rand_check.loc[rand_check["experiment_group"] == "control",  "pre_gmv"].values
freed_pre = rand_check.loc[rand_check["experiment_group"] == "free_delivery", "pre_gmv"].values

mean_ctrl_pre  = ctrl_pre.mean()
mean_freed_pre = freed_pre.mean()
diff_pre       = mean_freed_pre - mean_ctrl_pre

_, ci_lo_pre, ci_hi_pre = bootstrap_ci(ctrl_pre, freed_pre, n_boot=10_000)
_, p_rand = permutation_test(ctrl_pre, freed_pre, n_perm=10_000)

# ── Record answers ────────────────────────────────────────────────────────
rec("Q12", "Control group — assigned customers",              n_ctrl)
rec("Q12", "Free-delivery group — assigned customers",        n_freed)
rec("Q12", "Night orders since launch — control total",       int(ctrl_arr.sum()))
rec("Q12", "Night orders since launch — free_delivery total", int(freed_arr.sum()))
rec("Q12", "Mean night orders per assigned user — control",   round(mean_ctrl, 4))
rec("Q12", "Mean night orders per assigned user — free_del",  round(mean_freed, 4))
rec("Q12", "Percentage lift",                                 f"{pct_lift}%")
rec("Q12", "Customers with zero night orders — control",      zero_ctrl)
rec("Q12", "Customers with zero night orders — free_delivery",zero_freed)
rec("Q12", "Observed difference in means (free_del - ctrl)",  round(obs_diff, 4))
rec("Q12", "Bootstrap 95% CI lower bound",                    round(ci_lo, 4))
rec("Q12", "Bootstrap 95% CI upper bound",                    round(ci_hi, 4))
rec("Q12", "Permutation test p-value (two-sided)",            round(perm_p, 4))
rec("Q12", "Statistically significant (p < 0.05)",            "YES" if perm_p < 0.05 else "NO")
# Customer matching
rec("Q12", "Exp IDs not found in customers.csv",              exp_not_in_cust)
rec("Q12", "Order customer IDs not in experiment table",      ord_not_in_exp)
rec("Q12", "Order customer IDs not in customers.csv",         ord_not_in_cust)
# Randomisation check
rec("Q12", "Pre-launch GMV mean — control",                   round(mean_ctrl_pre, 2))
rec("Q12", "Pre-launch GMV mean — free_delivery",             round(mean_freed_pre, 2))
rec("Q12", "Pre-launch GMV difference (free_del - ctrl)",     round(diff_pre, 2))
rec("Q12", "Rand check bootstrap 95% CI",                     f"[{round(ci_lo_pre,2)}, {round(ci_hi_pre,2)}]")
rec("Q12", "Rand check permutation p-value",                  round(p_rand, 4))
rec("Q12", "Rand check: groups balanced (p > 0.05)",          "YES" if p_rand > 0.05 else "INVESTIGATE")

rpt("Q12 — Experiment: night orders per assigned customer", "-" * 60,
    "  Method: one row per assigned customer; zero-order customers included.",
    "  Metric: mean night delivered orders since launch per assigned user.",
    "",
    f"  Control group assigned users      : {n_ctrl:,}",
    f"  Free-delivery group assigned users: {n_freed:,}",
    "",
    f"  Total night orders — control      : {int(ctrl_arr.sum()):,}",
    f"  Total night orders — free_delivery: {int(freed_arr.sum()):,}",
    "",
    f"  Mean night orders/user — control  : {mean_ctrl:.4f}",
    f"  Mean night orders/user — free_del : {mean_freed:.4f}",
    f"  Percentage lift                   : {pct_lift}%",
    "",
    f"  Customers with ZERO night orders:",
    f"    Control      : {zero_ctrl:,}  ({zero_ctrl/n_ctrl*100:.1f}%)",
    f"    Free-delivery: {zero_freed:,}  ({zero_freed/n_freed*100:.1f}%)",
    "",
    "  Significance test: two-sided permutation test on difference in means",
    "  (order-frequency metric; not a proportion z-test)",
    f"    Observed difference : {obs_diff:.4f} orders/user",
    f"    Bootstrap 95% CI    : [{ci_lo:.4f}, {ci_hi:.4f}]",
    f"    Permutation p-value : {perm_p:.4f}",
    f"    Significant (p<0.05): {'YES' if perm_p < 0.05 else 'NO'}",
    "",
    "  Customer matching verification:",
    f"    Experiment IDs not in customers.csv : {exp_not_in_cust}  (expected 0)",
    f"    Order IDs not in experiment table   : {ord_not_in_exp}  (expected 0)",
    f"    Order IDs not in customers.csv      : {ord_not_in_cust}  (expected 0)",
    "",
    "  Randomisation balance check (pre-launch GMV per customer,",
    "  all 42,000 assigned customers, zero-order customers included):",
    f"    Mean pre-launch GMV — control      : Rs {mean_ctrl_pre:,.2f}",
    f"    Mean pre-launch GMV — free_delivery: Rs {mean_freed_pre:,.2f}",
    f"    Difference                         : Rs {diff_pre:,.2f}",
    f"    Bootstrap 95% CI on difference     : [Rs {ci_lo_pre:,.2f}, Rs {ci_hi_pre:,.2f}]",
    f"    Permutation p-value (two-sided)    : {p_rand:.4f}",
    f"    Balanced (p > 0.05)               : {'YES' if p_rand > 0.05 else 'INVESTIGATE'}",
    "",
    "  INTERPRETATION OF BALANCE CHECK:",
    "    A p-value below 0.05 means the observed pre-launch GMV difference",
    "    is unlikely under a perfectly balanced randomisation, and warrants",
    "    investigation. It does NOT automatically prove the randomisation",
    "    failed. With 42,000 customers the test is highly powered; small",
    "    absolute differences can produce low p-values even when the groups",
    "    are operationally comparable. Examine the absolute difference and",
    "    the CI alongside the p-value before drawing conclusions.",
    "")

# ════════════════════════════════════════════════════════════════════════════════
#  MISSING VALUES REPORT
# ════════════════════════════════════════════════════════════════════════════════
rpt("=" * 72, "MISSING VALUE REPORT (cleaned_delivered_orders.csv)", "=" * 72)
for col in del_orders.columns:
    n = del_orders[col].isna().sum()
    if n > 0:
        rpt(f"  {col:<35} {n:>8,} nulls  ({n/len(del_orders)*100:.2f}%)")
rpt("")

# ════════════════════════════════════════════════════════════════════════════════
#  SAVE OUTPUTS
# ════════════════════════════════════════════════════════════════════════════════
answers_df   = pd.DataFrame(answers)
answers_path = os.path.join(CLEANED, "answers_12_questions.csv")
answers_df.to_csv(answers_path, index=False)
print(f"\nSaved: {answers_path}")

report_path = os.path.join(CLEANED, "analysis_report.txt")
with open(report_path, "w", encoding="utf-8") as f:
    f.write("\n".join(report))
print(f"Saved: {report_path}")
print(f"Saved: {exp_cust_path}")

# ════════════════════════════════════════════════════════════════════════════════
#  PRINT SUMMARY TABLE
# ════════════════════════════════════════════════════════════════════════════════
print()
print("=" * 72)
print("ZIPPTO NIGHT OWL — 12 QUESTIONS SUMMARY  (v2 corrected)")
print("=" * 72)
print(f"{'Q':<5} {'Metric':<56} {'Value'}")
print("-" * 72)
for row in answers:
    print(f"{row['Question']:<5} {row['Metric'][:55]:<56} {row['Value']}")
print("=" * 72)
print("All outputs saved to Cleaned_Data/")
