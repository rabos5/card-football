"""FastAPI app: HTTP routes, WebSocket endpoint, static mount."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config, connections, game, handlers, rooms, schemas

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
log = logging.getLogger("cards")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
CLEANUP_INTERVAL_SECONDS = 60


async def cleanup_loop() -> None:
    while True:
        await asyncio.sleep(CLEANUP_INTERVAL_SECONDS)
        removed = rooms.cleanup_idle(time.time())
        if removed:
            log.info("removed %d idle rooms", len(removed))


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(cleanup_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Family Card Table", lifespan=lifespan)


def error_response(message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def read_name(request: Request) -> str:
    """Parse and validate an HTTP body {"name": str}. Raises ValueError."""
    try:
        body = await request.json()
    except ValueError:
        raise ValueError("Body must be valid JSON") from None
    return schemas.validate_name_body(body)["name"]


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/rooms")
async def create_room(request: Request) -> JSONResponse:
    try:
        name = await read_name(request)
        created = rooms.create_room(name, time.time())
    except ValueError as err:
        return error_response(str(err), 400)
    return JSONResponse(created)


@app.post("/api/rooms/{code}/join")
async def join_room(code: str, request: Request) -> JSONResponse:
    try:
        name = await read_name(request)
    except ValueError as err:
        return error_response(str(err), 400)
    try:
        # Under the room lock so two joins cannot race past the limit.
        async with rooms.lock_for(code):
            joined = rooms.join_room(code, name, time.time())
    except KeyError:
        return error_response("Table not found", 404)
    except ValueError as err:
        return error_response(str(err), rooms.status_for(str(err)))
    await connections.broadcast_state(rooms.get_room(joined["code"]))
    return JSONResponse(joined)


@app.post("/api/rooms/{code}/reclaim")
async def reclaim_seat(code: str, request: Request) -> JSONResponse:
    """Take over a disconnected player's seat by name (new token issued).

    Trade-off: anyone with the room code who knows a disconnected player's
    name can take the seat. The host can remove them.
    """
    try:
        name = await read_name(request)
    except ValueError as err:
        return error_response(str(err), 400)
    try:
        async with rooms.lock_for(code):
            claimed = rooms.reclaim_room(code, name, time.time())
    except KeyError:
        return error_response("Table not found", 404)
    except ValueError as err:
        return error_response(str(err), rooms.status_for(str(err)))
    return JSONResponse(claimed)


def parse_message(text: str) -> dict:
    """Decode a client frame. Raises ValueError with a safe message."""
    try:
        return json.loads(text)
    except ValueError:
        raise ValueError("Message is not valid JSON") from None


async def mark_connected(code: str, player_id: str, connected: bool) -> None:
    def change(room: dict) -> dict:
        if player_id not in room["players"]:
            return room
        return game.set_connected(room, player_id, connected)

    try:
        await rooms.run_locked(
            code, change, time.time(), on_change=connections.broadcast_state
        )
    except KeyError:
        pass


async def handle_frame(
    websocket: WebSocket, code: str, player_id: str, text: str
) -> bool:
    """Process one client frame. Returns False if the socket should close."""
    if len(text.encode()) > config.MAX_MESSAGE_BYTES:
        await connections.send_error(websocket, "Message too large")
        await websocket.close(code=1009)
        return False
    try:
        message = schemas.validate_message(parse_message(text))
        kind = message["type"]
        now = time.time()

        async def announce(room: dict) -> None:
            if kind == "chat":
                payload = {"type": "chat", "message": room["chat"][-1]}
                await connections.broadcast(room["code"], payload)
            elif kind not in handlers.QUIET_TYPES:
                await connections.broadcast_state(room)
                await connections.close_removed(room)

        await rooms.run_locked(
            code,
            lambda room: handlers.HANDLERS[kind](room, player_id, message, now),
            now,
            on_change=announce,
        )
    except ValueError as err:
        await connections.send_error(websocket, str(err))
    except KeyError:
        await websocket.close(code=4401)
        return False
    return True


@app.websocket("/ws/{code}")
async def ws_endpoint(websocket: WebSocket, code: str) -> None:
    await websocket.accept()
    code = rooms.normalize_code(code)
    room = rooms.get_room(code)
    token = websocket.query_params.get("token", "")
    player_id = rooms.player_for_token(room, token) if room else None
    if player_id is None:
        await websocket.close(code=4401)
        return
    connections.register(code, player_id, websocket)
    await mark_connected(code, player_id, True)  # broadcasts state to everyone
    room = rooms.get_room(code)
    if room is not None:
        history = {"type": "chat_history", "messages": room["chat"]}
        await connections.send_json(websocket, history)
    try:
        while True:
            text = await websocket.receive_text()
            if not await handle_frame(websocket, code, player_id, text):
                break
    except WebSocketDisconnect:
        pass
    finally:
        if connections.unregister(code, player_id, websocket) == 0:
            await mark_connected(code, player_id, False)


@app.middleware("http")
async def revalidate_every_time(request: Request, call_next):
    """Make browsers check for a newer page and scripts on every load."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


# Mounted last so API routes take precedence.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
