"""Shared test setup.

Qt tests must run headless everywhere: the CI runners have no display, and the
Windows runner must not depend on an interactive session. Individual modules may
still set the variable themselves; this only fills the gap before the first Qt
import.
"""

from __future__ import annotations

import gc
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def stop_running_threads() -> None:
    """Join Qt threads the tests started but did not stop.

    A ``QThread`` destroyed while its thread is still running makes Qt fast-fail
    the whole process (0xC0000409) after pytest printed a green summary — which
    is exactly how the Windows CI step "passed" and still exited non-zero. The
    product stops its own workers on ``aboutToQuit``; tests never quit the app,
    so the session teardown does it for them.
    """
    try:
        from PySide6.QtCore import QThread
    except Exception:  # noqa: BLE001 - Qt is optional for the pure test groups
        return
    for obj in gc.get_objects():
        try:
            if not isinstance(obj, QThread) or not obj.isRunning():
                continue
            stop = getattr(obj, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:  # noqa: BLE001 - best effort per thread
                    pass
            obj.quit()
            obj.wait(3000)
        except Exception:  # noqa: BLE001 - deleted C++ side, foreign object, etc.
            continue


@pytest.fixture(scope="session", autouse=True)
def _join_leftover_qt_threads():
    yield
    stop_running_threads()
