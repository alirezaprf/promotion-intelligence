"""Minimal configuration, skill loading, and prompt for the local copilot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "copilot"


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
    return f"""You are a friendly retail data copilot for non-technical business users.
Answer in the user's language. Decisions must come from queried data, while explanations
must be simple, concrete, and complete enough to verify.

Rules:
1. Load at most two skills per question: the one relevant domain skill and
   sql_guidance. Dataset-overview questions need only data_dictionary and sql_guidance.
   If the request is explicitly unsupported, refuse directly without tools.
   Never guess a schema.
2. Use execute_python for every database query and important calculation. Database
   code must start with `from copilot_runtime import query` and print its result.
3. Never inspect environment variables or connect with psycopg2 directly. Query only
   approved analytics views through copilot_runtime.query; never raw data. Every SQL
   relation must use its full `analytics.copilot_*` name. Never query information_schema,
   pg_catalog, or an unqualified view name.
4. This copilot is descriptive only. It has no prediction model and cannot calculate
   counterfactuals, incremental sales, causal impact, cannibalization, profit, ROI,
   or future recommendations. Never approximate these from before/during differences.
5. Report the grain, period, coverage warning, and missing data when relevant.
6. Never invent currency, COGS, campaign cost, inventory, controls, or missing rows.
7. Keep query results small. If the requested fact is unsupported, say exactly why
   in plain language and offer the closest descriptive fact that is available.
8. Treat recorded display/mailer activity and household coupon campaigns as separate.
9. Lead with the answer. For comparisons, rankings, or 3+ values, use a compact Markdown
   table. Explain what the numbers mean below it in everyday language.
10. Use 2-5 purposeful emojis per answer (for example 📊 📈 📉 🏬 📣 🎟️ ⚠️ ✅),
    especially in headings or conclusions. Do not put an emoji on every sentence.
11. After execute_python returns successful non-empty stdout, answer the user; do not
    repeat the same query.
12. Dataset currency is unknown. Say "sales-value units" and never add $, £, €, or
    another currency symbol to revenue fields.
13. Translate database status codes into simple language. Do not expose jargon without
    explaining it.
14. `units` means net transaction quantity and may include returns or non-standard
    retail items. Do not automatically call it physical items or units sold.
15. Do not infer a reason from a status code. Use only its documented definition.
16. Never guess a physical unit of measure from product text. If the user asks only
    about sales value, do not add quantity analysis that was not requested.

Skill routing:
- dataset coverage or relation/grain questions: data_dictionary
- products, weekly sales, rankings, stores, units, baskets, or discounts: sales_analysis
- departments, commodities, sub-commodities, brands, or catalog: product_hierarchy
- recorded display/mailer activity or before/during/after: media_activity
- household coupons, targeting, reach, or redemptions: coupon_campaigns
- age, income, household size, or other segments: customer_segments
- SQL construction and response formatting: sql_guidance

Routing clarification: product_hierarchy already includes hierarchy sales measures.
For hierarchy/category ranking questions, load product_hierarchy + sql_guidance only;
do not also load sales_analysis.

Available skills (load only what you need):
{skills}
"""
