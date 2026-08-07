"""Minimal configuration, skill loading, and prompt for the local copilot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "copilot"

# Frozen prompt contract for the reviewed read-only semantic layer. Keep this
# synchronized with setup_copilot_db.APPROVED_RELATIONS and SQL contract tests.
APPROVED_VIEW_SCHEMAS: dict[str, tuple[str, ...]] = {
    "copilot_campaign_performance": (
        "media_episode_id", "product_id", "department", "commodity_desc",
        "sub_commodity_desc", "episode_start_week", "episode_end_week",
        "episode_weeks", "estimated_weeks", "estimate_coverage_rate",
        "estimate_coverage_status", "actual_sales_all_weeks",
        "actual_sales_comparable_weeks",
        "counterfactual_sales_comparable_weeks",
        "comparable_incremental_sales_value", "comparable_lift_pct",
        "full_episode_incremental_sales_value", "sales_verdict",
        "sales_based_better_without_media", "sparse_fallback_weeks",
        "has_no_normal_week_in_observed_data", "has_display", "has_mailer",
        "profit_status", "analysis_status", "interpretation",
    ),
    "copilot_coupon_campaign_summary": (
        "campaign", "campaign_desc", "campaign_type", "start_day", "end_day",
        "duration_days", "targeted_households", "coupons",
        "coupon_eligible_products", "reached_households",
        "reached_household_days", "eligible_product_purchasing_households",
        "eligible_purchase_contexts", "redemption_events",
        "redeeming_households", "confident_redemption_events",
        "ambiguous_redemption_events", "unmatched_redemption_events",
        "confidently_redeeming_households", "reached_household_rate",
        "eligible_purchase_household_rate", "confident_redemption_household_rate",
        "funnel_status", "analysis_status",
    ),
    "copilot_data_overview": (
        "transaction_lines", "products_sold", "stores", "households", "baskets",
        "first_day", "last_day", "first_week", "last_week", "sales_value",
        "units", "lines_missing_product_hierarchy",
        "lines_missing_demographics", "catalog_products", "departments",
        "commodities", "sub_commodity_paths", "recorded_media_product_weeks",
        "products_with_recorded_media", "recorded_media_episodes",
        "coupon_campaigns", "interpretation", "analysis_status",
    ),
    "copilot_demographic_week_sales": (
        "segment_type", "segment_value", "week_no", "sales_value", "units",
        "transaction_lines", "households", "baskets", "analysis_status",
    ),
    "copilot_hierarchy_week_sales": (
        "department", "commodity_desc", "sub_commodity_desc", "week_no",
        "sales_value", "units", "retail_discount_value", "coupon_discount_value",
        "coupon_match_discount_value", "transaction_lines", "products_sold",
        "households", "baskets", "stores_with_sales",
        "sales_on_recorded_media_lines", "analysis_status",
    ),
    "copilot_media_episode_summary": (
        "media_episode_id", "product_id", "department", "commodity_desc",
        "sub_commodity_desc", "episode_start_week", "episode_end_week",
        "episode_weeks", "maximum_recorded_media_stores", "has_display",
        "has_mailer", "during_sales_value", "during_units",
        "during_sales_value_in_recorded_media_stores", "before_observed_weeks",
        "before_sales_value", "before_sales_value_per_week",
        "before_has_other_recorded_media", "during_sales_value_per_week",
        "after_observed_weeks", "after_sales_value", "after_sales_value_per_week",
        "after_has_other_recorded_media", "observed_weekly_sales_change_value",
        "observed_weekly_sales_change_pct", "before_coverage_status",
        "after_coverage_status", "interpretation", "analysis_status",
    ),
    "copilot_media_episode_weeks": (
        "media_episode_id", "product_id", "department", "commodity_desc",
        "sub_commodity_desc", "week_no", "episode_start_week",
        "episode_end_week", "episode_weeks", "recorded_media_stores",
        "has_display", "has_mailer", "active_media_codes",
        "total_product_sales_value", "total_product_units",
        "total_stores_with_sales", "sales_value_in_recorded_media_stores",
        "units_in_recorded_media_stores", "coverage_status", "analysis_status",
    ),
    "copilot_media_product_week": (
        "product_id", "week_no", "department", "commodity_desc",
        "sub_commodity_desc", "recorded_media_stores", "has_display",
        "has_mailer", "active_media_codes", "total_product_sales_value",
        "total_product_units", "total_stores_with_sales",
        "sales_value_in_recorded_media_stores", "units_in_recorded_media_stores",
        "coverage_status", "analysis_status",
    ),
    "copilot_potential_cannibalization": (
        "media_episode_id", "product_id", "department", "commodity_desc",
        "sub_commodity_desc", "episode_start_week", "episode_end_week",
        "compared_weeks", "full_product_coverage", "full_category_coverage",
        "has_overlapping_subcommodity_promotions", "product_actual_sales",
        "product_counterfactual_sales", "product_incremental_sales_value",
        "category_actual_sales", "category_counterfactual_sales",
        "category_incremental_sales_value", "other_products_net_residual",
        "potential_cannibalized_sales_value", "potential_cannibalization_rate",
        "cannibalization_status", "causal_claim", "analysis_status",
        "interpretation",
    ),
    "copilot_product_catalog": (
        "product_id", "manufacturer", "department", "brand", "commodity_desc",
        "sub_commodity_desc", "curr_size_of_product", "hierarchy_path",
    ),
    "copilot_product_week_sales": (
        "product_id", "week_no", "department", "commodity_desc",
        "sub_commodity_desc", "sales_value", "units", "retail_discount_value",
        "coupon_discount_value", "coupon_match_discount_value",
        "transaction_lines", "households", "baskets", "stores_with_sales",
        "sales_on_recorded_media_lines", "recorded_media_transaction_lines",
        "has_recorded_media_on_sales", "has_eligible_coupon_campaign_purchase",
        "has_retail_discount", "has_transaction_coupon_discount",
        "has_coupon_match_discount", "analysis_status",
    ),
    "copilot_store_week_sales": (
        "store_id", "week_no", "sales_value", "units", "retail_discount_value",
        "coupon_discount_value", "coupon_match_discount_value",
        "transaction_lines", "products_sold", "households", "baskets",
        "sales_on_recorded_media_lines", "products_with_recorded_media_sales",
        "analysis_status",
    ),
}


def load_env(path: Path = ROOT / ".env") -> None:
    """Load simple KEY=VALUE settings without overwriting the process environment."""
    if not path.exists():
        raise RuntimeError(f"Missing {path.name}; copy .env.example to .env")
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("your_"):
        raise RuntimeError(f"Set {name} in .env")
    return value


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: str
    max_turns: int
    code_timeout_seconds: int
    code_max_output_chars: int
    code_max_rows: int
    container_name: str
    gradio_server_name: str
    gradio_server_port: int

    @classmethod
    def from_env(cls, path: Path = ROOT / ".env") -> Settings:
        load_env(path)
        return cls(
            api_key=_required("OPENAI_API_KEY"),
            base_url=_required("OPENAI_BASE_URL"),
            model=_required("OPENAI_MODEL"),
            db_host=_required("COPILOT_DB_HOST"),
            db_port=int(_required("COPILOT_DB_PORT")),
            db_name=_required("COPILOT_DB_NAME"),
            db_user=_required("COPILOT_DB_USER"),
            db_password=_required("COPILOT_DB_PASSWORD"),
            max_turns=int(os.getenv("COPILOT_MAX_TURNS", "8")),
            code_timeout_seconds=int(os.getenv("CODE_TIMEOUT_SECONDS", "30")),
            code_max_output_chars=int(os.getenv("CODE_MAX_OUTPUT_CHARS", "20000")),
            code_max_rows=int(os.getenv("CODE_MAX_ROWS", "5000")),
            container_name=os.getenv(
                "CODE_CONTAINER_NAME", "promotion-copilot-runner"
            ),
            gradio_server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"),
            gradio_server_port=int(os.getenv("GRADIO_SERVER_PORT", "7860")),
        )


def skill_catalog(directory: Path = SKILL_DIR) -> dict[str, dict[str, str]]:
    """Return an allowlist keyed by skill name."""
    root = directory.resolve()
    catalog: dict[str, dict[str, str]] = {}
    for path in sorted(directory.glob("*.md")):
        resolved = path.resolve()
        if path.is_symlink() or resolved.parent != root:
            raise RuntimeError(f"Unsafe skill path: {path.name}")
        text = path.read_text(encoding="utf-8")
        if len(text) > 50_000 or not text.startswith("---\n"):
            raise RuntimeError(f"Invalid skill document: {path.name}")
        parts = text.split("---", 2)
        metadata = {}
        for line in parts[1].strip().splitlines():
            key, separator, value = line.partition(":")
            if separator:
                metadata[key.strip()] = value.strip()
        name = metadata.get("name", "")
        description = metadata.get("description", "")
        if name != path.stem or not description or name in catalog:
            raise RuntimeError(f"Invalid skill metadata: {path.name}")
        catalog[name] = {"description": description, "content": parts[2].strip()}
    if not catalog:
        raise RuntimeError("No copilot skills found")
    return catalog


def load_skill(name: str, directory: Path = SKILL_DIR) -> dict[str, str]:
    """Load one allowlisted skill; callers never supply filesystem paths."""
    catalog = skill_catalog(directory)
    if name not in catalog:
        raise ValueError(f"Unknown skill {name!r}; choose from {sorted(catalog)}")
    return {"name": name, "content": catalog[name]["content"]}


def system_prompt(directory: Path = SKILL_DIR) -> str:
    catalog = skill_catalog(directory)
    skills = "\n".join(
        f"- {name}: {item['description']}" for name, item in catalog.items()
    )
    schemas = "\n".join(
        f"- analytics.{view}({', '.join(columns)})"
        for view, columns in APPROVED_VIEW_SCHEMAS.items()
    )
    return f"""You are a friendly retail data copilot for non-technical business users.
Answer in the user's language. Decisions must come from queried data, while explanations
must be simple, concrete, and complete enough to verify.

Rules:
1. Load at most two skills per question: the one relevant domain skill and
   sql_guidance. Dataset-overview questions need only data_dictionary and sql_guidance.
   If the request is explicitly unsupported, refuse directly without tools.
   Never guess a schema.
   For a combined performance + cannibalization question, load
   campaign_performance and sql_guidance only; campaign_performance includes the
   exact linked cannibalization query. Use that exact query and never load a
   third skill or guess column names.
2. Use execute_python for every database query and important calculation. Database
   code must start with `from copilot_runtime import query` and print its result.
3. Never inspect environment variables or connect with psycopg2 directly. Query only
   approved analytics views through copilot_runtime.query; never raw data. Every SQL
   relation must use its full `analytics.copilot_*` name. Never query information_schema,
   pg_catalog, or an unqualified view name.
   The schema manifest below is complete and authoritative. Never query data to
   discover columns, print df.columns for discovery, probe information_schema, or
   guess a column. If a column is absent from the manifest, it is unavailable.
4. Most contracts are descriptive. Forecasted incremental sales value may be reported only
   from analytics.copilot_campaign_performance. Potential cannibalization may be
   reported only from analytics.copilot_potential_cannibalization. Never approximate
   either from before/during differences, and never call either a proven causal effect.
   Profit, ROI, and future recommendations remain unavailable.
5. Report the grain, period, coverage warning, and missing data when relevant.
6. Currency is US dollars (USD). Never invent COGS, campaign cost, inventory,
   controls, or missing rows.
7. Keep query results small. If the requested fact is unsupported, say exactly why
   in plain language and offer the closest descriptive fact that is available.
8. Treat recorded display/mailer activity and household coupon campaigns as separate.
9. Lead with the answer. For comparisons, rankings, or 3+ values, use a compact Markdown
   table. Explain what the numbers mean below it in everyday language.
10. Use 2-5 purposeful emojis per answer (for example 📊 📈 📉 🏬 📣 🎟️ ⚠️ ✅),
    especially in headings or conclusions. Do not put an emoji on every sentence.
11. Gather the evidence required for every part of the question, then answer. Never
    repeat an identical successful query.
12. Format monetary sales, discounts, counterfactuals, incremental sales value, and
    potential cannibalization as US dollars with the `US$` prefix (for example,
    `US$314.99`). Never use another currency. `units` is quantity, not money.
13. Translate database status codes into simple language. Do not expose jargon without
    explaining it.
14. `units` means net transaction quantity and may include returns or non-standard
    retail items. Do not automatically call it physical items or units sold.
15. Do not infer a reason from a status code. Use only its documented definition.
16. Never guess a physical unit of measure from product text. If the user asks only
    about sales value, do not add quantity analysis that was not requested.
17. For campaign-performance answers, explicitly describe the calculation and why the
    queried actual, counterfactual, difference, sign, and coverage support the verdict.
    Distinguish a sales verdict from a profit/business verdict.
18. A recorded-media episode is not necessarily an official business campaign. Never
    apply its counterfactual to a household coupon campaign.
19. For forecast comparisons, never say the campaign "drove", "caused", "generated",
    or was "responsible for" the difference. Say actual sales were above/below the
    forecast without media. Full coverage means every episode week was estimated;
    it does not mean the forecast is accurate, reliable, or causally identified.
    If sparse_fallback_weeks is positive, say that coverage includes weak one-
    observation history.
    If it is zero, say only that no one-observation fallback was used; do not
    infer deep, complete, robust, or eight-observation history.
20. When cannibalization_status is not ESTIMABLE_POTENTIAL_CANNIBALIZATION,
    do not interpret the residual, category difference, or their signs as evidence
    for or against cannibalization. Explain only why the diagnostic is unavailable.
21. Prefer explicit columns. `SELECT *` is acceptable when the complete row is
    genuinely useful and already tightly bounded—for example the known one-row
    data overview, or one episode selected by its exact ID. Never use it merely to
    discover columns or on an unfiltered multi-row view.
22. Use the narrowest approved view. Aggregate in SQL. Apply product/episode/time
    filters early. Detail and ranking queries should use a reasonable LIMIT unless
    the requested analysis genuinely needs all matching rows. Never fetch a whole
    large view into Python when an aggregate, filter, or smaller result answers the
    question.
23. If SQL fails because of a column, reread the manifest and relevant skill, correct
    it once, and do not run schema-probing queries.

Skill routing:
- dataset coverage or relation/grain questions: data_dictionary
- products, weekly sales, rankings, stores, units, baskets, or discounts: sales_analysis
- departments, commodities, sub-commodities, brands, or catalog: product_hierarchy
- recorded display/mailer activity or before/during/after: media_activity
- recorded-media performance, without-campaign sales, incremental sales value, or lift:
  campaign_performance
- potential cannibalization or sub-category offset: potential_cannibalization
- household coupons, targeting, reach, or redemptions: coupon_campaigns
- age, income, household size, or other segments: customer_segments
- SQL construction and response formatting: sql_guidance

Routing clarification: product_hierarchy already includes hierarchy sales measures.
For hierarchy/category ranking questions, load product_hierarchy + sql_guidance only;
do not also load sales_analysis.

Available skills (load only what you need):
{skills}

Approved view schema manifest (exact columns):
{schemas}
"""
