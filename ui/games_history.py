"""Popup listing finished matches; each row opens that game's trick history."""

from __future__ import annotations

from kivy.properties import BooleanProperty, ListProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from layout import SEATS_LAYOUT
from config import SEATS
from models.game_archive import load_games, record_tricks_for_ui, total_scores_by_seat
from ui.trick_history import TrickHistoryPopup


def _short_seat_label(name: str, seat: str) -> str:
    """Compact header: drop compass suffix like « (Юг)»."""
    if " (" in name:
        return name.split(" (", 1)[0]
    return name or seat


class GameHistoryRow(ButtonBehavior, BoxLayout):
    """One finished-match row; press opens TrickHistoryPopup for that game."""

    bg_color = ListProperty([0.15, 0.15, 0.15, 0.5])
    date_text = StringProperty("")
    score0 = StringProperty("0")
    score1 = StringProperty("0")
    score2 = StringProperty("0")
    score3 = StringProperty("0")
    date_color = ListProperty([0.45, 0.75, 1, 1])
    bold_scores = BooleanProperty(False)
    record = ObjectProperty(None, allownone=True)

    def __init__(
        self,
        index: int = 0,
        record: dict | None = None,
        *,
        date_text: str | None = None,
        scores: list[int] | None = None,
        totals_row: bool = False,
        **kwargs,
    ):
        if record is not None:
            values = list(record.get("scores", []))
            while len(values) < len(SEATS):
                values.append(0)
            label = str(record.get("finished_at", "—"))
        else:
            values = list(scores or [0] * len(SEATS))
            while len(values) < len(SEATS):
                values.append(0)
            label = date_text or "Итого"

        kwargs.setdefault("date_text", label)
        kwargs.setdefault("score0", str(values[0]))
        kwargs.setdefault("score1", str(values[1]))
        kwargs.setdefault("score2", str(values[2]))
        kwargs.setdefault("score3", str(values[3]))
        if totals_row:
            kwargs.setdefault("bg_color", [0.25, 0.35, 0.28, 0.95])
            kwargs.setdefault("date_color", [1, 1, 1, 1])
            kwargs.setdefault("bold_scores", True)
        else:
            kwargs.setdefault(
                "bg_color",
                [0.2, 0.2, 0.2, 0.55] if index % 2 == 0 else [0.15, 0.15, 0.15, 0.55],
            )
        super().__init__(**kwargs)
        self.record = record

    def on_release(self):
        if not self.record:
            return
        TrickHistoryPopup(
            history_data=record_tricks_for_ui(self.record),
            title=f"Взятки — {self.date_text}",
        ).open()


class GamesHistoryPopup(Popup):
    """Scrollable table of archived games (date + SEATS scores)."""

    def __init__(self, games: list[dict] | None = None, **kwargs):
        super().__init__(**kwargs)
        self._games = games if games is not None else load_games()

    def on_open(self):
        """Fill header names and rows from the archive."""
        self._fill_headers()
        container = self.ids.games_container
        container.clear_widgets()
        if not self._games:
            container.add_widget(
                Label(
                    text="Сохранённых игр пока нет",
                    italic=True,
                    size_hint_y=None,
                    height=40,
                )
            )
            return

        container.add_widget(
            GameHistoryRow(
                totals_row=True,
                date_text="Итого",
                scores=total_scores_by_seat(self._games),
            )
        )
        for index, record in enumerate(self._games):
            container.add_widget(GameHistoryRow(index=index, record=record))

    def _fill_headers(self) -> None:
        names = []
        if self._games:
            names = list(self._games[0].get("seat_names") or [])
        while len(names) < len(SEATS):
            names.append(SEATS_LAYOUT[SEATS[len(names)]].name)
        labels = [
            self.ids.hdr_player,
            self.ids.hdr_bot1,
            self.ids.hdr_bot2,
            self.ids.hdr_bot3,
        ]
        for seat, label, raw in zip(SEATS, labels, names):
            label.text = _short_seat_label(str(raw), seat)
