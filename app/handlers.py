"""Message type -> handler function dispatch table.

Each handler takes (room, player_id, message) and returns a new room, or
raises ValueError.
"""

from collections.abc import Callable

from app import game, schemas

Handler = Callable[[dict, str, dict], dict]


def handle_deal(room: dict, player_id: str, message: dict) -> dict:
    return game.deal(room, player_id, message["per_player"])


def handle_collect(room: dict, player_id: str, message: dict) -> dict:
    return game.collect(room, player_id)


def handle_shuffle_stack(room: dict, player_id: str, message: dict) -> dict:
    return game.shuffle_stack(room, player_id)


def handle_draw(room: dict, player_id: str, message: dict) -> dict:
    return game.draw(room, player_id)


def handle_play(room: dict, player_id: str, message: dict) -> dict:
    return game.play(room, player_id, message["card"], message["face_up"])


def handle_take(room: dict, player_id: str, message: dict) -> dict:
    return game.take(room, player_id, message["slot"])


def handle_flip(room: dict, player_id: str, message: dict) -> dict:
    return game.flip(room, player_id, message["slot"])


def handle_pass_card(room: dict, player_id: str, message: dict) -> dict:
    return game.pass_card(room, player_id, message["card"], message["to"])


def handle_kick(room: dict, player_id: str, message: dict) -> dict:
    return game.remove_player(room, player_id, message["player_id"])


def handle_make_host(room: dict, player_id: str, message: dict) -> dict:
    return game.make_host(room, player_id, message["player_id"])


def handle_ping(room: dict, player_id: str, message: dict) -> dict:
    return room


HANDLERS: dict[str, Handler] = {
    "deal": handle_deal,
    "collect": handle_collect,
    "shuffle_stack": handle_shuffle_stack,
    "draw": handle_draw,
    "play": handle_play,
    "take": handle_take,
    "flip": handle_flip,
    "pass_card": handle_pass_card,
    "kick": handle_kick,
    "make_host": handle_make_host,
    "ping": handle_ping,
}

# Message types that never change state, so nothing is broadcast.
QUIET_TYPES: frozenset[str] = frozenset({"ping"})


def dispatch(room: dict, player_id: str, message: object) -> dict:
    """Validate `message` and run its handler. Raises ValueError."""
    clean = schemas.validate_message(message)
    return HANDLERS[clean["type"]](room, player_id, clean)
