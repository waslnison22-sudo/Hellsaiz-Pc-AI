"""Resolution sweep: the five required window sizes, clipping and overlap checks.

For every size it captures the dashboard and reports:
  * buttons whose width is below their size hint (text clipped),
  * overlapping dashboard cards (geometry intersection),
  * horizontal scrollbars (must never appear),
  * whether the page requires vertical scrolling at that height.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QRect, QTimer
from PySide6.QtWidgets import QApplication, QPushButton

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

OUT = Path(os.environ["USERPROFILE"]) / "Downloads" / "ui_audit_full"
SIZES = [
    (1024, 768),
    (1280, 720),
    (1366, 768),
    (1600, 900),
    (1920, 1080),
]
state: dict = {}


def boot() -> None:
    app = QApplication.instance()
    main = next((w for w in app.topLevelWidgets() if type(w).__name__ == "QMainWindow"), None)
    if main is None:
        QTimer.singleShot(1000, boot)
        return
    main.show()
    app.processEvents()
    state.update(app=app, main=main, index=0, report=[])
    QTimer.singleShot(2000, step)


def _overlaps(page) -> list[tuple[str, str]]:
    cards = getattr(page, "_cards", [])
    rects = []
    for card in cards:
        top_left = card.mapTo(page, card.rect().topLeft())
        # ignore the shadow margin so only the visible surface counts
        margin = getattr(card, "SHADOW_MARGIN", 0)
        rects.append((card, QRect(top_left, card.size()).adjusted(margin, margin, -margin, -margin)))
    found = []
    for index, (card_a, rect_a) in enumerate(rects):
        for card_b, rect_b in rects[index + 1:]:
            if rect_a.intersects(rect_b):
                found.append((card_a.objectName(), card_b.objectName()))
    return found


def step() -> None:
    app, main = state["app"], state["main"]
    width, height = SIZES[state["index"]]
    main.resize(width, height)
    app.processEvents()
    app.processEvents()

    clipped = []
    for button in main.findChildren(QPushButton):
        if not button.isVisible() or button.width() <= 0 or not button.text().strip():
            continue
        if button.width() + 2 < button.sizeHint().width():
            clipped.append((button.text()[:24], button.width(), button.sizeHint().width()))

    from hellsaiz_pc_ai.app.dashboard_page import DashboardPage

    pages = main.findChildren(DashboardPage)
    overlaps: list[tuple[str, str]] = []
    horizontal_scroll = False
    vertical_scroll = False
    if pages:
        page = pages[0]
        overlaps = _overlaps(page)
        scroll = getattr(page, "_grid_scroll", None)
        if scroll is not None:
            horizontal_scroll = scroll.horizontalScrollBar().isVisible()
            vertical_scroll = scroll.verticalScrollBar().isVisible()
            viewport = scroll.viewport().height()
            content = scroll.widget().sizeHint().height()
            vertical_scroll = vertical_scroll or content > viewport

    path = OUT / f"resolve_{width}x{height}.png"
    main.grab().save(str(path))
    row = {
        "size": f"{width}x{height}",
        "clipped_buttons": len(clipped),
        "card_overlaps": len(overlaps),
        "horizontal_scroll": horizontal_scroll,
        "vertical_scroll": vertical_scroll,
    }
    state["report"].append(row)
    print(
        f"{width}x{height}: clipped={len(clipped)} overlaps={len(overlaps)} "
        f"hscroll={horizontal_scroll} vscroll={vertical_scroll} shot={path.stat().st_size}",
        clipped[:5],
    )
    state["index"] += 1
    if state["index"] < len(SIZES):
        QTimer.singleShot(900, step)
    else:
        _finish()


def _finish() -> None:
    print("\nSUMMARY")
    for row in state["report"]:
        print(row)
    state["app"].quit()


def main() -> int:
    original = QApplication.exec

    def patched():
        QTimer.singleShot(6000, boot)
        return original()

    QApplication.exec = staticmethod(patched)
    from hellsaiz_pc_ai.app.desktop import main as desktop_main

    return desktop_main()


if __name__ == "__main__":
    raise SystemExit(main())
