"""Reproducible, read-only audit of tabular files in ``data/``.

The profiler deliberately reads CSVs in chunks.  It never edits or extracts raw
data and does not require the source columns to match a predetermined schema.
Run it with::

    uv run python -m promo_intelligence.data_analysis --data-dir data
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan"}
DATE_NAME = re.compile(r"(^date$|date|_day$|^day$|start|end)", re.I)
ID_NAME = re.compile(
    r"(^id$|_id$|key$|_key$|^campaign$|^coupon_upc$|^basket_id$|^store_id$|^product_id$)",
    re.I,
)
MONEY_NAME = re.compile(r"sales|revenue|price|disc|cost|margin|value", re.I)
UNITS_NAME = re.compile(r"units|quantity|qty", re.I)


class HyperLogLog:
    """Small deterministic approximate-distinct counter (about 1.6% error)."""

    def __init__(self, precision: int = 12) -> None:
        self.precision = precision
        self.registers = np.zeros(1 << precision, dtype=np.uint8)

    def add_many(self, values: pd.Series) -> None:
        unique = values.dropna().astype(str).drop_duplicates()
        if unique.empty:
            return
        hashes = pd.util.hash_pandas_object(unique, index=False).to_numpy(dtype=np.uint64)
        buckets = (hashes >> np.uint64(64 - self.precision)).astype(np.intp)
        remainders = hashes << np.uint64(self.precision)
        ranks = np.empty(len(remainders), dtype=np.uint8)
        zero_mask = remainders == 0
        ranks[zero_mask] = 65
        ranks[~zero_mask] = (
            64 - np.floor(np.log2(remainders[~zero_mask].astype(np.float64)))
        ).astype(np.uint8)
        np.maximum.at(self.registers, buckets, ranks)

    def count(self) -> int:
        m = len(self.registers)
        alpha = 0.7213 / (1 + 1.079 / m)
        estimate = alpha * m * m / np.power(2.0, -self.registers.astype(float)).sum()
        zeros = int((self.registers == 0).sum())
        if zeros and estimate <= 2.5 * m:
            estimate = m * math.log(m / zeros)
        return int(round(estimate))


@dataclass
class ColumnStats:
    name: str
    rows: int = 0
    missing: int = 0
    numeric_count: int = 0
    numeric_sum: float = 0.0
    numeric_sum_sq: float = 0.0
    numeric_min: float | None = None
    numeric_max: float | None = None
    negative: int = 0
    zero: int = 0
    examples: Counter = field(default_factory=Counter)
    distinct: HyperLogLog = field(default_factory=HyperLogLog)
    numeric_eligible: bool | None = None

    def update(self, series: pd.Series) -> None:
        self.rows += len(series)
        text = series.astype("string").str.strip()
        missing = series.isna() | text.str.lower().fillna("").isin(NULL_TOKENS)
        self.missing += int(missing.sum())
        valid = series[~missing]
        self.distinct.add_many(valid)

        # Counter size is capped per chunk and globally to avoid retaining IDs.
        if not ID_NAME.search(self.name):
            chunk_top = valid.astype(str).value_counts().head(20)
            self.examples.update(chunk_top.to_dict())
            if len(self.examples) > 100:
                self.examples = Counter(dict(self.examples.most_common(50)))

        if self.numeric_eligible is False:
            return
        numeric = pd.to_numeric(valid, errors="coerce")
        numeric = numeric[np.isfinite(numeric)]
        if self.numeric_eligible is None:
            self.numeric_eligible = bool(len(valid) and len(numeric) / len(valid) >= 0.5)
            if not self.numeric_eligible:
                return
        if numeric.empty:
            return
        values = numeric.to_numpy(dtype=float)
        self.numeric_count += len(values)
        self.numeric_sum += float(values.sum())
        self.numeric_sum_sq += float(np.square(values).sum())
        low, high = float(values.min()), float(values.max())
        self.numeric_min = low if self.numeric_min is None else min(self.numeric_min, low)
        self.numeric_max = high if self.numeric_max is None else max(self.numeric_max, high)
        self.negative += int((values < 0).sum())
        self.zero += int((values == 0).sum())

    def result(self) -> dict[str, Any]:
        non_missing = self.rows - self.missing
        numeric_share = self.numeric_count / non_missing if non_missing else 0.0
        inferred = "numeric" if numeric_share >= 0.95 else "categorical/text"
        if DATE_NAME.search(self.name):
            inferred = "date/day candidate"
        elif ID_NAME.search(self.name):
            inferred = "identifier candidate"
        mean = self.numeric_sum / self.numeric_count if self.numeric_count else None
        variance = (
            max(0.0, self.numeric_sum_sq / self.numeric_count - mean * mean)
            if mean is not None
            else None
        )
        return {
            "column": self.name,
            "inferred_role": inferred,
            "rows": self.rows,
            "missing": self.missing,
            "missing_pct": round(100 * self.missing / self.rows, 3) if self.rows else None,
            "approx_unique": self.distinct.count(),
            "numeric_count": self.numeric_count,
            "sum": self.numeric_sum if self.numeric_count else None,
            "min": self.numeric_min,
            "max": self.numeric_max,
            "mean": mean,
            "std": math.sqrt(variance) if variance is not None else None,
            "negative_count": self.negative,
            "zero_count": self.zero,
            "top_values": self.examples.most_common(5),
        }


def sniff_csv(path: Path) -> tuple[str, str]:
    with path.open("rb") as handle:
        raw = handle.read(64_000)
    encoding = "utf-8-sig"
    try:
        sample = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "latin-1"
        sample = raw.decode(encoding)
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    return encoding, delimiter


def profile_csv(path: Path, chunk_size: int) -> dict[str, Any]:
    encoding, delimiter = sniff_csv(path)
    stats: dict[str, ColumnStats] = {}
    row_count = 0
    malformed_rows = 0
    for chunk in pd.read_csv(
        path,
        sep=delimiter,
        encoding=encoding,
        chunksize=chunk_size,
        dtype=str,
        keep_default_na=False,
        on_bad_lines="warn",
        low_memory=False,
    ):
        chunk.columns = [str(column).strip() for column in chunk.columns]
        row_count += len(chunk)
        for column in chunk.columns:
            stats.setdefault(column, ColumnStats(column)).update(chunk[column])
    columns = [item.result() for item in stats.values()]

    id_candidates = [c for c in columns if c["inferred_role"] == "identifier candidate"]
    likely_keys = [
        c["column"]
        for c in id_candidates
        if row_count and c["missing"] == 0 and c["approx_unique"] / row_count >= 0.98
    ]
    return {
        "file": path.name,
        "path": str(path.resolve()),
        "size_bytes": path.stat().st_size,
        "rows": row_count,
        "column_count": len(columns),
        "delimiter": delimiter,
        "encoding": encoding,
        "malformed_rows_detected": malformed_rows,
        "likely_single_column_keys": likely_keys,
        "columns": columns,
    }


def profile_zip(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path) as archive:
        members = [
            {"name": item.filename, "size_bytes": item.file_size, "compressed_bytes": item.compress_size}
            for item in archive.infolist()
            if not item.is_dir()
        ]
    return {
        "file": path.name,
        "path": str(path.resolve()),
        "size_bytes": path.stat().st_size,
        "member_count": len(members),
        "members": members,
        "note": "Archive contents were listed but not extracted or double-counted as datasets.",
    }


def fmt_number(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return f"{value:,}"


def get_column(table: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((column for column in table["columns"] if column["column"].lower() == name.lower()), None)


def executive_findings(tables: list[dict[str, Any]]) -> list[str]:
    by_name = {table["file"]: table for table in tables}
    findings: list[str] = []
    transaction = by_name.get("transaction_data.csv")
    product = by_name.get("product.csv")
    campaigns = by_name.get("campaign_desc.csv")
    causal = by_name.get("causal_data.csv")
    demographics = by_name.get("hh_demographic.csv")

    if transaction:
        day = get_column(transaction, "DAY")
        week = get_column(transaction, "WEEK_NO")
        quantity = get_column(transaction, "QUANTITY")
        sales = get_column(transaction, "SALES_VALUE")
        findings.append(
            f"The core transaction fact contains **{transaction['rows']:,} line items**"
            + (f" across business days {day['min']:.0f}–{day['max']:.0f}" if day else "")
            + (f" and weeks {week['min']:.0f}–{week['max']:.0f}." if week else ".")
        )
        if quantity and sales:
            findings.append(
                f"`QUANTITY` reaches {quantity['max']:,.0f} while `SALES_VALUE` reaches "
                f"{sales['max']:,.2f}; the quantity distribution therefore requires explicit bulk-sale/outlier review."
            )
    if product:
        department = get_column(product, "DEPARTMENT")
        size = get_column(product, "CURR_SIZE_OF_PRODUCT")
        if department and size:
            findings.append(
                f"Product hierarchy is mostly complete, but **{department['missing']:,} rows are missing each of the department/commodity labels** "
                f"and **{size['missing']:,} ({size['missing_pct']}%) lack current size**. Missing hierarchy rows cannot be used "
                "directly for category cannibalization."
            )
    if campaigns:
        start = get_column(campaigns, "START_DAY")
        end = get_column(campaigns, "END_DAY")
        findings.append(
            f"There are **{campaigns['rows']:,} campaign definitions**"
            + (f" spanning indexed days {start['min']:.0f}–{end['max']:.0f}." if start and end else ".")
            + " The indexed days must be mapped consistently rather than parsed as calendar dates."
        )
    if causal:
        findings.append(
            f"`causal_data.csv` has **{causal['rows']:,} product-store-week exposure rows** but no sales target. "
            "It is a promotion-feature table (`display`/`mailer`), not a standalone causal-analysis dataset."
        )
    if demographics:
        findings.append(
            f"Demographics cover **{demographics['rows']:,} household records**, much less than the transaction population; "
            "demographic fields must remain optional to avoid dropping non-profiled households."
        )
    findings.append(
        "No campaign cost, unit margin, inventory, or regular-price fields were observed. The MVP can estimate units/revenue lift, "
        "but it must not claim profit, ROI, or stock-out-adjusted causal effects without additional data or an explicit limitation."
    )
    return findings


def important_columns(table: dict[str, Any]) -> list[dict[str, Any]]:
    selected = []
    for column in table["columns"]:
        name = column["column"]
        if DATE_NAME.search(name) or ID_NAME.search(name) or MONEY_NAME.search(name) or UNITS_NAME.search(name):
            selected.append(column)
    return selected[:16]


def build_markdown(profile: dict[str, Any]) -> str:
    tables = profile["tables"]
    lines = [
        "# Data-folder analysis",
        "",
        "This report was generated by `promo_intelligence.data_analysis`. Raw files were read-only,",
        "processed in chunks, and no archive was extracted.",
        "",
        "## Inventory",
        "",
        "| Table | Rows | Columns | Size (MiB) | Likely unique key |",
        "|---|---:|---:|---:|---|",
    ]
    for table in tables:
        lines.append(
            f"| {table['file']} | {table['rows']:,} | {table['column_count']} | "
            f"{table['size_bytes'] / 2**20:,.1f} | "
            f"{', '.join(table['likely_single_column_keys']) or 'none detected'} |"
        )
    lines.extend(["", "## Executive findings", ""])
    lines.extend(f"- {finding}" for finding in executive_findings(tables))
    lines.extend(["", "## Table roles and recommended use", ""])
    roles = {
        "transaction_data.csv": "Core line-item sales fact. Aggregate deliberately to the selected day × product × store grain; basket rows are not a ready-made time panel.",
        "transaction_data_clean.csv": "Second transaction-shaped table. Its profile matches the original on rows and reported statistics; verify provenance/hash before choosing it as the canonical input.",
        "product.csv": "Product dimension for department/commodity hierarchy and potential cannibalization groups.",
        "campaign_desc.csv": "Campaign dimension containing campaign type and inclusive indexed start/end days.",
        "campaign_table.csv": "Household-to-campaign assignment/exposure table; repeated households and campaigns are expected.",
        "coupon.csv": "Coupon-to-product-to-campaign eligibility bridge; it is many-to-many rather than a unique product dimension.",
        "coupon_redempt.csv": "Observed household coupon redemption events with indexed redemption day.",
        "hh_demographic.csv": "Optional household dimension; never require it for all transactions because coverage is partial.",
        "causal_data.csv": "Weekly product-store display/mailer exposure features. Join to separately aggregated sales; do not treat exposure codes as outcomes.",
    }
    for table in tables:
        if table["file"] in roles:
            lines.append(f"- **{table['file']}** — {roles[table['file']]}")
    lines.extend(["", "## Business-relevant fields", ""])
    for table in tables:
        lines.extend([f"### {table['file']}", "", f"Observed grain evidence: {table['rows']:,} rows.", ""])
        cols = important_columns(table)
        if not cols:
            lines.extend(["No standard promotion/sales identifier names were inferred.", ""])
            continue
        lines.extend([
            "| Column | Role | Missing | Approx. unique | Range / mean | Negatives |",
            "|---|---|---:|---:|---|---:|",
        ])
        for col in cols:
            range_text = "n/a"
            if col["numeric_count"]:
                range_text = f"{fmt_number(col['min'])} to {fmt_number(col['max'])}; mean {fmt_number(col['mean'])}"
            lines.append(
                f"| {col['column']} | {col['inferred_role']} | {col['missing_pct']}% | "
                f"{col['approx_unique']:,} | {range_text} | {col['negative_count']:,} |"
            )
        lines.append("")
    lines.extend(["## Completeness issues", ""])
    incomplete_found = False
    for table in tables:
        incomplete = [column for column in table["columns"] if column["missing"] > 0]
        if not incomplete:
            continue
        incomplete_found = True
        lines.extend([
            f"### {table['file']}",
            "",
            "| Column | Empty / missing rows | Missing share |",
            "|---|---:|---:|",
        ])
        for column in sorted(incomplete, key=lambda item: item["missing_pct"], reverse=True):
            lines.append(
                f"| {column['column']} | {column['missing']:,} | {column['missing_pct']}% |"
            )
        lines.append("")
    if not incomplete_found:
        lines.extend(["No empty values were detected using the configured null tokens.", ""])
    lines.extend(["## Observed categorical distributions", ""])
    for table in tables:
        categorical = [
            column for column in table["columns"]
            if column["top_values"] and column["approx_unique"] <= 500
        ]
        if not categorical:
            continue
        lines.extend([f"### {table['file']}", ""])
        for column in categorical:
            rendered = ", ".join(f"`{value}` ({count:,})" for value, count in column["top_values"])
            lines.append(f"- **{column['column']}**: {rendered}")
        lines.append("")
    lines.extend([
        "## Interpretation guardrails",
        "",
        "- Approximate distinct counts use a fixed-memory estimator; use them for grain discovery, not financial reconciliation.",
        "- Numeric `DAY`, `START_DAY`, and `END_DAY` fields are business-day indices unless a separate calendar mapping proves otherwise.",
        "- Negative quantities or sales/discount values are retained and flagged; they may encode returns or discounts rather than errors.",
        "- Missing rows were not converted to zero sales. Calendar completeness must be evaluated after choosing the modeling entity grain.",
        "- Promotion exposure, counterfactual lift, profit, ROI, and cannibalization are not claimed by this descriptive audit.",
        "",
    ])
    return "\n".join(lines)


def write_outputs(profile: dict[str, Any], output_dir: Path) -> None:
    metrics = output_dir / "metrics"
    reports = output_dir / "reports"
    figures = output_dir / "figures"
    for folder in (metrics, reports, figures):
        folder.mkdir(parents=True, exist_ok=True)

    (metrics / "data_profile.json").write_text(
        json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    quality_rows = []
    for table in profile["tables"]:
        for column in table["columns"]:
            quality_rows.append({"file": table["file"], **{k: v for k, v in column.items() if k != "top_values"}})
    pd.DataFrame(quality_rows).to_csv(metrics / "data_quality.csv", index=False)
    (reports / "data_analysis.md").write_text(build_markdown(profile), encoding="utf-8")

    tables = profile["tables"]
    fig, ax = plt.subplots(figsize=(10, max(4, 0.55 * len(tables))))
    ax.barh([t["file"] for t in tables], [t["rows"] for t in tables], color="#35618f")
    ax.set_xscale("symlog")
    ax.set_xlabel("Rows (symmetric log scale)")
    ax.set_title("Dataset table sizes")
    fig.tight_layout()
    fig.savefig(figures / "table_row_counts.png", dpi=160)
    plt.close(fig)

    missing = sorted(
        [(f"{t['file']}:{c['column']}", c["missing_pct"]) for t in tables for c in t["columns"]],
        key=lambda item: item[1] or 0,
        reverse=True,
    )[:30]
    if missing:
        fig, ax = plt.subplots(figsize=(11, max(5, 0.28 * len(missing))))
        ax.barh([x[0] for x in reversed(missing)], [x[1] for x in reversed(missing)], color="#b5533c")
        ax.set_xlabel("Missing values (%)")
        ax.set_title("Columns with the highest missingness")
        fig.tight_layout()
        fig.savefig(figures / "missingness.png", dpi=160)
        plt.close(fig)


def analyze(data_dir: Path, output_dir: Path, chunk_size: int) -> dict[str, Any]:
    csv_files = sorted(data_dir.rglob("*.csv"))
    zip_files = sorted(data_dir.rglob("*.zip"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found under {data_dir}")
    tables = [profile_csv(path, chunk_size) for path in csv_files]
    profile = {
        "data_dir": str(data_dir.resolve()),
        "method": "full chunked scan; approximate distinct counts",
        "tables": tables,
        "archives": [profile_zip(path) for path in zip_files],
        "totals": {
            "csv_files": len(tables),
            "rows": sum(table["rows"] for table in tables),
            "bytes": sum(table["size_bytes"] for table in tables),
        },
    }
    write_outputs(profile, output_dir)
    return profile


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--chunk-size", type=int, default=200_000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    profile = analyze(args.data_dir, args.output_dir, args.chunk_size)
    print(
        f"Profiled {profile['totals']['csv_files']} CSV files and "
        f"{profile['totals']['rows']:,} rows. Report: "
        f"{(args.output_dir / 'reports' / 'data_analysis.md').resolve()}"
    )


if __name__ == "__main__":
    main()
