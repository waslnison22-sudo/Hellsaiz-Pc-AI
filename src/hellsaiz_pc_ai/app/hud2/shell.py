"""HUD 3 shell: rail + sidebar + header + workspace + status bar.

The shell owns navigation and the frame around every screen. Screens only provide
their content widget and (optionally) a sidebar widget with their own list.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app.hud2 import motion
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import (
    GhostButton,
    IconButton,
    PrimaryButton,
    RailButton,
    StatusDot,
)

RAIL_WIDTH = 60
SIDEBAR_WIDTH = 248


class PageSpec:
    def __init__(
        self,
        key: str,
        title: str,
        icon_name: str,
        widget: QWidget,
        subtitle: str = "",
        sidebar: QWidget | None = None,
        sidebar_action: tuple[str, Callable[[], None]] | None = None,
        in_rail: bool = True,
    ) -> None:
        self.key = key
        self.title = title
        self.icon_name = icon_name
        self.widget = widget
        self.subtitle = subtitle
        self.sidebar = sidebar
        self.sidebar_action = sidebar_action
        self.in_rail = in_rail


class HudShell(QWidget):
    """The application frame."""

    page_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("hudShell")
        self._pages: dict[str, PageSpec] = {}
        self._order: list[str] = []
        self._current = ""
        self._sidebar_open = True
        self._profile_callback: Callable[[], None] | None = None
        self._palette_callback: Callable[[], None] | None = None

        # ---- rail
        self.rail = QFrame()
        self.rail.setObjectName("hudRail")
        self.rail.setFixedWidth(RAIL_WIDTH)
        rail_layout = QVBoxLayout(self.rail)
        rail_layout.setContentsMargins(8, 10, 8, 10)
        rail_layout.setSpacing(6)
        self.brand = QLabel("H")
        self.brand.setObjectName("hudBrandMark")
        self.brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.brand.setFixedSize(36, 36)
        self.brand.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.brand.setCursor(Qt.CursorShape.PointingHandCursor)
        self.brand.mousePressEvent = lambda _e: self._profile_callback and self._profile_callback()
        rail_layout.addWidget(self.brand, 0, Qt.AlignmentFlag.AlignHCenter)
        rail_layout.addSpacing(10)
        self._rail_buttons: dict[str, RailButton] = {}
        rail_layout.addStretch(1)
        self.rail_bottom = rail_layout

        # ---- sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("hudSidebar")
        self.sidebar.setFixedWidth(SIDEBAR_WIDTH)
        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setContentsMargins(12, 14, 12, 12)
        self.sidebar_layout.setSpacing(8)

        # ---- header
        self.header = QWidget()
        self.header.setObjectName("hudHeader")
        self.header.setFixedHeight(58)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(20, 0, 16, 0)
        header_layout.setSpacing(10)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        self.title_label = QLabel("")
        self.title_label.setObjectName("hudPageTitle")
        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("hudPageSubtitle")
        title_box.addWidget(self.title_label)
        title_box.addWidget(self.subtitle_label)
        header_layout.addLayout(title_box)
        header_layout.addStretch(1)
        self.search_button = GhostButton("Поиск", "search")
        self.search_button.clicked.connect(lambda: self._palette_callback and self._palette_callback())
        header_layout.addWidget(self.search_button)
        self.profile_button = IconButton("person", "Профиль", T.text_soft, 32, 16)
        self.profile_button.clicked.connect(lambda: self._profile_callback and self._profile_callback())
        header_layout.addWidget(self.profile_button)

        # ---- status bar
        self.status_bar = QWidget()
        self.status_bar.setObjectName("hudStatusBar")
        self.status_bar.setFixedHeight(30)
        status_layout = QHBoxLayout(self.status_bar)
        status_layout.setContentsMargins(16, 0, 14, 0)
        status_layout.setSpacing(8)
        self.state_dot = StatusDot(T.ok, 8)
        status_layout.addWidget(self.state_dot)
        self.state_label = QLabel("Готов")
        self.state_label.setObjectName("hudStatusText")
        status_layout.addWidget(self.state_label)
        status_layout.addStretch(1)
        self.model_label = QLabel("")
        self.model_label.setObjectName("hudStatusMuted")
        status_layout.addWidget(self.model_label)
        status_layout.addSpacing(14)
        self.hint_label = QLabel("Ctrl K — палитра")
        self.hint_label.setObjectName("hudStatusMuted")
        status_layout.addWidget(self.hint_label)
        status_layout.addSpacing(14)
        self.clock_label = QLabel("")
        self.clock_label.setObjectName("hudStatusMuted")
        status_layout.addWidget(self.clock_label)

        # ---- workspace
        self.stack = QStackedWidget()
        self.stack.setObjectName("hudWorkspace")
        self.workspace = QWidget()
        workspace_layout = QVBoxLayout(self.workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self.header)
        workspace_layout.addWidget(self.stack, 1)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.rail)
        body.addWidget(self.sidebar)
        body.addWidget(self.workspace, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addLayout(body, 1)
        root.addWidget(self.status_bar)

        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(15000)
        self.clock_timer.timeout.connect(self._tick_clock)
        self.clock_timer.start()
        self._tick_clock()

    # ------------------------------------------------------------------ setup
    def set_callbacks(
        self,
        *,
        profile: Callable[[], None] | None = None,
        palette: Callable[[], None] | None = None,
    ) -> None:
        self._profile_callback = profile
        self._palette_callback = palette

    def add_page(self, spec: PageSpec) -> None:
        self._pages[spec.key] = spec
        self._order.append(spec.key)
        self.stack.addWidget(spec.widget)
        if spec.in_rail:
            button = RailButton(spec.icon_name, spec.title)
            button.clicked.connect(lambda _checked=False, key=spec.key: self.select(key))
            self._rail_buttons[spec.key] = button
            insert_at = self.rail_bottom.count() - 1
            self.rail_bottom.insertWidget(insert_at, button, 0, Qt.AlignmentFlag.AlignHCenter)
        if len(self._order) == 1:
            self.select(spec.key)

    # ------------------------------------------------------------------ state
    def select(self, key: str) -> None:
        spec = self._pages.get(key)
        if spec is None or key == self._current:
            return
        self._current = key
        for name, button in self._rail_buttons.items():
            button.set_active(name == key)
        self.title_label.setText(spec.title)
        self.subtitle_label.setText(spec.subtitle)
        self.subtitle_label.setVisible(bool(spec.subtitle))
        self._swap_sidebar(spec)
        self.stack.setCurrentWidget(spec.widget)
        motion.enter(spec.widget, offset=8)
        self.page_changed.emit(key)

    def current_key(self) -> str:
        return self._current

    def set_state(self, text: str, colour: str = T.ok) -> None:
        self.state_label.setText(text)
        self.state_dot.set_colour(colour)

    def set_model(self, text: str) -> None:
        self.model_label.setText(text)

    def set_profile_text(self, text: str) -> None:
        self.profile_button.setToolTip(text)

    def sidebar_visible(self) -> bool:
        return self._sidebar_open

    def toggle_sidebar(self) -> None:
        self._sidebar_open = not self._sidebar_open
        target = SIDEBAR_WIDTH if self._sidebar_open else 0
        motion.animate_width(self.sidebar, target)
        if not self._sidebar_open:
            QTimer.singleShot(motion.BASE, lambda: self.sidebar.setVisible(self._sidebar_open))
        else:
            self.sidebar.setVisible(True)

    # ------------------------------------------------------------------ internals
    def _swap_sidebar(self, spec: PageSpec) -> None:
        while self.sidebar_layout.count():
            item = self.sidebar_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
        if spec.sidebar is None:
            self.sidebar.setVisible(False)
            return
        self.sidebar.setVisible(self._sidebar_open)
        if spec.sidebar_action is not None:
            text, callback = spec.sidebar_action
            action = PrimaryButton(text, "plus")
            action.clicked.connect(callback)
            self.sidebar_layout.addWidget(action)
        self.sidebar_layout.addWidget(spec.sidebar, 1)

    def _tick_clock(self) -> None:
        from datetime import datetime

        self.clock_label.setText(datetime.now().strftime("%H:%M"))
