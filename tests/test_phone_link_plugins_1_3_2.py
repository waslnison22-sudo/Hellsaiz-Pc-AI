"""Regression tests for the phone link, mini pills and plugin connect flow."""

from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from hellsaiz_pc_ai.app.phone_link import PhoneLinkServer, local_ip, new_token


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_phone_link_ephemeral_port_and_token_guard() -> None:
    received: list[str] = []
    server = PhoneLinkServer(on_command=received.append, port=0)
    try:
        assert server.start() is True
        assert server.port > 0
        base = f"http://127.0.0.1:{server.port}"

        # no token → 403
        try:
            urllib.request.urlopen(f"{base}/", timeout=3)
            raise AssertionError("request without a token must be rejected")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403

        # page and status with the token
        with urllib.request.urlopen(f"{base}/?t={server.token}", timeout=3) as response:
            page = response.read().decode("utf-8")
        assert "Hellsaiz" in page and "Команда" in page
        with urllib.request.urlopen(f"{base}/status.json?t={server.token}", timeout=3) as response:
            assert response.status == 200

        # command posting reaches the callback
        body = urllib.parse.urlencode({"t": server.token, "text": "какая погода?"}).encode()
        with urllib.request.urlopen(f"{base}/command", data=body, timeout=3) as response:
            assert response.status == 200
        assert _wait_until(lambda: bool(received))
        assert received[0] == "какая погода?"
    finally:
        server.stop()
    assert server.running is False


def test_phone_link_token_is_readable_but_random() -> None:
    first, second = new_token(), new_token()
    assert first.isalnum() and len(first) == 6
    assert first != second or new_token() != new_token()
    assert local_ip()


def test_plugin_host_loads_and_toggles_builtin_hud_fx(tmp_path: Path) -> None:
    from hellsaiz_pc_ai.app.plugin_runtime import builtin_plugins_dir
    from hellsaiz_pc_ai.plugins.loader import PluginHost

    host = PluginHost(
        builtin_dir=builtin_plugins_dir(),
        user_dir=tmp_path / "user_plugins",
        state_path=tmp_path / "plugins.json",
        services={},
        app_version="test",
    )
    try:
        host.discover()
        host.load_all()
        rows = {row["slug"]: row for row in host.rows()}
        assert "hud-fx" in rows
        assert host.set_enabled("hud-fx", False) is True
        assert host.rows()
        assert host.set_enabled("hud-fx", True) is True
    finally:
        host.shutdown()
