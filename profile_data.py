
import pandas as pd
import json

print("=" * 60)
print("ZIPPTO NIGHT OWL - DATA QUALITY PROFILING")
print("=" * 60)

orders = pd.read_csv("orders.csv")

# 1. Basic information
print("\n1. BASIC DATA")
print("Total raw rows:", len(orders))
print("Unique order IDs:", orders["order_id"].nunique())
print("Duplicate order ID rows:", orders.duplicated("order_id", keep="first").sum())

# 2. Duplicate order IDs
print("\n2. DUPLICATE ORDER IDs")
duplicates = orders[orders.duplicated("order_id", keep=False)]
print("Rows involved in duplicate IDs:", len(duplicates))
print("Duplicate ID groups:", duplicates["order_id"].nunique())

# Check whether duplicate records have conflicting values
print("\nDuplicate examples:")
print(duplicates.sort_values("order_id").head(10).to_string(index=False))

# 3. Order status
print("\n3. ORDER STATUS")
print(orders["status"].value_counts(dropna=False))

# 4. Test orders
print("\n4. TEST ORDERS")
print(orders["is_test"].value_counts(dropna=False))

# 5. Source systems
print("\n5. SOURCE SYSTEM")
print(orders["source_system"].value_counts(dropna=False))

# 6. City spelling issues
print("\n6. CITY VALUES")
print(orders["city"].value_counts(dropna=False))

# 7. Timestamp examples
print("\n7. TIMESTAMP EXAMPLES")
for source in orders["source_system"].dropna().unique():
    print("\nSource:", source)
    print(orders.loc[
        orders["source_system"] == source, "created_at"
    ].head(5).to_list())

# 8. Missing values
print("\n8. MISSING VALUES")
print(orders.isnull().sum())

# 9. Refund information
print("\n9. REFUND RECORDS")
refunds = orders[orders["status"] == "REFUNDED"]
print("Refund rows:", len(refunds))
print("Total negative refund GMV:", refunds["gmv"].sum())
print("Refund rows with negative GMV:", (refunds["gmv"] < 0).sum())

# 10. Date range
print("\n10. RAW TIMESTAMP RANGE")
print("Earliest:", orders["created_at"].min())
print("Latest:", orders["created_at"].max())

# 11. Cost sheet
print("\n11. COST SHEET")
with open("cost_sheet.json", "r", encoding="utf-8") as f:
    print(json.dumps(json.load(f), indent=4))

print("\nPROFILING COMPLETED")
