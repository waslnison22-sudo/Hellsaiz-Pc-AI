"""Event toasts: a quiet queue in the bottom-right corner.

Toasts never take focus, never block the pointer and disappear on their own.
They are motion-driven through the same driver, so they obey the profile: with
``off`` they simply appear and disappear without a fade.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget

from hellsaiz_pc_ai.plugins.hud_fx.driver import QtDriver

logger = logging.getLogger("plugin.hud-fx.toast")

MAX_VISIBLE = 4
MARGIN = 18
SPACING = 8


class ToastCard(QFrame):
    """One toast row."""

    def __init__(self, text: str, level: str, palette: dict[str, str], parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("hudFxToast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 14, 8)
        layout.setSpacing(8)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {palette.get(level, palette.get('accent', '#9BE1FF'))};")
        layout.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        label = QLabel(str(text))
        label.setWordWrap(True)
        label.setStyleSheet(f"color: {palette.get('text', '#FFFFFF')};")
        layout.addWidget(label, 1)
        self.setStyleSheet(
            "QFrame#hudFxToast {"
            f" background: {palette.get('surface', 'rgba(20, 22, 25, 235)')};"
            " border-radius: 12px;"
            f" border: 1px solid {palette.get('hairline', 'rgba(255, 255, 255, 30)')};"
            "}"
        )


class ToastLayer(QObject):
    """Owns the layer widget, the queue and the auto-hide timers."""

    def __init__(
        self,
        window: QWidget,
        driver: QtDriver,
        palette: Callable[[], dict[str, str]],
    ) -> None:
        super().__init__(window)
        self.window = window
        self.driver = driver
        self.palette = palette
        self.layer = QWidget(window)
        self.layer.setObjectName("hudFxToastLayer")
        self.layer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.layer.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.layer.setStyleSheet("background: transparent;")
        self.layer.hide()
        self._cards: list[ToastCard] = []
        window.installEventFilter(self)
        self._relayout()

    # ------------------------------------------------------------------ api
    def show(self, text: str, level: str = "info", msec: int = 2600) -> None:
        text = " ".join(str(text or "").split())
        if not text or self.window is None:
            return
        try:
            card = ToastCard(text, level, self.palette(), self.layer)
        except RuntimeError:
            return
        self._cards.append(card)
        while len(self._cards) > MAX_VISIBLE:
            self._dismiss(self._cards[0], immediate=True)
        card.show()
        card.adjustSize()
        self._relayout()
        self.driver.fade(
            card,
            f"toast:{id(card)}",
            effect="toast.show",
            start=0.0,
            end=1.0,
            context="toast",
        )
        QTimer.singleShot(max(400, int(msec)), lambda: self._dismiss(card))

    def clear(self) -> None:
        for card in list(self._cards):
            self._dismiss(card, immediate=True)
        self._cards.clear()
        try:
            self.layer.hide()
        except RuntimeError:
            pass

    def destroy(self) -> None:
        self.clear()
        try:
            self.window.removeEventFilter(self)
        except RuntimeError:
            pass
        try:
            self.layer.deleteLater()
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ internals
    def _dismiss(self, card: ToastCard, *, immediate: bool = False) -> None:
        if card in self._cards:
            self._cards.remove(card)
        self.driver.stop(f"toast:{id(card)}")
        if immediate:
            self._remove(card)
            return

        def _remove_after() -> None:
            self._remove(card)

        self.driver.fade(
            card,
            f"toast:{id(card)}:out",
            effect="toast.hide",
            start=1.0,
            end=0.0,
            context="toast",
            on_finish=_remove_after,
        )
        if not self.driver.core.is_off():
            QTimer.singleShot(400, lambda: self._remove(card))
        self._relayout()

    def _remove(self, card: ToastCard) -> None:
        if card in self._cards:
            self._cards.remove(card)
        try:
            card.hide()
            card.deleteLater()
        except RuntimeError:
            pass
        self._relayout()

    def _relayout(self) -> None:
        try:
            if not self._cards:
                self.layer.hide()
                return
            self.layer.setGeometry(self.window.rect())
            self.layer.raise_()
            self.layer.show()
            bottom = self.layer.height() - MARGIN
            for card in reversed(self._cards):
                width = min(card.sizeHint().width(), max(220, self.layer.width() - 2 * MARGIN))
                height = card.sizeHint().height()
                card.setGeometry(self.layer.width() - MARGIN - width, bottom - height, width, height)
                bottom -= height + SPACING
        except RuntimeError:
            return

    def eventFilter(self, watched: Any, event: QEvent) -> bool:  # noqa: N802 - Qt naming
        # Qt may deliver events while the layer (or its window) is being torn
        # down; a missing attribute here must never surface as a Python error.
        window = getattr(self, "window", None)
        if window is not None and watched is window and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            self._relayout()
        return False


__all__ = ["ToastLayer"]
