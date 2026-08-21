"""King rules: contracts, legal moves, scoring (UI lives under ui/)."""

from rules.king_rules import KingContract
from rules.trick import calculate_scores, evaluate_trick, legal_moves

__all__ = ["KingContract", "calculate_scores", "evaluate_trick", "legal_moves"]
