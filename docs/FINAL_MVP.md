# Final hackathon MVP

## Reproducible architecture

```text
PostgreSQL raw/enriched/modeling views
  ↓
product-week rolling median + sub-commodity-week rolling median
  ↓
media episode effects + empirical residual ranges
  ├─ descriptive household coupon funnel (separate treatment system)
  └─ potential sub-commodity cannibalization diagnostic
  ↓
copilot-ready scorecards → cached CSV/Markdown → Streamlit viewer
```

The final pipeline performs large joins and windows in PostgreSQL. Python reads
only small validation summaries, 693 media scorecards, and 30 campaign funnels.

## Main result

The reliable MVP grain is product-week, not product-store-week. The selected
13-week normal-history median achieved validation WAPE 0.294/0.386 and coverage
89.2%/84.0%. The independent sub-commodity median achieved WAPE 0.295/0.343 and
coverage 93.1%/84.6%.

Of 693 product media episodes:

- 241 have full product counterfactual coverage;
- 34 have partial coverage;
- 418 are not estimable;
- 190 have full coverage and no partial store exposure, so they are comparable
  enough for the ranking;
- 115 full-coverage episodes have a positive empirical range, 2 have a negative
  range, and 124 are inconclusive.

Direction counts include full-coverage partial-exposure episodes; ranking does
not. This distinction is preserved in the scorecard fields.

## Copilot contracts

### Media episode scorecard

Use `analytics.model_media_episode_scorecards`. Important fields include:

- actual and forecasted counterfactual revenue;
- incremental revenue and empirical lower/upper range;
- history/exposure confidence status;
- effect direction and controlled next action;
- potential-cannibalization status/value;
- nullable profit/ROI plus missing-economics status;
- `analysis_method = forecasted_counterfactual_not_causal`;
- `estimated_causal_effect = false`.

### Sub-commodity prediction

Use `analytics.model_subcommodity_counterfactuals`. Never substitute category
predictions for a product prediction.

### Household coupon campaign

Use `analytics.model_coupon_campaign_funnel`. It is a descriptive targeting and
redemption funnel and must not be joined to media lift as if the treatments were
the same.

## Final limitations

- No campaign cost, unit margin, inventory, or stock-out signal.
- Profit and ROI cannot be calculated defensibly.
- Missing product/category weeks are unknown rather than zero.
- Only 121 normal validation rows calibrate the empirical residual range.
- Week-level ranges are summed; they are not formal episode confidence intervals.
- Potential cannibalization is an indirect residual comparison, not identified
  product substitution.
- Recommendations are controlled experiments or data improvements, not
  automated budget allocation.

## Run

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.pipeline --config configs/default.yaml
python -m streamlit run app.py
```

Primary cached deliverables:

- `artifacts/reports/hackathon_mvp_report.md`
- `artifacts/scorecards/media_episode_scorecards.csv`
- `artifacts/scorecards/coupon_campaign_funnel.csv`
- `artifacts/scorecards/run.json`
- `artifacts/pipeline/run.json`
