"""Live WebSocket registry and broadcast helpers.

A player may have several sockets at once (phone plus laptop).
"""

import logging

from fastapi import WebSocket

from app import views

log = logging.getLogger("cards.connections")

# {room code: {player id: [websocket, ...]}}
_SOCKETS: dict[str, dict[str, list[WebSocket]]] = {}


def register(code: str, player_id: str, websocket: WebSocket) -> int:
    """Track a socket. Returns how many sockets the player now has."""
    sockets = _SOCKETS.setdefault(code, {}).setdefault(player_id, [])
    sockets.append(websocket)
    return len(sockets)


def unregister(code: str, player_id: str, websocket: WebSocket) -> int:
    """Forget a socket. Returns how many sockets the player still has."""
    players = _SOCKETS.get(code, {})
    sockets = players.get(player_id, [])
    if websocket in sockets:
        sockets.remove(websocket)
    if not sockets:
        players.pop(player_id, None)
    if not players:
        _SOCKETS.pop(code, None)
    return len(sockets)


def sockets_for(code: str) -> dict[str, list[WebSocket]]:
    return {pid: list(socks) for pid, socks in _SOCKETS.get(code, {}).items()}


async def send_json(websocket: WebSocket, payload: dict) -> None:
    try:
        await websocket.send_json(payload)
    except Exception:  # noqa: BLE001 - a dead socket must not break a broadcast
        log.info("send failed; socket probably closed")


async def send_error(websocket: WebSocket, message: str) -> None:
    await send_json(websocket, {"type": "error", "message": message})


async def broadcast(code: str, payload: dict) -> None:
    """Send the same payload to every socket in the room."""
    for socks in sockets_for(code).values():
        for websocket in socks:
            await send_json(websocket, payload)


async def broadcast_state(room: dict) -> None:
    """Send each connected player their own view of the room."""
    for player_id, socks in sockets_for(room["code"]).items():
        if player_id not in room["players"]:
            continue
        payload = {"type": "state", "state": views.view_for(room, player_id)}
        for websocket in socks:
            await send_json(websocket, payload)


async def close_quietly(websocket: WebSocket, code: int) -> None:
    try:
        await websocket.close(code=code)
    except Exception:  # noqa: BLE001
        log.info("close failed; socket probably closed")


async def close_removed(room: dict) -> None:
    """Close the sockets of players who are no longer in the room (kicked)."""
    for player_id, socks in sockets_for(room["code"]).items():
        if player_id in room["players"]:
            continue
        for websocket in socks:
            unregister(room["code"], player_id, websocket)
            await close_quietly(websocket, 4403)
