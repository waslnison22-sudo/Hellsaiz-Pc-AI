"""Agent panel: enter a goal, watch the step trajectory update live."""

from __future__ import annotations

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.agent_tasks import (
    TaskRun,
    extract_window_target,
    plan_screen_task,
    plan_window_task,
)
from hellsaiz_pc_ai.app.screen_reader import format_answer, read_screen
from hellsaiz_pc_ai.tools.window_control import (
    describe_visible_windows,
    find_visible_window,
    focus_visible_window,
)

STYLE = """
QDialog#agentPanel {
    background: #0E0F12;
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 16px;
}
QLabel#agentTitle {
    color: #F7F8F8;
    font-size: 15px;
    font-weight: 700;
}
QLabel#agentHint {
    color: #9CA3AF;
    font-size: 11px;
}
QLineEdit#agentGoal {
    background: #16171C;
    color: #F7F8F8;
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: 12px;
    padding: 9px 12px;
    font-size: 13px;
}
QTextEdit#agentLog {
    background: #16171C;
    color: #E8E8EA;
    border: 1px solid rgba(255, 255, 255, 18);
    border-radius: 12px;
    font-size: 12px;
    padding: 8px;
}
QPushButton#agentRun {
    background: #E8C29E;
    color: #1B1B19;
    border: 0;
    border-radius: 12px;
    padding: 8px 16px;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#agentRun:hover {
    background: #F2D3B6;
}
"""


class _TaskRunThread(QThread):
    """Executes a TaskRun (screen OCR + window enumeration) off the GUI thread."""

    updated = Signal(object)
    failed = Signal(str)

    def __init__(self, run, parent=None) -> None:
        super().__init__(parent)
        self._run = run

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            self._run.on_update = lambda current: self.updated.emit(current)
            self._run.run()
        except Exception as exc:  # noqa: BLE001 - surfaced to the panel
            self.failed.emit(str(exc))


class AgentPanel(QDialog):
    """Modal agent window with a live checklist."""

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        from hellsaiz_pc_ai.app import fx_bridge

        fx_bridge.reveal(self, key="agent-panel")

    def __init__(self, parent: QWidget | None = None, *, on_send_to_chat=None) -> None:
        super().__init__(parent)
        self.setObjectName("agentPanel")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setModal(False)
        self.resize(520, 440)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._on_send_to_chat = on_send_to_chat
        self._run: TaskRun | None = None
        self._apply_rounding = lambda: None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)
        title = QLabel("Агент: траектория задачи")
        title.setObjectName("agentTitle")
        layout.addWidget(title)
        hint = QLabel("Опиши цель — агент прочитает экран и соберёт окна. Без кликов по чужим окнам.")
        hint.setObjectName("agentHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        goal_row = QHBoxLayout()
        self.goal_input = QLineEdit()
        self.goal_input.setObjectName("agentGoal")
        self.goal_input.setPlaceholderText("Например: что сейчас на экране и что делать дальше?")
        self.goal_input.returnPressed.connect(self.run_task)
        goal_row.addWidget(self.goal_input, 1)
        run_button = QPushButton("Выполнить")
        run_button.setObjectName("agentRun")
        run_button.setCursor(Qt.CursorShape.PointingHandCursor)
        run_button.clicked.connect(self.run_task)
        goal_row.addWidget(run_button)
        layout.addLayout(goal_row)

        self.log = QTextEdit()
        self.log.setObjectName("agentLog")
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)

        actions = QHBoxLayout()
        self.status = QLabel("Готов к задаче")
        self.status.setObjectName("agentHint")
        actions.addWidget(self.status)
        actions.addStretch(1)
        to_chat = QPushButton("В чат")
        to_chat.setObjectName("agentRun")
        to_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        to_chat.clicked.connect(self.send_to_chat)
        actions.addWidget(to_chat)
        layout.addLayout(actions)

    # -- task execution ------------------------------------------------------
    def _on_update(self, run: TaskRun) -> None:
        self.log.setPlainText(run.render())
        done = sum(1 for step in run.steps if step.status == "готово")
        self.status.setText(f"Шагов готово: {done}/{len(run.steps)}")

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(24, 26, 30, 244))
        gradient.setColorAt(1.0, QColor(9, 10, 12, 248))
        painter.fillPath(path, gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 40), 1.0))
        painter.drawPath(path)
        painter.end()

    def run_task(self) -> None:
        goal = self.goal_input.text().strip() or "Разобрать, что происходит на экране"
        target = extract_window_target(goal)
        if target:
            run = plan_window_task(
                target,
                find=lambda: find_visible_window(target).output,
                focus=lambda: focus_visible_window(target).output,
            )
        else:
            run = plan_screen_task(
                goal,
                read_screen=lambda: format_answer(read_screen()),
                list_windows=lambda: describe_visible_windows(limit=6),
            )
        run.on_update = self._on_update
        self._run = run
        self._on_update(run)
        self.status.setText("Выполняю…")
        self._thread = _TaskRunThread(run, self)
        self._thread.updated.connect(self._on_update)
        self._thread.failed.connect(self._on_task_failed)
        self._thread.finished.connect(self._on_task_finished)
        self._thread.start()

    def _on_task_failed(self, message: str) -> None:
        self.status.setText(f"Ошибка: {message}")

    def _on_task_finished(self) -> None:
        if self._run is not None and not self._run.failed:
            self.status.setText("Готово")

    def send_to_chat(self) -> None:
        if self._run is not None and self._on_send_to_chat is not None:
            self._on_send_to_chat(self._run.render())
