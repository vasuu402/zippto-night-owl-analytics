"""
Zippto Night Owl — Dataset Inspection Script
Reads every file in the project folder and prints:
  - File name, row count, column names, dtypes, and 2 sample rows
Does NOT modify any file.
"""

import os
import json
import pandas as pd

BASE = r"c:\Users\vaths\Downloads\zippto night owl project"

files = [
    "orders.csv",
    "customers.csv",
    "riders.csv",
    "stores.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
    "cost_sheet.json",
    "questions.md",
    "README.md",
]

SEPARATOR = "=" * 70

def inspect_csv(name):
    path = os.path.join(BASE, name)
    df = pd.read_csv(path)
    print(SEPARATOR)
    print(f"FILE : {name}")
    print(f"ROWS : {len(df):,}   |   COLUMNS : {len(df.columns)}")
    print("\nColumn name            | dtype")
    print("-" * 40)
    for col, dtype in df.dtypes.items():
        print(f"  {col:<30} {dtype}")
    print("\nSample rows (first 2):")
    print(df.head(2).to_string())
    print()

def inspect_json(name):
    path = os.path.join(BASE, name)
    with open(path, "r") as f:
        data = json.load(f)
    print(SEPARATOR)
    print(f"FILE : {name}  (JSON)")
    print(json.dumps(data, indent=2))
    print()

def inspect_text(name):
    path = os.path.join(BASE, name)
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    print(SEPARATOR)
    print(f"FILE : {name}  (text / markdown)")
    print(content)
    print()

# ── CSVs ───────────────────────────────────────────────────────────────
for csv_file in [
    "orders.csv",
    "customers.csv",
    "riders.csv",
    "stores.csv",
    "experiment_assignment.csv",
    "cost_rider_by_hour.csv",
]:
    inspect_csv(csv_file)

# ── JSON ───────────────────────────────────────────────────────────────
inspect_json("cost_sheet.json")

# ── Markdown ──────────────────────────────────────────────────────────
inspect_text("questions.md")
inspect_text("README.md")
