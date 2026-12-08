import json

from app import game, views
from tests.helpers import make_room


def dealt_room() -> dict:
    room = game.deal(make_room(3), "p1", 5)
    a, b = room["players"]["p1"]["hand"][:2]
    room = game.play(room, "p1", a, True)
    return game.play(room, "p1", b, False)


def room_with_won_pile() -> dict:
    room = game.deal(make_room(3), "p1", 5)
    room = game.play(room, "p1", room["players"]["p1"]["hand"][0], True)
    room = game.play(room, "p2", room["players"]["p2"]["hand"][0], False)
    return game.collect_trick(room, "p2")


def test_view_shape() -> None:
    room = dealt_room()
    view = views.view_for(room, "p2")
    assert view["code"] == "ABC234"
    assert view["phase"] == "playing"
    assert view["max_players"] == 8
    assert view["you"]["id"] == "p2"
    assert view["you"]["is_host"] is False
    assert view["you"]["hand"] == room["players"]["p2"]["hand"]
    assert view["stack_count"] == len(room["stack"]) == 37
    assert view["limits"] == {"max_per_player": 37 // 3}
    assert view["next_player_id"] == "p1"
    assert [p["id"] for p in view["players"]] == ["p1", "p2", "p3"]
    assert [p["seat"] for p in view["players"]] == [0, 1, 2]
    assert view["players"][0]["hand_count"] == 3
    assert view["players"][0]["is_host"] is True


def test_players_listed_in_seat_order() -> None:
    room = game.reorder_players(make_room(3), "p1", ["p3", "p1", "p2"])
    view = views.view_for(room, "p1")
    assert [p["id"] for p in view["players"]] == ["p3", "p1", "p2"]
    assert [p["seat"] for p in view["players"]] == [0, 1, 2]


def test_other_hands_and_stack_never_in_view() -> None:
    room = dealt_room()
    text = json.dumps(views.view_for(room, "p2"))
    for card in room["players"]["p1"]["hand"] + room["players"]["p3"]["hand"]:
        assert f'"{card}"' not in text
    for card in room["stack"]:
        assert f'"{card}"' not in text
    assert "stack" not in views.view_for(room, "p1")


def test_face_down_card_visible_only_to_owner() -> None:
    room = dealt_room()
    hidden = room["table"][1]["card"]
    assert views.view_for(room, "p1")["table"][1]["card"] == hidden
    other = views.view_for(room, "p2")
    assert other["table"][1]["card"] is None
    assert f'"{hidden}"' not in json.dumps(other)
    assert other["table"][0]["card"] == room["table"][0]["card"]


def test_won_counts_visible_contents_never() -> None:
    room = room_with_won_pile()
    won = room["players"]["p2"]["won"]
    assert won and len(won[0]) == 2
    for pid in room["players"]:
        view = views.view_for(room, pid)
        by_id = {p["id"]: p for p in view["players"]}
        assert by_id["p2"]["won_tricks"] == 1
        assert by_id["p2"]["won_cards"] == 2
        assert by_id["p1"]["won_tricks"] == 0
        text = json.dumps(view)
        for card in won[0]:
            assert f'"{card}"' not in text, f"{card} leaked to {pid}"
        assert '"won"' not in text


def test_tokens_chat_and_private_fields_never_in_view() -> None:
    room = game.add_chat(dealt_room(), "p1", "secret-chat-text", 1.0)
    for pid in room["players"]:
        text = json.dumps(views.view_for(room, pid))
        for forbidden in ("tok", "token", "chat", "secret-chat-text", "chat_times"):
            assert forbidden not in text


def test_log_in_view_is_copy() -> None:
    room = dealt_room()
    view = views.view_for(room, "p1")
    view["log"].clear()
    assert room["log"]


def test_bids_are_public_to_every_player() -> None:
    room = game.set_bid(dealt_room(), "p2", "blind nil")
    room = game.set_bid(room, "p3", "2")
    for pid in room["players"]:
        by_id = {p["id"]: p for p in views.view_for(room, pid)["players"]}
        assert by_id["p1"]["bid"] == ""
        assert by_id["p2"]["bid"] == "blind nil"
        assert by_id["p3"]["bid"] == "2"


def test_scoreboard_is_public_and_reveals_no_private_information() -> None:
    room = dealt_room()
    room = game.score_add_row(room, "p1")
    room = game.score_set(room, "p1", 1, "p2", "score", "40")
    hidden = room["table"][1]["card"]
    for pid in room["players"]:
        view = views.view_for(room, pid)
        board = view["scoreboard"]
        assert view["scorekeeper_id"] == "p1"
        assert board["columns"][1] == {"key": "p2", "name": "P2"}
        assert board["rows"][0]["cells"]["p2"]["score"] == "40"
        text = json.dumps(board)
        assert "tok" not in text
        others = [p for p in room["players"] if p != pid]
        private = [c for p in others for c in room["players"][p]["hand"]]
        for card in private + room["stack"] + ([hidden] if pid != "p1" else []):
            assert f'"{card}"' not in json.dumps(view)


def test_scoreboard_in_view_is_a_copy() -> None:
    room = game.score_add_row(make_room(2), "p1")
    views.view_for(room, "p1")["scoreboard"]["rows"][0]["cells"].clear()
    assert room["scoreboard"]["rows"][0]["cells"]
