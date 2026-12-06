"""Shared test helpers."""

from app import cards, game


def all_cards(room: dict) -> list[str]:
    found = list(room["stack"])
    for player in room["players"].values():
        found.extend(player["hand"])
    found.extend(entry["card"] for entry in room["table"])
    return found


def assert_valid_room(room: dict) -> None:
    """The 52-card invariant: every card exactly once across hands/stack/table."""
    found = all_cards(room)
    assert len(found) == 52, f"expected 52 cards, found {len(found)}"
    assert sorted(found) == sorted(cards.make_deck())
    slots = [entry["slot"] for entry in room["table"]]
    assert len(slots) == len(set(slots))
    assert room["host_id"] in room["players"]


def make_room(n_players: int = 3, now: float = 1000.0) -> dict:
    """Room with players p1..pN (p1 is host), named P1..PN."""
    room = game.new_room("ABC234", "p1", "P1", "tok1", now)
    for i in range(2, n_players + 1):
        room = game.add_player(room, f"p{i}", f"P{i}", f"tok{i}", 8, now)
    return room


def no_shuffle(items: list) -> None:
    """Deterministic stand-in for random shuffle (keeps order)."""
