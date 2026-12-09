"""Settings → Плагины: list, one-click toggle, error reason, profile selector.

The panel is deliberately plain: it renders whatever plain rows the plugin host
reports and calls back into the host. No plugin code runs in this widget.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.plugins.api import EffectProfile

logger = logging.getLogger(__name__)

STATUS_LABELS = {
    "enabled": "включён",
    "disabled": "выключен",
    "error": "ошибка",
    "incompatible": "несовместим",
    "discovered": "найден",
}

PROFILE_LABELS = {
    EffectProfile.OFF.value: "off — без анимации",
    EffectProfile.SUBTLE.value: "subtle — минимум движения",
    EffectProfile.STANDARD.value: "standard — обычный",
    EffectProfile.RICH.value: "rich — выразительный",
}

HEADING_STYLE = f"color: {T.text_soft}; font-size: 13px; font-weight: 600;"
HELP_STYLE = f"color: {T.text_muted};"
MUTED_STYLE = f"color: {T.text_muted}; font-size: 11px;"


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(HEADING_STYLE)
    return label


def _help(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(HELP_STYLE)
    label.setWordWrap(True)
    return label


def _muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet(MUTED_STYLE)
    label.setWordWrap(True)
    return label


class _PluginRow(QFrame):
    """One plugin: name, version, state, toggle."""

    def __init__(self, row: dict[str, Any], host: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudPluginRow")
        self._slug = str(row.get("slug") or "")
        self._host = host
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        head = QHBoxLayout()
        head.setSpacing(8)
        name = QLabel(f"{row.get('name') or self._slug}")
        name.setStyleSheet(f"color: {T.text}; font-size: 13px; font-weight: 600;")
        head.addWidget(name)
        version = _muted(f"v{row.get('version') or '?'}")
        head.addWidget(version)
        status = STATUS_LABELS.get(str(row.get("status")), str(row.get("status")))
        if row.get("detail"):
            status = f"{status}: {row['detail']}"
        status_label = _muted(status)
        head.addWidget(status_label, 1)
        self.toggle = QCheckBox("Включён")
        self.toggle.setStyleSheet(f"color: {T.text_soft};")
        self.toggle.setChecked(bool(row.get("preferred")))
        self.toggle.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.toggle.setAccessibleName(f"Плагин {row.get('name') or self._slug}: включён")
        incompatible = str(row.get("status")) == "incompatible"
        self.toggle.setEnabled(not incompatible)
        if incompatible:
            reason = str(row.get("detail") or "версия ядра не совпадает")
            self.toggle.setToolTip(
                f"Плагин несовместим с этой версией приложения: {reason}"
            )
        self.toggle.toggled.connect(self._on_toggled)
        head.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(head)

        source = "встроенный" if row.get("source") == "builtin" else "пользовательский"
        permissions = ", ".join(row.get("permissions") or []) or "без прав"
        description = str(row.get("description") or "")
        text = f"{source} · права: {permissions}"
        if description:
            text = f"{text} · {description}"
        layout.addWidget(_muted(text))

    def _on_toggled(self, checked: bool) -> None:
        if self._host is None:
            return
        try:
            ok = bool(self._host.set_enabled(self._slug, checked))
        except Exception:  # noqa: BLE001 - a toggle must never crash settings
            logger.exception("plugin toggle failed for %s", self._slug)
            ok = False
        if not ok:
            self.toggle.blockSignals(True)
            self.toggle.setChecked(not checked)
            self.toggle.blockSignals(False)


class PluginsPanel(QWidget):
    """Section content for the "Плагины" settings tab."""

    def __init__(self, runtime: Any = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if runtime is None:
            from hellsaiz_pc_ai.app.plugin_runtime import runtime as get_runtime

            runtime = get_runtime()
        self._runtime = runtime
        self._rows: list[_PluginRow] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(_heading("Плагины"))
        header.addStretch(1)
        open_button = QPushButton("Открыть папку плагинов")
        open_button.setObjectName("secondaryButton")
        open_button.setCursor(Qt.CursorShape.PointingHandCursor)
        open_button.clicked.connect(self._open_folder)
        header.addWidget(open_button)
        root.addLayout(header)

        root.addWidget(
            _help(
                "Плагины расширяют интерфейс, не меняя ядро приложения. "
                "Встроенный HUD FX отвечает за анимации и визуальные эффекты."
            )
        )

        self._status = _muted("")
        root.addWidget(self._status)

        self._list = QVBoxLayout()
        self._list.setSpacing(8)
        root.addLayout(self._list)

        self._fx_box = QVBoxLayout()
        self._fx_box.setSpacing(6)
        root.addLayout(self._fx_box)

        root.addStretch(1)
        try:
            runtime.changed.connect(self.refresh)
        except (RuntimeError, AttributeError):
            logger.warning("plugin runtime has no changed signal")
        self.refresh()

    # ------------------------------------------------------------------ build
    def _open_folder(self) -> None:
        try:
            directory = self._runtime.open_plugin_folder()
        except Exception:  # noqa: BLE001 - opening a folder is best-effort
            logger.exception("cannot open the plugin folder")
            return
        try:
            os.startfile(str(directory))  # type: ignore[attr-defined]
        except (AttributeError, OSError):
            logger.warning("cannot open %s", directory)

    def refresh(self) -> None:
        """Rebuild the list from the host's plain rows."""
        self._clear(self._list)
        self._clear(self._fx_box)
        self._rows.clear()
        runtime = self._runtime
        host = getattr(runtime, "host", None)
        if host is None:
            if getattr(runtime, "error", ""):
                self._status.setText(runtime.error)
            else:
                self._status.setText("Плагины загружаются…")
            return
        rows = []
        try:
            rows = host.rows()
        except Exception:  # noqa: BLE001 - reporting only
            logger.exception("cannot read plugin rows")
        if not rows:
            self._status.setText("Плагинов не найдено.")
            return
        self._status.setText(f"Найдено плагинов: {len(rows)}")
        for row in rows:
            widget = _PluginRow(row, runtime)
            self._rows.append(widget)
            self._list.addWidget(widget)
        self._build_fx_controls()

    def _build_fx_controls(self) -> None:
        runtime = self._runtime
        instance = None
        try:
            instance = runtime.fx_plugin()
        except Exception:  # noqa: BLE001
            instance = None
        if instance is None:
            return
        self._fx_box.addWidget(_heading("HUD FX"))
        snapshot = {}
        try:
            snapshot = runtime.fx_snapshot()
        except Exception:  # noqa: BLE001
            snapshot = {}

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(_heading("Профиль анимаций"))
        profile_box = QComboBox()
        profile_box.setAccessibleName("Профиль анимаций HUD FX")
        profile_box.setToolTip("Профиль анимаций применяется сразу и сохраняется в настройках.")
        for value, label in PROFILE_LABELS.items():
            profile_box.addItem(label, value)
        current = str(snapshot.get("profile_setting") or snapshot.get("profile") or "standard")
        index = profile_box.findData(current)
        if index >= 0:
            profile_box.setCurrentIndex(index)
        profile_box.currentIndexChanged.connect(
            lambda _index, box=profile_box: self._set_profile(box.currentData())
        )
        row.addWidget(profile_box, 0)
        row.addStretch(1)
        self._fx_box.addLayout(row)

        effective = str(snapshot.get("effective_profile") or "")
        effects = snapshot.get("effects") or {}
        page_ms = effects.get("page.enter", 0)
        details = f"Действует: {effective or '—'} · переход страницы {page_ms} мс"
        if snapshot.get("reduce_motion"):
            details += " · включено «уменьшить движение»"
        self._fx_box.addWidget(_muted(details))

        test_button = QPushButton("Проверить тост HUD FX")
        test_button.setObjectName("secondaryButton")
        test_button.setCursor(Qt.CursorShape.PointingHandCursor)
        test_button.clicked.connect(self._test_toast)
        self._fx_box.addWidget(test_button, 0, Qt.AlignmentFlag.AlignLeft)

    def _set_profile(self, value: Any) -> None:
        if not value:
            return
        try:
            self._runtime.set_fx_profile(str(value))
        except Exception:  # noqa: BLE001 - a profile switch must never crash settings
            logger.exception("cannot switch HUD FX profile")

    def _test_toast(self) -> None:
        from hellsaiz_pc_ai.app import fx_bridge

        if not fx_bridge.notify("HUD FX: тост работает", level="ok"):
            logging.getLogger(__name__).warning("HUD FX is not active; toast skipped")

    @staticmethod
    def _clear(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
            child = item.layout()
            if child is not None:
                PluginsPanel._clear(child)  # type: ignore[arg-type]


__all__ = ["PluginsPanel"]
