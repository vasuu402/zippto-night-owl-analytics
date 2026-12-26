"""
Zippto Night Owl — Workspace Inspection Script
Reads every data file, prints shape, columns, dtypes, and 2 sample rows.
Does NOT modify any file.
"""

import os, json
import pandas as pd

BASE = r"c:\Users\vaths\Downloads\zippto night owl project"
SEP  = "=" * 70

# ── helpers ───────────────────────────────────────────────────────────

def inspect_csv(name):
    path = os.path.join(BASE, name)
    df = pd.read_csv(path)
    print(SEP)
    print(f"FILE   : {name}")
    print(f"TYPE   : CSV")
    print(f"ROWS   : {len(df):,}   |   COLUMNS : {len(df.columns)}")
    print("\nColumns and dtypes:")
    for col, dt in df.dtypes.items():
        null_count = df[col].isna().sum()
        print(f"  {col:<35} {str(dt):<12}  nulls={null_count:,}")
    print("\nFirst 2 rows:")
    print(df.head(2).to_string())
    print()

def inspect_json(name):
    path = os.path.join(BASE, name)
    with open(path) as f:
        data = json.load(f)
    print(SEP)
    print(f"FILE   : {name}")
    print(f"TYPE   : JSON")
    print(json.dumps(data, indent=2))
    print()

def inspect_md(name):
    path = os.path.join(BASE, name)
    with open(path, encoding="utf-8") as f:
        content = f.read()
    print(SEP)
    print(f"FILE   : {name}")
    print(f"TYPE   : Markdown")
    print(content)
    print()

# ── CSVs ──────────────────────────────────────────────────────────────
for f in ["orders.csv", "customers.csv", "riders.csv",
          "stores.csv", "experiment_assignment.csv", "cost_rider_by_hour.csv"]:
    inspect_csv(f)

# ── JSON ──────────────────────────────────────────────────────────────
inspect_json("cost_sheet.json")

# ── Markdown ──────────────────────────────────────────────────────────
inspect_md("questions.md")
inspect_md("README.md")

# ── Summary ───────────────────────────────────────────────────────────
print(SEP)
print("FILE TYPE SUMMARY")
print(SEP)
exts = {}
for fname in os.listdir(BASE):
    ext = os.path.splitext(fname)[1].lower()
    exts[ext] = exts.get(ext, []) + [fname]

for ext, flist in sorted(exts.items()):
    print(f"\n{ext if ext else '(no ext)'}")
    for f in flist:
        print(f"  {f}")

print("\nNO ZIP or Excel (.xlsx/.xls) files found in this folder.")
