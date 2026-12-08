"""Per-player view of a room; hides private information.

Never included: tokens, other players' hands, the stack's contents, won pile
contents (counts only), face-down table cards of other players, or chat
(chat travels in its own messages).
"""

import copy

from app import game
from app.config import MAX_PLAYERS


def _table_entry(entry: dict, viewer_id: str) -> dict:
    visible = entry["face_up"] or entry["owner"] == viewer_id
    return {
        "slot": entry["slot"],
        "owner": entry["owner"],
        "face_up": entry["face_up"],
        "card": entry["card"] if visible else None,
    }


def _player_entry(room: dict, player_id: str, seat: int) -> dict:
    player = room["players"][player_id]
    return {
        "id": player_id,
        "name": player["name"],
        "seat": seat,
        "connected": player["connected"],
        "hand_count": len(player["hand"]),
        "bid": player["bid"],  # public on purpose
        "won_tricks": len(player["won"]),
        "won_cards": sum(len(trick) for trick in player["won"]),
        "is_host": room["host_id"] == player_id,
    }


def view_for(room: dict, player_id: str) -> dict:
    me = room["players"][player_id]
    return {
        "code": room["code"],
        "phase": room["phase"],
        "max_players": MAX_PLAYERS,
        "you": {
            "id": me["id"],
            "name": me["name"],
            "is_host": room["host_id"] == me["id"],
            "hand": list(me["hand"]),
        },
        "players": [
            _player_entry(room, pid, seat)
            for seat, pid in enumerate(room["seat_order"])
        ],
        "next_player_id": room["next_player_id"],
        "stack_count": len(room["stack"]),
        "table": [_table_entry(e, player_id) for e in room["table"]],
        "log": copy.deepcopy(room["log"]),
        "scorekeeper_id": game.scorekeeper_of(room),
        "scoreboard": {
            "columns": game.score_columns(room),
            "rows": copy.deepcopy(room["scoreboard"]["rows"]),
        },
        "limits": {"max_per_player": len(room["stack"]) // len(room["players"])},
    }
