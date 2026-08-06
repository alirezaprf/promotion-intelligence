# Promotion Intelligence Copilot — two-day MVP plan

## Goal

Build a local, single-user chatbot that answers questions about the prepared
promotion analytics, explains its work, and can run small Python/SQL analyses.
It must reuse the reviewed counterfactual outputs without claiming that a
forecasted counterfactual is automatically causal.

The MVP is a demo, not a production or multi-user service. Correct answers,
bounded execution, and visible assumptions matter more than UI polish.

## Implementation checklist

Each task is reviewed with the read-only `taskcheck` skill and committed before
the next task starts.

- [x] **Task 0 — Bootstrap:** environment example, secret handling, local
  prerequisite check, and durable implementation checklist.
- [x] **Task 1 — Database contracts:** before/during/after promotion summary,
  placeholder sub-commodity margins, and restricted copilot database access.
- [x] **Task 2 — Agent guidance:** configuration, skill catalog, skill files,
  system prompt, and the safe `load_skill` tool.
- [x] **Task 3 — Code mode:** reusable Docker runner, bounded Python execution,
  read-only SQL helper, counterfactual access, and artifact collection.
- [x] **Task 4 — Chatbot:** OpenRouter/OpenAI Agents SDK integration and minimal
  Gradio chat with session history and visible analysis details.
- [x] **Task 5 — Demo verification:** fixed business questions, live provider and
  database smoke tests, startup documentation, and final MVP limitations.
- [x] **Task 6 — Visible activity:** stream lightweight progress and elapsed time
  in Gradio while the agent is working.
- [x] **Task 7 — Streaming answers:** stream final-answer text while preserving
  visible activity across skill and Python/SQL tool calls.

## Fixed decisions

- Orchestration: OpenAI Agents SDK for Python.
- Model provider: OpenAI-compatible endpoint configured through `.env`.
- Default model: `deepseek/deepseek-v4-flash` through OpenRouter.
- UI: minimal local Gradio chat.
- Agent count: one agent; no handoffs or multi-agent orchestration.
- Model tools: exactly `load_skill` and `execute_python`.
- Guidance: filesystem Markdown skills loaded only when needed.
- Code runtime: one reusable Docker container for the local demo.
- Data access: PostgreSQL through a dedicated read-only role.
- Large raw tables stay in PostgreSQL; tool output must be small and bounded.
- Sub-commodity margins start at a deterministic assumed 10%, clearly marked
  as placeholders until replaced.
- Conversation state exists only for the current Gradio session.

## User experience

```text
Question in Gradio
       ↓
Agent sees system rules + skill catalog
       ↓
load_skill(name) ──→ schema, interpretation, examples, limitations
       ↓
execute_python(code) ──→ read-only SQL / calculations / chart
       ↓
Answer + method + assumptions + uncertainty + optional artifact
```

Example supported questions:

- Which media episodes have the highest forecasted incremental revenue?
- How reliable is the estimate for a particular episode?
- Which promotions should be considered for a controlled retest?
- What happened in a coupon campaign's household funnel?
- What is the product or sub-commodity counterfactual for a given week?
- Is there a potential cannibalization warning?
- Under an explicitly assumed margin, what is scenario incremental margin?

## Model integration

Use `AsyncOpenAI` with the configured base URL and API key, and pass it to the
Agents SDK through `OpenAIChatCompletionsModel`. This avoids assuming that every
OpenRouter model implements the OpenAI Responses API identically.

Required `.env` settings:

```dotenv
OPENAI_API_KEY=
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_MODEL=deepseek/deepseek-v4-flash

ADMIN_DB_HOST=localhost
ADMIN_DB_PORT=5432
ADMIN_DB_NAME=dunnhumby
ADMIN_DB_USER=admin
ADMIN_DB_PASSWORD=

COPILOT_DB_HOST=host.docker.internal
COPILOT_DB_PORT=5432
COPILOT_DB_NAME=dunnhumby
COPILOT_DB_USER=copilot_readonly
# Supply the read-only database credential through the environment.

COPILOT_MAX_TURNS=8
CODE_TIMEOUT_SECONDS=30
CODE_MAX_OUTPUT_CHARS=20000
CODE_CONTAINER_NAME=promotion-copilot-runner
GRADIO_SERVER_NAME=127.0.0.1
GRADIO_SERVER_PORT=7860
```

Commit `.env.example`, never `.env`. Validate required configuration at startup
and show a useful error without printing secrets.

The chosen OpenRouter model must pass a startup smoke test proving it can call
both tools. If `deepseek/deepseek-v4-flash` is unavailable or unreliable, the
operator changes only `OPENAI_MODEL`.

## Tool 1 — `load_skill`

Contract:

```text
load_skill(name: str) -> {name, content}
```

Rules:

- Resolve names only from a startup-built allowlist.
- Reject absolute paths, `..`, symlinks escaping the skills directory, and
  unknown names.
- Return one complete Markdown skill with an output-size limit.
- The system prompt receives only skill names and descriptions, not every full
  document.
- Record loaded skill names in the turn trace.

Initial skills:

| Skill | Purpose |
|---|---|
| `data_dictionary` | Grain, important views, columns, keys, and joins |
| `counterfactual_analysis` | Product and sub-commodity model usage |
| `promotion_decisions` | Lifecycle, rankings, uncertainty, actions, cannibalization |
| `coupon_campaigns` | Targeting and redemption funnel interpretation |
| `margin_and_sql` | Safe SQL plus placeholder margin and ROI scenarios |

Each skill begins with machine-readable `name` and `description` metadata. A
catalog loader injects those two fields into the system prompt.

## Tool 2 — `execute_python`

Contract:

```text
execute_python(code: str) -> {
  status,
  stdout,
  stderr,
  artifacts,
  elapsed_seconds,
  truncated
}
```

The runtime image contains only the packages needed for analysis: Python,
`pandas`, `numpy`, `matplotlib`, and PostgreSQL support. It also exposes a small
helper package:

```python
from copilot_runtime import query, save_chart

df = query("SELECT ...", params={...}, max_rows=5000)
save_chart("result.png")
```

The helper is the preferred database path. It applies:

- read-only transactions;
- a SQL statement timeout;
- a row limit and result-size limit;
- one statement per call;
- rejection of mutation/DDL and unsafe multi-statements;
- parameter binding for user-provided values;
- an allowlist of reviewed `analytics.*` relations.

The PostgreSQL role is the final enforcement boundary: it gets `CONNECT`,
`USAGE` on `analytics`, and `SELECT` only on approved views. It gets no access
to `raw`, no object creation, and no write privileges.

### Reusable-container compromise

For demo latency, start one named container with the app and reuse it across
turns. Before each execution:

1. create a fresh per-call working directory;
2. execute as a non-root user;
3. apply timeout, memory, CPU/PID, and output limits;
4. expose only the per-call directory as writable;
5. delete the per-call directory after collecting declared artifacts.

Restart the container when the Gradio app starts and stops. This is faster than
container-per-call, but weaker isolation because process/container state can
survive between calls. It is acceptable only for this local, single-user demo.
Do not describe it as secure execution for untrusted public users.

Do not permit package installation, Docker socket access, or host filesystem
mounts. The local container uses Docker networking to reach PostgreSQL, so this
disposable MVP does not claim production-grade network egress isolation.

## Approved analytical data

The copilot should prefer these reviewed contracts:

| Relation | Intended use |
|---|---|
| `analytics.model_media_episode_scorecards` | Ranked media episode questions |
| `analytics.model_product_week_counterfactuals` | Product-week predictions |
| `analytics.model_subcommodity_counterfactuals` | Sub-commodity-only predictions |
| `analytics.model_coupon_campaign_funnel` | Descriptive coupon campaign funnel |
| `analytics.model_coupon_redemption_events` | Redemption attribution diagnostics |
| `analytics.model_cannibalization_episode_diagnostics` | Potential offsets |
| `analytics.copilot_subcommodity_margins` | Explicit scenario margin assumptions |

The product model answers product questions. The sub-commodity model answers
sub-commodity questions. The agent must not silently substitute one grain for
the other.

## Placeholder margin table

Create a small, reproducible SQL workflow that inserts one row per distinct
department/commodity/sub-commodity path from the reviewed product hierarchy.

Proposed schema:

```sql
analytics.copilot_subcommodity_margins (
    department text,
    commodity_desc text,
    sub_commodity_desc text,
    margin_pct numeric(6,5) not null default 0.10,
    assumption_status text not null,
    source text not null,
    source_url text,
    notes text,
    updated_at timestamptz not null,
    primary key (department, commodity_desc, sub_commodity_desc)
)
```

Initial rows use:

- `margin_pct = 0.10`;
- `assumption_status = 'PLACEHOLDER_NOT_ACTUAL_COGS'`;
- `source = 'HACKATHON_DEFAULT'`;
- `source_url = NULL`.

Scenario outputs must include the percentage, status, and source. The table does
not make existing profit or ROI fields valid, and it must not overwrite the
reviewed scorecard economics columns. Later research updates this separate
assumption table through a reviewed import file.

## System prompt requirements

The prompt should be short and enforce these rules:

1. Use skills for schema and interpretation before guessing.
2. Use code for numerical claims; never calculate important results mentally.
3. Query approved analytical views, not raw fact tables.
4. Never claim causality solely from forecasted counterfactuals.
5. State coverage, uncertainty, and unavailable data when relevant.
6. Label placeholder-margin results as scenarios, never measured profit.
7. Do not invent COGS, campaign cost, inventory, controls, or missing rows.
8. Keep returned tables small; summarize before displaying.
9. Explain which grain and time window were used.
10. If evidence is insufficient, say so and suggest a defensible next query.

The system prompt dynamically appends:

```text
Available skills:
- data_dictionary: ...
- counterfactual_analysis: ...
...
```

## Suggested repository layout

```text
COPILOT_PLAN.md
.env.example
copilot_app.py
docker/copilot-runner/Dockerfile
docker/copilot-runner/copilot_runtime.py
sql/copilot/01_contracts.sql
src/promo_intelligence/copilot.py
src/promo_intelligence/copilot_agent.py
src/promo_intelligence/code_runner.py
src/promo_intelligence/evaluate_copilot.py
skills/copilot/
  data_dictionary.md
  counterfactual_analysis.md
  promotion_decisions.md
  coupon_campaigns.md
  margin_and_sql.md
tests/copilot/
```

## Two-day implementation plan

### Milestone 1 — contracts and configuration

- Add dependencies: `openai-agents`, `openai`, `gradio`, `python-dotenv`.
- Add typed settings and `.env.example`.
- Create the margin-table and read-only-role SQL workflows.
- Write initial skills from the existing reviewed documentation.
- Add tests for configuration, skill traversal, and skill catalog generation.

**Gate:** margin rows cover every stable sub-commodity path and every row is
visibly marked as a placeholder.

### Milestone 2 — bounded analytical code mode

- Build the small runner image and long-lived container manager.
- Implement per-call reset, limits, result truncation, and artifact collection.
- Add the read-only `query()` and `save_chart()` helpers.
- Test allowed SELECTs, forbidden writes, timeouts, oversized results, cleanup,
  and access denial to raw tables.

**Gate:** a model-generated mistake cannot update PostgreSQL or return millions
of rows, and a failed call leaves the next call usable.

### Milestone 3 — agent and OpenRouter

- Configure `AsyncOpenAI` and `OpenAIChatCompletionsModel` from `.env`.
- Implement the two function tools and one system prompt.
- Limit tool rounds and preserve only current Gradio-session history.
- Add clear handling for provider, tool-call, SQL, and timeout failures.
- Run a real tool-calling smoke test using the configured model.

**Gate:** the agent loads an appropriate skill, queries a reviewed view, and
answers with the correct caveats.

### Milestone 4 — minimal Gradio demo and evaluation

- Add chat, reset, error display, and optional image artifact rendering.
- Create six fixed evaluation questions covering the required business outcomes.
- Verify product vs sub-commodity routing, coupon/media separation, placeholder
  margin disclosure, and refusal to make unsupported causal/profit claims.
- Document one-command startup and a five-question demo script.

**Gate:** all fixed questions produce numerically grounded, concise answers and
the demo can be restarted from a clean state.

## MVP acceptance checks

- Model/base URL/key are configurable; default model is documented.
- The real API key and DB password never appear in Git, prompts, or tool output.
- Both tools work through the Agents SDK with the configured OpenRouter model.
- Skills cannot read arbitrary filesystem paths.
- SQL writes and raw-schema access fail even if Python requests them.
- Code execution terminates on timeout and truncates excessive output.
- Counterfactual values come from reviewed views and preserve their grain.
- Every assumed-margin answer says it is a 10% placeholder scenario.
- The agent uses “forecasted counterfactual” unless causal identification is
  separately established.
- Gradio runs locally and supports reset without restarting PostgreSQL.

## Explicitly out of scope

- Public deployment, authentication, tenants, or concurrent users.
- Multiple agents, RAG/vector databases, embeddings, or long-term memory.
- Autonomous web search or automatic margin research.
- Arbitrary package installation or general-purpose shell access.
- Retraining models during chat.
- Automated budget allocation or claims of proven causal impact.
- Production-grade sandboxing, queues, observability, or cloud deployment.

## Main risks and responses

| Risk | MVP response |
|---|---|
| OpenRouter model mishandles tools | Startup smoke test; change `OPENAI_MODEL` |
| Reused container retains state | Fresh workdir per call; restart with app |
| Generated Python is destructive | Read-only DB role plus SQL/runtime limits |
| Agent invents business meaning | Load skills and enforce language rules |
| Placeholder margin looks factual | Separate table and mandatory status/source |
| Large query exhausts memory | PostgreSQL aggregation, row/output/time limits |
| Scope expands beyond two days | Keep one agent, two tools, five skills, six evals |

## Recommended build order

```text
margin/DB contracts
→ skills
→ Docker executor
→ Agents SDK + OpenRouter smoke test
→ Gradio
→ fixed-question evaluation
```

Do not start with Gradio. The demo is ready when the agent produces correct,
traceable analytical answers through the two tools; the chat screen is only a
thin wrapper around that behavior.
