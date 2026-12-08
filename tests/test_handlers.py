import pytest

from app import handlers, rooms
from tests.helpers import assert_valid_room


@pytest.fixture(autouse=True)
def clean_registry() -> None:
    rooms.reset()


def run(room: dict, actor: str, now: float = 1.0, **message: object) -> dict:
    return handlers.dispatch(room, actor, message, now)


def test_whole_hand_through_handlers() -> None:
    host = rooms.create_room("Ryan", 1.0)
    ana = rooms.join_room(host["code"], "Ana", 2.0)
    h, a = host["player_id"], ana["player_id"]
    room = rooms.get_room(host["code"])

    room = run(room, h, type="deal", per_player=5)
    assert_valid_room(room)
    assert len(room["players"][h]["hand"]) == 5

    room = run(room, a, type="draw")
    card = room["players"][a]["hand"][0]
    room = run(room, a, type="play", card=card, face_up=False)
    room = run(room, a, type="flip", slot=1)
    room = run(room, h, type="take", slot=1)
    assert room["table"] == []
    mine = room["players"][h]["hand"][0]
    room = run(room, h, type="pass_card", card=mine, to=a)
    room = run(room, h, type="shuffle_stack")
    room = run(room, h, type="set_next_player", player_id=a)
    room = run(room, h, type="reorder_players", order=[a, h])
    room = run(room, a, type="sort_hand", by="rank", descending=True)
    room = run(room, a, type="reorder_hand", order=room["players"][a]["hand"][::-1])
    top = room["players"][a]["hand"][0]
    room = run(room, a, type="play", card=top, face_up=True)
    room = run(room, a, type="collect_trick")
    assert room["players"][a]["won"] == [[top]]
    room = run(room, a, type="set_bid", bid="2")
    assert room["players"][a]["bid"] == "2"
    room = run(room, a, type="chat", text="gg")
    assert room["chat"][-1]["text"] == "gg" and room["chat"][-1]["ts"] == 1.0
    room = run(room, h, type="make_host", player_id=a)
    room = run(room, a, type="kick", player_id=h)
    assert h not in room["players"]
    room = run(room, a, type="collect_all")
    assert_valid_room(room)
    assert len(room["stack"]) == 52
    assert room["players"][a]["won"] == []


def test_ping_changes_nothing() -> None:
    created = rooms.create_room("Ryan", 1.0)
    room = rooms.get_room(created["code"])
    assert run(room, created["player_id"], type="ping") == room


def test_unknown_type_and_bad_fields_are_errors() -> None:
    created = rooms.create_room("Ryan", 1.0)
    room = rooms.get_room(created["code"])
    with pytest.raises(ValueError):
        run(room, created["player_id"], type="cheat")
    with pytest.raises(ValueError):
        run(room, created["player_id"], type="deal", per_player="5")


def test_game_rule_errors_surface_as_value_error() -> None:
    host = rooms.create_room("Ryan", 1.0)
    ana = rooms.join_room(host["code"], "Ana", 1.0)
    room = rooms.get_room(host["code"])
    with pytest.raises(ValueError, match="host"):
        run(room, ana["player_id"], type="deal", per_player=5)


def test_handler_table_covers_every_schema() -> None:
    from app import schemas

    assert set(handlers.HANDLERS) == set(schemas.MESSAGE_SCHEMAS)


def test_scoreboard_through_handlers() -> None:
    host = rooms.create_room("Ryan", 1.0)
    jess = rooms.join_room(host["code"], "Jess", 2.0)
    h, j = host["player_id"], jess["player_id"]
    room = rooms.get_room(host["code"])

    room = run(room, j, type="score_add_row")  # Jess keeps score by default
    room = run(
        room, j, type="score_set", row=1, player="ryan", field="score", value="10"
    )
    assert room["scoreboard"]["rows"][0]["cells"]["ryan"]["score"] == "10"
    room = run(room, h, type="set_scorekeeper", player_id=h)
    room = run(room, h, type="score_delete_row", row=1)
    room = run(room, h, type="score_add_row")
    room = run(room, h, type="score_clear")
    assert room["scoreboard"]["rows"] == []
    with pytest.raises(ValueError):
        run(room, j, type="score_add_row")
