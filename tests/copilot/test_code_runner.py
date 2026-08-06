from promo_intelligence.code_runner import _trim


def test_runner_redacts_secrets_before_truncating() -> None:
    output, truncated = _trim("value=secret-123 and more", 20, ("secret-123",))
    assert "secret-123" not in output
    assert "[REDACTED]" in output
    assert truncated
