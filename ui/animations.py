"""Deal / play / collect animations and hand layout helpers."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window

from config import SEATS
from layout import SEATS_LAYOUT, TRICK_SLOTS, card_pixel_size, hand_fan_positions
from models.card import Card
from ui.card_widget import create_card_widget, display_card_on_table

# Window-derived card size — refreshed only when the window size changes.
_cached_window_size: tuple[float, float] | None = None
_cached_card_size: tuple[float, float] | None = None


def invalidate_window_metrics() -> None:
    """Drop cached card size (call on window resize)."""
    global _cached_window_size, _cached_card_size
    _cached_window_size = None
    _cached_card_size = None


def window_card_size() -> tuple[float, float]:
    """Return (card_width, card_height) for the current window; cached until resize."""
    global _cached_window_size, _cached_card_size
    size = (float(Window.width), float(Window.height))
    if _cached_window_size != size or _cached_card_size is None:
        _cached_window_size = size
        _cached_card_size = card_pixel_size(size[0])
    return _cached_card_size


def _seat_fan_positions(layout, seat: str, cards: list) -> list[tuple[float, float]]:
    """All fan targets for one seat at the current window size."""
    suit_gaps = seat == "player" or layout.state.training_mode
    return hand_fan_positions(
        seat,
        cards,
        float(Window.width),
        float(Window.height),
        suit_gaps=suit_gaps,
        card_size=window_card_size(),
    )


def animate_dealing(layout) -> None:
    """Deal cards one-by-one from the deck center to each seat fan."""
    card_width, card_height = window_card_size()
    deck_x = (Window.width / 2) - (card_width / 2)
    deck_y = (Window.height / 2) - (card_height / 2)

    # Precompute full-hand targets once per seat (fixed until resize / re-deal).
    fan_targets = {
        seat: _seat_fan_positions(layout, seat, layout.state.hands.get(seat, []))
        for seat in SEATS
    }

    dealing_queue = []
    max_cards = max(len(layout.state.hands.get(seat, [])) for seat in SEATS)

    for i in range(max_cards):
        for seat in SEATS:
            hand = layout.state.hands.get(seat, [])
            if i < len(hand):
                dealing_queue.append((seat, hand[i], i))

    if not dealing_queue:
        return

    sound_duration = 2.0
    total_cards_count = len(dealing_queue)
    step_delay = sound_duration / max(total_cards_count - 1, 1)
    total_animation_time = ((total_cards_count - 1) * step_delay) + 0.45

    if hasattr(layout, "sounds") and layout.sounds:
        layout.sounds.play("deal")

    def deploy_next_card(_dt, current_index: int = 0):
        if current_index >= total_cards_count:
            return

        seat, card, card_index = dealing_queue[current_index]
        targets = fan_targets[seat]
        final_x, final_y = targets[card_index] if card_index < len(targets) else (0.0, 0.0)

        if seat == "player":
            is_hidden = not layout.state.player_deal_face_up()
        else:
            is_hidden = not layout.state.open_hands()

        card_widget = create_card_widget(card, on_press=None, hidden=is_hidden)
        card_widget.size = (card_width, card_height)
        card_widget.pos = (deck_x, deck_y)

        if seat == "player":
            layout.card_widgets.append(card_widget)
            card_widget.bind(on_press=layout.play_card_animated)
        else:
            layout.bot_card_widgets[seat].append(card_widget)

        layout.add_widget(card_widget)
        anim = Animation(pos=(final_x, final_y), duration=0.25, t="out_quad")
        if seat == "player":
            anim.bind(on_complete=lambda *_a, w=card_widget: w.flip(hidden=False))
        anim.start(card_widget)
        Clock.schedule_once(
            lambda dt, idx=current_index + 1: deploy_next_card(dt, idx), step_delay
        )

    def finalize_dealing(_dt):
        if hasattr(layout, "sounds") and layout.sounds:
            layout.sounds.stop("deal")
        reposition_player_hand(layout)
        layout.on_dealing_complete()

    deploy_next_card(0, 0)
    Clock.schedule_once(finalize_dealing, total_animation_time)


def calculate_card_target(
    seat: str, card_index: int, total_cards: int,
    card_width: float, card_height: float, layout,
) -> tuple[float, float]:
    """Pixel position for one card; prefers a full-hand fan compute when possible."""
    hand_cards = layout.state.hands.get(seat, [])
    cards = hand_cards[:total_cards] if total_cards else hand_cards
    positions = hand_fan_positions(
        seat,
        cards,
        float(Window.width),
        float(Window.height),
        suit_gaps=seat == "player" or layout.state.training_mode,
        card_size=(card_width, card_height),
    )
    if not positions:
        return 0.0, 0.0
    idx = min(card_index, len(positions) - 1)
    return positions[idx]


def _table_card_pixel_pos(layout, seat: str) -> tuple[float, float]:
    """Window pixel pos for a seat's trick slot inside table_layout."""
    table = layout.ids.table_layout
    hint = TRICK_SLOTS[seat]
    return (
        table.x + table.width * hint.x,
        table.y + table.height * hint.y,
    )


def play_card_animated(layout, seat: str, card: Card, card_widget=None) -> None:
    """Animate one card from hand to table; controller validates the move."""
    if not layout.controller.try_play(seat, card):
        return

    layout.controller.set_animating()
    card_width, card_height = window_card_size()

    if seat == "player" and card_widget:
        if card_widget in layout.card_widgets:
            layout.card_widgets.remove(card_widget)
        current_pixel_pos = card_widget.pos
        card_widget.disabled = True
    else:
        current_pixel_pos = None
        bot_widgets = layout.bot_card_widgets.get(seat, [])
        target = next((w for w in bot_widgets if w.card_data == card), None)
        if target:
            bot_widgets.remove(target)
            current_pixel_pos = target.pos
            layout.remove_widget(target)
        if not current_pixel_pos:
            current_pixel_pos = SEATS_LAYOUT[seat].pixel_pos(Window.width, Window.height)

        card_widget = create_card_widget(
            card, on_press=None, hidden=seat != "player" and not layout.state.training_mode
        )
        card_widget.size = (card_width, card_height)
        card_widget.pos = current_pixel_pos
        layout.add_widget(card_widget)

    table_slot = TRICK_SLOTS[seat]
    target_x, target_y = _table_card_pixel_pos(layout, seat)
    anim = Animation(pos=(target_x, target_y), duration=0.18, t="out_quad")

    if seat != "player" and not layout.state.training_mode:
        def flip_at_half(_anim, _widget, progress):
            if progress >= 0.5 and card_widget.is_hidden:
                card_widget.flip(hidden=False)
        anim.bind(on_progress=flip_at_half)

    if hasattr(layout, "sounds") and layout.sounds:
        layout.sounds.play("play")

    def on_animation_complete(*_args):
        layout.remove_widget(card_widget)
        display_card_on_table(layout.ids.table_layout, card, table_slot.pos_hint())
        if seat == "player":
            reposition_player_hand(layout)
        layout.on_play_complete(seat)

    anim.bind(on_complete=on_animation_complete)
    anim.start(card_widget)


def reposition_player_hand(layout) -> None:
    """Re-space the player's remaining hand once (hand composition may have changed)."""
    widgets = layout.card_widgets
    if not widgets:
        return

    card_width, card_height = window_card_size()
    cards = [btn.card_data for btn in widgets]
    positions = _seat_fan_positions(layout, "player", cards)
    card_size = (card_width, card_height)

    for i, card_btn in enumerate(widgets):
        card_btn.flip(False)
        card_btn.size = card_size
        if card_btn.parent == layout:
            layout.remove_widget(card_btn)
            layout.add_widget(card_btn)
        pos = positions[i] if i < len(positions) else (0.0, 0.0)
        Animation(pos=pos, duration=0.2, t="out_quad").start(card_btn)


def refresh_bot_hand_faces(layout) -> None:
    """Flip and re-space existing bot fans after training mode changes (no re-deal)."""
    hidden = not layout.state.training_mode
    for seat, widgets in layout.bot_card_widgets.items():
        if not widgets:
            continue
        cards = [w.card_data for w in widgets]
        positions = _seat_fan_positions(layout, seat, cards)
        for index, widget in enumerate(widgets):
            widget.flip(hidden=hidden)
            if index < len(positions):
                widget.pos = positions[index]


def reflow_hands_after_resize(layout) -> None:
    """Snap existing hand widgets to new geometry after a window resize."""
    invalidate_window_metrics()
    card_width, card_height = window_card_size()
    card_size = (card_width, card_height)

    if layout.card_widgets:
        cards = [btn.card_data for btn in layout.card_widgets]
        positions = _seat_fan_positions(layout, "player", cards)
        for i, btn in enumerate(layout.card_widgets):
            btn.size = card_size
            if i < len(positions):
                btn.pos = positions[i]

    for seat, widgets in layout.bot_card_widgets.items():
        if not widgets:
            continue
        cards = [w.card_data for w in widgets]
        positions = _seat_fan_positions(layout, seat, cards)
        for i, widget in enumerate(widgets):
            widget.size = card_size
            if i < len(positions):
                widget.pos = positions[i]


def animate_collect_trick(
    layout, winner_seat: str, audio_marker: str, on_complete_callback
) -> None:
    """Fly table cards to the winner and run the post-trick callback."""
    table_layout = layout.ids.table_layout
    table_cards = list(table_layout.children)
    if not table_cards:
        on_complete_callback()
        return

    if winner_seat == "player":
        global_target_x, global_target_y = Window.width / 2, Window.height * 0.04
    else:
        global_target_x, global_target_y = SEATS_LAYOUT[winner_seat].pixel_pos(
            Window.width, Window.height
        )

    target_x, target_y = table_layout.to_widget(global_target_x, global_target_y)

    if hasattr(layout, "sounds") and layout.sounds:
        if audio_marker == "win":
            layout.sounds.play("trick_win")
        elif audio_marker == "lose":
            layout.sounds.play("trick_lose")
        else:
            layout.sounds.play("play")

    cards_to_animate = len(table_cards)
    animated_count = [0]

    for card_widget in table_cards:
        w, h = card_widget.width, card_widget.height
        card_widget.size_hint = (None, None)
        card_widget.size = (w, h)
        anim = Animation(
            pos=(target_x - w * 0.25, target_y - h * 0.25),
            size=(w * 0.5, h * 0.5),
            opacity=0,
            duration=0.35,
            t="in_quad",
        )

        def on_card_arrived(_anim, _widget):
            animated_count[0] += 1
            if animated_count[0] == cards_to_animate:
                on_complete_callback()

        anim.bind(on_complete=on_card_arrived)
        anim.start(card_widget)
