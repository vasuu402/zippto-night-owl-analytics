# -*- coding: utf-8 -*-
"""
Zippto Night Owl - Prepare Power BI Dashboard Data
====================================================
Reads from:
  Cleaned_Data/cleaned_delivered_orders.csv
  Cleaned_Data/cleaned_refunds.csv
  Cleaned_Data/experiment_weekly_effect.csv
  Cleaned_Data/experiment_overall_comparison.csv
  stores.csv          (project root)
  cost_rider_by_hour.csv (project root)
  cost_sheet.json        (project root)

Writes to PowerBI_Data/:
  dashboard_kpi_summary.csv
  dashboard_city_performance.csv
  dashboard_hourly_performance.csv
  dashboard_experiment_weekly.csv
  dashboard_experiment_comparison.csv
  dashboard_refund_analysis.csv

Also writes:
  PowerBI_Data/DASHBOARD_GUIDE.md

Rules (unchanged from project definitions):
  Night        = hour >= 0 AND hour < 4  (IST)
  Day          = hour >= 4
  Since launch = since_launch == True  (on or after 28 Sep 2026 00:00 IST)
  Net revenue  = 0.22 * (GMV - discount) + delivery_fee
  CM per order = Net revenue - rider_cost - Rs 7 packaging
                 - night_store_cost_per_order (night only, per store x date cell)
  Night store cost = Rs 2,300 per night-enabled store per calendar night,
                     spread equally over all night orders in that store x date cell.

Limitation - refund rows:
  Refund rows carry separate order IDs (suffix -R) and cannot be matched
  to the original delivered order. Night/Day classification of refunds uses
  the refund row's own IST timestamp. This is provisional.

Nothing in Cleaned_Data/ or the project root is modified.
"""

import os, json, sys
import numpy  as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE     = r"c:\Users\vaths\Downloads\zippto night owl project"
CLEANED  = os.path.join(BASE, "Cleaned_Data")
OUT      = os.path.join(BASE, "PowerBI_Data")
os.makedirs(OUT, exist_ok=True)

# ── Cost constants ────────────────────────────────────────────────────────────
with open(os.path.join(BASE, "cost_sheet.json")) as f:
    cs = json.load(f)
GROSS_MARGIN     = cs["gross_margin_on_goods"]                     # 0.22
PACKAGING        = cs["packaging_cost_per_order"]                  # 7.0
NIGHT_STORE_COST = cs["night_store_cost_per_store_per_night_inr"]  # 2300.0

crh = (pd.read_csv(os.path.join(BASE, "cost_rider_by_hour.csv"))
         .set_index("hour")["rider_cost_per_order"].to_dict())

stores = pd.read_csv(os.path.join(BASE, "stores.csv"))
night_store_ids = set(stores.loc[stores["night_enabled"], "store_id"])

LAUNCH       = pd.Timestamp("2026-09-28")

# ── Load source data ──────────────────────────────────────────────────────────
print("Loading source files ...")
del_ord = pd.read_csv(os.path.join(CLEANED, "cleaned_delivered_orders.csv"))
refunds = pd.read_csv(os.path.join(CLEANED, "cleaned_refunds.csv"))
exp_weekly  = pd.read_csv(os.path.join(CLEANED, "experiment_weekly_effect.csv"))
exp_overall = pd.read_csv(os.path.join(CLEANED, "experiment_overall_comparison.csv"))

del_ord["order_date_dt"] = pd.to_datetime(del_ord["order_date"])
refunds["order_date_dt"] = pd.to_datetime(refunds["order_date"])

# ── Shared helpers ────────────────────────────────────────────────────────────
def net_rev(df):
    return GROSS_MARGIN * (df["gmv"] - df["discount"]) + df["delivery_fee"]

def add_costs(df):
    """Add rider_cost and night_store_cost_per_order columns. Works on any subset."""
    df = df.copy()
    df["rider_cost"] = df["hour"].map(crh)

    # Night store cost per order: Rs 2,300 / orders in that store x date cell
    # Only applies to night-enabled stores; everything else gets 0
    night_rows = df[(df["hour"] >= 0) & (df["hour"] < 4) &
                    df["store_id"].isin(night_store_ids)].copy()

    if len(night_rows) > 0:
        cell_counts = (night_rows
                       .groupby(["store_id", "order_date"])["order_id"]
                       .count().rename("cell_n").reset_index())
        cell_counts["nsc"] = NIGHT_STORE_COST / cell_counts["cell_n"]
        night_rows = night_rows.merge(
            cell_counts[["store_id", "order_date", "nsc"]],
            on=["store_id", "order_date"], how="left")
        df = df.merge(
            night_rows[["order_id", "nsc"]].drop_duplicates("order_id"),
            on="order_id", how="left")
    else:
        df["nsc"] = 0.0

    df["nsc"] = df["nsc"].fillna(0.0)
    df["cm_per_order"] = net_rev(df) - df["rider_cost"] - PACKAGING - df["nsc"]
    return df

def ontime_pct(df):
    v = df.dropna(subset=["delivered_minutes"])
    if len(v) == 0:
        return np.nan
    return round((v["delivered_minutes"] <= v["promised_minutes"]).sum() / len(v) * 100, 2)

# Add cost columns to full delivered set
del_ord = add_costs(del_ord)

# Convenience subsets
sl      = del_ord[del_ord["since_launch"] == True].copy()
sl_night= sl[(sl["hour"] >= 0) & (sl["hour"] < 4)].copy()
sl_day  = sl[(sl["hour"] >= 4)].copy()

sl_ref  = refunds[refunds["since_launch"] == True].copy()
sl_ref_night = sl_ref[(sl_ref["hour"] >= 0) & (sl_ref["hour"] < 4)].copy()
sl_ref_day   = sl_ref[(sl_ref["hour"] >= 4)].copy()

# Total fixed night store cost (for KPI display)
last_date    = del_ord["order_date_dt"].max()
total_nights = (last_date - LAUNCH).days + 1
n_night_stores = len(night_store_ids)
total_fixed_night_cost = n_night_stores * total_nights * NIGHT_STORE_COST

created_files = []

# ════════════════════════════════════════════════════════════════════════════
# 1. dashboard_kpi_summary.csv
#    One row per metric - flat wide format for Power BI KPI cards
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_kpi_summary.csv ...")

def safe_div(a, b, pct=False, decimals=2):
    if b == 0 or np.isnan(b):
        return np.nan
    val = a / b
    if pct:
        val *= 100
    return round(val, decimals)

total_del    = len(del_ord)
total_night  = len(sl_night)
total_day    = len(sl_day)
total_sl     = len(sl)

night_share  = safe_div(total_night, total_sl, pct=True)
aov_night    = round(sl_night["gmv"].mean(), 2)
aov_day      = round(sl_day["gmv"].mean(), 2)
ontime_night = ontime_pct(sl_night)
ontime_day   = ontime_pct(sl_day)

total_night_cm = sl_night["cm_per_order"].sum()
total_day_cm   = sl_day["cm_per_order"].sum()
cm_night_per   = safe_div(total_night_cm, total_night, decimals=2)
cm_day_per     = safe_div(total_day_cm,   total_day,   decimals=2)

del_night_gmv  = sl_night["gmv"].sum()
del_day_gmv    = sl_day["gmv"].sum()
ref_night_gmv  = abs(sl_ref_night["gmv"].sum())
ref_day_gmv    = abs(sl_ref_day["gmv"].sum())
refund_rate_night = safe_div(ref_night_gmv, del_night_gmv, pct=True)
refund_rate_day   = safe_div(ref_day_gmv,   del_day_gmv,   pct=True)

kpi_rows = [
    # Deliveries
    ("total_delivered_orders_all_weeks",   total_del,          "count",   "All 16 weeks, cleaned delivered orders"),
    ("since_launch_delivered_orders",      total_sl,           "count",   "On or after 28 Sep 2026"),
    ("since_launch_night_orders",          total_night,        "count",   "Hour 0-3 IST, since launch"),
    ("since_launch_day_orders",            total_day,          "count",   "Hour 4-23 IST, since launch"),
    ("night_order_share_pct",              night_share,        "percent", "Night orders / all since-launch orders"),
    # AOV
    ("aov_night_rs",                       aov_night,          "Rs",      "Avg GMV per night order since launch"),
    ("aov_day_rs",                         aov_day,            "Rs",      "Avg GMV per day order since launch"),
    # On-time
    ("ontime_pct_night",                   ontime_night,       "percent", "Delivered within promised minutes, night"),
    ("ontime_pct_day",                     ontime_day,         "percent", "Delivered within promised minutes, day"),
    # Contribution margin
    ("cm_per_order_night_rs",              cm_night_per,       "Rs",      "After rider, packaging, night store cost"),
    ("cm_per_order_day_rs",                cm_day_per,         "Rs",      "After rider and packaging cost"),
    ("total_cm_night_rs",                  round(total_night_cm, 2), "Rs","Total CM all night orders since launch"),
    ("total_cm_day_rs",                    round(total_day_cm, 2),   "Rs","Total CM all day orders since launch"),
    # Fixed cost context
    ("total_fixed_night_store_cost_rs",    round(total_fixed_night_cost, 2), "Rs",
     f"{n_night_stores} stores x {total_nights} nights x Rs 2300"),
    # Refund rates (provisional)
    ("refund_rate_night_pct",              refund_rate_night,  "percent",
     "PROVISIONAL: classified by refund-row IST timestamp"),
    ("refund_rate_day_pct",                refund_rate_day,    "percent",
     "PROVISIONAL: classified by refund-row IST timestamp"),
]

kpi_df = pd.DataFrame(kpi_rows, columns=["metric", "value", "unit", "note"])
path = os.path.join(OUT, "dashboard_kpi_summary.csv")
kpi_df.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(kpi_df)} rows -> dashboard_kpi_summary.csv")


# ════════════════════════════════════════════════════════════════════════════
# 2. dashboard_city_performance.csv
#    One row per city with night and day side-by-side
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_city_performance.csv ...")

city_rows = []
for city in sorted(sl["city"].unique()):
    cn = sl_night[sl_night["city"] == city]
    cd = sl_day  [sl_day  ["city"] == city]
    rn = sl_ref_night[sl_ref_night["city"] == city]
    rd = sl_ref_day  [sl_ref_day  ["city"] == city]

    n_night_stores_city = stores[(stores["city"] == city) &
                                  (stores["night_enabled"] == True)].shape[0]
    city_fixed = n_night_stores_city * total_nights * NIGHT_STORE_COST
    total_cn_cm = cn["cm_per_order"].sum()
    total_cd_cm = cd["cm_per_order"].sum()

    city_rows.append({
        "city"                       : city,
        "night_orders"               : len(cn),
        "day_orders"                 : len(cd),
        "night_gmv_rs"               : round(cn["gmv"].sum(), 2),
        "day_gmv_rs"                 : round(cd["gmv"].sum(), 2),
        "night_refunded_gmv_rs"      : round(abs(rn["gmv"].sum()), 2),
        "day_refunded_gmv_rs"        : round(abs(rd["gmv"].sum()), 2),
        "night_net_gmv_rs"           : round(cn["gmv"].sum() - abs(rn["gmv"].sum()), 2),
        "day_net_gmv_rs"             : round(cd["gmv"].sum() - abs(rd["gmv"].sum()), 2),
        "night_cm_total_rs"          : round(total_cn_cm, 2),
        "day_cm_total_rs"            : round(total_cd_cm, 2),
        "night_cm_per_order_rs"      : round(safe_div(total_cn_cm, len(cn)), 2),
        "night_enabled_stores"       : n_night_stores_city,
        "night_fixed_store_cost_rs"  : round(city_fixed, 2),
        "night_ontime_pct"           : ontime_pct(cn),
        "day_ontime_pct"             : ontime_pct(cd),
        "night_aov_rs"               : round(cn["gmv"].mean(), 2) if len(cn) > 0 else np.nan,
        "day_aov_rs"                 : round(cd["gmv"].mean(), 2) if len(cd) > 0 else np.nan,
    })

city_df = pd.DataFrame(city_rows)
path = os.path.join(OUT, "dashboard_city_performance.csv")
city_df.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(city_df)} rows -> dashboard_city_performance.csv")


# ════════════════════════════════════════════════════════════════════════════
# 3. dashboard_hourly_performance.csv
#    One row per date x city x hour (since launch, all hours with orders)
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_hourly_performance.csv ...")

# Group at date x city x hour level
grp_cols = ["order_date", "city", "hour", "period"]

hourly_agg = (sl
    .groupby(grp_cols)
    .agg(
        order_count      = ("order_id", "count"),
        gmv_total_rs     = ("gmv",      "sum"),
        cm_total_rs      = ("cm_per_order", "sum"),
        total_orders_valid_time = ("delivered_minutes", "count"),
    )
    .reset_index()
)

# On-time per cell
def cell_ontime(df_sub):
    v = df_sub.dropna(subset=["delivered_minutes"])
    if len(v) == 0:
        return np.nan
    return round((v["delivered_minutes"] <= v["promised_minutes"]).sum() / len(v) * 100, 2)

ontime_per_cell = (sl
    .groupby(grp_cols)
    .apply(cell_ontime, include_groups=False)
    .rename("ontime_pct")
    .reset_index())

hourly_df = hourly_agg.merge(ontime_per_cell, on=grp_cols, how="left")
hourly_df["cm_per_order_rs"] = (hourly_df["cm_total_rs"] /
                                 hourly_df["order_count"]).round(2)
hourly_df["avg_gmv_rs"]      = (hourly_df["gmv_total_rs"] /
                                 hourly_df["order_count"]).round(2)
# Drop the intermediate count column
hourly_df = hourly_df.drop(columns=["total_orders_valid_time"])
hourly_df = hourly_df.sort_values(["order_date", "city", "hour"]).reset_index(drop=True)

path = os.path.join(OUT, "dashboard_hourly_performance.csv")
hourly_df.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(hourly_df)} rows -> dashboard_hourly_performance.csv")


# ════════════════════════════════════════════════════════════════════════════
# 4. dashboard_experiment_weekly.csv
#    Pivoted wide: one row per week with both groups side by side
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_experiment_weekly.csv ...")

ctrl  = exp_weekly[exp_weekly["experiment_group"] == "control"].copy()
freed = exp_weekly[exp_weekly["experiment_group"] == "free_delivery"].copy()

exp_wk = ctrl[["week_num", "week_start", "week_end",
                "assigned_customers", "night_orders",
                "night_orders_per_assigned"]].rename(columns={
    "assigned_customers"       : "control_assigned",
    "night_orders"             : "control_night_orders",
    "night_orders_per_assigned": "control_orders_per_assigned",
})

exp_wk = exp_wk.merge(
    freed[["week_num", "assigned_customers", "night_orders",
           "night_orders_per_assigned"]].rename(columns={
        "assigned_customers"       : "fd_assigned",
        "night_orders"             : "fd_night_orders",
        "night_orders_per_assigned": "fd_orders_per_assigned",
    }),
    on="week_num", how="left"
)

exp_wk["weekly_lift_pct"] = (
    (exp_wk["fd_orders_per_assigned"] - exp_wk["control_orders_per_assigned"]) /
    exp_wk["control_orders_per_assigned"].replace(0, np.nan) * 100
).round(2)

# Add a human-readable week label for Power BI axis
exp_wk["week_label"] = "W" + exp_wk["week_num"].astype(str) + \
                       " (" + exp_wk["week_start"].str[:10] + ")"

exp_wk = exp_wk.sort_values("week_num").reset_index(drop=True)

path = os.path.join(OUT, "dashboard_experiment_weekly.csv")
exp_wk.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(exp_wk)} rows -> dashboard_experiment_weekly.csv")


# ════════════════════════════════════════════════════════════════════════════
# 5. dashboard_experiment_comparison.csv
#    Two rows (control / free_delivery) - derived from experiment_overall
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_experiment_comparison.csv ...")

exp_comp = exp_overall[[
    "experiment_group",
    "assigned_customers",
    "customers_with_night_order",
    "night_conversion_rate_pct",
    "total_night_orders",
    "night_orders_per_assigned",
    "avg_night_gmv_per_order",
    "avg_cm_per_night_order",
    "total_night_cm",
    "pct_lift_vs_control",
]].copy()

# Rename for Power BI clarity
exp_comp.columns = [
    "experiment_group",
    "assigned_customers",
    "customers_with_night_order",
    "night_conversion_rate_pct",
    "total_night_orders",
    "orders_per_assigned_customer",
    "avg_gmv_per_order_rs",
    "avg_cm_per_order_rs",
    "total_cm_rs",
    "pct_lift_vs_control",
]

path = os.path.join(OUT, "dashboard_experiment_comparison.csv")
exp_comp.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(exp_comp)} rows -> dashboard_experiment_comparison.csv")


# ════════════════════════════════════════════════════════════════════════════
# 6. dashboard_refund_analysis.csv
#    One row per city x period (Night / Day)
#    LIMITATION noted inline
# ════════════════════════════════════════════════════════════════════════════
print("Building dashboard_refund_analysis.csv ...")

refund_rows = []
for city in sorted(sl["city"].unique()):
    for period, del_subset, ref_subset in [
        ("Night", sl_night[sl_night["city"] == city],
                  sl_ref_night[sl_ref_night["city"] == city]),
        ("Day",   sl_day[sl_day["city"] == city],
                  sl_ref_day[sl_ref_day["city"] == city]),
    ]:
        del_gmv = del_subset["gmv"].sum()
        ref_gmv = abs(ref_subset["gmv"].sum())
        rate    = safe_div(ref_gmv, del_gmv, pct=True)
        refund_rows.append({
            "city"                     : city,
            "period"                   : period,
            "delivered_orders"         : len(del_subset),
            "refund_rows"              : len(ref_subset),
            "delivered_gmv_rs"         : round(del_gmv, 2),
            "refunded_gmv_rs"          : round(ref_gmv, 2),
            "refund_rate_pct"          : rate,
            "limitation"               : (
                "Refund rows carry separate order IDs (-R suffix). "
                "Night/Day classified by refund-row IST timestamp (provisional)."
            ),
        })

refund_df = pd.DataFrame(refund_rows)
path = os.path.join(OUT, "dashboard_refund_analysis.csv")
refund_df.to_csv(path, index=False)
created_files.append(path)
print(f"  Saved {len(refund_df)} rows -> dashboard_refund_analysis.csv")


# ════════════════════════════════════════════════════════════════════════════
# DASHBOARD_GUIDE.md
# ════════════════════════════════════════════════════════════════════════════
print("Writing DASHBOARD_GUIDE.md ...")

guide = """# Zippto Night Owl - Power BI Dashboard Guide

## Project context

This dashboard analyses ~300,000 grocery delivery orders to determine
whether midnight-to-4 AM (Night) delivery is profitable.
All figures are since-launch (on or after 28 September 2026) unless noted.

---

## Step 1 - Import CSV files into Power BI Desktop

1. Open Power BI Desktop.
2. Click **Home > Get Data > Text/CSV**.
3. Import each file from the `PowerBI_Data/` folder:
   - `dashboard_kpi_summary.csv`
   - `dashboard_city_performance.csv`
   - `dashboard_hourly_performance.csv`
   - `dashboard_experiment_weekly.csv`
   - `dashboard_experiment_comparison.csv`
   - `dashboard_refund_analysis.csv`
4. In the Power Query preview, click **Transform Data**.
5. For every file, verify that the first row is used as column headers
   (Home > Use First Row as Headers).
6. Set data types:
   - Columns named `*_rs` or `*_gmv*` or `*_cm*` -> Decimal Number
   - Columns named `*_pct` -> Decimal Number
   - Columns named `*_orders`, `*_customers`, `*_count` -> Whole Number
   - `order_date`, `week_start`, `week_end` -> Date
   - `hour` -> Whole Number
   - Text columns -> Text
7. Click **Close & Apply**.

---

## Step 2 - Create Relationships (optional, for cross-filtering)

In **Model view**, create these relationships if you want slicers on one
table to filter another:

| From table | From column | To table | To column |
|---|---|---|---|
| dashboard_hourly_performance | city | dashboard_city_performance | city |
| dashboard_hourly_performance | order_date | (date table if created) | date |
| dashboard_refund_analysis | city | dashboard_city_performance | city |

---

## Step 3 - Recommended Filters (Slicers)

Add these slicers on every dashboard page:

| Slicer | Table | Field | Type |
|---|---|---|---|
| City | dashboard_city_performance | city | List / Dropdown |
| Period (Night/Day) | dashboard_hourly_performance | period | List |
| Hour | dashboard_hourly_performance | hour | Between (0-23) |
| Date range | dashboard_hourly_performance | order_date | Date range |
| Experiment group | dashboard_experiment_comparison | experiment_group | List |

---

## Page 1 - Executive KPI Summary

**Source:** `dashboard_kpi_summary.csv`

Create one **Card** visual per row in this file. Suggested layout:

| Card title | metric field value |
|---|---|
| Total Delivered Orders | total_delivered_orders_all_weeks |
| Since-Launch Orders | since_launch_delivered_orders |
| Night Orders | since_launch_night_orders |
| Night Order Share | night_order_share_pct (format as %) |
| Night AOV | aov_night_rs (format as Rs) |
| Day AOV | aov_day_rs (format as Rs) |
| Night On-Time % | ontime_pct_night (format as %) |
| Day On-Time % | ontime_pct_day (format as %) |
| Night CM / Order | cm_per_order_night_rs (format as Rs) |
| Day CM / Order | cm_per_order_day_rs (format as Rs) |
| Night Refund Rate | refund_rate_night_pct (format as %) |
| Day Refund Rate | refund_rate_day_pct (format as %) |

**Note:** Add a text box with the limitation note:
"Refund rates are provisional - refund rows are classified
 by their own timestamp, not the original order timestamp."

---

## Page 2 - City Performance

**Source:** `dashboard_city_performance.csv`

### Chart 1 - Night vs Day Orders by City
- Visual type: Clustered Bar Chart
- X-axis: city
- Y-axis: night_orders, day_orders (two series)
- Legend: auto (Night / Day from column names)

### Chart 2 - Contribution Margin per Night Order by City
- Visual type: Bar Chart (sorted ascending to show worst city first)
- X-axis: city
- Y-axis: night_cm_per_order_rs
- Conditional formatting: red if value < 0, green if >= 0
- Key insight: Hyderabad is the worst city

### Chart 3 - Night GMV vs Night Fixed Store Cost by City
- Visual type: Clustered Bar Chart
- X-axis: city
- Y-axis: night_gmv_rs, night_fixed_store_cost_rs (two series)
- Shows whether store cost is proportionate to GMV

### Chart 4 - On-Time % Night vs Day by City
- Visual type: Clustered Bar Chart
- X-axis: city
- Y-axis: night_ontime_pct, day_ontime_pct
- Note: Night on-time is higher than Day overall

### Filter: City slicer (affects all charts on this page)

---

## Page 3 - Hourly Performance

**Source:** `dashboard_hourly_performance.csv`

### Chart 1 - Orders by Hour of Day
- Visual type: Line Chart
- X-axis: hour (0-23)
- Y-axis: order_count (Sum)
- Legend: city (or use slicer)
- Shows night trough at hours 0-3

### Chart 2 - Contribution Margin by Hour
- Visual type: Line Chart
- X-axis: hour
- Y-axis: cm_per_order_rs (Average)
- Add a constant reference line at 0 to show breakeven
- Expect hours 0-3 to show negative or near-zero CM

### Chart 3 - On-Time % by Hour
- Visual type: Line Chart
- X-axis: hour
- Y-axis: ontime_pct (Average)

### Chart 4 - GMV Heatmap (Hour x Date)
- Visual type: Matrix
- Rows: order_date
- Columns: hour
- Values: gmv_total_rs (Sum)
- Conditional formatting: colour scale (white to dark green)

### Filters: City slicer, Date range slicer, Period slicer

---

## Page 4 - Experiment Analysis

### Chart 1 - Overall Group Comparison
**Source:** `dashboard_experiment_comparison.csv`

- Visual type: Clustered Bar Chart
- X-axis: experiment_group
- Y-axis: orders_per_assigned_customer
- Add a second series: avg_cm_per_order_rs on a secondary Y-axis
- Shows lift (+14.86%) alongside CM cost of the promotion

- Also add two **Card** visuals:
  - "Lift in Night Orders": pct_lift_vs_control for free_delivery row
  - "Night Conversion Rate": night_conversion_rate_pct per group

### Chart 2 - Weekly Lift Over Time (Novelty Effect)
**Source:** `dashboard_experiment_weekly.csv`

- Visual type: Line Chart with two series + a bar
- X-axis: week_label
- Y-axis (left): control_orders_per_assigned, fd_orders_per_assigned (two lines)
- Y-axis (right): weekly_lift_pct (bar or line)
- Key insight: lift starts at +36.5% in week 1 and falls to -0.1% by week 8
  This shows a classic novelty effect that fades.

### Chart 3 - Experiment Group Sizes
**Source:** `dashboard_experiment_comparison.csv`

- Visual type: Card or Donut Chart
- Fields: experiment_group, assigned_customers
- Shows roughly equal group sizes (control=20,902 / free_delivery=21,098)

---

## Page 5 - Refund Analysis

**Source:** `dashboard_refund_analysis.csv`

### Chart 1 - Refund Rate by City and Period
- Visual type: Clustered Bar Chart
- X-axis: city
- Y-axis: refund_rate_pct
- Legend: period (Night / Day)
- Night refund rate (3.71%) is higher than Day (1.66%) overall

### Chart 2 - Delivered vs Refunded GMV
- Visual type: Stacked Bar Chart
- X-axis: city
- Y-axis: delivered_gmv_rs (stack 1), refunded_gmv_rs (stack 2)
- Legend: period

### Important note to add as a text box on this page:
"LIMITATION: Refund rows in this dataset carry separate order IDs
 (e.g. O0306630-R) and cannot be linked to their original delivered order.
 Night / Day classification of refunds is based on the refund row's own
 timestamp. The true refund rate by time-of-original-order may differ."

---

## Formatting tips

- Use Rs as the currency prefix (not $ or GBP) in Format > Display units.
- Night metrics: use a dark blue colour (#1A237E).
- Day metrics: use an amber colour (#F57F17).
- Negative CM values: use red (#B71C1C).
- Positive CM values: use green (#1B5E20).
- Add a logo or title banner: "Zippto Night Owl - Delivery Profitability"
- Save the .pbix file as `Zippto_Night_Owl_Dashboard.pbix`.

---

## Data refresh

These CSV files are static exports. To refresh:
1. Re-run `prepare_dashboard_data.py` after any data update.
2. In Power BI Desktop click **Home > Refresh**.
3. If file paths change, update them in **Transform Data > Source** step.

---

## Limitations summary

| Limitation | Affected visuals |
|---|---|
| Refund rows cannot be matched to original orders by time-of-day | Refund rate on Page 1 and Page 5 |
| Night store cost is allocated equally per store x calendar-night cell | CM on Pages 1, 2, 3 |
| Experiment novelty effect means week-8 lift is near zero | Page 4 weekly chart |
| Randomisation balance check shows p=0.53 (balanced) but pre-launch GMV differs by Rs 11 | Page 4 context |
"""

guide_path = os.path.join(OUT, "DASHBOARD_GUIDE.md")
with open(guide_path, "w", encoding="utf-8") as f:
    f.write(guide)
created_files.append(guide_path)
print(f"  Saved DASHBOARD_GUIDE.md")


# ════════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ════════════════════════════════════════════════════════════════════════════
print()
print("=" * 65)
print("PREPARE DASHBOARD DATA - COMPLETE")
print("=" * 65)
print(f"Output folder : {OUT}")
print(f"Files created : {len(created_files)}")
print()
for fp in created_files:
    fname = os.path.basename(fp)
    size  = os.path.getsize(fp)
    print(f"  {fname:<48}  {size:>8,} bytes")

print()
print("KPI PREVIEW")
print("-" * 65)
for _, row in kpi_df.iterrows():
    print(f"  {row['metric']:<45}  {str(row['value']):>12}  {row['unit']}")

print()
print("CITY PERFORMANCE PREVIEW")
print("-" * 65)
print(city_df[["city","night_orders","day_orders",
               "night_cm_per_order_rs","night_ontime_pct","day_ontime_pct"]].to_string(index=False))

print()
print("EXPERIMENT COMPARISON PREVIEW")
print("-" * 65)
print(exp_comp.to_string(index=False))

print()
print("WEEKLY EXPERIMENT PREVIEW")
print("-" * 65)
print(exp_wk[["week_label","control_orders_per_assigned",
              "fd_orders_per_assigned","weekly_lift_pct"]].to_string(index=False))

print()
print("REFUND ANALYSIS PREVIEW")
print("-" * 65)
print(refund_df[["city","period","delivered_gmv_rs",
                 "refunded_gmv_rs","refund_rate_pct"]].to_string(index=False))
print()
