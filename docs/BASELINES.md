# Weekly baseline ladder — step 5

## Purpose

`analytics.model_baseline_predictions` contains transparent one-week-ahead
revenue predictions for evaluation weeks only. These are deterministic formulas,
not trained ML models.

The ladder includes:

- zero reference;
- prior historical mean;
- exact lags 1, 4, and 13;
- seasonal median across exact lags 1/2/4/8/13;
- shifted rolling means and medians over 4/8/13 weeks;
- past-only exponential means with spans 4/8/13;
- simple median ensembles.

## History modes

| Mode | History used | Purpose |
|---|---|---|
| `observed` | All earlier observed targets | General forecasting benchmark |
| `normal` | Earlier two-week-washout normal targets only | Counterfactual benchmark |
| `reference` | No history | Zero sanity check |

Both modes are emitted for historical means, exact lags, seasonal medians,
rolling means/medians, exponential means, and ensembles. The two modes are
never mixed silently. Insufficient history produces a null
prediction plus `has_sufficient_history = false`; no fallback value is invented.

## Evaluation scope

Predictions are produced only for rows with an observed target in one of the
three chronological evaluation windows. Each row retains its period label,
episode ID, and episode-fold status. Later promotion-effect metrics must use only
`EVALUATION_COMPLETE` media episodes.

Every history query is bounded by:

```text
history.week_no <= prediction.week_no - 1
```

No CatBoost, LightGBM, GLM, or other model is trained in this step.
