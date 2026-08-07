import importlib.util
from pathlib import Path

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


def test_runner_allows_reviewed_campaign_views() -> None:
    runtime = Path("docker/copilot-runner/copilot_runtime.py").read_text(
        encoding="utf-8"
    )
    assert '"copilot_campaign_performance"' in runtime
    assert '"copilot_potential_cannibalization"' in runtime


def test_runner_allows_bounded_select_star_and_count_star() -> None:
    path = Path("docker/copilot-runner/copilot_runtime.py")
    spec = importlib.util.spec_from_file_location("copilot_runtime_test", path)
    assert spec and spec.loader
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)

    runtime._validate_sql(
        "SELECT * FROM analytics.copilot_data_overview"
    )
    runtime._validate_sql(
        "SELECT performance.* FROM analytics.copilot_campaign_performance "
        "AS performance WHERE media_episode_id = '930118:MEDIA_OBS:68'"
    )
    runtime._validate_sql(
        "SELECT count(*) AS rows FROM analytics.copilot_product_week_sales"
    )
