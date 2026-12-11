"""Built-in plugin entry point for offline conversation."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from hellsaiz_pc_ai import config
from hellsaiz_pc_ai.plugins.api import (
    PaletteContribution,
    Permission,
    PluginBase,
    PluginContext,
)
from hellsaiz_pc_ai.plugins.local_conversation.engine import ConversationEngine


class LocalConversationPlugin(PluginBase):
    """Expose the offline conversation engine through the plugin runtime."""

    SERVICE_KEY = "local_conversation"
    CORPUS_FILENAME = "corpus.jsonl"

    def __init__(self) -> None:
        self.ctx: PluginContext | None = None
        self.data_dir: Path | None = None
        self.engine: ConversationEngine | None = None
        self._stop_event = threading.Event()
        self._import_thread: threading.Thread | None = None

    def on_load(self, ctx: PluginContext) -> None:
        ctx.require(Permission.DATA_WRITE)
        self.ctx = ctx
        # Built-in plugins are installed with the application and may live under
        # Program Files. Keep the writable corpus and index in the user's profile.
        self.data_dir = config.user_data_dir() / "plugins" / self.SERVICE_KEY
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.engine = ConversationEngine(self.data_dir / "conversation.sqlite3")
        ctx.logger.info(
            "local conversation database ready: %d pairs (limit %d)",
            self.engine.count_rows(),
            self.engine.max_rows,
        )
        self._add_palette_actions()

    def on_enable(self) -> None:
        if self.ctx is None:
            return
        if self._import_thread is None or not self._import_thread.is_alive():
            self._stop_event.clear()
        if self.engine is not None:
            self.ctx.shared[self.SERVICE_KEY] = self

    def on_disable(self) -> None:
        self._stop_event.set()
        if self.ctx is not None and self.ctx.shared.get(self.SERVICE_KEY) is self:
            self.ctx.shared.pop(self.SERVICE_KEY, None)

    def on_unload(self) -> None:
        self.on_disable()
        thread = self._import_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)
        self.engine = None
        self.data_dir = None

    def shutdown(self) -> None:
        self.on_unload()

    def reply(self, text: str) -> str:
        if self.engine is None:
            from hellsaiz_pc_ai.app import local_talk

            return local_talk.reply(text)
        return self.engine.reply(text)

    def _add_palette_actions(self) -> None:
        if self.ctx is None or self.ctx.contributions is None:
            return
        actions = (
            PaletteContribution(
                "Открыть папку базы общения",
                "Добавить или заменить файл corpus.jsonl",
                action_id="open-corpus-folder",
                icon="folder-open",
                run=self.open_data_folder,
            ),
            PaletteContribution(
                "Импортировать базу общения",
                "Переиндексировать corpus.jsonl, максимум 1 000 000 пар",
                action_id="import-corpus",
                icon="database",
                run=self.import_corpus_async,
            ),
        )
        for action in actions:
            try:
                self.ctx.contributions.add_palette_action(action)
            except Exception:
                self.ctx.logger.debug("cannot register local conversation action", exc_info=True)

    def open_data_folder(self) -> None:
        if self.data_dir is None:
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt" and hasattr(os, "startfile"):
            os.startfile(str(self.data_dir))  # type: ignore[attr-defined]
        elif self.ctx is not None:
            self.ctx.logger.info("local conversation data directory: %s", self.data_dir)

    def import_corpus_async(self) -> None:
        if self.ctx is None or self.engine is None or self.data_dir is None:
            return
        source = self.data_dir / self.CORPUS_FILENAME
        if not source.is_file():
            self.ctx.logger.info(
                "no corpus.jsonl found; copy a UTF-8 JSONL corpus into %s", self.data_dir
            )
            return
        if self._import_thread is not None and self._import_thread.is_alive():
            self.ctx.logger.info("local conversation corpus import is already running")
            return
        self._stop_event.clear()
        self._import_thread = threading.Thread(
            target=self._import_corpus,
            name="Hellsaiz-Conversation-Import",
            daemon=True,
        )
        self._import_thread.start()

    def _import_corpus(self) -> None:
        if self.ctx is None or self.engine is None or self.data_dir is None:
            return
        try:
            source = self.data_dir / self.CORPUS_FILENAME
            stats = self.engine.import_jsonl(source, stop_event=self._stop_event)
            self.ctx.logger.info(
                "local conversation corpus import: %d lines, %d added, %d skipped, "
                "%d total%s%s",
                stats.source_lines,
                stats.imported,
                stats.skipped,
                stats.total_rows,
                ", one-million-row limit reached" if stats.reached_limit else "",
                ", cancelled" if stats.cancelled else "",
            )
        except Exception:
            self.ctx.logger.exception("local conversation corpus import failed")
