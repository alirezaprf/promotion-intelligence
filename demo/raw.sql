-- Shared by the synthetic replay and the optional CSV importer.
-- Fail rather than replace any existing raw data.
CREATE SCHEMA raw;
CREATE TABLE raw.transactions (
    household_key integer, basket_id bigint, day integer, product_id integer,
    quantity integer, sales_value numeric, store_id integer, retail_disc numeric,
    trans_time integer, week_no integer, coupon_disc numeric, coupon_match_disc numeric
);
CREATE TABLE raw.causal_data (
    product_id integer, store_id integer, week_no integer, display text, mailer text
);
CREATE TABLE raw.product (
    product_id integer, manufacturer integer, department text, brand text,
    commodity_desc text, sub_commodity_desc text, curr_size_of_product text
);
CREATE TABLE raw.hh_demographic (
    household_key integer, age_desc text, marital_status_code text, income_desc text,
    homeowner_desc text, hh_comp_desc text, household_size_desc text, kid_category_desc text
);
CREATE TABLE raw.campaign_desc (
    campaign integer, description text, start_day integer, end_day integer
);
CREATE TABLE raw.campaign_table (household_key integer, campaign integer, description text);
CREATE TABLE raw.coupon (coupon_upc bigint, product_id integer, campaign integer);
CREATE TABLE raw.coupon_redempt (household_key integer, day integer, coupon_upc bigint, campaign integer);
