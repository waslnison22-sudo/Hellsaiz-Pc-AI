"""Screen reading: capture the screen and extract text with the local OCR engine.

Used by the «прочитай экран» command and the mini-AI window. Everything stays
local: the PNG lives in memory unless the caller asks to keep it on disk.
"""

from __future__ import annotations

import io
import tempfile
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 1800


@dataclass(frozen=True)
class ScreenReadResult:
    text: str
    error: str = ""
    image_path: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.text) and not self.error


def capture_png(monitor_index: int = 0) -> bytes:
    """Screenshot the chosen monitor into PNG bytes (mss, no Qt)."""
    try:
        import mss
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - vision extra
        raise RuntimeError(
            'Захват экрана требует extras: pip install -e ".[vision]"'
        ) from exc
    with mss.mss() as grabber:
        monitors = grabber.monitors
        index = monitor_index if 0 <= monitor_index < len(monitors) else 0
        shot = grabber.grab(monitors[index])
        image = Image.frombytes("RGB", shot.size, shot.rgb)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()


def _ocr_png(png: bytes) -> str:
    try:
        import numpy as np
        from PIL import Image
        from rapidocr import RapidOCR
    except ImportError as exc:  # pragma: no cover - vision extra
        raise RuntimeError(
            'OCR требует extras: pip install -e ".[vision]"'
        ) from exc
    image = Image.open(io.BytesIO(png)).convert("RGB")
    engine = RapidOCR()
    result = engine(np.array(image))
    lines: list[str] = []
    payload = getattr(result, "txts", None)
    if payload:
        lines = [str(item) for item in payload]
    else:
        for entry in getattr(result, "result", None) or []:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                lines.append(str(entry[1]))
    return "\n".join(line.strip() for line in lines if str(line).strip())


def read_screen(keep_image: bool = False, monitor_index: int = 0) -> ScreenReadResult:
    """Capture + OCR; errors are returned as human readable text, never raised."""
    try:
        png = capture_png(monitor_index)
    except RuntimeError as exc:
        return ScreenReadResult(text="", error=str(exc))
    try:
        text = _ocr_png(png)
    except RuntimeError as exc:
        return ScreenReadResult(text="", error=str(exc))
    except Exception as exc:  # noqa: BLE001 - OCR internals vary
        return ScreenReadResult(text="", error=f"OCR не сработал: {exc}")
    path = ""
    if keep_image:
        target = Path(tempfile.gettempdir()) / "hellsaiz-screen.png"
        target.write_bytes(png)
        path = str(target)
    if not text.strip():
        return ScreenReadResult(
            text="", error="На экране не найден текст", image_path=path
        )
    return ScreenReadResult(text=text[:MAX_CHARS], image_path=path)


def format_answer(result: ScreenReadResult) -> str:
    """Chat-friendly answer for the screen reading command."""
    if result.error:
        return f"Не получилось прочитать экран: {result.error}."
    lines = [line for line in result.text.splitlines() if line.strip()]
    if not lines:
        return "На экране не найден текст."
    head = "\n".join(f"• {line}" for line in lines[:12])
    tail = ""
    if len(lines) > 12:
        tail = f"\n…и ещё {len(lines) - 12} строк."
    return f"На экране распознано {len(lines)} строк:\n{head}{tail}"
