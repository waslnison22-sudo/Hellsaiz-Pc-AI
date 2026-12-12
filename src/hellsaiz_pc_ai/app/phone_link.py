"""Phone ↔ PC link: a local web HUD for controlling the assistant.

The desktop starts a token-protected HTTP server on the local network. A phone on
the same Wi-Fi opens the address in a browser and gets a compact HUD: live status,
now playing with progress, quick commands, recent chat and volume/media controls.
Nothing leaves the LAN; every request needs the per-session token.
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

QUICK_COMMANDS = (
    ("Погода", "какая погода?"),
    ("Проверь ПК", "проверь компьютер"),
    ("Скриншот", "прочитай экран"),
    ("Блокнот", "открой блокнот"),
)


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
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Hellsaiz — HUD</title>
<style>
:root {{ color-scheme: dark; --accent:#9BE1FF; --text:#fff; --soft:#C7CDD4; --muted:#7C848D;
  --glass:rgba(255,255,255,.055); --line:rgba(255,255,255,.11); }}
* {{ box-sizing:border-box; }}
body {{ margin:0; min-height:100vh; background:
  radial-gradient(120% 60% at 20% -10%, rgba(155,225,255,.14), transparent 60%), #000;
  color:var(--text); font:15px/1.45 "Segoe UI Variable Text","Segoe UI",sans-serif;
  display:flex; justify-content:center; padding:max(16px, env(safe-area-inset-top)) 16px 22px; }}
.wrap {{ width:100%; max-width:560px; }}
.top {{ display:flex; align-items:center; gap:10px; margin:2px 0 14px; }}
.mark {{ width:38px; height:38px; border-radius:13px; background:linear-gradient(135deg,#BFEEFF,#5FB6E6);
  color:#021018; font-weight:800; display:flex; align-items:center; justify-content:center; font-size:17px; }}
h1 {{ font-size:17px; margin:0; font-weight:750; }}
.sub {{ color:var(--muted); font-size:11.5px; }}
.dot {{ width:8px; height:8px; border-radius:50%; background:#6EE7B7; box-shadow:0 0 8px #6EE7B7; }}
.card {{ background:var(--glass); border:1px solid var(--line); border-radius:20px; padding:16px;
  margin-bottom:12px; backdrop-filter:blur(14px); }}
.kicker {{ color:var(--muted); font-size:11px; font-weight:700; letter-spacing:.7px; text-transform:uppercase; margin-bottom:8px; }}
.stats {{ display:grid; grid-template-columns:1fr 1fr 1fr; gap:8px; }}
.stat {{ background:rgba(255,255,255,.035); border:1px solid rgba(255,255,255,.06); border-radius:14px; padding:10px; }}
.stat span {{ display:block; color:var(--muted); font-size:10.5px; margin-bottom:2px; }}
.stat b {{ font-size:15px; font-weight:700; }}
.now {{ display:flex; align-items:center; gap:12px; }}
.cover {{ width:54px; height:54px; border-radius:14px; background:rgba(255,255,255,.07);
  display:flex; align-items:center; justify-content:center; font-size:22px; color:var(--soft); flex:0 0 auto; }}
.track {{ font-weight:700; font-size:14.5px; line-height:1.3; }}
.artist {{ color:var(--soft); font-size:12px; }}
.bar {{ height:4px; background:rgba(255,255,255,.09); border-radius:2px; margin:12px 0 6px; overflow:hidden; }}
.bar i {{ display:block; height:100%; width:0%; background:var(--accent); border-radius:2px; transition:width .4s linear; }}
.times {{ display:flex; justify-content:space-between; color:var(--muted); font-size:10.5px; }}
.media {{ display:flex; gap:8px; margin-top:12px; }}
button {{ font:inherit; cursor:pointer; border-radius:14px; border:1px solid transparent; padding:11px 14px;
  background:rgba(255,255,255,.08); color:var(--text); font-weight:650; font-size:13.5px; }}
button:active {{ transform:scale(.98); }}
button.primary {{ background:var(--accent); color:#021018; }}
button.ghost {{ background:rgba(255,255,255,.06); border-color:var(--line); }}
.media button {{ flex:1; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }}
form {{ display:flex; gap:8px; margin-top:10px; }}
input[type=text] {{ flex:1; min-width:0; background:rgba(255,255,255,.07); border:1px solid var(--line);
  color:var(--text); border-radius:14px; padding:12px 14px; font:inherit; font-size:15px; }}
input[type=range] {{ width:100%; accent-color:var(--accent); }}
.feed {{ display:flex; flex-direction:column; gap:8px; }}
.msg {{ max-width:92%; padding:10px 12px; border-radius:15px; font-size:13.5px; line-height:1.4; }}
.msg.user {{ align-self:flex-end; background:var(--accent); color:#021018; }}
.msg.assistant {{ align-self:flex-start; background:rgba(255,255,255,.06); border:1px solid var(--line); }}
.msg .who {{ display:block; font-size:10px; opacity:.6; margin-bottom:2px; }}
.empty {{ color:var(--muted); font-size:12.5px; }}
#toast {{ position:fixed; left:50%; bottom:18px; transform:translateX(-50%) translateY(20px);
  background:rgba(20,22,26,.96); border:1px solid var(--line); color:#fff; border-radius:12px;
  padding:9px 14px; font-size:12.5px; opacity:0; pointer-events:none; transition:.2s; max-width:90vw; }}
#toast.show {{ opacity:1; transform:translateX(-50%) translateY(0); }}
</style></head>
<body><div class="wrap">
  <div class="top">
    <div class="mark">H</div>
    <div style="flex:1">
      <h1>Hellsaiz</h1>
      <div class="sub">связь с ПК · токен {token}</div>
    </div>
    <div class="dot" id="dot"></div>
  </div>

  <div class="card">
    <div class="kicker">Состояние</div>
    <div class="stats">
      <div class="stat"><span>Ассистент</span><b id="state">{state}</b></div>
      <div class="stat"><span>CPU</span><b id="cpu">{cpu}</b></div>
      <div class="stat"><span>RAM</span><b id="ram">{ram}</b></div>
    </div>
  </div>

  <div class="card">
    <div class="kicker">Плеер</div>
    <div class="now">
      <div class="cover" id="cover">♪</div>
      <div style="min-width:0">
        <div class="track" id="track">{track}</div>
        <div class="artist" id="artist">{artist}</div>
      </div>
    </div>
    <div class="bar"><i id="progress"></i></div>
    <div class="times"><span id="pos">0:00</span><span id="dur">0:00</span></div>
    <div class="media">
      <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
        <input type="hidden" name="action" value="back"><button class="ghost">⏮</button></form>
      <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
        <input type="hidden" name="action" value="toggle"><button class="primary">⏯</button></form>
      <form method="post" action="/media"><input type="hidden" name="t" value="{token}">
        <input type="hidden" name="action" value="next"><button class="ghost">⏭</button></form>
    </div>
  </div>

  <div class="card">
    <div class="kicker">Громкость ПК</div>
    <input type="range" id="volume" min="0" max="100" value="{volume}" oninput="setVolume(this.value)">
    <div class="times"><span>тише</span><span id="volumeLabel">{volume}%</span><span>громче</span></div>
  </div>

  <div class="card">
    <div class="kicker">Быстрые команды</div>
    <div class="grid">
      {quick_buttons}
    </div>
  </div>

  <div class="card">
    <div class="kicker">Команда</div>
    <form method="post" action="/command">
      <input type="hidden" name="t" value="{token}">
      <input type="text" name="text" placeholder="например, какая погода?" enterkeyhint="send">
      <button class="primary">➤</button>
    </form>
  </div>

  <div class="card">
    <div class="kicker">Последние сообщения</div>
    <div class="feed" id="feed">{feed}</div>
  </div>

  <div class="sub" style="text-align:center">Страница работает только в вашей сети · обновлено <span id="updated">{updated}</span></div>
</div>
<div id="toast"></div>
<script>
function toast(text) {{
  const el = document.getElementById('toast');
  el.textContent = text; el.classList.add('show');
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove('show'), 2200);
}}
function fmt(seconds) {{
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}}
async function refresh() {{
  try {{
    const r = await fetch('/status.json?t={token}', {{cache:'no-store'}});
    if (!r.ok) throw new Error('http ' + r.status);
    const s = await r.json();
    const set = (id, v) => {{ const el = document.getElementById(id); if (el && v !== undefined) el.textContent = v; }};
    set('state', s.state); set('cpu', s.cpu); set('ram', s.ram);
    set('track', s.track || 'Плеер не запущен');
    set('artist', s.artist || '');
    set('pos', fmt(s.position)); set('dur', fmt(s.duration));
    const pct = s.duration > 0 ? Math.min(100, 100 * s.position / s.duration) : 0;
    document.getElementById('progress').style.width = pct + '%';
    document.getElementById('volume').value = s.volume ?? 0;
    set('volumeLabel', (s.volume ?? 0) + '%');
    set('updated', s.updated || '');
    document.getElementById('dot').style.background = '#6EE7B7';
    const feed = document.getElementById('feed');
    if (Array.isArray(s.messages)) {{
      feed.innerHTML = '';
      if (!s.messages.length) {{
        feed.innerHTML = '<div class="empty">Пока пусто — отправь первую команду.</div>';
      }} else {{
        for (const m of s.messages) {{
          const div = document.createElement('div');
          div.className = 'msg ' + (m.role === 'user' ? 'user' : 'assistant');
          const who = document.createElement('span'); who.className = 'who';
          who.textContent = m.role === 'user' ? 'вы' : 'Hellsaiz';
          div.appendChild(who);
          div.appendChild(document.createTextNode(m.text || ''));
          feed.appendChild(div);
        }}
      }}
    }}
  }} catch (e) {{
    document.getElementById('dot').style.background = '#FF8E86';
    document.getElementById('state').textContent = 'нет связи';
  }}
}}
async function setVolume(value) {{
  document.getElementById('volumeLabel').textContent = value + '%';
  const body = new URLSearchParams({{t: '{token}', percent: value}});
  try {{ await fetch('/volume', {{method:'POST', body}}); }} catch (e) {{}}
}}
async function quick(text) {{
  const body = new URLSearchParams({{t: '{token}', text}});
  try {{
    const r = await fetch('/command', {{method:'POST', body}});
    toast(r.ok ? 'Отправлено: ' + text : 'Не отправлено');
    setTimeout(refresh, 400);
  }} catch (e) {{ toast('нет связи'); }}
}}
setInterval(refresh, 2500); refresh();
</script></body></html>"""


class _Hooks:
    """Plain callable holders.

    Functions assigned directly to a class attribute become methods and receive
    ``self`` when accessed through an instance — that silently broke every phone
    callback with a TypeError. A holder object is not a descriptor, so the
    callables keep their signatures.
    """

    def __init__(
        self,
        *,
        command: Callable[[str], None] | None = None,
        media: Callable[[str], None] | None = None,
        volume: Callable[[int], None] | None = None,
        status: Callable[[], dict[str, object]] | None = None,
    ) -> None:
        self.command = command
        self.media = media
        self.volume = volume
        self.status = status


class _Handler(BaseHTTPRequestHandler):
    server_version = "HellsaizLink/1.1"
    token = ""
    hooks = _Hooks()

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

    def _status(self) -> dict[str, object]:
        hooks = self.hooks
        try:
            return dict(hooks.status() if hooks.status else {})
        except Exception:  # noqa: BLE001 - status is best effort
            logging.debug("phone link status provider failed", exc_info=True)
            return {}

    def _quick_buttons(self) -> str:
        buttons = []
        for label, command in QUICK_COMMANDS:
            safe_command = html.escape(command, quote=True)
            buttons.append(
                '<button class="ghost" onclick="quick(\'' + safe_command + '\')">'
                + html.escape(label)
                + "</button>"
            )
        return "".join(buttons)

    def _feed_html(self, messages: object) -> str:
        if not isinstance(messages, list) or not messages:
            return '<div class="empty">Пока пусто — отправь первую команду.</div>'
        parts = []
        for item in messages:
            if not isinstance(item, dict):
                continue
            role = "user" if item.get("role") == "user" else "assistant"
            text = html.escape(str(item.get("text") or ""))
            who = "вы" if role == "user" else "Hellsaiz"
            parts.append(
                f'<div class="msg {role}"><span class="who">{who}</span>{text}</div>'
            )
        return "".join(parts) or '<div class="empty">Пока пусто.</div>'

    def _page(self, token: str, message: str = "") -> bytes:
        status = self._status()
        page = _PAGE.format(
            token=html.escape(token),
            state=html.escape(str(status.get("state", "—"))),
            cpu=html.escape(str(status.get("cpu", "—"))),
            ram=html.escape(str(status.get("ram", "—"))),
            track=html.escape(str(status.get("track", "Плеер не запущен"))),
            artist=html.escape(str(status.get("artist", ""))),
            volume=int(status.get("volume") or 0),
            updated=html.escape(str(status.get("updated", ""))),
            quick_buttons=self._quick_buttons(),
            feed=self._feed_html(status.get("messages")),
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
                self._send(HTTPStatus.BAD_REQUEST, b"empty command")
                return
            if self.hooks.command is not None:
                try:
                    self.hooks.command(text)
                except Exception:  # noqa: BLE001 - report, never crash the server
                    logging.exception("phone link command failed")
            self._send(HTTPStatus.OK, self._page(token, f"Отправлено: {text}"))
            return
        if parsed.path == "/media":
            action = (form.get("action") or [""])[0]
            if action in {"back", "toggle", "next"} and self.hooks.media is not None:
                try:
                    self.hooks.media(action)
                except Exception:  # noqa: BLE001
                    logging.exception("phone link media command failed")
            self._send(HTTPStatus.OK, self._page(token, "Готово"))
            return
        if parsed.path == "/volume":
            try:
                percent = max(0, min(100, int((form.get("percent") or ["0"])[0])))
            except ValueError:
                percent = 0
            if self.hooks.volume is not None:
                try:
                    self.hooks.volume(percent)
                except Exception:  # noqa: BLE001
                    logging.exception("phone link volume command failed")
            self._send(HTTPStatus.OK, b'{"ok": true}', "application/json; charset=utf-8")
            return
        self._send(HTTPStatus.NOT_FOUND, b"Not found")


class PhoneLinkServer:
    """Threaded LAN server; start()/stop() are idempotent."""

    def __init__(
        self,
        *,
        on_command: Callable[[str], None] | None = None,
        on_media: Callable[[str], None] | None = None,
        on_volume: Callable[[int], None] | None = None,
        status_provider: Callable[[], dict[str, object]] | None = None,
        port: int = DEFAULT_PORT,
    ) -> None:
        self.token = new_token()
        self.port = port
        self._on_command = on_command
        self._on_media = on_media
        self._on_volume = on_volume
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
        handler.hooks = _Hooks(
            command=self._on_command,
            media=self._on_media,
            volume=self._on_volume,
            status=self._status_provider,
        )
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
