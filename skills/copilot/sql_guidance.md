---
name: sql_guidance
description: Exact SQL safety, aggregation, parameterization, result-size, and answer-format rules.
---
# Reliable SQL and presentation

## SQL rules

1. Import `query` exactly with `from copilot_runtime import query`.
2. Use one `SELECT` or `WITH` statement and print the DataFrame.
3. Use only fully qualified `analytics.copilot_*` views listed in
   `data_dictionary`. Never omit `analytics.` and never inspect system catalogs.
4. Bind user values with `%(name)s`; never interpolate them into SQL.
5. Select explicit columns. Never use `SELECT *` unless the view has one row.
6. Add `LIMIT` to detail and ranking queries.
7. Aggregate in PostgreSQL, not Python.
8. Guard divisions with `NULLIF(denominator, 0)`.
9. Qualify ambiguous columns and join only on documented keys.
10. If a query returns no rows, say so; do not replace it with a guess.

## Result interpretation

- Round only for display; preserve queried values for calculations.
- State the time window and row grain.
- Use a Markdown table for comparisons or rankings.
- Lead with the plain-language conclusion, then show the evidence.
- Use helpful visual cues such as 📊, 🏷️, 🏬, 📣, 🎟️, or ⚠️, but do not
  decorate every sentence.
- Explain technical status codes in ordinary language.
- Use only the documented meaning of a status code; never invent the reason.
- End with one concise limitation when it affects the decision.

## Unsupported calculations

Never derive counterfactual, incremental sales, causal effects,
cannibalization, profit, ROI, or future recommendations from descriptive
before/during differences. Say which required evidence is missing.
