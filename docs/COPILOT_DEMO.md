# Descriptive retail copilot demo

The copilot answers business-friendly questions from reviewed descriptive
views. It does not use sales predictions or estimate incremental sales,
causality, cannibalization, profit, ROI, or future campaign recommendations.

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

## Run

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe copilot_app.py
```

Open <http://127.0.0.1:7860>.

## Demo questions

1. Give me a simple overview of the dataset.
2. Which five products had the highest observed sales in weeks 10–20?
3. Which five sub-commodity paths had the highest observed sales?
4. Compare the top five stores in weeks 10–20.
5. Compare observed sales before, during, and after recorded media episode
   `930118:MEDIA_OBS:68`.
6. Find a coupon campaign with redemptions and explain its funnel.
7. Compare observed sales across income segments.
8. Which promotion caused the most incremental sales and cannibalization?
   The correct answer is a clear refusal plus the closest descriptive option.

Run all questions automatically:

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.evaluate_copilot
```

Answers should lead with a simple conclusion, use compact Markdown tables and
purposeful emojis, state the period/grain, and separate facts from limitations.
