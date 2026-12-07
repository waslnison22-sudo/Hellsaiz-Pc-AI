"""Hellsaiz HUD 3 — a fresh interface language for the assistant.

Nothing here replaces business logic: the shell, widgets, icons, tokens and the
stylesheet only decide how the product looks and moves.
"""

from hellsaiz_pc_ai.app.hud2 import icons, motion, style, widgets
from hellsaiz_pc_ai.app.hud2.shell import HudShell, PageSpec
from hellsaiz_pc_ai.app.hud2.tokens import TOKENS

__all__ = [
    "HudShell",
    "PageSpec",
    "TOKENS",
    "icons",
    "motion",
    "style",
    "widgets",
]
