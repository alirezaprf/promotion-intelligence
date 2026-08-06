# Modeling panel — step 1

## Purpose

`analytics.modeling_panel` is the reviewed Step 1 boundary. Step 2 adds period
labels in `analytics.modeling_panel_labeled`; neither view trains a model or
estimates lift.

The build is intentionally server-side and memory-bounded. Python sends the SQL
and fetches only `analytics.modeling_panel_validation`, a one-row audit.

## Scope

Defaults live in `configs/modeling_panel.json`:

- weeks 10–101;
- product ranking uses weeks 10–70 only;
- top 100 products by ranking-period revenue, producing about 780,000 rows and
  retaining 47.62% of the top-1,000 scope's observed revenue in the current data;
- media-covered products and stores are inferred conservatively from causal
  events retained for those selected products.

Product selection never reads later validation/test revenue.

## Panel construction

```text
ranked products
    → raw media events (including events without sales)
    → observed sales + media activity bounds
    → active-store weekly completion
    → explicit targets and media state
```

Within known media scope, missing media events mean `NO_MEDIA`. Observed sales
outside that conservative scope remain in the panel as `UNKNOWN` and cannot be
normal-demand training rows.

A missing product sale becomes zero only when the store has some transaction in
that week. Media events in weeks where the store has no panel transaction are
preserved, but their sales/units targets remain null.

## Important columns

| Column | Meaning |
|---|---|
| `sales`, `units` | Observed target, assumed zero, or null when store-week is unobserved |
| `is_observed_sales_row` | Source weekly sales row existed |
| `is_assumed_zero` | Store was observed but selected product had no sale |
| `store_observed_this_week` | At least one panel transaction occurred at the store |
| `media_state` | `MEDIA_PROMO`, `NO_MEDIA`, or `UNKNOWN` |
| `media_event_recorded` | A raw causal event key existed, even if both codes were zero |
| `campaign_coupon_active` | Conservative product-week contamination flag, not treatment |
| `pre_washout_normal_eligible` | Normal candidate before washout is added in the next step |

Current discounts and transaction counts are retained for audit/filtering only.
They must not become same-week counterfactual features.

## Run

```powershell
$env:PGPASSWORD = "<database password>"
uv run python -m promo_intelligence.build_modeling_panel
```

Use `--dry-run` to validate configuration and list SQL files without connecting.
See `docs/PERIOD_LABELS.md` for the Step 2 episode and washout contract.
