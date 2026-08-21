"""Visual themes: felt colors, card atlases, and live switching."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from config import CARD_ATLAS_STEM, IMAGES_DIR


@dataclass(frozen=True)
class GameTheme:
    """One table theme: felt color and which atlas card-back fits the background."""

    id: str
    title: str
    felt: tuple[float, float, float, float]
    back_key: str  # atlas region: back_dark (col 0 row 1) or back_light (col 0 row 2)

    def face_uri(self, rank: str, suit: str) -> str:
        """Kivy atlas URI for a face-up card."""
        rel = Path("images") / CARD_ATLAS_STEM
        return f"atlas://{rel.as_posix()}/{rank}_{suit}"

    def back_uri(self) -> str:
        """Kivy atlas URI for the card back matching this felt."""
        rel = Path("images") / CARD_ATLAS_STEM
        return f"atlas://{rel.as_posix()}/{self.back_key}"


THEMES: dict[str, GameTheme] = {
    "classic": GameTheme(
        id="classic",
        title="Классика",
        felt=(0.15, 0.35, 0.2, 1),
        back_key="back_dark",
    ),
    "green": GameTheme(
        id="green",
        title="Зелёный",
        felt=(0.08, 0.28, 0.16, 1),
        back_key="back_dark",
    ),
    "gold": GameTheme(
        id="gold",
        title="Золотой",
        felt=(0.85, 0.65, 0.13, 1),
        back_key="back_light",
    ),
}

THEME_ORDER = ("classic", "green", "gold")


class ThemeManager:
    """Singleton-style manager for the active card/table theme."""

    def __init__(self, theme_id: str = "classic"):
        self._theme_id = theme_id if theme_id in THEMES else "classic"
        self._listeners: list = []

    @property
    def theme(self) -> GameTheme:
        return THEMES[self._theme_id]

    @property
    def theme_id(self) -> str:
        return self._theme_id

    def on_change(self, callback) -> None:
        """Register callback(theme) invoked after a successful switch."""
        self._listeners.append(callback)

    def apply_window(self) -> None:
        """Push felt color to the Kivy window background."""
        from kivy.core.window import Window

        Window.clearcolor = self.theme.felt

    def set_theme(self, theme_id: str) -> GameTheme:
        """Activate a theme by id and notify listeners."""
        if theme_id not in THEMES:
            raise KeyError(f"Unknown theme: {theme_id}")
        self._theme_id = theme_id
        try:
            self.apply_window()
        except Exception:
            # Headless / no GL — theme id still updates for URI helpers.
            pass
        theme = self.theme
        for cb in list(self._listeners):
            cb(theme)
        return theme

    def cycle_theme(self) -> GameTheme:
        """Advance to the next theme in THEME_ORDER."""
        idx = THEME_ORDER.index(self._theme_id) if self._theme_id in THEME_ORDER else 0
        next_id = THEME_ORDER[(idx + 1) % len(THEME_ORDER)]
        return self.set_theme(next_id)

    def card_source(self, rank: str, suit: str, hidden: bool = False) -> str:
        """Return Image.source for a card face or back under the active theme."""
        if hidden:
            return self.theme.back_uri()
        return self.theme.face_uri(rank, suit)

    def atlas_exists(self) -> bool:
        """True if the shared card atlas is on disk."""
        return (IMAGES_DIR / f"{CARD_ATLAS_STEM}.atlas").exists()


# Shared instance used by widgets and layout
theme_manager = ThemeManager()
