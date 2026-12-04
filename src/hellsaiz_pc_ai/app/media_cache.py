"""Last-known media track cache: the card survives player restarts.

SMTC loses the session when Yandex Music restarts, and an empty poll used to
blank the card. The last track is stored next to the other app data and restored
on startup with an age marker.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

CACHE_FILE = "media_last.json"
MAX_AGE_SECONDS = 6 * 60 * 60


@dataclass(frozen=True)
class CachedTrack:
    title: str = ""
    artist: str = ""
    status: str = ""
    position_seconds: float = 0.0
    duration_seconds: float = 0.0
    saved_at: float = 0.0

    @property
    def has_track(self) -> bool:
        return bool(self.title.strip())

    def display_line(self) -> str:
        if self.artist and self.title:
            return f"{self.artist} — {self.title}"
        return self.title


def cache_path(data_dir: Path) -> Path:
    return Path(data_dir) / CACHE_FILE


def save_track(path: Path, track: CachedTrack) -> None:
    if not track.has_track:
        return
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(track)
        payload["saved_at"] = time.time()
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        return


def load_track(path: Path, *, max_age_seconds: int = MAX_AGE_SECONDS) -> CachedTrack | None:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    try:
        saved_at = float(raw.get("saved_at") or 0.0)
    except (TypeError, ValueError):
        saved_at = 0.0
    # A missing timestamp means the file is untrusted: treat it as expired.
    if not saved_at or time.time() - saved_at > max_age_seconds:
        return None
    track = CachedTrack(
        title=str(raw.get("title") or ""),
        artist=str(raw.get("artist") or ""),
        status=str(raw.get("status") or ""),
        position_seconds=float(raw.get("position_seconds") or 0.0),
        duration_seconds=float(raw.get("duration_seconds") or 0.0),
        saved_at=saved_at,
    )
    return track if track.has_track else None


def clear(path: Path) -> None:
    try:
        Path(path).unlink(missing_ok=True)
    except OSError:
        pass
