"""Deal / play / collect animations — motion only; geometry lives in playfield."""

from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock

from config import SEATS, logging
from layout import SEATS_LAYOUT
from models.card import Card
from ui.card_widget import create_card_widget
from ui.playfield import (
    begin_trick_style,
    card_size_for,
    clear_tricks,
    hand_fan_for,
    iter_trick_cards,
    ordered_hand_widgets,
    place_hands,
    raise_widget,
    root_size,
    sync_playfield,
    trick_target,
)

# Back-compat aliases used by game_layout / tests
layout_metrics = root_size
window_card_size = card_size_for
clear_trick_card_widgets = clear_tricks
iter_trick_card_widgets = iter_trick_cards


def invalidate_window_metrics() -> None:
    from ui.playfield import invalidate_metrics

    invalidate_metrics()


def sync_table_layout_geometry(layout):
    from ui.playfield import sync_table_zone

    return sync_table_zone(layout)


def sync_seat_widgets(layout) -> None:
    from ui.playfield import sync_seats

    sync_seats(layout)


def reflow_table_trick_cards(layout) -> None:
    from ui.playfield import place_tricks, sync_table_zone

    sync_table_zone(layout)
    place_tricks(layout)


def snap_all_hands(layout) -> None:
    """Place hands + seats + tricks after deal or resize."""
    sync_playfield(
        layout, hands=True, tricks=True, seats=True, table=True,
        restack_tricks=True, log=True,
    )


def reflow_hands_after_resize(layout) -> None:
    from models.game_controller import Phase

    if layout.controller.phase == Phase.DEALING:
        return
    ww, wh = root_size(layout)
    logging.info("reflow_hands window=%sx%s", int(ww), int(wh))
    sync_playfield(layout, restack_tricks=True, log=True)


def animate_dealing(layout) -> None:
    """Deal cards one-by-one from deck center to each seat fan (root pixels)."""
    # Seats + table zone only — do not touch trick list during deal.
    sync_playfield(layout, hands=False, tricks=False, seats=True, table=True)

    ww, wh = root_size(layout)
    card_width, card_height = card_size_for(layout)
    deck_x = (ww / 2) - (card_width / 2)
    deck_y = (wh / 2) - (card_height / 2)

    dealing_queue = []
    max_cards = max(len(layout.state.hands.get(seat, [])) for seat in SEATS)
    for i in range(max_cards):
        for seat in SEATS:
            hand = layout.state.hands.get(seat, [])
            if i < len(hand):
                dealing_queue.append((seat, hand[i], i))

    if not dealing_queue:
        return

    logging.info(
        "animate_dealing cards=%s card_size=%sx%s window=%sx%s",
        len(dealing_queue),
        int(card_width),
        int(card_height),
        int(ww),
        int(wh),
    )

    sound_duration = 2.0
    total_cards_count = len(dealing_queue)
    step_delay = sound_duration / max(total_cards_count - 1, 1)
    total_animation_time = ((total_cards_count - 1) * step_delay) + 0.45

    if hasattr(layout, "sounds") and layout.sounds:
        layout.sounds.play("deal")

    # Precompute fans once so mid-deal resize cannot scramble targets.
    fan_cache = {
        seat: hand_fan_for(layout, seat, list(layout.state.hands.get(seat, [])))
        for seat in SEATS
    }

    def deploy_next_card(_dt, current_index: int = 0):
        if current_index >= total_cards_count:
            return

        seat, card, card_index = dealing_queue[current_index]
        targets = fan_cache.get(seat) or []
        final_x, final_y = targets[card_index] if card_index < len(targets) else (deck_x, deck_y)
        cw, ch = card_size_for(layout)

        if seat == "player":
            is_hidden = not layout.state.player_deal_face_up()
        else:
            is_hidden = not layout.state.open_hands()

        card_widget = create_card_widget(card, on_press=None, hidden=is_hidden)
        card_widget.table_seat = ""
        card_widget.size_hint = (None, None)
        card_widget.size = (cw, ch)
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
        logging.info("animate_dealing complete")

        def snap_and_start(_dt2):
            snap_all_hands(layout)
            layout.on_dealing_complete()

        Clock.schedule_once(snap_and_start, 0)

    deploy_next_card(0, 0)
    Clock.schedule_once(finalize_dealing, total_animation_time)


def play_card_animated(layout, seat: str, card: Card, card_widget=None) -> None:
    """Animate the same hand widget to the trick slot (no second card spawn)."""
    if not layout.controller.try_play(seat, card):
        logging.info("play_card_animated rejected seat=%s card=%s", seat, card)
        return

    logging.info("play_card_animated seat=%s card=%s", seat, card)
    # First card of a new trick picks the compass; it stays put (even on resize)
    # until clear_tricks. Never re-draw per card.
    if len(layout.state.table) == 1:
        begin_trick_style(layout)
    layout.controller.set_animating()
    card_width, card_height = card_size_for(layout)

    if seat == "player" and card_widget:
        if card_widget in layout.card_widgets:
            layout.card_widgets.remove(card_widget)
    else:
        bot_widgets = layout.bot_card_widgets.get(seat, [])
        if card_widget is None:
            card_widget = next((w for w in bot_widgets if w.card_data == card), None)
        if card_widget in bot_widgets:
            bot_widgets.remove(card_widget)
        if card_widget is None:
            card_widget = create_card_widget(
                card, on_press=None,
                hidden=seat != "player" and not layout.state.training_mode,
            )
            card_widget.pos = SEATS_LAYOUT[seat].pixel_pos(*root_size(layout))
            layout.add_widget(card_widget)

    current_pixel_pos = tuple(card_widget.pos)
    card_widget.disabled = True
    card_widget.table_seat = ""
    card_widget.size_hint = (None, None)
    card_widget.size = (card_width, card_height)
    # This play is the top of the trick — raise before flight so it slides over.
    raise_widget(layout, card_widget)

    target_x, target_y, tw_px, th_px = trick_target(layout, seat)
    logging.info(
        "play_card_target seat=%s from=%s to=(%s,%s) trick=%sx%s",
        seat,
        (int(current_pixel_pos[0]), int(current_pixel_pos[1])),
        int(target_x),
        int(target_y),
        int(tw_px),
        int(th_px),
    )
    anim = Animation(
        pos=(target_x, target_y),
        size=(tw_px, th_px),
        duration=0.18,
        t="out_quad",
    )

    if seat != "player" and not layout.state.training_mode:
        def flip_at_half(_anim, _widget, progress):
            if progress >= 0.5 and card_widget.is_hidden:
                card_widget.flip(hidden=False)

        anim.bind(on_progress=flip_at_half)

    if hasattr(layout, "sounds") and layout.sounds:
        layout.sounds.play("play")

    def on_animation_complete(*_args):
        card_widget.table_seat = seat
        card_widget.disabled = True
        card_widget.pos_hint = {}
        card_widget.size_hint = (None, None)
        # Re-query: a resize mid-flight makes the pre-flight target stale.
        land_x, land_y, land_w, land_h = trick_target(layout, seat)
        card_widget.size = (land_w, land_h)
        card_widget.pos = (land_x, land_y)
        if card_widget.is_hidden:
            card_widget.flip(hidden=False)
        # place_hands re-adds the south fan, so raise this card after it, not before,
        # or the landed trick card ends up under the hand. Only this card — do not
        # restack the pile (that respawns z-order).
        place_hands(layout)
        raise_widget(layout, card_widget)
        layout.on_play_complete(seat)

    anim.bind(on_complete=on_animation_complete)
    anim.start(card_widget)


def reposition_bot_hand(layout, seat: str) -> None:
    ordered = ordered_hand_widgets(layout, seat)
    layout.bot_card_widgets[seat] = ordered
    if not ordered:
        return
    card_size = card_size_for(layout)
    cards = [w.card_data for w in ordered]
    positions = hand_fan_for(layout, seat, cards)
    for i, widget in enumerate(ordered):
        widget.table_seat = ""
        widget.size_hint = (None, None)
        widget.size = card_size
        if i < len(positions):
            widget.pos = positions[i]


def reposition_player_hand(layout) -> None:
    widgets = ordered_hand_widgets(layout, "player")
    layout.card_widgets = widgets
    if not widgets:
        return
    card_size = card_size_for(layout)
    cards = [w.card_data for w in widgets]
    positions = hand_fan_for(layout, "player", cards)
    for i, card_btn in enumerate(widgets):
        card_btn.table_seat = ""
        card_btn.size_hint = (None, None)
        card_btn.size = card_size
        if i < len(positions):
            card_btn.pos = positions[i]
    # Keep player cards above chrome for clicks
    for card_btn in widgets:
        if card_btn.parent is layout:
            layout.remove_widget(card_btn)
            layout.add_widget(card_btn)


def refresh_bot_hand_faces(layout) -> None:
    for seat, widgets in layout.bot_card_widgets.items():
        show = layout.state.open_hands()
        for w in widgets:
            if w.is_hidden == (not show):
                continue
            w.flip(hidden=not show)


def animate_collect_trick(layout, winner_seat: str, audio_marker: str, on_complete_callback) -> None:
    """Fly trick cards (on root) to the winner seat."""
    table_cards = iter_trick_cards(layout)
    logging.info("animate_collect_trick winner=%s cards=%s", winner_seat, len(table_cards))
    if not table_cards:
        on_complete_callback()
        return

    ww, wh = root_size(layout)
    if winner_seat == "player":
        target_x, target_y = ww / 2, wh * 0.04
    else:
        target_x, target_y = SEATS_LAYOUT[winner_seat].pixel_pos(ww, wh)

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
