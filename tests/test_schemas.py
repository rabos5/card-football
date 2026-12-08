import pytest

from app import schemas


@pytest.mark.parametrize(
    "message",
    [
        {"type": "deal", "per_player": 5},
        {"type": "collect_all"},
        {"type": "shuffle_stack"},
        {"type": "set_next_player", "player_id": "p_ab12"},
        {"type": "reorder_players", "order": ["p_a", "p_b"]},
        {"type": "reorder_hand", "order": ["AS", "10H"]},
        {"type": "collect_trick"},
        {"type": "collect_trick", "to": "p_ab12"},
        {"type": "chat", "text": "hello"},
        {"type": "set_bid", "bid": "blind nil"},
        {"type": "set_bid", "bid": "3"},
        {"type": "set_bid", "bid": ""},
        {"type": "draw"},
        {"type": "play", "card": "10H", "face_up": True},
        {"type": "take", "slot": 3},
        {"type": "flip", "slot": 1},
        {"type": "pass_card", "card": "AS", "to": "p_ab12"},
        {"type": "kick", "player_id": "p_ab12"},
        {"type": "make_host", "player_id": "p_ab12"},
        {"type": "ping"},
    ],
)
def test_valid_messages(message: dict) -> None:
    assert schemas.validate_message(message) == message


@pytest.mark.parametrize(
    "message",
    [
        {"type": "collect"},
        {"type": "sort_hand"},
        {"type": "sort_hand", "by": "color"},
        {"type": "sort_hand", "by": "suit", "descending": "yes"},
        {"type": "reorder_hand", "order": ["AS", "ZZ"]},
        {"type": "reorder_hand", "order": "AS"},
        {"type": "reorder_hand"},
        {"type": "reorder_players", "order": [1, 2]},
        {"type": "set_next_player"},
        {"type": "collect_trick", "to": ""},
        {"type": "collect_trick", "to": 5},
        {"type": "set_bid"},
        {"type": "set_bid", "bid": 3},
        {"type": "set_bid", "bid": "x" * 11},
        {"type": "set_bid", "bid": "3", "extra": 1},
        {"type": "chat"},
        {"type": "chat", "text": ""},
        {"type": "chat", "text": "   "},
        {"type": "chat", "text": "x" * 501},
        {"type": "chat", "text": 5},
        {},
        {"type": "nope"},
        {"type": 5},
        {"type": "deal"},
        {"type": "deal", "per_player": "5"},
        {"type": "deal", "per_player": True},
        {"type": "deal", "per_player": 0},
        {"type": "deal", "per_player": 5, "extra": 1},
        {"type": "play", "card": "ZZ", "face_up": True},
        {"type": "play", "card": "AS"},
        {"type": "play", "card": "AS", "face_up": "yes"},
        {"type": "take", "slot": -1},
        {"type": "take", "slot": "1"},
        {"type": "pass_card", "card": "AS"},
        {"type": "kick", "player_id": ""},
        {"type": "ping", "x": 1},
    ],
)
def test_invalid_messages(message: dict) -> None:
    with pytest.raises(ValueError):
        schemas.validate_message(message)


def test_non_dict_message_rejected() -> None:
    with pytest.raises(ValueError):
        schemas.validate_message([1, 2])  # type: ignore[arg-type]


def test_name_body_trims_and_validates() -> None:
    assert schemas.validate_name_body({"name": "  Ana "}) == {"name": "Ana"}
    for bad in ({}, {"name": ""}, {"name": "   "}, {"name": "x" * 21}):
        with pytest.raises(ValueError):
            schemas.validate_name_body(bad)
    with pytest.raises(ValueError):
        schemas.validate_name_body({"name": "Ana", "extra": 1})
    with pytest.raises(ValueError):
        schemas.validate_name_body({"name": 5})


def test_sort_hand_defaults() -> None:
    clean = schemas.validate_message({"type": "sort_hand", "by": "rank"})
    assert clean == {
        "type": "sort_hand",
        "by": "rank",
        "descending": False,
        "ace_high": True,
    }
    full = {"type": "sort_hand", "by": "suit", "descending": True, "ace_high": False}
    assert schemas.validate_message(full) == full


def test_chat_text_is_trimmed_and_limit_is_500() -> None:
    assert schemas.validate_message({"type": "chat", "text": "  hi  "})["text"] == "hi"
    assert (
        len(schemas.validate_message({"type": "chat", "text": "x" * 500})["text"])
        == 500
    )


def test_bid_is_trimmed() -> None:
    assert schemas.validate_message({"type": "set_bid", "bid": " 4 "})["bid"] == "4"


@pytest.mark.parametrize(
    "message",
    [
        {"type": "set_scorekeeper", "player_id": "p_ab12"},
        {"type": "score_add_row"},
        {"type": "score_delete_row", "row": 1},
        {"type": "score_set", "row": 1, "player": "ana", "field": "made", "value": ""},
        {"type": "score_clear"},
    ],
)
def test_scoreboard_messages_are_valid(message: dict) -> None:
    assert schemas.validate_message(message)["type"] == message["type"]


@pytest.mark.parametrize(
    "message",
    [
        {"type": "score_set", "row": 1, "player": "ana", "field": "x", "value": ""},
        {"type": "score_set", "row": True, "player": "a", "field": "bid", "value": ""},
        {"type": "score_set", "row": 1, "player": "ana", "field": "bid", "value": 3},
        {"type": "score_delete_row"},
        {"type": "score_clear", "extra": 1},
    ],
)
def test_bad_scoreboard_messages_are_rejected(message: dict) -> None:
    with pytest.raises(ValueError):
        schemas.validate_message(message)
