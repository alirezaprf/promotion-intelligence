# Copilot demo

## One-time setup

Docker Desktop and PostgreSQL must be running. `.env` must contain the
OpenRouter key and local database passwords.

```powershell
uv venv .copilot-venv --python python
uv pip install --python .copilot-venv\Scripts\python.exe `
  openai==2.36.0 openai-agents==0.17.2 gradio==6.22.0 psycopg2-binary
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.setup_copilot_db
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.code_runner build
```

No manual `docker pull` or `docker run` is required.

## Run

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe copilot_app.py
```

Open <http://127.0.0.1:7860>.

## Six-question demo

1. Compare sales before, during, and after episode `930118:MEDIA:68`.
2. Show its actual sales, no-promotion baseline, incremental revenue, and range.
3. Can we calculate its profit and ROI with the current data?
4. Which episodes show potential cannibalization?
5. Rank the strongest historical promotions. Can we rank profitability?
6. What should we retest or redesign next?

Expected limitations:

- counterfactual lift is estimated, not automatically causal;
- margin is a visible 10% placeholder until replaced;
- campaign cost is absent, so measured profit and ROI remain unavailable;
- cannibalization is a potential residual offset, not proven substitution;
- recommendations are controlled tests, not automated budget decisions.

Run all six questions automatically:

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.evaluate_copilot
```
