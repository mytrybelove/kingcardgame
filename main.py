"""Application entry point: Kivy window setup and KingGameApp (KingCardGame)."""

import os
import platform
import sys

# Intel Macs (and this project's Kivy wheel) need native OpenGL via SDL2.
# Forcing ANGLE breaks window creation ("Could not initialize OpenGL / GLES library").
# Apple Silicon can still opt into ANGLE when useful.
# print(sys.platform ,platform.machine() )
if sys.platform in ['win32',"darwin"] and platform.machine() in ['AMD64',"arm64"]:
    os.environ.setdefault("KIVY_GL_BACKEND", "angle_sdl2")
else:
    os.environ.pop("KIVY_GL_BACKEND", None)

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

        ensure_suit_font()
        return KingGameLayout()

    def on_start(self):
        from config import setup_game_logging

        setup_game_logging()
        logging.info("App on_start window=%sx%s", int(Window.width), int(Window.height))


if __name__ == "__main__":
    KingGameApp().run()
