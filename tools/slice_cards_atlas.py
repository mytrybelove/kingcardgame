"""
Build Kivy card atlases from a sheet using the known King grid layout.

Each cell is chroma-keyed (baked felt → alpha) and clipped to a rounded
rectangle so leftover table color does not show after a theme switch.
Writes a .atlas JSON plus a clean RGBA PNG named after the theme stem.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Shared sheet geometry (images are 2000x811)
ATLAS_COLS = 14
ATLAS_ROWS = 4
MARGIN_X = 32
SPACING_X = 12
MARGIN_Y = 33
SPACING_Y = 15

# Distance from the sheet's felt color: fully transparent, then fade.
CHROMA_HARD = 28
CHROMA_SOFT = 22
# Playing-card corner radius / crop inset at ~127x175 cell size.
CARD_CORNER_RADIUS = 12
CARD_MASK_INSET = 2

# Row 0..3 on the sheet (top → bottom)
SUIT_ROWS = {
    0: "diamonds",
    1: "clubs",
    2: "hearts",
    3: "spades",
}

# Column 0..13 on the sheet (left → right)
RANK_COLS = ["Joker", "A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]

IMAGES_DIR = PROJECT_ROOT / "images"


def card_cell_rect(sheet_w: int, sheet_h: int, col: int, row: int) -> tuple[int, int, int, int]:
    """Return (left, top, right, bottom) in top-left image coordinates."""
    card_w = (sheet_w - 2 * MARGIN_X - (ATLAS_COLS - 1) * SPACING_X) / ATLAS_COLS
    card_h = (sheet_h - 2 * MARGIN_Y - (ATLAS_ROWS - 1) * SPACING_Y) / ATLAS_ROWS
    left = MARGIN_X + col * (card_w + SPACING_X)
    top = MARGIN_Y + row * (card_h + SPACING_Y)
    return int(left), int(top), int(left + card_w), int(top + card_h)


def region_for_kivy(sheet_h: int, left: int, top: int, right: int, bottom: int) -> list[int]:
    """Convert top-left crop box to Kivy atlas [x, y, w, h] (y from bottom)."""
    w = right - left
    h = bottom - top
    y = sheet_h - bottom
    return [left, y, w, h]


def build_atlas_map(sheet_w: int, sheet_h: int) -> dict[str, list[int]]:
    """Map card keys (e.g. 'A_hearts') to Kivy atlas regions."""
    regions: dict[str, list[int]] = {}
    for row in range(ATLAS_ROWS):
        suit = SUIT_ROWS[row]
        for col in range(ATLAS_COLS):
            rank = RANK_COLS[col]
            left, top, right, bottom = card_cell_rect(sheet_w, sheet_h, col, row)
            region = region_for_kivy(sheet_h, left, top, right, bottom)

            if rank == "Joker":
                if row == 0 and col == 1:
                    regions["Joker_1"] = region
                elif col == 0 and row == 3:
                    regions["back_dark"] = region
                elif col == 0 and row == 0:
                    regions["back_light"] = region
                else:
                    regions[f"Joker_{row}_{col}"] = region
            else:
                regions[f"{rank}_{suit}"] = region
    return regions


def sample_felt_color(sheet: Image.Image) -> tuple[int, int, int]:
    """Read the baked table color from the sheet corner."""
    px = sheet.convert("RGBA").getpixel((0, 0))
    return (px[0], px[1], px[2])


def chroma_key_rgba(
    im: Image.Image,
    key_rgb: tuple[int, int, int],
    hard: int = CHROMA_HARD,
    soft: int = CHROMA_SOFT,
) -> Image.Image:
    """Make pixels close to the felt color transparent, with a soft edge."""
    rgba = im.convert("RGBA")
    pixels = rgba.load()
    kr, kg, kb = key_rgb
    fade_span = max(soft, 1)
    for y in range(rgba.height):
        for x in range(rgba.width):
            r, g, b, a = pixels[x, y]
            dist = math.sqrt((r - kr) ** 2 + (g - kg) ** 2 + (b - kb) ** 2)
            if dist <= hard:
                pixels[x, y] = (r, g, b, 0)
            elif dist < hard + fade_span:
                t = (dist - hard) / fade_span
                pixels[x, y] = (r, g, b, int(a * t))
    return rgba


def rounded_alpha_mask(
    size: tuple[int, int],
    radius: int = CARD_CORNER_RADIUS,
    inset: int = CARD_MASK_INSET,
) -> Image.Image:
    """Soft rounded-rect alpha used to clip remaining felt in cell corners."""
    w, h = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    box = [inset, inset, w - 1 - inset, h - 1 - inset]
    draw.rounded_rectangle(box, radius=max(radius - inset, 1), fill=255)
    return mask.filter(ImageFilter.GaussianBlur(0.7))


def cutout_card_cell(cell: Image.Image, key_rgb: tuple[int, int, int]) -> Image.Image:
    """Remove felt around one card and clip to a playing-card silhouette."""
    keyed = chroma_key_rgba(cell, key_rgb)
    mask = rounded_alpha_mask(keyed.size)
    r, g, b, a = keyed.split()
    a = ImageChops.multiply(a, mask)
    return Image.merge("RGBA", (r, g, b, a))


def build_cutout_sheet(sheet: Image.Image) -> Image.Image:
    """Copy every card cell onto a transparent canvas with felt stripped."""
    rgba = sheet.convert("RGBA")
    key = sample_felt_color(rgba)
    clean = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    w, h = rgba.size
    for row in range(ATLAS_ROWS):
        for col in range(ATLAS_COLS):
            box = card_cell_rect(w, h, col, row)
            cell = rgba.crop(box)
            cutout = cutout_card_cell(cell, key)
            clean.paste(cutout, (box[0], box[1]), cutout)
    return clean


def write_kivy_atlas(image_path: Path, atlas_path: Path) -> Path:
    """
    Build a clean RGBA sheet and a Kivy .atlas that points at it.

    Source sheets are left unchanged. Output PNG is named after the atlas stem
    (classic.atlas → classic.png) so Kivy loads the cutout texture.
    """
    sheet = Image.open(image_path)
    w, h = sheet.size
    regions = build_atlas_map(w, h)

    atlas_dir = atlas_path.parent
    atlas_dir.mkdir(parents=True, exist_ok=True)

    clean = build_cutout_sheet(sheet)
    png_path = atlas_dir / f"{atlas_path.stem}.png"
    clean.save(png_path, "PNG")

    payload = {png_path.name: regions}
    atlas_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {atlas_path} ({len(regions)} cutout regions -> {png_path.name})")
    return atlas_path


def perfect_slice_atlas(image_path: str, output_dir: str = "images") -> None:
    """Legacy helper: dump individual cutout PNGs (optional, for debugging)."""
    os.makedirs(output_dir, exist_ok=True)
    sheet = Image.open(image_path).convert("RGBA")
    key = sample_felt_color(sheet)
    w, h = sheet.size
    for row in range(ATLAS_ROWS):
        suit = SUIT_ROWS[row]
        for col in range(ATLAS_COLS):
            rank = RANK_COLS[col]
            left, top, right, bottom = card_cell_rect(w, h, col, row)
            card_img = cutout_card_cell(sheet.crop((left, top, right, bottom)), key)
            if rank == "Joker":
                if row == 0 and col == 0:
                    name = "Joker_1.png"
                elif col == 0 and row == 1:
                    name = "back_dark.png"
                elif col == 0 and row == 2:
                    name = "back_light.png"
                else:
                    name = f"Joker_{row}.png" if row in [1, 2] and col == 0 else f"back_{row}.png"
            else:
                name = f"{rank}_{suit}.png"
            card_img.save(os.path.join(output_dir, name), "PNG")
    print(f"Sliced cutout cards into '{output_dir}'.")


def build_project_atlases() -> None:
    """Generate the shared card atlas and the bot portrait atlas."""
    card_src = IMAGES_DIR / "cards_atlas_classic.png"
    if not card_src.exists():
        card_src = IMAGES_DIR / "cards_atlas.png"
    write_kivy_atlas(card_src, IMAGES_DIR / "cards.atlas")
    from tools.slice_bots_atlas import build_bots_atlas

    build_bots_atlas()


if __name__ == "__main__":
    build_project_atlases()
