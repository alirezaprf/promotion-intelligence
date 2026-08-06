"""Minimal local Gradio UI for the promotion intelligence copilot."""

from __future__ import annotations

import atexit

import gradio as gr

from promo_intelligence.code_runner import start_container, stop_container
from promo_intelligence.copilot import Settings
from promo_intelligence.copilot_agent import Copilot, activity_stream


settings = Settings.from_env()
start_container(settings, recreate=True)
atexit.register(stop_container, settings)
copilot = Copilot(settings)


async def chat(message, history):
    async for update in activity_stream(copilot, message, history):
        yield update


demo = gr.ChatInterface(
    fn=chat,
    title="Promotion Intelligence Copilot",
    description=(
        "Ask about promotion lifecycle, forecasted incremental revenue, coupon "
        "funnels, potential cannibalization, or assumed-margin scenarios."
    ),
    examples=[
        "Which 5 media episodes have the highest estimated incremental revenue?",
        "Compare sales before, during, and after episode 930118:MEDIA:68.",
        "Which episodes show potential cannibalization?",
        "Summarize the coupon campaign funnel.",
    ],
    concurrency_limit=1,
    save_history=False,
)


if __name__ == "__main__":
    demo.launch(
        server_name=settings.gradio_server_name,
        server_port=settings.gradio_server_port,
        share=False,
        show_error=True,
    )
