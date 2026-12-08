"""Constants: limits, alphabets, timeouts. Overridable by environment variables."""

import os

MAX_PLAYERS: int = int(os.environ.get("MAX_PLAYERS", "8"))
MAX_ROOMS: int = int(os.environ.get("MAX_ROOMS", "50"))
MAX_MESSAGE_BYTES: int = int(os.environ.get("MAX_MESSAGE_BYTES", "4096"))
IDLE_ROOM_SECONDS: int = int(os.environ.get("IDLE_ROOM_SECONDS", str(6 * 60 * 60)))
LOG_KEEP: int = 50
ROOM_CODE_LENGTH: int = 6
ROOM_CODE_ALPHABET: str = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0 O 1 I L
CHAT_KEEP: int = 200
CHAT_MAX_CHARS: int = 500
CHAT_RATE_COUNT: int = 5  # messages ...
CHAT_RATE_SECONDS: float = 10.0  # ... per this many seconds, per player
BID_MAX_CHARS: int = 10  # e.g. "blind nil", "0", "12"
BID_MAX_NUMBER: int = 1000

SCORE_MAX_ROWS = 100
# The family's inside joke: a Jess is always the default scorekeeper.
DEFAULT_SCOREKEEPER_NAMES = ("jess", "jessica")
