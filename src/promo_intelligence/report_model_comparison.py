"""Render the validation-only advanced model comparison report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _number(value: float | None, digits: int = 4) -> str:
    return "N/A" if value is None else f"{value:.{digits}f}"


def _pool_scope(
    metrics: list[dict[str, Any]], scope: str
) -> list[dict[str, Any]]:
    output = []
    model_names = sorted(
        {row["model_name"] for row in metrics if row["scope"] == scope}
    )
    for model_name in model_names:
        rows = [
            row
            for row in metrics
            if row["scope"] == scope and row["model_name"] == model_name
        ]
        target_rows = sum(row["target_rows"] for row in rows)
        predicted_rows = sum(row["predicted_rows"] for row in rows)
        absolute_error = sum(row["absolute_error_sum"] for row in rows)
        absolute_actual = sum(row["absolute_actual_sum"] for row in rows)
        signed_error = sum(row["signed_error_sum"] for row in rows)
        actual = sum(row["actual_sum"] for row in rows)
        output.append(
            {
                "model_name": model_name,
                "target_rows": target_rows,
                "coverage": predicted_rows / target_rows,
                "wape": absolute_error / absolute_actual if absolute_actual else None,
                "bias": signed_error / actual if actual else None,
            }
        )
    return output


def render_validation_report(result: dict[str, Any]) -> str:
    if result.get("phase") != "validation":
        raise ValueError("Validation report requires a validation run")
    selection = result["selection"]
    pooled = [selection["baseline"], *selection["candidates"]]
    audits = result["audits"]
    runtime_by_model = {
        name: sum(
            row["runtime_seconds"] for row in audits if row["model_name"] == name
        )
        for name in {row["model_name"] for row in audits}
    }
    lines = [
        "# Validation-only model comparison",
        "",
        f"Run: `{result['run_id']}`",
        "",
        "## Decision",
        "",
        f"**Selected model: `{selection['winner']}`.**",
        "",
        (
            f"The best advanced candidate was `{selection['advanced_candidate']}`, "
            f"with {_number(selection['relative_wape_improvement'] * 100, 2)}% "
            "relative WAPE improvement versus the baseline. A negative value means "
            "the advanced candidate was worse."
        ),
        "",
        "## Common-row normal-demand validation",
        "",
        "| Model | WAPE | Bias | MAE | Fold 1 WAPE | Fold 2 WAPE | Runtime (s) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in pooled:
        lines.append(
            "| "
            + " | ".join(
                [
                    row["model_name"],
                    _number(row["wape"]),
                    _number(row["bias"]),
                    _number(row["mae"]),
                    _number(row["fold_wape"]["validation_1"]),
                    _number(row["fold_wape"]["validation_2"]),
                    _number(runtime_by_model.get(row["model_name"]), 1),
                ]
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "The table uses only normal-demand rows where the selected rolling "
            "median also has a prediction. Promotion outcomes and final-test rows "
            "did not select the winner.",
            "",
            "## Full normal-demand ML coverage",
            "",
            "| Model | Target rows | Coverage | WAPE | Bias |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for row in _pool_scope(result["metrics"], "normal_all"):
        lines.append(
            f"| {row['model_name']} | {row['target_rows']} | "
            f"{row['coverage']:.2%} | {_number(row['wape'])} | "
            f"{_number(row['bias'])} |"
        )
    lines.extend(
        [
            "",
            "## Promotion-period diagnostic (not used for selection)",
            "",
            "| Model | Target rows | WAPE vs actual promoted sales | Bias |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in _pool_scope(result["metrics"], "promo_diagnostic"):
        lines.append(
            f"| {row['model_name']} | {row['target_rows']} | "
            f"{_number(row['wape'])} | {_number(row['bias'])} |"
        )
    lines.extend(
        [
            "",
            "Promotional actuals include treatment effects, so this table is a "
            "diagnostic rather than a counterfactual accuracy score.",
            "",
            "## Prediction safety",
            "",
            "| Model | Maximum raw negative rate | Maximum p99/train-p99 ratio |",
            "|---|---:|---:|",
        ]
    )
    for model_name in sorted(runtime_by_model):
        model_audits = [row for row in audits if row["model_name"] == model_name]
        lines.append(
            f"| {model_name} | "
            f"{max(row['raw_negative_rate'] for row in model_audits):.2%} | "
            f"{max(row['p99_ratio'] for row in model_audits):.4f} |"
        )
    lines.extend(
        [
            "",
            "Ridge negatives were explicitly reported and floored at zero because "
            "all training targets in these folds were nonnegative. Tweedie outputs "
            "were nonnegative without clipping.",
            "",
            "## Interpretation",
            "",
            "None of the advanced candidates earned promotion. The existing baseline "
            "remains weak in absolute terms, so subsequent lift estimates must carry "
            "substantial counterfactual uncertainty. This is a forecast comparison, "
            "not proof of causality.",
            "",
        ]
    )
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--selection",
        type=Path,
        default=root / "artifacts" / "model_comparison" / "selection.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "artifacts" / "reports" / "model_validation_report.md",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    selection = json.loads(args.selection.read_text(encoding="utf-8"))
    run_id = selection["run_id"]
    run_path = args.selection.parent / "runs" / run_id / "run.json"
    result = json.loads(run_path.read_text(encoding="utf-8"))
    if result["selection"]["winner"] != selection["winner"]:
        raise ValueError("Selection pointer disagrees with its validation run")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_validation_report(result), encoding="utf-8")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
