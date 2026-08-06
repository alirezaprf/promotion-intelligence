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
    title="Retail Data Copilot 📊",
    description=(
        "Ask simple questions about observed sales, products, stores, categories, "
        "recorded media activity, coupon funnels, and customer segments."
    ),
    examples=[
        "Give me a simple overview of the dataset.",
        "Which 5 products had the highest observed sales in weeks 10 to 20?",
        "Compare observed sales before, during, and after episode 930118:MEDIA_OBS:68.",
        "Find a coupon campaign with redemptions and explain its funnel.",
        "Compare observed sales across income segments in weeks 10 to 20.",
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
