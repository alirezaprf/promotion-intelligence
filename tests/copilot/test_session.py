from promo_intelligence.copilot_session import (
    SESSION_MESSAGE_LIMIT,
    append_exchange,
    execution_audit_html,
    normalize_history,
)


def test_session_history_preserves_prior_turns_and_removes_execution_details() -> None:
    history = [
        {"role": "user", "content": "Which store led?"},
        {
            "role": "assistant",
            "content": "Store 12.<details><summary>Analysis details</summary>SQL</details>",
        },
    ]

    updated = append_exchange(history, "What about second place?", "Store 18.")

    assert updated == [
        {"role": "user", "content": "Which store led?"},
        {"role": "assistant", "content": "Store 12."},
        {"role": "user", "content": "What about second place?"},
        {"role": "assistant", "content": "Store 18."},
    ]


def test_session_history_is_bounded_and_ignores_invalid_content() -> None:
    history = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": str(index)}
        for index in range(SESSION_MESSAGE_LIMIT + 4)
    ]
    history.append({"role": "tool", "content": "ignore"})
    history.append({"role": "assistant", "content": {"path": "ignore"}})

    normalized = normalize_history(history)

    assert len(normalized) == SESSION_MESSAGE_LIMIT
    assert normalized[0]["content"] == "4"
    assert normalized[-1]["content"] == str(SESSION_MESSAGE_LIMIT + 3)


def test_execution_audit_escapes_model_skill_and_tool_details() -> None:
    audit = execution_audit_html(
        model="demo<script>",
        trace=[
            {"tool": "load_skill", "detail": "sales<analysis>"},
            {
                "tool": "execute_python",
                "detail": "print('<unsafe>')",
                "status": "ok",
            },
        ],
        prior_messages=4,
        running=False,
    )

    assert "demo&lt;script&gt;" in audit
    assert "sales&lt;analysis&gt;" in audit
    assert "print(&#x27;&lt;unsafe&gt;&#x27;)" in audit
    assert "2 گفت‌وگو در این جلسه" in audit
    assert "تکمیل‌شده" in audit
