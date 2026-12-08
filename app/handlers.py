"""Message type -> handler function dispatch table.

Each handler takes (room, player_id, message) and returns a new room, or
raises ValueError.
"""

from collections.abc import Callable

from app import game, schemas

Handler = Callable[[dict, str, dict, float], dict]


def handle_shuffle_stack(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.shuffle_stack(room, player_id)


def handle_deal(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.deal(room, player_id, message["per_player"])


def handle_set_next_player(
    room: dict, player_id: str, message: dict, now: float
) -> dict:
    return game.set_next_player(room, player_id, message["player_id"])


def handle_collect_all(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.collect_all(room, player_id)


def handle_reorder_players(
    room: dict, player_id: str, message: dict, now: float
) -> dict:
    return game.reorder_players(room, player_id, message["order"])


def handle_kick(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.remove_player(room, player_id, message["player_id"])


def handle_make_host(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.make_host(room, player_id, message["player_id"])


def handle_set_scorekeeper(
    room: dict, player_id: str, message: dict, now: float
) -> dict:
    return game.set_scorekeeper(room, player_id, message["player_id"])


def handle_score_add_row(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.score_add_row(room, player_id)


def handle_score_delete_row(
    room: dict, player_id: str, message: dict, now: float
) -> dict:
    return game.score_delete_row(room, player_id, message["row"])


def handle_score_set(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.score_set(
        room,
        player_id,
        message["row"],
        message["player"],
        message["field"],
        message["value"],
    )


def handle_score_clear(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.score_clear(room, player_id)


def handle_draw(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.draw(room, player_id)


def handle_play(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.play(room, player_id, message["card"], message["face_up"])


def handle_take(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.take(room, player_id, message["slot"])


def handle_flip(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.flip(room, player_id, message["slot"])


def handle_pass_card(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.pass_card(room, player_id, message["card"], message["to"])


def handle_reorder_hand(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.reorder_hand(room, player_id, message["order"])


def handle_sort_hand(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.sort_hand(
        room, player_id, message["by"], message["descending"], message["ace_high"]
    )


def handle_collect_trick(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.collect_trick(room, player_id, message.get("to"))


def handle_set_bid(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.set_bid(room, player_id, message["bid"])


def handle_chat(room: dict, player_id: str, message: dict, now: float) -> dict:
    return game.add_chat(room, player_id, message["text"], now)


def handle_ping(room: dict, player_id: str, message: dict, now: float) -> dict:
    return room


HANDLERS: dict[str, Handler] = {
    "shuffle_stack": handle_shuffle_stack,
    "deal": handle_deal,
    "set_next_player": handle_set_next_player,
    "collect_all": handle_collect_all,
    "reorder_players": handle_reorder_players,
    "kick": handle_kick,
    "make_host": handle_make_host,
    "set_scorekeeper": handle_set_scorekeeper,
    "score_add_row": handle_score_add_row,
    "score_delete_row": handle_score_delete_row,
    "score_set": handle_score_set,
    "score_clear": handle_score_clear,
    "draw": handle_draw,
    "play": handle_play,
    "take": handle_take,
    "flip": handle_flip,
    "pass_card": handle_pass_card,
    "reorder_hand": handle_reorder_hand,
    "sort_hand": handle_sort_hand,
    "collect_trick": handle_collect_trick,
    "set_bid": handle_set_bid,
    "chat": handle_chat,
    "ping": handle_ping,
}

# Message types that never change the shared state view, so no state is sent.
# (chat is delivered as its own "chat" message instead.)
QUIET_TYPES: frozenset[str] = frozenset({"ping", "chat"})


def dispatch(room: dict, player_id: str, message: object, now: float = 0.0) -> dict:
    """Validate `message` and run its handler. Raises ValueError."""
    clean = schemas.validate_message(message)
    return HANDLERS[clean["type"]](room, player_id, clean, now)
