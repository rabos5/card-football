"""Shared test helpers."""

from app import cards, game


def all_cards(room: dict) -> list[str]:
    found = list(room["stack"])
    for player in room["players"].values():
        found.extend(player["hand"])
        for trick in player["won"]:
            found.extend(trick)
    found.extend(entry["card"] for entry in room["table"])
    return found


def assert_valid_room(room: dict) -> None:
    """52-card invariant: hands + stack + table + won piles, each card once."""
    found = all_cards(room)
    assert len(found) == 52, f"expected 52 cards, found {len(found)}"
    assert sorted(found) == sorted(cards.make_deck())
    slots = [entry["slot"] for entry in room["table"]]
    assert len(slots) == len(set(slots))
    assert room["host_id"] in room["players"]
    assert sorted(room["seat_order"]) == sorted(room["players"])
    assert room["next_player_id"] in room["players"]


def no_shuffle(items: list) -> None:
    """Deterministic stand-in for random shuffle (keeps order)."""


def make_room(n_players: int = 3, now: float = 1000.0) -> dict:
    """Room with players p1..pN (p1 is host). The stack is in fixed deck order,
    so stack[-1] (the top) is the last card of make_deck()."""
    room = game.new_room("ABC234", "p1", "P1", "tok1", now, no_shuffle)
    for i in range(2, n_players + 1):
        room = game.add_player(room, f"p{i}", f"P{i}", f"tok{i}", 8, now)
    return room


def top_cards(room: dict) -> list[str]:
    """Stack cards from the top down."""
    return list(reversed(room["stack"]))


assert cards  # keep import used for type checkers
