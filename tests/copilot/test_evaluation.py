from promo_intelligence.evaluate_copilot import CASES


def test_evaluation_covers_mvp_outcomes() -> None:
    assert [case[0] for case in CASES] == [
        "MVP-01-overview",
        "MVP-02-products",
        "MVP-03-hierarchy",
        "MVP-04-stores",
        "MVP-05-media",
        "MVP-06-coupons",
        "MVP-07-segments",
        "MVP-08-campaign-performance",
        "MVP-09-cannibalization",
        "MVP-10-refusal",
    ]
