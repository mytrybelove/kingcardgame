"""Playfield geometry — single owner for seats, hands, and trick cards.

Coordinate space
----------------
Everything interactive is a direct child of ``KingGameLayout`` and uses
**root window pixels** (same space as Kivy ``Animation`` on the root).

``ids.table_layout`` is only a zone *marker* (size/pos from ``compute_layout``).
It must never parent hand or trick cards — that caused local-vs-window jumps
(animation to the right place, then snap to a stack near the origin).

Call ``sync_playfield(layout)`` after resize, after deal snap, and after play.
"""

from __future__ import annotations

from config import WINDOW_HEIGHT, WINDOW_WIDTH, logging
from layout import (
    apply_table_layout_geometry,
    card_pixel_size,
    compute_layout,
    hand_fan_positions,
    invalidate_layout_cache,
    layout_snapshot,
    seat_pixel_pos,
    seat_pixel_size,
    TrickStyle,
    TrickStyleBag,
    table_trick_layout,
    trick_adjacent_overlap,
    trick_axis_overlap,
    trick_effective_overlaps,
    trick_face_corner_px,
    trick_card_window_pos,
)
from ui.card_widget import CardButton

_cached_window_size: tuple[float, float] | None = None
_cached_card_size: tuple[float, float] | None = None


def _window_size() -> tuple[float, float]:
    """Kivy Window size. Imported lazily: importing it creates the real window,
    which would make this module (and its geometry) untestable headless."""
    from kivy.core.window import Window

    return float(Window.width), float(Window.height)


def root_size(layout) -> tuple[float, float]:
    """KingGameLayout pixel size — the only coordinate system for cards."""
    lw = float(getattr(layout, "width", 0) or 0)
    lh = float(getattr(layout, "height", 0) or 0)
    if lw >= 200 and lh >= 200:
        return lw, lh
    win_w, win_h = _window_size()
    w = win_w or lw
    h = win_h or lh
    if w < 1 or h < 1:
        return float(WINDOW_WIDTH), float(WINDOW_HEIGHT)
    return w, h


def invalidate_metrics() -> None:
    global _cached_window_size, _cached_card_size
    _cached_window_size = None
    _cached_card_size = None
    invalidate_layout_cache()


def card_size_for(layout=None) -> tuple[float, float]:
    """Hand/trick display size for the current root (cached until resize)."""
    global _cached_window_size, _cached_card_size
    if layout is not None:
        size = root_size(layout)
    else:
        size = _window_size()
        if size[0] < 1 or size[1] < 1:
            size = (float(WINDOW_WIDTH), float(WINDOW_HEIGHT))
    if _cached_window_size != size or _cached_card_size is None:
        _cached_window_size = size
        _cached_card_size = card_pixel_size(size[0], size[1])
    return _cached_card_size


def sync_table_zone(layout) -> tuple[float, float, float, float]:
    """Pin the empty table_layout marker to compute_layout."""
    ids = getattr(layout, "ids", None)
    table = ids.get("table_layout") if ids else None
    if not table:
        return (0.0, 0.0, 0.0, 0.0)
    return apply_table_layout_geometry(table, *root_size(layout))


def sync_seats(layout) -> None:
    """Absolute seat avatar boxes (clears KV pos_hint)."""
    if not getattr(layout, "ui_labels", None):
        return
    ww, wh = root_size(layout)
    sw, sh = seat_pixel_size(ww, wh)
    for seat_id, widget in layout.ui_labels.items():
        widget.pos_hint = {}
        widget.size_hint = (None, None)
        widget.size = (sw, sh)
        widget.pos = seat_pixel_pos(seat_id, ww, wh)


def ordered_hand_widgets(layout, seat: str) -> list:
    """Widgets in GameState hand order (not deal-append order)."""
    if seat == "player":
        widgets = layout.card_widgets
    else:
        widgets = layout.bot_card_widgets.get(seat, [])
    hand = layout.state.hands.get(seat, [])
    by_card = {w.card_data: w for w in widgets}
    ordered = [by_card[c] for c in hand if c in by_card]
    for w in widgets:
        if w not in ordered:
            ordered.append(w)
    return ordered


def hand_fan_for(layout, seat: str, cards: list | None = None) -> list[tuple[float, float]]:
    """Fan targets for one seat in root pixels."""
    ww, wh = root_size(layout)
    card_size = card_size_for(layout)
    if cards is None:
        cards = list(layout.state.hands.get(seat, []))
    suit_gaps = seat == "player" or layout.state.training_mode
    return hand_fan_positions(
        seat, cards, ww, wh, suit_gaps=suit_gaps, card_size=card_size,
    )


def place_hands(layout) -> None:
    """Snap every hand card on the root to its fan slot."""
    ww, wh = root_size(layout)
    card_size = card_size_for(layout)

    player_widgets = ordered_hand_widgets(layout, "player")
    layout.card_widgets = player_widgets
    if player_widgets:
        cards = [w.card_data for w in player_widgets]
        positions = hand_fan_positions(
            "player", cards, ww, wh, suit_gaps=True, card_size=card_size,
        )
        for i, btn in enumerate(player_widgets):
            btn.table_seat = ""
            btn.size_hint = (None, None)
            btn.size = card_size
            if i < len(positions):
                btn.pos = positions[i]

    for seat, widgets in layout.bot_card_widgets.items():
        ordered = ordered_hand_widgets(layout, seat)
        layout.bot_card_widgets[seat] = ordered
        if not ordered:
            continue
        cards = [w.card_data for w in ordered]
        positions = hand_fan_positions(
            seat, cards, ww, wh,
            suit_gaps=layout.state.training_mode,
            card_size=card_size,
        )
        for i, widget in enumerate(ordered):
            widget.table_seat = ""
            widget.size_hint = (None, None)
            widget.size = card_size
            if i < len(positions):
                widget.pos = positions[i]


def iter_trick_cards(layout) -> list:
    """Trick cards on the root, tagged with non-empty ``table_seat``."""
    return [
        child
        for child in layout.children
        if isinstance(child, CardButton) and bool(child.table_seat)
    ]


def clear_tricks(layout) -> None:
    for child in iter_trick_cards(layout):
        layout.remove_widget(child)
    layout.trick_style = None


def raise_widget(layout, widget) -> None:
    """Put ``widget`` on top of the root (Kivy: last add is drawn last)."""
    if widget is None:
        return
    if widget.parent is not None and widget.parent is not layout:
        widget.parent.remove_widget(widget)
    if widget.parent is layout:
        if layout.children and layout.children[0] is widget:
            return
        layout.remove_widget(widget)
    layout.add_widget(widget)


def stack_tricks_in_play_order(layout) -> None:
    """Draw first-played under last-played. Used after resize, not mid-flight."""
    by_seat = {w.table_seat: w for w in iter_trick_cards(layout)}
    if not by_seat:
        return
    controller = getattr(layout, "controller", None)
    if controller is not None and hasattr(controller, "trick_seats_ordered"):
        seats = [s for s in controller.trick_seats_ordered() if s in by_seat]
    else:
        seats = list(by_seat)
    for seat in seats:
        raise_widget(layout, by_seat[seat])
    logging.info("trick_z_order %s", "→".join(seats))


def live_trick_style(layout) -> TrickStyle | None:
    """Style chosen for the current trick (stable across resize until cleared)."""
    return getattr(layout, "trick_style", None)


def begin_trick_style(layout) -> TrickStyle:
    """Draw the compass for a new trick. Call once, when the first card is played."""
    bag = getattr(layout, "trick_style_bag", None)
    if bag is None:
        bag = TrickStyleBag()
        layout.trick_style_bag = bag
    style = bag.draw()
    layout.trick_style = style
    logging.info("trick_style %s remaining=%s", style.name, bag.remaining)
    return style


def place_tricks(layout, *, restack: bool = False) -> None:
    """Snap landed trick cards. Do not restack during a flight (causes a pop)."""
    ww, wh = root_size(layout)
    f = compute_layout(ww, wh)
    style = live_trick_style(layout)
    trick_size, _ = table_trick_layout(
        f.table_width, f.table_height, f.card_width, f.card_height, style=style,
    )
    cards = iter_trick_cards(layout)
    for child in cards:
        wx, wy = trick_card_window_pos(child.table_seat, ww, wh, style=style)
        child.pos_hint = {}
        child.size_hint = (None, None)
        child.size = trick_size
        child.pos = (wx, wy)
    if restack:
        stack_tricks_in_play_order(layout)
    if cards:
        sx, sy = trick_card_window_pos("player", ww, wh, style=style)
        # Log the overlaps actually placed, not the auto sliver: a stale axis=
        # number is what hid a 60% E-N pile for a whole day.
        o_w, o_h = trick_effective_overlaps(trick_size[0], trick_size[1], style)
        ns, ew = trick_axis_overlap(
            f.table_width, f.table_height, trick_size[0], trick_size[1], style=style,
        )
        en_w, en_h = trick_adjacent_overlap(
            f.table_width, f.table_height, trick_size[0], trick_size[1], style=style,
        )
        corner = trick_face_corner_px(trick_size[0], trick_size[1])
        logging.info(
            "place_tricks style=%s kind=%s cards=%s window=%sx%s hand=%sx%s trick=%sx%s same=%s "
            "south=(%s,%s) axis=%.0f%%w/%.0f%%h ns=%.0fpx ew=%.0fpx "
            "cross_EN=%.0f%%w/%.0f%%h painted_ns=%.0f painted_ew=%.0f",
            style.name if style else "plus_default",
            # hybrid spreads E/W by a full arm, so a negative ew/painted_ew is by design
            style.kind if style else "plus",
            len(cards),
            int(ww),
            int(wh),
            int(f.card_width),
            int(f.card_height),
            int(trick_size[0]),
            int(trick_size[1]),
            abs(trick_size[0] - f.card_width) < 1.0,
            int(sx),
            int(sy),
            100.0 * o_w,
            100.0 * o_h,
            ns,
            ew,
            100.0 * en_w / trick_size[0],
            100.0 * en_h / trick_size[1],
            ns - 2 * corner,
            ew - 2 * corner,
        )


def trick_target(layout, seat: str) -> tuple[float, float, float, float]:
    """Return (x, y, w, h) window rect for a compass seat."""
    ww, wh = root_size(layout)
    f = compute_layout(ww, wh)
    style = live_trick_style(layout)
    tw, th = table_trick_layout(
        f.table_width, f.table_height, f.card_width, f.card_height, style=style,
    )[0]
    x, y = trick_card_window_pos(seat, ww, wh, style=style)
    return x, y, tw, th


def sync_playfield(
    layout,
    *,
    hands: bool = True,
    tricks: bool = True,
    seats: bool = True,
    table: bool = True,
    restack_tricks: bool = False,
    log: bool = False,
) -> None:
    """One entry point after deal / play / resize."""
    invalidate_metrics()
    if table:
        sync_table_zone(layout)
    if seats:
        sync_seats(layout)
    if hands:
        place_hands(layout)
    if tricks:
        place_tricks(layout, restack=restack_tricks)
    if log and layout.card_widgets:
        ww, wh = root_size(layout)
        snap = layout_snapshot(ww, wh, live_trick_style(layout))
        p0 = layout.card_widgets[0]
        logging.info(
            "sync_playfield window=%sx%s hand=%sx%s widget=%sx%s trick=%sx%s "
            "scale=%.2f player[0]=%s table=%s south=%s",
            int(ww),
            int(wh),
            int(snap["card_size"][0]),
            int(snap["card_size"][1]),
            int(p0.width),
            int(p0.height),
            int(snap["trick_size"][0]),
            int(snap["trick_size"][1]),
            snap["scale"],
            (int(p0.x), int(p0.y)),
            tuple(int(v) for v in snap["table"]),
            tuple(int(v) for v in snap["trick_cross"]["player"][:2]),
        )
