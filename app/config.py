"""Constants: limits, alphabets, timeouts. Overridable by environment variables."""

import os

MAX_PLAYERS: int = int(os.environ.get("MAX_PLAYERS", "8"))
MAX_ROOMS: int = int(os.environ.get("MAX_ROOMS", "50"))
MAX_MESSAGE_BYTES: int = int(os.environ.get("MAX_MESSAGE_BYTES", "2048"))
IDLE_ROOM_SECONDS: int = int(os.environ.get("IDLE_ROOM_SECONDS", str(6 * 60 * 60)))
LOG_KEEP: int = 50
ROOM_CODE_LENGTH: int = 6
ROOM_CODE_ALPHABET: str = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0 O 1 I L
