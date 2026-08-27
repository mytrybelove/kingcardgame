"""Python-owned table geometry and LayoutController.

Single source of truth for sizes/positions at any window size:
  frame = compute_layout(window_width, window_height)

Design window 1000×700. UI chrome and cards scale with the window. Card faces
may grow past atlas native pixels (slight soft upscale) so fullscreen stays
readable; hard cap is CARD_MAX_SCALE × atlas.

Chrome (Меню, status, Продолжить) pos_hint stays in kinggame.kv; this module
drives table rect (exclusive owner — not KV hints), seats, hands, trick compass,
and font sizes on resize.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional

from config import WINDOW_HEIGHT, WINDOW_WIDTH

# Card face atlas (images/cards.atlas).
CARD_ATLAS_WIDTH = 127
CARD_ATLAS_HEIGHT = 175
CARD_ASPECT = CARD_ATLAS_HEIGHT / CARD_ATLAS_WIDTH
# Fullscreen must keep ~design fraction of the window; 2× atlas looked "stuck"
# at 1600 size on 5120 displays. 4× ≈ 508×700 still fits the table compass.
CARD_MAX_SCALE = 4.0
CARD_MAX_WIDTH = CARD_ATLAS_WIDTH * CARD_MAX_SCALE
CARD_MAX_HEIGHT = CARD_ATLAS_HEIGHT * CARD_MAX_SCALE

CARD_WIDTH_RATIO = 0.125
DESIGN_CARD_WIDTH = WINDOW_WIDTH * CARD_WIDTH_RATIO  # 125px at 1000×700

TABLE_POS_X_HINT = 0.28
TABLE_POS_Y_HINT = 0.30
TABLE_WIDTH_HINT = 0.44
# Table zone between N/S hands. A plus of hand-sized cards spans card×(2−o) and fits this box.
TABLE_HEIGHT_HINT = 0.48

# Design-window type (1000×700).
STATUS_FONT_SIZE = 19
SEAT_FONT_SIZE = 12
CHROME_FONT_SIZE = 15
FONT_MIN_PX = 9
FONT_MAX_PX = 34
SEAT_CAPTION_HEIGHT_FRAC = 0.42
STATUS_HEIGHT_HINT = 0.17
CHROME_HEIGHT_HINT = 0.055

# Desired N-S / E-W sliver if it is still visible after card-art corners.
TRICK_OVERLAP_TARGET = 0.05
# Atlas faces have rounded corners; 5% of the widget is often a visual gap.
TRICK_CORNER_FRAC = 0.08
TRICK_SLIVER_PX = 14.0
# Cap so the top-left rank/suit index stays readable.
TRICK_OVERLAP_MAX = 0.22


@dataclass(frozen=True)
class TrickStyle:
    """One live-trick compass. ``overlap_h is None`` → painted N-S minimum."""

    name: str
    kind: str  # "plus" (half-offset both axes) or "hybrid" (kiss E/W, plus N/S)
    overlap_w: float
    overlap_h: float | None
    spin: float = 0.0


# Visual-test winners (set 2): 02, 03, 08–11, 13. One per trick via TrickStyleBag.
TRICK_LIVE_STYLES: tuple[TrickStyle, ...] = (
    TrickStyle("02_hybrid_ewKiss_nsPlus_o22", "hybrid", 0.22, 0.22, 0.0),
    TrickStyle("03_hybrid_ewKiss_nsMin_o22", "hybrid", 0.22, None, 0.0),
    TrickStyle("08_pinwheel_o18_o28_spin18", "plus", 0.18, 0.28, 0.18),
    TrickStyle("09_pinwheel_o25_o30_spin16", "plus", 0.25, 0.30, 0.16),
    TrickStyle("10_pinwheel_o30_spin14", "plus", 0.30, 0.30, 0.14),
    TrickStyle("11_pinwheel_o22_o35_spin18", "plus", 0.22, 0.35, 0.18),
    TrickStyle("13_hybridSpin_o22_spin12", "hybrid", 0.22, 0.22, 0.12),
)


class TrickStyleBag:
    """Draws every style once before any repeat, then reshuffles."""

    def __init__(
        self,
        styles: tuple[TrickStyle, ...] = TRICK_LIVE_STYLES,
        rng: random.Random | None = None,
    ):
        self._styles = tuple(styles)
        self._rng = rng or random.Random()
        self._bag: list[TrickStyle] = []

    @property
    def remaining(self) -> int:
        return len(self._bag)

    def draw(self) -> TrickStyle:
        if not self._bag:
            self._bag = list(self._styles)
            self._rng.shuffle(self._bag)
        return self._bag.pop()


@dataclass(frozen=True)
class SeatWidgetSize:
    width: float
    height: float

    @property
    def size_hint(self) -> tuple[float, float]:
        return (self.width, self.height)


@dataclass(frozen=True)
class SeatLayout:
    name: str
    x: float
    y: float

    def pos_hint(self) -> dict[str, float]:
        return {"x": self.x, "y": self.y}

    def pixel_pos(self, window_width: float, window_height: float) -> tuple[float, float]:
        return window_width * self.x, window_height * self.y


@dataclass(frozen=True)
class HandSpacing:
    intra: float
    group: float
    intra_min: float = 0.0
    group_min: float = 0.0
    edge_margin: float = 0.0


@dataclass(frozen=True)
class LayoutFrame:
    """Cached layout snapshot for one window size."""

    window_width: float
    window_height: float
    scale: float
    card_width: float
    card_height: float
    table_x: float
    table_y: float
    table_width: float
    table_height: float
    status_font: float
    chrome_font: float
    seat_font: float

    @property
    def card_size(self) -> tuple[float, float]:
        return (self.card_width, self.card_height)

    @property
    def table_box(self) -> tuple[float, float, float, float]:
        return (self.table_x, self.table_y, self.table_width, self.table_height)


SEAT_WIDGET = SeatWidgetSize(width=0.15, height=0.17)

SEATS_LAYOUT: dict[str, SeatLayout] = {
    "bot1": SeatLayout("Игрок 1 (Запад)", x=0.01, y=0.58),
    "bot2": SeatLayout("Игрок 2 (Север)", x=0.40, y=0.80),
    "bot3": SeatLayout("Игрок 3 (Восток)", x=0.84, y=0.58),
    "player": SeatLayout("Вы (Юг)", x=0.01, y=0.02),
}

TRICK_SEATS = ("player", "bot1", "bot2", "bot3")

PLAYER_HAND = HandSpacing(
    intra=0.34,
    group=1.18,
    intra_min=0.22,
    group_min=0.70,
    edge_margin=0.012,
)
BOT_HAND = HandSpacing(intra=0.12, group=0.14)

BOT_FAN_Y = {"bot1": 0.33, "bot2": None, "bot3": 0.33}
BOT2_TOP_MARGIN = 0.09
BOT2_Y_NUDGE = 40.0
BOT1_X = 0.008
BOT3_RIGHT = 0.992
PLAYER_HAND_Y = 0.015

_layout_cache: dict[tuple[int, int], LayoutFrame] = {}


def invalidate_layout_cache() -> None:
    _layout_cache.clear()


def layout_scale(window_width: float, window_height: float) -> float:
    """Uniform scale from the design window (uncapped — drives seats/fonts/table)."""
    if window_width < 1 or window_height < 1:
        return 1.0
    return min(window_width / WINDOW_WIDTH, window_height / WINDOW_HEIGHT)


def card_pixel_size(
    window_width: Optional[float] = None,
    window_height: Optional[float] = None,
) -> tuple[float, float]:
    """Hand/trick card pixels — track window scale up to CARD_MAX_WIDTH.

    Uses the larger of design-scale and width-fraction so Retina fullscreen
    (e.g. 5120×2880) does not keep 1600-sized cards.
    """
    ww = WINDOW_WIDTH if window_width is None else window_width
    wh = WINDOW_HEIGHT if window_height is None else window_height
    if ww < 1 or wh < 1:
        return DESIGN_CARD_WIDTH, DESIGN_CARD_WIDTH * CARD_ASPECT
    by_scale = DESIGN_CARD_WIDTH * layout_scale(ww, wh)
    by_width = ww * CARD_WIDTH_RATIO
    w = min(max(by_scale, by_width), CARD_MAX_WIDTH)
    return max(w, 1.0), max(w * CARD_ASPECT, 1.0)


def trick_face_corner_px(card_width: float, card_height: float) -> float:
    """Painted-face inset from widget edge (rounded atlas corners)."""
    return max(8.0, TRICK_CORNER_FRAC * min(card_width, card_height))


def trick_overlap_fractions(
    card_width: float,
    card_height: float,
) -> tuple[float, float]:
    """N-S / E-W sliver of a plus (width, height) as fractions of the card.

    5% of the widget is eaten by rounded corners; raise until a painted sliver
    remains so the center is closed, cap at ``TRICK_OVERLAP_MAX``.
    """
    if card_width < 1 or card_height < 1:
        return TRICK_OVERLAP_TARGET, TRICK_OVERLAP_TARGET
    corner = trick_face_corner_px(card_width, card_height)
    o_w = min(TRICK_OVERLAP_MAX, max((2.0 * corner + TRICK_SLIVER_PX) / card_width, TRICK_OVERLAP_TARGET))
    o_h = min(TRICK_OVERLAP_MAX, max((2.0 * corner + TRICK_SLIVER_PX) / card_height, TRICK_OVERLAP_TARGET))
    return o_w, o_h


def trick_effective_overlaps(
    card_width: float,
    card_height: float,
    style: TrickStyle | None = None,
) -> tuple[float, float]:
    """The (o_w, o_h) actually used for placement — log this, not the auto sliver.

    ``style=None`` → auto plus sliver. ``style.overlap_h is None`` → painted minimum.
    """
    auto_w, auto_h = trick_overlap_fractions(card_width, card_height)
    if style is None:
        return auto_w, auto_h
    return style.overlap_w, auto_h if style.overlap_h is None else style.overlap_h


def trick_compass_span(
    card_width: float,
    card_height: float,
    overlap_w: float | None = None,
    overlap_h: float | None = None,
) -> tuple[float, float]:
    """Bounding box of a plus (N/S share x, E/W share y, arms meet in the center).

    A hybrid style spreads E/W by a full arm instead, so its width is larger:
    ``card_w × (3 − 2·o_w)``.
    """
    o_w = TRICK_OVERLAP_TARGET if overlap_w is None else overlap_w
    o_h = TRICK_OVERLAP_TARGET if overlap_h is None else overlap_h
    return card_width * (2.0 - o_w), card_height * (2.0 - o_h)


def table_trick_layout(
    table_width: float,
    table_height: float,
    hand_width: float,
    hand_height: float,
    style: TrickStyle | None = None,
) -> tuple[tuple[float, float], dict[str, tuple[float, float]]]:
    """Return ((trick_w, trick_h), compass positions) — always the hand card size."""
    return (hand_width, hand_height), trick_card_positions(
        table_width, table_height, hand_width, hand_height, style=style,
    )


def compute_layout(
    window_width: float,
    window_height: float,
    *,
    use_cache: bool = True,
) -> LayoutFrame:
    """Size/position controller: one regression pass, cached per rounded window size."""
    key = (int(round(window_width)), int(round(window_height)))
    if use_cache and key in _layout_cache:
        return _layout_cache[key]

    scale = layout_scale(window_width, window_height)
    cw, ch = card_pixel_size(window_width, window_height)
    status_font = max(
        FONT_MIN_PX,
        min(FONT_MAX_PX * max(scale, 1.0), STATUS_FONT_SIZE * window_height / WINDOW_HEIGHT),
    )
    chrome_font = max(
        FONT_MIN_PX,
        min(FONT_MAX_PX * max(scale, 1.0), CHROME_FONT_SIZE * scale),
    )
    seat_box_h = window_height * SEAT_WIDGET.height
    seat_font = font_for_box(seat_box_h * SEAT_CAPTION_HEIGHT_FRAC, WINDOW_HEIGHT * 0.17, SEAT_FONT_SIZE)

    frame = LayoutFrame(
        window_width=window_width,
        window_height=window_height,
        scale=scale,
        card_width=cw,
        card_height=ch,
        table_x=window_width * TABLE_POS_X_HINT,
        table_y=window_height * TABLE_POS_Y_HINT,
        table_width=window_width * TABLE_WIDTH_HINT,
        table_height=window_height * TABLE_HEIGHT_HINT,
        status_font=status_font,
        chrome_font=chrome_font,
        seat_font=seat_font,
    )
    if use_cache:
        _layout_cache[key] = frame
    return frame


def table_pixel_size(window_width: float, window_height: float) -> tuple[float, float]:
    return window_width * TABLE_WIDTH_HINT, window_height * TABLE_HEIGHT_HINT


def status_font_size(window_width: float, window_height: float) -> float:
    return compute_layout(window_width, window_height).status_font


def _rect_overlap(
    ax: float, ay: float, bx: float, by: float, w: float, h: float,
) -> tuple[float, float]:
    """Overlap width/height of two equal-size axis-aligned rects; ≤0 means a gap."""
    ow = min(ax + w, bx + w) - max(ax, bx)
    oh = min(ay + h, by + h) - max(ay, by)
    return ow, oh


def apply_trick_spin(
    pos: dict[str, tuple[float, float]],
    card_width: float,
    card_height: float,
    spin: float,
) -> dict[str, tuple[float, float]]:
    """Tangential shift: S right, N left, W down, E up (pinwheel)."""
    if spin <= 0.0:
        return pos
    px = card_width * spin
    py = card_height * spin
    south, north, west, east = pos["player"], pos["bot2"], pos["bot1"], pos["bot3"]
    return {
        "player": (south[0] + px, south[1]),
        "bot2": (north[0] - px, north[1]),
        "bot1": (west[0], west[1] - py),
        "bot3": (east[0], east[1] + py),
    }


def trick_card_positions(
    table_width: float,
    table_height: float,
    card_width: float,
    card_height: float,
    style: TrickStyle | None = None,
) -> dict[str, tuple[float, float]]:
    """Compass positions. Default is a plus; ``style`` selects a live preset.

    Plus: half-offsets, N-S overlap = o. Hybrid: kiss-wide E/W (full-arm), plus N/S.
    N and S always overlap — a full arm on the tall axis leaves a center hole.
    """
    overlap_w, overlap_h = trick_effective_overlaps(card_width, card_height, style)
    kind = style.kind if style is not None else "plus"
    spin = style.spin if style is not None else 0.0
    tcx = table_width / 2.0
    tcy = table_height / 2.0
    half_w = card_width / 2.0
    half_h = card_height / 2.0
    if kind == "hybrid":
        dh = card_width * (1.0 - overlap_w)
        dv = card_height * (1.0 - overlap_h) / 2.0
    else:
        dh = card_width * (1.0 - overlap_w) / 2.0
        dv = card_height * (1.0 - overlap_h) / 2.0
    pos = {
        "player": (tcx - half_w, tcy - half_h - dv),
        "bot2": (tcx - half_w, tcy - half_h + dv),
        "bot3": (tcx - half_w + dh, tcy - half_h),
        "bot1": (tcx - half_w - dh, tcy - half_h),
    }
    return apply_trick_spin(pos, card_width, card_height, spin)


def trick_adjacent_overlap(
    table_width: float,
    table_height: float,
    card_width: float,
    card_height: float,
    style: TrickStyle | None = None,
) -> tuple[float, float]:
    """E-N overlap in pixels. On a plus this is ``(1+o)/2`` of the card, not ``o``."""
    pos = trick_card_positions(
        table_width, table_height, card_width, card_height, style=style,
    )
    nx, ny = pos["bot2"]
    ex, ey = pos["bot3"]
    return _rect_overlap(nx, ny, ex, ey, card_width, card_height)


def trick_axis_overlap(
    table_width: float,
    table_height: float,
    card_width: float,
    card_height: float,
    style: TrickStyle | None = None,
) -> tuple[float, float]:
    """N-S and E-W overlap (pixels). Negative = gap. Kept for tests/logging."""
    pos = trick_card_positions(
        table_width, table_height, card_width, card_height, style=style,
    )
    sx, sy = pos["player"]
    nx, ny = pos["bot2"]
    wx, wy = pos["bot1"]
    ex, ey = pos["bot3"]
    ns = (sy + card_height) - ny
    ew = (wx + card_width) - ex
    return ns, ew


def apply_table_layout_geometry(
    table,
    window_width: float,
    window_height: float,
) -> tuple[float, float, float, float]:
    """Push compute_layout table box onto the widget (single owner — not KV hints)."""
    f = compute_layout(window_width, window_height)
    # Clear any leftover hints so FloatLayout.do_layout cannot yank pos back to (0,0).
    table.pos_hint = {}
    table.size_hint = (None, None)
    # Size before pos: some binds fire on size and must already see the design rect.
    table.size = (f.table_width, f.table_height)
    table.pos = (f.table_x, f.table_y)
    return f.table_box


def live_table_box(
    table,
    window_width: float,
    window_height: float,
) -> tuple[float, float, float, float]:
    """Table rect for trick math — always compute_layout (widget may still be at 0,0).

    Call apply_table_layout_geometry before parenting trick cards so the widget
    matches this box. Never trust table.x/y alone: KV/FloatLayout can leave them
    at the origin while size_hint already applied a non-zero size.
    """
    del table  # geometry source of truth is compute_layout, not the widget
    return compute_layout(window_width, window_height).table_box


def trick_card_window_pos(
    seat: str,
    window_width: float,
    window_height: float,
    table=None,
    style: TrickStyle | None = None,
) -> tuple[float, float]:
    """Window pixel bottom-left for a trick card (design table + compass local pos)."""
    f = compute_layout(window_width, window_height)
    tx, ty, tw, th = live_table_box(table, window_width, window_height)
    _size, positions = table_trick_layout(
        tw, th, f.card_width, f.card_height, style=style,
    )
    lx, ly = positions[seat]
    return tx + lx, ty + ly


def font_for_box(
    box_height: float,
    design_height: float,
    design_font: float,
    *,
    min_px: float = FONT_MIN_PX,
    max_px: float = FONT_MAX_PX,
) -> float:
    if box_height <= 0 or design_height <= 0:
        return design_font
    return max(min_px, min(max_px * 2, design_font * box_height / design_height))


def seat_pixel_pos(seat: str, window_width: float, window_height: float) -> tuple[float, float]:
    layout = SEATS_LAYOUT[seat]
    return window_width * layout.x, window_height * layout.y


def seat_pixel_size(window_width: float, window_height: float) -> tuple[float, float]:
    return window_width * SEAT_WIDGET.width, window_height * SEAT_WIDGET.height


def seat_pixel_rect(
    seat: str,
    window_width: float,
    window_height: float,
) -> tuple[float, float, float, float]:
    """Seat avatar box in window pixels (x, y, width, height)."""
    sx, sy = seat_pixel_pos(seat, window_width, window_height)
    sw, sh = seat_pixel_size(window_width, window_height)
    return sx, sy, sw, sh


def rects_overlap(
    ax: float,
    ay: float,
    aw: float,
    ah: float,
    bx: float,
    by: float,
    bw: float,
    bh: float,
    *,
    margin: float = 0.0,
) -> bool:
    return (
        ax < bx + bw + margin
        and ax + aw + margin > bx
        and ay < by + bh + margin
        and ay + ah + margin > by
    )


def trick_cross_window_rects(
    window_width: float,
    window_height: float,
    table=None,
    style: TrickStyle | None = None,
) -> dict[str, tuple[float, float, float, float]]:
    """Each trick card as window pixel rect (x, y, w, h) — for regression tests."""
    f = compute_layout(window_width, window_height)
    tx, ty, tw, th = live_table_box(table, window_width, window_height)
    trick_size, positions = table_trick_layout(
        tw, th, f.card_width, f.card_height, style=style,
    )
    tcw, tch = trick_size
    return {
        seat: (tx + lx, ty + ly, tcw, tch)
        for seat, (lx, ly) in positions.items()
    }


def hand_card_window_rects(
    window_width: float,
    window_height: float,
    counts: dict[str, int] | None = None,
) -> dict[str, list[tuple[float, float, float, float]]]:
    """Every hand card as a window rect — for trick-vs-hand clearance checks."""
    f = compute_layout(window_width, window_height)
    per_seat = counts or {seat: 8 for seat in TRICK_SEATS}
    suits = ("spades", "hearts", "clubs", "diamonds")
    rects: dict[str, list[tuple[float, float, float, float]]] = {}
    for seat, count in per_seat.items():
        cards = [
            type("C", (), {"suit": suits[i * len(suits) // max(count, 1)]})()
            for i in range(count)
        ]
        positions = hand_fan_positions(
            seat, cards, window_width, window_height,
            suit_gaps=(seat == "player"), card_size=f.card_size,
        )
        rects[seat] = [(x, y, f.card_width, f.card_height) for x, y in positions]
    return rects


def layout_snapshot(
    window_width: float,
    window_height: float,
    style: TrickStyle | None = None,
) -> dict:
    """Headless metrics for tests and debug logging.

    Pass the live ``style`` when logging a real trick, or the compass in the log
    is the default plus while the screen shows something else.
    """
    f = compute_layout(window_width, window_height)
    trick_size, _positions = table_trick_layout(
        f.table_width, f.table_height, f.card_width, f.card_height, style=style,
    )
    cross = trick_cross_window_rects(window_width, window_height, style=style)
    tcx = f.table_x + f.table_width / 2.0
    tcy = f.table_y + f.table_height / 2.0
    sample_cards = [type("C", (), {"suit": s})() for s in ("spades", "hearts", "clubs")]
    player_pos = hand_fan_positions(
        "player", sample_cards, window_width, window_height,
        suit_gaps=True, card_size=f.card_size,
    )
    bot1_pos = hand_fan_positions(
        "bot1", sample_cards, window_width, window_height,
        suit_gaps=False, card_size=f.card_size,
    )
    return {
        "window": (window_width, window_height),
        "scale": f.scale,
        "playfield": (0.0, 0.0, window_width, window_height),
        "card_size": f.card_size,
        "trick_size": trick_size,
        "table": f.table_box,
        "table_center": (tcx, tcy),
        "trick_cross": cross,
        "status_font": f.status_font,
        "player_hand_y": player_pos[0][1] if player_pos else None,
        "player_hand_x0": player_pos[0][0] if player_pos else None,
        "bot1_hand": bot1_pos[0] if bot1_pos else None,
        "letterboxed": False,
    }


def hand_fan_positions(
    seat: str,
    cards: list,
    window_width: float,
    window_height: float,
    *,
    suit_gaps: bool,
    card_size: tuple[float, float] | None = None,
) -> list[tuple[float, float]]:
    scale = layout_scale(window_width, window_height)
    card_width, card_height = card_size or card_pixel_size(window_width, window_height)
    total = len(cards)
    if total == 0:
        return []

    if seat == "player":
        suits = [card.suit for card in cards]
        start_x, offsets, _total = player_fan_offsets(suits, card_width, window_width)
        y = window_height * PLAYER_HAND_Y
        return [(start_x + off, y) for off in offsets]

    intra_step = card_width * BOT_HAND.intra
    inter_gap = card_width * BOT_HAND.group
    offsets: list[float] = []
    current = 0.0
    for i in range(total):
        if i > 0:
            if suit_gaps and cards[i].suit != cards[i - 1].suit:
                current += inter_gap
            else:
                current += intra_step
        offsets.append(current)

    fan_width = current + card_width
    y_nudge = BOT2_Y_NUDGE * scale
    if seat == "bot2":
        start_x = 1.5 * card_width + (window_width - fan_width) / 2
        y = window_height - card_height - window_height * BOT2_TOP_MARGIN + y_nudge
    elif seat == "bot1":
        start_x = window_width * BOT1_X
        y = window_height * BOT_FAN_Y["bot1"]
    elif seat == "bot3":
        start_x = window_width * BOT3_RIGHT - fan_width
        y = window_height * BOT_FAN_Y["bot3"]
    else:
        return [(0.0, 0.0)] * total

    return [(start_x + off, y) for off in offsets]


def player_hand_bounds(window_width: float) -> tuple[float, float]:
    player = SEATS_LAYOUT["player"]
    margin = window_width * PLAYER_HAND.edge_margin
    left = window_width * (player.x + SEAT_WIDGET.width) + margin
    right = window_width - margin
    return left, right


def count_hand_gaps(suits: list[str]) -> tuple[int, int]:
    n_group = sum(1 for i in range(1, len(suits)) if suits[i] != suits[i - 1])
    n_intra = max(len(suits) - 1 - n_group, 0)
    return n_intra, n_group


def fit_player_hand_steps(
    n_intra: int,
    n_group: int,
    card_width: float,
    max_width: float,
) -> tuple[float, float]:
    intra_des = card_width * PLAYER_HAND.intra
    group_des = card_width * PLAYER_HAND.group
    intra_min = card_width * PLAYER_HAND.intra_min
    group_min = card_width * PLAYER_HAND.group_min

    def fan_width(intra: float, group: float) -> float:
        return card_width + n_intra * intra + n_group * group

    if fan_width(intra_des, group_des) <= max_width:
        return intra_des, group_des

    extra = max(max_width - card_width, 0.0)
    if n_intra + n_group == 0:
        return intra_des, group_des

    desired_extra = n_intra * intra_des + n_group * group_des
    fit_scale = extra / desired_extra if desired_extra else 1.0
    intra = max(intra_min, intra_des * fit_scale)
    group = max(group_min, group_des * fit_scale)
    if fan_width(intra, group) <= max_width:
        return intra, group

    ratio = group_des / intra_des if intra_des else 1.0
    denom = n_intra + n_group * ratio
    intra = extra / denom if denom else 0.0
    return intra, intra * ratio


def player_fan_offsets(
    suits: list[str],
    card_width: float,
    window_width: float,
) -> tuple[float, list[float], float]:
    left, right = player_hand_bounds(window_width)
    max_width = max(right - left, card_width)
    n_intra, n_group = count_hand_gaps(suits)
    intra, group = fit_player_hand_steps(n_intra, n_group, card_width, max_width)

    offsets = [0.0]
    for i in range(1, len(suits)):
        step = group if suits[i] != suits[i - 1] else intra
        offsets.append(offsets[-1] + step)
    total = (offsets[-1] if offsets else 0.0) + card_width
    start_x = left + (max_width - total) / 2 if total < max_width else left
    return start_x, offsets, total
