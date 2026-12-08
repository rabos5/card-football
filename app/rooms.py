"""In-memory room registry, locks, create/join/cleanup.

The module-level dicts are the only global mutable state in the app.
Time is always passed in so the logic is testable.
"""

import asyncio
import secrets
from collections.abc import Awaitable, Callable

from app import config, game

FULL_MESSAGE = "This table is full"
PLAYER_CONNECTED_MESSAGE = "That player is currently connected"
NO_SUCH_PLAYER_MESSAGE = "No player with that name at this table"

# HTTP status for known ValueError messages; anything else is a 400.
_STATUS_BY_MESSAGE: dict[str, int] = {
    FULL_MESSAGE: 409,
    game.NAME_TAKEN_MESSAGE: 409,
    PLAYER_CONNECTED_MESSAGE: 409,
    NO_SUCH_PLAYER_MESSAGE: 404,
}


def status_for(message: str) -> int:
    return _STATUS_BY_MESSAGE.get(message, 400)


_ROOMS: dict[str, dict] = {}
_LOCKS: dict[str, asyncio.Lock] = {}


def reset() -> None:
    """Forget every room (used by tests)."""
    _ROOMS.clear()
    _LOCKS.clear()


def normalize_code(code: str) -> str:
    return code.strip().upper()


def generate_code() -> str:
    return "".join(
        secrets.choice(config.ROOM_CODE_ALPHABET)
        for _ in range(config.ROOM_CODE_LENGTH)
    )


def _new_player_id(room: dict | None = None) -> str:
    while True:
        player_id = "p_" + secrets.token_hex(3)
        if room is None or player_id not in room["players"]:
            return player_id


def _unused_code(code_fn: Callable[[], str]) -> str:
    for _ in range(100):
        code = code_fn()
        if code not in _ROOMS:
            return code
    raise ValueError("Could not allocate a room code")


def create_room(
    name: str, now: float, code_fn: Callable[[], str] = generate_code
) -> dict:
    if len(_ROOMS) >= config.MAX_ROOMS:
        raise ValueError("Too many tables right now, try again later")
    code = _unused_code(code_fn)
    player_id = _new_player_id()
    token = secrets.token_urlsafe(16)
    room = game.new_room(code, player_id, name, token, now)
    _ROOMS[code] = game.stamp_log(room, now)
    return {"code": code, "player_id": player_id, "token": token}


def get_room(code: str) -> dict | None:
    return _ROOMS.get(normalize_code(code))


def update_room(code: str, room: dict) -> None:
    _ROOMS[normalize_code(code)] = room


def delete_room(code: str) -> None:
    _ROOMS.pop(normalize_code(code), None)
    _LOCKS.pop(normalize_code(code), None)


def join_room(code: str, name: str, now: float) -> dict:
    """Add a player. KeyError if the room is missing, ValueError otherwise."""
    code = normalize_code(code)
    room = _ROOMS.get(code)
    if room is None:
        raise KeyError(code)
    if len(room["players"]) >= config.MAX_PLAYERS:
        raise ValueError(FULL_MESSAGE)
    player_id = _new_player_id(room)
    token = secrets.token_urlsafe(16)
    joined = game.add_player(room, player_id, name, token, config.MAX_PLAYERS, now)
    _ROOMS[code] = game.stamp_log(joined, now)
    return {"code": code, "player_id": player_id, "token": token}


def reclaim_room(code: str, name: str, now: float) -> dict:
    """Take over the seat of a currently disconnected player, by name.

    Issues a new token and invalidates the old one. KeyError if the room is
    missing; ValueError if no such player or the player is connected.
    """
    code = normalize_code(code)
    room = _ROOMS.get(code)
    if room is None:
        raise KeyError(code)
    wanted = name.strip().lower()
    found = next(
        (p for p in room["players"].values() if p["name"].lower() == wanted), None
    )
    if found is None:
        raise ValueError(NO_SUCH_PLAYER_MESSAGE)
    if found["connected"]:
        raise ValueError(PLAYER_CONNECTED_MESSAGE)
    token = secrets.token_urlsafe(16)
    _ROOMS[code] = {**game.set_token(room, found["id"], token), "last_active": now}
    return {"code": code, "player_id": found["id"], "token": token}


def player_for_token(room: dict, token: str) -> str | None:
    found = None
    for player in room["players"].values():
        if token and secrets.compare_digest(player["token"], token):
            found = player["id"]
    return found


def lock_for(code: str) -> asyncio.Lock:
    return _LOCKS.setdefault(normalize_code(code), asyncio.Lock())


async def run_locked(
    code: str,
    fn: Callable[[dict], dict],
    now: float,
    on_change: Callable[[dict], Awaitable[None]] | None = None,
) -> dict:
    """Apply `fn(room) -> new room` under the room's lock and store the result.

    If `fn` raises, the stored room is left untouched. `on_change` (for
    broadcasting) is awaited while the lock is still held, so clients never
    see states out of order.
    """
    code = normalize_code(code)
    async with lock_for(code):
        room = _ROOMS.get(code)
        if room is None:
            raise KeyError(code)
        new = {**game.stamp_log(fn(room), now), "last_active": now}
        _ROOMS[code] = new
        if on_change is not None:
            await on_change(new)
        return new


def cleanup_idle(now: float) -> list[str]:
    """Remove rooms with nobody connected and no activity for the idle limit."""
    stale = [
        code
        for code, room in _ROOMS.items()
        if now - room["last_active"] > config.IDLE_ROOM_SECONDS
        and not any(p["connected"] for p in room["players"].values())
    ]
    for code in stale:
        delete_room(code)
    return stale
