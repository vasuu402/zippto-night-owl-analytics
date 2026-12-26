
import os
import pandas as pd

print("=" * 65)
print("ZIPPTO NIGHT OWL - DATA CLEANING")
print("=" * 65)

# Create output folder
os.makedirs("Cleaned_Data", exist_ok=True)

# Load original dataset
df = pd.read_csv("orders.csv")

raw_count = len(df)

# ------------------------------------------------
# 1. STANDARDISE CITY NAMES
# ------------------------------------------------

city_mapping = {
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad"
}

df["city"] = (
    df["city"].astype(str).str.strip().str.lower()
    .map(city_mapping)
)

if df["city"].isna().any():
    raise ValueError("Unknown city names found. Check the original data.")

print("\n1. City names standardised.")
print(df["city"].value_counts())

# ------------------------------------------------
# 2. CONVERT ALL TIMESTAMPS TO IST
# ------------------------------------------------

df["created_at_ist"] = pd.NaT

legacy = df["source_system"] == "legacy_pos"
app = df["source_system"] == "app"

# UTC to IST
df.loc[legacy, "created_at_ist"] = (
    pd.to_datetime(df.loc[legacy, "created_at"], utc=True)
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)

# App timestamps are already IST
df.loc[app, "created_at_ist"] = pd.to_datetime(
    df.loc[app, "created_at"]
)

if df["created_at_ist"].isna().any():
    raise ValueError("Some timestamps could not be converted.")

print("\n2. Timestamps converted to IST.")
print("Raw UTC rows:", int(legacy.sum()))
print("Raw IST rows:", int(app.sum()))

# ------------------------------------------------
# 3. REMOVE DUPLICATE ORDER IDs
# ------------------------------------------------

duplicates_removed = int(
    df.duplicated(subset=["order_id"], keep="first").sum()
)

# Business-value conflicts were checked separately.
# All duplicate groups had matching business values
# and matching timestamps after IST conversion.
df = df.drop_duplicates(
    subset=["order_id"],
    keep="first"
).copy()

print("\n3. Duplicate rows removed:", duplicates_removed)

# ------------------------------------------------
# 4. EXCLUDE TEST ORDERS
# ------------------------------------------------

df["is_test"] = (
    df["is_test"].astype(str).str.strip().str.lower()
    .isin(["true", "1", "yes"])
)

test_count = int(df["is_test"].sum())

df = df[df["is_test"] == False].copy()

print("\n4. Test orders removed:", test_count)

# ------------------------------------------------
# 5. CREATE DATE, HOUR AND NIGHT/DAY COLUMNS
# ------------------------------------------------

df["order_date"] = df["created_at_ist"].dt.date
df["hour"] = df["created_at_ist"].dt.hour

df["period"] = df["hour"].apply(
    lambda h: "Night" if 0 <= h < 4 else "Day"
)

launch_date = pd.Timestamp("2026-09-28 00:00:00")

df["since_launch"] = (
    df["created_at_ist"] >= launch_date
)

# ------------------------------------------------
# 6. SEPARATE DELIVERED AND REFUND DATA
# ------------------------------------------------

delivered = df[df["status"] == "DELIVERED"].copy()

refunds = df[df["status"] == "REFUNDED"].copy()

# Keep all non-test, deduplicated records as well
all_cleaned = df.copy()

# ------------------------------------------------
# 7. SAVE CLEANED FILES
# ------------------------------------------------

all_cleaned.to_csv(
    "Cleaned_Data/cleaned_all_orders.csv",
    index=False
)

delivered.to_csv(
    "Cleaned_Data/cleaned_delivered_orders.csv",
    index=False
)

refunds.to_csv(
    "Cleaned_Data/cleaned_refunds.csv",
    index=False
)

# ------------------------------------------------
# 8. DATA QUALITY SUMMARY
# ------------------------------------------------

summary = {
    "Raw order rows": raw_count,
    "Duplicate rows removed": duplicates_removed,
    "Test orders removed": test_count,
    "Unique rows after deduplication": raw_count - duplicates_removed,
    "Rows after excluding tests": len(all_cleaned),
    "Delivered orders": len(delivered),
    "Refund records": len(refunds),
    "Cancelled orders": int((all_cleaned["status"] == "CANCELLED").sum()),
    "UTC timestamp rows in raw data": int(legacy.sum()),
    "IST timestamp rows in raw data": int(app.sum()),
    "Night delivered orders": int((delivered["period"] == "Night").sum()),
    "Day delivered orders": int((delivered["period"] == "Day").sum())
}

report = pd.DataFrame(
    list(summary.items()),
    columns=["Metric", "Value"]
)

report.to_csv(
    "Cleaned_Data/data_quality_summary.csv",
    index=False
)

print("\n" + "=" * 65)
print("FINAL DATA CLEANING SUMMARY")
print("=" * 65)

for key, value in summary.items():
    print(f"{key}: {value}")

print("\nFiles saved successfully in Cleaned_Data folder.")
print("DATA CLEANING COMPLETED!")
