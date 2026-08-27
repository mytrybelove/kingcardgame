"""Persist finished King matches to a local pickle file.

Storage: PROJECT_ROOT/data/games_history.pkl (alongside Logs/).
Pickle fits nested trick records; cards are stored as (rank, suit) tuples.
"""

from __future__ import annotations

import pickle
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from config import GAMES_HISTORY_FILE, SEATS
from models.card import Card


def _card_to_plain(card: Any) -> tuple[str, str]:
    if isinstance(card, Card):
        return card.as_tuple()
    if isinstance(card, (tuple, list)) and len(card) == 2:
        return (str(card[0]), str(card[1]))
    raise TypeError(f"Unsupported card value: {card!r}")


def _card_from_plain(value: Any) -> Card:
    if isinstance(value, Card):
        return value
    return Card.from_tuple((str(value[0]), str(value[1])))


def _tricks_to_plain(tricks: list[dict]) -> list[dict]:
    plain = []
    for trick in tricks:
        entry = {
            "leader": trick["leader"],
            "winner": trick["winner"],
            "cards": [_card_to_plain(card) for card in trick.get("cards", [])],
        }
        if "contract" in trick:
            entry["contract"] = trick["contract"]
        if "round_index" in trick:
            entry["round_index"] = int(trick["round_index"])
        plain.append(entry)
    return plain


def _tricks_from_plain(tricks: list[dict]) -> list[dict]:
    restored = []
    for trick in tricks:
        entry = {
            "leader": trick["leader"],
            "winner": trick["winner"],
            "cards": [_card_from_plain(card) for card in trick.get("cards", [])],
        }
        if "contract" in trick:
            entry["contract"] = trick["contract"]
        if "round_index" in trick:
            entry["round_index"] = int(trick["round_index"])
        restored.append(entry)
    return restored


def scores_in_seat_order(scores: dict[str, int]) -> list[int]:
    """Return scores aligned to config.SEATS."""
    return [int(scores.get(seat, 0)) for seat in SEATS]


def total_scores_by_seat(games: list[dict]) -> list[int]:
    """Sum archived match scores per seat (SEATS order)."""
    totals = [0] * len(SEATS)
    for record in games:
        scores = list(record.get("scores", []))
        for index in range(len(SEATS)):
            if index < len(scores):
                totals[index] += int(scores[index])
    return totals


def make_game_record(
    scores: dict[str, int],
    tricks: list[dict],
    *,
    finished_at: datetime | None = None,
    seat_names: dict[str, str] | None = None,
) -> dict:
    """Build one archive entry ready for pickle storage."""
    stamp = finished_at or datetime.now()
    return {
        "finished_at": stamp.strftime("%Y-%m-%d %H:%M"),
        "scores": scores_in_seat_order(scores),
        "seat_names": [
            (seat_names or {}).get(seat, seat) for seat in SEATS
        ],
        "tricks": _tricks_to_plain(tricks),
    }


def _finished_at_key(record: Any) -> str:
    if isinstance(record, dict):
        return str(record.get("finished_at", ""))
    return ""


def load_games(path: Path | None = None) -> list[dict]:
    """Load the archive newest match first; missing/corrupt files yield an empty list.

    Sorting by ``finished_at`` (zero-padded, so lexicographic == chronological) also
    repairs files written by the earlier double-reversal, which scrambled the order.
    """
    file_path = path or GAMES_HISTORY_FILE
    if not file_path.exists():
        return []
    try:
        with file_path.open("rb") as handle:
            data = pickle.load(handle)
    except (OSError, pickle.UnpicklingError, EOFError, AttributeError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    return sorted(data, key=_finished_at_key, reverse=True)


def save_games(games: list[dict], path: Path | None = None) -> Path:
    """Overwrite the archive file with the given list of records."""
    file_path = path or GAMES_HISTORY_FILE
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("wb") as handle:
        pickle.dump(games, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return file_path


def append_finished_game(
    scores: dict[str, int],
    tricks: list[dict],
    *,
    path: Path | None = None,
    finished_at: datetime | None = None,
    seat_names: dict[str, str] | None = None,
) -> dict:
    """Append one finished match and persist. Newest games stay at the front.

    ``load_games`` already returns newest-first, so insert at the front and store
    that same order. Do not reverse in one place and insert-at-front in the other.
    """
    record = make_game_record(
        scores,
        tricks,
        finished_at=finished_at,
        seat_names=seat_names,
    )
    games = load_games(path)
    games.insert(0, record)
    save_games(games, path)
    return record


def record_tricks_for_ui(record: dict) -> list[dict]:
    """Restore Card objects so TrickHistoryPopup can render the row."""
    return _tricks_from_plain(deepcopy(record.get("tricks", [])))
