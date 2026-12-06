import pytest

from app import schemas


@pytest.mark.parametrize(
    "message",
    [
        {"type": "deal", "per_player": 5},
        {"type": "collect"},
        {"type": "shuffle_stack"},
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
