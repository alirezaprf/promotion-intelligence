# Baseline evaluation and selection — step 6

## Selection policy

The counterfactual baseline is selected using only:

- `validation_1` and `validation_2`;
- `NORMAL` period rows;
- `normal` history mode;
- candidates with at least 50% prediction coverage.

Candidates are ordered by validation WAPE, absolute bias, coverage, then name.
The final test and promotion outcomes cannot influence selection.

## Metrics

- MAE
- WAPE
- forecast bias
- RMSE
- MASE where an exact adjacent-week normal training scale exists
- prediction coverage
- macro product WAPE

Metrics are available overall, by period label, product, and full category path.
Zero denominators return null rather than fabricated values.

## Aggregate report

After building the SQL workflow:

```powershell
$env:PGPASSWORD = "<database password>"
uv run python -m promo_intelligence.report_baselines
```

The command fetches aggregate metric tables only and writes CSV/Markdown under
`artifacts/`. It never loads row-level predictions or raw facts into Python.

Final-test metrics are reported once after validation-only selection. They are
forecast diagnostics, not causal evidence.
