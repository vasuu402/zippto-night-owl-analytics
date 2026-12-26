
import pandas as pd

df = pd.read_csv("orders.csv")

# Convert all timestamps to IST
df["created_at_ist"] = pd.NaT

legacy = df["source_system"] == "legacy_pos"
app = df["source_system"] == "app"

df.loc[legacy, "created_at_ist"] = (
    pd.to_datetime(df.loc[legacy, "created_at"], utc=True)
    .dt.tz_convert("Asia/Kolkata")
    .dt.tz_localize(None)
)

df.loc[app, "created_at_ist"] = pd.to_datetime(
    df.loc[app, "created_at"]
)

# Check duplicate groups
duplicates = df[df.duplicated("order_id", keep=False)].copy()

print("=" * 60)
print("DUPLICATE AND REFUND VERIFICATION")
print("=" * 60)

# Check whether business values match across duplicate rows
check_cols = [
    "customer_id", "store_id", "rider_id", "gmv",
    "discount", "delivery_fee", "status",
    "promised_minutes", "delivered_minutes", "is_test"
]

conflicts = (
    duplicates.groupby("order_id")[check_cols]
    .nunique()
    .gt(1)
    .any(axis=1)
)

print("\n1. Duplicate groups with conflicting business values:")
print(conflicts.sum())

print("\n2. Duplicate groups with different IST timestamps:")
time_conflicts = (
    duplicates.groupby("order_id")["created_at_ist"]
    .nunique()
    .gt(1)
)
print(time_conflicts.sum())

print("\n3. Duplicate status combinations:")
print(
    duplicates.groupby("order_id")["status"]
    .agg(lambda x: ",".join(sorted(set(x))))
    .value_counts()
)

# Refund relationship checks
delivered_ids = set(
    df.loc[df["status"] == "DELIVERED", "order_id"]
)

refunds = df[df["status"] == "REFUNDED"]
refund_ids = set(refunds["order_id"])

print("\n4. Refund rows:", len(refunds))
print("Refund IDs also found in delivered rows:",
      len(delivered_ids.intersection(refund_ids)))

print("\n5. Refund rows with duplicate IDs:",
      refunds["order_id"].duplicated().sum())

# Duplicate source-system combinations
print("\n6. Duplicate source combinations:")
print(
    duplicates.groupby("order_id")["source_system"]
    .agg(lambda x: ",".join(sorted(set(x))))
    .value_counts()
)

print("\nVERIFICATION COMPLETED")
