"""Headless full-match simulation for bot-difficulty score studies.

Human seat picks a random card from the hand (legal or not). Noticed fouls
rewind the current contract and redeal, matching GameController / UI behaviour.
"""

from __future__ import annotations

import itertools
import logging
import random
from dataclasses import dataclass

from ai.bot import choose_card
from config import BOT_LEVELS, BOT_SEATS, SEATS
from models.card import Card
from models.deck import KingDeck
from models.game_controller import GameController, Phase
from rules.trick import legal_moves

# Independent per-seat levels (cheater is team-wide — not mixed with others).
PLAYABLE_BOT_LEVELS = tuple(level for level in BOT_LEVELS if level != "cheater")

# 10 multisets from {novice, advanced, expert} + 1 team-wide cheater = 11.
_MIXED_COMBOS: tuple[tuple[str, str, str], ...] = tuple(
    itertools.combinations_with_replacement(PLAYABLE_BOT_LEVELS, 3)
)
CHEATER_COMBO: tuple[str, str, str] = ("cheater", "cheater", "cheater")
DIFFICULTY_COMBOS: tuple[tuple[str, str, str], ...] = _MIXED_COMBOS + (CHEATER_COMBO,)


@dataclass(frozen=True)
class MatchResult:
    """Final scores after one complete 14-contract King match."""

    combo: tuple[str, str, str]
    scores: dict[str, int]
    fouls_noticed: int
    fouls_missed: int
    contracts_replayed: int


def assign_bot_difficulties(combo: tuple[str, str, str]) -> dict[str, str]:
    """Map a difficulty triple onto bot1..bot3 in seat order."""
    return {seat: level for seat, level in zip(BOT_SEATS, combo)}


def combo_label(combo: tuple[str, str, str]) -> str:
    """Short label such as 'novice/novice/advanced'."""
    return "/".join(combo)


def _with_module_random(rng: random.Random):
    """Context: drive module-level ``random`` from ``rng`` (deck / bot AI)."""

    class _Bridge:
        def __enter__(self):
            self._previous = random.getstate()
            random.setstate(rng.getstate())
            return self

        def __exit__(self, *_exc):
            rng.setstate(random.getstate())
            random.setstate(self._previous)
            return False

    return _Bridge()


def _pick_human_card(hand: list[Card], rng: random.Random) -> Card:
    """Random card from the hand — may violate follow-suit / contract rules."""
    return rng.choice(hand)


def _pick_bot_card(
    controller: GameController,
    seat: str,
    played_cards: list[Card],
    rng: random.Random,
) -> Card:
    """Legal bot play at that seat's difficulty."""
    state = controller.state
    # Match UI: any cheater at the table forces cooperative cheater AI for all bots.
    any_cheater = any(level == "cheater" for level in state.bot_difficulties.values())
    difficulty = (
        "cheater" if any_cheater else state.bot_difficulties.get(seat, "advanced")
    )
    with _with_module_random(rng):
        return choose_card(
            hand=state.hands[seat],
            lead_suit=state.lead_suit,
            current_contract=state.current_contract.name,
            difficulty=difficulty,
            played_cards=played_cards,
            table_cards=controller.trick_cards_ordered(),
            all_hands=state.hands,
        )


def simulate_match(
    combo: tuple[str, str, str],
    *,
    seed: int | None = None,
    max_contract_replays: int = 200,
) -> MatchResult:
    """Play one full match; return final seat scores and foul counters."""
    rng = random.Random(seed)
    controller = GameController()
    controller.state.bot_difficulties = assign_bot_difficulties(combo)
    controller.state.reset_match()

    fouls_noticed = 0
    fouls_missed = 0
    contracts_replayed = 0
    # Cards from completed (scored) tricks in the current contract only.
    contract_history: list[Card] = []

    # Silence per-trick controller noise during bulk runs (config root logger is DEBUG).
    root = logging.getLogger()
    previous_root = root.level
    root.setLevel(logging.WARNING)

    try:
        while controller.phase != Phase.GAME_OVER:
            if controller.state.current_round_index >= len(controller.state.contract_sequence):
                controller.phase = Phase.GAME_OVER
                break

            replays = 0
            contract_done = False
            while not contract_done:
                if replays > max_contract_replays:
                    raise RuntimeError(
                        f"Too many foul replays ({replays}) for combo={combo_label(combo)}"
                    )

                controller.state.begin_contract()
                with _with_module_random(rng):
                    deck = KingDeck()
                controller.state.load_deal(deck.deal_to_four())
                controller.start_round()
                controller.on_dealing_done()
                contract_history = []
                foul_restart = False
                # Illegal human plays in the current trick (before collect).
                illegal_this_trick = False

                while True:
                    while (
                        controller.phase == Phase.WAITING_FOR_PLAY
                        and not controller.state.trick_complete()
                    ):
                        seat = controller.current_seat
                        hand = controller.state.hands[seat]
                        if not hand:
                            raise RuntimeError(f"Empty hand for {seat} mid-trick")

                        if seat == "player":
                            card = _pick_human_card(hand, rng)
                            allowed = legal_moves(
                                hand,
                                controller.state.lead_suit,
                                controller.state.current_contract.name,
                            )
                            if card not in allowed:
                                illegal_this_trick = True
                        else:
                            card = _pick_bot_card(
                                controller, seat, contract_history, rng
                            )

                        if not controller.try_play(seat, card):
                            raise RuntimeError(
                                f"try_play failed seat={seat} card={card} "
                                f"phase={controller.phase.name}"
                            )

                    if controller.phase != Phase.TRICK_COMPLETE:
                        raise RuntimeError(
                            f"Expected TRICK_COMPLETE, got {controller.phase.name}"
                        )

                    if controller.player_erred:
                        fouls_noticed += 1
                        contracts_replayed += 1
                        controller.state.rewind_contract()
                        controller.player_erred = False
                        foul_restart = True
                        replays += 1
                        break

                    if illegal_this_trick:
                        fouls_missed += 1

                    winner = controller.finish_trick()
                    contract_history.extend(controller.trick_cards_ordered())
                    round_over = controller.clear_trick()
                    illegal_this_trick = False
                    if controller.phase == Phase.GAME_OVER:
                        contract_done = True
                        break
                    if round_over:
                        contract_done = True
                        break
                    if winner is None:
                        raise RuntimeError("Trick had no winner")
                    controller.begin_next_trick(winner)

                if foul_restart:
                    continue
                break

        scores = {seat: int(controller.state.scores[seat]) for seat in SEATS}
        return MatchResult(
            combo=combo,
            scores=scores,
            fouls_noticed=fouls_noticed,
            fouls_missed=fouls_missed,
            contracts_replayed=contracts_replayed,
        )
    finally:
        root.setLevel(previous_root)


def _stable_combo_salt(combo: tuple[str, str, str]) -> int:
    """Process-independent salt so batch seeds stay reproducible."""
    order = BOT_LEVELS
    return sum((i + 1) * (order.index(level) + 1) for i, level in enumerate(combo))


def simulate_combo_batch(
    combo: tuple[str, str, str],
    n_games: int = 21,
    *,
    base_seed: int = 20261020,
) -> list[MatchResult]:
    """Run ``n_games`` independent matches for one difficulty triple."""
    salt = _stable_combo_salt(combo) * 17
    return [
        simulate_match(combo, seed=base_seed + i * 1009 + salt)
        for i in range(n_games)
    ]
