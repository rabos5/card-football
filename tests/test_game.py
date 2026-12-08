import pytest

from app import cards, game
from tests.helpers import (
    all_cards,
    assert_valid_room,
    make_room,
    no_shuffle,
    top_cards,
)


def test_new_room_shuffled_stack_and_defaults() -> None:
    room = game.new_room("ABC234", "p1", "P1", "t", 1.0, lambda items: items.reverse())
    assert room["stack"] == cards.make_deck()[::-1]
    assert room["phase"] == "lobby"
    assert room["table"] == []
    assert room["seat_order"] == ["p1"]
    assert room["next_player_id"] == "p1"
    assert room["chat"] == []
    assert room["players"]["p1"]["won"] == []
    assert_valid_room(room)


def test_new_room_default_shuffle_is_random_but_complete() -> None:
    room = game.new_room("ABC234", "p1", "P1", "t", 1.0)
    assert sorted(room["stack"]) == sorted(cards.make_deck())


def test_functions_do_not_mutate_input() -> None:
    room = make_room(2)
    before = repr(room)
    game.deal(room, "p1", 5)
    game.draw(room, "p1")
    game.collect_all(room, "p1", no_shuffle)
    assert repr(room) == before


def test_add_player_appends_seat_and_validates() -> None:
    room = make_room(2)
    assert room["seat_order"] == ["p1", "p2"]
    with pytest.raises(ValueError, match="full"):
        game.add_player(room, "p3", "X", "t", 2, 1.0)
    for bad in (" p1 ", "   ", "x" * 21):
        with pytest.raises(ValueError, match="(?i)name"):
            game.add_player(room, "p3", bad, "t", 8, 1.0)


def test_late_joiner_has_empty_hand() -> None:
    room = game.deal(make_room(2), "p1", 5)
    room = game.add_player(room, "p3", "P3", "t3", 8, 1.0)
    assert room["players"]["p3"]["hand"] == []
    assert room["seat_order"][-1] == "p3"
    assert_valid_room(room)


# ---------- dealing ----------


def test_deal_exact_cards_from_first_player() -> None:
    room = make_room(3)
    s = top_cards(room)
    dealt = game.deal(room, "p1", 2)
    n = 3
    for k, pid in enumerate(["p1", "p2", "p3"]):
        assert dealt["players"][pid]["hand"] == [s[k], s[k + n]]
    assert dealt["stack"] == list(reversed(s[6:]))
    assert dealt["phase"] == "playing"
    assert_valid_room(dealt)


def test_deal_starts_at_highlighted_non_first_player() -> None:
    room = game.set_next_player(make_room(3), "p1", "p2")
    s = top_cards(room)
    dealt = game.deal(room, "p1", 2)
    # rotation: p2, p3, p1
    assert dealt["players"]["p2"]["hand"] == [s[0], s[3]]
    assert dealt["players"]["p3"]["hand"] == [s[1], s[4]]
    assert dealt["players"]["p1"]["hand"] == [s[2], s[5]]
    assert dealt["next_player_id"] == "p2"


def test_deal_onto_partially_used_stack_keeps_existing_cards() -> None:
    room = game.deal(make_room(3), "p1", 5)
    first_hands = {p: list(v["hand"]) for p, v in room["players"].items()}
    s = top_cards(room)
    assert len(s) == 37
    dealt = game.deal(room, "p1", 2)
    for k, pid in enumerate(["p1", "p2", "p3"]):
        assert dealt["players"][pid]["hand"] == first_hands[pid] + [s[k], s[k + 3]]
    assert len(dealt["stack"]) == 31
    assert_valid_room(dealt)


def test_deal_rejects_over_large_and_zero() -> None:
    room = make_room(3)
    with pytest.raises(ValueError):
        game.deal(room, "p1", 18)
    with pytest.raises(ValueError):
        game.deal(room, "p1", 0)
    room = game.deal(room, "p1", 5)  # 37 left
    with pytest.raises(ValueError):
        game.deal(room, "p1", 13)
    assert game.deal(room, "p1", 12)["stack"] == top_cards(room)[::-1][:1]


@pytest.mark.parametrize("n", range(1, 9))
def test_deal_math(n: int) -> None:
    room = make_room(n)
    per = 52 // n
    dealt = game.deal(room, "p1", per)
    assert all(len(p["hand"]) == per for p in dealt["players"].values())
    assert len(dealt["stack"]) == 52 - n * per
    with pytest.raises(ValueError):
        game.deal(room, "p1", per + 1)
    assert_valid_room(dealt)


def test_deal_does_not_collect_or_shuffle() -> None:
    room = game.deal(make_room(2), "p1", 3)
    card = room["players"]["p1"]["hand"][0]
    room = game.play(room, "p1", card, True)
    dealt = game.deal(room, "p1", 2)
    assert len(dealt["table"]) == 1  # table untouched
    assert dealt["stack"] == room["stack"][:-4]  # same order, 4 off the top


# ---------- highlighted player ----------


def test_set_next_player_host_only() -> None:
    room = make_room(3)
    with pytest.raises(ValueError, match="host"):
        game.set_next_player(room, "p2", "p3")
    with pytest.raises(ValueError):
        game.set_next_player(room, "p1", "nobody")
    assert game.set_next_player(room, "p1", "p3")["next_player_id"] == "p3"


def test_no_action_changes_next_player_except_set_and_removal() -> None:
    room = game.set_next_player(make_room(4), "p1", "p3")
    actions = [
        lambda r: game.deal(r, "p1", 4),
        lambda r: game.draw(r, "p2"),
        lambda r: game.play(r, "p3", r["players"]["p3"]["hand"][0], True),
        lambda r: game.flip(r, "p3", 1),
        lambda r: game.flip(r, "p3", 1),
        lambda r: game.take(r, "p4", 1),
        lambda r: game.pass_card(r, "p4", r["players"]["p4"]["hand"][0], "p1"),
        lambda r: game.play(r, "p2", r["players"]["p2"]["hand"][0], True),
        lambda r: game.collect_trick(r, "p2"),
        lambda r: game.shuffle_stack(r, "p1"),
        lambda r: game.sort_hand(r, "p1", "suit"),
        lambda r: game.reorder_hand(r, "p1", r["players"]["p1"]["hand"][::-1]),
        lambda r: game.reorder_players(r, "p1", ["p4", "p3", "p2", "p1"]),
        lambda r: game.make_host(r, "p1", "p2"),
        lambda r: game.set_connected(r, "p3", False),
        lambda r: game.set_bid(r, "p2", "3"),
        lambda r: game.add_player(r, "p5", "P5", "t", 8, 1.0),
        lambda r: game.remove_player(r, "p2", "p4"),  # p2 is host now
        lambda r: game.collect_all(r, "p2"),
    ]
    for step in actions:
        room = step(room)
        assert room["next_player_id"] == "p3"
        assert_valid_room(room)


def test_kicking_highlighted_player_falls_back_to_first_seat() -> None:
    room = game.set_next_player(make_room(3), "p1", "p3")
    room = game.reorder_players(room, "p1", ["p2", "p3", "p1"])
    room = game.remove_player(room, "p1", "p3")
    assert room["next_player_id"] == "p2"
    assert room["seat_order"] == ["p2", "p1"]


# ---------- host permissions ----------


def test_non_host_cannot_host_actions() -> None:
    room = make_room(2)
    for call in (
        lambda: game.deal(room, "p2", 5),
        lambda: game.collect_all(room, "p2"),
        lambda: game.shuffle_stack(room, "p2"),
        lambda: game.remove_player(room, "p2", "p1"),
        lambda: game.make_host(room, "p2", "p2"),
        lambda: game.reorder_players(room, "p2", ["p2", "p1"]),
        lambda: game.set_next_player(room, "p2", "p2"),
    ):
        with pytest.raises(ValueError, match="host"):
            call()


# ---------- collect all ----------


def test_collect_all_includes_won_piles_table_and_hands_and_shuffles() -> None:
    room = game.deal(make_room(3), "p1", 5)
    for pid in ("p1", "p2"):
        room = game.play(room, pid, room["players"][pid]["hand"][0], True)
    room = game.collect_trick(room, "p3")
    room = game.play(room, "p2", room["players"][pid]["hand"][0], False)
    calls = []
    room = game.collect_all(room, "p1", lambda items: calls.append(len(items)))
    assert calls == [52]
    assert room["phase"] == "lobby"
    assert room["table"] == []
    assert len(room["stack"]) == 52
    assert all(p["hand"] == [] and p["won"] == [] for p in room["players"].values())
    assert_valid_room(room)


def test_shuffle_stack_only_touches_stack() -> None:
    room = game.deal(make_room(2), "p1", 5)
    hands = {pid: list(p["hand"]) for pid, p in room["players"].items()}
    shuffled = game.shuffle_stack(room, "p1", lambda items: items.reverse())
    assert shuffled["stack"] == room["stack"][::-1]
    assert {pid: p["hand"] for pid, p in shuffled["players"].items()} == hands
    assert_valid_room(shuffled)


# ---------- hand actions ----------


def test_draw_takes_top_card() -> None:
    room = make_room(2)
    top = room["stack"][-1]
    room = game.draw(room, "p2")
    assert room["players"]["p2"]["hand"] == [top]
    assert len(room["stack"]) == 51
    assert_valid_room(room)


def test_draw_empty_stack_errors() -> None:
    room = game.deal(make_room(2), "p1", 26)
    assert room["stack"] == []
    with pytest.raises(ValueError, match="empty"):
        game.draw(room, "p1")


def test_play_requires_card_in_hand_and_assigns_slots() -> None:
    room = game.deal(make_room(2), "p1", 5)
    with pytest.raises(ValueError):
        game.play(room, "p1", room["players"]["p2"]["hand"][0], True)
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
    assert_valid_room(room)


def test_take_face_up_by_anyone_face_down_only_owner() -> None:
    room = game.deal(make_room(3), "p1", 5)
    a, b = room["players"]["p1"]["hand"][:2]
    room = game.play(room, "p1", a, True)
    room = game.play(room, "p1", b, False)
    with pytest.raises(ValueError, match="face-down"):
        game.take(room, "p2", 2)
    taken = game.take(room, "p2", 1)
    assert taken["players"]["p2"]["hand"][-1] == a
    taken = game.take(taken, "p1", 2)
    assert taken["players"]["p1"]["hand"][-1] == b
    assert taken["table"] == []
    assert_valid_room(taken)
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


def test_pass_card_moves_and_log_hides_card() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    room = game.pass_card(room, "p1", card, "p2")
    assert room["players"]["p2"]["hand"][-1] == card
    assert card not in room["players"]["p1"]["hand"]
    last = room["log"][-1]["text"]
    assert "P1" in last and "P2" in last and card not in last
    p1_card = room["players"]["p1"]["hand"][0]
    for bad in (
        ("p1", p1_card, "nobody"),
        ("p1", p1_card, "p1"),
        ("p2", p1_card, "p1"),
    ):
        with pytest.raises(ValueError):
            game.pass_card(room, bad[0], bad[1], bad[2])


def test_log_never_names_face_down_card() -> None:
    room = game.deal(make_room(2), "p1", 5)
    card = room["players"]["p1"]["hand"][0]
    room = game.play(room, "p1", card, False)
    assert card not in room["log"][-1]["text"]
    room = game.draw(room, "p2")
    assert room["players"]["p2"]["hand"][-1] not in room["log"][-1]["text"]


def test_log_capped_at_50() -> None:
    room = make_room(2)
    for _ in range(60):
        room = game.add_log(room, "x")
    assert len(room["log"]) == 50
    seqs = [e["seq"] for e in room["log"]]
    assert seqs == sorted(seqs) and len(set(seqs)) == 50


# ---------- reorder / sort ----------


def test_reorder_hand_valid_and_invalid_permutations() -> None:
    room = game.deal(make_room(2), "p1", 4)
    hand = room["players"]["p1"]["hand"]
    other = room["players"]["p2"]["hand"][0]
    room2 = game.reorder_hand(room, "p1", hand[::-1])
    assert room2["players"]["p1"]["hand"] == hand[::-1]
    for bad in (
        hand[:-1],  # missing
        hand + [other],  # extra
        hand[:-1] + [hand[0]],  # duplicate
        hand[:-1] + [other],  # wrong card
        [],
    ):
        with pytest.raises(ValueError):
            game.reorder_hand(room, "p1", bad)
    assert_valid_room(room2)


def test_sort_hand_persists_on_server() -> None:
    room = game.deal(make_room(1), "p1", 10)
    sorted_room = game.sort_hand(room, "p1", "rank", True, False)
    hand = sorted_room["players"]["p1"]["hand"]
    assert hand == cards.sort_hand(room["players"]["p1"]["hand"], "rank", True, False)
    assert_valid_room(sorted_room)


def test_new_cards_are_appended_not_resorted() -> None:
    room = game.deal(make_room(2), "p1", 4)
    room = game.sort_hand(room, "p1", "suit")
    before = list(room["players"]["p1"]["hand"])
    room = game.draw(room, "p1")
    assert room["players"]["p1"]["hand"][:4] == before


def test_reorder_players_permutation_validation() -> None:
    room = make_room(3)
    assert game.reorder_players(room, "p1", ["p3", "p1", "p2"])["seat_order"] == [
        "p3",
        "p1",
        "p2",
    ]
    for bad in (
        ["p1", "p2"],
        ["p1", "p2", "p3", "p4"],
        ["p1", "p1", "p2"],
        ["p1", "p2", "zz"],
        [],
    ):
        with pytest.raises(ValueError):
            game.reorder_players(room, "p1", bad)


# ---------- tricks ----------


def table_with_cards(n_cards: int = 3) -> dict:
    room = game.deal(make_room(3), "p1", 5)
    for i in range(n_cards):
        pid = f"p{i % 3 + 1}"
        room = game.play(room, pid, room["players"][pid]["hand"][0], i % 2 == 0)
    return room


def test_winner_collects_trick_to_self() -> None:
    room = table_with_cards(3)
    on_table = [e["card"] for e in room["table"]]
    room = game.collect_trick(room, "p2")
    assert room["table"] == []
    assert room["players"]["p2"]["won"] == [on_table]
    assert room["log"][-1]["text"] == "P2 collected a trick"
    assert_valid_room(room)
    room = game.play(room, "p1", room["players"]["p1"]["hand"][0], True)
    room = game.collect_trick(room, "p2", "p2")
    assert len(room["players"]["p2"]["won"]) == 2


def test_host_collects_trick_for_another_player() -> None:
    room = table_with_cards(2)
    room = game.collect_trick(room, "p1", "p3")
    assert len(room["players"]["p3"]["won"]) == 1
    assert room["players"]["p1"]["won"] == []
    assert room["log"][-1]["text"] == "P1 gave a trick to P3"
    assert_valid_room(room)


def test_non_host_cannot_collect_for_another_player() -> None:
    room = table_with_cards(2)
    with pytest.raises(ValueError, match="host"):
        game.collect_trick(room, "p2", "p3")
    with pytest.raises(ValueError):
        game.collect_trick(room, "p1", "nobody")


def test_collect_trick_empty_table_errors() -> None:
    with pytest.raises(ValueError, match="(?i)empty|no cards"):
        game.collect_trick(make_room(2), "p1")


# ---------- kick / host ----------


def test_kick_returns_hand_table_and_won_piles_to_stack() -> None:
    room = game.deal(make_room(3), "p1", 5)
    room = game.play(room, "p1", room["players"]["p1"]["hand"][0], True)
    room = game.collect_trick(room, "p3")  # p3 won a trick
    room = game.play(room, "p3", room["players"]["p3"]["hand"][0], False)
    room = game.remove_player(room, "p1", "p3")
    assert "p3" not in room["players"]
    assert "p3" not in room["seat_order"]
    assert room["table"] == []
    assert len(room["stack"]) == 37 + 4 + 1 + 1  # stack + hand + won + table
    assert_valid_room(room)


def test_kick_shuffles_returned_cards_into_the_stack() -> None:
    """Otherwise the next draws would hand out the removed player's cards."""
    room = game.deal(make_room(3), "p1", 5)
    before = len(room["stack"])
    returned = set(room["players"]["p3"]["hand"])
    room = game.remove_player(room, "p1", "p3", shuffle_fn=lambda c: c.reverse())
    assert len(room["stack"]) == before + 5
    assert set(room["stack"][:5]) == returned  # no longer on top
    assert_valid_room(room)


def test_cannot_kick_self_or_unknown() -> None:
    room = make_room(2)
    with pytest.raises(ValueError, match="yourself"):
        game.remove_player(room, "p1", "p1")
    with pytest.raises(ValueError):
        game.remove_player(room, "p1", "nobody")


def test_make_host_and_set_connected_and_token() -> None:
    room = game.make_host(make_room(2), "p1", "p2")
    assert room["host_id"] == "p2"
    with pytest.raises(ValueError):
        game.make_host(room, "p2", "nobody")
    room = game.set_connected(room, "p2", False)
    assert room["players"]["p2"]["connected"] is False
    room = game.set_token(room, "p2", "newtok")
    assert room["players"]["p2"]["token"] == "newtok"


# ---------- chat ----------


def test_add_chat_records_message_with_injected_time() -> None:
    room = game.add_chat(make_room(2), "p2", "  hello  ", 1234.5)
    assert room["chat"] == [
        {"seq": 1, "player_id": "p2", "name": "P2", "text": "hello", "ts": 1234.5}
    ]
    room = game.add_chat(room, "p1", "hi", 1300.0)
    assert [m["seq"] for m in room["chat"]] == [1, 2]


def test_chat_validation() -> None:
    room = make_room(2)
    for bad in ("", "   ", "x" * 501):
        with pytest.raises(ValueError):
            game.add_chat(room, "p1", bad, 1.0)
    with pytest.raises(ValueError):
        game.add_chat(room, "nobody", "hi", 1.0)


def test_chat_history_capped_at_200() -> None:
    room = make_room(2)
    for i in range(210):
        room = game.add_chat(room, "p1", f"m{i}", float(i * 100))  # no rate limit
    assert len(room["chat"]) == 200
    assert room["chat"][0]["text"] == "m10"
    assert room["chat"][-1]["seq"] == 210


def test_chat_rate_limit_five_per_ten_seconds_per_player() -> None:
    room = make_room(2)
    for i in range(5):
        room = game.add_chat(room, "p1", f"m{i}", 100.0 + i)
    with pytest.raises(ValueError, match="(?i)slow"):
        game.add_chat(room, "p1", "six", 105.0)
    room = game.add_chat(room, "p2", "other player ok", 105.0)
    room = game.add_chat(room, "p1", "after window", 110.5)  # first aged out
    assert room["chat"][-1]["text"] == "after window"


def test_chat_does_not_change_cards() -> None:
    room = game.add_chat(game.deal(make_room(2), "p1", 5), "p1", "hi", 1.0)
    assert_valid_room(room)
    assert len(all_cards(room)) == 52


def test_full_hand_invariant_throughout() -> None:
    room = make_room(4)
    steps = [
        lambda r: game.deal(r, "p1", 6),
        lambda r: game.draw(r, "p2"),
        lambda r: game.play(r, "p3", r["players"]["p3"]["hand"][0], True),
        lambda r: game.take(r, "p4", 1),
        lambda r: game.pass_card(r, "p4", r["players"]["p4"]["hand"][0], "p1"),
        lambda r: game.play(r, "p1", r["players"]["p1"]["hand"][0], True),
        lambda r: game.collect_trick(r, "p1"),
        lambda r: game.shuffle_stack(r, "p1"),
        lambda r: game.collect_all(r, "p1"),
    ]
    for step in steps:
        room = step(room)
        assert_valid_room(room)


# ---------- bids ----------


def test_set_bid_is_stored_trimmed_and_can_be_cleared() -> None:
    room = make_room(2)
    assert room["players"]["p2"]["bid"] == ""
    room = game.set_bid(room, "p2", "  blind nil ")
    assert room["players"]["p2"]["bid"] == "blind nil"
    assert room["players"]["p1"]["bid"] == ""  # only the sender's bid changes
    room = game.set_bid(room, "p2", "")
    assert room["players"]["p2"]["bid"] == ""
    assert_valid_room(room)


def test_set_bid_validation() -> None:
    room = make_room(2)
    for ok in ("0", "6", "12", "blind nil", "nil", "x" * 10):
        assert game.set_bid(room, "p1", ok)["players"]["p1"]["bid"] == ok
    for bad in ("x" * 11, "a\nb", "tab\there"):
        with pytest.raises(ValueError):
            game.set_bid(room, "p1", bad)
    with pytest.raises(ValueError):
        game.set_bid(room, "nobody", "1")


def test_collect_all_clears_bids_but_deal_does_not() -> None:
    room = game.set_bid(make_room(2), "p1", "4")
    room = game.set_bid(room, "p2", "blind nil")
    room = game.deal(room, "p1", 5)
    assert room["players"]["p1"]["bid"] == "4"
    room = game.collect_all(room, "p1", no_shuffle)
    assert all(p["bid"] == "" for p in room["players"].values())


def test_numeric_bids_go_up_to_1000() -> None:
    room = make_room(2)
    for ok in ("7", "13", "250", "1000", "0007"):
        assert game.set_bid(room, "p1", ok)["players"]["p1"]["bid"] == ok
    for bad in ("1001", "99999"):
        with pytest.raises(ValueError, match="1000"):
            game.set_bid(room, "p1", bad)


# ---------- scoreboard ----------


def room_named(*names: str) -> dict:
    room = game.new_room("ABC234", "p1", names[0], "tok1", 1.0, no_shuffle)
    for i, name in enumerate(names[1:], start=2):
        room = game.add_player(room, f"p{i}", name, f"tok{i}", 8, 1.0)
    return room


def test_host_keeps_score_by_default() -> None:
    room = make_room(3)
    assert game.scorekeeper_of(room) == "p1"
    assert game.scorekeeper_of(game.make_host(room, "p1", "p2")) == "p2"


@pytest.mark.parametrize("name", ["Jess", "jessica", "JESSICA B", "Jess Smith"])
def test_a_jess_is_the_default_scorekeeper(name: str) -> None:
    assert game.scorekeeper_of(room_named("Ryan", "Ana", name)) == "p3"


@pytest.mark.parametrize("name", ["Jesse", "Jessy", "Big Jess"])
def test_other_names_are_not_a_jess(name: str) -> None:
    assert game.scorekeeper_of(room_named("Ryan", name)) == "p1"


def test_first_jess_to_join_wins_even_after_reseating() -> None:
    room = room_named("Ryan", "Jess", "Jessica")
    room = game.reorder_players(room, "p1", ["p3", "p1", "p2"])
    assert game.scorekeeper_of(room) == "p2"


def test_host_designates_scorekeeper_overriding_jess() -> None:
    room = room_named("Ryan", "Jess", "Ana")
    room = game.set_scorekeeper(room, "p1", "p3")
    assert game.scorekeeper_of(room) == "p3"
    assert room["log"][-1]["text"] == "Ana is now the scorekeeper"
    # If the chosen scorekeeper is removed, the default applies again
    assert game.scorekeeper_of(game.remove_player(room, "p1", "p3")) == "p2"
    with pytest.raises(ValueError):
        game.set_scorekeeper(room, "p3", "p1")  # not the host
    with pytest.raises(ValueError):
        game.set_scorekeeper(room, "p1", "nobody")


def test_add_row_copies_current_bids() -> None:
    room = game.set_bid(make_room(3), "p2", "blind nil")
    room = game.score_add_row(room, "p1")
    row = room["scoreboard"]["rows"][0]
    assert row["cells"]["p2"] == {"bid": "blind nil", "made": "", "score": ""}
    assert row["cells"]["p3"] == {"bid": "", "made": "", "score": ""}


def test_scorekeeper_edits_every_field() -> None:
    room = game.score_add_row(make_room(2), "p1")
    row_id = room["scoreboard"]["rows"][0]["id"]
    for field, value in (("bid", " 3 "), ("made", "no"), ("score", "-30")):
        room = game.score_set(room, "p1", row_id, "p2", field, value)
    cell = room["scoreboard"]["rows"][0]["cells"]["p2"]
    assert cell == {"bid": "3", "made": "no", "score": "-30"}
    room = game.score_set(room, "p1", row_id, "p2", "score", "")
    assert room["scoreboard"]["rows"][0]["cells"]["p2"]["score"] == ""


@pytest.mark.parametrize(
    "field,value",
    [
        ("score", "ten"),
        ("score", "1.5"),
        ("score", "1234567"),
        ("made", "maybe"),
        ("bid", "1001"),
        ("bid", "x" * 11),
        ("name", "x"),
    ],
)
def test_bad_score_values_are_rejected(field: str, value: str) -> None:
    room = game.score_add_row(make_room(2), "p1")
    with pytest.raises(ValueError):
        game.score_set(room, "p1", 1, "p2", field, value)


def test_only_the_scorekeeper_can_change_the_scoreboard() -> None:
    room = game.score_add_row(room_named("Ryan", "Jess"), "p2")
    # Even the host cannot, while someone else keeps score
    for action in (
        lambda: game.score_add_row(room, "p1"),
        lambda: game.score_set(room, "p1", 1, "p1", "score", "5"),
        lambda: game.score_delete_row(room, "p1", 1),
        lambda: game.score_clear(room, "p1"),
    ):
        with pytest.raises(ValueError, match="scorekeeper"):
            action()


def test_delete_row_clear_and_unknown_targets() -> None:
    room = game.score_add_row(make_room(2), "p1")
    room = game.score_add_row(room, "p1")
    with pytest.raises(ValueError):
        game.score_set(room, "p1", 99, "p2", "score", "1")
    with pytest.raises(ValueError):
        game.score_set(room, "p1", 1, "nobody", "score", "1")
    with pytest.raises(ValueError):
        game.score_delete_row(room, "p1", 99)
    room = game.score_delete_row(room, "p1", 1)
    assert [r["id"] for r in room["scoreboard"]["rows"]] == [2]
    room = game.score_clear(room, "p1")
    assert room["scoreboard"]["rows"] == []
    assert room["log"][-1]["text"] == "P1 cleared the scoreboard"


def test_row_limit() -> None:
    room = make_room(2)
    for _ in range(100):
        room = game.score_add_row(room, "p1")
    with pytest.raises(ValueError, match="full"):
        game.score_add_row(room, "p1")


def test_scores_survive_collect_all_and_a_removed_player_rejoining() -> None:
    room = game.score_add_row(make_room(3), "p1")
    room = game.score_set(room, "p1", 1, "p3", "score", "20")
    room = game.collect_all(room, "p1", no_shuffle)
    room = game.remove_player(room, "p1", "p3", no_shuffle)
    # Still listed (it has a score), and still editable
    assert {"key": "p3", "name": "P3"} in game.score_columns(room)
    room = game.score_set(room, "p1", 1, "p3", "score", "25")
    # Rejoining under the same name picks the column back up
    room = game.add_player(room, "p9", "P3", "tok9", 8, 1.0)
    columns = game.score_columns(room)
    assert [c["key"] for c in columns] == ["p1", "p2", "p3"]
    assert room["scoreboard"]["rows"][0]["cells"]["p3"]["score"] == "25"


def test_removed_player_with_no_scores_gets_no_column() -> None:
    room = game.score_add_row(make_room(3), "p1")
    room = game.remove_player(room, "p1", "p3", no_shuffle)
    assert [c["key"] for c in game.score_columns(room)] == ["p1", "p2"]
