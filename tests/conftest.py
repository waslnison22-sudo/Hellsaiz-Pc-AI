"""Shared test setup.

Qt tests must run headless everywhere: the CI runners have no display, and the
Windows runner must not depend on an interactive session. Individual modules may
still set the variable themselves; this only fills the gap before the first Qt
import.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
