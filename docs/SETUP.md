# Running Promotion Intelligence

Start with the [synthetic replay](../README.md#run-the-example). The commands below are for a separate, full-size installation. Only the replay and tests use synthetic inputs in CI.

## Source files

The original extract matches [The Complete Journey from dunnhumby](https://www.dunnhumby.com/source-files/). Obtain your own copy under the publisher’s terms. The repository excludes the dataset, original spreadsheet, PDFs, local database volumes and model artifacts.

The [data guide](DATA_GUIDE.md) describes the eight CSVs from the hackathon. Put them in a local `data/` directory. The [importer](../demo/import_csv.py) checks the headers against [raw.sql](../demo/raw.sql) in any column order and streams rows using PostgreSQL COPY. It accepts UTF-8 CSVs, including a byte-order mark. Different distributions can have different layouts. Review any header mismatch before importing.

## Create a local database

Use an empty, dedicated PostgreSQL instance. The build scripts recreate analysis relations and the optional assistant setup creates or alters a role named `copilot_readonly`. Keep this separate from production data.

Use Python 3.12 and a virtual environment. The commands below use a POSIX shell and a local PostgreSQL account with database creation rights. Set the usual libpq environment variables for your installation. The Python builders also accept `DATABASE_URL`, which takes precedence. Leave it unset to use the same local database throughout.

```sh
python -m pip install -r requirements-test.txt
export PYTHONPATH=src
export PGHOST=localhost PGPORT=5432 PGDATABASE=dunnhumby PGUSER=admin
# Replace admin with your local PostgreSQL role and configure authentication.
createdb "$PGDATABASE"
python demo/import_csv.py data
python -m promo_intelligence.build_enriched_transactions
psql -X -v ON_ERROR_STOP=1 -f demo/sales_weekly.sql
python -m promo_intelligence.build_all_product_counterfactuals
psql -X -v ON_ERROR_STOP=1 -f sql/copilot/01_contracts.sql
```

Set `PGUSER` explicitly. Several historical builders default to `admin`. On PowerShell use `$env:PYTHONPATH = "src"` and `$env:PGDATABASE = "dunnhumby"`. The optional [Compose file](../docker-compose.yml) starts a PostgreSQL service on loopback with an empty volume on first run. It requires a local `PGPASSWORD`. Compose does not import the CSVs.

The SQL in the final step builds the reporting views without configuring an AI provider. A first check is `SELECT * FROM analytics.model_all_product_wma8_summary;`. These materialized views consume disk space. Start with a new database for a clean rebuild.

## Original scorecards and Streamlit

The dashboard home page also reads the earlier median-based scorecards and coupon funnel. After enrichment, build those dependencies before opening the dashboard.

```sh
python -m promo_intelligence.build_modeling_panel
python -m promo_intelligence.build_recovery_diagnostics
python -m promo_intelligence.pipeline --config configs/default.yaml
python -m pip install streamlit plotly
python -m streamlit run app.py
```

The dashboard reads `ADMIN_DB_HOST`, `ADMIN_DB_PORT`, `ADMIN_DB_NAME`, `ADMIN_DB_USER` and `ADMIN_DB_PASSWORD`. Match these to your local instance. A local `.env` can supply them. Use a reader account for the dashboard. See [the original build notes](https://github.com/alirezaprf/promotion-intelligence/blob/9e06f930f36711cbc251aa015cff35758e11507a/README.md) for the separate model-training experiments and [the final report](FINAL_MVP.md) for the original assumptions.

## Optional assistant

The [Gradio demo](COPILOT_DEMO.md) adds an OpenAI-compatible provider and a Docker code runner. Copy `.env.example` to `.env` locally and supply distinct database credentials for setup and analysis. If you have already built the forecasting views, continue from `setup_copilot_db`. The separate exploratory scripts in `ml/` use SQLAlchemy and an environment-provided `DATABASE_URL`.

Keep the assistant local. It executes generated Python and can send prompts and query results to a model provider. Use only inputs you are permitted to share. Review generated analysis and treat the runner as a development tool. The replay and Python tests require neither a provider account nor a running assistant.
