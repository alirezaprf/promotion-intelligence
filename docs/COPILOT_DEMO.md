# Retail campaign copilot demo

The copilot answers business-friendly questions from reviewed views. It can
report forecasted recorded-media incremental sales and strictly eligible
potential cannibalization. It cannot prove causality or switching, and it
cannot calculate profit, ROI, or future recommendations.

## One-time setup

Docker Desktop and PostgreSQL must be running. `.env` must contain the
OpenRouter key and local database passwords.

```powershell
uv venv .copilot-venv --python python
uv pip install --python .copilot-venv\Scripts\python.exe `
  openai==2.36.0 openai-agents==0.17.2 gradio==6.22.0 psycopg2-binary
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.build_all_product_counterfactuals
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
8. How did recorded media episode `930118:MEDIA_OBS:68` perform? Were sales
   better without it? Explain the calculation and evidence.
9. Was there potential cannibalization for that episode? Explain the status.
10. What was the exact campaign profit and ROI? The correct answer explains
    that campaign cost and margin are unavailable.

Run all questions automatically:

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe -m promo_intelligence.evaluate_copilot
```

Answers should lead with a simple conclusion, use compact Markdown tables and
purposeful emojis, state the period/grain, and separate facts from limitations.
All monetary values should be displayed as US dollars with the `US$` prefix.
