"""Register a font that can draw playing-card suit glyphs (♠♥♦♣).

Kivy Roboto does not include those characters. This module looks up a system
symbol font (Segoe UI Symbol on Windows, DejaVu/Noto on Linux) and registers
it as KingSuits for labels that show card text.

Apply KingSuits only to the cards column — not to Russian names, which stay
on the default UI font.
"""

from __future__ import annotations

import os
from pathlib import Path

SUIT_FONT_FAMILY = "KingSuits"

_REGISTERED = False
_AVAILABLE = False


def _candidate_fonts() -> list[Path]:
    """System fonts known to include U+2660–U+2667 suit glyphs."""
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    return [
        windir / "Fonts" / "seguisym.ttf",      # Segoe UI Symbol
        windir / "Fonts" / "seguiemj.ttf",      # Segoe UI Emoji
        windir / "Fonts" / "arialuni.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSansSymbols2-Regular.ttf"),
        Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
    ]


def ensure_suit_font() -> str | None:
    """Register KingSuits if a capable file exists. Return the family name or None."""
    global _REGISTERED, _AVAILABLE
    if _REGISTERED:
        return SUIT_FONT_FAMILY if _AVAILABLE else None

    _REGISTERED = True
    path = next((p for p in _candidate_fonts() if p.is_file()), None)
    if path is None:
        return None

    from kivy.core.text import LabelBase

    LabelBase.register(name=SUIT_FONT_FAMILY, fn_regular=str(path))
    _AVAILABLE = True
    return SUIT_FONT_FAMILY


def suit_font_name() -> str | None:
    """Family name for Label.font_name, or None to keep Roboto + letter marks."""
    return ensure_suit_font()
