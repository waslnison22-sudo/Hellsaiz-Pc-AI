"""Window-goal parsing and the agent's window trajectory."""

from __future__ import annotations

from hellsaiz_pc_ai.app.agent_tasks import (
    extract_window_target,
    plan_window_task,
)


def test_extracts_title_after_switch_phrase():
    assert extract_window_target("переключись на Блокнот") == "Блокнот"
    assert extract_window_target("переключись на окно Яндекс Музыка") == "Яндекс Музыка"


def test_extracts_title_for_minimize_and_focus():
    assert extract_window_target("сверни окно Проводник") == "Проводник"
    assert extract_window_target("фокус на Telegram") == "Telegram"


def test_plain_goal_has_no_window_target():
    assert extract_window_target("что на экране и что делать дальше?") == ""
    assert extract_window_target("") == ""


def test_window_plan_runs_find_and_focus_steps():
    calls: list[str] = []

    run = plan_window_task(
        "Блокнот",
        find=lambda: calls.append("find") or "найдено: Блокнот",
        focus=lambda: calls.append("focus") or "активировано",
    )
    run.run()

    assert calls == ["find", "focus"]
    assert not run.failed
    assert "Блокнот" in run.goal
    assert "активировано" in run.steps[1].detail
