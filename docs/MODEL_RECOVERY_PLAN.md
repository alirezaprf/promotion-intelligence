# Model recovery plan

## Why recovery is needed

At product-store-week grain, the selected baseline and all three ML candidates
had validation WAPE above 1.0. The frozen baseline then had 43.2% overall
coverage and 1.0613 WAPE in the audit-only final period. More tuning of the same
design is unlikely to repair missing signal or sparse histories.

## Candidate solutions

| Priority | Solution | Business estimand | Why it may work | Main risk |
|---:|---|---|---|---|
| 1 | Eligible active pairs + hurdle model | Store-product normal revenue | Separates sale occurrence from positive amount | Covers fewer sparse pairs |
| 2 | Product-week aggregation | Total product normal revenue | Pools stores and sharply reduces zeros | Dilutes partial-store promotions |
| 3 | Untreated-store control estimator | Retrospective treated-store counterfactual | Captures same-week product shocks | Not available as a future forecast |
| 4 | Hierarchical fallback | Mixed store/product scope | Uses fine grain only where supported | Requires explicit scope labels |

## Stage 1: predictability diagnostics

For each candidate grain, measure on weeks 10–90 only:

- row count, entity count, and zero-sales rate;
- median normal weeks per entity;
- share of entities with at least 4, 8, and 13 normal weeks;
- validation target coverage;
- normal-period rolling-median WAPE and bias;
- metrics for zero versus positive target weeks and by volume tier.

Diagnostics run in PostgreSQL. Python may fetch only aggregate result tables.

## Stage 2: richer store-level model

Add only past-available features:

- last normal sale and weeks since it occurred;
- prior normal zero streak and positive-sale rate;
- prior 4/8/13-week normal sums and medians;
- number of stores carrying the product in prior weeks;
- cold-start and history-eligibility flags.

Test a hurdle design:

```text
CatBoost classifier: P(sale > 0)
              ×
CatBoost/Tweedie regressor: E(revenue | sale > 0)
              =
expected normal revenue
```

All preprocessing and both stages are fitted independently inside each training
fold. Current-week treatment, target, and future information are forbidden.

## Stage 3: product-week model

Aggregate across reporting stores and retain:

- total revenue and units;
- reporting-store count and prior distribution;
- promoted-store count and exposure share;
- mutually exclusive normal, promotion, washout, and mixed-exposure labels.

Train only on fully normal weeks. Report this as a product-level counterfactual;
do not imply store-level effects.

## Stage 4: untreated-store controls

For a treated product-store-week, use only same-product stores known to be
`NO_MEDIA` and outside washout. Calibrate treated-versus-control scale using
earlier normal weeks. Validate with placebo treatment dates and leave-one-store-
out normal weeks.

This is a retrospective control-assisted counterfactual. Same-week control
outcomes make it unsuitable for forecasting a future campaign before it runs.

## Validation and stopping

- Development and selection use weeks 71–90 only.
- Weeks 91–101 have already been viewed and are audit-only.
- No random splits or current/future target features.
- Do not compare metrics across grains without naming the changed estimand.
- Minimum acceptance: coverage ≥80%, WAPE ≤0.90, absolute bias ≤0.25, and both
  validation folds beat their matching simple baseline.
- Stop and report limitations if no candidate passes; do not tune to audit-only
  final-period results.

## Stage 1 result

The server-side diagnostic completed without accessing weeks after 90.

| Grain | Ranking zero rate | Fold WAPE | Fold coverage | Decision |
|---|---:|---:|---:|---|
| Product-store-week, all | 83.5% | 1.060 / 1.061 | 89.8% / 83.5% | Weak |
| Product-store-week, active-8 | 83.4% | 1.048 / 1.058 | 91.1% / 87.0% | Weak |
| Product-week, known media | 8.6% | 0.294 / 0.386 | 89.2% / 84.0% | Promising, narrow scope |

Product-week passes the numerical gate, but its fully normal validation sample
contains only 140 rows across 42 products. It must retain a product-level scope
label and coverage warning.

## Stage 2 result

The active-pair CatBoost hurdle model achieved sale-occurrence AUC 0.84/0.82,
but revenue WAPE was 1.281/1.279 versus 1.048/1.058 for the matching baseline.
It is rejected. This suggests occurrence has signal, while store-level revenue
amount and timing remain too sparse for the current features.

## Stage 3 result

At product-week grain, the 13-week rolling median passes the predeclared gate
with WAPE 0.294/0.386, coverage 89.2%/84.0%, and bias 0.138/-0.050. CatBoost
improved validation 1 to 0.262 but regressed validation 2 to 0.452; XGBoost and
Ridge were also worse than the baseline. Therefore no ML candidate is adopted.

The accepted baseline applies only to observed product-weeks across reporting
stores with known media state. Evidence is limited to 140 fully normal
validation rows across 42 products; absent product-weeks are excluded rather
than assumed to have zero demand.

## Final recovery decision

Freeze `rolling_median_13_product_week` for the hackathon MVP. Stop additional
validation model searches to avoid overfitting the 140-row validation sample.
Defer the untreated-store design to causal sensitivity analysis: it uses
same-week control outcomes, so it is a different retrospective estimator rather
than a replacement forecast model.

Every downstream prediction must carry these labels:

- grain: `product_week_known_media`
- method: `forecasted counterfactual`
- history requirement: at least two fully normal observations in 13 weeks
- population: observed product-weeks across reporting known-media stores
- missing policy: absent product-weeks are unknown, not zero
- evidence warning: validation covers 140 rows across 42 products
