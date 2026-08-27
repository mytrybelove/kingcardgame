"""Card widgets that pull face/back art from the active ThemeManager atlas."""

from __future__ import annotations

import os

from kivy.properties import BooleanProperty, ColorProperty, ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.button import Button

from models.card import Card, format_card_text
from ui.theme import theme_manager

# Atlas cell aspect (127×175) — hint frame must match fit_mode="contain" bounds.
CARD_FACE_ASPECT = 127 / 175


class CardButton(Button):
    """Clickable card widget with atlas image or text fallback and optional flip."""

    card_data = ObjectProperty(None)
    img_path = StringProperty("")
    has_image = BooleanProperty(False)
    is_hidden = BooleanProperty(False)
    rotation_angle = NumericProperty(0)
    table_seat = StringProperty("")
    frame_color = ColorProperty((0, 0, 0, 0))
    frame_width = NumericProperty(1)
    frame_rect = ListProperty([0.0, 0.0, 0.0, 0.0])

    def __init__(self, card: Card, hidden: bool = False, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        super().__init__(**kwargs)
        self.card_data = card
        self.is_hidden = hidden
        self.bind(size=self._sync_frame_rect, pos=self._sync_frame_rect)
        self.update_appearance()

    def _sync_frame_rect(self, *_args) -> None:
        """Match the hint border to the letterboxed card image inside the widget."""
        w, h = self.width, self.height
        if w <= 0 or h <= 0:
            return
        if w / h > CARD_FACE_ASPECT:
            img_h = h
            img_w = h * CARD_FACE_ASPECT
        else:
            img_w = w
            img_h = w / CARD_FACE_ASPECT
        inset = 3.0
        self.frame_rect = [
            (w - img_w) / 2 + inset,
            (h - img_h) / 2 + inset,
            max(img_w - 2 * inset, 1),
            max(img_h - 2 * inset, 1),
        ]

    def update_appearance(self) -> None:
        """Refresh face/back from the active theme atlas, with text fallback."""
        if self.card_data is None:
            return

        path = theme_manager.card_source(
            self.card_data.rank, self.card_data.suit, hidden=self.is_hidden
        )

        if path.startswith("atlas://") and theme_manager.atlas_exists():
            self.img_path = path
            self.has_image = True
            self.text = ""
            self.color = (1, 1, 1, 1)
            return

        if not path.startswith("atlas://") and os.path.exists(path):
            self.img_path = path
            self.has_image = True
            self.text = ""
            self.color = (1, 1, 1, 1)
            return

        self.has_image = False
        self.img_path = ""
        suit = self.card_data.suit
        self.text = format_card_text(self.card_data)
        self.color = (0, 0, 0, 1) if suit in ("spades", "clubs") else (1, 0, 0, 1)

    def apply_theme(self) -> None:
        """Re-bind art after ThemeManager switches pack."""
        self.update_appearance()

    def set_hint_frame(self, frame: str) -> None:
        """Apply a semantic hint frame for best/legal/illegal guidance."""
        palette = {
            "none": ((0, 0, 0, 0), 1),
            "best": ((0.1, 0.85, 0.2, 1), 1.35),
            "legal_other": ((0.2, 0.45, 0.95, 1), 1.2),
            "illegal": ((0.95, 0.2, 0.2, 1), 1.35),
        }
        color, width = palette.get(frame, palette["none"])
        self.hint_frame = frame
        self.frame_color = color
        self.frame_width = width

    def flip(self, hidden: bool = None) -> None:
        """Toggle or set face-up / face-down and redraw."""
        self.is_hidden = not self.is_hidden if hidden is None else hidden
        self.update_appearance()


def create_card_widget(card: Card, on_press, hidden: bool = False) -> CardButton:
    """Factory for interactive hand cards."""
    btn = CardButton(card=card, hidden=hidden)
    if on_press:
        btn.bind(on_press=on_press)
    return btn


def display_card_on_table(
    root_layout,
    card: Card,
    seat: str,
    *,
    window_width: float | None = None,
    window_height: float | None = None,
) -> CardButton:
    """Place a trick card on the root in window pixels (same space as deal/play)."""
    from ui.playfield import trick_target

    x, y, tw, th = trick_target(root_layout, seat)
    btn = CardButton(card=card, hidden=False)
    btn.table_seat = seat
    btn.pos_hint = {}
    btn.size_hint = (None, None)
    btn.size = (tw, th)
    btn.pos = (x, y)
    btn.disabled = True
    root_layout.add_widget(btn)
    return btn
