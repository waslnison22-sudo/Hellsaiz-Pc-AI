"""HUD FX scheduler core: one registry of timings, one owner per animated key.

This module is deliberately Qt-free. The Qt side (``driver.py``) turns the
decisions made here into ``QVariantAnimation`` objects; tests can exercise the
bookkeeping — cancellation, replacement, profiles, reduce-motion — without a
QApplication.

Default timings mirror ``app/motion.py`` (120 / 180 / 260 ms) so the whole app
speaks one vocabulary. The plugin may register extra profiles and effects, but
the base contract does not change.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from hellsaiz_pc_ai.plugins.api import EffectProfile

#: Mirrors ``app/motion.py`` — asserted by ``tests/test_fx_scheduler.py``.
FAST_MS = 120
BASE_MS = 180
SLOW_MS = 260

#: How much a profile stretches or squeezes the base duration.
PROFILE_SCALE: dict[str, float] = {
    EffectProfile.OFF.value: 0.0,
    EffectProfile.SUBTLE.value: 0.65,
    EffectProfile.STANDARD.value: 1.0,
    EffectProfile.RICH.value: 1.35,
}

REASON_REPLACED = "replaced"
REASON_CANCELLED = "cancelled"
REASON_CONTEXT = "context"
REASON_PROFILE = "profile"


@dataclass(frozen=True)
class EffectSpec:
    """One named animation: duration plus easing curve plus its natural context."""

    name: str
    base_ms: int
    easing: str = "out_cubic"
    contexts: tuple[str, ...] = ()
    #: Interval-driven effect (shimmer, pulse, equalizer) instead of an interpolation.
    tick: bool = False


def default_registry() -> dict[str, EffectSpec]:
    specs = [
        EffectSpec("page.enter", SLOW_MS, "out_cubic", ("page",)),
        EffectSpec("page.leave", BASE_MS, "out_cubic", ("page",)),
        EffectSpec("reveal", BASE_MS, "out_cubic", ("overlay",)),
        EffectSpec("overlay.reveal", BASE_MS, "out_cubic", ("overlay",)),
        EffectSpec("hover.in", FAST_MS, "out_cubic", ("hover",)),
        EffectSpec("hover.out", FAST_MS, "out_cubic", ("hover",)),
        EffectSpec("press", 80, "out_quad", ("hover",)),
        EffectSpec("focus.ring", BASE_MS, "out_cubic", ("focus",)),
        EffectSpec("collapse", BASE_MS, "in_out_cubic", ("layout",)),
        EffectSpec("stagger.step", 40, "linear", ("list",)),
        EffectSpec("toast.show", BASE_MS, "out_cubic", ("toast",)),
        EffectSpec("toast.hide", FAST_MS, "in_out_cubic", ("toast",)),
        EffectSpec("value.flash", BASE_MS, "out_quad", ("value",)),
        EffectSpec("skeleton.shimmer", 1400, "linear", ("loading",), tick=True),
        EffectSpec("player.pulse", 1600, "in_out_sine", ("player",), tick=True),
        EffectSpec("chat.equalizer", 900, "in_out_sine", ("chat",), tick=True),
    ]
    return {spec.name: spec for spec in specs}


class EffectRegistry:
    """Name → spec. Replacement is explicit so a plugin cannot silently duplicate."""

    def __init__(self, specs: Mapping[str, EffectSpec] | None = None) -> None:
        self._specs: dict[str, EffectSpec] = dict(specs or default_registry())

    def register(self, spec: EffectSpec) -> None:
        self._specs[spec.name] = spec

    def get(self, name: str) -> EffectSpec | None:
        return self._specs.get(name)

    def base_ms(self, name: str, default: int = BASE_MS) -> int:
        spec = self._specs.get(str(name))
        return spec.base_ms if spec is not None else default

    def easing(self, name: str, default: str = "out_cubic") -> str:
        spec = self._specs.get(str(name))
        return spec.easing if spec is not None else default

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._specs))


class AnimationHandle:
    """The single live animation for one key."""

    __slots__ = ("key", "effect", "context", "duration", "cancelled", "reason", "_on_cancel")

    def __init__(
        self,
        key: str,
        effect: str,
        context: str,
        duration: int,
        on_cancel: Callable[["AnimationHandle"], None] | None = None,
    ) -> None:
        self.key = key
        self.effect = effect
        self.context = context
        self.duration = duration
        self.cancelled = False
        self.reason = ""
        self._on_cancel = on_cancel

    @property
    def immediate(self) -> bool:
        """True when the caller must jump straight to the end state."""
        return self.duration <= 0

    def mark_cancelled(self, reason: str) -> None:
        if self.cancelled:
            return
        self.cancelled = True
        self.reason = reason
        callback = self._on_cancel
        self._on_cancel = None
        if callback is not None:
            callback(self)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"<AnimationHandle {self.key} effect={self.effect} "
            f"ctx={self.context or '-'} {self.duration}ms>"
        )


class SchedulerCore:
    """Decides *what* runs and for how long. Owns no Qt objects."""

    def __init__(
        self,
        *,
        profile: EffectProfile | str = EffectProfile.STANDARD,
        reduce_motion: bool = False,
        registry: EffectRegistry | None = None,
    ) -> None:
        self.registry = registry or EffectRegistry()
        self._profile = EffectProfile.coerce(profile)
        self._reduce_motion = bool(reduce_motion)
        self._active: dict[str, AnimationHandle] = {}
        self._listeners: list[Callable[[AnimationHandle, str], None]] = []

    # ------------------------------------------------------------------ config
    @property
    def profile(self) -> EffectProfile:
        """The profile the user selected (kept even when reduce-motion forces off)."""
        return self._profile

    @property
    def effective_profile(self) -> EffectProfile:
        return EffectProfile.OFF if self._reduce_motion else self._profile

    @property
    def reduce_motion(self) -> bool:
        return self._reduce_motion

    def set_profile(self, profile: EffectProfile | str) -> None:
        new_profile = EffectProfile.coerce(profile, default=self._profile)
        if new_profile == self._profile:
            return
        self._profile = new_profile
        self.cancel_all(REASON_PROFILE)

    def set_reduce_motion(self, flag: bool) -> None:
        flag = bool(flag)
        if flag == self._reduce_motion:
            return
        self._reduce_motion = flag
        self.cancel_all(REASON_PROFILE)

    def is_off(self) -> bool:
        return self.effective_profile == EffectProfile.OFF

    # ------------------------------------------------------------------ timing
    def duration(self, effect: str) -> int:
        """Profile-adjusted duration in milliseconds; 0 means "jump to the end"."""
        scale = PROFILE_SCALE.get(self.effective_profile.value, 0.0)
        if scale <= 0.0:
            return 0
        base = max(0, int(self.registry.base_ms(effect)))
        if base <= 0:
            return 0
        return max(1, int(round(base * scale)))

    def base_duration(self, effect: str) -> int:
        return max(0, int(self.registry.base_ms(effect)))

    def profile_scale(self) -> float:
        return PROFILE_SCALE.get(self.effective_profile.value, 0.0)

    # ------------------------------------------------------------------ running
    def begin(
        self,
        key: str,
        effect: str,
        *,
        context: str = "",
        on_cancel: Callable[[AnimationHandle], None] | None = None,
    ) -> AnimationHandle:
        """Start (or replace) the single animation registered under ``key``."""
        key = str(key)
        previous = self._active.pop(key, None)
        if previous is not None:
            previous.mark_cancelled(REASON_REPLACED)
            # The driver must be told as well, otherwise the replaced Qt animation
            # would keep running until its own end.
            self._notify(previous, REASON_REPLACED)
        handle = AnimationHandle(
            key=key,
            effect=str(effect),
            context=str(context),
            duration=self.duration(effect),
            on_cancel=on_cancel,
        )
        self._active[key] = handle
        return handle

    def finish(self, key: str) -> None:
        """The animation completed on its own; stop tracking it."""
        handle = self._active.get(str(key))
        if handle is not None:
            handle._on_cancel = None
            self._active.pop(str(key), None)

    def cancel(self, key: str, reason: str = REASON_CANCELLED) -> bool:
        handle = self._active.pop(str(key), None)
        if handle is None:
            return False
        handle.mark_cancelled(reason)
        self._notify(handle, reason)
        return True

    def cancel_context(self, context: str, *, prefix: bool = False) -> int:
        """Cancel every animation belonging to ``context`` (page switch, hide, …)."""
        context = str(context)
        if not context:
            return 0
        targets = [
            key
            for key, handle in self._active.items()
            if handle.context == context or (prefix and handle.context.startswith(context))
        ]
        for key in targets:
            self.cancel(key, REASON_CONTEXT)
        return len(targets)

    def cancel_all(self, reason: str = REASON_CANCELLED) -> int:
        targets = list(self._active)
        for key in targets:
            self.cancel(key, reason)
        return len(targets)

    def is_running(self, key: str) -> bool:
        return str(key) in self._active

    def handle(self, key: str) -> AnimationHandle | None:
        return self._active.get(str(key))

    def active_keys(self) -> tuple[str, ...]:
        return tuple(sorted(self._active))

    def active_contexts(self) -> tuple[str, ...]:
        """Contexts that currently own at least one animation."""
        return tuple(sorted({handle.context for handle in self._active.values() if handle.context}))

    def active_count(self) -> int:
        return len(self._active)

    # ------------------------------------------------------------------ listeners
    def add_listener(self, callback: Callable[[AnimationHandle, str], None]) -> Callable[[], None]:
        """Observe cancellations (the Qt driver uses this to jump to the end state)."""
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            if callback in self._listeners:
                self._listeners.remove(callback)

        return _unsubscribe

    def _notify(self, handle: AnimationHandle, reason: str) -> None:
        for callback in list(self._listeners):
            try:
                callback(handle, reason)
            except Exception:  # noqa: BLE001 - one bad listener must not stop the rest
                continue

    # ------------------------------------------------------------------ helpers
    def tick_effects(self) -> tuple[str, ...]:
        return tuple(
            sorted(name for name, spec in self.registry._specs.items() if spec.tick)
        )

    def describe(self) -> dict[str, Any]:
        """Plain snapshot for the settings panel and the report."""
        return {
            "profile": self.profile.value,
            "effective_profile": self.effective_profile.value,
            "reduce_motion": self._reduce_motion,
            "scale": self.profile_scale(),
            "effects": {
                name: self.duration(name) for name in self.registry.names()
            },
            "active": list(self.active_keys()),
        }


__all__ = [
    "BASE_MS",
    "FAST_MS",
    "PROFILE_SCALE",
    "SLOW_MS",
    "AnimationHandle",
    "EffectRegistry",
    "EffectSpec",
    "SchedulerCore",
    "default_registry",
]
