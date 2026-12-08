"""Scheduler bookkeeping: one owner per key, profiles, cancellation, ticking."""

from __future__ import annotations

import re
from pathlib import Path

from hellsaiz_pc_ai.plugins.api import EffectProfile
from hellsaiz_pc_ai.plugins.hud_fx.scheduler import (
    BASE_MS,
    FAST_MS,
    PROFILE_SCALE,
    SLOW_MS,
    EffectRegistry,
    EffectSpec,
    SchedulerCore,
)


def motion_tokens() -> dict[str, int]:
    """Read the app's motion tokens without importing Qt."""
    source = Path(__file__).resolve().parents[1] / "src/hellsaiz_pc_ai/app/motion.py"
    text = source.read_text(encoding="utf-8")
    tokens = {}
    for name in ("FAST_MS", "BASE_MS", "SLOW_MS"):
        match = re.search(rf"^{name}\s*=\s*(\d+)", text, re.MULTILINE)
        assert match is not None, f"{name} not found in app/motion.py"
        tokens[name] = int(match.group(1))
    return tokens


def test_scheduler_defaults_follow_the_app_motion_tokens():
    tokens = motion_tokens()

    assert (FAST_MS, BASE_MS, SLOW_MS) == (tokens["FAST_MS"], tokens["BASE_MS"], tokens["SLOW_MS"])
    assert (FAST_MS, BASE_MS, SLOW_MS) == (120, 180, 260)


def test_standard_profile_uses_base_durations():
    core = SchedulerCore(profile=EffectProfile.STANDARD)

    assert core.duration("page.enter") == SLOW_MS
    assert core.duration("hover.in") == FAST_MS
    assert core.duration("page.leave") == BASE_MS


def test_subtle_and_rich_scale_the_same_effect():
    subtle = SchedulerCore(profile=EffectProfile.SUBTLE)
    rich = SchedulerCore(profile=EffectProfile.RICH)

    assert subtle.duration("page.enter") == round(SLOW_MS * PROFILE_SCALE["subtle"])
    assert rich.duration("page.enter") == round(SLOW_MS * PROFILE_SCALE["rich"])
    assert rich.duration("page.enter") > subtle.duration("page.enter")


def test_off_profile_returns_zero_and_reports_itself_off():
    core = SchedulerCore(profile=EffectProfile.OFF)

    assert core.is_off() is True
    assert core.duration("page.enter") == 0
    assert core.duration("unknown.effect") == 0


def test_reduce_motion_forces_off_but_keeps_the_chosen_profile():
    core = SchedulerCore(profile=EffectProfile.RICH, reduce_motion=True)

    assert core.profile == EffectProfile.RICH
    assert core.effective_profile == EffectProfile.OFF
    assert core.duration("page.enter") == 0

    core.set_reduce_motion(False)
    assert core.duration("page.enter") > 0


def test_begin_replaces_the_previous_handle_for_the_same_key():
    core = SchedulerCore()
    first = core.begin("fx.hover:1", "hover.in", context="hover")
    cancelled = []
    first_cancelled = []

    def _on_cancel(handle):
        first_cancelled.append(handle.reason)

    first._on_cancel = _on_cancel
    second = core.begin("fx.hover:1", "hover.in", context="hover")

    assert second is not first
    assert first.cancelled is True
    assert first_cancelled == ["replaced"]
    assert core.is_running("fx.hover:1") is True
    assert core.active_count() == 1
    assert cancelled == []


def test_cancel_context_only_touches_matching_contexts():
    core = SchedulerCore()
    core.begin("a", "page.enter", context="page:home")
    core.begin("b", "page.enter", context="page:chat")
    core.begin("c", "hover.in", context="hover")

    removed = core.cancel_context("page:home")

    assert removed == 1
    assert core.is_running("a") is False
    assert core.is_running("b") is True
    assert core.is_running("c") is True


def test_cancel_context_can_match_a_prefix():
    core = SchedulerCore()
    core.begin("a", "page.enter", context="page:home:enter")
    core.begin("b", "page.enter", context="page:chat")

    assert core.cancel_context("page:home", prefix=True) == 1
    assert core.active_keys() == ("b",)


def test_cancel_notifies_listeners_with_a_reason():
    core = SchedulerCore()
    seen: list[tuple[str, str]] = []
    core.add_listener(lambda handle, reason: seen.append((handle.key, reason)))
    core.begin("k", "page.enter", context="page:home")

    core.cancel("k", "context")

    assert seen == [("k", "context")]


def test_profile_switch_cancels_everything():
    core = SchedulerCore()
    core.begin("a", "page.enter", context="page:home")
    core.begin("b", "hover.in", context="hover")
    seen: list[str] = []
    core.add_listener(lambda handle, reason: seen.append(reason))

    core.set_profile(EffectProfile.OFF)

    assert core.active_count() == 0
    assert seen == ["profile", "profile"]


def test_unknown_effect_falls_back_to_the_base_duration():
    core = SchedulerCore()

    assert core.duration("never.registered") == BASE_MS
    assert core.registry.get("never.registered") is None


def test_registry_accepts_a_custom_effect():
    registry = EffectRegistry()
    registry.register(EffectSpec("custom.wave", 500, "linear", ("custom",)))
    core = SchedulerCore(registry=registry)

    assert core.duration("custom.wave") == 500
    assert "custom.wave" in core.registry.names()


def test_tick_driven_effects_are_declared():
    core = SchedulerCore()

    assert set(core.tick_effects()) == {"skeleton.shimmer", "player.pulse", "chat.equalizer"}


def test_describe_snapshot_is_plain_data():
    snapshot = SchedulerCore(profile=EffectProfile.SUBTLE).describe()

    assert snapshot["profile"] == "subtle"
    assert snapshot["effective_profile"] == "subtle"
    assert isinstance(snapshot["effects"], dict)
    assert snapshot["effects"]["page.enter"] > 0
