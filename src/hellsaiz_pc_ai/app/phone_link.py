"""Phone ↔ PC link: a tiny local web page for controlling the assistant.

The desktop starts a token-protected HTTP server on the local network; a phone on
the same Wi-Fi opens the address in a browser, sees live status and can send text
commands plus media keys. No cloud, no accounts, nothing leaves the LAN.
"""

from __future__ import annotations

import html
import json
import logging
import secrets
import socket
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
DEFAULT_PORT = 8765
TOKEN_LENGTH = 6


def new_token() -> str:
    return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(TOKEN_LENGTH))


def local_ip() -> str:
    """Best-effort LAN IPv4 (never loopback unless there is no network)."""
    try:
        from psutil import net_if_addrs

        candidates: list[str] = []
        for addresses in net_if_addrs().values():
            for address in addresses:
                if address.family == socket.AF_INET and not address.address.startswith("127."):
                    candidates.append(address.address)
        for candidate in candidates:
            if candidate.startswith(("192.168.", "10.", "172.")):
                return candidate
        if candidates:
            return candidates[0]
    except Exception:  # noqa: BLE001 - network discovery is best effort
        logging.debug("LAN IPv4 discovery failed", exc_info=True)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.settimeout(0.4)
            probe.connect(("8.8.8.8", 80))
            return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"


_PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hellsaiz — связь с ПК</title>
<style>
:root {{ color-scheme: dark; }}
body {{ margin:0; min-height:100vh; background:#000; color:#fff;
  font:15px/1.45 "Segoe UI Variable Text", "Segoe UI", sans-serif;
  display:flex; justify-content:center; padding:18px; }}
.wrap {{ width:100%; max-width:520px; }}
.card {{ background:rgba(255,255,255,.05); border:1px solid rgba(255,255,255,.10);
  border-radius:20px; padding:18px; margin-bottom:14px; backdrop-filter:blur(8px); }}
.brand {{ display:flex; align-items:center; gap:10px; margin-bottom:14px; }}
.mark {{ width:36px;height:36px;border-radius:12px;background:linear-gradient(135deg,#BFEEFF,#5FB6E6);
  color:#021018; font-weight:800; display:flex;align-items:center;justify-content:center; }}
h1 {{ font-size:17px; margin:0; }}
.muted {{ color:#7C848D; font-size:12px; }}
.status {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:10px; }}
.stat {{ background:rgba(255,255,255,.04); border-radius:12px; padding:10px; }}
.stat b {{ display:block; font-size:16px; }}
form {{ display:flex; gap:8px; margin-top:12px; }}
input[type=text] {{ flex:1; background:rgba(255,255,255,.07); border:1px solid rgba(255,255,255,.14);
  color:#fff; border-radius:14px; padding:11px 14px; font-size:15px; }}
button {{ background:#9BE1FF; color:#021018; border:0; border-radius:14px;
  padding:11px 16px; font-weight:700; font-size:14px; }}
button.ghost {{ background:rgba(255,255,255,.08); color:#fff; }}
.media {{ display:flex; gap:8px; margin-top:10px; }}
.media button {{ flex:1; }}
#log {{ margin-top:10px; font-size:12px; color:#C7CDD4; min-height:16px; }}
</style></head>
<body><div class="wrap">
<div class="card">
  <div class="brand"><div class="mark">H</div>
    <div><h1>Hellsaiz</h1><div class="muted">связь с ПК по локальной сети</div></div></div>
  <div class="status">
    <div class="stat"><span class="muted">Состояние</span><b id="state">{state}</b></div>
    <div class="stat"><span class="muted">Музыка</span><b id="music">{music}</b></div>
    <div class="stat"><span class="muted">CPU</span><b id="cpu">{cpu}</b></div>
    <div class="stat"><span class="muted">RAM</span><b id="ram">{ram}</b></div>
  </div>
</div>
<div class="card">
  <h1>Команда</h1>
  <div class="muted">Напиши, что сделать — ответ появится в чате на ПК.</div>
  <form method="post" action="/command">
    <input type="hidden" name="t" value="{token}">
    <input type="text" name="text" placeholder="например, какая погода?" autofocus>
    <button type="submit">Отправить</button>
  </form>
  <div id="log">{message}</div>
</div>
<div class="card">
  <h1>Плеер</h1>
  <div class="muted" id="track">{track}</div>
  <div class="media">
    <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
      <input type="hidden" name="action" value="back"><button class="ghost">⏮</button></form>
    <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
      <input type="hidden" name="action" value="toggle"><button>⏯</button></form>
    <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
      <input type="hidden" name="action" value="next"><button class="ghost">⏭</button></form>
  </div>
</div>
<div class="muted">Страница живёт только в вашей сети. Токен доступа: {token}</div>
<script>
async function refresh() {{
  try {{
    const r = await fetch('/status.json?t={token}', {{cache:'no-store'}});
    if (!r.ok) return;
    const s = await r.json();
    document.getElementById('state').textContent = s.state || '—';
    document.getElementById('music').textContent = s.music || '—';
    document.getElementById('cpu').textContent = s.cpu || '—';
    document.getElementById('ram').textContent = s.ram || '—';
    document.getElementById('track').textContent = s.track || 'Плеер не запущен';
  }} catch (e) {{}}
}}
setInterval(refresh, 3000); refresh();
</script>
</div></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    server_version = "HellsaizLink/1.0"
    token = ""
    on_command: Callable[[str], None] | None = None
    on_media: Callable[[str], None] | None = None
    status_provider: Callable[[], dict[str, str]] | None = None

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - stdlib signature
        logging.debug("phone link: " + format, *args)

    # -- helpers ---------------------------------------------------------
    def _authorised(self, token: str | None) -> bool:
        return bool(token) and secrets.compare_digest(str(token), self.token)

    def _send(self, code: int, body: bytes, content_type: str = "text/html; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _status(self) -> dict[str, str]:
        try:
            return self.status_provider() if self.status_provider else {}
        except Exception:  # noqa: BLE001 - status is best effort
            logging.debug("phone link status provider failed", exc_info=True)
            return {}

    def _page(self, token: str, message: str = "") -> bytes:
        status = self._status()
        page = _PAGE.format(
            token=html.escape(token),
            state=html.escape(status.get("state", "—")),
            music=html.escape(status.get("music", "—")),
            cpu=html.escape(status.get("cpu", "—")),
            ram=html.escape(status.get("ram", "—")),
            track=html.escape(status.get("track", "Плеер не запущен")),
            message=html.escape(message),
        )
        return page.encode("utf-8")

    # -- routes ----------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802 - stdlib signature
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        token = (params.get("t") or [""])[0]
        if not self._authorised(token):
            self._send(HTTPStatus.FORBIDDEN, b"Access denied. Use the link with the token from the PC.")
            return
        if parsed.path == "/status.json":
            payload = json.dumps(self._status(), ensure_ascii=False).encode("utf-8")
            self._send(HTTPStatus.OK, payload, "application/json; charset=utf-8")
            return
        if parsed.path in {"/", "/index.html"}:
            self._send(HTTPStatus.OK, self._page(token))
            return
        self._send(HTTPStatus.NOT_FOUND, b"Not found")

    def do_POST(self) -> None:  # noqa: N802 - stdlib signature
        length = min(int(self.headers.get("Content-Length") or 0), 8192)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        form = parse_qs(raw)
        token = (form.get("t") or [""])[0]
        if not self._authorised(token):
            self._send(HTTPStatus.FORBIDDEN, b"Access denied")
            return
        parsed = urlparse(self.path)
        if parsed.path == "/command":
            text = " ".join((form.get("text") or [""])[0].split())[:500]
            if not text:
                self._send(HTTPStatus.BAD_REQUEST, self._page(token, "Пустая команда."))
                return
            if self.on_command is not None:
                try:
                    self.on_command(text)
                except Exception:  # noqa: BLE001 - report, never crash the server
                    logging.exception("phone link command failed")
            self._send(HTTPStatus.OK, self._page(token, f"Отправлено: {text}"))
            return
        if parsed.path == "/media":
            action = (form.get("action") or [""])[0]
            if action in {"back", "toggle", "next"} and self.on_media is not None:
                try:
                    self.on_media(action)
                except Exception:  # noqa: BLE001
                    logging.exception("phone link media command failed")
            self._send(HTTPStatus.OK, self._page(token, "Готово"))
            return
        self._send(HTTPStatus.NOT_FOUND, b"Not found")


class PhoneLinkServer:
    """Threaded LAN server; start()/stop() are idempotent."""

    def __init__(
        self,
        *,
        on_command: Callable[[str], None] | None = None,
        on_media: Callable[[str], None] | None = None,
        status_provider: Callable[[], dict[str, str]] | None = None,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.token = new_token()
        self.port = port
        self._on_command = on_command
        self._on_media = on_media
        self._status_provider = status_provider
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    def url(self) -> str:
        return f"http://{local_ip()}:{self.port}/?t={self.token}"

    def start(self) -> bool:
        if self.running:
            return True
        handler = type("_BoundHandler", (_Handler,), {})
        handler.token = self.token
        handler.on_command = self._on_command
        handler.on_media = self._on_media
        handler.status_provider = self._status_provider
        last_error: Exception | None = None
        for port in range(self.port, self.port + 10):
            try:
                server = ThreadingHTTPServer(("0.0.0.0", port), handler)
            except OSError as exc:
                last_error = exc
                continue
            server.daemon_threads = True
            # port=0 asks the OS for a free port; keep the real one for the URL
            self.port = int(server.server_address[1])
            self._server = server
            self._thread = threading.Thread(
                target=server.serve_forever,
                name="phone-link",
                daemon=True,
            )
            self._thread.start()
            logging.info("Phone link started on %s", self.url())
            return True
        logging.error("Phone link could not start: %s", last_error)
        return False

    def stop(self) -> None:
        server, thread = self._server, self._thread
        self._server = None
        self._thread = None
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
            except Exception:  # noqa: BLE001 - stopping is best effort
                logging.debug("Phone link shutdown failed", exc_info=True)
        if thread is not None:
            thread.join(timeout=2)
