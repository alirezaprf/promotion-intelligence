# Data Discovery Report — Promotion Effectiveness Dataset

**Project:** agent-seller-promotion
**Prepared by:** Analytics Engineering / Data Architecture
**Date:** 2026-08-05
**Status:** Discovery only. No cleaning, no KPI calculation, no modelling has been performed.

---

## 0. How to read this report

Everything in this report is one of three things, and each is labelled:

- **Measured** — computed directly from the raw files by the profiling scripts in `reports/_profiling/`. Every number below is measured unless stated otherwise.
- **Inferred** — a business interpretation drawn from measured evidence. Each carries a confidence rating (High / Medium / Low) and states the evidence.
- **External reference** — definitions taken from published documentation for this dataset, which is *not* contained in the files themselves. Cited at the end.

Reproduce every figure with:

```
python3 reports/_profiling/profile_main.py     # 7 smaller files, keys, FKs, time, sales, hierarchy
python3 reports/_profiling/profile_causal2.py  # causal_data.csv, chunked (36.8M rows)
python3 reports/_profiling/profile_extra.py    # outliers, baskets, campaign windows
python3 reports/_profiling/profile_link.py     # causal <-> transaction join coverage
python3 reports/_profiling/profile_final.py    # sparsity, weekly trends, duplicate diagnosis
```

Raw JSON outputs are in `reports/_profiling/*.json`.

---

## 1. File inventory

Eight CSV files, all comma-delimited with a single header row, all readable as UTF-8, no compression, no other formats present.

| # | File name | Rows | Cols | Size on disk | Format | Role |
|---|---|---:|---:|---:|---|---|
| 1 | `causal_data.csv` | 36,786,524 | 5 | 663.6 MB | CSV | Promotion event log (store × product × week) |
| 2 | `transaction_data.csv` | 2,595,732 | 12 | 135.2 MB | CSV | Sales fact (basket line item) |
| 3 | `product.csv` | 92,353 | 7 | 6.1 MB | CSV | Product dimension |
| 4 | `coupon.csv` | 124,548 | 3 | 2.7 MB | CSV | Coupon → product bridge |
| 5 | `campaign_table.csv` | 7,208 | 3 | 93.6 KB | CSV | Campaign → household bridge (targeting) |
| 6 | `coupon_redempt.csv` | 2,318 | 4 | 52.8 KB | CSV | Coupon redemption fact |
| 7 | `hh_demographic.csv` | 801 | 8 | 43.3 KB | CSV | Household dimension (partial) |
| 8 | `campaign_desc.csv` | 30 | 4 | 540 B | CSV | Campaign dimension |
| | **Total** | **39,609,514** | | **808 MB** | | |

**Dataset identification (inferred, High confidence).** The file names, column names, ID ranges, the 2,500-household panel, the `TypeA/TypeB/TypeC` campaign labels and the `display`/`mailer` code alphabets all match the publicly published **dunnhumby "The Complete Journey"** retail dataset. This matters because a published codebook exists for the two columns whose values are otherwise opaque (`display`, `mailer`). Those definitions are marked as *external reference* wherever used, and are **not** verifiable from the files alone.

**No file contains a real calendar date, a store name, a store address, a price list, a product cost, or a margin.** Those absences drive most of the constraints in Section 12.

---

## 2 & 3. Column-level profile and inferred business meaning

Column type legend used in the "Class" column: `ID` = identifier, `DIM` = dimension/attribute, `MEA` = measure, `DATE` = date/time, `PROMO` = promotion-related, `FIN` = financial, `PROD` = product, `CUST` = customer, `GEO` = geography, `SALES` = sales, `CAMP` = campaign, `COST` = cost, `MARGIN` = margin.

Every column in every file has **zero true NULLs** (0.00% missing). Missing information is encoded instead — as whitespace strings in `product.csv`, as the literal text `Unknown`/`None/Unknown` in `hh_demographic.csv`, and as *absence of a row* in `causal_data.csv`. This is called out per column below.

---

### 2.1 `transaction_data.csv` — 2,595,732 rows × 12 columns

The core sales fact table. Grain: **one row per basket per product** (verified: `(BASKET_ID, PRODUCT_ID)` is unique across all 2,595,732 rows; 0 duplicate rows on that key, 0 exact duplicate rows in the file).

| Column | Type | Nullable | Unique | % missing | % dup values | Min | Max | Examples |
|---|---|---|---:|---:|---:|---:|---:|---|
| `household_key` | int64 | No | 2,500 | 0.00 | 99.90 | 1 | 2,500 | 2375, 1364 |
| `BASKET_ID` | int64 | No | 276,484 | 0.00 | 89.35 | 26,984,851,472 | 42,305,362,535 | 26984851472 |
| `DAY` | int64 | No | 711 | 0.00 | 99.97 | 1 | 711 | 1, 390, 711 |
| `PRODUCT_ID` | int64 | No | 92,339 | 0.00 | 96.44 | 25,671 | 18,316,298 | 1004906, 1033142 |
| `QUANTITY` | int64 | No | 11,746 | 0.00 | 99.55 | 0 | 89,638 | 1, 1, 2 |
| `SALES_VALUE` | float64 | No | 5,502 | 0.00 | 99.79 | 0.00 | 840.00 | 1.39, 0.82 |
| `STORE_ID` | int64 | No | 582 | 0.00 | 99.98 | 1 | 34,280 | 364, 367 |
| `RETAIL_DISC` | float64 | No | 2,414 | 0.00 | 99.91 | −180.00 | +3.99 | −0.60, 0.00 |
| `TRANS_TIME` | int64 | No | 1,440 | 0.00 | 99.94 | 0 | 2,359 | 1631, 0910 |
| `WEEK_NO` | int64 | No | 102 | 0.00 | 100.00 | 1 | 102 | 1, 56, 102 |
| `COUPON_DISC` | float64 | No | 415 | 0.00 | 99.98 | −55.93 | 0.00 | 0.00, −0.50 |
| `COUPON_MATCH_DISC` | float64 | No | 80 | 0.00 | 100.00 | −7.70 | 0.00 | 0.00, −0.50 |

Distribution detail: `QUANTITY` median 1, p99 = 10, mean 100.4 (mean is distorted — see Section 10, Issue Q1). `SALES_VALUE` median 2.00, mean 3.10, p99 = 20.00. `RETAIL_DISC` is non-zero on 1,303,062 rows (50.2%); `COUPON_DISC` on 36,422 rows (1.40%); `COUPON_MATCH_DISC` on 17,449 rows (0.67%).

| Column | Probable business meaning | Class | Confidence | Evidence |
|---|---|---|---|---|
| `household_key` | Anonymised loyalty-card household. The customer entity. | ID, CUST | High | 2,500 distinct, dense 1–2,500, joins to every household file with zero orphans |
| `BASKET_ID` | Anonymised till receipt / shopping trip | ID, SALES | High | Each BASKET_ID maps to exactly 1 household, 1 DAY and 1 STORE_ID (max nunique = 1 for all three) |
| `DAY` | Day index since panel start, day 1 = first day of observation | DATE | High | Dense 1–711 with zero gaps; no calendar anchor anywhere in the data |
| `PRODUCT_ID` | Anonymised item (SKU-level) | ID, PROD | High | 100% of transaction PRODUCT_IDs resolve in `product.csv` |
| `QUANTITY` | Units sold on the line. **Unit of measure is not constant across departments.** | MEA, SALES | High (that it is quantity) / Medium (unit) | For KIOSK-GAS rows the implied unit price is ~$0.0023, consistent with fuel recorded in thousandths of a gallon |
| `SALES_VALUE` | Dollars actually **received by the retailer** for the line, i.e. net of loyalty-card discount and coupon-match discount | MEA, FIN, SALES | High | Published definition matches; and see the price-stability test below |
| `STORE_ID` | Anonymised store | ID, GEO | High | 582 distinct; the only geographic token anywhere in the dataset |
| `RETAIL_DISC` | Retailer-funded loyalty-card / shelf discount applied to the line. Stored as a **negative** number. | MEA, FIN, PROMO | High | 1,303,026 negative vs 36 positive; adding it back produces a perfectly stable unit price (below) |
| `TRANS_TIME` | Time of transaction as HHMM, 24-hour | DATE | High | 1,440 distinct values = exactly 24 × 60; 0 values with minutes > 59 |
| `WEEK_NO` | Week index since panel start | DATE | High | `WEEK_NO = floor((DAY + 1) / 7) + 1` holds for **all 711** distinct DAY values |
| `COUPON_DISC` | Manufacturer-funded coupon discount. Negative. | MEA, FIN, PROMO | High | Always ≤ 0; non-zero on exactly the rows where coupons were used |
| `COUPON_MATCH_DISC` | Retailer's match of a manufacturer coupon. Negative. Retailer-funded. | MEA, FIN, PROMO | High | Always ≤ 0; **0 rows** have a match discount without a manufacturer coupon on the same line |

**The price identity — measured, not assumed.** We tested two candidate definitions of "shelf price" on the 300 highest-frequency products, grouped by product × week, and measured the coefficient of variation of implied unit price within each group:

| Candidate unit price | Median CV within product-week |
|---|---:|
| `SALES_VALUE / QUANTITY` (what the shopper paid) | 0.0241 |
| `(SALES_VALUE − RETAIL_DISC − COUPON_MATCH_DISC) / QUANTITY` | **0.0000** |

A CV of exactly zero means every shopper buying that product in that store-week is implied to face the *identical* price once the retailer-funded discounts are added back. This is decisive evidence for the following decomposition, and the team should adopt it as the canonical sales model:

```
GROSS (regular shelf) revenue = SALES_VALUE − RETAIL_DISC − COUPON_MATCH_DISC
NET revenue to retailer       = SALES_VALUE
Retailer-funded promo spend   = −RETAIL_DISC + (−COUPON_MATCH_DISC)
Manufacturer-funded discount  = −COUPON_DISC   (does NOT reduce retailer revenue)
```

Applied to the whole file:

| Quantity | Value |
|---|---:|
| Gross revenue at regular price | $9,463,373.73 |
| Total `SALES_VALUE` (net revenue) | $8,057,463.08 |
| Total `RETAIL_DISC` (retailer-funded) | −$1,398,334.84 |
| Total `COUPON_MATCH_DISC` (retailer-funded) | −$7,575.81 |
| Total `COUPON_DISC` (manufacturer-funded) | −$42,611.54 |
| **Retailer discount depth** | **14.78% of gross** |

Note the scale asymmetry: retailer loyalty discounts are **~33× larger** than all coupon discounts combined. Any promotion-effectiveness work that focuses only on the 30 coupon campaigns is looking at 0.5% of the discount dollars.
---

### 2.2 `causal_data.csv` — 36,786,524 rows × 5 columns

The promotion event log. **This is the single most important file for promotion analysis and also the most misunderstood one.**

| Column | Type | Nullable | Unique | % missing | Min | Max | Examples |
|---|---|---|---:|---:|---:|---:|---|
| `PRODUCT_ID` | int64 | No | 68,377 | 0.00 | 26,190 | 18,244,453 | 26190 |
| `STORE_ID` | int64 | No | **115** | 0.00 | 286 | 34,280 | 286, 288, 289 |
| `WEEK_NO` | int64 | No | 93 | 0.00 | **9** | **101** | 70 |
| `display` | string | No | 10 | 0.00 | — | — | 0, 7, 9, 5, A |
| `mailer` | string | No | 11 | 0.00 | — | — | A, D, 0, H |

**Critical structural finding (measured).** There is **no row in this file where `display = '0'` and `mailer = '0'` simultaneously** — the full 10 × 11 cross-tabulation contains 108 populated cells out of 110 possible, and the `0|0` cell is empty. 100.00% of the 36.8M rows carry at least one active promotion mechanic.

The consequence: **`causal_data.csv` is not a complete product × store × week grid. It is a log of promotion events only. The "no promotion" state is represented by the absence of a row, not by a row of zeros.** Any analyst who left-joins this file to transactions and treats unmatched rows as missing data — rather than as *not promoted* — will get the answer exactly backwards.

`display` value counts (external reference definitions):

| Code | Rows | % | Published meaning |
|---|---:|---:|---|
| `0` | 21,038,745 | 57.19 | Not on display (but on a mailer — see above) |
| `9` | 2,699,467 | 7.34 | Secondary location display |
| `5` | 2,575,289 | 7.00 | Rear end cap |
| `7` | 2,362,118 | 6.42 | In-aisle |
| `3` | 2,073,738 | 5.64 | Front end cap |
| `6` | 1,816,021 | 4.94 | Side-aisle end cap |
| `2` | 1,812,840 | 4.93 | Store rear |
| `1` | 1,102,141 | 3.00 | Store front |
| `A` | 713,180 | 1.94 | In-shelf |
| `4` | 592,985 | 1.61 | Mid-aisle end cap |

`mailer` value counts (external reference definitions):

| Code | Rows | % | Published meaning |
|---|---:|---:|---|
| `A` | 17,106,789 | 46.50 | Interior page feature |
| `0` | 11,534,183 | 31.35 | Not on ad (but on display — see above) |
| `D` | 4,467,453 | 12.14 | Front page feature |
| `H` | 1,560,395 | 4.24 | Wrap front feature |
| `F` | 1,077,549 | 2.93 | Back page feature |
| `J` | 306,924 | 0.83 | Wrap interior coupon |
| `L` | 301,327 | 0.82 | Wrap back feature |
| `C` | 291,059 | 0.79 | Interior page line item |
| `X` | 120,823 | 0.33 | Free on interior page |
| `Z` | 19,453 | 0.05 | Free on front page, back page or wrap |
| `P` | 569 | 0.002 | Interior page coupon |

The published source spells code `H` as "Wrap from feature", which is almost certainly a typo for "Wrap **front** feature". Treat that one label as Medium confidence. All other labels are High confidence *as published*, but none of them is verifiable from the files themselves — they cannot be independently confirmed without the vendor codebook.

| Column | Probable business meaning | Class | Confidence |
|---|---|---|---|
| `PRODUCT_ID` | Promoted item, FK to `product.csv` | ID, PROD, PROMO | High |
| `STORE_ID` | Store running the promotion, FK to `transaction_data.STORE_ID` | ID, GEO, PROMO | High |
| `WEEK_NO` | Week the promotion ran; same index as transactions | DATE, PROMO | High |
| `display` | In-store display placement / prominence tier | DIM, PROMO | High (as a display code) / Medium (individual labels) |
| `mailer` | Weekly circular / flyer placement and prominence | DIM, PROMO | High (as an ad code) / Medium (individual labels) |

**Grain warning (measured).** `(PRODUCT_ID, STORE_ID, WEEK_NO)` is **not** unique — there are 15,245 rows sharing a key with another row. We diagnosed these on weeks 50–52: of 1,130,229 rows in that window, 1,240 share a key and **zero** are exact duplicates. They are genuine multi-placement events, e.g.:

```
PRODUCT_ID 28897, STORE 361, WEEK 50 → display=0, mailer=D
PRODUCT_ID 28897, STORE 361, WEEK 50 → display=6, mailer=D
```

i.e. the same product was on the front page of the mailer *and* on a side-aisle end cap. These are not errors and must not be de-duplicated blindly — but they **will fan out a naive join to transactions** and double-count sales. Aggregate `causal_data` to one row per `(PRODUCT_ID, STORE_ID, WEEK_NO)` before joining, keeping the promotion mix as flags.

---

### 2.3 `product.csv` — 92,353 rows × 7 columns

Product dimension. `PRODUCT_ID` is a clean primary key (100% unique, 0 duplicates, 0 exact duplicate rows).

| Column | Type | Nullable | Unique | % missing | Encoded missing | Examples |
|---|---|---|---:|---:|---:|---|
| `PRODUCT_ID` | int64 | No | 92,353 (100%) | 0.00 | 0 | 25671, 26081 |
| `MANUFACTURER` | int64 | No | 6,476 | 0.00 | 0 | 2, 69 (range 1–6,477) |
| `DEPARTMENT` | string | No | 44 | 0.00 | 15 blank | GROCERY, DRUG GM |
| `BRAND` | string | No | 2 | 0.00 | 0 | National (78,537), Private (13,816) |
| `COMMODITY_DESC` | string | No | 308 | 0.00 | 15 blank + 490 "NO COMMODITY DESCRIPTION" | FRZN ICE, BREAD |
| `SUB_COMMODITY_DESC` | string | No | 2,383 | 0.00 | 15 blank + "NO SUBCOMMODITY DESCRIPTION" | ICE - CRUSHED/CUBED |
| `CURR_SIZE_OF_PRODUCT` | string | No | 4,345 | 0.00 | **30,607 blank (33.1%)** | 16 OZ, 750 ML, 22 LB |

| Column | Probable business meaning | Class | Confidence |
|---|---|---|---|
| `PRODUCT_ID` | SKU-level item key | ID, PROD | High |
| `MANUFACTURER` | Anonymised vendor/supplier ID. Integers only, no names. | ID, DIM, PROD | High (that it is a manufacturer key) / Low (any specific vendor) |
| `DEPARTMENT` | Top level of the merchandising hierarchy | DIM, PROD | High |
| `BRAND` | National brand vs retailer private label — a two-value flag, **not** a brand name | DIM, PROD | High |
| `COMMODITY_DESC` | Category (mid level of hierarchy) | DIM, PROD | High |
| `SUB_COMMODITY_DESC` | Sub-category (lowest descriptive level) | DIM, PROD | High |
| `CURR_SIZE_OF_PRODUCT` | Pack size as free text, unnormalised units (OZ, ML, LB, LTR, CT, plus non-numeric values like `XLRG`) | DIM, PROD | High (meaning) / Low (machine-usable as-is) |

Note that `BRAND` is a *private-label flag*, not a brand. There is **no brand-name column anywhere in the dataset.** Any deliverable that promises "brand-level analysis" can only mean manufacturer-level or private-label-vs-national.

---

### 2.4 `hh_demographic.csv` — 801 rows × 8 columns

Household dimension. `household_key` is unique (100%). Covers **801 of the 2,500 transacting households = 32.04%**.

| Column | Type | Unique | Distribution |
|---|---|---:|---|
| `AGE_DESC` | string | 6 | 45-54 (288), 35-44 (194), 25-34 (142), 65+ (72), 55-64 (59), 19-24 (46) |
| `MARITAL_STATUS_CODE` | string | 3 | U (344), A (340), B (117) |
| `INCOME_DESC` | string | 12 | 50-74K (192), 35-49K (172), 75-99K (96) … 200-249K (5) |
| `HOMEOWNER_DESC` | string | 5 | Homeowner (504), Unknown (233), Renter (42), Probable Renter (11), Probable Owner (11) |
| `HH_COMP_DESC` | string | 6 | 2 Adults No Kids (255), 2 Adults Kids (187), Single Female (144), Single Male (95), Unknown (73), 1 Adult Kids (47) |
| `HOUSEHOLD_SIZE_DESC` | string | 5 | 2 (318), 1 (255), 3 (109), 5+ (66), 4 (53) |
| `KID_CATEGORY_DESC` | string | 4 | None/Unknown (558), 1 (114), 3+ (69), 2 (60) |
| `household_key` | int64 | 801 (100%) | range 1–2,499 |

All are `DIM, CUST` class, High confidence, with two exceptions worth flagging:

- `MARITAL_STATUS_CODE` values `A`, `B`, `U` are **undefined in the data**. The conventional reading is A = Married, B = Single, U = Unknown, but this is unverifiable — 43% of the file is `U`, which is consistent with "Unknown" but proves nothing. **Confidence: Low. Do not label these in any judge-facing output without a caveat.** See Section 13.
- `HOMEOWNER_DESC` mixes observed and modelled values ("Probable Renter", "Probable Owner"), so it is a vendor-appended attribute, not a declared fact. Confidence Medium.

`HOUSEHOLD_SIZE_DESC` and `KID_CATEGORY_DESC` are stored as strings with `5+` and `3+` top-codes — they are **ordinal, not numeric**, and will silently break any `astype(int)`.

---

### 2.5 `campaign_desc.csv` — 30 rows × 4 columns

Campaign dimension. `CAMPAIGN` is a clean primary key (30 unique).

| Column | Type | Unique | Min | Max | Meaning | Class | Confidence |
|---|---|---:|---:|---:|---|---|---|
| `DESCRIPTION` | string | 3 | — | — | Campaign type: TypeB (19), TypeC (6), TypeA (5). **Meanings undefined.** | DIM, CAMP | High (it is a type) / **Low** (what A/B/C mean) |
| `CAMPAIGN` | int64 | 30 | 1 | 30 | Campaign ID | ID, CAMP | High |
| `START_DAY` | int64 | 27 | 224 | 659 | First day the campaign is live, same day index as transactions | DATE, CAMP | High |
| `END_DAY` | int64 | 28 | 264 | 719 | Last day live | DATE, CAMP | High |

Campaign durations: min 32 days, median 37.5, mean 46.6, max 161. Zero campaigns have `END_DAY < START_DAY`.

**Measured behavioural difference between the types** (this is the only evidence we have about what A/B/C mean): median households reached is **TypeA 1,076 · TypeB 166 · TypeC 41**. The three largest campaigns by reach (18: 1,133 households, 13: 1,077, 8: 1,076) are all TypeA, and they carry the largest coupon books (209, 207 and 209 coupons). This is consistent with TypeA = broad/mass and TypeB/TypeC = progressively more targeted, but the labels themselves are not defined anywhere in the data.

### 2.6 `campaign_table.csv` — 7,208 rows × 3 columns

Campaign-to-household targeting bridge. Grain: one row per household per campaign — `(household_key, CAMPAIGN)` is unique. `DESCRIPTION` is denormalised from `campaign_desc` and is **100% consistent** with it (verified on all 7,208 rows).

| Column | Unique | Meaning | Class | Confidence |
|---|---:|---|---|---|
| `DESCRIPTION` | 3 | Denormalised campaign type — redundant, drop on load | DIM, CAMP | High |
| `household_key` | 1,584 | Targeted household, FK | ID, CUST, CAMP | High |
| `CAMPAIGN` | 30 | Campaign, FK | ID, CAMP | High |

1,584 of 2,500 households (63.4%) were targeted by at least one campaign; **916 households (36.6%) were never targeted by any campaign.** Targeted households received a median of 4 campaigns (mean 4.55, max 17).

### 2.7 `coupon.csv` — 124,548 rows × 3 columns

Coupon-to-product bridge: which products each coupon is valid on, within which campaign.

| Column | Unique | Meaning | Class | Confidence |
|---|---:|---|---|---|
| `COUPON_UPC` | 1,135 | Coupon barcode / identifier | ID, PROMO, CAMP | High |
| `PRODUCT_ID` | 44,133 | Product the coupon applies to, FK | ID, PROD, PROMO | High |
| `CAMPAIGN` | 30 | Campaign the coupon belongs to, FK | ID, CAMP | High |

A coupon covers a median of 12 products (mean 98.8, max 14,477 — one coupon covers 15.7% of the entire catalogue). 171 coupon UPCs appear in more than one campaign, so `COUPON_UPC` alone is **not** a primary key; `(COUPON_UPC, CAMPAIGN)` gives 1,397 distinct pairs.

**Data quality:** 5,164 rows (4.15%) are **exact duplicates** — the same `(COUPON_UPC, PRODUCT_ID, CAMPAIGN)` triple repeated. De-duplicating leaves 119,384 rows. These will fan out any join and inflate coupon-level product counts by ~4%.

**Critical gap: this file contains no coupon face value, no discount amount, no discount percentage, and no expiry.** We know a coupon exists and what it covers, but not what it was worth. See Section 12 (ROI) and Section 13.

### 2.8 `coupon_redempt.csv` — 2,318 rows × 4 columns

Redemption fact. `(household_key, DAY, COUPON_UPC, CAMPAIGN)` is unique; no exact duplicate rows.

| Column | Unique | Min | Max | Meaning | Class | Confidence |
|---|---:|---:|---:|---|---|---|
| `household_key` | 434 | 1 | 2,500 | Redeeming household, FK | ID, CUST | High |
| `DAY` | 328 | 225 | 704 | Day of redemption, same index as transactions | DATE | High |
| `COUPON_UPC` | 556 | — | — | Coupon redeemed, FK | ID, PROMO | High |
| `CAMPAIGN` | 30 | 1 | 30 | Campaign, FK | ID, CAMP | High |

434 of the 1,584 targeted households redeemed at least one coupon — a **27.4% household-level redemption rate**. Only 556 of the 1,135 issued coupons were ever redeemed (49.0%). Every one of the 2,318 redemptions falls **inside** its campaign's `START_DAY`–`END_DAY` window (0 violations) — a strong internal-consistency signal.

**Important limitation: this file does not identify which basket or which product the redemption applied to.** It records household + day + coupon only. Linking a redemption to the actual purchase requires joining on `household_key` + `DAY` to transactions and then intersecting with the coupon's product list — an approximate join, and one that will be ambiguous whenever a household bought several covered products the same day.
---

## 4. Dataset relationships

### 4.1 Primary keys (all verified empirically)

| Table | Primary key | Verified |
|---|---|---|
| `product` | `PRODUCT_ID` | ✅ 92,353 / 92,353 unique |
| `hh_demographic` | `household_key` | ✅ 801 / 801 unique |
| `campaign_desc` | `CAMPAIGN` | ✅ 30 / 30 unique |
| `campaign_table` | `(household_key, CAMPAIGN)` | ✅ no duplicates |
| `coupon_redempt` | `(household_key, DAY, COUPON_UPC, CAMPAIGN)` | ✅ no duplicates |
| `transaction_data` | `(BASKET_ID, PRODUCT_ID)` | ✅ no duplicates on 2.6M rows |
| `coupon` | `(COUPON_UPC, PRODUCT_ID, CAMPAIGN)` | ❌ **fails** — 5,164 exact duplicate rows |
| `causal_data` | `(PRODUCT_ID, STORE_ID, WEEK_NO)` | ❌ **fails** — 15,245 rows share a key (legitimate multi-placement, not error) |

Two tables therefore have **no natural primary key as delivered.** Both need a documented de-duplication or aggregation rule before they can be joined safely.

### 4.2 Foreign keys and referential integrity (all verified empirically)

| Foreign key | Orphan distinct values | Orphan rows | Verdict |
|---|---:|---:|---|
| `transaction.PRODUCT_ID` → `product.PRODUCT_ID` | 0 | 0 | ✅ Perfect |
| `coupon.PRODUCT_ID` → `product.PRODUCT_ID` | 0 | 0 | ✅ Perfect |
| `campaign_table.CAMPAIGN` → `campaign_desc.CAMPAIGN` | 0 | 0 | ✅ Perfect |
| `coupon.CAMPAIGN` → `campaign_desc.CAMPAIGN` | 0 | 0 | ✅ Perfect |
| `coupon_redempt.CAMPAIGN` → `campaign_desc.CAMPAIGN` | 0 | 0 | ✅ Perfect |
| `coupon_redempt.COUPON_UPC` → `coupon.COUPON_UPC` | 0 | 0 | ✅ Perfect |
| `campaign_table.household_key` → `transaction.household_key` | 0 | 0 | ✅ Perfect |
| `coupon_redempt.household_key` → `transaction.household_key` | 0 | 0 | ✅ Perfect |
| `causal_data.PRODUCT_ID` → `product.PRODUCT_ID` | 0 | 0 | ✅ Perfect |
| `causal_data.STORE_ID` → `transaction.STORE_ID` | 0 | 0 | ✅ Perfect |
| `transaction.household_key` → `hh_demographic.household_key` | 1,699 | 1,168,429 (45.0%) | ⚠️ **Partial coverage by design, not corruption** |
| `campaign_table.household_key` → `hh_demographic.household_key` | 824 | 2,995 (41.6%) | ⚠️ Same cause |
| `coupon_redempt.household_key` → `hh_demographic.household_key` | 123 | 462 (19.9%) | ⚠️ Same cause |

**Read the three warnings correctly.** They are not broken relationships. `transaction_data` is the household master (2,500 households, all keys valid everywhere); `hh_demographic` simply only holds 801 of them. **Every demographic-segmented analysis silently drops 45% of transaction rows unless you explicitly bucket the rest as "Demographics unknown".** This is the single easiest way for the team to publish a wrong number in front of judges.

### 4.3 Missing entity: there is no STORE dimension

`STORE_ID` appears in `transaction_data` and `causal_data` and nowhere else. There is no store master table, no store attributes, and no geographic column of any kind. `STORE_ID` is a **phantom dimension** — a key with no dimension table behind it.

### 4.4 ER diagram

```mermaid
erDiagram
    PRODUCT ||--o{ TRANSACTION_DATA : "sold as"
    PRODUCT ||--o{ CAUSAL_DATA : "promoted as"
    PRODUCT ||--o{ COUPON : "covered by"

    STORE_PHANTOM ||--o{ TRANSACTION_DATA : "rings up"
    STORE_PHANTOM ||--o{ CAUSAL_DATA : "runs promo in"

    HH_DEMOGRAPHIC |o--o{ TRANSACTION_DATA : "describes (32% coverage)"
    HH_DEMOGRAPHIC |o--o{ CAMPAIGN_TABLE : "describes (32% coverage)"
    HH_DEMOGRAPHIC |o--o{ COUPON_REDEMPT : "describes (32% coverage)"

    CAMPAIGN_DESC ||--o{ CAMPAIGN_TABLE : "targeted at"
    CAMPAIGN_DESC ||--o{ COUPON : "issues"
    CAMPAIGN_DESC ||--o{ COUPON_REDEMPT : "redeemed under"
    COUPON ||--o{ COUPON_REDEMPT : "redeemed as"

    TRANSACTION_DATA {
        int household_key FK "2500 distinct"
        bigint BASKET_ID "276484 baskets"
        int DAY "1-711"
        int PRODUCT_ID FK "92339 distinct"
        int QUANTITY "UoM varies by dept"
        float SALES_VALUE "net revenue"
        int STORE_ID FK "582 stores"
        float RETAIL_DISC "negative, retailer funded"
        int TRANS_TIME "HHMM"
        int WEEK_NO "1-102"
        float COUPON_DISC "negative, mfr funded"
        float COUPON_MATCH_DISC "negative, retailer funded"
    }
    CAUSAL_DATA {
        int PRODUCT_ID FK "68377 distinct"
        int STORE_ID FK "115 stores ONLY"
        int WEEK_NO "9-101 ONLY"
        string display "10 codes, 0=no display"
        string mailer "11 codes, 0=no ad"
    }
    PRODUCT {
        int PRODUCT_ID PK "92353"
        int MANUFACTURER "6476 anonymised"
        string DEPARTMENT "44 values"
        string BRAND "National or Private"
        string COMMODITY_DESC "308 categories"
        string SUB_COMMODITY_DESC "2383 subcategories"
        string CURR_SIZE_OF_PRODUCT "33% blank"
    }
    HH_DEMOGRAPHIC {
        string AGE_DESC "6 bands"
        string MARITAL_STATUS_CODE "A B U undefined"
        string INCOME_DESC "12 bands"
        string HOMEOWNER_DESC "5 values"
        string HH_COMP_DESC "6 values"
        string HOUSEHOLD_SIZE_DESC "ordinal 1-5+"
        string KID_CATEGORY_DESC "ordinal 1-3+"
        int household_key PK "801 only"
    }
    CAMPAIGN_DESC {
        string DESCRIPTION "TypeA TypeB TypeC"
        int CAMPAIGN PK "1-30"
        int START_DAY "224-659"
        int END_DAY "264-719"
    }
    CAMPAIGN_TABLE {
        string DESCRIPTION "denormalised"
        int household_key FK "1584 targeted"
        int CAMPAIGN FK "30"
    }
    COUPON {
        bigint COUPON_UPC "1135 coupons"
        int PRODUCT_ID FK "44133 products"
        int CAMPAIGN FK "30"
    }
    COUPON_REDEMPT {
        int household_key FK "434 redeemers"
        int DAY "225-704"
        bigint COUPON_UPC FK "556 redeemed"
        int CAMPAIGN FK "30"
    }
    STORE_PHANTOM {
        int STORE_ID PK "NO TABLE EXISTS"
        string no_name "not available"
        string no_geography "not available"
    }
```

### 4.5 Recommended join paths

| Question | Join path | Caution |
|---|---|---|
| Weekly sales by product & store | `transaction_data` grouped by `PRODUCT_ID, STORE_ID, WEEK_NO` | Baseline unit of analysis |
| Was this product promoted here this week? | ↑ **left** join `causal_data` (pre-aggregated to one row per key) | Unmatched = **not promoted**, not missing |
| Category / department view | `transaction_data` → `product` on `PRODUCT_ID` | Clean, 0 orphans |
| Was this household targeted? | `transaction_data` → `campaign_table` on `household_key`, filter `DAY` between campaign `START_DAY`/`END_DAY` | Needs a range join, not an equi-join |
| Coupon-driven purchase | `coupon_redempt` → `coupon` on `(COUPON_UPC, CAMPAIGN)` → `transaction_data` on `household_key` + `DAY` + `PRODUCT_ID` | Approximate; de-duplicate `coupon` first |
| Demographic cut | `transaction_data` → `hh_demographic` on `household_key` | **LEFT join only**; bucket nulls as "Unknown" |

---

## 5. Time analysis

There is **no calendar date anywhere in the dataset.** Time is expressed exclusively as integer offsets from an unstated start.

| Property | Value |
|---|---|
| Earliest observation | `DAY = 1`, `WEEK_NO = 1` |
| Latest observation | `DAY = 711`, `WEEK_NO = 102` |
| Total duration | 711 days ≈ 101.6 weeks ≈ **23.4 months** |
| Distinct days present | 711 of 711 — **zero missing days** |
| Distinct weeks present | 102 of 102 — **zero missing weeks** |
| Day → week rule | `WEEK_NO = floor((DAY + 1) / 7) + 1`, verified on all 711 days |
| Days per week | 100 weeks have exactly 7 days; week 1 has 5 (days 1–5); week 102 has 6 (days 706–711) |
| Intraday time | `TRANS_TIME` as HHMM, 0000–2359, 1,440 distinct values, 0 invalid |

**Granularity.** The dataset is genuinely **multi-grain**:

| Table | Grain | Time key |
|---|---|---|
| `transaction_data` | Transaction line item (sub-daily, timestamped to the minute) | `DAY` + `TRANS_TIME` |
| `causal_data` | **Weekly** promotion event per store × product | `WEEK_NO` |
| `campaign_desc` | Campaign interval (multi-week) | `START_DAY`–`END_DAY` |
| `coupon_redempt` | Daily event | `DAY` |

Because promotion state is only known **weekly**, the analytical grain for all promotion work must be **product × store × week**. Modelling at a daily grain would imply precision the promotion data does not have.

### 5.1 Calendar consistency and two panel artefacts you must handle

The day and week indices are internally perfect — no gaps, no broken dates, no impossible values. But two edge artefacts are visible in the weekly sales series and both will corrupt a naive baseline:

**Ramp-in.** The panel does not start at full size. Weekly `SALES_VALUE` for weeks 1–5 is $5,211 → $10,821 → $13,498 → $15,966 → $20,140, against a steady-state median of ~$84,937 (weeks 25–95 typical range $79k–$90k). Week 1 is **6% of a normal week**. Households are onboarded gradually, not all at once.

**Truncation.** Week 102 covers only 6 days and closes at $71,969, and week 1 covers only 5 days. Both are partial weeks.

**Recommendation (High confidence):** restrict all baseline and lift estimation to a stable window. Weeks **10–101** is the defensible choice — it is also exactly the window where `causal_data` exists (weeks 9–101), so it costs nothing extra.

### 5.2 Campaign calendar

| Property | Value |
|---|---|
| First campaign starts | `DAY 224` (week 33) |
| Last campaign ends | `DAY 719` — **8 days beyond the last transaction (day 711)** |
| Clean pre-campaign period | days 1–223 (223 days, ~32 weeks) with **zero campaigns running** |
| Days with ≥1 campaign live | 100% of days 224–719 |
| Days with ≥2 campaigns live | 88.5% |
| Max concurrent campaigns | **6** |
| Mean concurrent campaigns | 2.88 |

Two consequences, both important:

1. **Campaign 24 (TypeB, days 659–719) is truncated** — its last 8 days have no transaction data. Any ROI or lift measured for campaign 24 is measured on an incomplete window and will understate it.
2. **Campaigns overlap heavily.** With a mean of 2.88 concurrent campaigns and a max of 6, *no campaign after day 224 can be evaluated in isolation using a simple during-vs-before comparison.* Targeted vs non-targeted household comparison within the same period is the only clean design available — and it is available, because 916 households were never targeted at all.

The 223-day clean pre-period is a genuine asset: it gives an untreated baseline for every household before any campaign existed.
---

## 6. Promotion analysis — how promotions actually appear in this dataset

**Headline finding: there are two entirely separate promotion systems in this data, and they do not join to each other.**

```
SYSTEM 1 — STORE-LEVEL TRADE PROMOTION (mass market)
    causal_data.display   in-store placement, weekly, 115 stores
    causal_data.mailer    circular/flyer placement, weekly, 115 stores
    transaction.RETAIL_DISC   the realised money: $1,398,335 (99.5% of all discount)
    → no campaign ID, no coupon, not household-targeted

SYSTEM 2 — HOUSEHOLD-TARGETED COUPON CAMPAIGN (1-to-1 marketing)
    campaign_desc     30 campaigns, TypeA/B/C, with start/end days
    campaign_table    which of 1,584 households got which campaign
    coupon            which of 1,135 coupons cover which of 44,133 products
    coupon_redempt    2,318 redemptions by 434 households
    transaction.COUPON_DISC + COUPON_MATCH_DISC   the realised money: $50,187 (0.5%)
    → no store dimension, no display/mailer link
```

There is **no key connecting a campaign to a display or a mailer placement**, and no key connecting a coupon to a store. A product could be on a front-page mailer feature *and* covered by a TypeA coupon in the same week, and the data would not tell you those were one coordinated promotion or two unrelated ones.

### 6.1 Every promotion-related field, by system

| Field | File | System | What it tells you | What it does NOT tell you |
|---|---|---|---|---|
| `display` | `causal_data` | 1 | In-store placement tier that week, 10 codes | Whether price changed; how long within the week; facings/space |
| `mailer` | `causal_data` | 1 | Circular placement/prominence that week, 11 codes | Circulation volume; cost of the ad; which stores got which version |
| `RETAIL_DISC` | `transaction_data` | 1 | Realised retailer-funded discount, per line, in dollars | Whether it was a promo price, a loyalty price, or a markdown |
| `CAMPAIGN` | 4 files | 2 | Campaign identity | What the campaign offered, its budget, or its channel |
| `DESCRIPTION` (TypeA/B/C) | `campaign_desc`, `campaign_table` | 2 | Campaign type label | **What A, B and C actually mean** |
| `START_DAY` / `END_DAY` | `campaign_desc` | 2 | Campaign live window | Send date vs live date; number of waves |
| `household_key` in `campaign_table` | — | 2 | Who was targeted | Whether they opened/saw it; the control group definition |
| `COUPON_UPC` | `coupon`, `coupon_redempt` | 2 | Coupon identity and product coverage | **Face value / discount amount / expiry** |
| `COUPON_DISC` | `transaction_data` | 2 | Realised manufacturer coupon discount, per line | Which specific coupon UPC generated it |
| `COUPON_MATCH_DISC` | `transaction_data` | 2 | Retailer's match of the above, per line | Same |

There is **no** bundle field, no gift/GWP field, no "buy one get one" flag, no offer-mechanic field, and no promotion price field anywhere in the dataset. Promotion *mechanics* beyond placement are simply not recorded; only the *money* is, via `RETAIL_DISC`.

### 6.2 How much of the business is promoted (measured)

| Measure | Value |
|---|---:|
| Transaction lines carrying any retailer discount | 1,303,062 of 2,595,732 = **50.2%** |
| Median discount depth when discounted | 24.62% off gross |
| Overall retailer discount depth | 14.78% of gross revenue |
| Weekly discount depth — range across 102 weeks | 12.63% to 18.05% (mean 14.89%, sd 1.05pp) |
| Transaction lines with a manufacturer coupon | 36,422 = 1.40% |
| Transaction lines with a coupon match | 17,449 = 0.67% |

Half of all sales lines are discounted, and the discount rate is remarkably stable week to week (sd of only 1.05 percentage points). This is a chronically promoted business — **"promoted vs not promoted" is close to a 50/50 split, not a rare event.** That is good news for statistical power and bad news for anyone assuming an undiscounted baseline exists.

### 6.3 Promotion coverage — the biggest constraint in the dataset

`causal_data` does **not** cover the whole business:

| Dimension | Covered by `causal_data` | Present in `transaction_data` | Coverage |
|---|---:|---:|---:|
| Stores | 115 | 582 | **19.8%** |
| Weeks | 93 (weeks 9–101) | 102 (weeks 1–102) | 91.2% |
| Products | 68,377 | 92,339 | 74.1% |

Every causal store and every causal product also appears in transactions (0 orphans in that direction), so the coverage is a strict subset, not a mismatch.

Measured impact on the sales base:

| Scope | % of transaction rows | % of `SALES_VALUE` |
|---|---:|---:|
| Product appears somewhere in `causal_data` | 90.05% | 82.36% |
| Store appears somewhere in `causal_data` | 98.57% | — |
| **All three at once** (causal store AND week 9–101 AND causal product) | **86.40%** | **79.03%** |

So roughly **79% of revenue sits in a scope where promotion state is observable**, and 21% does not. The 467 non-causal stores are overwhelmingly tiny — the store distribution is extremely skewed (median 4 baskets per store, 389 of 582 stores active in fewer than 10 weeks) — so the loss is much smaller in revenue than in store count.

We also measured the actual row-level join yield on weeks 50–52: of 85,094 transaction lines **across all 582 stores**, **21.71%** matched a `causal_data` row (20.38% of that window's sales value). The unmatched 78% is a mixture of two very different things — lines that were genuinely not promoted (inside the 115 covered stores) and lines whose promotion state is simply unknown (the other 467 stores). Separating those two is exactly what the scope filter in Section 10 (Q2/Q4) exists to do: inside the covered scope, unmatched really does mean not promoted, and that is the control group promotion analysis needs.

Descriptively, among matched (promoted) lines in weeks 50–52, 86.3% also carried a `RETAIL_DISC`. Placement and price discount travel together most of the time but not always — which is what makes it possible to separate the two effects. *(Descriptive only; no causal claim.)*

---

## 7. Sales analysis

### 7.1 Which fields represent what

| Business concept | Available? | Field / formula |
|---|---|---|
| Sales quantity | ✅ Direct | `QUANTITY` (⚠️ unit of measure varies — Section 10, Issue Q1) |
| Gross sales / regular-price revenue | ✅ Derivable | `SALES_VALUE − RETAIL_DISC − COUPON_MATCH_DISC` |
| Net sales / revenue to retailer | ✅ Direct | `SALES_VALUE` |
| Retailer-funded discount | ✅ Direct | `−RETAIL_DISC` and `−COUPON_MATCH_DISC` |
| Manufacturer-funded discount | ✅ Direct | `−COUPON_DISC` |
| Effective unit price paid | ✅ Derivable | `SALES_VALUE / QUANTITY` (guard `QUANTITY = 0`) |
| Regular unit price | ✅ Derivable | `(SALES_VALUE − RETAIL_DISC − COUPON_MATCH_DISC) / QUANTITY` |
| Basket size / trip value | ✅ Derivable | Aggregate by `BASKET_ID` |
| **Cost of goods sold** | ❌ **Absent** | — |
| **Gross profit** | ❌ **Absent** | — |
| **Margin %** | ❌ **Absent** | — |
| **Promotion execution cost** | ❌ **Absent** | — |
| **Coupon face value** | ❌ **Absent** | — |

We searched every column of every file for cost, margin, profit and COGS tokens. **Zero matches.** This is the dataset's defining financial limitation and it propagates directly into the ROI question in Section 12.

### 7.2 Relationships between the sales measures

```
                    QUANTITY × regular unit price
                                │
                    GROSS REVENUE  $9,463,373.73        (100.0%)
                                │
              ┌─────────────────┴──────────────────┐
              │                                    │
     RETAIL_DISC  −$1,398,334.84  (14.78%)   SALES_VALUE  $8,057,463.08  (85.14%)
     COUPON_MATCH_DISC −$7,575.81 ( 0.08%)          = net revenue to retailer
     ── both retailer funded ──                            │
                                                  COUPON_DISC −$42,611.54
                                                  paid by the manufacturer;
                                                  shopper pays less, retailer
                                                  revenue is unchanged
```

Verified identities: `SALES_VALUE ≥ 0` on **all** 2,595,732 rows (0 negatives — no returns or refunds are present in this file). `COUPON_DISC ≤ 0` and `COUPON_MATCH_DISC ≤ 0` on every row. `COUPON_MATCH_DISC ≠ 0` implies `COUPON_DISC ≠ 0` on **every** row (0 exceptions) — the retailer never matched a coupon that wasn't used, which is exactly right.

### 7.3 Sales concentration

| Cut | Result |
|---|---|
| Top 2 departments (GROCERY $4.09M, DRUG GM $1.06M) | **63.9%** of revenue |
| Top 10 stores | 19.4% of revenue |
| Top 1,000 products (of 92,339) | 38.7% of revenue |
| Top 5,000 products | 63.4% of revenue |
| Products with sales in fewer than 10 weeks | **73.0%** |
| Products with sales in ≥52 weeks | 6.8% |
| Median weeks with any sales, per product | **3** |

Departments by revenue: GROCERY $4,093,814 · DRUG GM $1,055,358 · PRODUCE $557,452 · MEAT $548,787 · KIOSK-GAS $544,222 · MEAT-PCKGD $412,437 · DELI $260,867 · PASTRY $121,740 · MISC SALES TRAN $119,960 · NUTRITION $97,669.

**Sparsity is the central modelling constraint.** With a median of 3 active weeks per product, the product × store × week matrix has 2,370,784 populated cells out of a theoretical 92,339 × 582 × 102 ≈ 5.5 **billion** — about 0.04% dense. Baselines cannot be estimated per product per store for most of the catalogue. The practical scope for reliable promotion measurement is roughly the **top 1,000–5,000 products**, which still covers 39–63% of revenue.

### 7.4 Basket and household behaviour

| Measure | Median | Mean | Max |
|---|---:|---:|---:|
| Distinct products per basket | 5 | 9.4 | 168 |
| Basket value ($) | 17.07 | 29.14 | 961.49 |
| Baskets per household | 79 | 110.6 | 1,300 |
| Active weeks per household | 50 | 49.6 | 102 |
| Total spend per household ($) | 2,157.75 | 3,222.99 | 38,319.79 |

Only 0.04% of households are active in all 102 weeks, and 14.7% are active in fewer than 20 weeks. **Household attrition and onboarding are real** and must be controlled for in any before/after comparison — otherwise campaign "lift" will partly measure panel composition change.

---

## 8. Product hierarchy

The hierarchy is four levels deep and is **not strictly hierarchical**.

```
DEPARTMENT              44 values      e.g. GROCERY, DRUG GM, PRODUCE
   └── COMMODITY_DESC   308 values     e.g. BREAD, YOGURT, FRZN ICE
        └── SUB_COMMODITY_DESC  2,383  e.g. BREAD:ITALIAN/FRENCH
             └── PRODUCT_ID     92,353 (SKU level, the leaf)

Cross-cutting attributes (NOT levels of the hierarchy):
   BRAND                 2 values      National (78,537) / Private (13,816) — a private-label FLAG
   MANUFACTURER          6,476 values  anonymised integer vendor IDs
   CURR_SIZE_OF_PRODUCT  4,345 values  free text, 33.1% blank
```

**Verified violations of strict hierarchy:**

- One `COMMODITY_DESC` can belong to up to **9 different departments**.
- One `SUB_COMMODITY_DESC` can belong to up to **20 different commodities** — worst offenders are generic labels reused across departments: `SEASONAL` (20 commodities), `MISC` (14), `MISC SALES TRANS` (13), `DECOR` (12), `EASTER BASKETS` (11).

**Consequence:** `SUB_COMMODITY_DESC` alone is **not** a valid grouping key. Always group on the concatenated path `DEPARTMENT + COMMODITY_DESC + SUB_COMMODITY_DESC`, or you will merge Easter baskets in Floral with Easter baskets in Grocery.

**What is missing:** there is no SKU description or product name, no brand name, no UPC/EAN, no pack-count field, and no normalised size/unit-of-measure. `CURR_SIZE_OF_PRODUCT` is free text mixing OZ, LB, ML, LTR, CT and non-numeric tokens like `XLRG`, blank on 30,607 products — it needs a parser before it can support any price-per-unit comparison.

**Recommended cannibalisation grouping.** `SUB_COMMODITY_DESC` (within its full path) is the right "substitute set" definition — 2,383 groups averaging ~39 products each is a sensible granularity for detecting switching. `COMMODITY_DESC` (308 groups) is the right level for category-level halo/pantry-loading effects.

---

## 9. Geography hierarchy

**There is no geography in this dataset.** We searched every column of all eight files for city, state, province, region, ZIP, postal, country, distributor, branch, market, division, latitude, longitude and address tokens. **Zero matches.**

| Requested level | Available? | Notes |
|---|---|---|
| Province / State | ❌ | Absent |
| Region | ❌ | Absent |
| City | ❌ | Absent |
| Distributor | ❌ | Absent |
| Branch | ❌ | Absent |
| **Store** | ⚠️ **ID only** | `STORE_ID`, 582 values, no attributes, no dimension table |

The only usable "geography" is the store itself, and even that is a bare integer. What can be derived from behaviour rather than from attributes:

| Measured store fact | Value |
|---|---|
| Stores in transactions | 582 |
| Stores with promotion data | 115 (19.8%) |
| Baskets per store — median | **4** |
| Baskets per store — mean / max | 475 / 7,724 |
| Stores active in all 102 weeks | 50 |
| Stores active in fewer than 10 weeks | **389 (66.8%)** |
| Top 10 stores' share of revenue | 19.4% |
| Distinct stores shopped per household — median | 5 (mean 5.5, max 30) |

The store base is extremely skewed: 50 stores look like real, continuously-trading outlets, while 389 have almost no presence — these are most likely stores visited incidentally by panel households while travelling, not stores in the retailer's core estate. **Recommendation:** define an explicit "core store" set (e.g. stores active in ≥80 of 102 weeks, or the 115 stores that appear in `causal_data`) and scope all store-level analysis to it. Do not present "582 stores" as the estate size to judges.

A pseudo-hierarchy can be *derived* — cluster stores by their product mix or by which households shop them — but that is a modelling choice, not data, and it must be labelled as such.
---

## 10. Data Quality Report

All 20 issues below are measured. Severity reflects **business risk if the issue is not handled**, not the number of affected rows.

### 🔴 CRITICAL — blocks or invalidates a headline deliverable

**Q1 · `QUANTITY` has an inconsistent unit of measure across departments**
23,101 rows (0.89%) have `QUANTITY > 1000`, up to 89,638. Every one of them is in `KIOSK-GAS` (20,237) or `MISC SALES TRAN` (2,864), and 23,095 of them sit in the commodity `COUPON/MISC ITEMS`. Their implied unit price is $0.0017–$0.0033 (median $0.0023) — consistent with **fuel recorded in thousandths of a gallon**, not in units. These 0.89% of rows carry **98.70% of the total `QUANTITY` sum** but only 7.50% of `SALES_VALUE`.
*Impact:* any unit-based metric computed across the whole file — units sold, units per basket, unit lift, price elasticity — is wrong by roughly two orders of magnitude.
*Handling:* exclude `KIOSK-GAS` and `MISC SALES TRAN` from all unit-based analysis, or analyse units strictly within department. Revenue-based metrics are unaffected.

**Q2 · `causal_data` is a promotion-event log, not a promotion grid**
Zero rows have `display='0'` AND `mailer='0'` simultaneously (verified on the full 10×11 cross-tab of all 36.8M rows). Non-promotion is encoded as row absence.
*Impact:* a left join that treats unmatched rows as "unknown" rather than "not promoted" destroys the control group and inverts every lift estimate.
*Handling:* after left-joining, fill unmatched `display`/`mailer` with `'0'` **within the covered scope only** (115 stores, weeks 9–101, and only for products that appear in `causal_data`). Outside that scope, promotion state is genuinely unknown and rows must be excluded, not defaulted.

**Q3 · No cost, margin or profit data exists**
Zero columns matching cost / margin / profit / COGS in any file.
*Impact:* true promotional ROI cannot be computed. See Section 12.
*Handling:* switch the headline metric to **Return on Discount Spend** (incremental gross revenue ÷ retailer discount dollars), which is fully computable, and treat any margin-based number as an explicitly-labelled scenario assumption.

### 🟠 HIGH — will produce materially wrong numbers if ignored

**Q4 · `causal_data` covers only 19.8% of stores (115 of 582) and weeks 9–101**
79.03% of `SALES_VALUE` falls inside the covered scope; 20.97% has no observable promotion state.
*Handling:* declare the analysis scope explicitly and report the covered revenue share alongside every promotion metric.

**Q5 · `hh_demographic` covers only 32.04% of households (801 of 2,500)**
An inner join silently drops 1,168,429 transaction rows (45.01%).
*Handling:* LEFT join only; bucket the remainder as "Demographics unknown" and show it as a visible segment, never as a silent drop.

**Q6 · `causal_data` has no unique key — 15,245 rows share `(PRODUCT_ID, STORE_ID, WEEK_NO)`**
Diagnosed on weeks 50–52: 1,240 key-duplicate rows, **0 exact duplicates**. They are real simultaneous placements (e.g. `display=0,mailer=D` plus `display=6,mailer=D` for the same product-store-week).
*Handling:* pre-aggregate to one row per key before joining — e.g. `any(display != '0')`, `any(mailer != '0')`, plus a "best" placement code. Never `merge` raw.

**Q7 · `coupon.csv` contains 5,164 exact duplicate rows (4.15%)**
De-duplicating leaves 119,384 rows.
*Handling:* `drop_duplicates()` on load. Without it, coupon-product coverage counts are inflated ~4% and any coupon join fans out.

**Q8 · Campaigns overlap almost continuously**
Mean 2.88 concurrent campaigns, max 6, 88.5% of campaign days have ≥2 live.
*Handling:* do not use before/after windows for campaign attribution. Use targeted-vs-untargeted household comparison (916 never-targeted households are available as a control pool).

**Q9 · No calendar dates — seasonality and holidays are unrecoverable**
Time exists only as integer day/week offsets with no anchor.
*Handling:* seasonality can be modelled as an empirical week-of-year-index effect but **cannot be attributed to real events** (Christmas, Thanksgiving, back-to-school). State this limitation in the deliverable rather than inventing a mapping.

### 🟡 MEDIUM — needs an explicit, documented decision

**Q10 · Panel ramp-in and truncation.** Weeks 1–5 run $5,211 → $20,140 vs a steady-state median of ~$84,937; week 1 has 5 days, week 102 has 6. *Handling:* restrict to weeks 10–101.

**Q11 · Coupon face value is absent.** 1,135 coupons with no discount amount, percentage or expiry. *Handling:* use realised `COUPON_DISC` from transactions as the observed value; never infer a face value.

**Q12 · Sub-commodity is not unique across commodities.** One `SUB_COMMODITY_DESC` maps to up to 20 commodities; one `COMMODITY_DESC` to up to 9 departments. *Handling:* always group on the full concatenated path.

**Q13 · Product hierarchy has encoded blanks.** 15 products have a whitespace `DEPARTMENT`/`COMMODITY_DESC`/`SUB_COMMODITY_DESC`; 490 carry the literal `NO COMMODITY DESCRIPTION`; **30,607 (33.1%)** have a blank `CURR_SIZE_OF_PRODUCT`. *Handling:* convert whitespace to explicit nulls on load; exclude size-dependent analysis for the 33%.

**Q14 · 18,850 rows (0.73%) have `SALES_VALUE = 0`.** Of these, 4,451 have `QUANTITY > 0` (free / fully-discounted goods) and 14,399 have `QUANTITY = 0` too. Separately, 67 rows have `QUANTITY = 0` with positive revenue. *Handling:* keep them (giveaways are real promotion events) but exclude from unit-price calculations to avoid divide-by-zero.

**Q15 · Campaign 24 is truncated.** TypeB, days 659–719, but transactions stop at day 711 — the last 8 days are missing. *Handling:* exclude campaign 24 from campaign ranking, or flag it as measured on a partial window.

**Q16 · `HOUSEHOLD_SIZE_DESC` and `KID_CATEGORY_DESC` are ordinal strings** with `5+` / `3+` top-codes. *Handling:* map to explicit ordered categories; do not cast to int.

### 🟢 LOW — cosmetic or negligible volume, but document the choice

**Q17 · 36 rows have a positive `RETAIL_DISC`** (max +$3.99). Most are floating-point artefacts (values like `2.22e-16`); only 2 are materially positive. One row produces a negative computed gross revenue. *Handling:* round monetary columns to 2dp on load; clip the 2 genuine rows or exclude them.

**Q18 · 26 rows have `|RETAIL_DISC| > gross revenue`** — a >100% discount. Negligible volume. *Handling:* flag and exclude from depth calculations.

**Q19 · 942 baskets (0.34%) have zero total value.** Likely voided or fully-couponed trips. *Handling:* exclude from basket-value averages.

**Q20 · 14 products in `product.csv` never appear in any transaction**, and `MANUFACTURER` runs 1–6,477 with 6,476 distinct values (one integer unused). Both are harmless.

**What we did NOT find** — worth stating positively: zero true NULLs anywhere; zero exact duplicate rows in `transaction_data`, `product`, `hh_demographic`, `campaign_desc`, `campaign_table` and `coupon_redempt`; zero missing days and zero missing weeks; zero broken dates; zero negative `SALES_VALUE`; zero invalid `TRANS_TIME`; zero campaigns ending before they start; zero redemptions outside their campaign window; and perfect referential integrity on all 10 genuine foreign keys.

**This is a clean dataset with structural constraints, not a dirty one.** The risks are almost entirely about *interpretation*, not corruption.

---

## 11. Business Data Dictionary

| Column (table) | Business meaning | Why it matters to the business | How we will use it |
|---|---|---|---|
| `household_key` (transaction) | The shopper household | The unit of loyalty, targeting and lifetime value | Panel identity; treatment vs control assignment; cannibalisation at basket level |
| `BASKET_ID` (transaction) | One shopping trip | Trips are how retailers think about frequency vs basket size | Basket size, trip incidence, halo and cross-category effects |
| `DAY` / `WEEK_NO` (transaction) | Time index since panel start | Defines pre/post windows for every promotion measurement | Weekly aggregation; baseline window; event-time alignment |
| `PRODUCT_ID` (transaction, product, causal, coupon) | The item sold/promoted | The atomic decision unit for promotion planning | Join spine across sales, promotion and coupon data |
| `QUANTITY` (transaction) | Units on the line | Volume lift is the physical measure of promotion success | Unit lift — **within department only** (see Q1) |
| `SALES_VALUE` (transaction) | Net revenue received by the retailer | The actual top line; what a promotion has to grow | Revenue lift, incremental revenue, ranking metric |
| `RETAIL_DISC` (transaction) | Retailer-funded discount given away | **This is the promotion investment.** 99.5% of all discount dollars. | Denominator of Return on Discount Spend; discount depth |
| `COUPON_DISC` (transaction) | Manufacturer-funded coupon discount | Costs the retailer nothing — must not be counted as retailer investment | Separating funded vs self-funded promotion |
| `COUPON_MATCH_DISC` (transaction) | Retailer's match of a manufacturer coupon | Retailer-funded, so it belongs in investment | Added to discount spend |
| `STORE_ID` (transaction, causal) | The outlet | Execution varies store to store; also defines the promo scope | Store-level control/exposed design; core-store filter |
| `TRANS_TIME` (transaction) | Time of day of the trip | Daypart shopping missions differ | Optional segmentation; low priority for MVP |
| `display` (causal) | In-store placement tier that week | Space and prominence are the retailer's main non-price lever | Promotion mechanic feature; effect decomposition vs price |
| `mailer` (causal) | Weekly circular placement that week | The main paid awareness channel | Promotion mechanic feature; front-page vs interior premium |
| `DEPARTMENT` (product) | Top merchandising level | How the business is organised and P&L'd | Reporting rollup; margin-assumption grouping |
| `COMMODITY_DESC` (product) | Category | The level at which buyers plan promotions | Category-level halo and pantry-loading |
| `SUB_COMMODITY_DESC` (product) | Sub-category | The natural **substitute set** | **Primary cannibalisation grouping** (use full path) |
| `BRAND` (product) | National vs Private label | Private-label margin and strategy differ fundamentally | Segment split; margin-assumption grouping |
| `MANUFACTURER` (product) | Anonymised supplier | Determines who funds a promotion | Supplier-funded vs retailer-funded view |
| `CURR_SIZE_OF_PRODUCT` (product) | Pack size, free text | Needed for like-for-like price comparison | Only after parsing; 33% unusable |
| `CAMPAIGN` (campaign_*, coupon*) | A marketing campaign | The object being ranked and budgeted | Campaign ranking spine |
| `DESCRIPTION` — TypeA/B/C (campaign_desc) | Campaign type | Different types imply different cost and reach | Grouping only — **labels undefined, do not interpret** |
| `START_DAY` / `END_DAY` (campaign_desc) | Campaign live window | Defines exposure period per household | Range join to transactions |
| `household_key` (campaign_table) | Who was targeted | The treatment group definition | Treatment flag; 916 untargeted households form the control pool |
| `COUPON_UPC` (coupon, redempt) | The coupon | The offer instrument | Offer-level response rates |
| `DAY` (coupon_redempt) | When redeemed | Response latency after campaign start | Time-to-redemption; engagement |
| `AGE_DESC`, `INCOME_DESC`, `HH_COMP_DESC`, `HOUSEHOLD_SIZE_DESC`, `KID_CATEGORY_DESC`, `HOMEOWNER_DESC` (hh_demographic) | Household profile | Who responds to which promotion — the targeting story | Response segmentation, **on 32% of households only** |
| `MARITAL_STATUS_CODE` (hh_demographic) | Coded marital status | Potential segmentation | **Do not label A/B/U** — meanings unverified |
---

## 12. Promotion Analytics Readiness

Verdict key: ✅ ready · ⚠️ ready with a documented constraint · ❌ not possible without external data.

### ✅ 1. Baseline estimation — READY

**Supported by:** 102 complete weeks with zero missing weeks; a 223-day fully campaign-free pre-period (days 1–223); 2,370,784 populated product × store × week cells; a stable weekly discount rate (sd 1.05pp) meaning no regime shift; and a clean derivable regular price (`SALES_VALUE − RETAIL_DISC − COUPON_MATCH_DISC`) whose within-product-week CV is exactly 0.

**Missing:** calendar dates, so real holiday effects cannot be named; and product-level sparsity — 73% of products sell in fewer than 10 weeks.

**Workaround:** restrict to weeks 10–101 and to the top ~1,000–5,000 products (39–63% of revenue). Estimate baseline on non-promoted weeks only, using a simple seasonal-naive or moving-median approach at product × store × week, falling back to product × week when a store-product cell is too thin. Keep it explainable — no ML needed.

### ⚠️ 2. Incremental sales — READY WITHIN SCOPE

**Supported by:** promotion state is observable (`display`/`mailer`) alongside actual sales for the same product-store-week; roughly 4 in 5 in-scope transaction lines are un-promoted and act as a natural control; `RETAIL_DISC` gives the realised price change.

**Missing:** promotion state for 20.97% of revenue (467 stores, weeks 1–8 and 102, and 23,962 products).

**Workaround:** compute incrementality strictly inside the causal scope (115 stores × weeks 9–101 × 68,377 products = 79.03% of revenue) and report that share on every chart. Do **not** extrapolate to the full estate silently.

### ✅ 3. Promotion effect (which mechanic works) — READY

**Supported by:** 10 display codes × 11 mailer codes, 108 of the 110 possible combinations populated, with 29 combinations exceeding 100,000 rows each; outside the two rare mailer codes `P` and `Z` the smallest combination still holds 382 rows, so nearly every mechanic has enough volume to measure. This can be crossed with discount depth from `RETAIL_DISC`, and placement and discount are correlated but not identical (86.3% of promoted lines in weeks 50–52 also had a discount, so ~14% isolate the placement effect from the price effect).

**Missing:** the display/mailer code definitions are external reference, not in the data. Nothing tells you a "front page feature" costs more than an "interior line item".

**Workaround:** report effects by code as measured, using the published labels with an explicit "vendor codebook, not in dataset" footnote. Rank mechanics by measured lift rather than by assumed prominence.

### ❌ 4. ROI — NOT POSSIBLE AS TRUE ROI

**Supported by:** the *investment* side is fully measurable — `RETAIL_DISC` ($1,398,335) plus `COUPON_MATCH_DISC` ($7,576) is exactly what the retailer gave away, per line, per product, per store, per week.

**Missing — and this is the dataset's hardest limit:** no product cost, no gross margin, no COGS, no display/mailer production or space cost, and no coupon face value. Without margin you cannot compute incremental *profit*, and ROI on revenue is not ROI.

**Workarounds, in order of defensibility:**

1. **Return on Discount Spend (recommended headline).** `incremental gross revenue ÷ retailer discount dollars`. Fully computable from measured data, needs zero assumptions, and is directly actionable — "every $1 we gave away returned $X of extra revenue." Use this as the primary MVP metric.
2. **Margin-scenario ROI (clearly labelled).** Apply a user-adjustable gross-margin assumption by `DEPARTMENT` (a slider in the UI, defaulted to public grocery benchmarks) and show ROI as a *scenario*, not a fact. Sensitivity to the assumption should be visible on screen.
3. **Rank-only ROI.** If margin is roughly constant within a category, the *ranking* of promotions by return is stable even when the absolute number is unknown. Ranking is what the business actually needs to decide next quarter's plan.

**Ask the business owner before building anything margin-based:** can they supply a department-level margin table? A single 44-row lookup converts option 2 from a scenario into a real answer, and it is the highest-value external input available.

### ✅ 5. Cannibalisation — READY

**Supported by:** a full four-level product hierarchy giving 2,383 sub-commodity substitute sets and 308 category sets; basket-level data (276,484 baskets, median 5 distinct products) so within-trip substitution is observable; household panel identity so switching can be tracked over time; and a promoted/non-promoted split within the same category and week.

**Missing:** no explicit substitute or complement mapping; and the sub-commodity label is not unique across commodities.

**Workaround:** define the substitute set as the full path `DEPARTMENT + COMMODITY_DESC + SUB_COMMODITY_DESC`. Measure category-level net lift: if promoted-item lift is large but sub-commodity total lift is near zero, that is cannibalisation, stated in one sentence a judge understands. Extend to pantry loading by checking the same household's purchases in the following weeks.

### ⚠️ 6. Campaign ranking — READY FOR COUPON CAMPAIGNS ONLY

**Supported by:** 30 campaigns with clean windows; 1,584 targeted households vs **916 never-targeted** (a genuine, ready-made control pool); 100% referential integrity across all four campaign files; 2,318 redemptions all falling inside their campaign windows; and full spend and revenue per household.

**Missing:** campaign cost/budget; campaign channel; coupon face value; and — critically — **the 30 campaigns explain only 0.5% of discount dollars.** The store-level promotions in `causal_data` carry the other 99.5% but have **no campaign ID at all**, so they cannot be grouped into rankable "campaigns" as delivered.

**Workaround:** rank the 30 coupon campaigns on targeted-vs-untargeted incremental spend per household, excluding campaign 24 (truncated). Separately, construct **synthetic campaigns** for System 1 by grouping `causal_data` promotions into `(mailer code × week)` or `(category × week)` blocks — these are plannable, rankable units even without a campaign ID. Be explicit in the UI that these are two different kinds of "campaign".

### ⚠️ 7. Future recommendation / decision support — READY AS DIAGNOSTIC, NOT AS FORECAST

**Supported by:** ~92 usable weeks of history, promotion mechanics, realised discount depth, category structure, household response — enough to answer "which mechanic, at which depth, in which category, has historically returned the most per discount dollar, and where did it cannibalise?"

**Missing:** cost data (so recommendations cannot be optimised against profit), calendar dates (so recommendations cannot be scheduled against real holidays), inventory and stock-out data (so a "promotion didn't work" cannot be distinguished from "we ran out"), and competitor or market data.

**Workaround:** frame the deliverable as an evidence-based **recommender over historical performance** — "repeat this, stop that, test this" with the supporting lift and discount-spend numbers visible — rather than as a forward forecast. This is more explainable to judges and more honest.

### Readiness summary

| Capability | Verdict | Hard blocker |
|---|---|---|
| Baseline estimation | ✅ | — |
| Incremental sales | ⚠️ 79% of revenue | Causal coverage |
| Promotion effect | ✅ | — |
| **ROI** | ❌ | **No margin/cost data** |
| Cannibalisation | ✅ | — |
| Campaign ranking | ⚠️ coupon campaigns only | No campaign ID on store promotions |
| Future recommendation | ⚠️ diagnostic only | Cost, calendar, inventory |

---

## 13. Unknown fields, codes and abbreviations

**There are no Persian, Farsi or non-English abbreviations anywhere in this dataset.** All labels are US-English retail terminology. We checked every distinct value of every string column.

The following are genuinely undefined **within the files** and must not be guessed:

| Item | Where | What we know (measured) | What we must NOT claim | What we need |
|---|---|---|---|---|
| `TypeA` / `TypeB` / `TypeC` | `campaign_desc`, `campaign_table` | 5 / 19 / 6 campaigns. Median households reached: TypeA 1,076 · TypeB 166 · TypeC 41. The three largest campaigns by reach are all TypeA and carry the largest coupon books (209, 207, 209 coupons). | That TypeA = "mass", TypeB = "targeted", TypeC = "trigger", or any channel (email/direct mail/in-store). The reach pattern is suggestive, not definitive. | A campaign-type definition from the business: channel, cost per household, and targeting rule. |
| `MARITAL_STATUS_CODE` = `A`, `B`, `U` | `hh_demographic` | 340 / 117 / 344 households. `U` is the largest single value at 43%. | That A = Married, B = Single, U = Unknown. This is the conventional reading but is unverified. | The demographic vendor's code list. |
| `display` codes `0,1,2,3,4,5,6,7,9,A` | `causal_data` | Exact volumes per code (Section 2.2). Code `8` is **absent**. | The published labels as fact. They come from an external codebook, not from these files. | Confirmation of the codebook version; and an explanation for the missing code `8`. |
| `mailer` codes `0,A,C,D,F,H,J,L,P,X,Z` | `causal_data` | Exact volumes per code. Codes `B,E,G,I,K,M–W,Y` are absent. Code `P` occurs only 569 times (0.002%). | Same as above. The source spells `H` as "Wrap from feature" — likely a typo for "Wrap **front** feature". | Codebook confirmation; and whether `P` (569 rows) is a real mechanic or a data artefact. |
| `MANUFACTURER` integers 1–6,477 | `product` | 6,476 distinct values. | Any mapping to a real supplier name. Fully anonymised. | A manufacturer lookup, if supplier-funded analysis is required. |
| `STORE_ID` integers | `transaction`, `causal` | 582 values, range 1–34,280 (non-contiguous). 115 have promotion data. | Any format, region or banner meaning in the number ranges. | A store master: name, format, size, region, open/close dates. |
| `COUPON_UPC` | `coupon`, `coupon_redempt` | 1,135 coupons, 11-digit integers. | A face value or discount depth. **Not present.** | Coupon offer terms: face value, mechanic, expiry. |
| `PRODUCT_ID` | everywhere | 92,353 SKUs. | Any product name or real UPC. Anonymised. | Nothing required — the hierarchy is sufficient. |
| Day 1 = which calendar date? | all | 711 consecutive days, ~23.4 months. | Any specific date, year, or holiday alignment. | **A single anchor date.** This one fact unlocks all seasonality and holiday analysis. |

**The three highest-value external inputs, in priority order:** (1) a department-level gross-margin table — unlocks real ROI; (2) the calendar date of day 1 — unlocks seasonality and holidays; (3) the TypeA/B/C definitions and campaign costs — unlocks meaningful campaign ranking.

---

## 14. Executive Summary

### Dataset overview

Eight clean CSV files, 39.6 million rows, 808 MB, covering **711 consecutive days (~23.4 months)** of a US grocery retailer's loyalty panel: **2,500 households**, **276,484 shopping trips**, **2.6 million transaction lines**, **92,353 products**, **582 stores**, **$8.06M of net revenue**, and **36.8 million weekly promotion events**. Data quality is high — zero NULLs, zero missing days or weeks, and perfect referential integrity on all 10 genuine foreign keys. The challenges are structural and interpretive, not dirty data.

### Business domain understanding

This is a **loyalty-panel promotion effectiveness dataset**. Half of all sales lines (50.2%) carry a discount, and the retailer gives away **14.78% of gross revenue** ($1.4M of $9.46M) in loyalty discounts. Promotion runs through two independent systems that the data never connects: mass **store-level trade promotion** (in-store display + weekly circular, 99.5% of discount dollars, no campaign ID) and **household-targeted coupon campaigns** (30 campaigns, 1,135 coupons, 0.5% of discount dollars, fully identified). Recognising this split is the single most important piece of business understanding in the dataset, and most naive analyses miss it entirely.

### Most important tables

1. **`transaction_data`** — the fact table. Every measure, every join key, all the money.
2. **`causal_data`** — the only record of what was promoted, where and when. Also the most misread file in the set.
3. **`product`** — the hierarchy that makes cannibalisation and category analysis possible.
4. **`campaign_table`** — targeted vs untargeted, which is what makes campaign measurement causally defensible.

### Most important columns

`SALES_VALUE` (net revenue) · `RETAIL_DISC` (the promotion investment — 99.5% of all discount) · `display` + `mailer` (the promotion mechanics) · `PRODUCT_ID` + `STORE_ID` + `WEEK_NO` (the analytical grain) · `SUB_COMMODITY_DESC` (the substitute set for cannibalisation) · `household_key` (treatment vs control).

### Biggest data quality issues

1. **No cost or margin data** — true ROI is impossible; the headline metric must become Return on Discount Spend.
2. **`causal_data` records only promotions** — absence means "not promoted", and misreading this inverts every lift number.
3. **`QUANTITY` mixes units of measure** — 0.89% of rows (fuel) hold 98.7% of the quantity total.
4. **Promotion data covers 19.8% of stores** — 79% of revenue is in scope, 21% is not.
5. **Demographics cover 32% of households** — an inner join silently drops 45% of transaction rows.

### Biggest business risks

- **Presenting revenue-based "ROI" as profit ROI.** A promotion that lifts revenue can destroy profit. Without margin data we cannot tell, and we must say so on the slide.
- **Extrapolating from 115 promoted stores to "the estate".** The covered stores are the large, continuously-trading ones; the other 467 have a median of 4 baskets each. Averages across all 582 are meaningless.
- **Attributing lift to a campaign when 2.88 campaigns were live on average** and up to 6 at once. Before/after attribution will double-count.
- **Ignoring cannibalisation.** With 2,383 substitute sets available, a promoted-item lift that is really category-neutral switching is easy to detect and embarrassing to miss.
- **Confusing manufacturer-funded with retailer-funded discount.** `COUPON_DISC` costs the retailer nothing; counting it as investment understates measured returns.
- **Panel effects reading as business effects.** Ramp-in over weeks 1–5, 14.7% of households active under 20 weeks, and 66.8% of stores active under 10 weeks will all masquerade as trend if uncontrolled.

### Questions to answer before any modelling begins

**Blocking — need an answer:**

1. Can the business supply a **gross-margin table by `DEPARTMENT`** (44 rows)? If not, do they accept **Return on Discount Spend** as the headline metric instead of ROI?
2. What real **calendar date is day 1**? Without it, no holiday or seasonality claim is defensible.
3. Do we scope the MVP to the **115 promotion-covered stores (79% of revenue)**, or report full-estate sales with promotion analysis on a labelled subset?

**Important — changes the design:**

4. What do **TypeA / TypeB / TypeC** mean, and what did each campaign cost?
5. Is the business question about the **store-level trade promotions** (99.5% of the money) or the **coupon campaigns** (fully identified but 0.5%)? The MVP should lead with the former.
6. Is **`RETAIL_DISC` accepted as the definition of "promotion investment"**? It bundles loyalty pricing, promo pricing and markdowns, which the data cannot separate.
7. For cannibalisation, is **`SUB_COMMODITY_DESC` the right substitute set**, or does the business have its own switching hierarchy?

**Worth confirming:**

8. Should **KIOSK-GAS and MISC SALES TRAN** be excluded entirely? They are 8.2% of revenue and behave nothing like grocery.
9. Which store set counts as **"core"** — the 50 stores trading all 102 weeks, the 115 with promotion data, or another definition?
10. Is a **23.4-month window with no stock-out or competitor data** acceptable for the recommendations the business wants to make?

### Recommended immediate next step

Do **not** start modelling. Build a small, documented **cleaning and conformance layer** first — one that de-duplicates `coupon.csv`, pre-aggregates `causal_data` to one row per product-store-week, converts encoded blanks to nulls, rounds money to 2dp, adds an explicit `is_promoted` flag with correct scope handling, tags the KIOSK-GAS/MISC quantity problem, and restricts to weeks 10–101. Every number in this report is reproducible from `reports/_profiling/`; that layer should be equally reproducible, and it will remove five of the top six risks above before anyone writes an analysis.

---

## Sources

Field definitions for `display` and `mailer` are external reference, taken from the published documentation for this dataset and cited here because they are **not** present in the files:

- [completejourney R package — promotions reference (display_location and mailer_location code definitions)](https://bradleyboehmke.github.io/completejourney/reference/promotions.html)
- [dunnhumby — The Complete Journey User Guide (definition of sales_value as dollars received by the retailer, net of coupon match and loyalty card discount)](https://pdfcoffee.com/dunnhumby-the-complete-journey-user-guide-pdf-free.html)
- [dunnhumby — Source Files](https://www.dunnhumby.com/source-files/)
- [Retail Shopping Data — completejourney package site](https://bradleyboehmke.github.io/completejourney/)

Every other figure in this report was measured directly from the raw files by the scripts in `reports/_profiling/`.
