"""1.3.4 regression tests: richer phone HUD and non-blocking mini chat."""

from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from hellsaiz_pc_ai.app.mini_ai import MiniAiWindow
from hellsaiz_pc_ai.app.phone_link import PhoneLinkServer


def _wait_until(predicate, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.03)
    return predicate()


def _post(url: str, data: dict[str, str]) -> int:
    body = urllib.parse.urlencode(data).encode()
    with urllib.request.urlopen(url, data=body, timeout=4) as response:
        return response.status


def test_phone_page_has_hud_sections_and_volume_control() -> None:
    volumes: list[int] = []
    server = PhoneLinkServer(port=0, on_volume=volumes.append)
    try:
        assert server.start() is True
        base = f"http://127.0.0.1:{server.port}"
        with urllib.request.urlopen(f"{base}/?t={server.token}", timeout=4) as response:
            page = response.read().decode("utf-8")
        assert "Плеер" in page and "Громкость ПК" in page
        assert "Быстрые команды" in page and "Последние сообщения" in page

        assert _post(f"{base}/volume", {"t": server.token, "percent": "42"}) == 200
        assert _wait_until(lambda: volumes == [42])

        # invalid volume is clamped instead of crashing
        _post(f"{base}/volume", {"t": server.token, "percent": "999"})
        assert _wait_until(lambda: volumes[-1] == 100)
    finally:
        server.stop()


def test_phone_status_payload_is_extended() -> None:
    def provider() -> dict[str, object]:
        return {
            "state": "играет",
            "cpu": "12%",
            "ram": "40%",
            "track": "Artist — Song",
            "artist": "Artist",
            "position": 30.0,
            "duration": 120.0,
            "volume": 55,
            "messages": [{"role": "user", "text": "привет"}, {"role": "assistant", "text": "ответ"}],
            "updated": "12:00:00",
        }

    server = PhoneLinkServer(port=0, status_provider=provider)
    try:
        assert server.start() is True
        import json

        with urllib.request.urlopen(
            f"http://127.0.0.1:{server.port}/status.json?t={server.token}", timeout=4
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
        assert payload["position"] == 30.0 and payload["duration"] == 120.0
        assert payload["volume"] == 55
        assert payload["messages"][1]["text"] == "ответ"
    finally:
        server.stop()


def test_mini_chat_answers_without_blocking_the_gui() -> None:
    app = QApplication.instance() or QApplication([])
    assert isinstance(app, QCoreApplication)

    def slow_ask(question: str) -> str:
        time.sleep(0.4)  # simulates a local LLM request
        return f"ответ на {question}"

    mini = MiniAiWindow(None, on_ask=slow_ask)
    try:
        mini.show()
        mini.input.setText("тест")
        started = time.monotonic()
        mini.ask()
        # ask() must return immediately: the model call lives in a worker thread
        assert time.monotonic() - started < 0.2
        assert mini._ask_thread is not None
        assert mini.send_button.isEnabled() is False
        app.processEvents()

        deadline = time.monotonic() + 5
        while mini._ask_thread is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.02)
        assert mini._ask_thread is None
        texts = [bubble.findChildren(type(mini.status)) for bubble in mini._bubbles]
        del texts  # geometry/pixels are not asserted; the answer text is:
        assert any("ответ на тест" in _bubble_text(bubble) for bubble in mini._bubbles)
        assert mini.send_button.isEnabled() is False  # input is empty again
    finally:
        mini.close()
        mini.deleteLater()
        app.processEvents()


def _bubble_text(widget) -> str:
    from PySide6.QtWidgets import QLabel

    return " ".join(label.text() for label in widget.findChildren(QLabel))
