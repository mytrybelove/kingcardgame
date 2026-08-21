"""
Pack seat portraits into one Kivy atlas.

- bot1.png..bot12.png -> 3 bot seats × 4 difficulty levels
- player_b/player_f/player_m -> player modes

Felt-baked portraits are chroma-keyed; portraits with alpha are packed as-is.
Output: images/bots.png + bots.atlas.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import (
    BOT_LEVELS,
    BOT_SEATS,
    IMAGES_DIR,
    PLAYER_MODE_TO_FILE,
    PLAYER_MODES,
    bot_portrait_index,
    bot_portrait_key,
    player_portrait_key,
)
from tools.slice_cards_atlas import chroma_key_rgba, sample_felt_color

CELL_W = 320
CELL_H = 336
PADDING = 8


def prepare_portrait(src: Image.Image) -> Image.Image:
    """RGBA cutout: strip opaque felt if the corner is a solid table color."""
    rgba = src.convert("RGBA")
    corner = rgba.getpixel((0, 0))
    if corner[3] < 32:
        return rgba
    key = sample_felt_color(rgba)
    return chroma_key_rgba(rgba, key)


def fit_in_cell(src: Image.Image, cell_w: int = CELL_W, cell_h: int = CELL_H) -> Image.Image:
    """Center-scale a portrait into a transparent atlas cell (up or down)."""
    cell = Image.new("RGBA", (cell_w, cell_h), (0, 0, 0, 0))
    inner_w = cell_w - 2 * PADDING
    inner_h = cell_h - 2 * PADDING
    src = prepare_portrait(src)
    scale = min(inner_w / src.width, inner_h / src.height)
    fit_w = max(1, int(src.width * scale))
    fit_h = max(1, int(src.height * scale))
    if (fit_w, fit_h) != src.size:
        src = src.resize((fit_w, fit_h), Image.Resampling.LANCZOS)
    x = (cell_w - fit_w) // 2
    y = (cell_h - fit_h) // 2
    cell.paste(src, (x, y), src)
    return cell


def resolve_player_image(images_dir: Path, mode: str) -> Path:
    """Return the image path for a player portrait mode, with safe fallback."""
    preferred = images_dir / PLAYER_MODE_TO_FILE[mode]
    if preferred.exists():
        return preferred
    fallback = images_dir / "player.png"
    if fallback.exists():
        return fallback
    raise FileNotFoundError(preferred)


def build_bots_atlas(images_dir: Path = IMAGES_DIR) -> Path:
    """Write bots.png + bots.atlas with bot and player portrait regions."""
    cols = max(len(BOT_LEVELS), len(PLAYER_MODES))
    rows = len(BOT_SEATS) + 1
    sheet = Image.new("RGBA", (cols * CELL_W, rows * CELL_H), (0, 0, 0, 0))
    regions: dict[str, list[int]] = {}
    sheet_h = sheet.height

    for row, seat in enumerate(BOT_SEATS):
        for col, level in enumerate(BOT_LEVELS):
            n = bot_portrait_index(seat, level)
            path = images_dir / f"bot{n}.png"
            if not path.exists():
                raise FileNotFoundError(path)
            cell = fit_in_cell(Image.open(path))
            x, y = col * CELL_W, row * CELL_H
            sheet.paste(cell, (x, y), cell)
            # Kivy atlas y is from the bottom of the sheet
            regions[bot_portrait_key(seat, level)] = [x, sheet_h - y - CELL_H, CELL_W, CELL_H]

    player_row = len(BOT_SEATS)
    for col, mode in enumerate(PLAYER_MODES):
        path = resolve_player_image(images_dir, mode)
        cell = fit_in_cell(Image.open(path))
        x, y = col * CELL_W, player_row * CELL_H
        sheet.paste(cell, (x, y), cell)
        regions[player_portrait_key(mode)] = [x, sheet_h - y - CELL_H, CELL_W, CELL_H]

    png_path = images_dir / "bots.png"
    atlas_path = images_dir / "bots.atlas"
    sheet.save(png_path, "PNG")
    atlas_path.write_text(json.dumps({png_path.name: regions}, indent=2), encoding="utf-8")
    print(f"Wrote {atlas_path} ({len(regions)} portraits -> {png_path.name})")
    return atlas_path


if __name__ == "__main__":
    build_bots_atlas()
