from config import BOT_LEVELS, PLAYER_MODES, SEATS, logging
from models.card import Card
from rules.trick import KingContract, calculate_scores, contract_round_over, evaluate_trick


class GameState:
    """Pure data model: hands, table, scores, contracts, and bot difficulty."""

    def __init__(self):
        self.hands: dict[str, list[Card]] = {seat: [] for seat in SEATS}
        self.table: dict[str, Card] = {}
        self.lead_suit: str | None = None
        self.contract_sequence = list(KingContract)
        self.current_round_index = 0
        self.scores: dict[str, int] = {seat: 0 for seat in SEATS}
        self.trick_count = 0
        self.bot_difficulties: dict[str, str] = {
            seat: "novice" for seat in SEATS if seat != "player"
        }
        self.player_mode = "man"
        self.training_mode = False
        self.auto_turn = False
        self.round_start_scores: dict[str, int] = {seat: 0 for seat in SEATS}

    def toggle_training_mode(self) -> bool:
        """Toggle transparent bot cards (open game / training view)."""
        self.training_mode = not self.training_mode
        return self.training_mode

    def toggle_auto_turn(self) -> bool:
        """Toggle automatic trick continuation after four cards are played."""
        self.auto_turn = not self.auto_turn
        return self.auto_turn

    def is_cheater(self) -> bool:
        """True when the table is in team-wide cheater mode."""
        return any(level == "cheater" for level in self.bot_difficulties.values())

    def open_hands(self) -> bool:
        """True in training mode: opponent hands are shown face-up."""
        return self.training_mode

    def player_deal_face_up(self) -> bool:
        """Show player faces during the deal flight only in training or cheater."""
        return self.training_mode or self.is_cheater()

    def cycle_bot_difficulty(self, seat: str) -> str:
        """Cycle one bot's level; cheater is a team mode applied to every bot."""
        if seat == "player":
            return "human"

        order = BOT_LEVELS
        current = self.bot_difficulties.get(seat, "advanced")
        next_diff = order[(order.index(current) + 1) % len(order)]

        if next_diff == "cheater" or current == "cheater":
            for bot_seat in self.bot_difficulties:
                self.bot_difficulties[bot_seat] = next_diff
        else:
            self.bot_difficulties[seat] = next_diff
        return next_diff

    def cycle_player_mode(self) -> str:
        """Cycle the player hint/avatar mode in a fixed order."""
        idx = PLAYER_MODES.index(self.player_mode)
        self.player_mode = PLAYER_MODES[(idx + 1) % len(PLAYER_MODES)]
        return self.player_mode

    @property
    def current_contract(self) -> KingContract:
        """Active King contract for this round."""
        if self.current_round_index < len(self.contract_sequence):
            return self.contract_sequence[self.current_round_index]
        return KingContract.MINUS_TRICKS

    def reset_match(self) -> None:
        """Zero running totals for a brand-new game. Do not call between contracts."""
        self.scores = {seat: 0 for seat in SEATS}
        self.current_round_index = 0
        self.trick_count = 0
        self.table.clear()
        self.lead_suit = None
        self.hands = {seat: [] for seat in SEATS}
        self.round_start_scores = {seat: 0 for seat in SEATS}

    def begin_contract(self) -> None:
        """Snapshot match totals so a foul can rewind only this contract."""
        self.round_start_scores = self.scores.copy()

    def rewind_contract(self) -> None:
        """Drop this contract's points; keep totals from earlier contracts."""
        logging.info("rewind_contract round=%s scores=%s", self.current_round_index + 1, dict(self.scores))
        self.scores = self.round_start_scores.copy()

    def load_deal(self, hands: list[list[Card]]) -> None:
        """Load a four-hand deal and reset the current trick. Scores are left unchanged."""
        self.trick_count = 0
        self.table.clear()
        self.lead_suit = None
        for seat, hand in zip(SEATS, hands):
            self.hands[seat] = sorted(hand)

    def seat_has_played(self, seat: str) -> bool:
        """True if this seat already played a card in the current trick."""
        return seat in self.table

    def play_card(self, seat: str, card: Card) -> None:
        """Move a card from hand to table; set lead suit on first card."""
        self.hands[seat].remove(card)
        self.table[seat] = card
        if self.lead_suit is None:
            self.lead_suit = card.suit

    def trick_complete(self) -> bool:
        """True when all four seats have played."""
        return len(self.table) == 4

    def process_trick_end(self) -> str | None:
        """Determine winner, apply contract scoring, increment trick count."""
        winner_seat = evaluate_trick(self.table, self.lead_suit)
        if winner_seat:
            self.trick_count += 1
            points = calculate_scores(
                self.table, self.current_contract.name, self.trick_count
            )
            self.scores[winner_seat] += points
            logging.info(
                "process_trick_end winner=%s points=%+d trick=%s contract=%s",
                winner_seat,
                points,
                self.trick_count,
                self.current_contract.name,
            )
        return winner_seat

    def clear_trick(self) -> bool:
        """Reset table; return True when the contract is finished.

        Ends after 8 tricks, or earlier for king/hearts/boys/girls once every
        scoring card has left the hands.
        """
        self.table.clear()
        self.lead_suit = None
        if contract_round_over(self.hands, self.current_contract, self.trick_count):
            logging.info(
                "contract_over round=%s trick=%s/8 contract=%s early=%s",
                self.current_round_index + 1,
                self.trick_count,
                self.current_contract.name,
                self.trick_count < 8,
            )
            self.current_round_index += 1
            return True
        return False

    def hand_count(self, seat: str) -> int:
        """Number of cards remaining in a seat's hand."""
        return len(self.hands[seat])

    def find_king_holder(self) -> str:
        """Return the seat holding the King of Hearts, or player as fallback."""
        king = Card("K", "hearts")
        for seat, hand in self.hands.items():
            if king in hand:
                return seat
        return "player"
