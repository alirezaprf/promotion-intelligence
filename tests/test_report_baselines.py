from promo_intelligence.report_baselines import format_number


def test_format_number_handles_missing_values() -> None:
    assert format_number(None) == "n/a"
    assert format_number("0.123456") == "0.1235"
