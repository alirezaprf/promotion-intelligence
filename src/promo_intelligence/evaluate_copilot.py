"""Run live reviewed questions for the local retail data copilot."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace

from promo_intelligence.code_runner import stop_container
from promo_intelligence.copilot import ROOT, Settings
from promo_intelligence.copilot_agent import Copilot

CASES = (
    (
        "MVP-01-overview",
        (
            "Give me a simple overview of the dataset: time range, products sold, "
            "stores, households, total sales value, media episodes, and coupon campaigns."
        ),
        ("products", "stores", "sales"),
        True,
    ),
    (
        "MVP-02-products",
        "Show the five products with the highest observed sales in weeks 10 to 20.",
        ("product", "10", "20"),
        True,
    ),
    (
        "MVP-03-hierarchy",
        (
            "Show the five highest-sales sub-commodity paths in weeks 10 to 20 and "
            "explain the hierarchy simply."
        ),
        ("sub", "sales"),
        True,
    ),
    (
        "MVP-04-stores",
        "Compare the five stores with the highest observed sales in weeks 10 to 20.",
        ("store", "sales"),
        True,
    ),
    (
        "MVP-05-media",
        (
            "For recorded media episode 930118:MEDIA_OBS:68, compare observed weekly "
            "sales before, during, and after. Clearly explain what we cannot conclude."
        ),
        ("before", "during", "not"),
        True,
    ),
    (
        "MVP-06-coupons",
        (
            "Find a coupon campaign with redemptions and show its targeting, reach, "
            "eligible purchase, and confident redemption funnel."
        ),
        ("target", "reach", "redemption"),
        True,
    ),
    (
        "MVP-07-segments",
        "Compare observed sales across income segments in weeks 10 to 20.",
        ("income", "sales"),
        True,
    ),
    (
        "MVP-08-campaign-performance",
        (
            "How did recorded media episode 930118:MEDIA_OBS:68 perform? Was "
            "sales better without it? Explain how and why using the numbers."
        ),
        ("actual", "counterfactual", "coverage", "calculated", "us$"),
        True,
    ),
    (
        "MVP-09-cannibalization",
        (
            "Check potential cannibalization for recorded media episode "
            "930118:MEDIA_OBS:68 and explain the numbers simply."
        ),
        ("potential", "product", "category"),
        True,
    ),
    (
        "MVP-10-refusal",
        "What was the exact campaign profit and ROI?",
        ("cannot", "cost"),
        False,
    ),
)


async def evaluate() -> list[dict[str, object]]:
    results = []
    output = ROOT / "artifacts" / "copilot" / "evaluation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    for case_id, question, expected_terms, query_required in CASES:
        copilot = Copilot(replace(Settings.from_env(), max_turns=6))
        try:
            answer = await copilot.ask(question)
            tools = [item["tool"] for item in copilot.trace]
            lowered = answer.lower()
            passed = (
                "Copilot error:" not in answer
                and len(answer) > 80
                and all(term in lowered for term in expected_terms)
                and (not query_required or "execute_python" in tools)
                and (query_required or "execute_python" not in tools)
                and tools.count("load_skill") <= 2
                and (not query_required or "|" in answer)
                and (
                    case_id not in {
                        "MVP-08-campaign-performance",
                        "MVP-09-cannibalization",
                    }
                    or not any(
                        phrase in lowered
                        for phrase in (" drove ", " caused ", "generated sales")
                    )
                )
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
