-- Fast safety checks only. Large fact tables are not copied to the client.
DO $$
DECLARE
    required_table text;
BEGIN
    FOREACH required_table IN ARRAY ARRAY[
        'raw.transactions',
        'raw.product',
        'raw.hh_demographic',
        'raw.campaign_desc',
        'raw.campaign_table',
        'raw.coupon',
        'raw.coupon_redempt',
        'raw.causal_data'
    ] LOOP
        IF to_regclass(required_table) IS NULL THEN
            RAISE EXCEPTION 'Required table % does not exist', required_table;
        END IF;
    END LOOP;

    IF EXISTS (
        SELECT 1 FROM raw.product GROUP BY product_id HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'raw.product contains duplicate product_id values';
    END IF;

    IF EXISTS (
        SELECT 1 FROM raw.hh_demographic GROUP BY household_key HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'raw.hh_demographic contains duplicate household_key values';
    END IF;

    IF EXISTS (
        SELECT 1 FROM raw.campaign_desc
        WHERE start_day IS NULL OR end_day IS NULL OR end_day < start_day
    ) THEN
        RAISE EXCEPTION 'raw.campaign_desc contains invalid campaign boundaries';
    END IF;
END $$;

