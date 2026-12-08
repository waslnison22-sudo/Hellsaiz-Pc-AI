"""HUD FX performance probe: transition frame rate, RSS/thread growth, cold start.

Runs the real application offscreen. Every measurement runs in a fresh child
process so ``HELLSAIZ_FX_PROFILE`` and the startup timing are honest.

Usage::

    python scripts/fx_perf.py                    # fps + rss + startup
    python scripts/fx_perf.py --mode fps
    python scripts/fx_perf.py --mode startup --pythonpath C:\\Hellsaiz-agent-baseline\\src

Writes ``dist/fx_perf.json`` and prints a table.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RESULTS = REPO_ROOT / "dist" / "fx_perf.json"
FADE_WINDOW_MS = 320
CYCLES_DEFAULT = 40


# --------------------------------------------------------------------------- child
def child_main(args: argparse.Namespace) -> int:
    if args.pythonpath:
        sys.path.insert(0, args.pythonpath)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["HELLSAIZ_FX_PROFILE"] = args.profile
    os.environ["HELLSAIZ_REDUCE_MOTION"] = "0"

    from PySide6.QtCore import QEvent, QObject, QTimer
    from PySide6.QtWidgets import QApplication, QMainWindow

    import psutil

    state: dict = {"started": time.monotonic(), "paints": 0, "stamps": [], "result": {}}

    class PaintCounter(QObject):
        def eventFilter(self, watched, event):  # noqa: N802 - Qt naming
            if event.type() == QEvent.Type.Paint:
                state["paints"] += 1
                state["stamps"].append(time.monotonic())
            return False

    counter = PaintCounter()

    def run_loop(milliseconds: int, then) -> None:
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        QTimer.singleShot(milliseconds, loop.quit)
        loop.exec()
        then()

    def measure_fps(window, shell) -> None:
        home = shell.page_widget("home")
        other = "settings" if shell.current_key() != "settings" else "chat"
        samples: list[float] = []
        frame_counts: list[int] = []

        def rep(index: int = 0) -> None:
            if index >= 3:
                state["result"]["fps"] = {
                    "samples": [round(value, 1) for value in samples],
                    "median": round(statistics.median(samples), 1) if samples else 0.0,
                    "paints": frame_counts,
                }
                finish()
                return
            shell.select(other)
            window.repaint()
            state["paints"] = 0
            state["stamps"] = []
            shell.select("home")

            def after() -> None:
                # Divide by the observed paint interval, not by the measurement
                # window: the fade is shorter than the window, so a fixed divisor
                # would understate the frame rate.
                stamps = list(state["stamps"])
                # Only real animation frames count: sparse repaints (profile off,
                # or a single switch repaint) must not be reported as "fps".
                intervals = [
                    (later - earlier)
                    for earlier, later in zip(stamps, stamps[1:], strict=False)
                    if 0 < (later - earlier) <= 0.1
                ]
                frame_counts.append(len(stamps))
                if len(intervals) >= 3:
                    samples.append(1.0 / statistics.median(intervals))
                QTimer.singleShot(120, lambda: rep(index + 1))

            run_loop(FADE_WINDOW_MS, after)

        home.installEventFilter(counter)
        rep()

    def measure_rss(window, shell) -> None:
        process = psutil.Process()
        rss_before = process.memory_info().rss / (1024 * 1024)
        threads_before = process.num_threads()
        keys = [key for key in shell.page_keys() if key != "chat"]
        for index in range(args.cycles):
            shell.select(keys[index % len(keys)])
            QApplication.instance().processEvents()
        for _ in range(5):
            QApplication.instance().processEvents()
        time.sleep(0.4)
        rss_after = process.memory_info().rss / (1024 * 1024)
        state["result"]["rss"] = {
            "cycles": args.cycles,
            "rss_before_mb": round(rss_before, 1),
            "rss_after_mb": round(rss_after, 1),
            "rss_delta_mb": round(rss_after - rss_before, 1),
            "threads_before": threads_before,
            "threads_after": process.num_threads(),
            "thread_delta": process.num_threads() - threads_before,
        }
        finish()

    def finish() -> None:
        app = QApplication.instance()
        state["result"]["profile"] = args.profile
        state["result"]["startup_seconds"] = round(
            state.get("boot_seconds", time.monotonic() - state["started"]), 2
        )
        print("FXPERF " + json.dumps(state["result"]))
        app.quit()

    def boot(attempt: int = 0) -> None:
        app = QApplication.instance()
        window = next(
            (w for w in app.topLevelWidgets() if isinstance(w, QMainWindow) and w.isVisible()),
            None,
        )
        if window is None:
            if attempt > 400:
                print("FXPERF " + json.dumps({"error": "no window"}))
                app.quit()
                return
            # 50 ms polling keeps the startup measurement honest (a 500 ms poll
            # would quantise the result).
            QTimer.singleShot(50, lambda: boot(attempt + 1))
            return
        state["boot_seconds"] = time.monotonic() - state["started"]
        from hellsaiz_pc_ai.app.hud2.shell import HudShell

        shell = window.findChild(HudShell)
        if shell is None:
            print("FXPERF " + json.dumps({"error": "no shell"}))
            app.quit()
            return
        window.resize(1366, 768)
        app.processEvents()
        if args.mode == "fps":
            QTimer.singleShot(300, lambda: measure_fps(window, shell))
        elif args.mode == "rss":
            QTimer.singleShot(300, lambda: measure_rss(window, shell))
        else:
            finish()

    original_exec = QApplication.exec

    def patched_exec():
        QTimer.singleShot(300, boot)
        return original_exec()

    QApplication.exec = staticmethod(patched_exec)
    try:
        from hellsaiz_pc_ai.app.desktop import main as desktop_main

        desktop_main()
    finally:
        QApplication.exec = original_exec
    return 0


# --------------------------------------------------------------------------- parent
def run_child(mode: str, profile: str, cycles: int, pythonpath: str = "") -> dict:
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--child",
        "--mode",
        mode,
        "--profile",
        profile,
        "--cycles",
        str(cycles),
    ]
    if pythonpath:
        command += ["--pythonpath", pythonpath]
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    if os.environ.get("FXPERF_PLUGINS_OFF"):
        env["HELLSAIZ_PLUGINS"] = "0"
    else:
        env.pop("HELLSAIZ_PLUGINS", None)
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True, timeout=900, env=env)
    elapsed = time.monotonic() - started
    for line in result.stdout.splitlines():
        if line.startswith("FXPERF "):
            payload = json.loads(line[len("FXPERF "):])
            payload["wall_seconds"] = round(elapsed, 1)
            return payload
    return {"error": "no result", "stderr": (result.stderr or "")[-1200:], "mode": mode}


def main() -> int:
    parser = argparse.ArgumentParser(description="HUD FX performance probe")
    parser.add_argument("--mode", default="all", choices=["all", "fps", "rss", "startup", "child"])
    parser.add_argument("--profile", default="standard")
    parser.add_argument("--cycles", type=int, default=CYCLES_DEFAULT)
    parser.add_argument("--startup-repeats", type=int, default=3)
    parser.add_argument("--pythonpath", default="")
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.child or args.mode == "child":
        return child_main(args)

    report: dict = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "fps": {}, "rss": {},
                    "startup": {}}
    if args.mode in ("all", "fps"):
        for profile in ("off", "standard", "rich"):
            print(f"fps: profile={profile} …", flush=True)
            report["fps"][profile] = run_child("fps", profile, 3)
    if args.mode in ("all", "rss"):
        for profile in ("standard", "off"):
            print(f"rss: profile={profile} …", flush=True)
            report["rss"][profile] = run_child("rss", profile, args.cycles)
    if args.mode in ("all", "startup"):
        baseline = args.pythonpath
        repeats = max(1, int(getattr(args, "startup_repeats", 3)))
        for label, path in (("current", ""), ("baseline", baseline)):
            if label == "baseline" and not path:
                continue
            print(f"startup: {label} …", flush=True)
            samples = [
                run_child("startup", "standard", 3, path) for _ in range(repeats)
            ]
            values = [
                float(sample.get("startup_seconds") or 0.0)
                for sample in samples
                if sample.get("startup_seconds")
            ]
            report["startup"][label] = {
                "samples": [round(value, 2) for value in values],
                "median_seconds": round(statistics.median(values), 2) if values else 0.0,
            }

    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"report: {RESULTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
