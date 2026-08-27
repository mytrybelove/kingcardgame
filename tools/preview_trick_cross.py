"""Temporary visual board: named trick-cross layouts (math × anchor).

Writes PNGs under Logs/trick_cross_previews/. Not used at runtime.
  .venv/bin/python -m tools.preview_trick_cross
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from layout import (
    TRICK_LIVE_STYLES,
    compute_layout,
    trick_face_corner_px,
    trick_overlap_fractions,
)

LIVE_NAMES = {style.name for style in TRICK_LIVE_STYLES}

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Logs" / "trick_cross_previews"
ATLAS_JSON = ROOT / "images" / "cards.atlas"
ATLAS_PNG = ROOT / "images" / "cards.png"

# Same trick as the 20:47 screenshot / game.log.
FACE_KEYS = {
    "bot2": "A_diamonds",
    "bot3": "10_diamonds",
    "player": "Q_diamonds",
    "bot1": "9_diamonds",
}
# Play order from that log: N → E → S → W (last drawn on top).
Z_ORDER = ("bot2", "bot3", "player", "bot1")

FELT = (20, 71, 41, 255)
INK = (240, 236, 220, 255)
MUTED = (180, 200, 180, 255)
DASH = (90, 140, 100, 255)
WINDOW = (1600.0, 1200.0)


def _font(size: int):
    for name in ("Helvetica.ttc", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def load_faces() -> dict[str, Image.Image]:
    sheet = Image.open(ATLAS_PNG).convert("RGBA")
    regions = json.loads(ATLAS_JSON.read_text(encoding="utf-8"))["cards.png"]
    faces: dict[str, Image.Image] = {}
    for seat, key in FACE_KEYS.items():
        x, y_from_bottom, w, h = regions[key]
        top = sheet.height - y_from_bottom - h
        faces[seat] = sheet.crop((x, top, x + w, top + h))
    return faces


def _overlap_metrics(pos, cw, ch):
    def ov(a, b):
        ax, ay = pos[a]
        bx, by = pos[b]
        return (
            min(ax + cw, bx + cw) - max(ax, bx),
            min(ay + ch, by + ch) - max(ay, by),
        )

    ns = (pos["player"][1] + ch) - pos["bot2"][1]
    ew = (pos["bot1"][0] + cw) - pos["bot3"][0]
    en = ov("bot3", "bot2")
    return ns, ew, en


def plus_half(tcx, tcy, cw, ch, o_w, o_h):
    """N/S share x, E/W share y. Card-center anchor. Axis overlap = o."""
    dh = cw * (1.0 - o_w) / 2.0
    dv = ch * (1.0 - o_h) / 2.0
    return {
        "player": (tcx - cw / 2.0, tcy - ch / 2.0 - dv),
        "bot2": (tcx - cw / 2.0, tcy - ch / 2.0 + dv),
        "bot1": (tcx - cw / 2.0 - dh, tcy - ch / 2.0),
        "bot3": (tcx - cw / 2.0 + dh, tcy - ch / 2.0),
    }


def plus_kiss(tcx, tcy, cw, ch, o_w, o_h):
    """Full-arm on both axes. N-S overlap is h(2o−1): gap unless o_h > 0.5."""
    dh = cw * (1.0 - o_w)
    dv = ch * (1.0 - o_h)
    return {
        "player": (tcx - cw / 2.0, tcy - ch / 2.0 - dv),
        "bot2": (tcx - cw / 2.0, tcy - ch / 2.0 + dv),
        "bot1": (tcx - cw / 2.0 - dh, tcy - ch / 2.0),
        "bot3": (tcx - cw / 2.0 + dh, tcy - ch / 2.0),
    }


def hybrid_ew_kiss_ns_plus(tcx, tcy, cw, ch, o_w, o_h):
    """E/W like kiss 07 (full-arm). N/S like a plus so they actually meet.

    Old kiss used dv=h(1−o) on the tall card → N-S gap. Vertical uses half-offset.
    """
    dh = cw * (1.0 - o_w)
    dv = ch * (1.0 - o_h) / 2.0
    return {
        "player": (tcx - cw / 2.0, tcy - ch / 2.0 - dv),
        "bot2": (tcx - cw / 2.0, tcy - ch / 2.0 + dv),
        "bot1": (tcx - cw / 2.0 - dh, tcy - ch / 2.0),
        "bot3": (tcx - cw / 2.0 + dh, tcy - ch / 2.0),
    }


def grid_2x2(tcx, tcy, cw, ch, o_w, o_h):
    """Seat-biased 2×2. Adjacent overlap = o. No hole. Card-center of cluster."""
    span_w = cw * (2.0 - o_w)
    span_h = ch * (2.0 - o_h)
    left = tcx - span_w / 2.0
    bottom = tcy - span_h / 2.0
    dx = cw * (1.0 - o_w)
    dy = ch * (1.0 - o_h)
    return {
        "bot1": (left, bottom + dy),
        "bot2": (left + dx, bottom + dy),
        "player": (left, bottom),
        "bot3": (left + dx, bottom),
    }


def _spin(pos, cw, ch, spin: float):
    """Tangential shift: S right, N left, W down, E up."""
    px, py = cw * spin, ch * spin
    s, n, w, e = pos["player"], pos["bot2"], pos["bot1"], pos["bot3"]
    return {
        "player": (s[0] + px, s[1]),
        "bot2": (n[0] - px, n[1]),
        "bot1": (w[0], w[1] - py),
        "bot3": (e[0], e[1] + py),
    }


def pinwheel(tcx, tcy, cw, ch, o_w, o_h, spin: float):
    """Plus + tangential shift (card-center). Soft swirl, smaller E-N slab."""
    return _spin(plus_half(tcx, tcy, cw, ch, o_w, o_h), cw, ch, spin)


def pinwheel_hybrid(tcx, tcy, cw, ch, o_w, o_h, spin: float):
    """Kiss-wide E/W + meeting N/S + pinwheel spin (set-1 winners + NS fix)."""
    return _spin(hybrid_ew_kiss_ns_plus(tcx, tcy, cw, ch, o_w, o_h), cw, ch, spin)


def clover(tcx, tcy, cw, ch, pull: float):
    """Inner-corner anchor: each card's inner corner sits on a small square."""
    inset_w = cw * pull
    inset_h = ch * pull
    return {
        "player": (tcx - cw / 2.0, tcy - ch + inset_h),
        "bot2": (tcx - cw / 2.0, tcy - inset_h),
        "bot1": (tcx - cw + inset_w, tcy - ch / 2.0),
        "bot3": (tcx - inset_w, tcy - ch / 2.0),
    }


def stack_fan(tcx, tcy, cw, ch, step_w: float, step_h: float):
    """Loose pile: small seat-directed offsets from one shared center."""
    dx, dy = cw * step_w, ch * step_h
    return {
        "player": (tcx - cw / 2.0, tcy - ch / 2.0 - dy),
        "bot2": (tcx - cw / 2.0, tcy - ch / 2.0 + dy),
        "bot1": (tcx - cw / 2.0 - dx, tcy - ch / 2.0),
        "bot3": (tcx - cw / 2.0 + dx, tcy - ch / 2.0),
    }


def variants(tw: float, th: float, hand_w: float, hand_h: float) -> list[dict]:
    """Set 2 — constraints: full-size cards; N and S must overlap (no vertical hole).

    Kiss 07 used the same full-arm ``dv=h(1−o)`` on the tall axis, so
    N-S overlap = h(2o−1) < 0 at o=0.22. Vertical now uses plus half-offset.
    E/W may stay kiss-wide (07 looked fine). Pinwheel (set-1 winners) is the core.
    """
    tcx, tcy = tw / 2.0, th / 2.0
    o_w, o_h = trick_overlap_fractions(hand_w, hand_h)
    painted = trick_face_corner_px(hand_w, hand_h)
    # Floor so painted N-S remains after two rounded corners.
    o_ns_min = max(o_h, (2.0 * painted + 14.0) / hand_h)

    def pack(name, title, formula, anchor, pos, size=None, note=""):
        cw, ch = size or (hand_w, hand_h)
        ns, _ew, _en = _overlap_metrics(pos, cw, ch)
        tags = []
        if ns <= 0:
            tags.append("FAIL N-S gap")
        if name in LIVE_NAMES:
            tags.append("LIVE in TRICK_LIVE_STYLES")
        return {
            "name": name,
            "title": title,
            "formula": formula,
            "anchor": anchor,
            "note": "  ".join([note.strip(), *tags]).strip(),
            "size": (cw, ch),
            "pos": pos,
        }

    items = []

    # Reference: old kiss that broke N-S (kept so the constraint change is visible).
    items.append(pack(
        "00_ref_kiss07_brokenNS",
        "REF set-1 #07 — E/W ok, N/S do not meet",
        "full-arm both axes  o=0.22  NS=h(2o-1)<0",
        "card center on plus",
        plus_kiss(tcx, tcy, hand_w, hand_h, 0.22, 0.22),
        note="Old constraint. Not a candidate.",
    ))
    items.append(pack(
        "01_plus_current_anchorCenter",
        "CURRENT (in game now)",
        f"plus half-offset  o={o_w:.2f}w/{o_h:.2f}h",
        "card center on plus",
        plus_half(tcx, tcy, hand_w, hand_h, o_w, o_h),
        note="N-S already meet; no spin.",
    ))

    # Hybrid: keep 07 E/W spacing, fix N/S with plus vertical.
    items.append(pack(
        "02_hybrid_ewKiss_nsPlus_o22",
        "Hybrid: E/W kiss 22%  N/S plus 22%",
        "dh=w(1-o)  dv=h(1-o)/2  o=0.22  full size",
        "card center, asymmetric",
        hybrid_ew_kiss_ns_plus(tcx, tcy, hand_w, hand_h, 0.22, 0.22),
        note="07 E/W + meeting N/S. No spin.",
    ))
    items.append(pack(
        "03_hybrid_ewKiss_nsMin_o22",
        f"Hybrid: E/W kiss 22%  N/S painted-min {o_ns_min:.0%}",
        f"dh=w(1-0.22)  dv=h(1-o_ns)/2  o_ns={o_ns_min:.2f}",
        "card center, asymmetric",
        hybrid_ew_kiss_ns_plus(tcx, tcy, hand_w, hand_h, 0.22, o_ns_min),
        note="N-S just closes after corners.",
    ))

    # Set-1 winners, unchanged (already satisfy N-S).
    items.append(pack(
        "04_pinwheel_o22_spin18",
        "WINNER set-1 #12  pinwheel o=22% spin=18%",
        "plus half-offset + spin 0.18×card",
        "card center, swirled",
        pinwheel(tcx, tcy, hand_w, hand_h, 0.22, 0.22, 0.18),
    ))
    items.append(pack(
        "05_pinwheel_o35_spin12",
        "WINNER set-1 #13  pinwheel o=35% spin=12%",
        "plus half-offset + spin 0.12×card",
        "card center, swirled",
        pinwheel(tcx, tcy, hand_w, hand_h, 0.35, 0.35, 0.12),
    ))

    # Pinwheel around the winners — N/S overlap enforced (plus vertical).
    for tag, ow, oh, spin, title in (
        ("06_pinwheel_o22_spin12", 0.22, 0.22, 0.12, "Pinwheel o=22% spin=12%"),
        ("07_pinwheel_o22_spin24", 0.22, 0.22, 0.24, "Pinwheel o=22% spin=24%"),
        ("08_pinwheel_o18_o28_spin18", 0.18, 0.28, 0.18, "Pinwheel E/W 18%  N/S 28%  spin=18%"),
        ("09_pinwheel_o25_o30_spin16", 0.25, 0.30, 0.16, "Pinwheel E/W 25%  N/S 30%  spin=16%"),
        ("10_pinwheel_o30_spin14", 0.30, 0.30, 0.14, "Pinwheel o=30% spin=14%"),
        ("11_pinwheel_o22_o35_spin18", 0.22, 0.35, 0.18, "Pinwheel E/W 22%  N/S 35%  spin=18%"),
    ):
        items.append(pack(
            tag,
            title,
            f"plus  o_w={ow:.2f} o_h={oh:.2f} + spin {spin:.2f}×card",
            "card center, swirled",
            pinwheel(tcx, tcy, hand_w, hand_h, ow, oh, spin),
        ))

    # Hybrid + pinwheel: 07 E/W width with meeting N/S and the winning swirl.
    for tag, ow, oh, spin, title in (
        ("12_hybridSpin_o22_spin18", 0.22, 0.22, 0.18, "Hybrid-pinwheel  o=22% spin=18%"),
        ("13_hybridSpin_o22_spin12", 0.22, 0.22, 0.12, "Hybrid-pinwheel  o=22% spin=12%"),
        ("14_hybridSpin_o22_o30_spin18", 0.22, 0.30, 0.18, "Hybrid-pinwheel  E/W 22% N/S 30% spin=18%"),
        ("15_hybridSpin_o18_o28_spin16", 0.18, 0.28, 0.16, "Hybrid-pinwheel  E/W 18% N/S 28% spin=16%"),
    ):
        items.append(pack(
            tag,
            title,
            f"dh=w(1-o_w)  dv=h(1-o_h)/2  spin={spin:.2f}",
            "card center, swirled, E/W kiss-wide",
            pinwheel_hybrid(tcx, tcy, hand_w, hand_h, ow, oh, spin),
            note="07 E/W + N/S meet + set-1 swirl.",
        ))

    items.append(pack(
        "16_clover_pull16_anchorInner",
        "Clover inner-corner  pull 16%  (N/S meet)",
        "inner corner inset 0.16×card  (NS=2×pull×h)",
        "inner corner vs table center",
        clover(tcx, tcy, hand_w, hand_h, 0.16),
    ))
    items.append(pack(
        "17_grid2x2_o22_anchorCluster",
        "2×2 grid o=22%  (N/S meet by construction)",
        "2x2  step=card×(1-o)  o=0.22",
        "cluster center = table center",
        grid_2x2(tcx, tcy, hand_w, hand_h, 0.22, 0.22),
    ))
    return items


def render_one(spec: dict, faces: dict[str, Image.Image], tw: int, th: int) -> Image.Image:
    caption_h = 92
    pad = 20
    img = Image.new("RGBA", (tw + pad * 2, th + pad * 2 + caption_h), (12, 28, 18, 255))
    felt = Image.new("RGBA", (tw, th), FELT)
    draw_f = ImageDraw.Draw(felt)
    for x in range(0, tw, 28):
        draw_f.line([(x, 0), (x, th)], fill=(18, 62, 36, 255), width=1)
    for y in range(0, th, 28):
        draw_f.line([(0, y), (tw, y)], fill=(18, 62, 36, 255), width=1)
    cx, cy = tw / 2.0, th / 2.0
    draw_f.line([(cx, 8), (cx, th - 8)], fill=DASH, width=1)
    draw_f.line([(8, cy), (tw - 8, cy)], fill=DASH, width=1)
    draw_f.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=INK)

    cw, ch = spec["size"]
    # Pillow y is top-down; layout y is bottom-up.
    for seat in Z_ORDER:
        x, y_up = spec["pos"][seat]
        face = faces[seat].resize((max(1, int(round(cw))), max(1, int(round(ch)))), Image.Resampling.LANCZOS)
        y_down = th - y_up - ch
        felt.alpha_composite(face, (int(round(x)), int(round(y_down))))

    img.alpha_composite(felt, (pad, pad + caption_h))
    draw = ImageDraw.Draw(img)
    draw.rectangle((pad, pad + caption_h, pad + tw - 1, pad + caption_h + th - 1), outline=DASH, width=2)
    title_font = _font(20)
    body_font = _font(14)
    draw.text((pad, 8), spec["name"], fill=INK, font=title_font)
    draw.text((pad, 34), spec["title"], fill=INK, font=body_font)
    draw.text((pad, 52), f"math: {spec['formula']}", fill=MUTED, font=body_font)
    draw.text((pad, 70), f"anchor: {spec['anchor']}", fill=MUTED, font=body_font)

    ns, ew, (en_w, en_h) = _overlap_metrics(spec["pos"], cw, ch)
    stats = (
        f"card={int(cw)}x{int(ch)}  N-S={ns:.0f}px  E-W={ew:.0f}px  "
        f"E-N={en_w:.0f}x{en_h:.0f} ({100 * en_w / cw:.0f}%w {100 * en_h / ch:.0f}%h)"
    )
    draw.text((pad, pad + caption_h + th + 2), stats, fill=MUTED, font=body_font)
    return img


def contact_sheet(images: list[tuple[str, Image.Image]], cols: int = 4) -> Image.Image:
    thumb_w, thumb_h = 420, 400
    rows = math.ceil(len(images) / cols)
    sheet = Image.new("RGBA", (cols * thumb_w, rows * thumb_h), (10, 22, 14, 255))
    font = _font(16)
    for i, (name, im) in enumerate(images):
        r, c = divmod(i, cols)
        thumb = im.copy()
        thumb.thumbnail((thumb_w - 8, thumb_h - 28), Image.Resampling.LANCZOS)
        x = c * thumb_w + (thumb_w - thumb.width) // 2
        y = r * thumb_h + 4
        sheet.alpha_composite(thumb, (x, y))
        draw = ImageDraw.Draw(sheet)
        draw.text((c * thumb_w + 8, r * thumb_h + thumb_h - 22), name, fill=INK, font=font)
    return sheet


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    index_old = OUT / "INDEX.txt"
    if index_old.exists():
        index_old.unlink()
    f = compute_layout(*WINDOW)
    faces = load_faces()
    specs = variants(f.table_width, f.table_height, f.card_width, f.card_height)
    thumbs: list[tuple[str, Image.Image]] = []
    lines = [
        "SET 2 — new constraints: full-size cards; N and S must overlap.",
        "Kiss used the same full-arm shift on the tall axis, so N-S was a gap.",
        "Vertical is now plus half-offset. E/W may stay kiss-wide (07 looked fine).",
        "Core family: pinwheel (set-1 #12/#13 winners) and hybrid-pinwheel.",
        f"window={int(WINDOW[0])}x{int(WINDOW[1])}  "
        f"table={int(f.table_width)}x{int(f.table_height)}  "
        f"hand={int(f.card_width)}x{int(f.card_height)}",
        "z-order (bottom→top): N A♦, E 10♦, S Q♦, W 9♦  (log 20:47 play order)",
        "",
    ]
    for spec in specs:
        im = render_one(
            spec, faces, int(round(f.table_width)), int(round(f.table_height)),
        )
        path = OUT / f"{spec['name']}.png"
        im.save(path)
        thumbs.append((spec["name"], im))
        ns, ew, (en_w, en_h) = _overlap_metrics(spec["pos"], *spec["size"])
        cw, ch = spec["size"]
        lines.append(
            f"{spec['name']}\n"
            f"  {spec['title']}\n"
            f"  math: {spec['formula']}\n"
            f"  anchor: {spec['anchor']}\n"
            f"  card={int(cw)}x{int(ch)}  NS={ns:.0f}  EW={ew:.0f}  "
            f"EN={100 * en_w / cw:.0f}%w/{100 * en_h / ch:.0f}%h\n"
            f"  {spec['note']}\n"
        )
        print(path.relative_to(ROOT))

    sheet = contact_sheet(thumbs)
    sheet_path = OUT / "00_contact_sheet.png"
    sheet.save(sheet_path)
    (OUT / "INDEX.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(sheet_path.relative_to(ROOT))
    print(f"wrote {len(specs)} variants + contact sheet → {OUT}")


if __name__ == "__main__":
    main()
