"""SQLite-backed offline conversation retrieval.

The engine never calls a remote service. It ships with the existing curated
small-talk bank and can index up to one million unique message/reply pairs from
a user-supplied JSONL corpus.
"""

from __future__ import annotations

import json
import random
import re
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

MAX_CORPUS_ROWS = 1_000_000
MAX_INPUT_CHARS = 1_000
MAX_RESPONSE_CHARS = 2_000
MAX_LINE_BYTES = 16 * 1024
BATCH_SIZE = 500

_TOKEN_RE = re.compile(r"[0-9a-zа-яё]{2,}", re.IGNORECASE)
_STOP_WORDS = frozenset(
    "а без бы в во да для до же за и из или к как ко когда ли мне на над не ни но о об от по под при с со так то у уже что чтобы я ты мы вы он она они это этот эта эти".split()
)
_FOLLOW_UPS = (
    "а почему", "почему", "расскажи подробнее", "подробнее", "и что дальше",
    "а дальше", "а потом", "и как", "зачем", "что ты имеешь в виду",
)


@dataclass(frozen=True)
class ImportStats:
    source_lines: int
    imported: int
    skipped: int
    total_rows: int
    reached_limit: bool = False
    cancelled: bool = False


class ConversationEngine:
    """Small, dependency-free retrieval engine backed by SQLite FTS5."""

    def __init__(
        self,
        database_path: Path,
        *,
        max_rows: int = MAX_CORPUS_ROWS,
        seed: bool = True,
    ) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_rows = max(1, min(int(max_rows), MAX_CORPUS_ROWS))
        self._state_lock = threading.RLock()
        self._last_user_text = ""
        self._recent_responses: list[str] = []
        self._rng = random.Random()
        self._fts_available = False
        self.ensure_schema()
        if seed:
            self.seed_defaults()

    @staticmethod
    def normalise(value: str) -> str:
        value = str(value or "").casefold().replace("ё", "е")
        return " ".join(_TOKEN_RE.findall(value))

    @contextmanager
    def _database(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.database_path), timeout=15.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 15000")
        try:
            yield connection
        finally:
            connection.close()

    def ensure_schema(self) -> None:
        with self._database() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA synchronous = NORMAL")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_pairs (
                    id INTEGER PRIMARY KEY,
                    user_text TEXT NOT NULL,
                    assistant_text TEXT NOT NULL,
                    intent TEXT NOT NULL DEFAULT '',
                    normalised_user TEXT NOT NULL,
                    normalised_assistant TEXT NOT NULL,
                    UNIQUE(normalised_user, normalised_assistant)
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_conversation_user "
                "ON conversation_pairs(normalised_user)"
            )
            try:
                db.executescript(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS conversation_fts
                    USING fts5(
                        user_text,
                        assistant_text,
                        content='conversation_pairs',
                        content_rowid='id',
                        tokenize='unicode61 remove_diacritics 2'
                    );
                    CREATE TRIGGER IF NOT EXISTS conversation_pairs_ai
                    AFTER INSERT ON conversation_pairs BEGIN
                        INSERT INTO conversation_fts(rowid, user_text, assistant_text)
                        VALUES (new.id, new.user_text, new.assistant_text);
                    END;
                    CREATE TRIGGER IF NOT EXISTS conversation_pairs_ad
                    AFTER DELETE ON conversation_pairs BEGIN
                        INSERT INTO conversation_fts(
                            conversation_fts, rowid, user_text, assistant_text
                        ) VALUES ('delete', old.id, old.user_text, old.assistant_text);
                    END;
                    CREATE TRIGGER IF NOT EXISTS conversation_pairs_au
                    AFTER UPDATE ON conversation_pairs BEGIN
                        INSERT INTO conversation_fts(
                            conversation_fts, rowid, user_text, assistant_text
                        ) VALUES ('delete', old.id, old.user_text, old.assistant_text);
                        INSERT INTO conversation_fts(rowid, user_text, assistant_text)
                        VALUES (new.id, new.user_text, new.assistant_text);
                    END;
                    """
                )
                self._fts_available = True
            except sqlite3.OperationalError:
                # The app remains usable on SQLite builds without the FTS5 module.
                self._fts_available = False
            db.commit()

    def _insert_pair(
        self,
        db: sqlite3.Connection,
        user_text: str,
        assistant_text: str,
        intent: str = "",
    ) -> bool:
        user_text = " ".join(str(user_text or "").split())[:MAX_INPUT_CHARS]
        assistant_text = " ".join(str(assistant_text or "").split())[:MAX_RESPONSE_CHARS]
        normalised_user = self.normalise(user_text)
        normalised_assistant = self.normalise(assistant_text)
        if not normalised_user or not normalised_assistant:
            return False
        cursor = db.execute(
            """
            INSERT OR IGNORE INTO conversation_pairs(
                user_text, assistant_text, intent, normalised_user, normalised_assistant
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (user_text, assistant_text, str(intent or "")[:80],
             normalised_user, normalised_assistant),
        )
        return cursor.rowcount == 1

    def seed_defaults(self) -> int:
        """Seed from the hand-written local bank; repeated starts are idempotent."""
        from hellsaiz_pc_ai.app import local_talk

        with self._database() as db:
            current = int(db.execute("SELECT COUNT(*) FROM conversation_pairs").fetchone()[0])
            if current or current >= self.max_rows:
                return 0
            inserted = 0
            for intent in local_talk.INTENTS:
                for pattern in intent.patterns:
                    for response in intent.replies:
                        if current + inserted >= self.max_rows:
                            db.commit()
                            return inserted
                        inserted += int(self._insert_pair(db, pattern, response, intent.name))
            generic_inputs = (
                "расскажи подробнее", "что дальше", "можешь объяснить", "я не понял",
                "помоги разобраться", "давай продолжим", "есть идеи", "что посоветуешь",
            )
            for prompt in generic_inputs:
                for response in local_talk.GENERIC:
                    if current + inserted >= self.max_rows:
                        db.commit()
                        return inserted
                    inserted += int(self._insert_pair(db, prompt, response, "generic"))
            db.commit()
            return inserted

    def count_rows(self) -> int:
        with self._database() as db:
            return int(db.execute("SELECT COUNT(*) FROM conversation_pairs").fetchone()[0])

    def search(self, text: str, *, limit: int = 10) -> list[tuple[str, str]]:
        tokens = [
            token for token in self.normalise(text).split()
            if token not in _STOP_WORDS
        ][:12]
        if not tokens:
            return []
        limit = max(1, min(int(limit), 20))
        with self._database() as db:
            if self._fts_available:
                match = " OR ".join(f'"{token}"' for token in tokens)
                try:
                    rows = db.execute(
                        """
                        SELECT p.user_text, p.assistant_text, bm25(conversation_fts) AS score
                        FROM conversation_fts
                        JOIN conversation_pairs AS p ON p.id = conversation_fts.rowid
                        WHERE conversation_fts MATCH ?
                        ORDER BY score ASC
                        LIMIT ?
                        """,
                        (match, limit),
                    ).fetchall()
                    return [(str(row["user_text"]), str(row["assistant_text"])) for row in rows]
                except sqlite3.OperationalError:
                    # An interrupted or unavailable FTS index falls back to the
                    # ordinary indexed text path instead of failing the chat.
                    pass
            clauses = " OR ".join("normalised_user LIKE ?" for _ in tokens)
            parameters = [f"%{token}%" for token in tokens] + [limit]
            rows = db.execute(
                f"""
                SELECT user_text, assistant_text
                FROM conversation_pairs
                WHERE {clauses}
                ORDER BY id DESC
                LIMIT ?
                """,
                parameters,
            ).fetchall()
            return [(str(row["user_text"]), str(row["assistant_text"])) for row in rows]

    @staticmethod
    def _is_follow_up(text: str) -> bool:
        normalised = ConversationEngine.normalise(text)
        return any(normalised == phrase or normalised.startswith(phrase + " ")
                   for phrase in _FOLLOW_UPS)

    def _choose_response(self, candidates: list[tuple[str, str]]) -> str:
        unique: list[str] = []
        for _prompt, response in candidates:
            if response and response not in unique:
                unique.append(response)
        if not unique:
            return ""
        with self._state_lock:
            fresh = [item for item in unique[:8] if item not in self._recent_responses]
            pool = fresh or unique[:8]
            answer = self._rng.choice(pool)
            self._recent_responses.append(answer)
            self._recent_responses = self._recent_responses[-6:]
            return answer

    def _remember(self, prompt: str) -> None:
        with self._state_lock:
            self._last_user_text = prompt[:MAX_INPUT_CHARS]

    def reply(self, text: str) -> str:
        """Return a fully local response and retain only short-lived turn context."""
        prompt = " ".join(str(text or "").split())[:MAX_INPUT_CHARS]
        if not prompt:
            return "Слушаю. Напиши или произнеси сообщение."

        try:
            from hellsaiz_pc_ai.app import local_talk

            if local_talk.has_local_answer(prompt):
                answer = local_talk.reply(prompt)
                self._remember(prompt)
                return answer
        except Exception:
            pass

        with self._state_lock:
            previous = self._last_user_text
        search_text = f"{previous} {prompt}" if previous and self._is_follow_up(prompt) else prompt
        try:
            answer = self._choose_response(self.search(search_text))
        except (OSError, sqlite3.Error):
            answer = ""
        if not answer:
            from hellsaiz_pc_ai.app import local_talk

            answer = local_talk.reply(prompt)
        self._remember(prompt)
        return answer

    def import_jsonl(
        self,
        source_path: Path,
        *,
        stop_event: threading.Event | None = None,
    ) -> ImportStats:
        """Stream a JSONL corpus without loading it into memory.

        Each non-empty line is an object containing user/input/question and
        assistant/response/answer fields. At most max_rows unique pairs are kept.
        """
        source = Path(source_path).resolve(strict=True)
        root = self.database_path.parent.resolve()
        if root not in source.parents:
            raise ValueError("corpus file must be inside the local conversation data folder")
        if not source.is_file():
            raise ValueError("corpus path is not a file")

        current_rows = self.count_rows()
        if current_rows >= self.max_rows:
            return ImportStats(0, 0, 0, current_rows, reached_limit=True)

        source_lines = 0
        imported = 0
        skipped = 0
        reached_limit = False
        cancelled = False
        batch: list[tuple[str, str, str, str, str]] = []

        with self._database() as db:
            def flush() -> None:
                nonlocal imported, current_rows, batch, reached_limit
                if not batch:
                    return
                for row in batch:
                    if current_rows >= self.max_rows:
                        reached_limit = True
                        break
                    cursor = db.execute(
                        """
                        INSERT OR IGNORE INTO conversation_pairs(
                            user_text, assistant_text, intent, normalised_user, normalised_assistant
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        row,
                    )
                    if cursor.rowcount == 1:
                        imported += 1
                        current_rows += 1
                db.commit()
                batch = []

            with source.open("r", encoding="utf-8-sig", errors="replace") as stream:
                for raw_line in stream:
                    source_lines += 1
                    if stop_event is not None and stop_event.is_set():
                        cancelled = True
                        break
                    if current_rows >= self.max_rows:
                        reached_limit = True
                        break
                    if not raw_line.strip() or len(raw_line.encode("utf-8")) > MAX_LINE_BYTES:
                        skipped += 1
                        continue
                    try:
                        payload = json.loads(raw_line)
                    except (json.JSONDecodeError, TypeError):
                        skipped += 1
                        continue
                    if not isinstance(payload, dict):
                        skipped += 1
                        continue
                    user_text = (
                        payload.get("input") or payload.get("user") or payload.get("question")
                        or payload.get("prompt")
                    )
                    assistant_text = (
                        payload.get("response") or payload.get("assistant") or payload.get("answer")
                        or payload.get("reply")
                    )
                    if not isinstance(user_text, str) or not isinstance(assistant_text, str):
                        skipped += 1
                        continue
                    user_text = " ".join(user_text.split())
                    assistant_text = " ".join(assistant_text.split())
                    if (
                        not user_text or not assistant_text
                        or len(user_text) > MAX_INPUT_CHARS
                        or len(assistant_text) > MAX_RESPONSE_CHARS
                    ):
                        skipped += 1
                        continue
                    normalised_user = self.normalise(user_text)
                    normalised_assistant = self.normalise(assistant_text)
                    if not normalised_user or not normalised_assistant:
                        skipped += 1
                        continue
                    intent = str(payload.get("intent") or "")[:80]
                    batch.append((
                        user_text, assistant_text, intent, normalised_user, normalised_assistant
                    ))
                    if len(batch) >= BATCH_SIZE:
                        flush()
                        if reached_limit:
                            break
                flush()

        if current_rows >= self.max_rows and not cancelled:
            reached_limit = True
        return ImportStats(
            source_lines=source_lines,
            imported=imported,
            skipped=skipped,
            total_rows=current_rows,
            reached_limit=reached_limit,
            cancelled=cancelled,
        )
