"""Referential-integrity and join analysis for the tables in ``data/``.

``promo_intelligence.data_analysis`` describes each file in isolation. This
module goes one step further and explains how the tables *connect*:

* candidate joins are discovered from shared column names,
* every candidate is verified by scanning only the key columns in chunks
  (memory-safe even for the ~700 MB fact file),
* key overlap, coverage and cardinality (1:1 / 1:N / N:M) are computed,
* a join report with a Mermaid ERD plus a data dictionary are written to
  ``artifacts/reports/``.

Run it with::

    uv run python -m promo_intelligence.relationships --data-dir data --output-dir artifacts

The data dictionary is built from ``artifacts/metrics/data_profile.json``
(produced by ``data_analysis``) plus static business descriptions, so it does
not re-read the raw files. The join report reads only the shared key columns.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from promo_intelligence.data_analysis import HyperLogLog, fmt_number, sniff_csv


# Static business descriptions for well-known columns. Any column not listed
# here is reported as undocumented rather than guessed.
COLUMN_DESCRIPTIONS: dict[str, str] = {
    "CAMPAIGN": "Campaign identifier (integer 1-30). Primary key of campaign_desc; joins campaign assignments, coupons and redemptions.",
    "DESCRIPTION": "Campaign type label (TypeA / TypeB / TypeC). In campaign_desc it describes each campaign; in campaign_table it repeats the type of the campaign a household was assigned to.",
    "START_DAY": "First day of the campaign window as a day index in the observation period (same scale as transaction_data.DAY). Inclusive.",
    "END_DAY": "Last day of the campaign window as a day index in the observation period (same scale as transaction_data.DAY). Inclusive.",
    "household_key": "Anonymized household identifier (1-2500). Joins transactions, demographics and campaign/coupon assignments.",
    "PRODUCT_ID": "Anonymized product (SKU) identifier. Central join key for sales, products, coupons and marketing exposure.",
    "STORE_ID": "Anonymized store identifier. Present in transaction_data and causal_data, but the two tables use different ID ranges - overlap must be verified.",
    "WEEK_NO": "Week index within the observation period (transaction_data: 1-102; causal_data: 9-101). Consistent with DAY (about 7 days per week).",
    "display": "In-store display feature level for the product x store x week (integer 0-9; 0 = no display). Promotional intensity signal.",
    "mailer": "Mailer / flyer feature code (letters A-H or '0') for the product x store x week. Categorical marketing-treatment indicator.",
    "COUPON_UPC": "Anonymized coupon UPC code. Identifies a coupon and joins coupon.csv to coupon_redempt.csv.",
    "DAY": "Day index within the observation period (transaction_data: 1-711). Shared time scale across tables; no calendar-date mapping is provided.",
    "QUANTITY": "Units purchased on the transaction line (0 = void/cancelled line). Watch for extreme outliers (max ~90k vs. median 1).",
    "SALES_VALUE": "Net sales value in dollars of the line item after discounts (0 = void line).",
    "BASKET_ID": "Anonymized shopping-basket (store visit) identifier; groups transaction lines into one purchase trip.",
    "RETAIL_DISC": "Retailer-initiated price discount on the line, in dollars, signed negative (about half of all lines are discounted).",
    "TRANS_TIME": "Transaction time of day encoded as HHMM (0-2359).",
    "COUPON_DISC": "Manufacturer coupon discount applied on the line, in dollars (<= 0).",
    "COUPON_MATCH_DISC": "Store coupon-matching discount applied on the line, in dollars (<= 0).",
    "MANUFACTURER": "Anonymized manufacturer code (1-6477).",
    "DEPARTMENT": "Product department (GROCERY, DRUG GM, PRODUCE, COSMETICS, NUTRITION, ...).",
    "BRAND": "Brand tier: 'National' or 'Private' label.",
    "COMMODITY_DESC": "Product commodity category (304 values, e.g. SOFT DRINKS, CANDY - PACKAGED).",
    "SUB_COMMODITY_DESC": "Product sub-commodity category (2,373 values, e.g. POTATO CHIPS).",
    "CURR_SIZE_OF_PRODUCT": "Current product size / volume text (e.g. '16 OZ'). About one third of rows are missing this value.",
    "AGE_DESC": "Age band of the primary household shopper (e.g. 45-54).",
    "MARITAL_STATUS_CODE": "Marital-status code (A, B or U).",
    "INCOME_DESC": "Household income band (e.g. 50-74K).",
    "HOMEOWNER_DESC": "Homeownership status (Homeowner / Renter / Probable Owner / Probable Renter / Unknown).",
    "HH_COMP_DESC": "Household composition (e.g. 2 Adults No Kids).",
    "HOUSEHOLD_SIZE_DESC": "Household size (1, 2, 3, 4, 5+).",
    "KID_CATEGORY_DESC": "Kids present in the household (None/Unknown, 1, 2, 3+).",
}

# Candidate composite keys per table (table stem -> columns). Grain of each is
# verified approximately with HyperLogLog so the report can confirm or refute
# the assumed row grain. Single-column tables are already covered by the
# uniqueness scan in data_analysis.
COMPOSITE_KEY_CANDIDATES: dict[str, list[str]] = {
    "transaction_data": ["BASKET_ID", "PRODUCT_ID"],
    "causal_data": ["PRODUCT_ID", "STORE_ID", "WEEK_NO"],
    "campaign_table": ["household_key", "CAMPAIGN"],
    "coupon": ["COUPON_UPC", "CAMPAIGN"],
    "coupon_redempt": ["household_key", "DAY", "COUPON_UPC", "CAMPAIGN"],
}

# Columns known to be numeric; used only for the ERD type hints.
NUMERIC_COLUMNS = {
    "CAMPAIGN", "START_DAY", "END_DAY", "household_key", "PRODUCT_ID",
    "STORE_ID", "WEEK_NO", "display", "DAY", "QUANTITY", "SALES_VALUE",
    "BASKET_ID", "RETAIL_DISC", "TRANS_TIME", "COUPON_DISC",
    "COUPON_MATCH_DISC", "MANUFACTURER", "COUPON_UPC",
}


def read_columns(path: Path) -> list[str]:
    """Return the (stripped) column names of a CSV without scanning the file."""
    encoding, delimiter = sniff_csv(path)
    frame = pd.read_csv(
        path, sep=delimiter, encoding=encoding, nrows=1, dtype=str, keep_default_na=False
    )
    return [str(column).strip() for column in frame.columns]


def collect_key_counts(path: Path, columns: list[str], chunk_size: int) -> dict[str, Counter]:
    """Full-scan only ``columns`` of one CSV and count key occurrences per column.

    Row counts per key are exact; only the requested columns are parsed, so this
    stays fast and memory-light even for the ~700 MB fact file. If ``usecols``
    fails because a header name does not match exactly, the whole file is
    re-read once (slower, still correct).
    """
    encoding, delimiter = sniff_csv(path)
    counters = {column: Counter() for column in columns}

    try:
        iterator = pd.read_csv(
            path,
            sep=delimiter,
            encoding=encoding,
            usecols=columns,
            chunksize=chunk_size,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )
    except ValueError:  # pragma: no cover - usecols mismatch fallback
        iterator = pd.read_csv(
            path,
            sep=delimiter,
            encoding=encoding,
            chunksize=chunk_size,
            dtype=str,
            keep_default_na=False,
            low_memory=False,
        )

        def pick(chunk: pd.DataFrame) -> pd.DataFrame:
            chunk.columns = [str(column).strip() for column in chunk.columns]
            return chunk[columns]

    else:

        def pick(chunk: pd.DataFrame) -> pd.DataFrame:
            return chunk[columns]

    for chunk in iterator:
        picked = pick(chunk)
        for column in columns:
            counters[column].update(picked[column].astype("string").str.strip())
    return counters


def find_candidate_joins(schema: dict[str, list[str]]) -> list[tuple[str, str, list[str]]]:
    """Return every pair of tables sharing at least one column name."""
    names = list(schema)
    pairs: list[tuple[str, str, list[str]]] = []
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            shared = sorted(set(schema[left]) & set(schema[right]))
            if shared:
                pairs.append((left, right, shared))
    return pairs


def join_cardinality(left_counts: Counter, right_counts: Counter) -> tuple[str, str]:
    """Return (mermaid_symbol, description) for a pair of key counters."""
    if not left_counts or not right_counts:
        return "", "no data on one side"
    unique_left = all(count == 1 for count in left_counts.values())
    unique_right = all(count == 1 for count in right_counts.values())
    if unique_left and unique_right:
        return "||--||", "1:1 (unique on both sides)"
    if unique_left:
        return "||--o{", "1:N (left unique, right repeated)"
    if unique_right:
        return "}o--||", "N:1 (left repeated, right unique)"
    return "}o--o{", "N:M (repeated on both sides)"


def analyze_joins(data_dir: Path, chunk_size: int) -> dict[str, Any]:
    """Discover candidate joins and verify them with key-overlap scans."""
    csv_files = sorted(data_dir.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found under {data_dir}")

    schema = {path.stem: read_columns(path) for path in csv_files}
    pairs = find_candidate_joins(schema)

    counters: dict[tuple[str, str], Counter] = {}
    for left, right, shared in pairs:
        for table in (left, right):
            missing = [column for column in shared if (table, column) not in counters]
            if not missing:
                continue
            path = next(path for path in csv_files if path.stem == table)
            counts = collect_key_counts(path, missing, chunk_size)
            counters.update({(table, column): counts[column] for column in missing})

    verified = []
    for left, right, shared in pairs:
        for column in shared:
            left_counts = counters[(left, column)]
            right_counts = counters[(right, column)]
            left_keys = set(left_counts)
            right_keys = set(right_counts)
            overlap = left_keys & right_keys
            if not overlap or not left_keys or not right_keys:
                continue
            symbol, description = join_cardinality(left_counts, right_counts)
            verified.append(
                {
                    "left": left,
                    "right": right,
                    "column": column,
                    "left_rows": sum(left_counts.values()),
                    "right_rows": sum(right_counts.values()),
                    "left_distinct": len(left_keys),
                    "right_distinct": len(right_keys),
                    "overlap": len(overlap),
                    "left_coverage": len(overlap) / len(left_keys),
                    "right_coverage": len(overlap) / len(right_keys),
                    "cardinality": description,
                    "symbol": symbol,
                }
            )

    return {"schema": schema, "pairs": pairs, "verified": verified}


def check_composite_grain(
    csv_files: list[Path], candidates: dict[str, list[str]], chunk_size: int
) -> list[dict[str, Any]]:
    """Approximate distinct counts of candidate composite keys (HyperLogLog).

    Memory-safe: only the key columns are parsed, and the estimator keeps a
    fixed ~8 KB of registers regardless of row count.
    """
    results = []
    for path in csv_files:
        columns = candidates.get(path.stem)
        if not columns:
            continue
        encoding, delimiter = sniff_csv(path)
        estimator = HyperLogLog()
        row_count = 0
        try:
            iterator = pd.read_csv(
                path,
                sep=delimiter,
                encoding=encoding,
                usecols=columns,
                chunksize=chunk_size,
                dtype=str,
                keep_default_na=False,
                low_memory=False,
            )
        except ValueError:  # pragma: no cover - usecols mismatch fallback
            iterator = pd.read_csv(
                path,
                sep=delimiter,
                encoding=encoding,
                chunksize=chunk_size,
                dtype=str,
                keep_default_na=False,
                low_memory=False,
            )
        for chunk in iterator:
            row_count += len(chunk)
            if list(chunk.columns) != columns:
                chunk.columns = [str(column).strip() for column in chunk.columns]
                chunk = chunk[columns]
            joined = chunk[columns].astype(str).agg("|".join, axis=1)
            estimator.add_many(joined)
        distinct = estimator.count()
        ratio = distinct / row_count if row_count else 0.0
        if ratio >= 0.99:
            verdict = "grain confirmed (unique composite key)"
        elif ratio >= 0.97:
            verdict = "likely unique (within estimator error)"
        else:
            verdict = "duplicated combos - finer grain or repeated keys"
        results.append(
            {
                "table": path.stem,
                "columns": columns,
                "rows": row_count,
                "approx_distinct": distinct,
                "distinct_ratio": ratio,
                "verdict": verdict,
            }
        )
    return results


def erd_type(column: str) -> str:
    return "int" if column in NUMERIC_COLUMNS else "string"


def build_erd(analysis: dict[str, Any], profile: dict[str, Any] | None) -> str:
    """Render a Mermaid entity-relationship diagram for verified joins.

    Edges are drawn for every verified key overlap, except shared descriptive
    columns (categorical/text on both sides, e.g. DESCRIPTION) that would only
    add noise; those still appear in the verified-joins table.
    """
    key_columns: dict[str, set[str]] = {}
    roles: dict[tuple[str, str], str] = {}
    if profile:
        for table in profile.get("tables", []):
            stem = table["file"].removesuffix(".csv")
            key_columns.setdefault(stem, set()).update(
                table.get("likely_single_column_keys", [])
            )
            for column in table.get("columns", []):
                roles[(stem, column["column"])] = column["inferred_role"]

    lines = ["```mermaid", "erDiagram"]
    for table, columns in analysis["schema"].items():
        lines.append(f"    {table.upper()} {{")
        for column in columns:
            marker = " PK" if column in key_columns.get(table, set()) else ""
            lines.append(f"        {erd_type(column)} {column}{marker}")
        lines.append("    }")
    for row in analysis["verified"]:
        left_role = roles.get((row["left"], row["column"]))
        right_role = roles.get((row["right"], row["column"]))
        if left_role == right_role == "categorical/text":
            continue
        lines.append(
            f"    {row['left'].upper()} {row['symbol']} {row['right'].upper()}"
            f' : "{row["column"]}"'
        )
    lines.append("```")
    return "\n".join(lines)


def build_relationships_markdown(analysis: dict[str, Any], data_dir: Path, profile: dict[str, Any] | None) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Relationship and join analysis",
        "",
        f"Generated {generated} from `{data_dir.resolve()}`.",
        "",
        "Method: candidate joins are discovered from shared column names, then verified by",
        "scanning only the key columns (chunked). Key counts are exact, unlike the",
        "approximate distinct counts in `data_analysis`.",
        "",
        "## Candidate joins (shared column names)",
        "",
        "| Table A | Table B | Shared key column(s) |",
        "|---|---|---|",
    ]
    for left, right, shared in analysis["pairs"]:
        lines.append(f"| {left} | {right} | {', '.join(shared)} |")

    lines.extend(
        [
            "",
            "## Verified joins (key overlap, coverage, cardinality)",
            "",
            "Coverage A = overlapping keys / distinct keys in A. A coverage below 100% means",
            "that table has keys with no match on the other side (orphan keys).",
            "",
            "| Left | Right | Key | Left rows | Right rows | Distinct L | Distinct R | Overlap | Cov A | Cov B | Cardinality |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        ]
    )
    for row in analysis["verified"]:
        lines.append(
            f"| {row['left']} | {row['right']} | {row['column']} "
            f"| {row['left_rows']:,} | {row['right_rows']:,} "
            f"| {row['left_distinct']:,} | {row['right_distinct']:,} "
            f"| {row['overlap']:,} "
            f"| {row['left_coverage']:.1%} | {row['right_coverage']:.1%} "
            f"| {row['cardinality']} |"
        )

    grain = analysis.get("grain", [])
    if grain:
        lines.extend(
            [
                "",
                "## Composite-grain check",
                "",
                "Approximate distinct counts of candidate composite keys (HyperLogLog,",
                "~1.6% error) compared with row counts. A ratio near 1.0 confirms the",
                "assumed row grain; a lower ratio means duplicated key combinations.",
                "",
                "| Table | Columns | Rows | Approx distinct | Distinct/rows | Verdict |",
                "|---|---|---:|---:|---:|---|",
            ]
        )
        for row in grain:
            lines.append(
                f"| {row['table']} | {', '.join(row['columns'])} | {row['rows']:,} "
                f"| {row['approx_distinct']:,} | {row['distinct_ratio']:.4f} "
                f"| {row['verdict']} |"
            )

    lines.extend(
        [
            "",
            "## Entity-relationship diagram",
            "",
            "Only verified joins (non-empty key overlap) are drawn. PK markers come from the",
            "single-column uniqueness scan in `data_analysis`; composite-grain results are",
            "listed above.",
            "",
            build_erd(analysis, profile),
            "",
            "## Notes",
            "",
            "- `1:N` rows can be used as `pd.merge(fact, dimension, on=key, how='left')`.",
            "- `N:M` rows (e.g. transaction_data <-> causal_data on PRODUCT_ID + STORE_ID +",
            "  WEEK_NO) need the full composite key; expect many transactions per",
            "  product-store-week cell.",
            "- Low coverage on one side is expected for optional attributes (e.g. only some",
            "  households have demographic rows).",
            "",
        ]
    )
    return "\n".join(lines)


def build_dictionary_markdown(profile: dict[str, Any]) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# Data dictionary",
        "",
        f"Generated {generated} from `artifacts/metrics/data_profile.json` (produced by",
        "`promo_intelligence.data_analysis`). Descriptions come from",
        "`promo_intelligence.relationships.COLUMN_DESCRIPTIONS`; unlisted columns are",
        "flagged as undocumented instead of being guessed.",
        "",
    ]
    for table in profile.get("tables", []):
        lines.append(f"## {table['file']}  ({table['rows']:,} rows, {table['column_count']} columns)")
        lines.append("")
        lines.append(
            "| Column | Description | Role | Missing % | Distinct* | Min | Max | Mean | Top values |"
        )
        lines.append("|---|---|---|---:|---:|---|---:|---:|---|")
        for column in table.get("columns", []):
            name = column["column"]
            description = COLUMN_DESCRIPTIONS.get(
                name, "UNDOCUMENTED - add a description to COLUMN_DESCRIPTIONS."
            ).replace("|", "\\|")
            top = ", ".join(
                f"{value} ({count})" for value, count in column.get("top_values", [])[:3]
            )
            missing_pct = column.get("missing_pct")
            missing_text = f"{missing_pct:.1f}%" if missing_pct is not None else "n/a"
            lines.append(
                f"| {name} | {description} | {column['inferred_role']} "
                f"| {missing_text} "
                f"| {column.get('approx_unique', 0):,} "
                f"| {fmt_number(column.get('min'))} | {fmt_number(column.get('max'))} "
                f"| {fmt_number(column.get('mean'))} | {top} |"
            )
        lines.append("")
    lines.extend(
        [
            "*Distinct counts are approximate (fixed-memory HyperLogLog).",
            "",
        ]
    )
    return "\n".join(lines)


def analyze_and_report(
    data_dir: Path, output_dir: Path, chunk_size: int, skip_grain: bool = False
) -> dict[str, Any]:
    """Run the join analysis and write both reports to ``output_dir/reports``."""
    analysis = analyze_joins(data_dir, chunk_size)
    if not skip_grain:
        csv_files = sorted(data_dir.rglob("*.csv"))
        analysis["grain"] = check_composite_grain(
            csv_files, COMPOSITE_KEY_CANDIDATES, chunk_size
        )
    reports = output_dir / "reports"
    reports.mkdir(parents=True, exist_ok=True)

    profile_path = output_dir / "metrics" / "data_profile.json"
    profile = None
    if profile_path.exists():
        profile = json.loads(profile_path.read_text(encoding="utf-8"))

    (reports / "relationships.md").write_text(
        build_relationships_markdown(analysis, data_dir, profile), encoding="utf-8"
    )
    if profile is not None:
        (reports / "data_dictionary.md").write_text(
            build_dictionary_markdown(profile), encoding="utf-8"
        )
    else:
        print("Profile JSON not found - skipping the data dictionary.")
    return analysis


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--chunk-size", type=int, default=200_000)
    parser.add_argument(
        "--skip-grain",
        action="store_true",
        help="Skip the composite-key grain check (saves one scan of the big tables).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    analysis = analyze_and_report(
        args.data_dir, args.output_dir, args.chunk_size, skip_grain=args.skip_grain
    )
    verified = analysis["verified"]
    print(
        f"Analysed {len(analysis['pairs'])} candidate joins across "
        f"{len(analysis['schema'])} tables; {len(verified)} verified key overlaps."
    )
    for row in verified:
        print(
            f"  {row['left']}.{row['column']} <-> {row['right']}.{row['column']}"
            f"  overlap={row['overlap']:,}"
            f"  covA={row['left_coverage']:.0%}  covB={row['right_coverage']:.0%}"
            f"  {row['cardinality']}"
        )
    print(f"Reports written to {(args.output_dir / 'reports').resolve()}")


if __name__ == "__main__":
    main()
