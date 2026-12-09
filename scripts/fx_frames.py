"""HUD FX frame capture: PrintWindow across resolutions, scales and profiles.

``QWidget.grab()`` does not paint ``QGraphicsDropShadowEffect`` (and other
effects), so it is not evidence for HUD work. This harness runs the real
application and captures each window with the Win32 ``PrintWindow`` API
(``PW_RENDERFULLCONTENT``), which is what the HUD specification requires.

Usage::

    python scripts/fx_frames.py                 # full matrix
    python scripts/fx_frames.py --scales 1.0 --profiles standard
    python scripts/fx_frames.py --sizes 1366x768 --pages home chat

The parent process spawns one child per (scale, profile) so ``QT_SCALE_FACTOR``
is applied before ``QApplication`` is created. Each child boots the real app,
switches pages through ``HudShell.select`` and writes PNGs plus a JSON report
line. Everything lands in ``sources/plugin_hud_frames/``.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "sources" / "plugin_hud_frames"
SIZES = [(1024, 768), (1280, 720), (1366, 768), (1600, 900), (1920, 1080)]
PAGES = ("home", "chat", "settings")
PROFILES = ("off", "subtle", "standard", "rich")
PW_RENDERFULLCONTENT = 0x00000002
TITLE = "Hellsaiz PC AI"


# --------------------------------------------------------------------------- win32
class _Rect(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


def window_size(hwnd: int) -> tuple[int, int]:
    rect = _Rect()
    ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    return max(1, rect.right - rect.left), max(1, rect.bottom - rect.top)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = _Rect()
    ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def visible_geometry(hwnd: int) -> tuple[int, int, float]:
    """Size of the window part that is actually on screen, plus the off-screen share.

    DWM does not composite the part of a window that lies outside the desktop, so
    PrintWindow returns black there. The verdict must be computed on the visible
    part, and the report must say how much was cut by the screen, not by the app.
    """
    left, top, right, bottom = window_rect(hwnd)
    screen_width = ctypes.windll.user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
    screen_height = ctypes.windll.user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
    origin_x = ctypes.windll.user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    origin_y = ctypes.windll.user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    width = max(1, right - left)
    height = max(1, bottom - top)
    visible_left = max(left, origin_x)
    visible_top = max(top, origin_y)
    visible_right = min(right, origin_x + screen_width)
    visible_bottom = min(bottom, origin_y + screen_height)
    visible_width = max(0, visible_right - visible_left)
    visible_height = max(0, visible_bottom - visible_top)
    offscreen = 1.0 - (visible_width * visible_height) / float(width * height)
    return visible_width, visible_height, round(max(0.0, offscreen), 3)


def capture_window(hwnd: int, path: Path | None = None):
    """Capture one window with PrintWindow; returns a QImage (may be null)."""
    from PySide6.QtGui import QImage

    width, height = window_size(hwnd)
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    window_dc = user32.GetWindowDC(wintypes.HWND(hwnd))
    mem_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(mem_dc, bitmap)
    ok = user32.PrintWindow(wintypes.HWND(hwnd), mem_dc, PW_RENDERFULLCONTENT)
    buffer = ctypes.create_string_buffer(width * height * 4)
    header = _BitmapInfoHeader()
    header.biSize = ctypes.sizeof(_BitmapInfoHeader)
    header.biWidth = width
    header.biHeight = -height
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer, ctypes.byref(header), 0)
    image = QImage(buffer.raw, width, height, QImage.Format.Format_RGB32).copy()
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(wintypes.HWND(hwnd), window_dc)
    if not ok:
        return QImage()
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(path))
    return image


def image_metrics(image) -> dict[str, float | bool]:
    """Cheap quality signals: is the frame real, and does it cover the window?"""
    if image.isNull():
        return {"ok": False, "blank": True, "mean": 0.0, "nonblack": 0.0}
    width, height = image.width(), image.height()
    step_x = max(1, width // 96)
    step_y = max(1, height // 96)
    total = 0
    nonblack = 0
    samples = 0
    unique: set[int] = set()
    for x in range(0, width, step_x):
        for y in range(0, height, step_y):
            colour = image.pixel(x, y)
            red = (colour >> 16) & 0xFF
            green = (colour >> 8) & 0xFF
            blue = colour & 0xFF
            total += red + green + blue
            samples += 1
            unique.add(colour)
            if red + green + blue > 24:
                nonblack += 1
    mean = total / max(1, samples * 3)
    nonblack_ratio = nonblack / max(1, samples)
    blank = len(unique) <= 2
    # A dark HUD page is legitimately mostly black: require real structure
    # (many distinct colours) instead of a brightness threshold.
    return {
        "ok": not blank and len(unique) >= 16 and nonblack_ratio > 0.02,
        "blank": blank,
        "mean": round(mean, 2),
        "nonblack": round(nonblack_ratio, 3),
        "distinct": len(unique),
        "width": width,
        "height": height,
    }


# --------------------------------------------------------------------------- child
def run_child(scale: float, profile: str, sizes: list[tuple[int, int]], pages: list[str],
              out_dir: Path, settle_ms: int) -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    os.environ["QT_SCALE_FACTOR"] = str(scale)
    os.environ["HELLSAIZ_FX_PROFILE"] = profile
    # A throwaway profile directory keeps frames deterministic (fresh history,
    # default theme) and never touches the owner's real settings.
    sandbox = Path(tempfile.mkdtemp(prefix=f"hellsaiz-frames-{profile}-{scale}-"))
    os.environ["LOCALAPPDATA"] = str(sandbox)

    frames: list[dict] = []

    def find_main():
        app = QApplication.instance()
        for widget in app.topLevelWidgets():
            if type(widget).__name__ == "QMainWindow" and widget.isVisible():
                return widget
        return None

    def boot(attempt: int = 0) -> None:
        app = QApplication.instance()
        window = find_main()
        if window is None:
            if attempt > 40:
                print(json.dumps({"frames": [], "error": "window did not appear"}))
                app.quit()
                return
            QTimer.singleShot(500, lambda: boot(attempt + 1))
            return
        window.show()
        app.processEvents()
        QTimer.singleShot(1200, lambda: start(app, window))

    def start(app, window) -> None:
        from hellsaiz_pc_ai.app.hud2.shell import HudShell

        shell = window.findChild(HudShell)
        if shell is None:
            for candidate in app.topLevelWidgets():
                shell = candidate.findChild(HudShell)
                if shell is not None:
                    break
        state = {"index": 0, "app": app, "window": window, "shell": shell}

        def step() -> None:
            if state["index"] >= len(sizes) * len(pages):
                app.quit()
                return
            size_index = state["index"] // len(pages)
            page_index = state["index"] % len(pages)
            width, height = sizes[size_index]
            page_key = pages[page_index]
            try:
                # Top-left placement: a centered window larger than the desktop
                # would be partly off-screen and DWM leaves that part black.
                window.move(0, 0)
                window.resize(width, height)
                app.processEvents()
                window.move(0, 0)
                if page_key == "toast":
                    from hellsaiz_pc_ai.app import fx_bridge

                    fx_bridge.notify("HUD FX: тосты работают", level="ok", msec=4000)
                elif page_key == "palette":
                    # The shell's search button is what the palette callback is
                    # wired to; clicking it opens the real command palette.
                    shell.search_button.click()
                elif page_key.startswith("settings-"):
                    # settings-<section>: open Настройки, then the named sub-tab.
                    shell.select("settings")
                    from hellsaiz_pc_ai.app.settings_sidebar import SettingsSidebar

                    section_names = {
                        "speech": "речь",
                        "appearance": "оформление",
                        "network": "сеть",
                        "files": "файлы",
                        "updates": "обновления",
                        "diagnostics": "диагностика",
                        "provider": "провайдер",
                        "plugins": "плагины",
                        "apps": "приложения",
                    }
                    slug = page_key.removeprefix("settings-").casefold()
                    wanted = section_names.get(slug, slug)
                    sidebar = window.findChild(SettingsSidebar)
                    if sidebar is not None:
                        for index in range(sidebar.count()):
                            if wanted in sidebar.tabText(index).casefold():
                                sidebar.setCurrentIndex(index)
                                break
                elif shell is not None:
                    shell.select(page_key)
                app.processEvents()
            except Exception as error:  # noqa: BLE001 - record and keep going
                frames.append({"error": str(error), "page": page_key, "size": [width, height]})
                state["index"] += 1
                QTimer.singleShot(50, step)
                return

            def after_settle() -> None:
                try:
                    from hellsaiz_pc_ai.app.command_palette import CommandPalette

                    target_widget = window
                    if page_key == "palette":
                        found = window.findChild(CommandPalette)
                        if found is not None and found.isVisible():
                            target_widget = found
                    # Force a full repaint first: after a resize DWM may still
                    # hold a stale surface and PrintWindow would return it.
                    target_widget.update()
                    app.processEvents()
                    target_widget.repaint()
                    app.processEvents()
                    hwnd = int(target_widget.winId())
                    target = out_dir / f"{width}x{height}_{page_key}.png"
                    image = capture_window(hwnd, target)
                    visible_width, visible_height, offscreen = visible_geometry(hwnd)
                    if not image.isNull() and 0.0 < offscreen < 1.0:
                        cropped = image.copy(0, 0, min(visible_width, image.width()),
                                             min(visible_height, image.height()))
                        verdict = image_metrics(cropped)
                    else:
                        verdict = image_metrics(image)
                    metrics = dict(verdict)
                    metrics["offscreen"] = offscreen
                    metrics["width"] = image.width()
                    metrics["height"] = image.height()
                    frames.append(
                        {
                            "scale": scale,
                            "profile": profile,
                            "size": f"{width}x{height}",
                            "page": page_key,
                            "file": str(target.relative_to(out_dir.parent.parent)),
                            **metrics,
                        }
                    )
                    if page_key == "palette":
                        found.hide()
                except Exception as error:  # noqa: BLE001
                    frames.append(
                        {"error": str(error), "page": page_key, "size": f"{width}x{height}"}
                    )
                state["index"] += 1
                QTimer.singleShot(60, step)

            QTimer.singleShot(settle_ms, after_settle)

        step()

    original_exec = QApplication.exec

    def patched_exec():
        QTimer.singleShot(2500, boot)
        return original_exec()

    QApplication.exec = staticmethod(patched_exec)
    try:
        from hellsaiz_pc_ai.app.desktop import main as desktop_main

        desktop_main()
    finally:
        QApplication.exec = original_exec
    print(json.dumps({"frames": frames, "sandbox": str(sandbox)}))
    return 0


# --------------------------------------------------------------------------- parent
def parse_sizes(values: list[str]) -> list[tuple[int, int]]:
    if not values:
        return list(SIZES)
    parsed = []
    for value in values:
        width, _, height = value.partition("x")
        parsed.append((int(width), int(height)))
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture HUD FX frames with PrintWindow")
    parser.add_argument("--scales", nargs="*", default=["1.0", "1.25", "1.5"])
    parser.add_argument("--profiles", nargs="*", default=list(PROFILES))
    parser.add_argument("--sizes", nargs="*", default=[])
    parser.add_argument("--pages", nargs="*", default=list(PAGES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--settle", type=int, default=700)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--child-scale", type=float, default=1.0, help=argparse.SUPPRESS)
    parser.add_argument("--child-profile", default="standard", help=argparse.SUPPRESS)
    args = parser.parse_args()

    out_root = Path(args.out)
    sizes = parse_sizes(args.sizes)
    pages = [page for page in args.pages if page]

    if args.child:
        profile_dir = out_root / f"scale{args.child_scale:g}" / args.child_profile
        return run_child(
            args.child_scale, args.child_profile, sizes, pages, profile_dir, args.settle
        )

    report: list[dict] = []
    started = time.time()
    for scale in [float(value) for value in args.scales]:
        for profile in args.profiles:
            profile_dir = out_root / f"scale{scale:g}" / profile
            profile_dir.mkdir(parents=True, exist_ok=True)
            command = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--child",
                "--child-scale",
                str(scale),
                "--child-profile",
                profile,
                "--out",
                str(out_root),
                "--settle",
                str(args.settle),
                "--pages",
                *pages,
                "--sizes",
                *[f"{width}x{height}" for width, height in sizes],
            ]
            print(f"== scale {scale:g} profile {profile}: {profile_dir}", flush=True)
            result = subprocess.run(command, capture_output=True, text=True, timeout=1800)
            try:
                (profile_dir / "child.log").write_text(
                    (result.stdout or "") + "\n--- stderr ---\n" + (result.stderr or ""),
                    encoding="utf-8",
                )
            except OSError:
                pass
            payload = None
            for line in reversed(result.stdout.splitlines()):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        payload = json.loads(line)
                    except ValueError:
                        payload = None
                    if payload is not None:
                        break
            if payload is None:
                print("   child failed:", (result.stderr or "")[-800:], flush=True)
                continue
            frames = payload.get("frames", [])
            bad = [frame for frame in frames if not frame.get("ok")]
            print(f"   frames={len(frames)} bad={len(bad)}", flush=True)
            report.extend(frames)

    report_path = out_root / "report.json"
    merged: dict[tuple, dict] = {}
    if report_path.is_file():
        try:
            previous = json.loads(report_path.read_text(encoding="utf-8"))
            for item in previous.get("items", []):
                key = (item.get("scale"), item.get("profile"), item.get("size"), item.get("page"))
                merged[key] = item
        except (ValueError, OSError):
            merged = {}
    for item in report:
        key = (item.get("scale"), item.get("profile"), item.get("size"), item.get("page"))
        merged[key] = item
    items = sorted(
        merged.values(),
        key=lambda item: (item.get("scale") or 0, item.get("profile") or "", item.get("size") or "",
                          item.get("page") or ""),
    )
    bad_total = [item for item in items if not item.get("ok")]
    summary = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "root": str(out_root),
        "frames": len(items),
        "bad": len(bad_total),
        "elapsed_seconds": round(time.time() - started, 1),
        "items": items,
    }
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nframes={len(items)} bad={len(bad_total)} in {summary['elapsed_seconds']}s")
    for item in bad_total[:10]:
        print("  bad:", item)
    print(f"report: {report_path}")
    return 0 if not bad_total else 1


if __name__ == "__main__":
    raise SystemExit(main())
