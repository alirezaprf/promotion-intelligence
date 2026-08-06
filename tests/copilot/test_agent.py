import asyncio

from promo_intelligence.copilot_agent import Copilot, activity_stream


def test_agent_exposes_only_two_tools() -> None:
    copilot = Copilot()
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
