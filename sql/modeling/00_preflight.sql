DO $$
DECLARE
    required_relation text;
    settings_count integer;
BEGIN
    FOREACH required_relation IN ARRAY ARRAY[
        'raw.causal_data',
        'raw.product',
        'analytics.counterfactual_weekly_panel',
        'analytics.enrich_campaign_product_weeks'
    ] LOOP
        IF to_regclass(required_relation) IS NULL THEN
            RAISE EXCEPTION 'Required relation % does not exist', required_relation;
        END IF;
    END LOOP;

    IF to_regclass('pg_temp.modeling_settings') IS NULL THEN
        RAISE EXCEPTION 'Temporary modeling_settings table was not created by the runner';
    END IF;

    SELECT count(*) INTO settings_count FROM pg_temp.modeling_settings;
    IF settings_count <> 1 THEN
        RAISE EXCEPTION 'Expected exactly one modeling settings row, found %', settings_count;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM pg_temp.modeling_settings
        WHERE min_week < 1
           OR max_week < min_week
           OR ranking_end_week NOT BETWEEN min_week AND max_week
           OR validation_1_start_week <> ranking_end_week + 1
           OR validation_1_end_week < validation_1_start_week
           OR validation_2_start_week <> validation_1_end_week + 1
           OR validation_2_end_week < validation_2_start_week
           OR final_test_start_week <> validation_2_end_week + 1
           OR final_test_end_week <> max_week
           OR final_test_end_week < final_test_start_week
           OR top_products < 1
    ) THEN
        RAISE EXCEPTION 'Invalid modeling panel settings';
    END IF;
END $$;
