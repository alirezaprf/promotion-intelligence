# Hackathon and Demo Checklist

## Before data release

- [ ] Repository and `uv` environment work from a clean clone
- [ ] Configurable column mapping exists
- [ ] Synthetic sample dataset exists
- [ ] Schema validation and profiling functions exist
- [ ] Promotion/washout labeling is tested
- [ ] Seasonal-naïve baseline is implemented
- [ ] Time-based split utility is implemented
- [ ] Economics functions are tested
- [ ] Streamlit shell runs without real data
- [ ] Raw data paths are ignored by Git

## First 60 minutes after data release

- [ ] Copy data to `data/raw/` without modification
- [ ] Identify files, keys, grain, and date coverage
- [ ] Read data dictionary and business definitions
- [ ] Confirm units versus revenue semantics
- [ ] Confirm gross/net sales and returns treatment
- [ ] Inspect promotion overlap
- [ ] Check campaign cost and margin units
- [ ] Find inventory or availability signals
- [ ] Generate audit report
- [ ] Choose modeling grain

## Day 1 target

- [ ] Canonical cleaned panel
- [ ] Campaign eligibility table
- [ ] Promotion and washout labels
- [ ] EDA charts
- [ ] Seasonal-naïve campaign estimates
- [ ] Initial profit/ROI outputs
- [ ] One actual-versus-baseline visualization

## Day 2 target

- [ ] Global CatBoost/LightGBM model
- [ ] Rolling backtest
- [ ] Prediction intervals
- [ ] Placebo tests
- [ ] Cannibalization prototype
- [ ] Campaign ranking
- [ ] Dashboard connected to real outputs

## Day 3 target

- [ ] Freeze model and data version
- [ ] Run final pipeline cleanly
- [ ] Export all tables and figures
- [ ] Select 2–3 campaign case studies
- [ ] Prepare recommendation scenario
- [ ] Rehearse 10-minute presentation
- [ ] Prepare answers for assumptions and limitations

## Dashboard minimum

```text
┌ Campaign selector ─ product/category/channel/date ┐
├ Actual vs counterfactual + uncertainty            ┤
├ Lift | Profit | ROI | Confidence                   ┤
├ Cannibalized products / net category effect       ┤
├ Similar historical campaigns                      ┤
└ Recommended next action + assumptions              ┘
```

## Suggested 10-minute presentation

| Time | Content |
|---:|---|
| 0:00–1:00 | Business problem and why before/after is misleading |
| 1:00–2:00 | Data and analytical grain |
| 2:00–4:00 | Counterfactual method and validation |
| 4:00–6:00 | Campaign case study: lift, profit, ROI |
| 6:00–7:00 | Cannibalization and portfolio effect |
| 7:00–8:30 | Campaign ranking and recommendation |
| 8:30–9:30 | Live dashboard |
| 9:30–10:00 | Limitations and next steps |

## Judge questions to prepare for

### “How do you know the promotion caused the lift?”

Explain the counterfactual, pre-period fit, controls, placebo tests, and uncertainty. Avoid claiming proof beyond the design.

### “Why this model?”

Show that it beats seasonal naïve, controls bias, scales across products, and remains interpretable enough for business use.

### “How do you handle cannibalization?”

Show promoted SKU lift, related-product losses, and net category effect.

### “What happens when data is missing?”

Show explicit confidence/status flags and fallback behavior from `DATA_CONTRACT.md`.

### “How is the recommendation generated?”

Describe constrained scenario simulation using predicted incremental profit and downside risk—not an unsupported LLM opinion.

## Demo safety

- [ ] Cache outputs; do not train live
- [ ] Include a static fallback screenshot/export
- [ ] Use a known default campaign
- [ ] Validate filters before presentation
- [ ] Show units/currency clearly
- [ ] Avoid overcrowded charts
- [ ] Keep one slide for assumptions and limitations

## Submission package

- [ ] Source code
- [ ] README and setup commands
- [ ] Locked dependencies
- [ ] Configuration files
- [ ] Model/metric outputs allowed by rules
- [ ] Presentation file
- [ ] Short architecture diagram
- [ ] Data-quality summary
- [ ] Reproduction command

## Final quality gate

```text
Can a judge understand:
1. the counterfactual,
2. the incremental economics,
3. the cannibalization,
4. the uncertainty,
5. the recommended action
within two minutes of seeing the dashboard?
```
