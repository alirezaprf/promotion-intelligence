DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.exp_observed_average_predictions
        WHERE history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Observed-average prediction used current/future history';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.exp_observed_average_predictions
        WHERE predicted_sales < 0
           OR predicted_sales = 'NaN'::double precision
           OR predicted_sales = 'Infinity'::double precision
           OR predicted_sales = '-Infinity'::double precision
    ) THEN
        RAISE EXCEPTION 'Observed-average prediction is negative or non-finite';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.exp_observed_average_history
        WHERE history_sales <= 0
           OR history_week >= week_no
    ) THEN
        RAISE EXCEPTION 'History contains non-positive or future sales';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.exp_observed_average_targets
        WHERE actual_sales <= 0
           OR week_no > 90
    ) THEN
        RAISE EXCEPTION 'Targets include non-positive or audit-only rows';
    END IF;

    IF (
        SELECT count(*)
        FROM analytics.exp_observed_average_selection
        WHERE is_selected
    ) > 2 THEN
        RAISE EXCEPTION 'Selection produced more than one winner per grain';
    END IF;
END $$;

ANALYZE analytics.exp_observed_average_predictions;
ANALYZE analytics.exp_observed_average_metrics;
ANALYZE analytics.exp_observed_average_pooled_metrics;
ANALYZE analytics.exp_observed_average_common_metrics;
