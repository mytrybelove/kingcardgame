"""Python-owned table geometry.

Chrome (Меню, status, table_layout, Продолжить) stays in kinggame.kv.
Change those pos_hint values there, not here.
Hand fan positions: hand_fan_positions() in this module (used by ui/animations.py).
What to edit here
-----------------
- Move a seat avatar:        SEATS_LAYOUT[seat].x / .y
- Avatar widget size:        SEAT_WIDGET.size_hint  AND  <BotCard> size_hint in kinggame.kv
- Move a trick card:         TRICK_SLOTS[seat]  (relative to table_layout, not the window)
- Card pixel size:           CARD_WIDTH_RATIO
- Player hand tightness:     PLAYER_HAND  (intra / group, min vs desired)
- Bot hand tightness:        BOT_HAND
- Bot / player fan anchors:  BOT_FAN_Y, BOT1_X, BOT3_RIGHT, PLAYER_HAND_Y
- Player fan slot:           PLAYER_HAND.edge_margin plus SEATS_LAYOUT['player']

Hand fan pixel positions: hand_fan_positions() — compute once per hand, not per card.
Animations cache card_pixel_size until the window is resized.

Coordinates
-----------
SeatLayout x,y     — Kivy pos_hint, BOTTOM-LEFT, fraction of KingGameLayout (the window).
TrickSlot x,y      — Kivy pos_hint, BOTTOM-LEFT, fraction of ids.table_layout.
HandSpacing values — left-edge to left-edge step as a fraction of card width.
                     group > 1.0 means a visible gap between suit groups.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from config import WINDOW_WIDTH

# Atlas playing-card cell (see images/cards.atlas). Height follows this aspect.
CARD_WIDTH_RATIO = 0.125
CARD_ASPECT = 175 / 127


@dataclass(frozen=True)
class SeatWidgetSize:
    """size_hint of each BotCard. Must match <BotCard> in kinggame.kv."""

    width: float
    height: float

    @property
    def size_hint(self) -> tuple[float, float]:
        return (self.width, self.height)


@dataclass(frozen=True)
class SeatLayout:
    """Seat avatar on the main window (KingGameLayout).

    x, y are pos_hint of the widget's bottom-left corner (0..1 of the window).
    Portraits come from the bots atlas; this record is name + anchor only.
    """

    name: str
    x: float
    y: float

    def pos_hint(self) -> dict[str, float]:
        """Kivy pos_hint for placing this avatar on KingGameLayout."""
        return {"x": self.x, "y": self.y}

    def pixel_pos(self, window_width: float, window_height: float) -> tuple[float, float]:
        """Bottom-left in window pixels."""
        return window_width * self.x, window_height * self.y


@dataclass(frozen=True)
class TrickSlot:
    """One face-up trick card, relative to table_layout (not the window).

    To shift the whole trick, move table_layout in kinggame.kv.
    To swap who sits where on the trick, change x/y here.
    """

    x: float
    y: float

    def pos_hint(self) -> dict[str, float]:
        """Kivy pos_hint for a CardButton inside ids.table_layout."""
        return {"x": self.x, "y": self.y}


@dataclass(frozen=True)
class HandSpacing:
    """Fan spacing as fractions of card width (left edge to next left edge).

    intra: same suit. group: suit change (player; keep > 1.0 to separate groups).
    intra_min / group_min: squeeze floor when the fan would overflow its slot.
    edge_margin: extra window-fraction after the avatar and before the right edge
    (player hand only).
    """

    intra: float
    group: float
    intra_min: float = 0.0
    group_min: float = 0.0
    edge_margin: float = 0.0


# --- live layout (edit these records) ---------------------------------------

SEAT_WIDGET = SeatWidgetSize(width=0.15, height=0.17)

SEATS_LAYOUT: dict[str, SeatLayout] = {
    "bot1": SeatLayout("Игрок 1 (Запад)", x=0.01, y=0.58),
    "bot2": SeatLayout("Игрок 2 (Север)", x=0.40, y=0.80),
    "bot3": SeatLayout("Игрок 3 (Восток)", x=0.84, y=0.58),
    "player": SeatLayout("Вы (Юг)", x=0.01, y=0.02),
}

TRICK_SLOTS: dict[str, TrickSlot] = {
    "player": TrickSlot(x=0.32, y=0.01),
    "bot2": TrickSlot(x=0.32, y=0.54),
    "bot1": TrickSlot(x=0.10, y=0.28),
    "bot3": TrickSlot(x=0.50, y=0.28),
}

PLAYER_HAND = HandSpacing(
    intra=0.34,
    group=1.18,
    intra_min=0.22,
    group_min=0.70,
    edge_margin=0.012,
)
BOT_HAND = HandSpacing(intra=0.12, group=0.14)

# Bot fan anchors as fractions of the window (bottom-left origin).
BOT_FAN_Y = {
    "bot1": 0.33,
    "bot2": None,  # top band: height - card_height - 0.09*height + 15px
    "bot3": 0.33,
}
BOT2_TOP_MARGIN = 0.09
BOT2_Y_NUDGE = 40.0
BOT1_X = 0.008
BOT3_RIGHT = 0.992
PLAYER_HAND_Y = 0.015


def card_pixel_size(window_width: Optional[float] = None) -> tuple[float, float]:
    """Hand-card (width, height) in pixels from the current window width."""
    w = (window_width if window_width is not None else WINDOW_WIDTH) * CARD_WIDTH_RATIO
    return w, w * CARD_ASPECT


def hand_fan_positions(
    seat: str,
    cards: list,
    window_width: float,
    window_height: float,
    *,
    suit_gaps: bool,
    card_size: tuple[float, float] | None = None,
) -> list[tuple[float, float]]:
    """Pixel (x, y) for every card in a seat fan. Call once per hand, not per card.

    ``cards`` may be Card objects or anything with a ``.suit`` attribute.
    ``suit_gaps`` enables suit-group spacing (player hand, or training open hands).
    """
    card_width, card_height = card_size or card_pixel_size(window_width)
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
    if seat == "bot2":
        start_x = 1.5 * card_width + (window_width - fan_width) / 2
        y = window_height - card_height - window_height * BOT2_TOP_MARGIN + BOT2_Y_NUDGE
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
    """Pixel (left, right) for the player fan: right of the avatar, left of the window edge."""
    player = SEATS_LAYOUT["player"]
    margin = window_width * PLAYER_HAND.edge_margin
    left = window_width * (player.x + SEAT_WIDGET.width) + margin
    right = window_width - margin
    return left, right


def count_hand_gaps(suits: list[str]) -> tuple[int, int]:
    """Return (same-suit steps, suit-change steps) along a left-to-right fan."""
    n_group = sum(1 for i in range(1, len(suits)) if suits[i] != suits[i - 1])
    n_intra = max(len(suits) - 1 - n_group, 0)
    return n_intra, n_group


def fit_player_hand_steps(
    n_intra: int,
    n_group: int,
    card_width: float,
    max_width: float,
) -> tuple[float, float]:
    """Return (intra_px, group_px) that fit in max_width.

    Uses PLAYER_HAND desired spacing when it fits; otherwise scales toward
    intra_min/group_min, then force-fits if the fan still overflows.
    """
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
    scale = extra / desired_extra if desired_extra else 1.0
    intra = max(intra_min, intra_des * scale)
    group = max(group_min, group_des * scale)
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
    """Return (start_x, per-card x offsets, total_width) for the player hand."""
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
