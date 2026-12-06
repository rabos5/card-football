import pytest

from app import cards, game
from tests.helpers import all_cards, assert_valid_room, make_room, no_shuffle


def test_new_room_is_lobby_with_full_stack() -> None:
    room = make_room(1)
    assert room["phase"] == "lobby"
    assert len(room["stack"]) == 52
    assert room["table"] == []
    assert list(room["players"]) == ["p1"]
    assert room["host_id"] == "p1"
    assert_valid_room(room)


def test_functions_do_not_mutate_input() -> None:
    room = make_room(2)
    before = repr(room)
    game.deal(room, "p1", 5, no_shuffle)
    assert repr(room) == before


def test_add_player_limits_and_names() -> None:
    room = make_room(2)
    with pytest.raises(ValueError, match="full"):
        game.add_player(room, "p3", "X", "t", 2, 1.0)
    with pytest.raises(ValueError, match="(?i)name"):
        game.add_player(room, "p3", " p1 ", "t", 8, 1.0)
    with pytest.raises(ValueError, match="(?i)name"):
        game.add_player(room, "p3", "   ", "t", 8, 1.0)
    with pytest.raises(ValueError, match="(?i)name"):
        game.add_player(room, "p3", "x" * 21, "t", 8, 1.0)


def test_late_joiner_has_empty_hand() -> None:
    room = game.deal(make_room(2), "p1", 5, no_shuffle)
    room = game.add_player(room, "p3", "P3", "t3", 8, 1.0)
    assert room["players"]["p3"]["hand"] == []
    assert_valid_room(room)


@pytest.mark.parametrize("n", range(1, 9))
def test_deal_math(n: int) -> None:
    room = make_room(n)
    per = 52 // n
    dealt = game.deal(room, "p1", per)
    assert dealt["phase"] == "playing"
    for player in dealt["players"].values():
        assert len(player["hand"]) == per
    assert len(dealt["stack"]) == 52 - n * per
    assert_valid_room(dealt)


@pytest.mark.parametrize("n", range(1, 9))
def test_deal_rejects_above_limit_and_zero(n: int) -> None:
    room = make_room(n)
    with pytest.raises(ValueError):
        game.deal(room, "p1", 52 // n + 1)
    with pytest.raises(ValueError):
        game.deal(room, "p1", 0)


def test_deal_leftover_is_stack_count() -> None:
    room = game.deal(make_room(3), "p1", 5, no_shuffle)
    assert len(room["stack"]) == 52 - 15
    assert_valid_room(room)


def test_deal_is_round_robin_and_stack_top_is_last() -> None:
    deck = cards.make_deck()
    room = game.deal(make_room(2), "p1", 2, no_shuffle)
    assert room["players"]["p1"]["hand"] == [deck[0], deck[2]]
    assert room["players"]["p2"]["hand"] == [deck[1], deck[3]]
    assert room["stack"] == deck[4:]


def test_redeal_midhand_collects_table_first() -> None:
    room = game.deal(make_room(3), "p1", 5)
    card = room["players"]["p2"]["hand"][0]
    room = game.play(room, "p2", card, False)
    room = game.deal(room, "p1", 7)
    assert room["table"] == []
    assert all(len(p["hand"]) == 7 for p in room["players"].values())
    assert_valid_room(room)


def test_non_host_cannot_host_actions() -> None:
    room = make_room(2)
    with pytest.raises(ValueError, match="host"):
        game.deal(room, "p2", 5)
    with pytest.raises(ValueError, match="host"):
        game.collect(room, "p2")
    with pytest.raises(ValueError, match="host"):
        game.shuffle_stack(room, "p2")
    with pytest.raises(ValueError, match="host"):
        game.remove_player(room, "p2", "p1")
    with pytest.raises(ValueError, match="host"):
        game.make_host(room, "p2", "p2")


def test_collect_returns_everything_including_table() -> None:
    room = game.deal(make_room(3), "p1", 5)
    face_up = room["players"]["p1"]["hand"][0]
    face_down = room["players"]["p2"]["hand"][0]
    room = game.play(room, "p1", face_up, True)
    room = game.play(room, "p2", face_down, False)
    room = game.collect(room, "p1")
    assert room["phase"] == "lobby"
    assert room["table"] == []
    assert len(room["stack"]) == 52
    assert all(p["hand"] == [] for p in room["players"].values())
    assert_valid_room(room)


def test_shuffle_stack_only_touches_stack() -> None:
    room = game.deal(make_room(2), "p1", 5, no_shuffle)
    hands = {pid: list(p["hand"]) for pid, p in room["players"].items()}
    shuffled = game.shuffle_stack(room, "p1", lambda items: items.reverse())
    assert shuffled["stack"] == list(reversed(room["stack"]))
    assert {pid: p["hand"] for pid, p in shuffled["players"].items()} == hands
    assert_valid_room(shuffled)


def test_draw_takes_top_card() -> None:
    room = game.deal(make_room(2), "p1", 5, no_shuffle)
    top = room["stack"][-1]
    room = game.draw(room, "p2")
    assert room["players"]["p2"]["hand"][-1] == top
    assert len(room["stack"]) == 41
    assert_valid_room(room)


def test_draw_empty_stack_errors() -> None:
    room = game.deal(make_room(2), "p1", 26, no_shuffle)
    assert room["stack"] == []
    with pytest.raises(ValueError, match="empty"):
        game.draw(room, "p1")


def test_play_requires_card_in_hand() -> None:
    room = game.deal(make_room(2), "p1", 5)
    other_card = room["players"]["p2"]["hand"][0]
    with pytest.raises(ValueError):
        game.play(room, "p1", other_card, True)


def test_play_assigns_slots_and_moves_card() -> None:
    room = game.deal(make_room(2), "p1", 5)
    first, second = room["players"]["p1"]["hand"][:2]
    room = game.play(room, "p1", first, True)
    room = game.play(room, "p1", second, False)
    assert [e["slot"] for e in room["table"]] == [1, 2]
    assert room["table"][0] == {
        "slot": 1,
        "card": first,
        "owner": "p1",
        "face_up": True,
    }
    assert len(room["players"]["p1"]["hand"]) == 3
    assert_valid_room(room)


def test_take_face_up_by_anyone_face_down_only_owner() -> None:
    room = game.deal(make_room(3), "p1", 5)
    a = room["players"]["p1"]["hand"][0]
    b = room["players"]["p1"]["hand"][1]
    room = game.play(room, "p1", a, True)
    room = game.play(room, "p1", b, False)
    with pytest.raises(ValueError, match="face-down"):
        game.take(room, "p2", 2)
    taken = game.take(room, "p2", 1)
    assert a in taken["players"]["p2"]["hand"]
    taken = game.take(taken, "p1", 2)
    assert b in taken["players"]["p1"]["hand"]
    assert taken["table"] == []
    assert_valid_room(taken)


def test_take_unknown_slot() -> None:
    with pytest.raises(ValueError, match="slot"):
        game.take(make_room(2), "p1", 9)


def test_flip_only_by_owner() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    room = game.play(room, "p1", card, True)
    with pytest.raises(ValueError, match="owner"):
        game.flip(room, "p2", 1)
    room = game.flip(room, "p1", 1)
    assert room["table"][0]["face_up"] is False
    room = game.flip(room, "p1", 1)
    assert room["table"][0]["face_up"] is True


def test_pass_card_moves_and_log_hides_card() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    room = game.pass_card(room, "p1", card, "p2")
    assert card in room["players"]["p2"]["hand"]
    assert card not in room["players"]["p1"]["hand"]
    last = room["log"][-1]["text"]
    assert "P1" in last and "P2" in last and card not in last
    assert_valid_room(room)


def test_pass_card_errors() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    with pytest.raises(ValueError):
        game.pass_card(room, "p1", card, "nobody")
    with pytest.raises(ValueError):
        game.pass_card(room, "p1", card, "p1")
    with pytest.raises(ValueError):
        game.pass_card(room, "p2", card, "p1")


def test_log_never_names_face_down_card() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    room = game.play(room, "p1", card, False)
    assert card not in room["log"][-1]["text"]
    room = game.draw(room, "p2")
    assert room["stack"] and room["stack"][-1] not in room["log"][-1]["text"]


def test_log_capped_at_50_with_increasing_seq() -> None:
    room = make_room(2)
    for _ in range(60):
        room = game.add_log(room, "x")
    assert len(room["log"]) == 50
    seqs = [e["seq"] for e in room["log"]]
    assert seqs == sorted(seqs) and len(set(seqs)) == 50


def test_kick_returns_hand_and_table_cards_to_stack() -> None:
    room = game.deal(make_room(3), "p1", 5)
    card = room["players"]["p3"]["hand"][0]
    room = game.play(room, "p3", card, False)
    room = game.remove_player(room, "p1", "p3")
    assert "p3" not in room["players"]
    assert room["table"] == []
    assert len(room["stack"]) == 52 - 10
    assert_valid_room(room)


def test_cannot_kick_self_or_unknown() -> None:
    room = make_room(2)
    with pytest.raises(ValueError, match="yourself"):
        game.remove_player(room, "p1", "p1")
    with pytest.raises(ValueError):
        game.remove_player(room, "p1", "nobody")


def test_make_host() -> None:
    room = game.make_host(make_room(2), "p1", "p2")
    assert room["host_id"] == "p2"
    game.deal(room, "p2", 5)
    with pytest.raises(ValueError):
        game.make_host(room, "p2", "nobody")


def test_set_connected() -> None:
    room = game.set_connected(make_room(2), "p2", False)
    assert room["players"]["p2"]["connected"] is False


def test_full_hand_invariant_throughout() -> None:
    room = make_room(4)
    steps = [
        lambda r: game.deal(r, "p1", 6),
        lambda r: game.draw(r, "p2"),
        lambda r: game.play(r, "p3", r["players"]["p3"]["hand"][0], True),
        lambda r: game.take(r, "p4", 1),
        lambda r: game.pass_card(r, "p4", r["players"]["p4"]["hand"][0], "p1"),
        lambda r: game.shuffle_stack(r, "p1"),
        lambda r: game.collect(r, "p1"),
    ]
    for step in steps:
        room = step(room)
        assert_valid_room(room)
    assert len(all_cards(room)) == 52
