"""Transcript replacement must not reference stale attributes.

A conversation switch used to raise
``AttributeError: 'ChatTranscript' object has no attribute '_column_layout'``,
which surfaced as an uncaught exception every time history was loaded (and when
the "check PC"/screenshot chips started a new conversation).
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

try:
    from PySide6.QtWidgets import QApplication

    from hellsaiz_pc_ai.app.chat_page import ChatTranscript
except Exception:  # noqa: BLE001 - Qt may be missing or unloadable (libEGL)
    pytest.skip("Qt widgets are unavailable", allow_module_level=True)


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_loading_an_empty_history_after_messages_does_not_raise():
    _app()
    transcript = ChatTranscript()
    transcript.add_message("user", "привет", "")
    transcript.add_message("assistant", "здравствуй", "")
    assert len(transcript._bubbles) == 2

    transcript.load_messages([])

    assert transcript._bubbles == []


def test_loading_a_conversation_replaces_the_bubbles():
    _app()
    transcript = ChatTranscript()
    transcript.add_message("user", "старое сообщение", "")

    transcript.load_messages(
        [
            {"role": "user", "content": "новый вопрос"},
            {"role": "assistant", "content": "новый ответ"},
            {"role": "assistant", "content": "   "},
        ]
    )

    assert len(transcript._bubbles) == 2


def test_loading_the_same_history_twice_stays_stable():
    _app()
    transcript = ChatTranscript()
    messages = [
        {"role": "user", "content": "вопрос"},
        {"role": "assistant", "content": "ответ"},
    ]

    transcript.load_messages(messages)
    transcript.load_messages(messages)

    assert len(transcript._bubbles) == 2
