import random

from models.card import RANKS, SUITS, Card


class KingDeck:
    """Standard 32-card King deck (7 through Ace in four suits)."""

    def __init__(self):
        self.cards = [Card(rank, suit) for suit in SUITS for rank in RANKS]
        random.shuffle(self.cards)

    def deal_to_four(self) -> list[list[Card]]:
        """Deal eight cards to each of four seats in round-robin order."""
        return [self.cards[i::4] for i in range(4)]
