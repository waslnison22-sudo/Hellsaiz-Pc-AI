"""Agent tasks: a visible trajectory of steps instead of a one-shot answer.

Each task is a list of steps with statuses. Steps are executed in order, the log
keeps a line per step and the trajectory is rendered for the chat or the panel.
Actions are read-only or window-level (focus/minimise) — no synthetic input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

STATUS_PENDING = "ожидает"
STATUS_RUNNING = "выполняется"
STATUS_DONE = "готово"
STATUS_FAILED = "ошибка"
STATUS_SKIPPED = "пропущено"

STATUS_ICONS = {
    STATUS_PENDING: "○",
    STATUS_RUNNING: "◐",
    STATUS_DONE: "●",
    STATUS_FAILED: "✕",
    STATUS_SKIPPED: "–",
}


@dataclass
class TaskStep:
    title: str
    action: Callable[[], str] | None = None
    status: str = STATUS_PENDING
    detail: str = ""

    def run(self) -> str:
        self.status = STATUS_RUNNING
        self.execute()
        return self.detail

    def execute(self) -> str:
        """Perform the action and store the outcome."""
        try:
            result = self.action() if self.action is not None else ""
            self.detail = str(result or "").strip()
            self.status = STATUS_DONE
        except Exception as exc:  # noqa: BLE001 - a failed step must not abort the task
            self.detail = f"{type(exc).__name__}: {exc}"
            self.status = STATUS_FAILED
        return self.detail


@dataclass
class TaskRun:
    goal: str
    steps: list[TaskStep] = field(default_factory=list)
    on_update: Callable[["TaskRun"], None] | None = None

    def add(self, title: str, action: Callable[[], str] | None = None) -> TaskStep:
        step = TaskStep(title, action)
        self.steps.append(step)
        return step

    def notify(self) -> None:
        if self.on_update is not None:
            self.on_update(self)

    def run(self) -> "TaskRun":
        for step in self.steps:
            step.status = STATUS_RUNNING
            self.notify()
            step.execute()
            self.notify()
        return self

    @property
    def failed(self) -> bool:
        return any(step.status == STATUS_FAILED for step in self.steps)

    def render(self, max_detail: int = 160) -> str:
        lines = [f"Задача: {self.goal}"]
        for index, step in enumerate(self.steps, start=1):
            icon = STATUS_ICONS.get(step.status, "·")
            line = f"{icon} {index}. {step.title} — {step.status}"
            if step.detail:
                detail = " ".join(step.detail.split())
                if len(detail) > max_detail:
                    detail = detail[: max_detail - 1] + "…"
                line += f": {detail}"
            lines.append(line)
        return "\n".join(lines)


def plan_screen_task(goal: str, *, read_screen: Callable[[], str], list_windows: Callable[[], str]) -> TaskRun:
    """Trajectory for a "what is on my screen / plan my next step" task."""
    run = TaskRun(goal=goal or "Разобрать, что происходит на экране")
    run.add("Прочитать экран (OCR)", read_screen)
    run.add("Собрать список окон", list_windows)
    run.add(
        "Сформировать следующий шаг",
        lambda: "Шаги выполнены: текст экрана и окна собраны. Решение — за тобой.",
    )
    return run


def plan_window_task(window_title: str, *, find: Callable[[], str], focus: Callable[[], str]) -> TaskRun:
    """Trajectory for "switch to window X"."""
    run = TaskRun(goal=f"Переключиться на окно «{window_title}»")
    run.add("Найти окно", find)
    run.add("Активировать окно", focus)
    return run


_WINDOW_PREFIXES = (
    "переключись на окно ",
    "переключись на ",
    "активируй окно ",
    "сверни окно ",
    "разверни окно ",
    "фокус на ",
)


def extract_window_target(goal: str) -> str:
    """Return the window title if the goal asks for a window action."""
    text = " ".join(str(goal or "").strip().split())
    lowered = text.casefold()
    for prefix in _WINDOW_PREFIXES:
        if lowered.startswith(prefix):
            return text[len(prefix):].strip(" .")
    return ""
