"""Scrollable text popup reused for rules and about/credentials."""

from __future__ import annotations

from kivy.properties import StringProperty
from kivy.uix.popup import Popup

from rules.king_rules import RULES_TEXT


class RulesPopup(Popup):
    """Scrollable text popup; reuse for rules or «О программе» credentials."""

    rules_text = StringProperty(RULES_TEXT)

    def __init__(self, title: str | None = None, text: str | None = None, **kwargs):
        super().__init__(**kwargs)
        if title is not None:
            self.title = title
        if text is not None:
            self.rules_text = text
