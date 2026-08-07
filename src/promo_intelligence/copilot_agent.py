"""One OpenAI Agents SDK agent with exactly two local tools."""

from __future__ import annotations

import asyncio
import html
import json
import re
import sys
import time
from collections.abc import AsyncIterator
from typing import Any, Literal

from agents import (
    Agent,
    ModelSettings,
    OpenAIChatCompletionsModel,
    RawResponsesStreamEvent,
    RunItemStreamEvent,
    Runner,
    function_tool,
    set_tracing_disabled,
)
from openai import AsyncOpenAI
from openai.types.responses.response_text_delta_event import ResponseTextDeltaEvent

from promo_intelligence.code_runner import execute_python
from promo_intelligence.copilot import Settings, load_skill, system_prompt


class Copilot:
    """Local single-user copilot; concurrency is intentionally one."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.trace: list[dict[str, str]] = []
        self.loaded_skills: set[str] = set()
        self.client = AsyncOpenAI(
            api_key=self.settings.api_key,
            base_url=self.settings.base_url,
            timeout=30.0,
            max_retries=1,
        )

        @function_tool(name_override="load_skill")
        def load_skill_tool(name: str) -> str:
            """Load an allowlisted guidance document by its catalog name."""
            if name not in self.loaded_skills and len(self.loaded_skills) >= 2:
                return json.dumps(
                    {
                        "error": "Two-skill limit reached",
                        "instruction": (
                            "Use the already loaded domain skill and sql_guidance; "
                            "do not load another skill."
                        ),
                    }
                )
            result = load_skill(name)
            if name not in self.loaded_skills:
                self.loaded_skills.add(name)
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
            name="Retail Data Copilot",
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
        self.loaded_skills = set()
        try:
            result = await Runner.run(
                self.agent,
                self._conversation(message, history or []),
                max_turns=self.settings.max_turns,
            )
            return str(result.final_output) + self._details()
        except Exception as exc:  # noqa: BLE001 - provider/tool boundary
            error = str(exc)
            for secret in (self.settings.api_key, self.settings.db_password):
                error = error.replace(secret, "[REDACTED]")
            return f"Copilot error: {error}" + self._details()

    async def stream(
        self, message: str, history: list[Any] | None = None
    ) -> AsyncIterator[tuple[Literal["delta", "tool", "done", "error"], str]]:
        """Stream model text and signal tool calls to the UI."""
        if not message.strip():
            yield "done", "Please enter a question."
            return
        self.trace = []
        try:
            result = Runner.run_streamed(
                self.agent,
                self._conversation(message, history or []),
                max_turns=self.settings.max_turns,
            )
            has_answer_delta = False
            async for event in result.stream_events():
                if isinstance(event, RawResponsesStreamEvent) and isinstance(
                    event.data, ResponseTextDeltaEvent
                ):
                    has_answer_delta = True
                    yield "delta", event.data.delta
                elif isinstance(event, RunItemStreamEvent) and event.name == "tool_called":
                    has_answer_delta = False
                    yield "tool", ""
            if not has_answer_delta and result.final_output is not None:
                yield "delta", str(result.final_output)
            yield "done", self._details()
        except Exception as exc:  # noqa: BLE001 - streaming provider/tool boundary
            error = str(exc)
            for secret in (self.settings.api_key, self.settings.db_password):
                error = error.replace(secret, "[REDACTED]")
            yield "error", f"Copilot error: {error}" + self._details()


async def activity_stream(
    copilot: Copilot, message: str, history: list[Any] | None = None
) -> AsyncIterator[str]:
    """Yield activity updates, then progressively assembled model text."""
    started = time.perf_counter()

    queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()

    async def pump() -> None:
        try:
            async for update in copilot.stream(message, history):
                await queue.put(update)
        finally:
            await queue.put(None)

    copilot.trace = []
    task = asyncio.create_task(pump())
    answer = ""
    tool_running = False

    def activity() -> str:
        elapsed = int(time.perf_counter() - started)
        if tool_running and not copilot.trace:
            label = "🛠️ Loading guidance or running analysis"
        elif not copilot.trace:
            label = "🧠 Thinking and choosing the right guidance"
        elif copilot.trace[-1]["tool"] == "load_skill":
            label = f"📚 Loaded skill: {copilot.trace[-1]['detail']}"
        else:
            status = copilot.trace[-1].get("status", "working")
            label = f"📊 Analysis step finished ({status}); composing answer"
        return f"{label} · {elapsed}s\n\n_Please wait…_"

    try:
        yield activity()
        while True:
            try:
                update = await asyncio.wait_for(queue.get(), timeout=1)
            except TimeoutError:
                yield activity()
                continue
            if update is None:
                break
            kind, text = update
            if kind == "tool":
                answer = ""
                tool_running = True
                elapsed = int(time.perf_counter() - started)
                yield (
                    "🛠️ Loading guidance or running analysis "
                    f"· {elapsed}s\n\n_Please wait…_"
                )
            elif kind == "delta":
                tool_running = False
                answer += text
                yield answer
            elif kind == "error":
                answer = text
                yield answer
            else:
                answer += text
                yield answer
        await task
    finally:
        if not task.done():
            task.cancel()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    async def smoke() -> None:
        copilot = Copilot()
        try:
            answer = await copilot.ask(
                "Load the data dictionary, then use Python/SQL to summarize the "
                "dataset coverage in a simple Markdown table."
            )
            print(answer)
            print(json.dumps({"tools": [item["tool"] for item in copilot.trace]}))
        finally:
            await copilot.client.close()

    asyncio.run(smoke())


if __name__ == "__main__":
    main()
