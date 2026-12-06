"""Per-player view of a room; hides private information."""

import copy

from app.config import MAX_PLAYERS


def _table_entry(entry: dict, viewer_id: str) -> dict:
    visible = entry["face_up"] or entry["owner"] == viewer_id
    return {
        "slot": entry["slot"],
        "owner": entry["owner"],
        "face_up": entry["face_up"],
        "card": entry["card"] if visible else None,
    }


def view_for(room: dict, player_id: str) -> dict:
    """What `player_id` is allowed to see. Never includes tokens, other hands
    or the stack contents."""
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
            {
                "id": p["id"],
                "name": p["name"],
                "connected": p["connected"],
                "hand_count": len(p["hand"]),
                "is_host": room["host_id"] == p["id"],
            }
            for p in room["players"].values()
        ],
        "stack_count": len(room["stack"]),
        "table": [_table_entry(e, player_id) for e in room["table"]],
        "log": copy.deepcopy(room["log"]),
        "limits": {"max_per_player": 52 // len(room["players"])},
    }
