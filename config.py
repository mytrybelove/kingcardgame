"""Project paths, seats, themes ids, avatar URIs, and King foul catch rates.

Project: KingCardGame (Kivy King / Кинг client).
"""

from __future__ import annotations

import logging
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
LOGS_DIR = PROJECT_ROOT / "Logs"
LOGS_DIR.mkdir(exist_ok=True)

_GAME_LOG = LOGS_DIR / "game.log"


def setup_game_logging() -> None:
    """Write to Logs/game.log; call again after Kivy init (Kivy replaces handlers)."""
    logging.basicConfig(
        filename=str(_GAME_LOG),
        filemode="w",
        encoding="utf-8",
        level=logging.DEBUG,
        format="%(asctime)s - %(message)s",
        force=True,
    )


setup_game_logging()

IMAGES_DIR = PROJECT_ROOT / "images"
SOUNDS_DIR = PROJECT_ROOT / "sounds"
DATA_DIR = PROJECT_ROOT / "data"
GAMES_HISTORY_FILE = DATA_DIR / "games_history.pkl"

APP_NAME = "Кинг"
APP_VERSION = "0.1.0"

WINDOW_WIDTH = 1000
WINDOW_HEIGHT = 700

# Chance that bots notice an illegal human play (sharpest bot at the table decides).
ERROR_CATCH_CHANCE = {
    "novice": 0.15,
    "advanced": 0.40,
    "expert": 0.70,
    "cheater": 0.95,
}

# Active visual pack id (see ui.theme.THEMES). Card faces: images/cards.atlas
DEFAULT_THEME = "classic"
CARD_ATLAS_STEM = "cards"

SEATS = ("player", "bot1", "bot2", "bot3")
BOT_SEATS = ("bot1", "bot2", "bot3")
BOT_LEVELS = ("novice", "advanced", "expert", "cheater")
PLAYER_MODES = ("baby", "female", "man")
PLAYER_MODE_TO_FILE = {
    "baby": "player_b.jpg",
    "female": "player_f.jpg",
    "man": "player_m.jpg",
}


def bot_portrait_index(seat: str, level: str) -> int:
    """1-based file number for a seat/level portrait."""
    return BOT_LEVELS.index(level) * len(BOT_SEATS) + BOT_SEATS.index(seat) + 1


def bot_portrait_key(seat: str, level: str) -> str:
    """Atlas region name, e.g. bot1_novice."""
    return f"{seat}_{level}"


def bot_avatar_uri(seat: str, level: str) -> str:
    """Kivy atlas URI for a bot portrait at a difficulty."""
    return f"atlas://images/bots/{bot_portrait_key(seat, level)}"


def player_portrait_key(mode: str) -> str:
    """Atlas region name for a player portrait mode."""
    return f"player_{mode}"


def player_avatar_uri(mode: str) -> str:
    """Kivy atlas URI for a player portrait mode."""
    return f"atlas://images/bots/{player_portrait_key(mode)}"
