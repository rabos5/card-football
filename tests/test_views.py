import json

from app import game, views
from tests.helpers import make_room


def dealt_room() -> dict:
    room = game.deal(make_room(3), "p1", 5)
    a = room["players"]["p1"]["hand"][0]
    b = room["players"]["p1"]["hand"][1]
    room = game.play(room, "p1", a, True)
    return game.play(room, "p1", b, False)


def test_view_shape() -> None:
    room = dealt_room()
    view = views.view_for(room, "p2")
    assert view["code"] == "ABC234"
    assert view["phase"] == "playing"
    assert view["max_players"] == 8
    assert view["you"]["id"] == "p2"
    assert view["you"]["is_host"] is False
    assert view["you"]["hand"] == room["players"]["p2"]["hand"]
    assert view["stack_count"] == len(room["stack"])
    assert view["limits"] == {"max_per_player": 52 // 3}
    assert [p["id"] for p in view["players"]] == ["p1", "p2", "p3"]
    assert view["players"][0]["hand_count"] == 3
    assert view["players"][0]["is_host"] is True


def test_other_hands_never_in_view() -> None:
    room = dealt_room()
    text = json.dumps(views.view_for(room, "p2"))
    for card in room["players"]["p1"]["hand"] + room["players"]["p3"]["hand"]:
        assert f'"{card}"' not in text
    for card in room["stack"]:
        assert f'"{card}"' not in text


def test_stack_contents_never_in_view() -> None:
    room = dealt_room()
    view = views.view_for(room, "p1")
    assert "stack" not in view
    assert view["stack_count"] == len(room["stack"])


def test_face_down_card_visible_only_to_owner() -> None:
    room = dealt_room()
    hidden = room["table"][1]["card"]
    owner_view = views.view_for(room, "p1")
    other_view = views.view_for(room, "p2")
    assert owner_view["table"][1]["card"] == hidden
    assert other_view["table"][1]["card"] is None
    assert f'"{hidden}"' not in json.dumps(other_view)
    assert other_view["table"][0]["card"] == room["table"][0]["card"]


def test_tokens_never_in_view() -> None:
    room = dealt_room()
    for pid in room["players"]:
        text = json.dumps(views.view_for(room, pid))
        assert "tok" not in text
        assert "token" not in text


def test_log_in_view_is_copy() -> None:
    room = dealt_room()
    view = views.view_for(room, "p1")
    view["log"].clear()
    assert room["log"]
