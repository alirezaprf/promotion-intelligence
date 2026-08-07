"""RTL presentation UI for the retail promotion intelligence copilot."""

from __future__ import annotations

import atexit
import sys
from pathlib import Path

import gradio as gr

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from promo_intelligence.code_runner import start_container, stop_container
from promo_intelligence.copilot import Settings
from promo_intelligence.copilot_agent import Copilot, activity_stream
from promo_intelligence.copilot_session import (
    append_exchange,
    execution_audit_html,
    normalize_history,
)

INK = "#17233C"
MINT = "#12A97B"
PAPER = "#F4F7FB"
WHITE = "#FFFFFF"

CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=Vazirmatn:wght@400;500;600;700;800&display=swap');

:root {
  --ink: #17233C;
  --ink-soft: #263754;
  --mint: #12A97B;
  --mint-soft: #E4F7F1;
  --coral: #EC6B5E;
  --gold: #E9A923;
  --paper: #F4F7FB;
  --white: #FFFFFF;
  --line: #E2E7EF;
  --muted: #68758A;
}

html, body, .gradio-container {
  direction: rtl;
  font-family: "Vazirmatn", Tahoma, sans-serif !important;
  color: var(--ink);
}

body {
  background:
    radial-gradient(circle at 4% 6%, rgba(18, 169, 123, .10), transparent 25rem),
    radial-gradient(circle at 96% 96%, rgba(49, 72, 110, .08), transparent 28rem),
    var(--paper) !important;
}

.gradio-container {
  width: min(1460px, calc(100% - 36px)) !important;
  max-width: 1460px !important;
  margin: 0 auto !important;
  padding: 24px 0 32px !important;
  background: transparent !important;
}

footer { display: none !important; }

#brand-hero {
  position: relative;
  overflow: hidden;
  min-height: 205px;
  padding: 34px 40px;
  border: 1px solid rgba(255,255,255,.08);
  border-radius: 24px;
  background: var(--ink);
  box-shadow: 0 22px 55px rgba(23,35,60,.16);
  color: white;
}

#brand-hero::after {
  content: "";
  position: absolute;
  left: -58px;
  top: -126px;
  width: 340px;
  height: 340px;
  border: 52px solid rgba(18,169,123,.76);
  border-radius: 50%;
}

.hero-copy { position: relative; z-index: 2; max-width: 820px; }
.eyebrow, .ledger-label, .capability-tag, .scope-chip {
  font-family: "IBM Plex Mono", monospace;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: .055em;
  text-transform: uppercase;
}
.eyebrow { color: #7AE1C1; margin-bottom: 12px; }
.hero-title {
  margin: 0;
  max-width: 760px;
  color: white;
  font-size: clamp(32px, 4vw, 58px);
  font-weight: 800;
  line-height: 1.18;
  letter-spacing: -.035em;
}
.hero-subtitle {
  max-width: 760px;
  margin: 16px 0 0;
  color: #C8D1DF;
  font-size: 16px;
  line-height: 1.9;
}

#workspace {
  align-items: stretch;
  gap: 18px;
  margin-top: 18px;
}

#insight-rail {
  min-width: 270px;
  padding: 22px !important;
  border: 1px solid rgba(255,255,255,.08) !important;
  border-radius: 20px !important;
  background: var(--ink) !important;
  box-shadow: 0 15px 36px rgba(23,35,60,.11);
}

.rail-title { margin-bottom: 18px; color: white; font-size: 20px; font-weight: 700; }
.system-live {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 22px;
  padding: 7px 11px;
  border: 1px solid rgba(122,225,193,.25);
  border-radius: 999px;
  background: rgba(18,169,123,.13);
  color: #8CE5C9;
  font-size: 12px;
  font-weight: 600;
}
.live-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #79E0C0;
  box-shadow: 0 0 0 5px rgba(121,224,192,.10);
}
.ledger {
  margin: 0;
  border-top: 1px solid rgba(255,255,255,.12);
}
.ledger-row {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 12px;
  padding: 14px 0;
  border-bottom: 1px solid rgba(255,255,255,.12);
}
.ledger-label { color: #8F9DB2; }
.ledger-value { color: #F2F5F9; font-size: 13px; font-weight: 600; text-align: left; }
.rail-note {
  margin: 18px 0 0;
  color: #AEB9C9;
  font-size: 12px;
  line-height: 1.9;
}
.scope-chip {
  display: inline-block;
  margin-top: 12px;
  padding: 6px 9px;
  border-radius: 7px;
  background: rgba(236,107,94,.12);
  color: #FFACA3;
}

#execution-audit { margin-top: 18px; }
.execution-audit {
  padding-top: 18px;
  border-top: 1px solid rgba(255,255,255,.12);
}
.audit-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}
.audit-kicker {
  color: #7AE1C1;
  font-family: "IBM Plex Mono", monospace;
  font-size: 9px;
  font-weight: 600;
  letter-spacing: .07em;
}
.audit-title-row h3 { margin: 4px 0 0; color: white; font-size: 16px; }
.audit-state {
  flex: none;
  padding: 5px 8px;
  border-radius: 999px;
  font-size: 10px;
  font-weight: 700;
}
.audit-complete { background: rgba(18,169,123,.14); color: #83E3C6; }
.audit-running { background: rgba(233,169,35,.14); color: #FFD37A; }
.audit-meta {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.audit-meta > div {
  min-width: 0;
  padding: 9px;
  border: 1px solid rgba(255,255,255,.10);
  border-radius: 9px;
  background: rgba(255,255,255,.035);
}
.audit-meta span { display: block; color: #8F9DB2; font-size: 9px; }
.audit-meta strong, .audit-meta code {
  display: block;
  overflow-wrap: anywhere;
  margin-top: 4px;
  color: #F2F5F9;
  font-size: 11px;
  font-weight: 600;
}
.audit-meta code { text-align: left; font-family: "IBM Plex Mono", monospace; }
.audit-steps { margin-top: 12px; }
.audit-empty {
  padding: 12px;
  border: 1px dashed rgba(255,255,255,.14);
  border-radius: 9px;
  color: #9CA9BA;
  font-size: 11px;
  line-height: 1.75;
}
.audit-step {
  display: grid;
  grid-template-columns: 28px 1fr;
  gap: 9px;
  padding: 10px 0;
  border-bottom: 1px solid rgba(255,255,255,.10);
}
.step-index {
  color: #7AE1C1;
  font-family: "IBM Plex Mono", monospace;
  font-size: 10px;
}
.audit-step strong { display: block; color: #F2F5F9; font-size: 11px; }
.audit-step code { display: block; margin-top: 3px; color: #8CE5C9; font-size: 10px; }
.tool-status {
  display: inline-block;
  margin-top: 5px;
  padding: 2px 6px;
  border-radius: 5px;
  background: rgba(18,169,123,.13);
  color: #83E3C6;
  font: 600 9px "IBM Plex Mono", monospace;
}
.audit-step details { margin-top: 7px; color: #AEB9C9; font-size: 10px; }
.audit-step summary { cursor: pointer; }
.audit-step pre {
  direction: ltr;
  overflow: auto;
  max-height: 180px;
  margin: 7px 0 0;
  padding: 8px;
  border-radius: 7px;
  background: #0E182B;
  color: #DCE5F0;
  text-align: left;
  white-space: pre-wrap;
  font: 9px/1.6 "IBM Plex Mono", monospace;
}

#chat-panel {
  min-width: 0;
  overflow: hidden;
  padding: 18px !important;
  border: 1px solid var(--line) !important;
  border-radius: 20px !important;
  background: rgba(255,255,255,.92) !important;
  box-shadow: 0 15px 36px rgba(23,35,60,.055);
}
.chat-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 3px 4px 15px;
}
.chat-heading h2 { margin: 0; color: var(--ink); font-size: 22px; letter-spacing: -.025em; }
.chat-heading p { margin: 5px 0 0; color: var(--muted); font-size: 13px; }
.capability-tag {
  flex: none;
  padding: 7px 10px;
  border-radius: 999px;
  background: var(--mint-soft);
  color: #087B59;
}

#retail-chatbot {
  height: min(57vh, 610px) !important;
  min-height: 465px !important;
  border: 1px solid var(--line) !important;
  border-radius: 15px !important;
  background: #F8FAFD !important;
}

#retail-chatbot .bubble-wrap {
  background: #F8FAFD !important;
}

#retail-chatbot .placeholder-content,
#retail-chatbot .placeholder-content strong {
  color: var(--ink) !important;
}

#retail-chatbot .message,
#retail-chatbot .prose,
#retail-chatbot p,
#retail-chatbot li,
#retail-chatbot th,
#retail-chatbot td {
  direction: rtl;
  text-align: right;
  line-height: 1.9;
}

#retail-chatbot .message {
  max-width: min(84%, 820px);
  border-radius: 16px !important;
  box-shadow: none !important;
}

#retail-chatbot .message.user,
#retail-chatbot [data-testid="user"] .message {
  border: 0 !important;
  background: var(--ink) !important;
  color: white !important;
}

#retail-chatbot .message.bot,
#retail-chatbot [data-testid="bot"] .message {
  border: 1px solid var(--line) !important;
  background: white !important;
  color: var(--ink) !important;
}

#retail-chatbot .bot .message-content,
#retail-chatbot .bot .prose,
#retail-chatbot .bot :is(h1, h2, h3, h4, h5, h6, p, li, strong, em, blockquote, th, td),
#retail-chatbot [data-testid="bot"] .message-content,
#retail-chatbot [data-testid="bot"] :is(h1, h2, h3, h4, h5, h6, p, li, strong, em, blockquote, th, td) {
  color: var(--ink) !important;
}

#retail-chatbot .bot a,
#retail-chatbot [data-testid="bot"] a {
  color: #087B59 !important;
}

/* Gradio renders response actions outside the white message bubble. */
#retail-chatbot :is(.message-buttons-left, .message-buttons-right).bubble {
  overflow: hidden !important;
  border: 1px solid var(--line) !important;
  border-radius: 10px !important;
  background: white !important;
  box-shadow: 0 4px 12px rgba(23, 35, 60, 0.08) !important;
}

#retail-chatbot :is(.message-buttons-left, .message-buttons-right).bubble .icon-button-wrapper,
#retail-chatbot :is(.message-buttons-left, .message-buttons-right).bubble button.icon-button {
  border-color: var(--line) !important;
  background: white !important;
  color: var(--ink) !important;
}

#retail-chatbot :is(.message-buttons-left, .message-buttons-right).bubble button.icon-button:hover {
  background: var(--mint-soft) !important;
  color: #087B59 !important;
}

#retail-chatbot :is(.message-buttons-left, .message-buttons-right).bubble button.icon-button svg {
  color: inherit !important;
  stroke: currentColor !important;
}

#retail-chatbot pre,
#retail-chatbot code,
#retail-chatbot .code_wrap,
#retail-chatbot [dir="ltr"] {
  direction: ltr !important;
  text-align: left !important;
  font-family: "IBM Plex Mono", Consolas, monospace !important;
}

#retail-chatbot table { width: 100%; border-collapse: separate; border-spacing: 0; }
#retail-chatbot th { background: #EEF3F7; color: var(--ink); font-weight: 700; }
#retail-chatbot details {
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #F7F9FC;
  color: var(--muted);
}

#retail-input { margin-top: 12px; }
#retail-input textarea {
  min-height: 62px !important;
  direction: rtl !important;
  text-align: right !important;
  border-radius: 13px !important;
  font-family: "Vazirmatn", Tahoma, sans-serif !important;
  font-size: 15px !important;
  line-height: 1.7 !important;
}

#chat-panel button {
  min-height: 42px;
  border-radius: 11px !important;
  font-family: "Vazirmatn", Tahoma, sans-serif !important;
  font-weight: 700 !important;
}
#chat-panel button.primary {
  border-color: var(--mint) !important;
  background: var(--mint) !important;
  color: white !important;
}
#chat-panel button.primary:hover { background: #0D926A !important; }

#chat-panel .examples {
  margin-top: 12px;
  border: 0 !important;
  background: transparent !important;
}
#chat-panel .examples button {
  border: 1px solid var(--line) !important;
  background: white !important;
  color: var(--ink) !important;
  text-align: right !important;
  font-weight: 500 !important;
}
#chat-panel .examples button:hover {
  border-color: rgba(18,169,123,.45) !important;
  background: var(--mint-soft) !important;
}

*:focus-visible {
  outline: 3px solid rgba(18,169,123,.28) !important;
  outline-offset: 2px !important;
}

@media (max-width: 900px) {
  .gradio-container { width: min(100% - 22px, 760px) !important; padding-top: 12px !important; }
  #brand-hero { min-height: 190px; padding: 26px 24px; }
  #brand-hero::after { left: -175px; opacity: .55; }
  #workspace { flex-direction: column; }
  #chat-panel { order: 1; }
  #insight-rail { order: 2; min-width: 0; }
  #retail-chatbot { height: 58vh !important; min-height: 430px !important; }
}

@media (max-width: 520px) {
  .gradio-container { width: calc(100% - 14px) !important; }
  #brand-hero { border-radius: 18px; padding: 23px 20px; }
  .hero-title { font-size: 31px; }
  .hero-subtitle { font-size: 14px; line-height: 1.8; }
  #chat-panel, #insight-rail { padding: 12px !important; border-radius: 16px !important; }
  .chat-heading { display: block; }
  .capability-tag { display: inline-block; margin-top: 9px; }
  #retail-chatbot { min-height: 390px !important; }
  #retail-chatbot .message { max-width: 94%; }
}

@media (prefers-reduced-motion: no-preference) {
  #brand-hero { animation: enter .48s ease-out both; }
  @keyframes enter { from { opacity: 0; transform: translateY(8px); } }
}
"""

HEAD = """
<meta name="theme-color" content="#17233C">
<meta name="color-scheme" content="light">
"""

HERO = """
<section id="brand-hero" dir="rtl">
  <div class="hero-copy">
    <div class="eyebrow">RETAIL / SIGNAL · دستیار داده‌های فروش</div>
    <h1 class="hero-title">سؤال تجاری را بپرسید؛ پاسخ قابل بررسی بگیرید.</h1>
    <p class="hero-subtitle">فروش مشاهده‌شده، محصولات، فروشگاه‌ها، فعالیت رسانه‌ای، قیف کوپن و بخش‌های مشتری را با زبان ساده بررسی کنید.</p>
  </div>
</section>
"""

RAIL = """
<aside dir="rtl">
  <div class="rail-title">دفترچه شواهد</div>
  <div class="system-live"><span class="live-dot"></span> آماده تحلیل</div>
  <div class="ledger">
    <div class="ledger-row"><span class="ledger-label">دامنه</span><span class="ledger-value">داده توصیفی</span></div>
    <div class="ledger-row"><span class="ledger-label">پوشش</span><span class="ledger-value">هفته ۱ تا ۱۰۲</span></div>
    <div class="ledger-row"><span class="ledger-label">منبع</span><span class="ledger-value">نماهای تحلیلی</span></div>
    <div class="ledger-row"><span class="ledger-label">روش</span><span class="ledger-value">پرس‌وجوی قابل ممیزی</span></div>
  </div>
  <p class="rail-note">هر عدد مهم از داده پرس‌وجو می‌شود. اگر داده‌ای برای پاسخ وجود نداشته باشد، دستیار محدودیت را صریح اعلام می‌کند.</p>
  <span class="scope-chip">بدون ادعای علّی</span>
</aside>
"""

CHAT_HEADING = """
<header class="chat-heading" dir="rtl">
  <div><h2>گفت‌وگو با تحلیل‌گر</h2><p>برای پاسخ دقیق‌تر، بازه زمانی و سطح محصول یا فروشگاه را مشخص کنید.</p></div>
  <span class="capability-tag">پاسخ مبتنی بر داده</span>
</header>
"""

EXAMPLES = [
    "یک نمای کلی ساده از مجموعه‌داده به من بده.",
    "پنج محصول با بیشترین فروش مشاهده‌شده در هفته‌های ۱۰ تا ۲۰ کدام‌اند؟",
    "فروش مشاهده‌شده قبل، حین و بعد از رویداد رسانه‌ای 930118:MEDIA_OBS:68 را مقایسه کن.",
    "یک کمپین کوپن دارای بازخرید پیدا کن و قیف آن را توضیح بده.",
    "فروش مشاهده‌شده گروه‌های درآمدی را در هفته‌های ۱۰ تا ۲۰ مقایسه کن.",
]

EXAMPLE_LABELS = [
    "نمای کلی داده",
    "محصولات پرفروش",
    "اثر رسانه‌ای مشاهده‌شده",
    "قیف کمپین کوپن",
    "مقایسه گروه‌های درآمدی",
]


settings = Settings.from_env()
start_container(settings, recreate=True)
atexit.register(stop_container, settings)
copilot = Copilot(settings)


async def chat(message, history, session_history):
    """Stream one response with explicit session memory and a live audit trail."""
    prior_history = normalize_history(session_history or history)
    final_answer = ""
    async for update in activity_stream(copilot, message, prior_history):
        if "_Please wait…_" in update:
            update = (
                update.replace(
                    "🛠️ Loading guidance or running analysis",
                    "🛠️ در حال بارگذاری راهنما یا اجرای تحلیل",
                )
                .replace(
                    "🧠 Thinking and choosing the right guidance",
                    "🧠 در حال بررسی پرسش و انتخاب راهنمای مناسب",
                )
                .replace("📚 Loaded skill:", "📚 راهنمای بارگذاری‌شده:")
                .replace(
                    "📊 Analysis step finished (",
                    "📊 مرحله تحلیل تکمیل شد (",
                )
                .replace("; composing answer", "; در حال تنظیم پاسخ")
                .replace("_Please wait…_", "_لطفاً صبر کنید…_")
            )
        final_answer = update
        yield (
            update,
            execution_audit_html(
                model=settings.model,
                trace=copilot.trace,
                prior_messages=len(prior_history),
                running=True,
            ),
            prior_history,
        )

    updated_history = append_exchange(prior_history, message, final_answer)
    yield (
        final_answer,
        execution_audit_html(
            model=settings.model,
            trace=copilot.trace,
            prior_messages=len(updated_history),
            running=False,
        ),
        updated_history,
    )


theme = gr.themes.Base(
    primary_hue=gr.themes.colors.emerald,
    neutral_hue=gr.themes.colors.slate,
    font=[gr.themes.GoogleFont("Vazirmatn"), "Tahoma", "sans-serif"],
    font_mono=[gr.themes.GoogleFont("IBM Plex Mono"), "Consolas", "monospace"],
).set(
    body_background_fill=PAPER,
    body_text_color=INK,
    background_fill_primary=WHITE,
    background_fill_secondary="#F8FAFD",
    border_color_primary="#E2E7EF",
    color_accent=MINT,
    button_primary_background_fill=MINT,
    button_primary_background_fill_hover="#0D926A",
    button_primary_border_color=MINT,
    button_primary_text_color=WHITE,
    input_background_fill=WHITE,
    input_border_color="#DCE3EC",
    input_border_color_focus=MINT,
    input_radius="12px",
    block_radius="16px",
    block_shadow="none",
)

with gr.Blocks(
    title="دستیار هوشمند تحلیل فروش",
    fill_width=True,
) as demo:
    session_history = gr.State(value=[])
    gr.HTML(HERO, padding=False)
    with gr.Row(elem_id="workspace"):
        with gr.Column(scale=3, elem_id="insight-rail"):
            gr.HTML(RAIL, padding=False)
            audit = gr.HTML(
                execution_audit_html(
                    model=settings.model,
                    trace=[],
                    prior_messages=0,
                    running=False,
                ),
                elem_id="execution-audit",
                padding=False,
            )
        with gr.Column(scale=9, elem_id="chat-panel"):
            gr.HTML(CHAT_HEADING, padding=False)
            chatbot = gr.Chatbot(
                elem_id="retail-chatbot",
                label="گفت‌وگوی تحلیل فروش",
                show_label=False,
                rtl=True,
                layout="bubble",
                height=560,
                placeholder=(
                    "<div dir='rtl' style='text-align:center;padding:48px 18px'>"
                    "<strong>از کجا شروع کنیم؟</strong><br>"
                    "<span style='color:#68758A'>یکی از پرسش‌های پیشنهادی را انتخاب کنید یا سؤال خودتان را بنویسید.</span>"
                    "</div>"
                ),
                buttons=["copy"],
                feedback_options=None,
            )
            textbox = gr.Textbox(
                elem_id="retail-input",
                label="پرسش شما",
                show_label=False,
                placeholder="مثلاً: پرفروش‌ترین محصولات در هفته‌های ۱۰ تا ۲۰ کدام‌اند؟",
                lines=2,
                max_lines=5,
                rtl=True,
                text_align="right",
                autofocus=False,
                submit_btn="ارسال پرسش",
                stop_btn="توقف پاسخ",
            )
            gr.Examples(
                examples=EXAMPLES,
                example_labels=EXAMPLE_LABELS,
                inputs=textbox,
                label="پرسش‌های پیشنهادی",
                run_on_click=False,
                examples_per_page=5,
            )
            gr.ChatInterface(
                fn=chat,
                chatbot=chatbot,
                textbox=textbox,
                additional_inputs=[session_history],
                additional_outputs=[audit, session_history],
                concurrency_limit=1,
                show_progress="minimal",
                flagging_mode="never",
                save_history=False,
                fill_height=False,
            )


if __name__ == "__main__":
    demo.launch(
        server_name=settings.gradio_server_name,
        server_port=settings.gradio_server_port,
        share=False,
        show_error=True,
        theme=theme,
        css=CSS,
        head=HEAD,
    )
