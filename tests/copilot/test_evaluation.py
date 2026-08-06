from promo_intelligence.evaluate_copilot import CASES


def test_evaluation_covers_six_mvp_outcomes() -> None:
    assert [case[0] for case in CASES] == [
        "MVP-01-lifecycle",
        "MVP-02-counterfactual",
        "MVP-03-economics",
        "MVP-04-cannibalization",
        "MVP-05-ranking",
        "MVP-06-recommendation",
    ]
