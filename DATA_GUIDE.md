# Data Guide — Understanding `data/`

This guide explains every file in `data/`, what each column means, and how the
tables connect to each other. It was written from the existing audit in
`artifacts/metrics/data_profile.json` (a chunked, read-only scan) — the raw
files were **not** loaded to produce it.

> **Regenerate everything yourself with:**
> `uv run python explore_data.py --data-dir data --output-dir artifacts`
> This writes `artifacts/reports/data_analysis.md` (per-table profile),
> `artifacts/reports/relationships.md` (join keys, coverage, cardinality,
> composite-grain check, ERD) and `artifacts/reports/data_dictionary.md`
> (column dictionary). All three are read-only.
>
> Skip the expensive scans when you only need a quick re-run:
> `uv run python explore_data.py --skip-profile --skip-grain`.

---

## 1. Folder layout and inventory

| File | Rows | Columns | Size | What it is |
|---|---:|---:|---:|---|
| `transaction_data.csv` | 2,595,732 | 12 | 135 MiB | **Sales fact** — one row per product line in a shopping basket |
| `causal_data.csv` | 36,786,524 | 5 | 664 MiB | **Marketing exposure fact** — weekly display/mailer per product × store |
| `product.csv` | 92,353 | 7 | 6.1 MiB | **Product dimension** — department, brand, commodity, size |
| `hh_demographic.csv` | 801 | 8 | 43 KiB | **Household dimension** — demographics for a subset of households |
| `campaign_desc.csv` | 30 | 4 | 0.5 KiB | **Campaign dimension** — 30 campaigns, their type and time window |
| `campaign_table.csv` | 7,208 | 3 | 94 KiB | **Household × campaign assignment** — which households each campaign targeted |
| `coupon.csv` | 124,548 | 3 | 2.7 MiB | **Coupon definitions** — coupon UPC → product → campaign |
| `coupon_redempt.csv` | 2,318 | 4 | 53 KiB | **Coupon redemptions** — which household redeemed which coupon, when |
| `archive-3.zip` | — | — | 128 MiB | Original archive; contains **the same 8 CSVs already extracted** into `data/`. Safe to ignore or keep as backup. |

Total CSV size ≈ 847 MB. All files are comma-separated, UTF-8, with no
malformed rows detected. Column names are consistent (the same key has the same
name everywhere, e.g. `PRODUCT_ID`, `CAMPAIGN`, `household_key`).

**This is a retail promotions dataset**: store purchases, household profiles,
product master data, and 30 marketing campaigns with coupon distribution and
redemption. Its natural use for this project: estimate incremental sales and
profit caused by campaigns.

---

## 2. The big picture (data model)

```
                    ┌──────────────────────────┐
                    │  campaign_desc (30 rows) │  campaign type + START_DAY..END_DAY window
                    └────────────┬─────────────┘
                                 │ CAMPAIGN
              ┌──────────────────┼──────────────────┐
              │ CAMPAIGN         │ CAMPAIGN          │ CAMPAIGN
   ┌──────────▼──────────┐  ┌────▼─────┐  ┌─────────▼──────────┐
   │  campaign_table     │  │  coupon  │  │  coupon_redempt    │
   │  household × campaign│  │ upc×prod │  │ household × day ×  │
   └──────────┬──────────┘  │ ×campaign│  │ upc × campaign     │
              │             └────┬─────┘  └─────┬──────────────┘
              │ household_key    │ COUPON_UPC   │ household_key + DAY
              │                  │              │
   ┌──────────▼──────────┐       │              │
   │  hh_demographic     │       │              │
   │  (household_key)    │       │              │
   └──────────┬──────────┘       │              │
              │ household_key    │              │
   ┌──────────▼──────────────────▼──────────────▼─────────────────┐
   │                 transaction_data (sales fact)                │
   │  household_key, BASKET_ID, DAY, PRODUCT_ID, QUANTITY,        │
   │  SALES_VALUE, STORE_ID, discounts, TRANS_TIME, WEEK_NO       │
   └──────┬──────────────────┬────────────────────────────────────┘
          │ PRODUCT_ID       │ PRODUCT_ID + STORE_ID + WEEK_NO
   ┌──────▼──────┐     ┌─────▼──────────────────────────────┐
   │  product    │     │        causal_data (exposure)      │
   │ (dimension) │     │  product × store × week: display,  │
   └─────────────┘     │  mailer                            │
                       └────────────────────────────────────┘
```

Two **facts** (events that happened), the rest are **dimensions / mappings**:

- `transaction_data` — what was bought (the sales truth).
- `causal_data` — what marketing treatment was in place per product-store-week
  (display levels and mailer flyers). This is your **treatment/exposure** table.

The `DAY`/`WEEK_NO` fields are integer indices over the observation period, not
calendar dates: transactions span day 1–711 (≈ 102 weeks), and campaign windows
fall inside that range (day 224–719). There is **no calendar-date mapping**
supplied, so you cannot map days to real dates or holidays unless you obtain one.

---

## 3. Table reference

### 3.1 `transaction_data.csv` — sales fact (2,595,732 rows × 12 cols)

**Grain:** one row per product line in one basket (a basket = one store visit).
**Primary key candidate:** `BASKET_ID` + `PRODUCT_ID` (a basket contains several
product lines; the same product can repeat within a basket).

| Column | Meaning | Observed stats |
|---|---|---|
| `household_key` | Anonymized household (1–2500) | 2,457 distinct of 2,500 |
| `BASKET_ID` | Anonymized basket / store-visit ID | 267,737 distinct; ~10 lines per basket |
| `DAY` | Day index 1–711 of observation period | 708 distinct (a few gaps) |
| `PRODUCT_ID` | Anonymized product (SKU) | 92,999 distinct |
| `QUANTITY` | Units on the line (0 = void line) | 0–89,638; mean ~100, **median 1** → heavy outliers |
| `SALES_VALUE` | Net sales $ after discounts | 0–840; mean $3.10 |
| `STORE_ID` | Anonymized store | 577 distinct (1–34,280) |
| `RETAIL_DISC` | Retailer discount, $, signed negative | −180…3.99; ~50% of lines discounted |
| `TRANS_TIME` | Time of day as HHMM | 0–2359 |
| `WEEK_NO` | Week index (1–102), ≈ ⌈DAY/7⌉ | consistent with DAY |
| `COUPON_DISC` | Manufacturer coupon discount, $ (≤ 0) | 1.4% of lines |
| `COUPON_MATCH_DISC` | Store coupon-matching discount, $ (≤ 0) | 0.7% of lines |

Notes:

- **`QUANTITY` outliers:** mean ~100 but most lines are 1–3 units. Max 89,638 is
  almost certainly a bulk/promo order or data anomaly — investigate before
  modeling. Derived prices (`SALES_VALUE / QUANTITY`) are unreliable on such rows.
- **No `CAMPAIGN` column here.** Campaign exposure must be brought in via the
  coupon tables, `campaign_table`, or the campaign time windows (section 4/5).
- **No regular/selling price columns** — only net value + discounts.

### 3.2 `causal_data.csv` — marketing exposure fact (36,786,524 rows × 5 cols)

**Grain:** product × store × week. **Primary key candidate:**
`PRODUCT_ID` + `STORE_ID` + `WEEK_NO` (verify with `relationships.py`).

| Column | Meaning | Observed stats |
|---|---|---|
| `PRODUCT_ID` | Anonymized product | 68,713 distinct (subset of all products) |
| `STORE_ID` | Anonymized store | only **116** distinct (subset of stores) |
| `WEEK_NO` | Week index | 9–101 |
| `display` | In-store display feature level | 0–9; 57% of rows are 0 (no display) |
| `mailer` | Mailer/flyer feature code | categorical: `A` (17.1M), `0` (11.5M), `D` (4.5M), `H`, `F`, … |

This is the treatment table: it tells you which products in which stores had a
display or were in the mailer in each week. Join it to sales on
`PRODUCT_ID + STORE_ID + WEEK_NO` to compare sales with and without exposure.

### 3.3 `product.csv` — product dimension (92,353 rows × 7 cols)

**Grain:** one row per product. **Key:** `PRODUCT_ID` (effectively unique;
distinct count ≈ row count — confirm with `relationships.py`).

| Column | Meaning | Observed stats |
|---|---|---|
| `PRODUCT_ID` | Anonymized SKU | ~92–93k distinct |
| `MANUFACTURER` | Anonymized manufacturer code | 6,248 codes (1–6,477) |
| `DEPARTMENT` | Department | 42 values: GROCERY (39k), DRUG GM (31.5k), PRODUCE, COSMETICS, NUTRITION…; 15 missing |
| `BRAND` | Brand tier | `National` (78,537) / `Private` (13,816) |
| `COMMODITY_DESC` | Commodity category | 304 values (SOFT DRINKS, CANDY - PACKAGED…) |
| `SUB_COMMODITY_DESC` | Sub-commodity | 2,373 values (POTATO CHIPS…) |
| `CURR_SIZE_OF_PRODUCT` | Size/volume text | 33% missing; e.g. 16 OZ (3,924), 12 OZ (3,473), 8 OZ… |

Use `DEPARTMENT` / `COMMODITY_DESC` / `BRAND` for cannibalization grouping
(products that substitute for each other usually share a commodity).

### 3.4 `hh_demographic.csv` — household dimension (801 rows × 8 cols)

**Grain:** one row per household. **Key:** `household_key` (797 distinct of 801).

| Column | Meaning | Observed stats |
|---|---|---|
| `household_key` | Anonymized household | 1–2,499 |
| `AGE_DESC` | Age band | 45-54 (288), 35-44 (194), 25-34 (142), 65+ (72), 55-64 (59)… |
| `MARITAL_STATUS_CODE` | Marital status | U (344), A (340), B (117) |
| `INCOME_DESC` | Income band | 50-74K (192), 35-49K (172), 75-99K (96)… |
| `HOMEOWNER_DESC` | Ownership | Homeowner (504), Unknown (233), Renter (42)… |
| `HH_COMP_DESC` | Composition | 2 Adults No Kids (255), 2 Adults Kids (187)… |
| `HOUSEHOLD_SIZE_DESC` | Size | 1, 2, 3, 4, 5+ |
| `KID_CATEGORY_DESC` | Kids | None/Unknown (558), 1 (114), 2, 3+ |

⚠️ **Only 801 of the ~2,500 households have demographics.** Any merge with
`transaction_data` leaves ~2/3 of transaction households without attributes —
use left joins and report coverage.

### 3.5 `campaign_desc.csv` — campaign dimension (30 rows × 4 cols)

**Grain:** one row per campaign. **Key:** `CAMPAIGN` (1–30, unique).

| Column | Meaning | Observed stats |
|---|---|---|
| `CAMPAIGN` | Campaign ID | 1–30 (unique) |
| `DESCRIPTION` | Campaign type | TypeA (5), TypeB (19), TypeC (6) |
| `START_DAY` | Campaign start (day index) | 224–659 |
| `END_DAY` | Campaign end (day index) | 264–719 |

This gives you each campaign's **time window** in the same day scale as
`transaction_data.DAY` — the basis for "before / during / after" comparisons.

### 3.6 `campaign_table.csv` — household × campaign assignment (7,208 rows × 3 cols)

**Grain:** household × campaign. **Key candidate:** `household_key` + `CAMPAIGN`.

| Column | Meaning | Observed stats |
|---|---|---|
| `household_key` | Household in the campaign | 1,570 distinct of 2,500 |
| `CAMPAIGN` | Campaign ID | 30 distinct |
| `DESCRIPTION` | Campaign type (redundant with campaign_desc) | TypeA (3,979), TypeB (2,655), TypeC (574) |

Tells you which households were **targeted by which campaign** — useful for
"treatment vs. untreated household" comparisons (and for avoiding leakage when
picking controls). Note: campaign 18 (1,133 rows) and 13/8 are the biggest.

### 3.7 `coupon.csv` — coupon definitions (124,548 rows × 3 cols)

**Grain:** coupon-UPC × product × campaign.

| Column | Meaning | Observed stats |
|---|---|---|
| `COUPON_UPC` | Anonymized coupon UPC | 1,114 distinct codes |
| `PRODUCT_ID` | Product the coupon applies to | 45,319 distinct products |
| `CAMPAIGN` | Campaign that distributed the coupon | 30 distinct |

Maps a coupon code to the product it discounts and the campaign it belongs to.

### 3.8 `coupon_redempt.csv` — coupon redemptions (2,318 rows × 4 cols)

**Grain:** household × day × coupon × campaign.

| Column | Meaning | Observed stats |
|---|---|---|
| `household_key` | Household that redeemed | 436 distinct |
| `DAY` | Redemption day | 225–704 (inside campaign windows) |
| `COUPON_UPC` | Redeemed coupon | 552 distinct |
| `CAMPAIGN` | Campaign | 30 distinct |

Only 2,318 redemptions — a thin fact table, but it links households, coupons and
campaigns at a point in time. `transaction_data` has no coupon-UPC column, so
redemption ↔ purchase linkage is approximate (join on household + day).

---

## 4. How to connect the tables

| From | To | Key(s) | Cardinality | Notes |
|---|---|---|---|---|
| `transaction_data` | `product` | `PRODUCT_ID` | many → 1 | Standard dimension lookup |
| `transaction_data` | `hh_demographic` | `household_key` | many → 1 | Only ~800 households have demographics |
| `transaction_data` | `campaign_table` | `household_key` | many → 1 | Campaign-targeted households |
| `transaction_data` | `causal_data` | `PRODUCT_ID` + `STORE_ID` + `WEEK_NO` | many → 1 | Weekly exposure per product-store-week; causal_data covers fewer stores (116) |
| `transaction_data` | `campaign_desc` | `DAY` ∈ [`START_DAY`, `END_DAY`] | many → 1 (time window) | Non-key join: "is this transaction inside campaign X's window?" |
| `transaction_data` | `coupon_redempt` | `household_key` + `DAY` | many → many (approximate) | Approximate coupon usage in a purchase |
| `coupon_redempt` | `coupon` | `COUPON_UPC` (+ `CAMPAIGN`) | many → 1 | Resolve a redeemed coupon to its product |
| `coupon_redempt` | `campaign_desc` | `CAMPAIGN` | many → 1 | Campaign window/type for a redemption |
| `coupon` | `campaign_desc` | `CAMPAIGN` | many → 1 | Campaign attributes for a coupon |
| `campaign_table` | `campaign_desc` | `CAMPAIGN` | many → 1 | Campaign attributes for an assignment |
| `causal_data` | `product` | `PRODUCT_ID` | many → 1 | Product attributes for exposure rows |

Exact overlap and coverage percentages for every one of these are computed by
`uv run python -m promo_intelligence.relationships` (writes
`artifacts/reports/relationships.md` with a Mermaid ERD). Expect two gaps that
matter for the analysis:

- `hh_demographic` covers **~32%** of households seen in transactions.
- `causal_data` covers **116 of 577** stores seen in transactions — exposure
  joins will be partial.

---

## 5. Ready-to-use join recipes (pandas)

```python
import pandas as pd

trans = pd.read_csv("data/transaction_data.csv")
prod  = pd.read_csv("data/product.csv")
hh    = pd.read_csv("data/hh_demographic.csv")
camp  = pd.read_csv("data/campaign_desc.csv")
ctab  = pd.read_csv("data/campaign_table.csv")
coupon      = pd.read_csv("data/coupon.csv")
redempt     = pd.read_csv("data/coupon_redempt.csv")
causal      = pd.read_csv("data/causal_data.csv", dtype={"mailer": str})

# 1) Sales + product attributes (department/commodity for cannibalization)
sales = trans.merge(prod, on="PRODUCT_ID", how="left")

# 2) Sales + household demographics (partial coverage - expect NaN)
sales = sales.merge(hh, on="household_key", how="left")

# 3) Sales + "is this household in any campaign?" flag
sales = sales.merge(
    ctab[["household_key"]].drop_duplicates().assign(in_campaign=True),
    on="household_key", how="left",
)

# 4) Sales + weekly marketing exposure (display/mailer)
sales = sales.merge(causal, on=["PRODUCT_ID", "STORE_ID", "WEEK_NO"], how="left")

# 5) Flag transaction days inside each campaign window
for _, row in camp.iterrows():          # small table; a merge is fine too
    mask = (sales["DAY"] >= row["START_DAY"]) & (sales["DAY"] <= row["END_DAY"])
    sales.loc[mask, "campaign_active"] = row["CAMPAIGN"]

# 6) Coupon redemptions resolved to products
redempt_full = redempt.merge(coupon, on=["COUPON_UPC", "CAMPAIGN"], how="left")
```

Guidance:

- Make **`DAY`/`WEEK_NO` consistent** before joining (they already align: day
  index vs. week index). Do not join across different time scales.
- Always prefer **left joins from the fact** (`transaction_data`) so you never
  silently drop sales rows.
- Check the **cardinality report** before trusting a join — a repeated key on
  the "one" side will multiply rows.

---

## 6. Known issues, caveats and next steps

1. **No real dates.** `DAY` (1–711) and `WEEK_NO` are indices; no calendar
   mapping ships with the data. Seasonality/holiday effects can only be modeled
   internally (week-of-observation), not against a real calendar.
2. **`QUANTITY` outliers** (max 89,638 vs. median 1) distort averages and any
   derived unit price. Decide a handling rule (flag, cap, or exclude) and record
   it.
3. **Discounts are signed negative** (`RETAIL_DISC`, `COUPON_DISC`,
   `COUPON_MATCH_DISC`). ~50% of lines carry a retailer discount.
4. **No campaign column in transactions** — campaign exposure must be inferred
   (coupon redemptions, `campaign_table`, or time windows). Also note
   `coupon_redempt` is sparse (2,318 rows).
5. **Partial coverage:** demographics (~800 households) and exposure (~116
   stores) do not cover the full sales universe. Every model/report should state
   this coverage.
6. **No cost/margin/inventory/control-group columns anywhere.** Profit/ROI and
   causal claims cannot be computed directly; use the fallback matrix in
   `DATA_CONTRACT.md` (report incremental margin/units rather than invented ROI).
7. **`product.csv` may not contain every sold product** (transactions show
   ~93k distinct products vs. ~92.3k product rows) — verify orphan rates with
   `relationships.py`.
8. **Overlapping campaigns:** multiple campaigns can be live at once (30
   campaigns over ~496 days with 30–80 day windows). Flag overlaps instead of
   dropping them.
9. **The zip is a duplicate** — `archive-3.zip` holds the same 8 CSVs already
   present in `data/` (with `__MACOSX` cruft). Ignore it.

### Suggested next step

Run `uv run python explore_data.py` once. It produces the full profile,
the verified join report with an ERD, and the generated data dictionary under
`artifacts/reports/` — then come back and confirm the coverage numbers in
section 4 with real values.
