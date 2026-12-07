"""Deck helpers: make_deck, shuffle, card labels."""

import random
from collections.abc import Callable

RANKS: tuple[str, ...] = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10")
RANKS = RANKS + ("J", "Q", "K")
SUITS: tuple[str, ...] = ("S", "H", "D", "C")

RANK_NAMES: dict[str, str] = {"A": "Ace", "J": "Jack", "Q": "Queen", "K": "King"}
SUIT_NAMES: dict[str, str] = {
    "S": "Spades",
    "H": "Hearts",
    "D": "Diamonds",
    "C": "Clubs",
}


def make_deck() -> list[str]:
    """The 52 card ids in a fixed order."""
    return [rank + suit for suit in SUITS for rank in RANKS]


def system_shuffle(items: list[str]) -> None:
    """In-place shuffle backed by the OS random source."""
    random.SystemRandom().shuffle(items)


def shuffle(
    items: list[str], shuffle_fn: Callable[[list[str]], None] = system_shuffle
) -> list[str]:
    """Return a shuffled copy. `shuffle_fn` shuffles in place (injectable)."""
    result = list(items)
    shuffle_fn(result)
    return result


def card_label(card: str) -> str:
    """Human label, e.g. 'AS' -> 'Ace of Spades'."""
    rank, suit = card[:-1], card[-1]
    return f"{RANK_NAMES.get(rank, rank)} of {SUIT_NAMES[suit]}"


# Alternating colours: spades (black), hearts (red), clubs (black), diamonds (red).
SORT_SUIT_ORDER: tuple[str, ...] = ("S", "H", "C", "D")


def _rank_value(rank: str, ace_high: bool) -> int:
    if rank == "A":
        return 14 if ace_high else 1
    return {"J": 11, "Q": 12, "K": 13}.get(rank) or int(rank)


def sort_hand(
    hand: list[str], by: str, descending: bool = False, ace_high: bool = True
) -> list[str]:
    """Return the hand sorted by "suit" or "rank" (pure; input is untouched).

    By suit: suits in SORT_SUIT_ORDER, ranks ascending within a suit.
    By rank: ranks ascending, suits in SORT_SUIT_ORDER within a rank.
    `descending` reverses the whole order.
    """
    if by not in ("suit", "rank"):
        raise ValueError('Sort by "suit" or "rank"')

    def key(card: str) -> tuple[int, int]:
        rank = _rank_value(card[:-1], ace_high)
        suit = SORT_SUIT_ORDER.index(card[-1])
        return (suit, rank) if by == "suit" else (rank, suit)

    return sorted(hand, key=key, reverse=descending)
