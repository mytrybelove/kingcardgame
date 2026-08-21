"""Application entry point: Kivy window setup and KingGameApp (KingCardGame)."""

import os

os.environ["KIVY_GL_BACKEND"] = "angle_sdl2"

from kivy import Config
from kivy.app import App
from kivy.core.window import Window

from config import DEFAULT_THEME, WINDOW_HEIGHT, WINDOW_WIDTH, logging
from ui.game_layout import KingGameLayout
from ui.theme import theme_manager

# Register popup widget classes referenced by kinggame.kv.
from ui.games_history import GameHistoryRow, GamesHistoryPopup  # noqa: F401
from ui.menu_popup import GameMenuPopup  # noqa: F401
from ui.rules_popup import RulesPopup  # noqa: F401
from ui.trick_history import TrickHistoryPopup, TrickRoundHeader, TrickRow  # noqa: F401

Config.set("graphics", "multisamples", "0")
Config.set("graphics", "width", str(WINDOW_WIDTH))
Config.set("graphics", "height", str(WINDOW_HEIGHT))


class KingGameApp(App):
    """Main Kivy application for the King card game."""

    def build(self):
        """Create the root layout and apply the active table theme."""
        theme_manager.set_theme(DEFAULT_THEME)
        Window.clearcolor = theme_manager.theme.felt
        from ui.fonts import ensure_suit_font

        logging.info("Application started")
        ensure_suit_font()
        return KingGameLayout()


if __name__ == "__main__":
    KingGameApp().run()
