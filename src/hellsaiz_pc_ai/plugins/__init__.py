"""Hellsaiz PC AI plugin layer.

Public surface:

* :class:`PluginBase` / :class:`PluginContext` — the contract a plugin writes to.
* :class:`PluginHost` — discovery, lifecycle, error isolation.
* :data:`PLUGIN_API_VERSION` — frozen at 1 for the whole 1.x line.

Importing this package must work without Qt: the settings panel and the loader
are Qt-free, and only plugins that draw things import Qt themselves.
"""

from __future__ import annotations

from hellsaiz_pc_ai.plugins.api import (
    PLUGIN_API_VERSION,
    EffectProfile,
    ManifestError,
    Permission,
    PluginBase,
    PluginContext,
    PluginError,
    PluginStorage,
)
from hellsaiz_pc_ai.plugins.loader import PluginHost, PluginRecord
from hellsaiz_pc_ai.plugins.manifest import PluginManifest, load_manifest, parse_manifest

__all__ = [
    "PLUGIN_API_VERSION",
    "EffectProfile",
    "ManifestError",
    "Permission",
    "PluginBase",
    "PluginContext",
    "PluginError",
    "PluginHost",
    "PluginManifest",
    "PluginRecord",
    "PluginStorage",
    "load_manifest",
    "parse_manifest",
]
