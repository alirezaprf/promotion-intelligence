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
5. Prefer explicit columns. `SELECT *` is acceptable only when the complete row
   is useful and tightly bounded, such as the one-row overview or one exact
   episode. Never use it for schema discovery or an unfiltered multi-row view.
6. Add a reasonable `LIMIT` to detail and ranking queries unless the requested
   calculation genuinely needs every matching row.
7. Aggregate in PostgreSQL, not Python.
8. Guard divisions with `NULLIF(denominator, 0)`.
9. Qualify ambiguous columns and join only on documented keys.
10. If a query returns no rows, say so; do not replace it with a guess.
11. Never query rows to discover column names, print `df.columns` for schema
    discovery, or probe system catalogs. Use the system schema manifest and the
    domain skill. If a needed column is not listed, it is unavailable.
12. Prefer the narrowest view, push filters into SQL, and return an aggregate
    instead of raw rows whenever an aggregate answers the question.

## Result interpretation

- Round only for display; preserve queried values for calculations.
- Format monetary fields as US dollars with `US$` (for example `US$314.99`).
  Do not put a currency prefix on quantities, counts, or percentages.
- State the time window and row grain.
- Use a Markdown table for comparisons or rankings.
- Lead with the plain-language conclusion, then show the evidence.
- Use helpful visual cues such as 📊, 🏷️, 🏬, 📣, 🎟️, or ⚠️, but do not
  decorate every sentence.
- Explain technical status codes in ordinary language.
- Use only the documented meaning of a status code; never invent the reason.
- End with one concise limitation when it affects the decision.

## Controlled analytical calculations

Never derive counterfactual, incremental sales, or cannibalization from
descriptive before/during differences. Report them only from the reviewed
`copilot_campaign_performance` and `copilot_potential_cannibalization` views.
Never claim proven causal effects, profit, ROI, or future recommendations.
Call `*_incremental_sales_value` a **forecasted incremental sales value in
US dollars**, not incremental quantity or proven revenue caused by media.
