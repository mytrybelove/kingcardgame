"""Compute signed trick points for the winner under the active King contract.

Compact scale used by this build: tricks 2, hearts 2, boys (J/K) 4,
queens 8, king of hearts 16, last two tricks 8 each.

Some contracts may end before the 8th trick once every scoring card is gone:
king, hearts, boys, girls (plus and minus).
"""

from __future__ import annotations

from models.card import Card
from rules.king_rules import KingContract

__all__ = [
    "legal_moves",
    "evaluate_trick",
    "calculate_scores",
    "KingContract",
    "HEARTS_LEAD_CONTRACTS",
    "EARLY_END_CONTRACTS",
    "scoring_material_remains",
    "contract_round_over",
]

HEARTS_LEAD_CONTRACTS = ("MINUS_HEARTS", "MINUS_KING", "MINUS_TOTAL", "PLUS_TOTAL")

# Contracts that stop as soon as no further scoring cards remain in hands.
EARLY_END_CONTRACTS = (
    "MINUS_HEARTS",
    "PLUS_HEARTS",
    "MINUS_BOYS",
    "PLUS_BOYS",
    "MINUS_GIRLS",
    "PLUS_GIRLS",
    "MINUS_KING",
    "PLUS_KING",
)


def _contract_name(current_contract: str | KingContract) -> str:
    if hasattr(current_contract, "name"):
        return current_contract.name
    return str(current_contract)


def scoring_material_remains(
    hands: dict[str, list[Card]],
    current_contract: str | KingContract,
) -> bool:
    """True if remaining hands still hold cards that can score under this contract.

    For contracts without early-end (tricks, last-two, total), always True so the
    caller keeps playing until eight tricks.
    """
    name = _contract_name(current_contract)
    if name not in EARLY_END_CONTRACTS:
        return True

    remaining = [card for hand in hands.values() for card in hand]
    if name in ("MINUS_KING", "PLUS_KING"):
        return any(card.rank == "K" and card.suit == "hearts" for card in remaining)
    if name in ("MINUS_HEARTS", "PLUS_HEARTS"):
        return any(card.suit == "hearts" for card in remaining)
    if name in ("MINUS_BOYS", "PLUS_BOYS"):
        return any(card.rank in ("J", "K") for card in remaining)
    if name in ("MINUS_GIRLS", "PLUS_GIRLS"):
        return any(card.rank == "Q" for card in remaining)
    return True


def contract_round_over(
    hands: dict[str, list[Card]],
    current_contract: str | KingContract,
    trick_count: int,
) -> bool:
    """True after 8 tricks, or earlier when all scoring cards for the contract are gone."""
    if trick_count >= 8:
        return True
    return not scoring_material_remains(hands, current_contract)


def legal_moves(hand: list[Card], lead_suit: str | None, current_contract: str) -> list[Card]:
    """Return cards this seat may legally play under King follow-suit and contract rules."""
    if lead_suit is None:
        if current_contract in HEARTS_LEAD_CONTRACTS:
            if any(card.suit != "hearts" for card in hand):
                return [card for card in hand if card.suit != "hearts"]
        return list(hand)

    matching = [card for card in hand if card.suit == lead_suit]
    if matching:
        return matching

    if current_contract == "MINUS_KING":
        king_of_hearts = Card("K", "hearts")
        if king_of_hearts in hand:
            return [king_of_hearts]

    return list(hand)


def evaluate_trick(table: dict[str, Card], lead_suit: str | None) -> str | None:
    """Return the seat that wins the trick (highest card in the lead suit)."""
    if not table or lead_suit is None:
        return None

    matching = {seat: card for seat, card in table.items() if card.suit == lead_suit}
    if not matching:
        return None
    return max(matching, key=matching.get)


def calculate_scores(
    table: dict[str, Card],
    current_contract: str | KingContract,
    trick_number: int,
) -> int:
    """Compute signed trick points for the winner under the active contract."""
    current_contract = _contract_name(current_contract)

    sign = -1 if "MINUS_" in current_contract else 1
    cards = list(table.values())
    king_of_hearts = Card("K", "hearts")
    points = 0

    if current_contract in ("MINUS_TRICKS", "PLUS_TRICKS"):
        points = 2
    elif current_contract in ("MINUS_HEARTS", "PLUS_HEARTS"):
        points = sum(1 for card in cards if card.suit == "hearts") * 2
    elif current_contract in ("MINUS_BOYS", "PLUS_BOYS"):
        points = sum(1 for card in cards if card.rank in ("J", "K")) * 4
    elif current_contract in ("MINUS_GIRLS", "PLUS_GIRLS"):
        points = sum(1 for card in cards if card.rank == "Q") * 8
    elif current_contract in ("MINUS_KING", "PLUS_KING"):
        points = 16 if king_of_hearts in cards else 0
    elif current_contract in ("MINUS_LAST_TWO", "PLUS_LAST_TWO"):
        points = 8 if trick_number in (7, 8) else 0
    elif current_contract in ("MINUS_TOTAL", "PLUS_TOTAL"):
        points = (
            2
            + sum(1 for c in cards if c.suit == "hearts") * 2
            + sum(1 for c in cards if c.rank in ("J", "K")) * 4
            + sum(1 for c in cards if c.rank == "Q") * 8
            + (16 if king_of_hearts in cards else 0)
            + (8 if trick_number in (7, 8) else 0)
        )

    return points * sign
