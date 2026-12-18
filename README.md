# Promotion Intelligence

[![PostgreSQL replay and Python tests](https://github.com/alirezaprf/promotion-intelligence/actions/workflows/checks.yml/badge.svg)](https://github.com/alirezaprf/promotion-intelligence/actions/workflows/checks.yml)
[Design notes](docs/DESIGN.md) · [Run with retail data](docs/SETUP.md) · [Hackathon findings](docs/FINAL_MVP.md)

**A promoted coffee sold $40 above forecast. The entire coffee category sold just $10 above forecast. Where did the other $30 go?**

![One synthetic week of sales against forecast. Promoted coffee plus 40 dollars, other coffee minus 30 dollars, category total plus 10 dollars.](docs/promotion-gap.svg)

I built this for a hackathon on **August 5–7, 2026**. The question behind the project was whether a promotion brought in new sales or shifted demand between products. I forecast the product and its category independently, then compare the two gaps.

In the example above, the second coffee fell $30 short of its forecast. That makes substitution worth investigating. The sales figures alone can’t tell us whether any particular customer switched.

## Run the example

With PostgreSQL 16 running and a local account that can create a database, run these commands from the repository root. The [replay](demo/replay.sql) uses synthetic data and runs entirely in PostgreSQL.

```sh
createdb promo_demo
psql -X -d promo_demo -f demo/replay.sql
```

The script creates eight source tables, loads the example, builds the reporting views, checks the results and rolls back. The empty database remains available for another run. [GitHub Actions](https://github.com/alirezaprf/promotion-intelligence/actions/workflows/checks.yml) runs the same script.

| Week 9 | Forecast | Actual | Difference |
| --- | ---: | ---: | ---: |
| Promoted coffee | $100 | $140 | +$40 |
| Other coffee | $100 | $70 | −$30 |
| Ground coffee | $200 | $210 | **+$10** |

A repeated display record tests whether the join accidentally doubles the sale. Two unusually high weeks after the promotion test whether the next forecast excludes the washout period. The script also checks what happens when a product has just one earlier sale, no history, or only zero sales.

## How it works

```mermaid
flowchart TD
    R["Purchases, products, households, coupons and media"] --> E["PostgreSQL enrichment and reconciliation"]
    E --> W["Product and store sales by week"]
    E --> C["Coupon targeting and redemption"]
    W --> P["Product forecast"]
    W --> G["Independent category forecast"]
    P --> D["Compare actual sales with both forecasts"]
    G --> D
    D --> S["Episode coverage and potential substitution"]
    S --> V["Reporting views"]
    C --> V
    V --> UI["Streamlit dashboard"]
    V --> A["Optional Gradio copilot"]
```

- **PostgreSQL** handles joins, period labels, rolling windows and reconciliation. The [enrichment checks](sql/enrichment/07_validate.sql) verify that transaction counts, quantities and revenue survive the joins.
- **Python** runs chronological model comparisons and produces scorecards. The [design notes](docs/DESIGN.md) explain why the hackathon scorecards and the all-product replay use different forecasts.
- **Streamlit** exposes product, store, campaign and customer views. An optional [copilot](docs/COPILOT_DEMO.md) uses a separate database role and a Docker runner for local analysis.

## What the hackathon run found

The [original data audit](docs/DATA_GUIDE.md) recorded **2,595,732 transaction lines** and **36,786,524 display and mailer records**. The [scorecard report](docs/FINAL_MVP.md) covered 693 promotion episodes in the selected product sample.

| Forecast coverage | Episodes | Interpretation |
| --- | ---: | --- |
| Complete | 241 | Every week had an estimate. Only 190 also met the store exposure rule for ranking. |
| Partial | 34 | Only weeks with a forecast could be compared. |
| Unavailable | 418 | The report leaves the estimate blank. |

These are archived results from the 13-week median model. The public replay uses a smaller, synthetic example and the later weighted forecast. Neither method establishes causation. The data also lacked the cost and margin information needed to calculate ROI.

## Development

For the Python tests, use Python 3.12 in a virtual environment.

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
```

The full project uses the eight-file layout of [dunnhumby’s The Complete Journey](https://www.dunnhumby.com/source-files/). The [setup guide](docs/SETUP.md) covers importing your own copy and running the optional interfaces.

## Project history

The [hackathon snapshot](https://github.com/alirezaprf/promotion-intelligence/tree/9e06f930f36711cbc251aa015cff35758e11507a) preserves the original 43 commits’ authorship and dates. The public history excludes source data, event handouts, local tooling instructions and embedded database credentials. The SQL replay, CSV importer, first-promotion fix, CI and this guide came later.

[MIT license](LICENSE) for the code. The source dataset is distributed separately by its publisher.
