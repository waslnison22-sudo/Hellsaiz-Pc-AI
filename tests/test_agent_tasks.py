"""Agent contracts: step statuses, failed steps, rendering, planning."""

from __future__ import annotations

from hellsaiz_pc_ai.app.agent_tasks import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_PENDING,
    TaskRun,
    TaskStep,
    plan_screen_task,
    plan_window_task,
)


def test_step_without_action_completes():
    step = TaskStep("Просто шаг")
    assert step.status == STATUS_PENDING
    step.run()
    assert step.status == STATUS_DONE


def test_failed_step_records_error_and_does_not_raise():
    def boom() -> str:
        raise RuntimeError("нет доступа")

    step = TaskStep("Сломанный шаг", boom)
    detail = step.run()

    assert step.status == STATUS_FAILED
    assert "RuntimeError" in detail and "нет доступа" in detail


def test_run_executes_all_steps_in_order():
    order: list[str] = []
    run = TaskRun(goal="порядок")
    run.add("первый", lambda: order.append("1") or "ок")
    run.add("второй", lambda: order.append("2") or "ок")

    run.run()

    assert order == ["1", "2"]
    assert not run.failed


def test_run_continues_after_a_failed_step():
    run = TaskRun(goal="продолжить")
    run.add("упадёт", lambda: (_ for _ in ()).throw(ValueError("x")))
    run.add("выполнится", lambda: "да")

    run.run()

    assert run.failed
    assert run.steps[1].status == STATUS_DONE


def test_notify_is_called_for_each_transition():
    updates: list[str] = []
    run = TaskRun(goal="уведомления")
    run.add("шаг", lambda: "ок")
    run.on_update = lambda r: updates.append(r.steps[0].status)

    run.run()

    assert "выполняется" in updates
    assert updates[-1] == STATUS_DONE


def test_render_marks_steps_and_truncates_details():
    run = TaskRun(goal="экран")
    run.add("длинный", lambda: "a" * 500)
    run.run()

    text = run.render(max_detail=40)

    assert "Задача: экран" in text
    assert "1. длинный — готово" in text
    assert "…" in text


def test_screen_plan_has_three_steps():
    run = plan_screen_task("цель", read_screen=lambda: "текст", list_windows=lambda: "окна")
    assert [step.title for step in run.steps] == [
        "Прочитать экран (OCR)",
        "Собрать список окон",
        "Сформировать следующий шаг",
    ]
    run.run()
    assert not run.failed
    assert "текст" in run.steps[0].detail


def test_window_plan_uses_goal_title():
    run = plan_window_task("Блокнот", find=lambda: "найдено", focus=lambda: "активно")
    assert "Блокнот" in run.goal
    run.run()
    assert [step.status for step in run.steps] == [STATUS_DONE, STATUS_DONE]
