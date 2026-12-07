"""Integration tests against a real uvicorn server (requests + aiohttp)."""

import asyncio
import json

import aiohttp
import requests

WSClient = aiohttp.ClientWebSocketResponse


def create(url: str, name: str) -> dict:
    response = requests.post(f"{url}/api/rooms", json={"name": name}, timeout=5)
    assert response.status_code == 200
    return response.json()


def join(url: str, code: str, name: str) -> requests.Response:
    return requests.post(f"{url}/api/rooms/{code}/join", json={"name": name}, timeout=5)


def reclaim(url: str, code: str, name: str) -> requests.Response:
    body = {"name": name}
    return requests.post(f"{url}/api/rooms/{code}/reclaim", json=body, timeout=5)


async def connect(
    session: aiohttp.ClientSession, url: str, code: str, token: str
) -> WSClient:
    return await session.ws_connect(
        url.replace("http", "ws") + f"/ws/{code}?token={token}"
    )


async def next_msg(ws: WSClient) -> dict:
    msg = await asyncio.wait_for(ws.receive(), timeout=5)
    assert msg.type == aiohttp.WSMsgType.TEXT, msg
    return json.loads(msg.data)


async def next_of(ws: WSClient, kind: str) -> dict:
    while True:
        msg = await next_msg(ws)
        if msg["type"] == kind:
            return msg


async def next_state(ws: WSClient) -> dict:
    return (await next_of(ws, "state"))["state"]


async def drain(ws: WSClient) -> dict:
    """Read until quiet; return the latest state received (waits for one)."""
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


async def quiet(ws: WSClient, seconds: float = 0.4) -> list[dict]:
    """Everything received within `seconds`."""
    received = []
    while True:
        try:
            msg = await asyncio.wait_for(ws.receive(), timeout=seconds)
        except TimeoutError:
            return received
        if msg.type == aiohttp.WSMsgType.TEXT:
            received.append(json.loads(msg.data))
        else:
            return received


async def expect_close(ws: WSClient, code: int) -> None:
    for _ in range(10):
        msg = await asyncio.wait_for(ws.receive(), timeout=5)
        if msg.type == aiohttp.WSMsgType.CLOSE:
            assert ws.close_code == code
            return
    raise AssertionError("socket was not closed")


async def table(server_url: str, session: aiohttp.ClientSession, names: list[str]):
    """Create a table and connect everyone. Returns (code, creds, sockets)."""
    host = create(server_url, names[0])
    creds = [host]
    for name in names[1:]:
        creds.append(join(server_url, host["code"], name).json())
    sockets = [
        await connect(session, server_url, host["code"], c["token"]) for c in creds
    ]
    for ws in sockets:
        await drain(ws)
    return host["code"], creds, sockets


def test_create_join_http(server_url: str) -> None:
    host = create(server_url, "Ryan")
    assert set(host) == {"code", "player_id", "token"}
    assert join(server_url, host["code"].lower(), "Ana").status_code == 200
    assert join(server_url, host["code"], "ana").status_code == 409  # name taken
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
    async with aiohttp.ClientSession() as session:
        _, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])

        await ws_h.send_json({"type": "deal", "per_player": 5})
        state_h, state_a = await drain(ws_h), await drain(ws_a)
        assert len(state_h["you"]["hand"]) == len(state_a["you"]["hand"]) == 5
        assert not set(state_h["you"]["hand"]) & set(state_a["you"]["hand"])
        assert state_h["stack_count"] == 42
        assert state_h["next_player_id"] == creds[0]["player_id"]
        raw = json.dumps(state_h)
        for card in state_a["you"]["hand"]:
            assert f'"{card}"' not in raw

        card = state_a["you"]["hand"][0]
        await ws_a.send_json({"type": "play", "card": card, "face_up": False})
        state_h, state_a = await drain(ws_h), await drain(ws_a)
        assert state_h["table"][0]["card"] is None
        assert state_a["table"][0]["card"] == card
        assert f'"{card}"' not in json.dumps(state_h)

        await ws_a.send_json({"type": "flip", "slot": 1})
        assert (await drain(ws_h))["table"][0]["card"] == card

        await ws_a.send_json({"type": "collect_trick"})
        state_h, state_a = await drain(ws_h), await drain(ws_a)
        assert state_h["table"] == []
        ana_seat = next(p for p in state_h["players"] if p["name"] == "Ana")
        assert (ana_seat["won_tricks"], ana_seat["won_cards"]) == (1, 1)
        assert f'"{card}"' not in json.dumps(state_h)
        assert f'"{card}"' not in json.dumps(state_a)  # not even to the owner

        await ws_h.send_json({"type": "collect_all"})
        state_a = await drain(ws_a)
        assert state_a["stack_count"] == 52 and state_a["phase"] == "lobby"
        assert all(p["won_tricks"] == 0 for p in state_a["players"])


async def test_host_only_and_old_messages_error_to_sender_only(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        _, _, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        for message in (
            {"type": "deal", "per_player": 5},
            {"type": "collect_all"},
            {"type": "reorder_players", "order": ["x", "y"]},
            {"type": "collect"},  # removed action
        ):
            await ws_a.send_json(message)
            error = await next_msg(ws_a)
            assert error["type"] == "error", message
        assert await quiet(ws_h) == []


async def test_bad_token_and_unknown_room_closed_4401(server_url: str) -> None:
    host = create(server_url, "Ryan")
    async with aiohttp.ClientSession() as session:
        for code, token in ((host["code"], "wrong"), ("NOPE23", host["token"])):
            ws = await connect(session, server_url, code, token)
            await expect_close(ws, 4401)


async def test_reconnect_keeps_seat_hand_order_and_host_flag(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        code, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        await ws_h.send_json({"type": "deal", "per_player": 6})
        await drain(ws_h), await drain(ws_a)
        await ws_h.send_json({"type": "sort_hand", "by": "rank", "descending": True})
        sorted_hand = (await drain(ws_h))["you"]["hand"]
        await drain(ws_a)
        await ws_h.close()
        state = await drain(ws_a)
        ryan = next(p for p in state["players"] if p["name"] == "Ryan")
        assert ryan["connected"] is False and ryan["seat"] == 0
        ws_h2 = await connect(session, server_url, code, creds[0]["token"])
        again = await drain(ws_h2)
        assert again["you"]["hand"] == sorted_hand
        assert again["you"]["is_host"] is True
        assert [p["name"] for p in again["players"]] == ["Ryan", "Ana"]
        assert next(p for p in again["players"] if p["name"] == "Ryan")["connected"]


async def test_bids_are_visible_to_everyone_and_cleared_by_collect_all(
    server_url: str,
) -> None:
    async with aiohttp.ClientSession() as session:
        _, _, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        await ws_a.send_json({"type": "set_bid", "bid": "blind nil"})
        for ws in (ws_h, ws_a):
            state = await drain(ws)
            ana = next(p for p in state["players"] if p["name"] == "Ana")
            assert ana["bid"] == "blind nil"
        await ws_a.send_json({"type": "set_bid", "bid": "x" * 11})
        assert (await next_of(ws_a, "error"))["type"] == "error"
        await ws_h.send_json({"type": "collect_all"})
        state = await drain(ws_a)
        assert all(p["bid"] == "" for p in state["players"])


async def test_reorder_hand_over_the_wire(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        _, _, (ws_h, _) = await table(server_url, session, ["Ryan", "Ana"])
        await ws_h.send_json({"type": "deal", "per_player": 4})
        hand = (await drain(ws_h))["you"]["hand"]
        await ws_h.send_json({"type": "reorder_hand", "order": hand[::-1]})
        assert (await drain(ws_h))["you"]["hand"] == hand[::-1]
        await ws_h.send_json({"type": "reorder_hand", "order": hand[:-1]})
        assert (await next_of(ws_h, "error"))["type"] == "error"


async def test_reclaim_seat_after_losing_token(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        code, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        await ws_h.send_json({"type": "deal", "per_player": 3})
        await drain(ws_h)
        before = (await drain(ws_a))["you"]["hand"]
        assert reclaim(server_url, code, "ana").status_code == 409  # connected
        await ws_a.close()
        await drain(ws_h)
        assert reclaim(server_url, code, "Nobody").status_code == 404
        assert reclaim(server_url, "NOPE23", "Ana").status_code == 404
        claimed = reclaim(server_url, code, "  ANA ")
        assert claimed.status_code == 200
        body = claimed.json()
        assert body["player_id"] == creds[1]["player_id"]
        assert body["token"] != creds[1]["token"]
        old = await connect(session, server_url, code, creds[1]["token"])
        await expect_close(old, 4401)
        new = await connect(session, server_url, code, body["token"])
        assert (await drain(new))["you"]["hand"] == before


async def test_two_sockets_one_player_stay_connected(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        code, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        ws_a2 = await connect(session, server_url, code, creds[1]["token"])
        assert len((await drain(ws_a2))["you"]["hand"]) == 0
        await drain(ws_h)

        await ws_h.send_json({"type": "deal", "per_player": 2})
        mine_1, mine_2 = await drain(ws_a), await drain(ws_a2)
        assert mine_1["you"]["hand"] == mine_2["you"]["hand"] != []

        await ws_a.close()
        await asyncio.sleep(0.3)
        await ws_h.send_json({"type": "shuffle_stack"})
        state = await drain(ws_h)
        assert next(p for p in state["players"] if p["name"] == "Ana")["connected"]
        await ws_a2.close()
        await asyncio.sleep(0.3)
        await ws_h.send_json({"type": "shuffle_stack"})
        state = await drain(ws_h)
        assert not next(p for p in state["players"] if p["name"] == "Ana")["connected"]


async def test_chat_history_broadcast_rate_limit_and_privacy(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        code, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        await ws_a.send_json({"type": "chat", "text": "  hello there  "})
        for ws in (ws_h, ws_a):
            msg = (await next_of(ws, "chat"))["message"]
            assert msg["text"] == "hello there" and msg["name"] == "Ana"
            assert msg["player_id"] == creds[1]["player_id"]
            assert isinstance(msg["ts"], float) and msg["seq"] == 1
        # chat never travels in state messages
        await ws_h.send_json({"type": "deal", "per_player": 2})
        assert "hello there" not in json.dumps(await drain(ws_h))
        # a late joiner gets history, as its own message
        late = join(server_url, code, "Bo").json()
        ws_b = await connect(session, server_url, code, late["token"])
        history = await next_of(ws_b, "chat_history")
        assert [m["text"] for m in history["messages"]] == ["hello there"]
        # rate limit: 5 per 10s; the 6th message errors, to the sender only
        await quiet(ws_h), await quiet(ws_b)
        for i in range(4):
            await ws_a.send_json({"type": "chat", "text": f"m{i}"})
        await quiet(ws_a, 0.2)
        await ws_a.send_json({"type": "chat", "text": "too many"})
        assert (await next_of(ws_a, "error"))["type"] == "error"
        others = await quiet(ws_h)
        assert not any(m["type"] == "error" for m in others)
        assert "too many" not in json.dumps(others)
        for bad in ("", "   ", "x" * 501):
            await ws_h.send_json({"type": "chat", "text": bad})
            assert (await next_of(ws_h, "error"))["type"] == "error"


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
        await expect_close(ws, 1009)


async def test_kicked_player_loses_all_sockets(server_url: str) -> None:
    async with aiohttp.ClientSession() as session:
        code, creds, (ws_h, ws_a) = await table(server_url, session, ["Ryan", "Ana"])
        ws_a2 = await connect(session, server_url, code, creds[1]["token"])
        await drain(ws_a2)
        await drain(ws_h)
        await ws_h.send_json({"type": "kick", "player_id": creds[1]["player_id"]})
        state = await drain(ws_h)
        assert [p["name"] for p in state["players"]] == ["Ryan"]
        await expect_close(ws_a, 4403)
        await expect_close(ws_a2, 4403)
