"""HUD FX — the built-in visual-effects plugin.

Only the Qt-free parts are importable without PySide6:
``scheduler``, ``plugin``. The Qt modules (``driver``, ``service``, ``toast``)
are imported lazily when the plugin loads.
"""
