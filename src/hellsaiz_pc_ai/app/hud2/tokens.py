"""Hellsaiz HUD 3 — design tokens.

A single, quiet, near-black workspace with one signature accent used only for the
active element (Linear/Raycast discipline, 2026 references). Everything visual
comes from these tokens; screens never hard-code a colour.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tokens:
    # ground and layers (near-black, one step apart, no gradients as surfaces)
    ground: str = "#08090B"
    chrome: str = "#0D0E12"
    rail: str = "#0B0C10"
    sidebar: str = "#101116"
    surface: str = "#14161B"
    surface_high: str = "#1A1D23"
    surface_hover: str = "#1F232A"
    # hairlines: the only separators in the interface
    hairline: str = "rgba(255, 255, 255, 14)"
    hairline_strong: str = "rgba(255, 255, 255, 26)"
    # text
    text: str = "#EDEFF3"
    text_soft: str = "#A8AFBA"
    text_muted: str = "#6E7681"
    # the only accent: quiet ice blue, active states and one primary action
    accent: str = "#8AD4FF"
    accent_soft: str = "rgba(138, 212, 255, 26)"
    accent_line: str = "rgba(138, 212, 255, 110)"
    on_accent: str = "#04121B"
    # semantics
    ok: str = "#6EE7B7"
    warn: str = "#F5C97A"
    danger: str = "#FF8A80"
    # geometry
    r_xs: int = 6
    r_sm: int = 8
    r_md: int = 12
    r_lg: int = 16
    r_xl: int = 22
    # spacing scale
    s1: int = 4
    s2: int = 8
    s3: int = 12
    s4: int = 16
    s5: int = 24
    s6: int = 32
    # typography
    font_family: str = '"Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif'
    font_display: str = '"Segoe UI Variable Display", "Segoe UI", "Inter", sans-serif'
    fs_micro: str = "10px"
    fs_caption: str = "11px"
    fs_body: str = "13px"
    fs_lead: str = "15px"
    fs_title: str = "19px"
    fs_display: str = "28px"
    # motion (ms)
    m_instant: int = 90
    m_fast: int = 140
    m_base: int = 200
    m_slow: int = 320


TOKENS = Tokens()
