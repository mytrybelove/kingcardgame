import random
from enum import Enum, auto

from config import ERROR_CATCH_CHANCE, SEATS, logging
from models.card import Card
from models.game_state import GameState
from rules.trick import legal_moves


class Phase(Enum):
    """High-level game loop phases driven by the controller."""

    DEALING = auto()
    WAITING_FOR_PLAY = auto()
    ANIMATING = auto()
    TRICK_COMPLETE = auto()
    GAME_OVER = auto()


def next_seat(seat: str) -> str:
    """Return the next seat clockwise around the table."""
    i = SEATS.index(seat)
    return SEATS[(i + 1) % len(SEATS)]


class GameController:
    """Turn order, phase gating, and play validation on top of GameState."""

    def __init__(self):
        self.state = GameState()
        self.phase = Phase.DEALING
        self.current_seat = "player"
        self.trick_leader = "player"
        self.player_erred = False

    def can_play(self, seat: str, card: Card) -> bool:
        """Return True if this seat may legally play this card right now."""
        if self.phase != Phase.WAITING_FOR_PLAY or seat != self.current_seat:
            return False
        if self.state.seat_has_played(seat):
            return False
        moves = legal_moves(
            self.state.hands[seat], self.state.lead_suit, self.state.current_contract.name
        )
        return card in moves

    def catch_chance(self) -> float:
        """Foul notice rate from the sharpest bot currently at the table."""
        diffs = self.state.bot_difficulties.values()
        if not diffs:
            return ERROR_CATCH_CHANCE["advanced"]
        return max(ERROR_CATCH_CHANCE.get(d, 0.4) for d in diffs)

    def bots_notice_error(self) -> bool:
        """Roll whether any opponent notices an illegal human play."""
        return random.random() < self.catch_chance()

    def try_play(self, seat: str, card: Card) -> bool:
        """Apply a play. Human fouls are allowed; bots may notice by skill."""
        if self.phase != Phase.WAITING_FOR_PLAY or seat != self.current_seat:
            logging.info("try_play rejected seat=%s card=%s phase=%s turn=%s", seat, card, self.phase.name, self.current_seat)
            return False
        if self.state.seat_has_played(seat):
            logging.info("try_play rejected seat=%s already played", seat)
            return False
        if card not in self.state.hands[seat]:
            logging.info("try_play rejected seat=%s card=%s not in hand", seat, card)
            return False

        hand = self.state.hands[seat]
        moves = legal_moves(hand, self.state.lead_suit, self.state.current_contract.name)

        if seat == "player" and card not in moves:
            # Soft table: only "bite" if a bot notices; else play stands.
            if self.bots_notice_error():
                self.player_erred = True
                logging.info("foul player card=%s lead=%s (bot noticed)", card, self.state.lead_suit)
            else:
                logging.info("foul player card=%s lead=%s (unnoticed)", card, self.state.lead_suit)
        elif seat != "player" and card not in moves:
            logging.info("try_play rejected bot=%s illegal card=%s", seat, card)
            return False

        self.state.play_card(seat, card)
        if self.state.trick_complete():
            self.phase = Phase.TRICK_COMPLETE
            logging.info("try_play seat=%s card=%s trick_complete", seat, card)
        else:
            self.current_seat = next_seat(seat)
            logging.info("try_play seat=%s card=%s next=%s", seat, card, self.current_seat)
        return True

    def on_play_complete(self, seat: str) -> None:
        """Called when a card animation finishes; restore playable phase."""
        if self.phase == Phase.ANIMATING:
            self.phase = (
                Phase.TRICK_COMPLETE if self.state.trick_complete() else Phase.WAITING_FOR_PLAY
            )

    def on_dealing_done(self) -> None:
        """End dealing phase; first leader may now play."""
        self.phase = Phase.WAITING_FOR_PLAY
        self.current_seat = self.trick_leader
        logging.info("on_dealing_done leader=%s", self.trick_leader)

    def start_round(self) -> None:
        """Reset trick state. Requires hands to be loaded first (King of Hearts leads)."""
        self.phase = Phase.DEALING
        self.player_erred = False
        king_leader = self.state.find_king_holder()
        self.trick_leader = king_leader
        self.current_seat = king_leader
        logging.info("start_round king_holder=%s", king_leader)

    def finish_trick(self) -> str | None:
        """Score the current trick and return the winning seat."""
        winner = self.state.process_trick_end()
        logging.info(
            "finish_trick winner=%s trick=%s scores=%s",
            winner,
            self.state.trick_count,
            dict(self.state.scores),
        )
        return winner

    def clear_trick(self) -> bool:
        """Clear the table; return True if the contract round (8 tricks) ended."""
        round_over = self.state.clear_trick()
        if self.state.current_round_index >= len(self.state.contract_sequence):
            self.phase = Phase.GAME_OVER
        logging.info("clear_trick round_over=%s phase=%s", round_over, self.phase.name)
        return round_over

    def begin_next_trick(self, winner_seat: str) -> None:
        """Start a new trick with the previous trick winner leading."""
        self.trick_leader = winner_seat
        self.current_seat = winner_seat
        self.player_erred = False
        self.phase = Phase.WAITING_FOR_PLAY
        logging.info("begin_next_trick leader=%s", winner_seat)

    def trick_seats_ordered(self) -> list[str]:
        """Seats that have played, in play order from the trick leader."""
        start = SEATS.index(self.trick_leader)
        order = [SEATS[(start + i) % len(SEATS)] for i in range(len(SEATS))]
        return [s for s in order if s in self.state.table]

    def trick_cards_ordered(self) -> list[Card]:
        """Cards on table in play order starting from the trick leader."""
        return [self.state.table[s] for s in self.trick_seats_ordered()]

    def set_animating(self) -> None:
        """Lock input while a card flight animation runs."""
        self.phase = Phase.ANIMATING
