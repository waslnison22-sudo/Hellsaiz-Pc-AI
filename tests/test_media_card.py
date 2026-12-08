"""Music card: playback state, transient SMTC reads, artwork, progress, icon."""

from __future__ import annotations

import base64
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from hellsaiz_pc_ai.app.media_state import MediaPollResult, SessionKeeper  # noqa: E402
from hellsaiz_pc_ai.app.yandex_music import (  # noqa: E402
    MediaSession,
    artwork_retry_due,
    cached_artwork,
    clear_artwork_cache,
    mark_artwork_attempt,
    media_key,
    playback_state_name,
    remember_artwork,
)

#: A valid 1x1 PNG, enough for QPixmap.loadFromData.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def session(status: str, **overrides) -> MediaSession:
    payload = {
        "app": "ru.yandex.desktop.music",
        "title": "Creep",
        "artist": "Radiohead",
        "album": "Pablo Honey",
        "status": status,
        "position_seconds": 10.0,
        "duration_seconds": 60.0,
    }
    payload.update(overrides)
    return MediaSession(**payload)


# --------------------------------------------------------------------------- state
def test_winrt_playing_is_four_and_paused_is_five():
    assert playback_state_name(4) == "играет"
    assert playback_state_name(5) == "пауза"
    assert playback_state_name(3) == "стоп"
    assert playback_state_name(0) == "закрыто"
    assert playback_state_name("playing") == "играет"
    assert playback_state_name("paused") == "пауза"
    assert playback_state_name("bad") == "неизвестно"


def test_display_status_is_human_readable():
    from hellsaiz_pc_ai.app.media_state import display_status

    assert display_status("играет") == "играет"
    assert display_status(3) == "остановлено"
    assert display_status(0) == "плеер закрыт"
    assert display_status("nonsense") == "—"


def test_media_session_knows_whether_it_plays():
    assert session("играет").is_playing is True
    assert session("играет").is_paused is False
    assert session("пауза").is_playing is False
    assert session("пауза").is_paused is True


def test_session_keeper_bridges_short_read_failures():
    keeper = SessionKeeper(misses_before_reset=3)
    snapshot = session("играет")

    assert keeper.update(MediaPollResult(snapshot, True)) is snapshot
    assert keeper.update(MediaPollResult(None, False)) is snapshot
    assert keeper.update(MediaPollResult(None, False)) is snapshot
    assert keeper.update(MediaPollResult(None, False)) is None


def test_session_keeper_resets_on_a_real_closed_player():
    keeper = SessionKeeper()
    keeper.update(MediaPollResult(session("играет"), True))

    assert keeper.update(MediaPollResult(None, True)) is None


def test_artwork_is_cached_and_retried_on_a_schedule():
    clear_artwork_cache()
    key = media_key("app", "Song", "Artist")

    assert cached_artwork(key) == b""
    assert artwork_retry_due(key, now=0.0) is True
    mark_artwork_attempt(key, now=0.0)
    assert artwork_retry_due(key, now=1.0) is False
    assert artwork_retry_due(key, now=100.0) is True
    assert remember_artwork(key, b"cover") == b"cover"
    assert cached_artwork(key) == b"cover"


def test_artwork_key_is_normalised():
    assert media_key(" App ", " Song ", "Artist") == media_key("app", "song", "artist")


# --------------------------------------------------------------------------- card
# Qt is imported lazily inside the fixture: a headless Linux runner can fail to
# load the Qt libraries with OSError (libEGL), and a module-level import would
# abort the whole test run during collection.
@pytest.fixture()
def page():
    try:
        from PySide6.QtWidgets import QApplication

        from hellsaiz_pc_ai.app.hud2.pages.home import HomePage
    except Exception:  # noqa: BLE001 - Qt present but unloadable (headless libEGL)
        pytest.skip("Qt widgets are unavailable")

    QApplication.instance() or QApplication([])
    widget = HomePage()
    try:
        yield widget
    finally:
        widget.deleteLater()


def test_card_shows_the_playing_state(page):
    page.set_media(session("играет"))

    assert page.media_playing() is True
    assert page.cover.is_playing() is True
    assert page.music_state.text() == "играет"
    assert page.track_title.text() == "Radiohead — Creep"
    assert page.music_elapsed.text() == "0:10"
    assert page.music_duration.text() == "1:00"


def test_card_shows_the_paused_state(page):
    page.set_media(session("пауза"))

    assert page.media_playing() is False
    assert page.cover.is_playing() is False
    assert page.music_state.text() == "пауза"
    assert page.track_title.text() == "Radiohead — Creep"


def test_card_resets_when_the_player_is_gone(page):
    page.set_media(session("играет"))
    page.set_media(None)

    assert page.media_playing() is False
    assert page.cover.is_playing() is False
    assert page.track_title.text() == "Плеер не запущен"
    assert page.music_elapsed.text() == "0:00"
    assert page.music_duration.text() == "0:00"


def test_progress_advances_between_polls(page):
    page.set_media(session("играет", position_seconds=10.0, duration_seconds=60.0))
    starting = page.media_position()

    page._advance_media_timer()
    page._advance_media_timer()

    assert page.media_position() == pytest.approx(starting + 1.0)
    assert page.music_elapsed.text() == "0:11"


def test_progress_does_not_run_while_paused(page):
    page.set_media(session("пауза", position_seconds=10.0, duration_seconds=60.0))
    page._advance_media_timer()

    assert page.media_position() == pytest.approx(10.0)


def test_optimistic_flip_updates_the_card_immediately(page):
    page.set_media(session("играет"))

    page.flip_media_playing()
    assert page.media_playing() is False
    assert page.cover.is_playing() is False
    assert page.music_state.text() == "пауза"

    page.flip_media_playing()
    assert page.media_playing() is True
    assert page.music_state.text() == "играет"


def test_artwork_is_decoded_once_per_cover(page):
    page.set_media(session("играет", artwork=TINY_PNG))
    first = page._media_artwork_id

    assert first is not None
    assert page.cover._art.isNull() is False

    page.set_media(session("играет", artwork=TINY_PNG))

    assert page._media_artwork_id == first


def test_missing_artwork_keeps_the_previous_cover(page):
    page.set_media(session("играет", artwork=TINY_PNG))
    applied = page._media_artwork_id

    page.set_media(session("играет", artwork=b""))

    assert page._media_artwork_id == applied
    assert page.cover._art.isNull() is False


def test_seek_updates_the_position_and_emits(page):
    page.set_media(session("играет", position_seconds=10.0, duration_seconds=60.0))
    received: list[float] = []
    page.media_seek_requested.connect(received.append)

    page.music_progress.seek_requested.emit(0.5)

    assert received == [0.5]
    page.set_media_position(30.0)
    assert page.media_position() == pytest.approx(30.0)
    assert page.music_elapsed.text() == "0:30"
