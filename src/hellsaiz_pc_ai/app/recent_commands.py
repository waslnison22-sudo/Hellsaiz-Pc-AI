"""Recent quick commands: last few requests, persisted for one-click repeat."""

from __future__ import annotations

import json
from pathlib import Path

MAX_RECENT = 5
FILE_NAME = "recent_commands.json"


def recent_path(base: Path | None = None) -> Path:
    if base is not None:
        return Path(base) / FILE_NAME
    from hellsaiz_pc_ai.config import user_data_dir

    return user_data_dir() / FILE_NAME


def load_recent(base: Path | None = None, limit: int = MAX_RECENT) -> list[str]:
    path = recent_path(base)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    items = [str(item).strip() for item in data if str(item).strip()]
    return items[: max(1, limit)]


def add_recent(text: str, base: Path | None = None, limit: int = MAX_RECENT) -> list[str]:
    clean = " ".join(str(text or "").split())
    if not clean:
        return load_recent(base, limit)
    items = [item for item in load_recent(base, limit) if item.casefold() != clean.casefold()]
    items.insert(0, clean)
    items = items[: max(1, limit)]
    path = recent_path(base)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return items
