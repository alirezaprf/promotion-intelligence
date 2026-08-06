"""Export small aggregate baseline diagnostics from PostgreSQL.

No row-level facts or predictions are fetched by this command.
"""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_baseline_report",
    }


def fetch_rows(connection: Any, query: str) -> list[dict[str, Any]]:
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(query)
        return [dict(row) for row in cursor.fetchall()]


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"No rows available for {path.name}")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def format_number(value: Any) -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.4f}"


def write_report(path: Path, winner: dict[str, Any], metrics: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    final_rows = [
        row
        for row in metrics
        if row["fold_id"] == "final_test"
        and row["baseline_name"] == winner["baseline_name"]
        and row["history_mode"] == winner["history_mode"]
        and row["segment_type"] == "ALL"
    ]
    final = final_rows[0] if final_rows else {}
    content = f"""# Baseline evaluation report

## Selected baseline

- Baseline: `{winner['baseline_name']}`
- History mode: `{winner['history_mode']}`
- Selection folds: `{', '.join(winner['selection_folds'])}`
- Validation WAPE: {format_number(winner['validation_wape'])}
- Validation bias: {format_number(winner['validation_bias'])}
- Validation coverage: {format_number(winner['validation_coverage'])}

Selection used normal-demand rows from the two validation folds only. The final
test did not influence the winner.

## Locked final-test result

- WAPE: {format_number(final.get('wape'))}
- Bias: {format_number(final.get('bias'))}
- MAE: {format_number(final.get('mae'))}
- RMSE: {format_number(final.get('rmse'))}
- Coverage: {format_number(final.get('coverage'))}

These are forecast metrics, not proof of a causal effect. Promotion rows are
reported separately in `baseline_summary.csv` and only complete media episodes
may later contribute lift estimates.
"""
    path.write_text(content, encoding="utf-8")


def export(args: argparse.Namespace) -> None:
    connection = psycopg2.connect(**connection_kwargs(args))
    try:
        selection = fetch_rows(
            connection,
            "SELECT * FROM analytics.model_baseline_selection ORDER BY selection_rank",
        )
        if not selection or not any(row["is_selected"] for row in selection):
            raise RuntimeError("No selected baseline; run and validate the modeling workflow first")
        winner = next(row for row in selection if row["is_selected"])
        metrics = fetch_rows(
            connection,
            "SELECT * FROM analytics.model_baseline_metrics "
            "ORDER BY fold_id, baseline_name, history_mode, segment_type, segment_value",
        )
        products = fetch_rows(
            connection,
            "SELECT * FROM analytics.model_baseline_product_metrics "
            "ORDER BY fold_id, baseline_name, history_mode, product_id",
        )
        categories = fetch_rows(
            connection,
            "SELECT * FROM analytics.model_baseline_category_metrics "
            "ORDER BY fold_id, baseline_name, history_mode, category_key",
        )
    finally:
        connection.close()

    write_csv(args.output_dir / "metrics" / "baseline_selection.csv", selection)
    write_csv(args.output_dir / "metrics" / "baseline_summary.csv", metrics)
    write_csv(args.output_dir / "metrics" / "baseline_by_product.csv", products)
    write_csv(args.output_dir / "metrics" / "baseline_by_category.csv", categories)
    write_report(args.output_dir / "reports" / "baseline_report.md", winner, metrics)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts"))
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    return parser.parse_args()


def main() -> None:
    export(parse_args())


if __name__ == "__main__":
    main()
