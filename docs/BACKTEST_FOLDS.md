# Chronological backtest folds — step 3

## Boundaries

The fold boundaries are explicit configuration, not inferred from the data:

| Fold | Training | Evaluation | Role |
|---|---|---|---|
| `validation_1` | weeks 10–70 | weeks 71–80 | validation |
| `validation_2` | weeks 10–80 | weeks 81–90 | validation |
| `final_test` | weeks 10–90 | weeks 91–101 | final test |

Product ranking remains fixed using weeks 10–70. Later validation and test
revenue cannot influence product selection.

## Outputs

- `analytics.model_backtest_folds`: three fold definitions.
- `analytics.model_week_fold_assignments`: one split role for every week/fold.
- `analytics.model_episode_fold_assignments`: fold-specific media-episode status.

Episode statuses:

| Status | Meaning |
|---|---|
| `TRAIN_HISTORY` | Episode and two-week washout finish inside training |
| `EVALUATION_COMPLETE` | Episode and washout fit entirely inside evaluation |
| `BOUNDARY_EXCLUDED` | Episode or washout crosses an evaluation boundary |
| `OUTSIDE` | Episode is not relevant to this fold |

Only `EVALUATION_COMPLETE` episodes may contribute promotion-effect metrics.
Boundary episodes stay visible for audit and are never silently shortened.

This step assigns periods only. It does not compute features, predictions, or
train a model.
