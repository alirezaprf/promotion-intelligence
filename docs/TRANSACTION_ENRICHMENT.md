# Transaction enrichment workflow

## Outcome

`analytics.transactions_enriched` preserves one row per `raw.transactions`
line and adds product, household, campaign/coupon, redemption-candidate, and
store-media context. Raw tables remain unchanged.

`analytics.counterfactual_weekly_panel` then aggregates the enriched fact to
one row per product-store-week. It is a modeling base table, not a finished
feature matrix: leakage-safe lags and chronological splits belong downstream.

Large joins execute inside PostgreSQL. Python reads only a one-row validation
summary, so the workflow does not load millions of records into application
memory.

## Run

PowerShell:

```powershell
$env:PGPASSWORD = "<database password>"
uv run python -m promo_intelligence.build_enriched_transactions
```

The SQL source is in `sql/enrichment/` and runs in filename order. All files
execute in one transaction: a failure rolls back the complete rebuild.

## Stages

```text
raw dimensions
    → deduplicated campaign/coupon mappings
    → compact household-day-product transaction context
    → campaign and redemption candidate matches
    → product-store-week media matches
    → transactions_enriched
    → invariant validation
    → counterfactual_weekly_panel
```

The 36-million-row `raw.causal_data` table is scanned once on the database
server. Only keys that occur in transactions are retained. `work_mem` defaults
to 16 MB and parallel query is disabled, so joins can spill to PostgreSQL
temporary files instead of exhausting RAM or Docker shared memory.

## Campaign definitions

- `campaign_targeted`: the household was assigned to an active campaign.
- `campaign_coupon_promo`: the household was targeted, the campaign was active,
  and the purchased product was supported by a campaign coupon.
- `coupon_redemption_candidate`: a redemption event can map to the transaction's
  household, day, and product.
- `coupon_redemption_confident`: there is one candidate transaction line, or one
  coupon-discounted candidate line.
- `coupon_redemption_ambiguous`: the redemption has multiple candidate lines.

Campaign and coupon matches are stored as arrays and counts. They are aggregated
before the final join, preventing many-to-many mappings from multiplying sales.
`eligible_campaign_coupon_matches` and `possible_redemption_matches` preserve
the exact campaign-to-coupon relationships as structured JSON.

The product-store-week panel uses campaign-active product weeks derived from
campaign dates and coupon eligibility, independently of which households later
purchased. It is suitable for excluding campaign-contaminated weeks from a
store-media baseline. Estimating household campaign effects requires a separate
household-level panel; transaction-conditioned purchaser flags must not be used
as the campaign treatment label.

## Validation

`analytics.enrichment_validation` records coverage counts and verifies:

- source row count equals enriched row count;
- total quantity is unchanged;
- total sales value is unchanged.
- weekly panel rows equal distinct transaction product-store-week keys.

Any failed invariant aborts and rolls back the build.
