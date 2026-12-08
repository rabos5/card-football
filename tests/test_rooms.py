import re

import pytest

from app import config, game, rooms


@pytest.fixture(autouse=True)
def clean_registry() -> None:
    rooms.reset()


def test_create_room_returns_credentials() -> None:
    created = rooms.create_room("Ryan", 100.0)
    assert re.fullmatch(f"[{config.ROOM_CODE_ALPHABET}]{{6}}", created["code"])
    assert created["player_id"].startswith("p_")
    assert created["token"]
    room = rooms.get_room(created["code"])
    assert room["host_id"] == created["player_id"]
    assert room["players"][created["player_id"]]["name"] == "Ryan"


def test_code_alphabet_is_unambiguous() -> None:
    for ch in "0O1IL":
        assert ch not in config.ROOM_CODE_ALPHABET


def test_code_collision_retries() -> None:
    first = rooms.create_room("A", 1.0)
    codes = iter([first["code"], first["code"], "ZZZZZZ"])
    second = rooms.create_room("B", 1.0, code_fn=lambda: next(codes))
    assert second["code"] == "ZZZZZZ"


def test_join_room_and_lookup_normalizes_case() -> None:
    created = rooms.create_room("Ryan", 1.0)
    joined = rooms.join_room(created["code"].lower(), "Ana", 2.0)
    room = rooms.get_room(created["code"])
    assert joined["player_id"] in room["players"]
    assert room["last_active"] == 2.0


def test_join_unknown_room() -> None:
    with pytest.raises(KeyError):
        rooms.join_room("NOPE23", "Ana", 1.0)


def test_join_duplicate_name_case_insensitive() -> None:
    created = rooms.create_room("Ryan", 1.0)
    with pytest.raises(ValueError, match="(?i)name"):
        rooms.join_room(created["code"], "RYAN", 1.0)


def test_full_room_rejected() -> None:
    created = rooms.create_room("P0", 1.0)
    for i in range(1, config.MAX_PLAYERS):
        rooms.join_room(created["code"], f"P{i}", 1.0)
    with pytest.raises(ValueError) as info:
        rooms.join_room(created["code"], "Extra", 1.0)
    assert str(info.value) == rooms.FULL_MESSAGE


def test_room_cap() -> None:
    for i in range(config.MAX_ROOMS):
        rooms.create_room("A", 1.0)
    with pytest.raises(ValueError, match="(?i)too many"):
        rooms.create_room("A", 1.0)


def test_reclaim_disconnected_seat_gets_new_token_and_old_one_dies() -> None:
    created = rooms.create_room("Ryan", 1.0)
    joined = rooms.join_room(created["code"], "Ana", 2.0)
    room = rooms.get_room(created["code"])
    room["players"][joined["player_id"]]["connected"] = False
    room["players"][joined["player_id"]]["hand"] = ["AS", "2S"]
    claimed = rooms.reclaim_room(created["code"].lower(), "  aNa ", 3.0)
    assert claimed["player_id"] == joined["player_id"]
    assert claimed["token"] != joined["token"]
    room = rooms.get_room(created["code"])
    assert rooms.player_for_token(room, joined["token"]) is None
    assert rooms.player_for_token(room, claimed["token"]) == joined["player_id"]
    assert room["players"][joined["player_id"]]["hand"] == ["AS", "2S"]
    assert room["seat_order"] == [created["player_id"], joined["player_id"]]


def test_reclaim_connected_player_rejected_unknown_name_and_room() -> None:
    created = rooms.create_room("Ryan", 1.0)
    with pytest.raises(ValueError) as info:
        rooms.reclaim_room(created["code"], "ryan", 2.0)
    assert str(info.value) == rooms.PLAYER_CONNECTED_MESSAGE
    with pytest.raises(ValueError) as info:
        rooms.reclaim_room(created["code"], "Nobody", 2.0)
    assert str(info.value) == rooms.NO_SUCH_PLAYER_MESSAGE
    with pytest.raises(KeyError):
        rooms.reclaim_room("NOPE23", "Ryan", 2.0)


def test_error_status_mapping() -> None:
    assert rooms.status_for(rooms.FULL_MESSAGE) == 409
    assert rooms.status_for(rooms.PLAYER_CONNECTED_MESSAGE) == 409
    assert rooms.status_for("That name is already taken in this room") == 409
    assert rooms.status_for(rooms.NO_SUCH_PLAYER_MESSAGE) == 404
    assert rooms.status_for("Name must be 1-20 characters") == 400


def test_token_lookup() -> None:
    created = rooms.create_room("Ryan", 1.0)
    room = rooms.get_room(created["code"])
    assert rooms.player_for_token(room, created["token"]) == created["player_id"]
    assert rooms.player_for_token(room, "wrong") is None
    assert rooms.player_for_token(room, "") is None


def test_cleanup_idle_rooms() -> None:
    idle = rooms.create_room("Idle", 0.0)
    active = rooms.create_room("Active", 0.0)
    connected = rooms.create_room("Connected", 0.0)
    rooms.update_room(
        active["code"],
        {**rooms.get_room(active["code"]), "last_active": 10_000.0},
    )
    room = rooms.get_room(connected["code"])
    room["players"][connected["player_id"]]["connected"] = True
    for code in (idle["code"], active["code"]):
        r = rooms.get_room(code)
        r["players"][r["host_id"]]["connected"] = False
    now = float(config.IDLE_ROOM_SECONDS) + 100.0
    removed = rooms.cleanup_idle(now)
    assert removed == [idle["code"]]
    assert rooms.get_room(idle["code"]) is None
    assert rooms.get_room(active["code"]) is not None
    assert rooms.get_room(connected["code"]) is not None


async def test_run_locked_applies_function_and_touches_activity() -> None:
    created = rooms.create_room("Ryan", 1.0)

    def add_log(room: dict) -> dict:
        return {**room, "marker": True}

    room = await rooms.run_locked(created["code"], add_log, 50.0)
    assert room["marker"] is True
    assert rooms.get_room(created["code"])["last_active"] == 50.0


async def test_run_locked_error_leaves_room_unchanged() -> None:
    created = rooms.create_room("Ryan", 1.0)

    def boom(room: dict) -> dict:
        raise ValueError("nope")

    with pytest.raises(ValueError):
        await rooms.run_locked(created["code"], boom, 50.0)
    assert rooms.get_room(created["code"])["last_active"] == 1.0


async def test_log_lines_are_stamped_with_the_time_they_happened() -> None:
    created = rooms.create_room("A", 100.0)
    code = created["code"]
    rooms.join_room(code, "B", 200.0)
    await rooms.run_locked(code, lambda r: game.add_log(r, "later"), 300.0)
    await rooms.run_locked(code, lambda r: r, 400.0)  # must not restamp
    assert [line["ts"] for line in rooms.get_room(code)["log"]] == [100.0, 200.0, 300.0]
