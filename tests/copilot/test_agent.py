import asyncio

from promo_intelligence.copilot_agent import Copilot


def test_agent_exposes_only_two_tools() -> None:
    copilot = Copilot()
    assert [tool.name for tool in copilot.agent.tools] == [
        "load_skill",
        "execute_python",
    ]
    assert asyncio.run(copilot.ask(" ", [])) == "Please enter a question."
    asyncio.run(copilot.client.close())
