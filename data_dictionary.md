# Zippto Night Owl — Data Dictionary

**Project:** Night-Time Delivery Profitability & Business Analytics  
**Dataset version:** v1.1  
**Total files:** 9 (6 CSV, 1 JSON, 2 Markdown)  
**Total order rows (raw):** 340,249

---

## Table of Contents

1. [orders.csv](#1-orderscsv)
2. [customers.csv](#2-customerscsv)
3. [riders.csv](#3-riderscsv)
4. [stores.csv](#4-storescsv)
5. [experiment_assignment.csv](#5-experiment_assignmentcsv)
6. [cost_rider_by_hour.csv](#6-cost_rider_by_hourcsv)
7. [cost_sheet.json](#7-cost_sheetjson)
8. [questions.md](#8-questionsmd)
9. [README.md](#9-readmemd)
10. [Table Relationships](#table-relationships)
11. [Missing Files & Data Quality Notes](#missing-files--data-quality-notes)

---

## 1. `orders.csv`

**Purpose:** The core fact table. Every row is one grocery delivery order (or a refund) placed on the Zippto platform. Covers 16 weeks of data starting 3 August 2026.  
**Row count:** 340,249  
**Primary key:** `order_id`

| Column | dtype | Description |
|---|---|---|
| `order_id` | str | Unique identifier for each order row. Format: `O` + 7 digits (e.g. `O0070731`). Primary key. |
| `customer_id` | str | Foreign key → `customers.customer_id`. Identifies the customer who placed the order. |
| `store_id` | str | Foreign key → `stores.store_id`. The store that fulfilled the order. |
| `rider_id` | str | Foreign key → `riders.rider_id`. The rider who delivered the order. |
| `city` | str | City where the order was placed. **Known data quality issue:** mixed spellings and capitalisation (e.g. `mumbai` vs `Mumbai`). Must be normalised during cleaning. |
| `created_at` | str | Timestamp when the order was created. **Known data quality issue:** mixed formats — some rows are UTC (`2026-08-24T13:17:47Z`), others are IST without timezone (`2026-11-10 18:02:19`). The `source_system` column identifies which. Must be converted to IST for analysis. |
| `source_system` | str | The system that generated the order. Values observed: `legacy_pos`, `app`. Used to identify timestamp timezone: `legacy_pos` rows are UTC; `app` rows are IST. |
| `status` | str | Order outcome. Key values: `DELIVERED` (order completed), `REFUNDED` (a negative refund row linked to a prior delivered order by `order_id`). Other statuses may exist. Analysis uses DELIVERED orders only. |
| `gmv` | float64 | Gross Merchandise Value in INR — the face value of the basket. For refund rows this will be negative. |
| `discount` | float64 | Discount applied to the order in INR. Zero when no discount. |
| `delivery_fee` | float64 | Delivery fee charged to the customer in INR. |
| `promo_code` | str | Promo code applied, if any. Many rows are `NaN` (no promo used). |
| `promised_minutes` | int64 | Delivery time promised to the customer, in minutes. Used to compute on-time %. |
| `delivered_minutes` | float64 | Actual delivery time in minutes. `NaN` for undelivered or refunded rows. |
| `is_test` | bool | `True` marks synthetic test orders injected by engineering. Must be excluded from all analysis. |

**Key data quality flags (do not clean yet):**
- Duplicate `order_id` rows exist — count required for Question 10.
- Timestamps are a mix of UTC (`legacy_pos`) and IST (`app`) — conversion needed.
- City spellings are inconsistent.
- `is_test = True` rows must be filtered out.
- Refund rows (status `REFUNDED`) carry negative `gmv` and must be handled separately.

---

## 2. `customers.csv`

**Purpose:** Customer dimension table. One row per registered customer.  
**Row count:** 42,000  
**Primary key:** `customer_id`

| Column | dtype | Description |
|---|---|---|
| `customer_id` | str | Unique customer identifier. Format: `C` + 6 digits (e.g. `C000000`). Primary key. |
| `city` | str | City the customer is registered in (e.g. `Bengaluru`, `Mumbai`). |
| `signup_date` | str | Date the customer signed up. Format: `YYYY-MM-DD`. |

---

## 3. `riders.csv`

**Purpose:** Rider dimension table. One row per delivery rider on the platform.  
**Row count:** 240  
**Primary key:** `rider_id`

| Column | dtype | Description |
|---|---|---|
| `rider_id` | str | Unique rider identifier. Format: `R` + city code + 3 digits (e.g. `RBEN000`). Primary key. |
| `city` | str | City the rider operates in (e.g. `Bengaluru`). |

---

## 4. `stores.csv`

**Purpose:** Store dimension table. One row per fulfilment store (dark store / warehouse).  
**Row count:** 28  
**Primary key:** `store_id`

| Column | dtype | Description |
|---|---|---|
| `store_id` | str | Unique store identifier. Format: `S` + city code + 2 digits (e.g. `SBEN00`). Primary key. |
| `city` | str | City the store is located in. |
| `night_enabled` | bool | `True` if this store is authorised to fulfil night orders (00:00–04:00 IST). Used to calculate night store fixed costs. |

---

## 5. `experiment_assignment.csv`

**Purpose:** A/B experiment table. Records which experiment group each customer was assigned to for the night free-delivery experiment. One row per customer.  
**Row count:** 42,000  
**Primary key:** `customer_id`

| Column | dtype | Description |
|---|---|---|
| `customer_id` | str | Foreign key → `customers.customer_id`. Each customer appears exactly once. |
| `experiment_group` | str | Group assigned. Values: `control` (normal pricing), `free_delivery` (zero delivery fee for night orders). |
| `assigned_at` | str | Date the customer was assigned to the experiment. Format: `YYYY-MM-DD`. |

---

## 6. `cost_rider_by_hour.csv`

**Purpose:** Cost lookup table. Provides the variable rider cost per delivered order for each hour of the day. Used to calculate contribution margin. Night hours (0–3) carry a higher cost than daytime.  
**Row count:** 24 (one row per hour of the day, 0–23)  
**Primary key:** `hour`

| Column | dtype | Description |
|---|---|---|
| `hour` | int64 | Hour of day in 24-hour format (0 = midnight, 23 = 11 PM). IST. |
| `rider_cost_per_order` | float64 | Cost in INR that Zippto pays the rider per delivered order in that hour. Sample: hour 0 = ₹58.00. |

---

## 7. `cost_sheet.json`

**Purpose:** Business parameters and margin inputs. A single JSON object containing platform-level cost and revenue constants used in contribution margin calculations.  
**Format:** JSON (flat key-value object)

| Key | Value | Description |
|---|---|---|
| `gross_margin_on_goods` | 0.22 | Zippto retains 22% of net GMV (GMV minus discount) as gross margin on goods sold. |
| `packaging_cost_per_order` | 7.0 | Fixed packaging cost in INR deducted per delivered order. |
| `night_store_cost_per_store_per_night_inr` | 2300.0 | Fixed cost in INR charged per night-enabled store for every night (00:00–04:00 IST) since launch, regardless of order volume. Spread across all orders from that store-night. |
| `notes` | (string) | Calculation guidance: "Net revenue = 22% of (GMV − discount) + delivery fee. Night store cost applies to night-enabled stores for every night since launch, spread over that store-night's orders." |

**Contribution margin formula (from notes):**  
`Net Revenue = (0.22 × (GMV − discount)) + delivery_fee`  
`Contribution Margin = Net Revenue − rider_cost_per_order − packaging_cost − night_store_cost_per_order`

---

## 8. `questions.md`

**Purpose:** The analytical brief. Contains the 12 business questions this project must answer, plus the shared definitions for "Night", "Day", "Since launch", and instructions on how to handle data cleaning, costs and refunds.  
**Format:** Markdown

**Key definitions from the file:**
- **Night** = orders placed between 00:00 and 04:00 IST.
- **Day** = everything else.
- **Since launch** = orders on or after 28 September 2026, 00:00 IST (night delivery launched in week 9 of the dataset).
- **Cleaned data** = delivered orders only; duplicates, test orders and city spellings fixed; timestamps converted to IST.

---

## 9. `README.md`

**Purpose:** Dataset documentation provided by the competition organisers (India AI Open, Round 2). Summarises all files, their contents, and the known messiness in the data. Version history is noted (v1.1 adds `questions.md`; data files unchanged from v1.0).  
**Format:** Markdown

---

## Table Relationships

```
customers.csv          experiment_assignment.csv
  customer_id  ◄──────── customer_id
      │
      │  (placed by)
      ▼
  orders.csv  ──────────► stores.csv
  (fact table)  store_id    store_id
      │
      │  rider_id
      ▼
  riders.csv
  rider_id

  orders.created_at (hour in IST)
      │
      ▼
  cost_rider_by_hour.csv
  hour  ──────────► rider_cost_per_order

  cost_sheet.json  ──────► used in contribution margin formula
```

| Relationship | Left key | Right key | Type |
|---|---|---|---|
| orders → customers | `orders.customer_id` | `customers.customer_id` | Many-to-one |
| orders → stores | `orders.store_id` | `stores.store_id` | Many-to-one |
| orders → riders | `orders.rider_id` | `riders.rider_id` | Many-to-one |
| orders → experiment | `orders.customer_id` | `experiment_assignment.customer_id` | Many-to-one |
| orders → rider cost | hour extracted from `orders.created_at` (IST) | `cost_rider_by_hour.hour` | Many-to-one |

---

## Missing Files & Data Quality Notes

### Missing files
No files are missing. All 9 files referenced in `README.md` and `questions.md` are present and readable. No ZIP files, Excel files, or additional CSVs were found in the folder.

### Data quality issues identified (pre-cleaning)
These are observations only. No data has been modified.

| Issue | File | Column | Detail |
|---|---|---|---|
| Mixed timestamp timezones | `orders.csv` | `created_at` | `legacy_pos` rows are UTC; `app` rows are IST. Both must be converted to IST before analysis. |
| Inconsistent city spellings | `orders.csv` | `city` | Sample: `mumbai` vs `Mumbai`. Must be normalised. |
| Test orders present | `orders.csv` | `is_test` | `is_test = True` rows are synthetic and must be excluded. |
| Duplicate order rows | `orders.csv` | `order_id` | Duplicates exist per `questions.md` Question 10; exact count TBD after cleaning. |
| Refund rows mixed into fact table | `orders.csv` | `status` | `REFUNDED` rows are negative GMV rows. Must be separated for refund rate calculation (Question 9). |
| Nullable promo codes | `orders.csv` | `promo_code` | Many rows are `NaN` — expected; not an error. |
| Nullable delivered_minutes | `orders.csv` | `delivered_minutes` | `NaN` for non-delivered or refunded rows — expected. |

### File format notes
- No ZIP files were found in the dataset folder.
- No Excel (`.xlsx` / `.xls`) files were found.
- All CSVs are standard UTF-8 comma-separated files readable by pandas without encoding issues.
- The JSON cost sheet is a single flat object (not an array), readable with `json.load()`.
