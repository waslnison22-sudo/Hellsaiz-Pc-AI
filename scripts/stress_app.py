"""Stress harness for Hellsaiz PC AI.

Two profiles:

* ``dev``   — runs the app in-process (offscreen), switches pages, opens the
  palette / history / agent panels repeatedly and reports RSS and thread deltas.
* ``frozen``— measures the installed build: N cold starts with a real window,
  then a clean shutdown; reports boot time, RSS after start and orphan processes.

Run: ``python scripts/stress_app.py --profile dev --cycles 40``
     ``python scripts/stress_app.py --profile frozen --cycles 5``
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "dist" / "stress_report.json"


# --------------------------------------------------------------------------- dev
def run_dev(cycles: int) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(REPO / "src"))
    import psutil
    from PySide6.QtWidgets import QApplication

    app = QApplication([])
    from hellsaiz_pc_ai.app.command_palette import CommandPalette
    from hellsaiz_pc_ai.app.dashboard_page import DashboardPage
    from hellsaiz_pc_ai.app.mini_ai import MiniAiWindow

    page = DashboardPage(reminder_store=type("S", (), {"list_pending": lambda self: []})())
    page.show()
    app.processEvents()
    process = psutil.Process()
    rss_before = process.memory_info().rss / (1024 * 1024)
    threads_before = process.num_threads()

    palette = CommandPalette()
    mini = MiniAiWindow(None, on_ask=lambda text: "ответ " + text)
    frames: list[int] = []
    for index in range(cycles):
        page.resize(960 + (index % 5) * 80, 700)
        app.processEvents()
        palette.set_actions([])
        palette.show()
        app.processEvents()
        palette.hide()
        mini.show()
        mini.input.setText(f"вопрос {index}")
        mini.ask()
        app.processEvents()
        mini.clear_feed()  # measure the app, not an ever-growing feed
        mini.hide()
        frames.append(index)
    for _ in range(5):
        app.processEvents()
    time.sleep(0.4)
    rss_after = process.memory_info().rss / (1024 * 1024)
    threads_after = process.num_threads()
    palette.deleteLater()
    mini.deleteLater()
    page.deleteLater()
    app.processEvents()
    return {
        "profile": "dev",
        "cycles": cycles,
        "rss_before_mb": round(rss_before, 1),
        "rss_after_mb": round(rss_after, 1),
        "rss_delta_mb": round(rss_after - rss_before, 1),
        "threads_before": threads_before,
        "threads_after": threads_after,
        "thread_delta": threads_after - threads_before,
        "frames": len(frames),
    }


# ------------------------------------------------------------------------ frozen
def _window_handle(pid: int) -> int | None:
    """Window handle by pid (frameless windows have no title)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                if buffer.value.strip() == "Hellsaiz PC AI":
                    found.append(int(hwnd))
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else None


def run_frozen(exe: Path, cycles: int) -> dict:
    import psutil

    # Single-instance app: stray copies would answer the launch and exit.
    for proc in psutil.process_iter(["name"]):
        if proc.info.get("name") == exe.name:
            try:
                proc.terminate()
                proc.wait(timeout=10)
            except psutil.Error:
                pass
    time.sleep(2)

    samples: list[dict] = []
    for _ in range(cycles):
        started = time.monotonic()
        process = subprocess.Popen([str(exe)])
        deadline = time.monotonic() + 60
        handle = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                break
            handle = _window_handle(process.pid)
            if handle:
                break
            time.sleep(0.4)
        boot_seconds = round(time.monotonic() - started, 2)
        rss = 0.0
        threads = 0
        if process.poll() is None:
            try:
                info = psutil.Process(process.pid)
                rss = round(info.memory_info().rss / (1024 * 1024), 1)
                threads = info.num_threads()
            except psutil.Error:
                pass
        alive = process.poll() is None
        if alive:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        samples.append(
            {
                "window": bool(handle),
                "boot_seconds": boot_seconds,
                "rss_mb": rss,
                "threads": threads,
                "alive_at_check": alive,
            }
        )
        time.sleep(1.5)
    leftovers = [
        proc.pid for proc in psutil.process_iter(["name"]) if proc.info.get("name") == exe.name
    ]
    ok = all(sample["window"] for sample in samples) and not leftovers
    return {
        "profile": "frozen",
        "exe": str(exe),
        "cycles": cycles,
        "samples": samples,
        "leftover_processes": leftovers,
        "ok": ok,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hellsaiz PC AI stress harness")
    parser.add_argument("--profile", choices=("dev", "frozen"), default="dev")
    parser.add_argument("--cycles", type=int, default=20)
    parser.add_argument(
        "--exe",
        type=Path,
        default=Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/HellsaizPC_AI/versions/0.6.1/HellsaizPC_AI.exe",
    )
    parser.add_argument("--json", action="store_true", help="print only the JSON report")
    parser.add_argument("--max-rss-delta", type=float, default=120.0)
    parser.add_argument("--max-thread-delta", type=int, default=8)
    args = parser.parse_args(argv)

    if args.profile == "dev":
        report = run_dev(max(1, args.cycles))
    else:
        if not args.exe.is_file():
            print(f"exe not found: {args.exe}", file=sys.stderr)
            return 2
        report = run_frozen(args.exe, max(1, args.cycles))

    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"\nreport saved: {RESULTS}")
    if (
        report.get("thread_delta", 0) > args.max_thread_delta
        or report.get("rss_delta_mb", 0) > args.max_rss_delta
    ):
        print(
            f"WARNING: growth above the threshold (rss {report.get('rss_delta_mb')} MB, "
            f"threads {report.get('thread_delta')})",
            file=sys.stderr,
        )
        return 1
    return 0 if report.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
