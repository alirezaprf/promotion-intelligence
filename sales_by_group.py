"""Group transaction sales by a product-hierarchy level and export to Excel.

Read-only: joins ``data/transaction_data.csv`` to ``data/product.csv`` on
``PRODUCT_ID``, groups sales by your chosen level, prints a top-N table to the
console, and writes an Excel workbook.

Usage
-----
    uv run python sales_by_group.py --level sub_commodity   # default
    uv run python sales_by_group.py --level commodity
    uv run python sales_by_group.py --level commodity --output artifacts/sales_by_commodity.xlsx

Outputs
-------
- ``artifacts/sales_by_<level>.xlsx`` (configurable) with three sheets:
    1. ``sales_by_<level>`` — every group, sorted by net sales
    2. ``top_<n>``          — the ``--top`` largest groups (default 20)
    3. ``notes``            — metric definitions and data caveats
- A top-N table printed to the console.

Only pandas + openpyxl are required (both already in ``pyproject.toml``).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

UNMAPPED_LABEL = "UNKNOWN / UNMAPPED"
FUEL_DEPARTMENTS = {"KIOSK-GAS", "MISC SALES TRAN"}

TRANSACTION_COLUMNS = [
    "PRODUCT_ID",
    "QUANTITY",
    "SALES_VALUE",
    "RETAIL_DISC",
    "COUPON_MATCH_DISC",
]
PRODUCT_COLUMNS = ["PRODUCT_ID", "DEPARTMENT", "COMMODITY_DESC", "SUB_COMMODITY_DESC"]

GROUP_COLUMN = {
    "commodity": "COMMODITY_DESC",
    "sub_commodity": "SUB_COMMODITY_DESC",
}

COLUMN_ORDER = [
    "group",
    "transaction_lines",
    "distinct_products",
    "units",
    "units_ex_fuel_departments",
    "net_sales_value_usd",
    "gross_revenue_usd",
    "retailer_discount_spend_usd",
    "avg_sales_per_line_usd",
    "n_commodities",
    "n_sub_commodities",
    "n_departments",
]

MONEY_COLUMNS = {
    "net_sales_value_usd",
    "gross_revenue_usd",
    "retailer_discount_spend_usd",
    "avg_sales_per_line_usd",
}


def load_transactions(path: Path) -> pd.DataFrame:
    """Read only the transaction columns needed for the aggregation."""
    return pd.read_csv(path, usecols=TRANSACTION_COLUMNS)


def load_products(path: Path) -> pd.DataFrame:
    """Read the product hierarchy and normalise encoded blanks to a visible bucket."""
    frame = pd.read_csv(path, usecols=PRODUCT_COLUMNS)
    for column in ("DEPARTMENT", "COMMODITY_DESC", "SUB_COMMODITY_DESC"):
        cleaned = frame[column].astype("string").str.strip()
        frame[column] = cleaned.fillna(UNMAPPED_LABEL).replace("", UNMAPPED_LABEL)
    return frame


def build_merged(data_dir: Path) -> pd.DataFrame:
    """Left-join transactions to the product hierarchy and derive safe revenue columns."""
    transactions = load_transactions(data_dir / "transaction_data.csv")
    products = load_products(data_dir / "product.csv")
    merged = transactions.merge(products, on="PRODUCT_ID", how="left")
    # Gross (regular shelf) revenue: retailer-funded discounts added back.
    merged["gross_revenue"] = (
        merged["SALES_VALUE"] - merged["RETAIL_DISC"] - merged["COUPON_MATCH_DISC"]
    )
    # Units with fuel departments excluded: QUANTITY there is thousandths of a gallon.
    merged["units_ex_fuel"] = merged["QUANTITY"].where(
        ~merged["DEPARTMENT"].isin(FUEL_DEPARTMENTS), 0
    )
    for column in ("DEPARTMENT", "COMMODITY_DESC", "SUB_COMMODITY_DESC"):
        merged[column] = merged[column].fillna(UNMAPPED_LABEL)
    return merged


def aggregate(merged: pd.DataFrame, level: str) -> pd.DataFrame:
    """Group by the chosen hierarchy level and aggregate sales, units, and context."""
    group_col = GROUP_COLUMN[level]
    grouped = merged.groupby(group_col, dropna=False)
    result = grouped.agg(
        transaction_lines=("QUANTITY", "size"),
        distinct_products=("PRODUCT_ID", "nunique"),
        units=("QUANTITY", "sum"),
        units_ex_fuel_departments=("units_ex_fuel", "sum"),
        net_sales_value_usd=("SALES_VALUE", "sum"),
        gross_revenue_usd=("gross_revenue", "sum"),
        n_commodities=("COMMODITY_DESC", "nunique"),
        n_sub_commodities=("SUB_COMMODITY_DESC", "nunique"),
        n_departments=("DEPARTMENT", "nunique"),
    )
    # Discounts are stored negative; report retailer-funded spend as positive.
    # Includes COUPON_MATCH_DISC (also retailer-funded); COUPON_DISC is
    # manufacturer-funded and deliberately excluded.
    result["retailer_discount_spend_usd"] = (
        grouped["RETAIL_DISC"].sum().abs() + grouped["COUPON_MATCH_DISC"].sum().abs()
    )
    result["avg_sales_per_line_usd"] = (
        result["net_sales_value_usd"] / result["transaction_lines"]
    )
    result = result.sort_values("net_sales_value_usd", ascending=False).reset_index()
    result = result.rename(columns={group_col: "group"})
    money = list(MONEY_COLUMNS)
    result[money] = result[money].round(2)
    return result.reindex(columns=COLUMN_ORDER)


def write_excel(
    result: pd.DataFrame, level: str, path: Path, notes: list[tuple[str, str]], top_n: int = 20
) -> None:
    """Write the grouped table, top-N, and notes to a styled Excel workbook."""
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    path.parent.mkdir(parents=True, exist_ok=True)
    sheet_name = f"sales_by_{level}"
    top_sheet_name = f"top_{top_n}"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        result.to_excel(writer, sheet_name=sheet_name, index=False)
        result.head(top_n).to_excel(writer, sheet_name=top_sheet_name, index=False)
        pd.DataFrame(notes, columns=["Item", "Note"]).to_excel(
            writer, sheet_name="notes", index=False
        )
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill("solid", fgColor="35618F")
        for sheet in writer.book.worksheets:
            sheet.freeze_panes = "A2"
            for cell in sheet[1]:
                cell.font = header_font
                cell.fill = header_fill
            for column_cells in sheet.columns:
                letter = get_column_letter(column_cells[0].column)
                width = max(
                    (len(str(cell.value)) if cell.value is not None else 10)
                    for cell in column_cells
                )
                sheet.column_dimensions[letter].width = min(max(width + 2, 10), 45)
            if sheet.title in (sheet_name, top_sheet_name):
                for row in sheet.iter_rows(min_row=2):
                    for cell in row:
                        header = sheet.cell(row=1, column=cell.column).value
                        if header in MONEY_COLUMNS:
                            cell.number_format = "#,##0.00"


def build_notes(level: str, merged: pd.DataFrame) -> list[tuple[str, str]]:
    total_lines = len(merged)
    unmapped = int((merged["COMMODITY_DESC"] == UNMAPPED_LABEL).sum())
    return [
        ("Source files", "data/transaction_data.csv left-joined to data/product.csv on PRODUCT_ID (0 orphan products per the data discovery report)."),
        ("Grouping level", f"Rows grouped by {GROUP_COLUMN[level]} alone, as requested."),
        ("Transaction lines", f"{total_lines:,} transaction lines were aggregated."),
        ("Unmapped products", f"{unmapped:,} lines ({100 * unmapped / max(total_lines, 1):.2f}%) have no usable COMMODITY_DESC (blank or unmapped) and are bucketed under '{UNMAPPED_LABEL}' instead of being dropped."),
        ("net_sales_value_usd", "= sum(SALES_VALUE). Revenue actually received by the retailer, net of all discounts."),
        ("gross_revenue_usd", "= sum(SALES_VALUE - RETAIL_DISC - COUPON_MATCH_DISC). What shoppers paid before retailer-funded discounts (regular shelf price)."),
        ("retailer_discount_spend_usd", "= |sum(RETAIL_DISC)| + |sum(COUPON_MATCH_DISC)|. Retailer-funded loyalty/promo discount given away (99.5% of all discount dollars; includes the retailer's coupon match). COUPON_DISC is manufacturer-funded and deliberately excluded."),
        ("avg_sales_per_line_usd", "= net_sales_value_usd / transaction_lines."),
        ("units", "= sum(QUANTITY). CAUTION: the unit of measure varies by department. KIOSK-GAS and MISC SALES TRAN rows are fuel recorded in thousandths of a gallon (98.7% of total quantity but only 7.5% of revenue)."),
        ("units_ex_fuel_departments", "= sum(QUANTITY) with KIOSK-GAS and MISC SALES TRAN rows excluded. Use this for any unit-based comparison."),
        ("n_commodities", "For sub_commodity grouping: how many COMMODITY_DESC values this sub-commodity label spans."),
        ("n_sub_commodities", "For commodity grouping: how many sub-commodities sit inside this commodity."),
        ("n_departments", "How many DEPARTMENT values this group spans."),
        ("Hierarchy warning", "SUB_COMMODITY_DESC labels are NOT unique across commodities (one label can map to up to 20 commodities) and COMMODITY_DESC spans up to 9 departments. If you need strictly unique groups, group on DEPARTMENT + COMMODITY_DESC + SUB_COMMODITY_DESC instead."),
        ("Encoded blanks", "Whitespace/blank DEPARTMENT, COMMODITY_DESC and SUB_COMMODITY_DESC values are bucketed as 'UNKNOWN / UNMAPPED'; literal 'NO COMMODITY DESCRIPTION' rows are kept under their own label."),
        ("No cost data", "There is no cost or margin anywhere in the dataset. This output is revenue-only; no profit or ROI is claimed."),
    ]


def print_top(result: pd.DataFrame, top: int) -> None:
    total_net = float(result["net_sales_value_usd"].sum())
    print(f"\nTop {top} groups by net sales  (total net sales: ${total_net:,.2f})")
    print(f"{'#':>3}  {'group':<38} {'lines':>11} {'net sales $':>14} {'gross $':>14} {'share':>7}")
    for index, row in result.head(top).iterrows():
        share = 100 * float(row["net_sales_value_usd"]) / total_net if total_net else 0.0
        print(
            f"{index + 1:>3}  {str(row['group'])[:38]:<38} {row['transaction_lines']:>11,} "
            f"{row['net_sales_value_usd']:>14,.2f} {row['gross_revenue_usd']:>14,.2f} {share:>6.1f}%"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--level",
        choices=sorted(GROUP_COLUMN),
        default="sub_commodity",
        help="Product-hierarchy level to group by (default: sub_commodity)",
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output .xlsx path (default: artifacts/sales_by_<level>.xlsx)",
    )
    parser.add_argument(
        "--top", type=int, default=20, help="Number of rows to print to the console (default: 20)"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    merged = build_merged(args.data_dir)
    result = aggregate(merged, args.level)
    output = args.output or Path("artifacts") / f"sales_by_{args.level}.xlsx"
    write_excel(result, args.level, output, build_notes(args.level, merged), top_n=args.top)
    print_top(result, args.top)
    print(f"\nExcel workbook written to: {output.resolve()}")


if __name__ == "__main__":
    main()
