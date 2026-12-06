"""Pure functions that transform a room dict.

Every action takes a room and returns a new room, or raises ValueError.
Inputs are never mutated.
"""

import copy
from collections.abc import Callable

from app import cards
from app.config import LOG_KEEP, MAX_PLAYERS

NAME_MAX = 20

ShuffleFn = Callable[[list[str]], None]


def _log(room: dict, text: str) -> None:
    """Append a log line to `room` in place (callers pass their own copy)."""
    room["log"].append({"seq": room["next_seq"], "text": text})
    room["next_seq"] += 1
    del room["log"][:-LOG_KEEP]


def add_log(room: dict, text: str) -> dict:
    new = copy.deepcopy(room)
    _log(new, text)
    return new


def _name(room: dict, player_id: str) -> str:
    return room["players"][player_id]["name"]


def _require_player(room: dict, player_id: str) -> None:
    if player_id not in room["players"]:
        raise ValueError("Unknown player")


def _require_host(room: dict, player_id: str) -> None:
    _require_player(room, player_id)
    if room["host_id"] != player_id:
        raise ValueError("Only the host can do that")


def _clean_name(room: dict, name: str) -> str:
    cleaned = name.strip()
    if not 1 <= len(cleaned) <= NAME_MAX:
        raise ValueError(f"Name must be 1-{NAME_MAX} characters")
    taken = {p["name"].lower() for p in room["players"].values()}
    if cleaned.lower() in taken:
        raise ValueError("That name is already taken in this room")
    return cleaned


def _make_player(player_id: str, name: str, token: str) -> dict:
    return {
        "id": player_id,
        "name": name,
        "token": token,
        "connected": True,
        "hand": [],
    }


def new_room(code: str, host_id: str, host_name: str, token: str, now: float) -> dict:
    room = {
        "code": code,
        "created_at": now,
        "last_active": now,
        "host_id": host_id,
        "phase": "lobby",
        "players": {},
        "stack": cards.make_deck(),
        "table": [],
        "next_slot": 1,
        "log": [],
        "next_seq": 1,
    }
    room["players"][host_id] = _make_player(
        host_id, _clean_name(room, host_name), token
    )
    _log(room, f"{room['players'][host_id]['name']} created the table")
    return room


def add_player(
    room: dict,
    player_id: str,
    name: str,
    token: str,
    max_players: int = MAX_PLAYERS,
    now: float | None = None,
) -> dict:
    if len(room["players"]) >= max_players:
        raise ValueError("This table is full")
    new = copy.deepcopy(room)
    cleaned = _clean_name(new, name)
    new["players"][player_id] = _make_player(player_id, cleaned, token)
    if now is not None:
        new["last_active"] = now
    _log(new, f"{cleaned} joined")
    return new


def set_connected(room: dict, player_id: str, connected: bool) -> dict:
    _require_player(room, player_id)
    new = copy.deepcopy(room)
    new["players"][player_id]["connected"] = connected
    return new


def _collect_all(room: dict) -> None:
    """Move every card from hands and table into the stack (in place)."""
    for player in room["players"].values():
        room["stack"].extend(player["hand"])
        player["hand"] = []
    room["stack"].extend(entry["card"] for entry in room["table"])
    room["table"] = []


def deal(
    room: dict,
    player_id: str,
    per_player: int,
    shuffle_fn: ShuffleFn = cards.system_shuffle,
) -> dict:
    _require_host(room, player_id)
    count = len(room["players"])
    limit = 52 // count
    if not 1 <= per_player <= limit:
        raise ValueError(f"Deal between 1 and {limit} cards each")
    new = copy.deepcopy(room)
    _collect_all(new)
    new["stack"] = cards.shuffle(new["stack"], shuffle_fn)
    players = list(new["players"].values())
    for _ in range(per_player):
        for player in players:
            player["hand"].append(new["stack"].pop(0))
    new["phase"] = "playing"
    _log(new, f"{_name(new, player_id)} dealt {per_player} cards each")
    return new


def collect(room: dict, player_id: str) -> dict:
    _require_host(room, player_id)
    new = copy.deepcopy(room)
    _collect_all(new)
    new["phase"] = "lobby"
    _log(new, f"{_name(new, player_id)} collected all cards")
    return new


def shuffle_stack(
    room: dict, player_id: str, shuffle_fn: ShuffleFn = cards.system_shuffle
) -> dict:
    _require_host(room, player_id)
    new = copy.deepcopy(room)
    new["stack"] = cards.shuffle(new["stack"], shuffle_fn)
    _log(new, f"{_name(new, player_id)} shuffled the stack")
    return new


def draw(room: dict, player_id: str) -> dict:
    _require_player(room, player_id)
    if not room["stack"]:
        raise ValueError("The stack is empty")
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"].append(new["stack"].pop())
    _log(new, f"{_name(new, player_id)} drew a card")
    return new


def _require_in_hand(room: dict, player_id: str, card: str) -> None:
    _require_player(room, player_id)
    if card not in room["players"][player_id]["hand"]:
        raise ValueError("That card is not in your hand")


def _find_slot(room: dict, slot: int) -> dict:
    for entry in room["table"]:
        if entry["slot"] == slot:
            return entry
    raise ValueError("No card in that slot")


def play(room: dict, player_id: str, card: str, face_up: bool) -> dict:
    _require_in_hand(room, player_id, card)
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"].remove(card)
    new["table"].append(
        {
            "slot": new["next_slot"],
            "card": card,
            "owner": player_id,
            "face_up": face_up,
        }
    )
    new["next_slot"] += 1
    who = _name(new, player_id)
    if face_up:
        _log(new, f"{who} played {cards.card_label(card)} face up")
    else:
        _log(new, f"{who} played a card face down")
    return new


def take(room: dict, player_id: str, slot: int) -> dict:
    _require_player(room, player_id)
    entry = _find_slot(room, slot)
    if not entry["face_up"] and entry["owner"] != player_id:
        raise ValueError("Only the owner can take a face-down card")
    new = copy.deepcopy(room)
    entry = _find_slot(new, slot)
    new["table"].remove(entry)
    new["players"][player_id]["hand"].append(entry["card"])
    who = _name(new, player_id)
    if entry["face_up"]:
        _log(new, f"{who} took {cards.card_label(entry['card'])}")
    else:
        _log(new, f"{who} took a face-down card back")
    return new


def flip(room: dict, player_id: str, slot: int) -> dict:
    _require_player(room, player_id)
    if _find_slot(room, slot)["owner"] != player_id:
        raise ValueError("Only the owner can flip this card")
    new = copy.deepcopy(room)
    entry = _find_slot(new, slot)
    entry["face_up"] = not entry["face_up"]
    who = _name(new, player_id)
    if entry["face_up"]:
        _log(new, f"{who} flipped {cards.card_label(entry['card'])} face up")
    else:
        _log(new, f"{who} flipped a card face down")
    return new


def pass_card(room: dict, player_id: str, card: str, to: str) -> dict:
    _require_in_hand(room, player_id, card)
    if to not in room["players"]:
        raise ValueError("Unknown player")
    if to == player_id:
        raise ValueError("You cannot pass a card to yourself")
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"].remove(card)
    new["players"][to]["hand"].append(card)
    _log(new, f"{_name(new, player_id)} passed a card to {_name(new, to)}")
    return new


def remove_player(room: dict, player_id: str, target_id: str) -> dict:
    """Host removes (kicks) a player; their cards return to the stack."""
    _require_host(room, player_id)
    if target_id == player_id:
        raise ValueError("You cannot remove yourself")
    if target_id not in room["players"]:
        raise ValueError("Unknown player")
    new = copy.deepcopy(room)
    target = new["players"].pop(target_id)
    new["stack"].extend(target["hand"])
    mine = [e for e in new["table"] if e["owner"] == target_id]
    new["stack"].extend(e["card"] for e in mine)
    new["table"] = [e for e in new["table"] if e["owner"] != target_id]
    _log(new, f"{_name(new, player_id)} removed {target['name']}")
    return new


def make_host(room: dict, player_id: str, target_id: str) -> dict:
    _require_host(room, player_id)
    if target_id not in room["players"]:
        raise ValueError("Unknown player")
    new = copy.deepcopy(room)
    new["host_id"] = target_id
    _log(new, f"{_name(new, target_id)} is now the host")
    return new
