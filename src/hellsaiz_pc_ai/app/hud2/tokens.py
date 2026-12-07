"""HUD 3 tokens — pure black glass.

Near-black is replaced by true black; surfaces are translucent glass panes with a
hairline rim, inner top highlight and a soft accent bloom behind the hero. One
accent colour only, text pure white and quiet greys.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tokens:
    # ground: true black, glass sits on top of it
    ground: str = "#000000"
    chrome: str = "#040405"
    rail: str = "#030303"
    sidebar: str = "#050506"
    surface: str = "rgba(255, 255, 255, 10)"
    surface_high: str = "rgba(255, 255, 255, 18)"
    surface_hover: str = "rgba(255, 255, 255, 26)"
    glass: str = "rgba(255, 255, 255, 12)"
    glass_strong: str = "rgba(255, 255, 255, 20)"
    # hairlines
    hairline: str = "rgba(255, 255, 255, 22)"
    hairline_strong: str = "rgba(255, 255, 255, 44)"
    # text
    text: str = "#FFFFFF"
    text_soft: str = "#C7CDD4"
    text_muted: str = "#7C848D"
    # single accent — ice blue bloom
    accent: str = "#9BE1FF"
    accent_soft: str = "rgba(155, 225, 255, 26)"
    accent_line: str = "rgba(155, 225, 255, 130)"
    on_accent: str = "#021018"
    # semantics
    ok: str = "#6EE7B7"
    warn: str = "#F7CE84"
    danger: str = "#FF8E86"
    # geometry
    r_xs: int = 8
    r_sm: int = 10
    r_md: int = 14
    r_lg: int = 18
    r_xl: int = 24
    # spacing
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
    fs_display: str = "30px"
    # motion
    m_instant: int = 90
    m_fast: int = 140
    m_base: int = 200
    m_slow: int = 320


TOKENS = Tokens()


def rgba(alpha: int) -> str:
    """White glass fill with the given 0–255 alpha."""
    return f"rgba(255, 255, 255, {max(0, min(255, alpha))})"
