"""Scrollable popup listing every trick played in a match, grouped by contract."""

from __future__ import annotations

from kivy.properties import ColorProperty, ListProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from models.card import format_card_text
from rules.king_rules import KingContract
from ui.fonts import suit_font_name

TRICKS_PER_CONTRACT = 8
_CONTRACTS = list(KingContract)


def contract_title_for_trick(trick: dict, global_index: int) -> str:
    """Resolve display name for the contract that owns this trick."""
    name = trick.get("contract")
    if name:
        return str(name)
    if "round_index" in trick:
        idx = int(trick["round_index"])
        if 0 <= idx < len(_CONTRACTS):
            return _CONTRACTS[idx].value
    idx = (global_index - 1) // TRICKS_PER_CONTRACT
    if 0 <= idx < len(_CONTRACTS):
        return _CONTRACTS[idx].value
    return f"Раунд {idx + 1}"


class TrickRoundHeader(BoxLayout):
    """Section title for one King contract (eight tricks)."""

    title_text = StringProperty("")

    def __init__(self, title: str, round_number: int, **kwargs):
        kwargs.setdefault("title_text", f"Раунд {round_number}: {title}")
        super().__init__(**kwargs)


class TrickRow(BoxLayout):
    """One row in the trick history table."""

    bg_color = ColorProperty([0.15, 0.15, 0.15, 0.5])

    def __init__(self, trick_num, leader, winner, cards, **kwargs):
        super().__init__(**kwargs)
        self.bg_color = [0.2, 0.2, 0.2, 0.5] if trick_num % 2 == 0 else [0.15, 0.15, 0.15, 0.5]
        self.ids.num_lbl.text = f"#{trick_num}"
        self.ids.leader_lbl.text = str(leader)
        self.ids.winner_lbl.text = str(winner)
        font = suit_font_name()
        if font:
            self.ids.cards_lbl.font_name = font
        self.ids.cards_lbl.text = ", ".join(
            format_card_text(card, symbols=font is not None) for card in cards
        )


class TrickHistoryPopup(Popup):
    """Scrollable popup listing tricks grouped under KingContract headers."""

    history_data = ListProperty([])

    def __init__(self, history_data, title: str | None = None, **kwargs):
        super().__init__(**kwargs)
        self.history_data = history_data
        if title is not None:
            self.title = title

    def on_open(self):
        """Populate the scroll area from history_data with a header every 8 tricks."""
        container = self.ids.history_container
        container.clear_widgets()

        if not self.history_data:
            container.add_widget(
                Label(text="История взяток пуста", italic=True, size_hint_y=None, height=40)
            )
            return

        last_header_key = None
        trick_in_round = 0
        for global_index, trick in enumerate(self.history_data, start=1):
            header_title = contract_title_for_trick(trick, global_index)
            header_key = trick.get("round_index", header_title)
            if header_key != last_header_key:
                round_number = (
                    int(trick["round_index"]) + 1
                    if "round_index" in trick
                    else ((global_index - 1) // TRICKS_PER_CONTRACT) + 1
                )
                container.add_widget(
                    TrickRoundHeader(title=header_title, round_number=round_number)
                )
                last_header_key = header_key
                trick_in_round = 0
            trick_in_round += 1
            container.add_widget(TrickRow(
                trick_num=trick_in_round,
                leader=trick["leader"],
                winner=trick["winner"],
                cards=trick["cards"],
            ))
