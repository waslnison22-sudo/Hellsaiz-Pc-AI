"""Phone ↔ PC link dialog: shows the LAN address, token and pairing status."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.phone_link import PhoneLinkServer, local_ip


class PhoneLinkDialog(QDialog):
    """One small glass window: enable the link, copy the address, get help."""

    def __init__(
        self,
        parent=None,
        *,
        server: PhoneLinkServer,
        on_open_settings: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._server = server
        self._on_open_settings = on_open_settings
        self.setObjectName("phoneLinkDialog")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFixedWidth(600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        # header
        header = QHBoxLayout()
        header.setSpacing(10)
        from hellsaiz_pc_ai.app.hud2.brand import BrandMark

        mark = BrandMark(34)
        header.addWidget(mark)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = QLabel("Связь с телефоном")
        title.setObjectName("hudPageTitle")
        title_box.addWidget(title)
        self.state_label = QLabel("выключена")
        self.state_label.setObjectName("hudStatusMuted")
        title_box.addWidget(self.state_label)
        header.addLayout(title_box)
        header.addStretch(1)
        from hellsaiz_pc_ai.app.hud2.widgets import IconButton

        close = IconButton("close", "Закрыть", T.text_muted, 30, 14)
        close.clicked.connect(self.close)
        header.addWidget(close)
        layout.addLayout(header)

        hint = QLabel(
            "Телефон и ПК должны быть в одной Wi-Fi сети. Открой адрес в браузере телефона — "
            "увидишь статус, сможешь отправлять команды и управлять плеером. Данные не уходят в интернет."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hud-caption")
        layout.addWidget(hint)

        self.address = QLineEdit()
        self.address.setObjectName("settingsSearch")
        self.address.setReadOnly(True)
        self.address.setMinimumHeight(34)
        layout.addWidget(self.address)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.toggle = QPushButton("Включить связь")
        self.toggle.setObjectName("hudPrimaryButton")
        self.toggle.setMinimumHeight(34)
        self.toggle.clicked.connect(self._toggle)
        row.addWidget(self.toggle)
        copy = QPushButton("Копировать адрес")
        copy.setObjectName("hudGhostButton")
        copy.setMinimumHeight(34)
        copy.clicked.connect(self._copy)
        row.addWidget(copy)
        if self._on_open_settings is not None:
            settings = QPushButton("Настройки")
            settings.setObjectName("hudGhostButton")
            settings.setMinimumHeight(34)
            settings.clicked.connect(self._on_open_settings)
            row.addWidget(settings)
        row.addStretch(1)
        layout.addLayout(row)

        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setObjectName("hudStatusMuted")
        layout.addWidget(self.info)

        note = QLabel(
            f"Адрес ПК в сети: {local_ip()} · если Windows спросит про брандмауэр — разреши для частных сетей."
        )
        note.setWordWrap(True)
        note.setObjectName("hud-micro")
        layout.addWidget(note)

        self._sync()

    # ------------------------------------------------------------------ helpers
    def _sync(self) -> None:
        if self._server.running:
            self.state_label.setText("включена")
            self.state_label.setStyleSheet(f"color: {T.ok};")
            self.address.setText(self._server.url())
            self.toggle.setText("Выключить связь")
            self.info.setText(
                f"Открой этот адрес на телефоне. Токен доступа: {self._server.token}"
            )
        else:
            self.state_label.setText("выключена")
            self.state_label.setStyleSheet(f"color: {T.text_muted};")
            self.address.setText("—")
            self.toggle.setText("Включить связь")
            self.info.setText("Связь запускается только по твоему нажатию.")

    def _toggle(self) -> None:
        if self._server.running:
            self._server.stop()
        else:
            self._server.start()
        self._sync()

    def _copy(self) -> None:
        if not self._server.running:
            return
        QGuiApplication.clipboard().setText(self._server.url())
        self.info.setText("Адрес скопирован. Отправь его на телефон.")

    # ------------------------------------------------------------------ painting
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 20, 20)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(24, 26, 30, 246))
        gradient.setColorAt(1.0, QColor(8, 9, 11, 250))
        painter.fillPath(path, gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        painter.drawPath(path)
        painter.end()
