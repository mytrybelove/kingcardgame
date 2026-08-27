from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from ai.bot import choose_card, classify_player_moves
from audio.sound_manager import SoundManager
from config import APP_VERSION, SEATS, WINDOW_HEIGHT, logging
from layout import (
    CHROME_FONT_SIZE,
    CHROME_HEIGHT_HINT,
    SEATS_LAYOUT,
    font_for_box,
    status_font_size,
)
from models.card import SUIT_RUS
from models.deck import KingDeck
from models.game_archive import append_finished_game
from models.game_controller import GameController, Phase
from rules.king_rules import about_text
from rules.trick import evaluate_trick
from ui.animations import (
    animate_dealing,
    clear_trick_card_widgets,
    iter_trick_card_widgets,
    play_card_animated,
    refresh_bot_hand_faces,
    reflow_hands_after_resize,
)
from ui.playfield import sync_playfield
from ui.bot_layout import BotCard
from ui.card_widget import CardButton
from ui.games_history import GamesHistoryPopup
from ui.menu_popup import GameMenuPopup
from ui.rules_popup import RulesPopup
from ui.theme import theme_manager
from ui.trick_history import TrickHistoryPopup


class KingGameLayout(FloatLayout):
    """Root UI: renders table, routes input to GameController, drives animations."""

    def __init__(self, **kwargs):
        self._chrome_fonts_bound: bool = False
        super().__init__(**kwargs)
        self.ui_labels: dict[str, BotCard] = {}
        self.game_history: list[dict] = []
        self.sounds = SoundManager()
        self.controller = GameController()
        self.card_widgets: list = []
        self.bot_card_widgets = {s: [] for s in SEATS if s != "player"}
        # Trick compass is a view choice, not game state; ui.playfield owns both.
        self.trick_style = None
        self.trick_style_bag = None
        self._menu_popup: GameMenuPopup | None = None
        self._last_trick_winner: str | None = None
        self._winner_is_preview: bool = False
        self._initial_deal_started: bool = False
        self._dealing_active: bool = False

        theme_manager.on_change(lambda _t: self.refresh_theme_art())
        Clock.schedule_once(lambda dt: self.refresh_theme_art(), 0)
        self.bind(size=self._on_layout_size)
        Window.bind(on_resize=self._on_window_resize)

        self.render_opponents()
        Clock.schedule_once(lambda _dt: self._bind_chrome_fonts(), 0)
        Clock.schedule_once(self._start_when_ready, 0)

    def _start_when_ready(self, _dt) -> None:
        """Wait until Kivy has a real window size before the first deal."""
        from ui.playfield import root_size

        ww, wh = root_size(self)
        if ww < 200 or wh < 200:
            Clock.schedule_once(self._start_when_ready, 0.05)
            return
        if self._initial_deal_started:
            return
        self._initial_deal_started = True
        logging.info("layout_ready window=%sx%s layout=%sx%s", int(ww), int(wh), int(self.width), int(self.height))
        self.start_new_round()

    def on_kv_post(self, base_widget):
        self._bind_chrome_fonts()

    def _bind_chrome_fonts(self) -> None:
        """Keep menu / status / continue type scaled with the window."""
        status = self.ids.get("status_label")
        menu = self.ids.get("menu_btn")
        nxt = self.ids.get("next_turn_btn")
        if not status:
            return
        if not self._chrome_fonts_bound:
            status.bind(size=self._fit_status_font)
            if menu:
                menu.bind(size=self._fit_chrome_font)
            if nxt:
                nxt.bind(size=self._fit_chrome_font)
            self._chrome_fonts_bound = True
        self._fit_status_font(status)
        if menu:
            self._fit_chrome_font(menu)
        if nxt:
            self._fit_chrome_font(nxt)
        # Playfield owns seats/table; do not bind table.pos → reflow (feedback loop).
        if hasattr(self, "controller"):
            sync_playfield(self, hands=False, tricks=True, seats=True, table=True)
        else:
            Clock.schedule_once(lambda _dt: self._bind_chrome_fonts(), 0)

    def _schedule_geometry_reflow(self, _dt=None) -> None:
        """Reflow playfield once after layout size settles."""
        if not hasattr(self, "controller"):
            return
        from models.game_controller import Phase

        if self.controller.phase == Phase.DEALING:
            sync_playfield(self, hands=False, tricks=False, seats=True, table=True)
        else:
            reflow_hands_after_resize(self)

    def _fit_status_font(self, label, *_args) -> None:
        label.font_size = status_font_size(Window.width, Window.height)

    def _fit_chrome_font(self, widget, *_args) -> None:
        design = CHROME_HEIGHT_HINT * WINDOW_HEIGHT
        widget.font_size = font_for_box(widget.height, design, CHROME_FONT_SIZE)

    def _on_layout_size(self, _instance, _size) -> None:
        self._apply_resize()

    def _on_window_resize(self, _window, _width, _height) -> None:
        self._apply_resize()

    def _apply_resize(self) -> None:
        status = self.ids.get("status_label")
        if status:
            self._fit_status_font(status)
        logging.info(
            "resize window=%sx%s layout=%sx%s",
            int(Window.width),
            int(Window.height),
            int(self.width),
            int(self.height),
        )
        Clock.unschedule(self._schedule_geometry_reflow)
        Clock.schedule_once(self._schedule_geometry_reflow, 0)

    def open_menu(self) -> None:
        """Open the main in-game menu."""
        if self._menu_popup is None:
            self._menu_popup = GameMenuPopup(game_layout=self)
        self._menu_popup.refresh_labels()
        self._menu_popup.open()

    def new_game(self) -> None:
        """Start a full match from zero; running scores are cleared only here."""
        logging.info("new_game")
        self.game_history = []
        self.state.reset_match()
        self.controller.phase = Phase.DEALING
        self.controller.player_erred = False
        self.start_new_round()

    def open_game_toggle(self) -> None:
        """Show or hide bot hands in place — do not start a new deal."""
        self.state.toggle_training_mode()
        refresh_bot_hand_faces(self)

    def toggle_auto_turn(self) -> None:
        """Toggle automatic trick continuation after all four cards are played."""
        self.state.toggle_auto_turn()

    def exit_app(self) -> None:
        """Exit the application."""
        from kivy.app import App

        app = App.get_running_app()
        if app:
            app.stop()

    @property
    def state(self):
        """Shortcut to the controller's GameState."""
        return self.controller.state

    def _clear_card_widgets(self) -> None:
        """Remove all deal/hand card widgets from the layout tree."""
        for w in self.card_widgets:
            if w.parent:
                self.remove_widget(w)
        for widgets in self.bot_card_widgets.values():
            for w in widgets:
                if w.parent:
                    self.remove_widget(w)
        self.card_widgets = []
        self.bot_card_widgets = {s: [] for s in SEATS if s != "player"}

    def _clear_table(self) -> None:
        """Remove trick cards and hide the continue control."""
        clear_trick_card_widgets(self)
        table = self.ids.get("table_layout")
        if table:
            table.clear_widgets()
        btn = self.ids.get("next_turn_btn")
        if btn:
            btn.disabled = True
            btn.opacity = 0

    def start_new_round(self, *, replay_contract: bool = False) -> None:
        """Deal the next contract. Scores stay; replay_contract only rewinds this round."""
        if self._dealing_active:
            logging.info("start_new_round skipped: deal in progress")
            return
        if self.controller.phase == Phase.GAME_OVER:
            logging.info("start_new_round skipped: game over")
            return

        if replay_contract:
            logging.info("start_new_round replay_contract round=%s", self.state.current_round_index + 1)
            self.state.rewind_contract()
        else:
            logging.info(
                "start_new_round contract=%s round=%s/14",
                self.state.current_contract.value,
                self.state.current_round_index + 1,
            )

        self._clear_card_widgets()
        self._clear_table()
        self.controller.player_erred = False
        self._last_trick_winner = None
        self._winner_is_preview = False
        Clock.unschedule(self.bot_turns)

        Clock.schedule_once(lambda dt: self.sounds.play("shuffle"), 0.1)
        deck = KingDeck()
        self.state.load_deal(deck.deal_to_four())
        self.controller.start_round()
        self.state.begin_contract()
        self._dealing_active = True
        logging.info("deal leader=%s", self.controller.trick_leader)

        Clock.schedule_once(lambda dt: animate_dealing(self), 0.1)
        self.update_ui_labels()

    def on_dealing_complete(self) -> None:
        """Called when deal animation ends; start bot chain if a bot leads."""
        self._dealing_active = False
        self.controller.on_dealing_done()
        logging.info(
            "dealing_complete leader=%s phase=%s turn=%s",
            self.controller.trick_leader,
            self.controller.phase.name,
            self.controller.current_seat,
        )
        self.update_ui_labels()
        if self.controller.current_seat != "player":
            Clock.schedule_once(self.bot_turns, 0.1)

    def render_opponents(self) -> None:
        """Create avatar widgets for all seats including the human player."""
        for bot_id, seat in SEATS_LAYOUT.items():
            widget = BotCard(bot_id=bot_id, seat=seat, initial_count=0)
            self.ui_labels[bot_id] = widget
            self.add_widget(widget)
        self.refresh_seat_widgets()

    def refresh_seat_widgets(self) -> None:
        """Sync every seat avatar widget from GameState levels and scores."""
        for seat, widget in self.ui_labels.items():
            widget.card_count = self.state.hand_count(seat)
            widget.current_score = self.state.scores.get(seat, 0)
            if seat == "player":
                widget.apply_state(player_mode=self.state.player_mode)
            else:
                widget.apply_state(difficulty=self.state.bot_difficulties.get(seat, "novice"))
        self.refresh_player_hints()

    def current_hint_difficulty(self) -> str:
        """Bot strategy used for the green 'best' frame (never random novice)."""
        if any(diff == "cheater" for diff in self.state.bot_difficulties.values()):
            return "cheater"
        level = self.state.bot_difficulties.get("bot1", "advanced")
        return "advanced" if level == "novice" else level

    def classify_player_hints(self) -> dict:
        """Classify each player card as best, legal_other, illegal, or none."""
        if (
            self.controller.phase != Phase.WAITING_FOR_PLAY
            or self.controller.current_seat != "player"
        ):
            return {card_btn.card_data: "none" for card_btn in self.card_widgets}

        hand = list(self.state.hands["player"])
        if not hand:
            return {}

        played_cards = [card for trick in self.game_history for card in trick.get("cards", [])]
        table_cards = self.controller.trick_cards_ordered()
        return classify_player_moves(
            hand=hand,
            lead_suit=self.state.lead_suit,
            current_contract=self.state.current_contract.name,
            hint_mode=self.state.player_mode,
            difficulty=self.current_hint_difficulty(),
            played_cards=played_cards,
            table_cards=table_cards,
            all_hands=self.state.hands,
        )

    def refresh_player_hints(self) -> None:
        """Apply current hint frames to the visible player hand."""
        hint_map = self.classify_player_hints()
        for card_btn in self.card_widgets:
            card_btn.set_hint_frame(hint_map.get(card_btn.card_data, "none"))

    def cycle_theme(self, _instance=None) -> None:
        """Switch to the next visual theme and refresh card art."""
        theme_manager.cycle_theme()
        self.sounds.play("button")

    def refresh_theme_art(self) -> None:
        """Refresh felt-dependent card backs; faces stay on the shared atlas."""
        for widget in list(self.card_widgets):
            if isinstance(widget, CardButton):
                widget.apply_theme()
        for widgets in self.bot_card_widgets.values():
            for widget in widgets:
                if isinstance(widget, CardButton):
                    widget.apply_theme()
        for widget in iter_trick_card_widgets(self):
            widget.apply_theme()
        self.refresh_player_hints()

    def play_card_animated(self, card_widget) -> None:
        """Player clicked a hand card — delegate to animation (errors allowed)."""
        play_card_animated(self, "player", card_widget.card_data, card_widget)

    def on_play_complete(self, seat: str) -> None:
        """Resume phase after a card lands; show continue or schedule next bot."""
        self.controller.on_play_complete(seat)
        logging.info(
            "play_complete seat=%s phase=%s trick_cards=%s",
            seat,
            self.controller.phase.name,
            len(self.state.table),
        )

        if self.controller.phase == Phase.TRICK_COMPLETE:
            # Preview winner while the table is still full — before Continue / scoring.
            self._last_trick_winner = evaluate_trick(
                self.state.table, self.state.lead_suit
            )
            self._winner_is_preview = True
            self.update_ui_labels()
            self.refresh_player_hints()
            if self.state.auto_turn:
                self.ids.next_turn_btn.disabled = True
                self.ids.next_turn_btn.opacity = 0
                Clock.schedule_once(lambda dt: self.clear_table_and_continue(None), 0.5)
            else:
                self.ids.next_turn_btn.disabled = False
                Animation(opacity=1, duration=0.2).start(self.ids.next_turn_btn)
            return

        self._last_trick_winner = None
        self._winner_is_preview = False
        self.update_ui_labels()
        self.refresh_player_hints()
        if self.controller.current_seat != "player":
            Clock.schedule_once(self.bot_turns, 0.2)

    def bot_turns(self, *_args) -> None:
        """Play one bot card when it is that bot's turn."""
        if self.controller.phase != Phase.WAITING_FOR_PLAY:
            return

        seat = self.controller.current_seat
        if seat == "player" or self.state.seat_has_played(seat) or not self.state.hands[seat]:
            return

        played_cards = [c for trick in self.game_history for c in trick.get("cards", [])]
        table_cards = self.controller.trick_cards_ordered()
        any_cheater = any(d == "cheater" for d in self.state.bot_difficulties.values())
        difficulty = "cheater" if any_cheater else self.state.bot_difficulties.get(seat, "advanced")

        chosen = choose_card(
            hand=self.state.hands[seat],
            lead_suit=self.state.lead_suit,
            current_contract=self.state.current_contract.name,
            difficulty=difficulty,
            played_cards=played_cards,
            table_cards=table_cards,
            all_hands=self.state.hands,
        )
        logging.info("bot_turn seat=%s card=%s", seat, chosen)
        play_card_animated(self, seat, chosen)

    def update_ui_labels(self) -> None:
        """Sync card counts and scores on all seat widgets."""
        self.refresh_seat_widgets()
        self.update_contract_label()

    def update_contract_label(self) -> None:
        """Refresh the status bar with round, trick, leader, turn, and last winner."""
        if not self.ids.status_label:
            return

        leader_name = SEATS_LAYOUT[self.controller.trick_leader].name
        suit_part = (
            f" | Масть: {SUIT_RUS[self.state.lead_suit]}" if self.state.lead_suit else ""
        )

        winner = self._last_trick_winner
        if winner and winner in SEATS_LAYOUT:
            turn_part = "Ход: —"
            winner_part = f" | Берёт: {SEATS_LAYOUT[winner].name}"
            # Preview is before finish_trick increments trick_count.
            trick_shown = (
                min(self.state.trick_count + 1, 8)
                if self._winner_is_preview
                else self.state.trick_count
            )
        else:
            turn_name = SEATS_LAYOUT[self.controller.current_seat].name
            turn_part = f"Ход: {turn_name}"
            winner_part = ""
            trick_shown = self.state.trick_count

        self.ids.status_label.text = (
            f"Раунд {self.state.current_round_index + 1}/14: "
            f"{self.state.current_contract.value}\n"
            f"Взятка: {trick_shown}/8\n"
            f"Начал: {leader_name}{suit_part}\n"
            f"{turn_part}{winner_part}"
        )

    def clear_table_and_continue(self, instance) -> None:
        """Collect trick and score; only interrupt if a bot called a foul."""
        self.ids.next_turn_btn.disabled = True
        self.ids.next_turn_btn.opacity = 0
        self.sounds.play("button")

        # Unnoticed fouls already played out — only noticed ones restart the round.
        if self.controller.player_erred:
            logging.info("foul noticed — replay contract")
            self.catch_player_error()
            return

        leader = self.controller.trick_leader
        cards = self.controller.trick_cards_ordered()
        old_player_score = self.state.scores.get("player", 0)
        is_negative = "MINUS_" in self.state.current_contract.name

        winner_seat = self.controller.finish_trick()
        logging.info(
            "trick_scored leader=%s winner=%s trick=%s/8 contract=%s",
            leader,
            winner_seat,
            self.state.trick_count,
            self.state.current_contract.value,
        )
        self._last_trick_winner = winner_seat
        self._winner_is_preview = False
        self.end_of_trick(leader, winner_seat, cards)
        self.update_contract_label()

        new_player_score = self.state.scores.get("player", 0)
        if winner_seat == "player":
            if is_negative:
                audio_marker = "win" if new_player_score == old_player_score else "lose"
            else:
                audio_marker = "win" if new_player_score > old_player_score else "lose"
        else:
            audio_marker = "neutral"

        def finalize_clear_table():
            is_round_over = self.controller.clear_trick()
            clear_trick_card_widgets(self)
            table = self.ids.get("table_layout")
            if table:
                table.clear_widgets()
            if self.controller.phase == Phase.GAME_OVER:
                logging.info("game_over scores=%s", dict(self.state.scores))
                self.update_ui_labels()
                self.archive_finished_match()
                self.ids.status_label.text = "Эта Игра окончена.\nНачните новую игру."
                self.show_games()
            elif is_round_over:
                logging.info("contract_complete round=%s/14", self.state.current_round_index)
                self.start_new_round()
            else:
                logging.info("next_trick leader=%s", winner_seat)
                self._last_trick_winner = None
                self._winner_is_preview = False
                self.controller.begin_next_trick(winner_seat)
                self.update_ui_labels()
                if winner_seat != "player":
                    Clock.schedule_once(self.bot_turns, 0.3)

        from ui.animations import animate_collect_trick
        animate_collect_trick(self, winner_seat, audio_marker, finalize_clear_table)

    def end_of_trick(self, leader_name: str, winner_name: str, played_cards: list) -> None:
        """Append one trick record to match history with human-readable seat names."""
        contract = self.state.current_contract
        self.game_history.append({
            "leader": SEATS_LAYOUT[leader_name].name if leader_name in SEATS_LAYOUT else leader_name,
            "winner": SEATS_LAYOUT[winner_name].name if winner_name in SEATS_LAYOUT else winner_name,
            "cards": list(played_cards),
            "contract": contract.value,
            "round_index": self.state.current_round_index,
        })

    def catch_player_error(self) -> None:
        """Penalty only when a bot noticed the foul — restart this contract round."""
        logging.info(
            "catch_player_error tricks_played=%s round=%s",
            self.state.trick_count,
            self.state.current_round_index + 1,
        )
        self.sounds.play("trick_lose")
        chance_pct = int(self.controller.catch_chance() * 100)

        content = BoxLayout(orientation="vertical", padding=10, spacing=10)
        content.add_widget(Label(
            text=(
                "Оппоненты заметили ошибку по правилам!\n"
                "(Например, ход не в масть при её наличии).\n\n"
                f"Шанс поймать при текущем уровне ботов: ~{chance_pct}%.\n"
                "Раунд будет переигран с самого начала."
            ),
            halign="center",
        ))
        close_btn = Button(text="Переиграть раунд", size_hint_y=None, height=45)
        content.add_widget(close_btn)

        popup = Popup(
            title="Ошибка в правилах Кинга!",
            content=content,
            size_hint=(0.6, 0.4),
            auto_dismiss=False,
        )

        def reset_round_action(_btn):
            popup.dismiss()
            clear_trick_card_widgets(self)
            table = self.ids.get("table_layout")
            if table:
                table.clear_widgets()
            self.controller.player_erred = False
            tricks_to_remove = self.state.trick_count
            if tricks_to_remove > 0:
                self.game_history = self.game_history[:-tricks_to_remove]
            self.start_new_round(replay_contract=True)

        close_btn.bind(on_release=reset_round_action)
        popup.open()

    def archive_finished_match(self) -> None:
        """Persist date, SEATS-ordered scores, and trick history after game over."""
        logging.info("archive_match tricks=%s", len(self.game_history))
        append_finished_game(
            self.state.scores,
            self.game_history,
            seat_names={seat: SEATS_LAYOUT[seat].name for seat in SEATS},
        )

    def show_game_results(self) -> None:
        """Open the scrollable trick history popup after 14 contracts."""
        TrickHistoryPopup(history_data=self.game_history).open()

    def show_rules(self) -> None:
        """Open the rules popup."""
        RulesPopup().open()

    def show_games(self) -> None:
        """Open archived match list; each row can open that game's tricks."""
        GamesHistoryPopup().open()

    def show_about(self) -> None:
        """Open credentials / about text (same scroll popup as rules)."""
        RulesPopup(title="О программе", text=about_text(APP_VERSION)).open()