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
        # Join under the room lock so two joins cannot race past the limit.
        async with rooms.lock_for(code):
            joined = rooms.join_room(code, name, time.time())
    except KeyError:
        return error_response("Table not found", 404)
    except ValueError as err:
        status = 409 if str(err) == rooms.FULL_MESSAGE else 400
        return error_response(str(err), status)
    room = rooms.get_room(joined["code"])
    await connections.broadcast_state(room)
    return JSONResponse(joined)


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
        quiet = message["type"] in handlers.QUIET_TYPES

        async def announce(room: dict) -> None:
            if not quiet:
                await connections.broadcast_state(room)
                await connections.close_removed(room)

        await rooms.run_locked(
            code,
            lambda room: handlers.HANDLERS[message["type"]](room, player_id, message),
            time.time(),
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
    old = connections.register(code, player_id, websocket)
    if old is not None:
        await connections.close_quietly(old, 4000)
    await mark_connected(code, player_id, True)
    try:
        while True:
            text = await websocket.receive_text()
            if not await handle_frame(websocket, code, player_id, text):
                break
    except WebSocketDisconnect:
        pass
    finally:
        if connections.unregister(code, player_id, websocket):
            await mark_connected(code, player_id, False)


# Mounted last so API routes take precedence.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
