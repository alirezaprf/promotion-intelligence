"""Session-history and execution-audit helpers for the Gradio copilot UI."""

from __future__ import annotations

import html
import re
from typing import Any

SESSION_MESSAGE_LIMIT = 20
_DETAILS = re.compile(r"<details>.*?</details>", flags=re.DOTALL)


def clean_message(content: str) -> str:
    """Remove execution details before sending an answer back as model context."""
    return _DETAILS.sub("", content).strip()


def normalize_history(
    history: list[Any] | None, *, limit: int = SESSION_MESSAGE_LIMIT
) -> list[dict[str, str]]:
    """Return valid, bounded user/assistant messages from Gradio or session state."""
    messages: list[dict[str, str]] = []
    for item in history or []:
        if not isinstance(item, dict) or item.get("role") not in {
            "user",
            "assistant",
        }:
            continue
        content = item.get("content")
        if not isinstance(content, str):
            continue
        content = clean_message(content)
        if content:
            messages.append({"role": item["role"], "content": content})
    return messages[-limit:]


def append_exchange(
    history: list[Any] | None, message: str, answer: str
) -> list[dict[str, str]]:
    """Append one complete exchange and retain the most recent session context."""
    updated = normalize_history(history)
    updated.extend(
        [
            {"role": "user", "content": message.strip()},
            {"role": "assistant", "content": clean_message(answer)},
        ]
    )
    return updated[-SESSION_MESSAGE_LIMIT:]


def execution_audit_html(
    *,
    model: str,
    trace: list[dict[str, str]],
    prior_messages: int,
    running: bool,
) -> str:
    """Render an escaped execution trail for the current assistant turn."""
    status_label = "در حال اجرا" if running else "تکمیل‌شده"
    status_class = "audit-running" if running else "audit-complete"
    turns = prior_messages // 2
    skills = [item["detail"] for item in trace if item.get("tool") == "load_skill"]
    tool_calls = [item for item in trace if item.get("tool") != "load_skill"]

    if not trace:
        steps = (
            '<div class="audit-empty">پس از ارسال پرسش، مهارت‌ها و ابزارهای استفاده‌شده '
            "اینجا نمایش داده می‌شوند.</div>"
        )
    else:
        rendered_steps: list[str] = []
        for index, item in enumerate(trace, start=1):
            tool = item.get("tool", "unknown")
            if tool == "load_skill":
                detail = html.escape(item.get("detail", ""))
                rendered_steps.append(
                    f'<div class="audit-step"><span class="step-index">{index:02d}</span>'
                    f"<div><strong>بارگذاری مهارت</strong><code>{detail}</code></div></div>"
                )
                continue

            detail = html.escape(item.get("detail", ""))
            result_status = html.escape(item.get("status", "working"))
            rendered_steps.append(
                f'<div class="audit-step"><span class="step-index">{index:02d}</span>'
                "<div><strong>اجرای Python / SQL</strong>"
                f'<span class="tool-status">{result_status}</span>'
                f"<details><summary>نمایش دستور اجراشده</summary><pre>{detail}</pre></details>"
                "</div></div>"
            )
        steps = "".join(rendered_steps)

    skills_value = (
        "، ".join(html.escape(skill) for skill in skills) or "هنوز انتخاب نشده"
    )
    return f"""
    <section class="execution-audit" dir="rtl">
      <div class="audit-title-row">
        <div><div class="audit-kicker">EXECUTION TRACE</div><h3>ردپای اجرای این پاسخ</h3></div>
        <span class="audit-state {status_class}">{status_label}</span>
      </div>
      <div class="audit-meta">
        <div><span>مدل</span><code dir="ltr">{html.escape(model)}</code></div>
        <div><span>حافظه جلسه</span><strong>{turns} گفت‌وگو در این جلسه</strong></div>
        <div><span>مهارت‌ها</span><strong>{skills_value}</strong></div>
        <div><span>فراخوانی ابزار</span><strong>{len(tool_calls)}</strong></div>
      </div>
      <div class="audit-steps">{steps}</div>
    </section>
    """
