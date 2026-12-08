"""Pure functions that transform a room dict.

Every action takes a room and returns a new room, or raises ValueError.
Inputs are never mutated. The top of the stack is index -1.
"""

import copy
import re
from collections.abc import Callable

from app import cards, config
from app.config import LOG_KEEP, MAX_PLAYERS

NAME_MAX = 20
NAME_TAKEN_MESSAGE = "That name is already taken in this room"

ShuffleFn = Callable[[list[str]], None]


# ---------- helpers ----------


def _log(room: dict, text: str) -> None:
    """Append a log line to `room` in place (callers pass their own copy)."""
    room["log"].append({"seq": room["next_seq"], "text": text})
    room["next_seq"] += 1
    del room["log"][:-LOG_KEEP]


def add_log(room: dict, text: str) -> dict:
    new = copy.deepcopy(room)
    _log(new, text)
    return new


def stamp_log(room: dict, now: float) -> dict:
    """Give log lines added since the last call the time `now`."""
    return {**room, "log": [{"ts": now, **line} for line in room["log"]]}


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
        raise ValueError(NAME_TAKEN_MESSAGE)
    return cleaned


def _make_player(player_id: str, name: str, token: str) -> dict:
    return {
        "id": player_id,
        "name": name,
        "token": token,
        "connected": True,
        "hand": [],
        "bid": "",  # short public text, e.g. "blind nil" or "3"
        "won": [],  # list of tricks; each trick is a list of card ids
        "chat_times": [],  # recent chat timestamps (rate limiting), never in views
    }


def _require_permutation(given: list[str], current: list[str], what: str) -> None:
    if len(given) != len(current) or sorted(given) != sorted(current):
        raise ValueError(f"Order must include each {what} exactly once")


# ---------- room and players ----------


def new_room(
    code: str,
    host_id: str,
    host_name: str,
    token: str,
    now: float,
    shuffle_fn: ShuffleFn = cards.system_shuffle,
) -> dict:
    room = {
        "code": code,
        "created_at": now,
        "last_active": now,
        "host_id": host_id,
        "phase": "lobby",
        "players": {},
        "seat_order": [host_id],
        "next_player_id": host_id,
        "stack": cards.shuffle(cards.make_deck(), shuffle_fn),
        "table": [],
        "next_slot": 1,
        "log": [],
        "next_seq": 1,
        "chat": [],
        "next_chat_seq": 1,
        "scorekeeper_id": None,  # None means the default, see scorekeeper_of
        "scoreboard": {"rows": [], "next_row": 1, "names": {}},
    }
    name = _clean_name(room, host_name)
    room["players"][host_id] = _make_player(host_id, name, token)
    _log(room, f"{name} created the table")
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
    new["seat_order"].append(player_id)
    if now is not None:
        new["last_active"] = now
    _log(new, f"{cleaned} joined")
    return new


def set_connected(room: dict, player_id: str, connected: bool) -> dict:
    _require_player(room, player_id)
    new = copy.deepcopy(room)
    new["players"][player_id]["connected"] = connected
    return new


def set_token(room: dict, player_id: str, token: str) -> dict:
    """Replace a player's token (reclaim); the old token stops working."""
    _require_player(room, player_id)
    new = copy.deepcopy(room)
    new["players"][player_id]["token"] = token
    return new


def make_host(room: dict, player_id: str, target_id: str) -> dict:
    _require_host(room, player_id)
    _require_player(room, target_id)
    new = copy.deepcopy(room)
    new["host_id"] = target_id
    _log(new, f"{_name(new, target_id)} is now the host")
    return new


def set_next_player(room: dict, player_id: str, target_id: str) -> dict:
    """Host highlights who deals first. The only way the highlight moves."""
    _require_host(room, player_id)
    _require_player(room, target_id)
    new = copy.deepcopy(room)
    new["next_player_id"] = target_id
    _log(new, f"{_name(new, target_id)} is next")
    return new


def reorder_players(room: dict, player_id: str, order: list[str]) -> dict:
    _require_host(room, player_id)
    _require_permutation(order, room["seat_order"], "player")
    new = copy.deepcopy(room)
    new["seat_order"] = list(order)
    _log(new, f"{_name(new, player_id)} changed the seating")
    return new


def remove_player(
    room: dict,
    player_id: str,
    target_id: str,
    shuffle_fn: ShuffleFn = cards.system_shuffle,
) -> dict:
    """Host removes (kicks) a player; hand, table cards and won piles are
    shuffled back into the stack."""
    _require_host(room, player_id)
    if target_id == player_id:
        raise ValueError("You cannot remove yourself")
    _require_player(room, target_id)
    new = copy.deepcopy(room)
    target = new["players"].pop(target_id)
    new["stack"].extend(target["hand"])
    for trick in target["won"]:
        new["stack"].extend(trick)
    new["stack"].extend(e["card"] for e in new["table"] if e["owner"] == target_id)
    new["table"] = [e for e in new["table"] if e["owner"] != target_id]
    new["stack"] = cards.shuffle(new["stack"], shuffle_fn)
    new["seat_order"].remove(target_id)
    if new["next_player_id"] == target_id:
        new["next_player_id"] = new["seat_order"][0]
    _log(new, f"{_name(new, player_id)} removed {target['name']}")
    return new


# ---------- stack actions ----------


def shuffle_stack(
    room: dict, player_id: str, shuffle_fn: ShuffleFn = cards.system_shuffle
) -> dict:
    _require_host(room, player_id)
    new = copy.deepcopy(room)
    new["stack"] = cards.shuffle(new["stack"], shuffle_fn)
    _log(new, f"{_name(new, player_id)} shuffled the stack")
    return new


def _rotation(room: dict) -> list[str]:
    """Seat order starting at the highlighted player."""
    order = room["seat_order"]
    start = order.index(room["next_player_id"])
    return order[start:] + order[:start]


def deal(room: dict, player_id: str, per_player: int) -> dict:
    """Deal like a dealer: one card at a time from the top of the stack,
    clockwise from the highlighted player, until everyone has `per_player`
    more cards. Existing hands, the table and the order of the stack are kept."""
    _require_host(room, player_id)
    rotation = _rotation(room)
    limit = len(room["stack"]) // len(rotation)
    if not 1 <= per_player <= limit:
        raise ValueError(f"Deal between 1 and {limit} cards each")
    new = copy.deepcopy(room)
    for _ in range(per_player):
        for pid in rotation:
            new["players"][pid]["hand"].append(new["stack"].pop())
    new["phase"] = "playing"
    _log(new, f"{_name(new, player_id)} dealt {per_player} cards each")
    return new


def collect_all(
    room: dict, player_id: str, shuffle_fn: ShuffleFn = cards.system_shuffle
) -> dict:
    """Gather every card (hands, table, won piles) into one shuffled stack."""
    _require_host(room, player_id)
    new = copy.deepcopy(room)
    for player in new["players"].values():
        new["stack"].extend(player["hand"])
        player["hand"] = []
        for trick in player["won"]:
            new["stack"].extend(trick)
        player["won"] = []
        player["bid"] = ""  # bids are per hand
    new["stack"].extend(e["card"] for e in new["table"])
    new["table"] = []
    new["stack"] = cards.shuffle(new["stack"], shuffle_fn)
    new["phase"] = "lobby"
    _log(new, f"{_name(new, player_id)} collected all cards")
    return new


def draw(room: dict, player_id: str) -> dict:
    _require_player(room, player_id)
    if not room["stack"]:
        raise ValueError("The stack is empty")
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"].append(new["stack"].pop())
    _log(new, f"{_name(new, player_id)} drew a card")
    return new


# ---------- table actions ----------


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


def collect_trick(room: dict, player_id: str, to: str | None = None) -> dict:
    """Move the table into one new face-down trick in `to`'s won pile.
    Anyone may collect for themselves; only the host may name someone else."""
    _require_player(room, player_id)
    target = to or player_id
    if target != player_id:
        _require_host(room, player_id)
        _require_player(room, target)
    if not room["table"]:
        raise ValueError("There are no cards on the table")
    new = copy.deepcopy(room)
    new["players"][target]["won"].append([e["card"] for e in new["table"]])
    new["table"] = []
    who = _name(new, player_id)
    if target == player_id:
        _log(new, f"{who} collected a trick")
    else:
        _log(new, f"{who} gave a trick to {_name(new, target)}")
    return new


def pass_card(room: dict, player_id: str, card: str, to: str) -> dict:
    _require_in_hand(room, player_id, card)
    _require_player(room, to)
    if to == player_id:
        raise ValueError("You cannot pass a card to yourself")
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"].remove(card)
    new["players"][to]["hand"].append(card)
    _log(new, f"{_name(new, player_id)} passed a card to {_name(new, to)}")
    return new


# ---------- hand order ----------


def reorder_hand(room: dict, player_id: str, order: list[str]) -> dict:
    _require_player(room, player_id)
    _require_permutation(order, room["players"][player_id]["hand"], "card")
    new = copy.deepcopy(room)
    new["players"][player_id]["hand"] = list(order)
    return new


def sort_hand(
    room: dict,
    player_id: str,
    by: str,
    descending: bool = False,
    ace_high: bool = True,
) -> dict:
    _require_player(room, player_id)
    new = copy.deepcopy(room)
    hand = new["players"][player_id]["hand"]
    new["players"][player_id]["hand"] = cards.sort_hand(hand, by, descending, ace_high)
    return new


# ---------- bids ----------


def _clean_bid(bid: str) -> str:
    cleaned = bid.strip()
    if len(cleaned) > config.BID_MAX_CHARS:
        raise ValueError(f"A bid can be at most {config.BID_MAX_CHARS} characters")
    if not cleaned.isprintable():
        raise ValueError("A bid can only contain printable characters")
    if re.fullmatch(r"[0-9]+", cleaned) and int(cleaned) > config.BID_MAX_NUMBER:
        raise ValueError(f"A bid can be at most {config.BID_MAX_NUMBER}")
    return cleaned


def set_bid(room: dict, player_id: str, bid: str) -> dict:
    """Set your own short, public bid (empty clears it). No log line."""
    _require_player(room, player_id)
    cleaned = _clean_bid(bid)
    new = copy.deepcopy(room)
    new["players"][player_id]["bid"] = cleaned
    return new


# ---------- scoreboard ----------
# Cells are keyed by lower-cased player name (unique at a table), so a player
# who is removed and joins again keeps their column.


def scorekeeper_of(room: dict) -> str:
    """The host's choice; otherwise a Jess; otherwise the host."""
    if room["scorekeeper_id"] in room["players"]:
        return room["scorekeeper_id"]
    for player in room["players"].values():  # join order
        if player["name"].lower().split()[0] in config.DEFAULT_SCOREKEEPER_NAMES:
            return player["id"]
    return room["host_id"]


def score_columns(room: dict) -> list[dict]:
    """Seated players in seat order, then departed players who have a score."""
    seated = [_name(room, pid) for pid in room["seat_order"]]
    columns = [{"key": name.lower(), "name": name} for name in seated]
    board = room["scoreboard"]
    present = {c["key"] for c in columns}
    for key, name in board["names"].items():
        used = any(any(row["cells"].get(key, {}).values()) for row in board["rows"])
        if key not in present and used:
            columns.append({"key": key, "name": name})
    return columns


def set_scorekeeper(room: dict, player_id: str, target_id: str) -> dict:
    _require_host(room, player_id)
    _require_player(room, target_id)
    new = copy.deepcopy(room)
    new["scorekeeper_id"] = target_id
    _log(new, f"{_name(new, target_id)} is now the scorekeeper")
    return new


def _require_scorekeeper(room: dict, player_id: str) -> None:
    _require_player(room, player_id)
    if scorekeeper_of(room) != player_id:
        raise ValueError("Only the scorekeeper can change the scoreboard")


def _row(room: dict, row_id: int) -> dict:
    for row in room["scoreboard"]["rows"]:
        if row["id"] == row_id:
            return row
    raise ValueError("That row is no longer on the scoreboard")


def _empty_cell(bid: str = "") -> dict:
    return {"bid": bid, "made": "", "score": ""}


def score_add_row(room: dict, player_id: str) -> dict:
    """New round, pre-filled with everyone's current bid."""
    _require_scorekeeper(room, player_id)
    if len(room["scoreboard"]["rows"]) >= config.SCORE_MAX_ROWS:
        raise ValueError("The scoreboard is full; clear it to keep going")
    new = copy.deepcopy(room)
    board = new["scoreboard"]
    cells = {}
    for player in new["players"].values():
        key = player["name"].lower()
        cells[key] = _empty_cell(player["bid"])
        board["names"][key] = player["name"]
    board["rows"].append({"id": board["next_row"], "cells": cells})
    board["next_row"] += 1
    return new


def _clean_score_value(field: str, value: str) -> str:
    if field == "bid":
        return _clean_bid(value)
    cleaned = value.strip()
    if field == "made" and cleaned in ("", "yes", "no"):
        return cleaned
    if field == "score":
        if re.fullmatch(r"(-?[0-9]{1,6})?", cleaned):
            return cleaned
        raise ValueError("A score must be a whole number, like 30 or -30")
    raise ValueError("Invalid scoreboard value")


def score_set(
    room: dict, player_id: str, row_id: int, key: str, field: str, value: str
) -> dict:
    _require_scorekeeper(room, player_id)
    names = {c["key"]: c["name"] for c in score_columns(room)}
    if key not in names:
        raise ValueError("Unknown player")
    cleaned = _clean_score_value(field, value)
    new = copy.deepcopy(room)
    new["scoreboard"]["names"][key] = names[key]
    _row(new, row_id)["cells"].setdefault(key, _empty_cell())[field] = cleaned
    return new


def score_delete_row(room: dict, player_id: str, row_id: int) -> dict:
    _require_scorekeeper(room, player_id)
    new = copy.deepcopy(room)
    new["scoreboard"]["rows"].remove(_row(new, row_id))
    return new


def score_clear(room: dict, player_id: str) -> dict:
    _require_scorekeeper(room, player_id)
    new = copy.deepcopy(room)
    new["scoreboard"]["rows"] = []
    new["scoreboard"]["names"] = {}
    _log(new, f"{_name(new, player_id)} cleared the scoreboard")
    return new


# ---------- chat ----------


def add_chat(room: dict, player_id: str, text: str, now: float) -> dict:
    """Append a chat message (kept apart from the log). `now` is injected."""
    _require_player(room, player_id)
    cleaned = text.strip()
    if not 1 <= len(cleaned) <= config.CHAT_MAX_CHARS:
        raise ValueError(f"Messages must be 1-{config.CHAT_MAX_CHARS} characters")
    new = copy.deepcopy(room)
    player = new["players"][player_id]
    recent = [t for t in player["chat_times"] if now - t < config.CHAT_RATE_SECONDS]
    if len(recent) >= config.CHAT_RATE_COUNT:
        raise ValueError("You are sending messages too fast. Slow down a little.")
    player["chat_times"] = recent + [now]
    new["chat"].append(
        {
            "seq": new["next_chat_seq"],
            "player_id": player_id,
            "name": player["name"],
            "text": cleaned,
            "ts": now,
        }
    )
    new["next_chat_seq"] += 1
    del new["chat"][: -config.CHAT_KEEP]
    return new
