"""Cerberus schemas for every client message and HTTP body."""

from typing import Any

from cerberus import Validator

from app import cards
from app.game import NAME_MAX

CARD_IDS: list[str] = cards.make_deck()


def _strip(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


_TYPE = "type"
_ID = {"type": "string", "required": True, "minlength": 1, "maxlength": 40}
_CARD = {"type": "string", "required": True, "allowed": CARD_IDS}
_SLOT = {"type": "integer", "required": True, "min": 1, "max": 1_000_000}


def _message(**fields: dict) -> dict:
    return {"type": {"type": "string", "required": True}, **fields}


MESSAGE_SCHEMAS: dict[str, dict] = {
    "deal": _message(
        per_player={"type": "integer", "required": True, "min": 1, "max": 52}
    ),
    "collect": _message(),
    "shuffle_stack": _message(),
    "draw": _message(),
    "play": _message(card=_CARD, face_up={"type": "boolean", "required": True}),
    "take": _message(slot=_SLOT),
    "flip": _message(slot=_SLOT),
    "pass_card": _message(card=_CARD, to=_ID),
    "kick": _message(player_id=_ID),
    "make_host": _message(player_id=_ID),
    "ping": _message(),
}

NAME_BODY_SCHEMA: dict = {
    "name": {
        "type": "string",
        "required": True,
        "coerce": _strip,
        "minlength": 1,
        "maxlength": NAME_MAX,
    }
}


def _validate(schema: dict, document: Any) -> dict:
    if not isinstance(document, dict):
        raise ValueError("Message must be a JSON object")  # noqa: TRY004
    for field, rule in schema.items():
        if rule.get("type") == "integer" and isinstance(document.get(field), bool):
            raise ValueError(f"Invalid message ({field}: must be an integer)")
    validator = Validator(schema, allow_unknown=False)
    if not validator.validate(document):
        problems = "; ".join(f"{k}: {v[0]}" for k, v in validator.errors.items())
        raise ValueError(f"Invalid message ({problems})")
    return validator.document


def validate_message(message: Any) -> dict:
    """Validate a client WebSocket message; returns the normalized dict."""
    if not isinstance(message, dict) or message.get(_TYPE) not in MESSAGE_SCHEMAS:
        raise ValueError("Unknown message type")
    return _validate(MESSAGE_SCHEMAS[message[_TYPE]], message)


def validate_name_body(body: Any) -> dict:
    """Validate the body of POST /api/rooms and POST /api/rooms/{code}/join."""
    return _validate(NAME_BODY_SCHEMA, body)
