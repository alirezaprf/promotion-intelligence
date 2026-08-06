"""One OpenAI Agents SDK agent with exactly two local tools."""

from __future__ import annotations

import asyncio
import html
import json
import re
import sys
import time
from collections.abc import AsyncIterator
from typing import Any

from agents import (
    Agent,
    ModelSettings,
    OpenAIChatCompletionsModel,
    Runner,
    function_tool,
    set_tracing_disabled,
)
from openai import AsyncOpenAI

from promo_intelligence.code_runner import execute_python
from promo_intelligence.copilot import Settings, load_skill, system_prompt


class Copilot:
    """Local single-user copilot; concurrency is intentionally one."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.trace: list[dict[str, str]] = []
        self.client = AsyncOpenAI(
            api_key=self.settings.api_key,
            base_url=self.settings.base_url,
            timeout=30.0,
            max_retries=1,
        )

        @function_tool(name_override="load_skill")
        def load_skill_tool(name: str) -> str:
            """Load an allowlisted guidance document by its catalog name."""
            result = load_skill(name)
            self.trace.append({"tool": "load_skill", "detail": name})
            return json.dumps(result)

        @function_tool(name_override="execute_python")
        def execute_python_tool(code: str) -> str:
            """Run Python. For SQL import copilot_runtime.query and print results."""
            result = execute_python(code, self.settings)
            self.trace.append(
                {
                    "tool": "execute_python",
                    "detail": code,
                    "status": result["status"],
                }
            )
            result["next_step"] = (
                "Answer the user now; do not repeat this query."
                if result["status"] == "ok" and result["stdout"].strip()
                else "Fix once using copilot_runtime.query and print the result."
            )
            return json.dumps(result)

        self.agent = Agent(
            name="Promotion Intelligence Copilot",
            instructions=system_prompt(),
            model=OpenAIChatCompletionsModel(
                model=self.settings.model, openai_client=self.client
            ),
            model_settings=ModelSettings(temperature=0, parallel_tool_calls=False),
            tools=[load_skill_tool, execute_python_tool],
        )
        set_tracing_disabled(True)

    def _conversation(self, message: str, history: list[Any]) -> list[dict[str, str]]:
        conversation: list[dict[str, str]] = []
        for item in history[-10:]:
            if not isinstance(item, dict) or item.get("role") not in {
                "user",
                "assistant",
            }:
                continue
            content = item.get("content")
            if isinstance(content, str):
                content = re.sub(
                    r"<details>.*?</details>", "", content, flags=re.DOTALL
                ).strip()
                if content:
                    conversation.append({"role": item["role"], "content": content})
        conversation.append({"role": "user", "content": message})
        return conversation

    def _details(self) -> str:
        if not self.trace:
            return ""
        lines = []
        for item in self.trace:
            if item["tool"] == "load_skill":
                lines.append(f"Loaded skill: `{html.escape(item['detail'])}`")
            else:
                code = html.escape(item["detail"])
                lines.append(
                    f"Python/SQL ({item['status']}):<pre><code>{code}</code></pre>"
                )
        return "\n\n<details><summary>Analysis details</summary>\n\n" + (
            "\n\n".join(lines)
        ) + "\n\n</details>"

    async def ask(self, message: str, history: list[Any] | None = None) -> str:
        if not message.strip():
            return "Please enter a question."
        self.trace = []
        try:
            result = await Runner.run(
                self.agent,
                self._conversation(message, history or []),
                max_turns=self.settings.max_turns,
            )
            return str(result.final_output) + self._details()
        except Exception as exc:
            error = str(exc)
            for secret in (self.settings.api_key, self.settings.db_password):
                error = error.replace(secret, "[REDACTED]")
            return f"Copilot error: {error}" + self._details()


async def activity_stream(
    copilot: Copilot, message: str, history: list[Any] | None = None
) -> AsyncIterator[str]:
    """Yield lightweight activity updates, then the completed answer."""
    started = time.perf_counter()
    task = asyncio.create_task(copilot.ask(message, history))
    try:
        while not task.done():
            elapsed = int(time.perf_counter() - started)
            if not copilot.trace:
                activity = "🧠 Thinking and choosing the right guidance"
            elif copilot.trace[-1]["tool"] == "load_skill":
                activity = f"📚 Loaded skill: {copilot.trace[-1]['detail']}"
            else:
                status = copilot.trace[-1].get("status", "working")
                activity = f"📊 Analysis step finished ({status}); composing answer"
            yield f"{activity} · {elapsed}s\n\n_Please wait…_"
            await asyncio.sleep(1)
        yield await task
    finally:
        if not task.done():
            task.cancel()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    async def smoke() -> None:
        copilot = Copilot()
        try:
            answer = await copilot.ask(
                "Load the data dictionary, then use Python/SQL to count the media "
                "episode scorecards. Reply with the count and the causal caveat."
            )
            print(answer)
            print(json.dumps({"tools": [item["tool"] for item in copilot.trace]}))
        finally:
            await copilot.client.close()

    asyncio.run(smoke())


if __name__ == "__main__":
    main()
