"""Canonical playback state for the music card.

Qt-free on purpose: the Windows enum, the label mapping and the transient-miss
keeper are plain data, so they can be tested without a QApplication.

Windows.Media.Control.GlobalSystemMediaTransportControlsSessionPlaybackStatus:

    0 Closed, 1 Opened, 2 Changing, 3 Stopped, 4 Playing, 5 Paused

The old table shifted those by one (4 -> "пауза", 5 -> "играет"), which is
exactly why the card showed the play icon while music was playing and the pause
icon while it was paused.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: WinRT playback status value -> Russian label shown on the card.
PLAYBACK_LABELS: dict[int, str] = {
    0: "закрыто",
    1: "открыто",
    2: "меняется",
    3: "стоп",
    4: "играет",
    5: "пауза",
}

PLAYING_LABELS = frozenset({"играет", "playing"})
PAUSED_LABELS = frozenset({"пауза", "paused"})
STOPPED_LABELS = frozenset({"стоп", "stopped"})
CLOSED_LABELS = frozenset({"закрыто", "closed"})

UNKNOWN_LABEL = "неизвестно"

#: What the card actually prints: "стоп" alone reads like a button name.
DISPLAY_STATUS: dict[str, str] = {
    "играет": "играет",
    "пауза": "пауза",
    "стоп": "остановлено",
    "закрыто": "плеер закрыт",
    "открыто": "готов",
    "меняется": "переключается",
    "неизвестно": "—",
}


def display_status(raw: Any) -> str:
    """Friendly card label for a playback status."""
    return DISPLAY_STATUS.get(playback_label(raw), str(raw or "—"))


def _numeric(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(value)  # numeric strings and int-like enums
    except (TypeError, ValueError):
        pass
    inner = getattr(value, "value", None)
    if isinstance(inner, int) and not isinstance(inner, bool):
        return inner
    return None


def playback_label(raw: Any) -> str:
    """Normalise anything the SMTC API can return into one of our labels."""
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return UNKNOWN_LABEL
        lowered = text.casefold()
        if lowered in PLAYING_LABELS:
            return "играет"
        if lowered in PAUSED_LABELS:
            return "пауза"
        if lowered in STOPPED_LABELS:
            return "стоп"
        if lowered in CLOSED_LABELS:
            return "закрыто"
        number = _numeric(text)
        if number is None:
            return UNKNOWN_LABEL
        return PLAYBACK_LABELS.get(number, UNKNOWN_LABEL)
    number = _numeric(raw)
    if number is None:
        return UNKNOWN_LABEL
    return PLAYBACK_LABELS.get(number, UNKNOWN_LABEL)


def is_playing(status: Any) -> bool:
    return playback_label(status) == "играет"


def is_paused(status: Any) -> bool:
    return playback_label(status) == "пауза"


def is_stopped(status: Any) -> bool:
    return playback_label(status) in {"стоп", "закрыто"}


@dataclass(frozen=True)
class MediaPollResult:
    """One poll: the snapshot plus whether the read itself succeeded."""

    session: Any = None
    ok: bool = True


class SessionKeeper:
    """Bridge short SMTC read failures without flickering the card.

    A failed read (``ok=False``) keeps the previous snapshot for a moment, so a
    transient COM error does not wipe the track, the artwork and the progress. A
    *successful* read that reports "no session" resets immediately: the user
    really did close the player.
    """

    def __init__(self, misses_before_reset: int = 3) -> None:
        self._limit = max(1, int(misses_before_reset))
        self._last: Any = None
        self._misses = 0

    @property
    def misses(self) -> int:
        return self._misses

    @property
    def last(self) -> Any:
        return self._last

    def reset(self) -> None:
        self._last = None
        self._misses = 0

    def update(self, result: Any) -> Any:
        if isinstance(result, MediaPollResult):
            ok, session = result.ok, result.session
        else:
            ok, session = True, result
        if ok:
            self._misses = 0
            self._last = session
            return session
        self._misses += 1
        if self._last is not None and self._misses < self._limit:
            return self._last
        if self._misses >= self._limit:
            self._last = None
        return None


__all__ = [
    "CLOSED_LABELS",
    "DISPLAY_STATUS",
    "MediaPollResult",
    "PAUSED_LABELS",
    "PLAYBACK_LABELS",
    "PLAYING_LABELS",
    "STOPPED_LABELS",
    "SessionKeeper",
    "display_status",
    "is_paused",
    "is_playing",
    "is_stopped",
    "playback_label",
]
