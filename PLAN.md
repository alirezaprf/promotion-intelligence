# Counterfactual promotion MVP plan

This file is the durable project checkpoint. Update it after every reviewed
step so progress and analytical decisions survive context compaction.

## Goal

Build a reproducible, leakage-safe forecasted counterfactual for promotions,
then estimate lift and uncertainty. Do not call results causal unless the
identification assumptions and diagnostics support that language.

## Fixed decisions

- Primary grain: product × store × week.
- Stable data window: weeks 10–101.
- Product ranking window: weeks 10–70 only.
- Reserved periods: validation 71–80 and 81–90; final test 91–101.
- Initial scope: top 100 products, chosen only from the ranking window.
- Primary target: weekly revenue.
- Units are secondary and exclude incompatible fuel/miscellaneous units.
- Media absence means `NO_MEDIA` only inside known causal-data scope; otherwise
  it means `UNKNOWN`.
- Missing product sales become zero only when that store is observed that week.
- Primary washout: two weeks; one week is retained for sensitivity analysis.
- Store media and household coupon campaigns are separate analytical systems.
- PostgreSQL performs large scans and transformations; Python must not fetch the
  full raw facts.
- Advanced candidates are Ridge regression, XGBoost, and CatBoost, compared
  with the selected rolling-median baseline.
- Model selection uses normal-demand rows in validation weeks 71–90 only.
- Weeks 91–101 were evaluated once after the original validation selection.
  They are now audit-only and must never be used to choose recovery features,
  grains, objectives, or hyperparameters.

## Steps

| Step | Title | Status | Review gate |
|---:|---|---|---|
| 1 | Build and validate modeling panel | ✅ Done | taskcheck: READY |
| 2 | Label promotions, episodes, and washout periods | ✅ Done | taskcheck: READY |
| 3 | Create chronological backtest folds | ✅ Done | taskcheck: READY |
| 4 | Build leakage-safe historical features | ✅ Done | taskcheck: READY |
| 5 | Implement simple baseline ladder | ✅ Done | taskcheck: READY |
| 6 | Evaluate baselines and select winner | ✅ Done | taskcheck: READY |
| 7 | Prepare ML-ready dataset without training | ✅ Done | taskcheck: READY |
| 8A | Specify advanced-model comparison | ✅ Done | taskcheck: READY |
| 8B | Implement leakage-safe training workflow | ✅ Done | taskcheck: READY |
| 8C | Train candidates and select on validation | ✅ Done | taskcheck: READY |
| 8D | Evaluate frozen winner on final test | ⚠️ Rejected | safety stop: weak accuracy/coverage |
| 8E | Diagnose predictability and candidate grains | ✅ Done | taskcheck: READY |
| 8F | Test richer store-level hurdle model | ❌ Rejected | taskcheck: READY |
| 8G | Test product-week aggregate model | ✅ Done | taskcheck: READY |
| 8H | Test untreated-store control model | ➖ Deferred | recovery gate already met |
| 8I | Select defensible recovery approach | ✅ Done | taskcheck: READY |
| 8J | Build separate sub-commodity-week baseline | ✅ Done | taskcheck: READY |
| 9 | Estimate promotion lift and uncertainty | ✅ Done | taskcheck: READY |
| 10 | Analyze household coupon campaigns | ✅ Done | taskcheck: READY |
| 11 | Measure potential cannibalization | ✅ Done | taskcheck: READY |
| 12 | Build campaign scorecards and final report | ✅ Done | taskcheck: READY |

## Step 1 checkpoint

Materialized `analytics.modeling_panel` using the reviewed workflow.

```text
panel rows                         779,524
ranked products                    100
known media products               86
known media stores                 114
media-promotion rows               252,755
zero-sale media rows preserved     174,822
pre-washout normal candidates      390,387
observed source/panel rows          203,441 / 203,441
```

Observed revenue and units match the source exactly. The build completed in
15.09 seconds with `work_mem=8MB`. No model was trained.

## Step 2 checkpoint

Materialized `analytics.modeling_panel_labeled` with contiguous media episodes,
one/two-week washout flags, overlap flags, mutually exclusive period labels, and
normal-demand eligibility.

```text
labeled panel rows                 789,393
media episodes                     134,790
media-promotion rows               252,755
one-week washout rows              146,204
two-week washout rows              239,762
normal rows after one-week washout 293,125
normal rows after two-week washout 225,983
media + campaign overlaps           45,035
media + discount overlaps           66,424
```

The build completed in 40.66 seconds with `work_mem=8MB`. Panel grain and
observed target totals remained unchanged. No model was trained.

## Step 3 checkpoint

Materialized deterministic chronological fold assignments using the fixed
boundaries. Media episodes and their full two-week washouts must fit inside an
evaluation window or receive `BOUNDARY_EXCLUDED`.

```text
backtest folds                         3
week-fold assignments                276
episode-fold assignments         404,370
complete evaluation assignments   32,860
boundary-excluded assignments     25,685
complete final-test episodes      11,587
final-test boundary episodes       8,209
```

The complete rebuild passed in 39.86 seconds. No model was trained.

## Step 4 checkpoint

Materialized exact-week entity lags, prior-normal rolling statistics,
product-level and category-store fallback histories, missing/history flags, and
an explicit feature catalog. All rolling windows end at `t-1`.

```text
feature rows                              789,393
catalog features                               32
default counterfactual features                27
rows with entity normal history           542,324
rows with product fallback                 668,514
rows with category-store fallback          613,857
unit-target-eligible rows                  781,434
```

The complete rebuild passed in 87.42 seconds with `work_mem=8MB`. No model was
trained.

## Step 5 checkpoint

Materialized the transparent weekly revenue baseline ladder for all reserved
evaluation targets. Observed and normal-demand history modes remain explicit.

```text
baseline/mode candidates                 31
evaluation targets                  264,965
row-level prediction candidates   8,213,915
predictions with enough history   6,044,689
```

The complete rebuild passed in 280.50 seconds with `work_mem=8MB`. Null target
weeks contribute neither value nor weight to EWMs. No ML model was trained.

## Step 6 checkpoint

Selected `rolling_median_13` with normal history using only normal-demand rows in
the two validation folds. Aggregate diagnostics were exported under `artifacts/`.

```text
MASE scale rows                         24,855
overall/period metric rows                 651
product metric rows                      9,176
category metric rows                     6,014
selected validation WAPE                1.0605
selected validation bias               -0.4792
selected validation coverage            0.8669
locked final-test WAPE                   1.0613
locked final-test coverage               0.4321
```

The simple baseline is weak, which is an honest benchmark rather than a causal
result. No ML model was trained.

## Step 7 checkpoint

Materialized a fold-aware dataset and an explicit 27-feature manifest. Training
eligibility is limited to normal-demand rows; evaluation and complete-promotion
eligibility remain separate. Revenue-derived values use signed `log1p`, so valid
returns are supported, while missing numerical histories remain null.

```text
ML dataset rows                       2,105,880
approved model features                      27
training-eligible rows                  579,962
forecast-evaluation rows                264,965
complete-promotion evaluation rows       45,719
locked final-test rows                   87,359
duplicate fold/entity/week keys               0
```

All 29 tests passed and the ordered SQL dry-run passed. Ruff could not start
because Windows denied removal of the existing `.venv/lib64` path. No model was
trained.

## Step 8A checkpoint

Define a reproducible comparison of Ridge regression, XGBoost, and CatBoost.
Each fold fits its own category encoder/imputer or native categorical handling
using training rows only. Promotion labels, current outcomes, baseline
predictions, and future weeks are forbidden model inputs. Selection uses WAPE,
bias, and MAE on normal validation rows, including an apples-to-apples subset
where the rolling-median baseline has coverage. The selected winner is frozen
before final-test evaluation.

## Step 8B checkpoint

Implemented fold-at-a-time training for Ridge, XGBoost, and CatBoost, raw-scale
metrics, common-row baseline comparison, artifact persistence, and explicit
safety stops. Final-test execution remains disabled until validation selects a
winner. All 37 tests passed, including synthetic fit/predict smoke tests for all
three model libraries.

## Step 8C checkpoint

Train all candidates on `validation_1` and `validation_2`, audit predictions,
select using normal validation rows only, produce the validation report, run
taskcheck, and commit. Stop on failed safety checks or nonsensical outputs.

The first attempt stopped safely before selection because CatBoost with an MAE
signed-log target produced 50.7% negative raw predictions on `validation_1`.
The retry keeps Ridge as the signed-log reference and uses Tweedie loss on raw
nonnegative revenue for XGBoost and CatBoost. The data and folds are unchanged.

The retry completed all six fits without a safety failure. On common normal
validation rows, the baseline WAPE was 1.0605 versus 1.1331 for Ridge, 1.2797
for CatBoost, and 1.2948 for XGBoost. Ridge was the best advanced candidate but
was 6.84% worse than the baseline and failed fold-stability acceptance, so
`rolling_median_13` remains selected. Final-test rows were not accessed.

Run `validation-20260806T051544Z-4cb9a0a5dc` completed in 217.4 seconds. All 39
tests passed, and the reproducible validation report is written to
`artifacts/reports/model_validation_report.md`.

## Step 8D checkpoint

The frozen `rolling_median_13` winner was evaluated once on weeks 91–101. It
failed the practical quality gate: overall WAPE 1.0613, normal-period WAPE
1.0720, overall bias -0.5026, overall coverage 43.2%, promotion coverage 26.7%,
and overall MASE 1.5516. No recovery choice may use these audit-only results.

## Recovery acceptance rules

A recovery candidate is good enough for the MVP only when validation weeks
71–90 show all of the following on its declared estimable population:

- at least 80% coverage;
- WAPE at or below 0.90;
- absolute bias at or below 0.25;
- improvement in both validation folds against the matching simple baseline;
- finite, plausible predictions with no hidden clipping or dropped failures.

Metrics from different grains or estimands must not be presented as if they were
the same problem. If no candidate passes, report the data limitation instead of
lowering the gate after seeing results.

## Recovery experiment order

1. Diagnose zeros, positive-sales density, normal-history support, volatility,
   and baseline predictability at product-store-week, eligible active-pair, and
   product-week grains.
2. At the current grain, add past-only last-normal-sale, zero-streak, recency,
   history-support, and distribution features; test a two-stage sale-probability
   plus positive-revenue model.
3. Test a denser product-week forecast. Its estimand is total product lift, not
   store-level lift, and partial-store media exposure must stay explicit.
4. Test a same-product untreated-store control estimator for retrospective
   campaign measurement. Same-week control outcomes are allowed only for this
   retrospective estimand and never presented as a future forecast.
5. Prefer a hierarchical approach: store-level estimates where history passes
   eligibility, otherwise product-level fallback with an explicit scope flag.

## Current work: Step 8E

Build server-side diagnostics for the candidate grains without loading raw facts
into Python. Use validation weeks only for comparisons and keep weeks 91–101 out
of all recovery decisions.

## Step 8E checkpoint

The diagnostic workflow completed in 5.4 seconds and fetched only 21 aggregate
rows. Store-level sparsity remained the main failure: 83.5% of normal rows were
zero, and restricting eligibility to 7,076 active pairs still produced WAPE
1.0478/1.0579 across the two validation folds.

The known-media product-week grain reduced the normal-row zero rate to 8.6%.
Its simple past-only 13-week median achieved 89.2%/84.0% coverage, WAPE
0.2943/0.3859, and bias 0.1384/-0.0501. It passes the fixed recovery gate, but
the fully normal validation scope is only 140 rows across 42 products. It is a
promising product-level MVP, not evidence that store-level prediction works.

```text
candidate                         zero rate   fold WAPE       fold coverage
product-store-week all              83.5%     1.060 / 1.061   89.8% / 83.5%
eligible active product-store       83.4%     1.048 / 1.058   91.1% / 87.0%
known-media product-week             8.6%     0.294 / 0.386   89.2% / 84.0%
```

## Current work: Step 8F

Test whether a two-stage sale-occurrence plus positive-revenue model can rescue
the current store grain. Keep the active-pair scope fixed from weeks 10–70 and
compare against its matching rolling-median baseline. Stop this branch if it
cannot pass the fixed quality gate; do not tune using audit-only weeks.

## Step 8F checkpoint

Run `store-hurdle-20260806T060954Z-1054adf584` trained on 172,234/186,714
active-pair normal rows and never accessed weeks after 90. The sale classifier
was useful (AUC 0.84/0.82), but expected-revenue WAPE was 1.281/1.279 versus
1.048/1.058 for the matching rolling median. Full coverage and bias near
-0.12/-0.18 did not compensate for worse absolute error, so this branch is
rejected without further tuning.

The experiment record includes the 35 features, parameters, fold boundaries,
seed, target/exclusion rules, artifact paths, and dataset SHA-256
`1054adf584133f5ba875118574f494fb7c521618f3ac9f459f16807c1ed31010`.

## Current work: Step 8G

Build and test a product-week model only within the known-media store scope.
Use only past store-count history, train on fully normal weeks, compare with the
product-week rolling median, and preserve the 42-product/140-validation-row scope
warning.

## Step 8G checkpoint

Run `product-week-20260806T062219Z-a2fdf78771` compared Ridge, XGBoost,
CatBoost, and the 13-week rolling median on 735/800 fully normal training rows
and 65/75 validation rows. The baseline remains selected:

| Model | Validation 1 WAPE | Validation 2 WAPE | Decision |
|---|---:|---:|---|
| Rolling median 13 | 0.294 | 0.386 | ✅ Selected |
| Ridge | 0.547 | 0.488 | ❌ Rejected |
| XGBoost Tweedie | 0.301 | 0.465 | ❌ Rejected |
| CatBoost Tweedie | 0.262 | 0.452 | ❌ Rejected; unstable across folds |

Baseline coverage was 89.2%/84.0% and bias 0.138/-0.050, so it passes the
fixed MVP gate. This is a limited product-level result: only 140 fully normal
validation rows across 42 products, covering observed product-weeks from
reporting stores with known media state. Missing product-weeks are excluded,
not converted to zero.

## Step 8I selection

Freeze `rolling_median_13_product_week` as the hackathon MVP counterfactual.
Its estimand is weekly product revenue across observed, reporting stores with
known media state—not store-level demand. Use only prior fully normal weeks,
require at least two observations in the prior 13 calendar weeks, and attach a
coverage/scope status to every prediction.

Do not run more validation-driven model searches. The untreated-store control
design is deferred to a later causal-sensitivity check because it estimates a
different retrospective quantity and is not needed to rescue forecast accuracy.
Weeks 91–101 remain audit-only and cannot change this selection.

## Step 8J checkpoint

Run `subcommodity-20260806T065320Z-e1bd6a56a6` evaluated independent 4-, 8-,
and 13-week normal-history medians across 57 full hierarchy paths. The 13-week
median was the only candidate to pass coverage, WAPE, and bias gates in both
validation folds.

| Window | Validation 1 WAPE / coverage | Validation 2 WAPE / coverage | Decision |
|---:|---:|---:|---|
| 4 weeks | 0.281 / 74.1% | 0.347 / 56.9% | ❌ Coverage |
| 8 weeks | 0.296 / 86.2% | 0.354 / 66.2% | ❌ Coverage |
| 13 weeks | 0.295 / 93.1% | 0.343 / 84.6% | ✅ Selected |

This model is frozen only for `sub_commodity_week_known_media` predictions. It
must not replace the selected product-week model or be interpreted as individual
product accuracy. Weeks 91–101 did not influence selection.

## Remaining MVP execution plan

### Step 8J — independent sub-commodity model

Build a separate `sub_commodity_week_known_media` series using the complete
department + commodity + sub-commodity path. Backtest 4-, 8-, and 13-week
past-only normal medians on weeks 71–90, freeze the winner without using weeks
91–101, and label every output so it cannot be substituted for product demand.

### Step 9 — promotion effects and uncertainty

Apply the frozen product-week baseline to promotion and washout episodes. Export
actual, forecasted counterfactual, incremental revenue, lift percentage, history
coverage, and empirical residual intervals. Do not fabricate margin, cost,
profit, ROI, units, inventory, or causal certainty when inputs are unavailable.

## Step 9 checkpoint

Run `promotion-effects-20260806T070047Z-3076db8a2c` applied the frozen 13-week
product median to all 7,776 observed product-weeks. It identified 693 contiguous
product-level media episodes and calibrated 5th/95th residual bounds of
-60/+40 sales-value units from 121 covered normal validation rows. Empirical
week-level interval coverage was 92.6%.

| Episode status | Episodes | Use |
|---|---:|---|
| Full coverage | 241 | ✅ Scorecard eligible |
| Partial coverage | 34 | ⚠️ Show with warning |
| Not estimable | 418 | ❌ No effect claim |

The 275 episodes with at least one estimable row have forecasted incremental
revenue of 42,462.31 in dataset sales-value units. This is not profit or proven
causal lift. The bounds are sums of calibrated week-level residual bounds, not
formal episode-level confidence intervals. Partial store exposure remains
explicit on every week.

### Step 10 — household coupon diagnostics

Keep household targeting, coupon eligibility, and redemption separate from the
store-media counterfactual. Produce campaign-level targeted/reached/redeemed
counts and ambiguity flags without assigning uncertain redemptions as facts.

## Step 10 checkpoint

Run `coupon-funnel-20260806T070517Z-ffc5316cc7` preserved all 30 campaigns and
2,318 raw redemption events. It classified 1,570 events as confidently matched,
433 as ambiguous, and 315 as unmatched.

```text
7,208 targeted households
  ↓
7,056 reached households
  ↓
5,581 eligible-product purchasing households

2,318 separately recorded redemption events
  ↓ attribution against transaction candidates
1,570 confident / 433 ambiguous / 315 unmatched events

723 households had at least one confidently matched redemption
```

All 30 campaigns had recorded redemptions; 24 contained at least one ambiguous
or unmatched event. These are descriptive coupon-funnel statistics, not
incremental sales or evidence that targeting caused purchase/redemption.

### Step 11 — potential cannibalization

Use the frozen sub-commodity counterfactual as a portfolio check. Compare net
sub-commodity residual with promoted-product residuals, flag overlapping media,
and report only `potential_cannibalization`; never manufacture product-level
substitution from a category total.

## Step 11 checkpoint

Run `cannibalization-20260806T070952Z-10808b2a90` preserved all 693 product
media episodes and compared the frozen product residual with the frozen
sub-commodity residual over the same promotion/washout weeks.

| Status | Episodes |
|---|---:|
| Estimable potential cannibalization | 113 |
| Insufficient product coverage | 452 |
| Insufficient category coverage | 71 |
| Overlapping category promotions | 16 |
| No positive product lift | 41 |

Of the 113 comparable positive-lift episodes, only 3 had a nonzero possible
offset; 110 were zero. Total flagged potential cannibalized revenue was 91.33
sales-value units. This is an indirect residual comparison that may reflect
baseline or availability mismatch, so `causal_claim` is always false.

### Step 12 — scorecards and final report

Create reproducible campaign/media-episode scorecards, confidence/status flags,
rank only comparable estimable rows, and render a concise hackathon report with
methods, metrics, limitations, and defensible next actions. Dashboard work is
limited to a cached-output viewer after analytical outputs pass review.

## Step 12 checkpoint

Final pipeline run `2026-08-06T07:25:01.918275+00:00` rebuilt all reviewed
downstream stages in dependency order in 11.0 seconds. Final scorecard run
`scorecards-20260806T072501Z-8023d8d65e` preserved all 693 media episodes.

| Scorecard result | Episodes |
|---|---:|
| Comparable and rank eligible | 190 |
| Positive empirical range | 115 |
| Negative empirical range | 2 |
| Inconclusive empirical range | 124 |
| Unknown direction / insufficient coverage | 452 |

Ranking requires full counterfactual coverage and no partial store exposure.
Lift percentage is suppressed when its denominator is smaller than the
empirical residual scale. Recommendations are limited to controlled retests,
redesign, or data-quality actions. Profit and ROI remain explicitly unavailable.

Cached outputs:

- `artifacts/scorecards/media_episode_scorecards.csv`
- `artifacts/scorecards/coupon_campaign_funnel.csv`
- `artifacts/reports/hackathon_mvp_report.md`
- `artifacts/scorecards/run.json`
- `artifacts/pipeline/run.json`

The Streamlit app reads only these cached reviewed outputs; it contains no core
analytical calculations and does not train or query raw data live.

## Reproducible commands

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_modeling_panel --work-mem 8MB
python -m pytest tests/test_build_modeling_panel.py tests/test_build_enriched_transactions.py
```
