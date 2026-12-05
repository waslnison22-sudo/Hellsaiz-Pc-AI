"""Resolution sweep: detect clipped buttons at 1024x700, 1280x800 and 1440x900."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPushButton

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
OUT = Path(os.environ["USERPROFILE"]) / "Downloads" / "ui_audit_full"
SIZES = [(1024, 700), (1280, 800), (1440, 900)]
state: dict = {}


def boot():
    app = QApplication.instance()
    main = next((w for w in app.topLevelWidgets() if type(w).__name__ == "QMainWindow"), None)
    if main is None:
        QTimer.singleShot(1000, boot)
        return
    main.show()
    app.processEvents()
    state.update(app=app, main=main, index=0)
    QTimer.singleShot(2000, step)


def step():
    app, main = state["app"], state["main"]
    width, height = SIZES[state["index"]]
    main.resize(width, height)
    app.processEvents()
    clipped = []
    for button in main.findChildren(QPushButton):
        if not button.isVisible() or button.width() <= 0 or not button.text().strip():
            continue
        if button.width() + 2 < button.sizeHint().width():
            clipped.append((button.text()[:24], button.width(), button.sizeHint().width()))
    path = OUT / f"resolve_{width}x{height}.png"
    main.grab().save(str(path))
    pills = [b.text() for b in main.findChildren(QPushButton) if b.objectName() == "navPill"]
    print(
        f"{width}x{height}: clipped={len(clipped)} pills={len(pills)} shot={path.stat().st_size}",
        clipped[:6],
    )
    state["index"] += 1
    if state["index"] < len(SIZES):
        QTimer.singleShot(900, step)
    else:
        QTimer.singleShot(200, app.quit)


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
