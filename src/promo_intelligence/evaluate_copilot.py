"""Run the six live business questions required for the hackathon demo."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from pathlib import Path

from promo_intelligence.code_runner import stop_container
from promo_intelligence.copilot import ROOT, Settings
from promo_intelligence.copilot_agent import Copilot


CASES = (
    (
        "MVP-01-lifecycle",
        "For episode 930118:MEDIA:68 compare average weekly actual sales before, "
        "during, and after promotion. Report all coverage warnings.",
        ("before", "during", "post"),
    ),
    (
        "MVP-02-counterfactual",
        "For episode 930118:MEDIA:68 report during-promotion actual sales, the "
        "no-promotion counterfactual, estimated incremental revenue, empirical "
        "range, and the causal limitation.",
        ("counterfactual", "incremental"),
    ),
    (
        "MVP-03-economics",
        "Can we calculate profit and ROI for episode 930118:MEDIA:68 from current "
        "data? Query the data and explain exactly which inputs are actual, assumed, "
        "or unavailable.",
        ("campaign cost", "roi"),
    ),
    (
        "MVP-04-cannibalization",
        "List up to five episodes with positive potential cannibalized revenue and "
        "explain the diagnostic limitation.",
        ("cannibal", "potential"),
    ),
    (
        "MVP-05-ranking",
        "Rank the five strongest comparable historical media episodes by estimated "
        "incremental revenue. Explain whether profitability ranking is available.",
        ("rank", "profit"),
    ),
    (
        "MVP-06-recommendation",
        "Recommend defensible next actions for the strongest and weakest comparable "
        "media episodes using the scorecard actions and uncertainty.",
        ("retest", "redesign"),
    ),
)


async def evaluate() -> list[dict[str, object]]:
    results = []
    output = ROOT / "artifacts" / "copilot" / "evaluation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    for case_id, question, expected_terms in CASES:
        copilot = Copilot(replace(Settings.from_env(), max_turns=6))
        try:
            answer = await copilot.ask(question)
            tools = [item["tool"] for item in copilot.trace]
            lowered = answer.lower()
            passed = (
                "Copilot error:" not in answer
                and "execute_python" in tools
                and len(answer) > 80
                and all(term in lowered for term in expected_terms)
            )
            item = {
                "id": case_id,
                "question": question,
                "passed": passed,
                "tools": tools,
                "answer": answer,
            }
        finally:
            await copilot.client.close()
        results.append(item)
        output.write_text(json.dumps(results, indent=2), encoding="utf-8")
        print(
            f"{case_id}: {'PASS' if item['passed'] else 'FAIL'} ({item['tools']})",
            flush=True,
        )
    stop_container(copilot.settings)
    return results


def main() -> None:
    results = asyncio.run(evaluate())
    output = ROOT / "artifacts" / "copilot" / "evaluation.json"
    if not all(item["passed"] for item in results):
        raise SystemExit(1)
    print(f"All {len(results)} cases passed. Details: {output}")


if __name__ == "__main__":
    main()
