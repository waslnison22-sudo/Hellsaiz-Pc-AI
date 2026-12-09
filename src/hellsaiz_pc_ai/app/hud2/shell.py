"""HUD 3 shell: rail + sidebar + header + workspace + status bar.

The shell owns navigation and the frame around every screen. Screens only provide
their content widget and (optionally) a sidebar widget with their own list.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from hellsaiz_pc_ai.app import fx_bridge
from hellsaiz_pc_ai.app.hud2 import icons as hud_icons
from hellsaiz_pc_ai.app.hud2 import motion
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS as T
from hellsaiz_pc_ai.app.hud2.widgets import (
    ElidedLabel,
    GhostButton,
    IconButton,
    PrimaryButton,
    RailButton,
    StatusDot,
    apply_tabular_figures,
)

RAIL_WIDTH = 60
SIDEBAR_WIDTH = 248


class EffectHost(QWidget):
    """Transparent overlay a visual-effects plugin may draw into.

    Pages know nothing about plugins: the shell gives every page one named host
    and forwards it through ``app.fx_bridge``.
    """

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("hudEffectHost")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("background: transparent;")
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())

    def eventFilter(self, watched, event):  # noqa: N802 - Qt naming
        if watched is self.parentWidget() and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
        ):
            try:
                self.setGeometry(watched.rect())
                self.raise_()
            except RuntimeError:
                return False
        return False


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
        self._effect_hosts: dict[str, EffectHost] = {}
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
        from hellsaiz_pc_ai.app.hud2.brand import BrandMark

        self.brand = BrandMark(36)
        self.brand.setObjectName("hudBrandMark")
        self.brand.setToolTip("Профиль и настройки")
        self.brand.mousePressEvent = lambda _event: (
            self._profile_callback and self._profile_callback()
        )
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
        # Elided labels: a long page title must never grow under the search and
        # window buttons. The full text stays in the tooltip.
        self.title_label = ElidedLabel("")
        self.title_label.setObjectName("hudPageTitle")
        self.subtitle_label = ElidedLabel("")
        self.subtitle_label.setObjectName("hudPageSubtitle")
        title_box.addWidget(self.title_label)
        title_box.addWidget(self.subtitle_label)
        header_layout.addLayout(title_box, 1)
        self.sidebar_button = IconButton("panel", "Свернуть боковую панель", T.text_soft, 30, 16)
        self.sidebar_button.setVisible(False)
        self.sidebar_button.clicked.connect(self.toggle_sidebar)
        header_layout.addWidget(self.sidebar_button)
        self.search_button = GhostButton("Поиск", "search")
        self.search_button.clicked.connect(lambda: self._palette_callback and self._palette_callback())
        header_layout.addWidget(self.search_button)
        self.profile_button = IconButton("person", "Профиль", T.text_soft, 32, 16)
        self.profile_button.clicked.connect(lambda: self._profile_callback and self._profile_callback())
        header_layout.addWidget(self.profile_button)
        header_layout.addSpacing(6)

        # window controls live in the header: the app has no OS title bar
        self._window = None
        self.min_button = IconButton("minimize", "Свернуть", T.text_muted, 28, 12)
        self.max_button = IconButton("maximize", "Развернуть", T.text_muted, 28, 12)
        self.close_button = IconButton("close", "Закрыть", T.text_muted, 28, 12)
        self.min_button.clicked.connect(self._minimize_window)
        self.max_button.clicked.connect(self._toggle_maximize)
        self.close_button.clicked.connect(self._close_window)
        self.close_button.setStyleSheet(
            "QToolButton#hudIconButton:hover { background: #FF8E86; }"
        )
        for button in (self.min_button, self.max_button, self.close_button):
            header_layout.addWidget(button)
        self.header.installEventFilter(self)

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
        apply_tabular_figures(self.clock_label)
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

    # ------------------------------------------------------------------ window
    def attach_window(self, window) -> None:
        """Let the header drag, minimise and close the frameless window."""
        self._window = window
        self.header.setCursor(Qt.CursorShape.ArrowCursor)
        self.header.installEventFilter(self)
        self._sync_max_button()

    def _sync_max_button(self) -> None:
        if self._window is None:
            return
        maximized = self._window.isMaximized()
        self.max_button.setIcon(
            hud_icons.icon("restore" if maximized else "maximize", T.text_muted, 12)
        )

    def _minimize_window(self) -> None:
        if self._window is not None:
            self._window.showMinimized()

    def _toggle_maximize(self) -> None:
        if self._window is None:
            return
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()
        self._sync_max_button()

    def _close_window(self) -> None:
        if self._window is not None:
            self._window.close()

    def eventFilter(self, watched, event):  # noqa: N802 - Qt naming
        if watched is self.header:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                handle = self._window.windowHandle() if self._window is not None else None
                if handle is not None:
                    handle.startSystemMove()
                    return True
            if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
                self._toggle_maximize()
                return True
        return super().eventFilter(watched, event)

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
        # every page gets one named effect host; a plugin draws into it later
        host = EffectHost(spec.widget)
        self._effect_hosts[spec.key] = host
        fx_bridge.register_page(spec.key, spec.widget, host)
        if spec.in_rail:
            button = RailButton(spec.icon_name, spec.title)
            button.setAccessibleName(spec.title)
            button.clicked.connect(lambda _checked=False, key=spec.key: self.select(key))
            self._rail_buttons[spec.key] = button
            insert_at = self.rail_bottom.count() - 1
            self.rail_bottom.insertWidget(insert_at, button, 0, Qt.AlignmentFlag.AlignHCenter)
        if len(self._order) == 1:
            self.select(spec.key)

    # ------------------------------------------------------------------ hosts
    def page_keys(self) -> tuple[str, ...]:
        return tuple(self._order)

    def page_widget(self, key: str) -> QWidget | None:
        spec = self._pages.get(str(key))
        return spec.widget if spec is not None else None

    def effect_host(self, key: str) -> QWidget | None:
        return self._effect_hosts.get(str(key))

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
        # The collapse control only makes sense on screens that own a sidebar.
        self.sidebar_button.setVisible(spec.sidebar is not None)
        self._sync_sidebar_tooltip()
        self.stack.setCurrentWidget(spec.widget)
        # Transitions belong to the effect layer: the shell only publishes the
        # change, so a disabled HUD FX means an instant, correct switch.
        fx_bridge.set_current_page(key)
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
        if self._sidebar_open:
            self.sidebar.setVisible(True)
        motion.animate_width(self.sidebar, target)
        self._sync_sidebar_tooltip()
        if not self._sidebar_open:
            # One timer, resolved against the *current* state: a fast
            # collapse/expand pair must not leave the panel hidden.
            QTimer.singleShot(motion.BASE, self._finish_sidebar_collapse)

    def _finish_sidebar_collapse(self) -> None:
        if not self._sidebar_open:
            self.sidebar.setVisible(False)

    def _sync_sidebar_tooltip(self) -> None:
        self.sidebar_button.setToolTip(
            "Свернуть боковую панель" if self._sidebar_open else "Показать боковую панель"
        )
        self.sidebar_button.setAccessibleName(self.sidebar_button.toolTip())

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
