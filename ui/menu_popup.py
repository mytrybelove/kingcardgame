"""In-game menu popup; layout and labels live in kinggame.kv."""

from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.popup import Popup


class GameMenuPopup(Popup):
    """Main menu actions; label text reflects GameState flags on open."""

    open_game_label = StringProperty("Open game")
    auto_turn_label = StringProperty("Auto turn")
    game_layout = ObjectProperty(None)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    def refresh_labels(self) -> None:
        """Sync toggle labels from the live game state."""
        state = self.game_layout.state
        open_flag = "Да" if state.training_mode else "Нет"
        auto_flag = "Да" if state.auto_turn else "Нет"
        self.open_game_label = f"В открытую ({open_flag})"
        self.auto_turn_label = f"Автопродолжение ({auto_flag})"
        Clock.schedule_once(lambda dt: self._fit_to_content(), 0)

    def _fit_to_content(self) -> None:
        """Shrink the popup frame to the button column (no clipped/extra chrome)."""
        box = self.content
        if not box:
            return
        box.height = box.minimum_height
        self.size_hint = (None, None)
        self.width = dp(340)
        self.height = box.height + dp(60)

    def open(self, *largs, **kwargs):
        self._fit_to_content()
        return super().open(*largs, **kwargs)

    def _dismiss_and(self, fn) -> None:
        self.dismiss()
        fn()

    def on_new_game(self) -> None:
        self._dismiss_and(self.game_layout.new_game)

    def on_open_game_toggle(self) -> None:
        self._dismiss_and(self.game_layout.open_game_toggle)

    def on_theme_switch(self) -> None:
        self._dismiss_and(self.game_layout.cycle_theme)

    def on_auto_turn_toggle(self) -> None:
        self._dismiss_and(self.game_layout.toggle_auto_turn)

    def on_trick_history(self) -> None:
        self._dismiss_and(self.game_layout.show_game_results)

    def on_rules(self) -> None:
        self._dismiss_and(self.game_layout.show_rules)

    def on_game_history(self) -> None:
        self._dismiss_and(self.game_layout.show_games)

    def on_about(self) -> None:
        self._dismiss_and(self.game_layout.show_about)

    def on_exit(self) -> None:
        self._dismiss_and(self.game_layout.exit_app)
