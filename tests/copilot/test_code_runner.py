import pytest

from promo_intelligence.code_runner import _trim, _validate_code


def test_runner_redacts_secrets_before_truncating() -> None:
    output, truncated = _trim("value=secret-123 and more", 20, ("secret-123",))
    assert "secret-123" not in output
    assert "[REDACTED]" in output
    assert truncated


def test_runner_requires_database_helper() -> None:
    with pytest.raises(ValueError, match="copilot_runtime.query"):
        _validate_code("import psycopg2")
    _validate_code("from copilot_runtime import query\nprint(query('SELECT 1'))")
