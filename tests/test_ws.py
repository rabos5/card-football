"""Integration tests against a real uvicorn server (requests + aiohttp)."""

import asyncio
import json

import aiohttp
import requests


def create(url: str, name: str) -> dict:
    response = requests.post(f"{url}/api/rooms", json={"name": name}, timeout=5)
    assert response.status_code == 200
    return response.json()


def join(url: str, code: str, name: str) -> requests.Response:
    return requests.post(f"{url}/api/rooms/{code}/join", json={"name": name}, timeout=5)


async def connect(
    session: aiohttp.ClientSession, url: str, code: str, token: str
) -> aiohttp.ClientWebSocketResponse:
    ws_url = url.replace("http", "ws") + f"/ws/{code}?token={token}"
    return await session.ws_connect(ws_url)


async def next_msg(ws: aiohttp.ClientWebSocketResponse) -> dict:
    msg = await asyncio.wait_for(ws.receive(), timeout=5)
    assert msg.type == aiohttp.WSMsgType.TEXT, msg
    return json.loads(msg.data)


async def next_state(ws: aiohttp.ClientWebSocketResponse) -> dict:
    while True:
        msg = await next_msg(ws)
        if msg["type"] == "state":
            return msg["state"]


async def drain(ws: aiohttp.ClientWebSocketResponse) -> dict:
    """Read the latest state available (waits for at least one)."""
    state = await next_state(ws)
    while True:
        try:
            msg = await asyncio.wait_for(ws.receive(), timeout=0.3)
        except TimeoutError:
            return state
        if msg.type == aiohttp.WSMsgType.TEXT:
            data = json.loads(msg.data)
            if data["type"] == "state":
                state = data["state"]


def test_create_join_http(server_url: str) -> None:
    host = create(server_url, "Ryan")
    assert set(host) == {"code", "player_id", "token"}
    ok = join(server_url, host["code"].lower(), "Ana")
    assert ok.status_code == 200
    assert join(server_url, host["code"], "ana").status_code == 400
    assert join(server_url, "NOPE23", "Bo").status_code == 404
    assert (
        requests.post(f"{server_url}/api/rooms", json={}, timeout=5).status_code == 400
    )
    bad = requests.post(f"{server_url}/api/rooms", data="not json", timeout=5)
    assert bad.status_code == 400


def test_full_room_returns_409(server_url: str) -> None:
    host = create(server_url, "P0")
    for i in range(1, 8):
        assert join(server_url, host["code"], f"P{i}").status_code == 200
    assert join(server_url, host["code"], "Extra").status_code == 409


async def test_two_clients_play_a_hand(server_url: str) -> None:
    host = create(server_url, "Ryan")
    ana = join(server_url, host["code"], "Ana").json()
    async with aiohttp.ClientSession() as session:
        ws_h = await connect(session, server_url, host["code"], host["token"])
        first = await next_state(ws_h)
        assert first["you"]["is_host"] is True
        ws_a = await connect(session, server_url, host["code"], ana["token"])
        await next_state(ws_a)

        await ws_h.send_json({"type": "deal", "per_player": 5})
        state_h = await drain(ws_h)
        state_a = await drain(ws_a)
        assert len(state_h["you"]["hand"]) == 5
        assert len(state_a["you"]["hand"]) == 5
        assert not set(state_h["you"]["hand"]) & set(state_a["you"]["hand"])
        assert state_h["stack_count"] == 42
        assert "stack" not in state_h
        raw = json.dumps(state_h)
        for card in state_a["you"]["hand"]:
            assert f'"{card}"' not in raw

        card = state_a["you"]["hand"][0]
        await ws_a.send_json({"type": "play", "card": card, "face_up": False})
        state_h = await drain(ws_h)
        state_a = await drain(ws_a)
        assert state_h["table"][0]["card"] is None
        assert state_a["table"][0]["card"] == card
        assert f'"{card}"' not in json.dumps(state_h)

        await ws_a.send_json({"type": "flip", "slot": 1})
        assert (await drain(ws_h))["table"][0]["card"] == card

        await ws_h.send_json({"type": "take", "slot": 1})
        state_h = await drain(ws_h)
        assert card in state_h["you"]["hand"]

        await ws_h.send_json({"type": "collect"})
        state_a = await drain(ws_a)
        assert state_a["stack_count"] == 52
        assert state_a["phase"] == "lobby"


async def test_error_goes_only_to_sender(server_url: str) -> None:
    host = create(server_url, "Ryan")
    ana = join(server_url, host["code"], "Ana").json()
    async with aiohttp.ClientSession() as session:
        ws_h = await connect(session, server_url, host["code"], host["token"])
        ws_a = await connect(session, server_url, host["code"], ana["token"])
        await drain(ws_h)
        await drain(ws_a)
        await ws_a.send_json({"type": "deal", "per_player": 5})
        error = await next_msg(ws_a)
        assert error["type"] == "error"
        assert "host" in error["message"].lower()
        try:
            extra = await asyncio.wait_for(ws_h.receive(), timeout=0.4)
        except TimeoutError:
            extra = None
        assert extra is None


async def test_bad_token_and_unknown_room_closed_4401(server_url: str) -> None:
    host = create(server_url, "Ryan")
    async with aiohttp.ClientSession() as session:
        for code, token in ((host["code"], "wrong"), ("NOPE23", host["token"])):
            ws = await connect(session, server_url, code, token)
            msg = await asyncio.wait_for(ws.receive(), timeout=5)
            assert msg.type == aiohttp.WSMsgType.CLOSE
            assert ws.close_code == 4401


async def test_reconnect_same_token_keeps_seat_and_hand(server_url: str) -> None:
    host = create(server_url, "Ryan")
    ana = join(server_url, host["code"], "Ana").json()
    async with aiohttp.ClientSession() as session:
        ws_h = await connect(session, server_url, host["code"], host["token"])
        ws_a = await connect(session, server_url, host["code"], ana["token"])
        await drain(ws_h)
        await drain(ws_a)
        await ws_h.send_json({"type": "deal", "per_player": 4})
        before = (await drain(ws_a))["you"]["hand"]
        await ws_a.close()
        state = await drain(ws_h)
        assert (
            next(p for p in state["players"] if p["name"] == "Ana")["connected"]
            is False
        )
        ws_a2 = await connect(session, server_url, host["code"], ana["token"])
        again = await drain(ws_a2)
        assert again["you"]["hand"] == before
        assert (
            next(p for p in again["players"] if p["name"] == "Ana")["connected"] is True
        )


async def test_malformed_and_oversized_messages(server_url: str) -> None:
    host = create(server_url, "Ryan")
    async with aiohttp.ClientSession() as session:
        ws = await connect(session, server_url, host["code"], host["token"])
        await drain(ws)
        await ws.send_str("{not json")
        assert (await next_msg(ws))["type"] == "error"
        await ws.send_str(json.dumps([1, 2]))
        assert (await next_msg(ws))["type"] == "error"
        await ws.send_json({"type": "deal", "per_player": "x"})
        assert (await next_msg(ws))["type"] == "error"
        await ws.send_json({"type": "ping"})
        await ws.send_str("x" * 5000)
        assert (await next_msg(ws))["type"] == "error"
        msg = await asyncio.wait_for(ws.receive(), timeout=5)
        assert msg.type == aiohttp.WSMsgType.CLOSE
        assert ws.close_code == 1009


async def test_kicked_player_is_removed_and_closed(server_url: str) -> None:
    host = create(server_url, "Ryan")
    ana = join(server_url, host["code"], "Ana").json()
    async with aiohttp.ClientSession() as session:
        ws_h = await connect(session, server_url, host["code"], host["token"])
        ws_a = await connect(session, server_url, host["code"], ana["token"])
        await drain(ws_h)
        await drain(ws_a)
        await ws_h.send_json({"type": "kick", "player_id": ana["player_id"]})
        state = await drain(ws_h)
        assert [p["name"] for p in state["players"]] == ["Ryan"]
        closed = False
        for _ in range(5):
            msg = await asyncio.wait_for(ws_a.receive(), timeout=5)
            if msg.type == aiohttp.WSMsgType.CLOSE:
                closed = True
                break
        assert closed
        assert ws_a.close_code == 4403
