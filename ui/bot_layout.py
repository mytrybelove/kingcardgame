"""Seat avatar widget: name, card count, score, and bot difficulty / player mode."""

from kivy.properties import ColorProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from config import WINDOW_HEIGHT, bot_avatar_uri, player_avatar_uri
from layout import (
    SEAT_CAPTION_HEIGHT_FRAC,
    SEAT_FONT_SIZE,
    SEAT_WIDGET,
    SeatLayout,
    font_for_box,
)

DIFFICULTY_TITLES = {
    "novice": "Новичок",
    "advanced": "Продвинутый",
    "expert": "Совершенный",
    "cheater": "Шулер",
}

PLAYER_MODE_TITLES = {
    "baby": "[детский]",
    "female": "[женский]",
    "man": "[зрелый]",
}

DIFFICULTY_COLORS = {
    "novice": [0.45, 0.85, 0.50, 1],
    "advanced": [0.45, 0.65, 0.95, 1],
    "expert": [0.70, 0.50, 0.90, 1],
    "cheater": [0.95, 0.45, 0.45, 1],
}

DEFAULT_TITLE = "Продвинутый"
DEFAULT_COLOR = [0.45, 0.65, 0.95, 1]


class BotCard(ButtonBehavior, BoxLayout):
    """Seat avatar showing name, card count, score, and AI difficulty."""

    bot_id = StringProperty("")
    bot_name = StringProperty("")
    avatar_source = StringProperty("")
    card_count = NumericProperty(0)
    current_score = NumericProperty(0)
    difficulty = StringProperty("")
    player_mode = StringProperty("man")
    difficulty_title = StringProperty("")
    difficulty_color = ColorProperty([0.15, 0.35, 0.2, 1])
    display_text = StringProperty("")
    caption_font_size = NumericProperty(SEAT_FONT_SIZE)

    def __init__(
        self,
        bot_id: str = "",
        seat: SeatLayout | None = None,
        initial_count: int = 0,
        **kwargs,
    ):
        if seat is not None:
            kwargs.setdefault("pos_hint", seat.pos_hint())
        self.bot_id = bot_id
        kwargs.pop("bot_id", None)
        kwargs.pop("seat", None)
        kwargs.pop("initial_count", None)
        super().__init__(**kwargs)
        if seat is not None:
            self.bot_name = seat.name
        self.card_count = initial_count
        self.bind(size=self._fit_caption_font)

    def _fit_caption_font(self, *_args) -> None:
        """Keep the three caption lines inside this seat widget."""
        design = SEAT_WIDGET.height * SEAT_CAPTION_HEIGHT_FRAC * WINDOW_HEIGHT
        box = self.height * SEAT_CAPTION_HEIGHT_FRAC
        self.caption_font_size = font_for_box(box, design, SEAT_FONT_SIZE)

    def on_kv_post(self, base_widget):
        """Apply difficulty styling once KV bindings are ready."""
        self.update_visual_style(self.difficulty)

    def on_difficulty(self, _instance, value):
        self.update_visual_style(value)

    def on_player_mode(self, _instance, _value):
        self.refresh_display_text()

    def on_card_count(self, _instance, _value):
        self.refresh_display_text()

    def on_current_score(self, _instance, _value):
        self.refresh_display_text()

    def update_visual_style(self, diff_value):
        """Set difficulty label, color, and atlas portrait for this seat/level."""
        self.difficulty_title = DIFFICULTY_TITLES.get(diff_value, DEFAULT_TITLE)
        self.difficulty_color = DIFFICULTY_COLORS.get(diff_value, DEFAULT_COLOR)
        if self.bot_id != "player" and diff_value in DIFFICULTY_TITLES:
            self.avatar_source = bot_avatar_uri(self.bot_id, diff_value)
        self.refresh_display_text()

    def apply_state(self, difficulty: str = "", player_mode: str = "man") -> None:
        """Refresh avatar and labels from GameState values for this seat."""
        if self.bot_id == "player":
            self.player_mode = player_mode
            self.avatar_source = player_avatar_uri(player_mode)
        elif difficulty:
            self.difficulty = difficulty
        self.refresh_display_text()

    def refresh_display_text(self):
        """Build the multi-line label shown under each avatar."""
        name = self.bot_name or self.bot_id
        stats = f"Карт: {self.card_count} | Очки: {self.current_score}"
        if self.bot_id == "player":
            mode_title = PLAYER_MODE_TITLES.get(self.player_mode, self.player_mode)
            self.display_text = f"[b]{name}[/b]\n{mode_title}\n{stats}"
        else:
            self.display_text = f"[b]{name}[/b]\n[{self.difficulty_title}]\n{stats}"

    def on_release(self):
        """Click cycles this seat's mode/difficulty via GameState."""
        parent_layout = self.parent
        while parent_layout and not hasattr(parent_layout, "state"):
            parent_layout = parent_layout.parent
        if not parent_layout:
            return

        if self.bot_id == "player":
            parent_layout.state.cycle_player_mode()
        else:
            parent_layout.state.cycle_bot_difficulty(self.bot_id)

        if hasattr(parent_layout, "refresh_seat_widgets"):
            parent_layout.refresh_seat_widgets()
        if hasattr(parent_layout, "sounds"):
            parent_layout.sounds.play("button")
