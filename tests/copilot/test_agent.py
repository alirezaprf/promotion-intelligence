import asyncio

from promo_intelligence.copilot_agent import Copilot, activity_stream


def test_agent_exposes_only_two_tools() -> None:
    from promo_intelligence.copilot import Settings

    # Exercise the local tool contract without reading a developer's .env.
    copilot = Copilot(Settings(
        api_key="unused", base_url="https://example.invalid/v1", model="offline",
        db_host="localhost", db_port=5432, db_name="demo", db_user="reader",
        db_password="unused", max_turns=2, code_timeout_seconds=10,
        code_max_output_chars=1000, code_max_rows=20, container_name="unused",
        gradio_server_name="127.0.0.1", gradio_server_port=7860,
    ))
    assert [tool.name for tool in copilot.agent.tools] == [
        "load_skill",
        "execute_python",
    ]
    assert asyncio.run(copilot.ask(" ", [])) == "Please enter a question."
    asyncio.run(copilot.client.close())


def test_activity_stream_yields_progress_before_answer() -> None:
    class FakeCopilot:
        def __init__(self) -> None:
            self.trace = []

        async def stream(self, message, history):
            yield "tool", ""
            self.trace = [{"tool": "execute_python", "status": "ok"}]
            yield "delta", "hello"
            yield "delta", " world"
            yield "done", "<details>trace</details>"

    async def collect():
        return [item async for item in activity_stream(FakeCopilot(), "hello", [])]

    updates = asyncio.run(collect())
    assert "Thinking" in updates[0]
    assert "Loading guidance or running analysis" in updates[1]
    assert "hello" in updates
    assert updates[-1] == "hello world<details>trace</details>"


def test_activity_stream_replaces_partial_answer_on_error() -> None:
    class FakeCopilot:
        def __init__(self) -> None:
            self.trace = []

        async def stream(self, message, history):
            yield "delta", "partial"
            yield "error", "Copilot error: provider failed"

    async def collect():
        return [item async for item in activity_stream(FakeCopilot(), "hello", [])]

    updates = asyncio.run(collect())
    assert updates[-1] == "Copilot error: provider failed"
