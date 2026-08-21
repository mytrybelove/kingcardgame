"""Card model: rank/suit constants and the Card value type used across the game."""

SUITS = ("spades", "hearts", "diamonds", "clubs")
RANKS = ("7", "8", "9", "10", "J", "Q", "K", "A")

SUIT_RUS = {
    "spades": "Пики",
    "hearts": "Червы",
    "diamonds": "Бубны",
    "clubs": "Трефы",
}

SUIT_ORDER = {"spades": 0, "hearts": 1, "clubs": 2, "diamonds": 3}
RANK_ORDER = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8,
    "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}
SUIT_SYMBOLS = {"spades": "♠", "hearts": "♥", "clubs": "♣", "diamonds": "♦"}
# ASCII-safe marks for fonts that lack playing-card glyphs (Kivy Roboto).
SUIT_LETTERS = {"spades": "П", "hearts": "Ч", "clubs": "Т", "diamonds": "Б"}


def format_card_text(card: "Card", *, symbols: bool = False) -> str:
    """Rank + suit mark. symbols=True needs a font that contains ♠♥♦♣ (see ui.fonts)."""
    mark = (SUIT_SYMBOLS if symbols else SUIT_LETTERS).get(card.suit, card.suit)
    return f"{card.rank}{mark}"


class Card:
    """Immutable-style card: rank + suit with comparison for sorting and trick strength."""

    __slots__ = ("rank", "suit")

    def __init__(self, rank: str, suit: str):
        self.rank = rank
        self.suit = suit

    @classmethod
    def from_tuple(cls, card: tuple[str, str]) -> "Card":
        """Build a Card from a legacy (rank, suit) tuple."""
        return cls(card[0], card[1])

    def as_tuple(self) -> tuple[str, str]:
        """Export as (rank, suit) for APIs that still expect tuples."""
        return (self.rank, self.suit)

    def __eq__(self, other):
        if not isinstance(other, Card):
            return False
        return self.rank == other.rank and self.suit == other.suit

    def __lt__(self, other: "Card") -> bool:
        """Compare by suit order first, then rank — used by sorted() and max()."""
        if not isinstance(other, Card):
            return NotImplemented
        self_suit = SUIT_ORDER.get(self.suit, -1)
        other_suit = SUIT_ORDER.get(other.suit, -1)
        if self_suit != other_suit:
            return self_suit < other_suit
        return RANK_ORDER.get(self.rank, -1) < RANK_ORDER.get(other.rank, -1)

    def __hash__(self) -> int:
        return hash((self.rank, self.suit))

    def __str__(self) -> str:
        return f"{self.rank}{SUIT_SYMBOLS.get(self.suit, self.suit)}"

    def __repr__(self) -> str:
        return f"Card(rank='{self.rank}', suit='{self.suit}')"


def sort_hand(hand: list[Card]) -> list[Card]:
    """Return a new hand sorted by suit then rank."""
    return sorted(
        hand,
        key=lambda card: (SUIT_ORDER.get(card.suit, 0), RANK_ORDER.get(card.rank, 0)),
    )
