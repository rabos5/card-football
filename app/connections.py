"""Live WebSocket registry and broadcast helpers."""

import logging

from fastapi import WebSocket

from app import views

log = logging.getLogger("cards.connections")

# {room code: {player id: websocket}}
_SOCKETS: dict[str, dict[str, WebSocket]] = {}


def register(code: str, player_id: str, websocket: WebSocket) -> WebSocket | None:
    """Track a socket. Returns the socket it replaced, if any."""
    sockets = _SOCKETS.setdefault(code, {})
    old = sockets.get(player_id)
    sockets[player_id] = websocket
    return old


def unregister(code: str, player_id: str, websocket: WebSocket) -> bool:
    """Forget a socket. True only if it was still the current one."""
    sockets = _SOCKETS.get(code, {})
    if sockets.get(player_id) is not websocket:
        return False
    del sockets[player_id]
    if not sockets:
        _SOCKETS.pop(code, None)
    return True


def sockets_for(code: str) -> dict[str, WebSocket]:
    return dict(_SOCKETS.get(code, {}))


async def send_json(websocket: WebSocket, payload: dict) -> None:
    try:
        await websocket.send_json(payload)
    except Exception:  # noqa: BLE001 - a dead socket must not break a broadcast
        log.info("send failed; socket probably closed")


async def send_error(websocket: WebSocket, message: str) -> None:
    await send_json(websocket, {"type": "error", "message": message})


async def broadcast_state(room: dict) -> None:
    """Send each connected player their own view of the room."""
    for player_id, websocket in sockets_for(room["code"]).items():
        if player_id in room["players"]:
            state = views.view_for(room, player_id)
            await send_json(websocket, {"type": "state", "state": state})


async def close_quietly(websocket: WebSocket, code: int) -> None:
    try:
        await websocket.close(code=code)
    except Exception:  # noqa: BLE001
        log.info("close failed; socket probably closed")


async def close_removed(room: dict) -> None:
    """Close sockets of players who are no longer in the room (kicked)."""
    for player_id, websocket in sockets_for(room["code"]).items():
        if player_id not in room["players"]:
            unregister(room["code"], player_id, websocket)
            await close_quietly(websocket, 4403)
