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
        trace = []

        async def ask(self, message, history):
            await asyncio.sleep(0.01)
            return "done"

    async def collect():
        return [item async for item in activity_stream(FakeCopilot(), "hello", [])]

    updates = asyncio.run(collect())
    assert "Thinking" in updates[0]
    assert updates[-1] == "done"
