# Leakage-safe historical features — step 4

## Output

`analytics.model_features_weekly` keeps the product-store-week target and audit
labels alongside past-only candidate features. It does not fit an imputer,
encoder, scaler, baseline, or model.

`analytics.model_feature_catalog` is the feature whitelist. Downstream model
code must select inputs from this table rather than using every numeric column.

## Prediction protocol

Features support rolling one-week-ahead evaluation: week `t` may use information
available through week `t-1`. No feature uses the current or a future target.

Exact entity lags are provided for the observed-history baseline, but they are
not enabled in the default counterfactual feature set because a prior lag may
contain promotion lift. The default set uses promotion- and washout-cleaned
history instead.

## Feature hierarchy

```text
product-store normal history
    → product normal history across stores
    → full-category-path history at the store
```

This supports sparse product-store pairs without pretending they have long local
histories. Coverage-count features accompany every fallback.

## Windows and missing values

- Exact lags: 1, 2, 4, 8, and 13 calendar weeks.
- Normal rolling windows: prior 4, 8, and 13 calendar weeks.
- Window frames use `RANGE ... PRECEDING`, not row counts.
- Numerical history with insufficient support stays null.
- Categorical nulls become the explicit `UNKNOWN` level.
- No global mean imputation is performed before chronological splitting.

## Targets

Revenue is primary. `unit_target_eligible` excludes `KIOSK-GAS` and
`MISC SALES TRAN`, whose quantity units are incompatible with ordinary products.

Current promotion labels, outcomes, discounts, baskets, households, and
transaction counts are not part of the default feature whitelist.
