# Family Card Table: v1 Build Plan

A web app where family members play cards together virtually. v1 is a single open-rules "card table": up to 8 players share a session, the server handles shuffling, dealing and collecting, and players move cards however their house rules say.

Read `CLAUDE.md` as well as this file. If the two conflict, stop and ask.

---

## 1. Goals and non-goals

**Goals for v1**
- Create a room, share a short code, and up to 8 people join from phones or laptops.
- Server-authoritative game state: no player can see another player's hand.
- Automatic shuffle of a standard 52-card deck, even deal, and collecting every card back into one stack.
- Leftover cards after a deal stay in a face-down stack that nobody can see into.
- Open rules: the app moves cards and keeps a log. It does not enforce any particular game.
- Runs locally with one command, then in a Docker container (AWS deployment is a later phase).

**Non-goals for v1** (design so these are easy to add later)
- Score keeping, accounts or passwords, persistence across restarts, chat, jokers, multiple decks, game-specific rules, drag and drop, more than one server instance.

---

## 2. Tech stack and constraints

| Area | Choice |
|---|---|
| Language | Python 3.12+ |
| Web framework | FastAPI, with uvicorn and WebSockets |
| Dependencies | Poetry (`pyproject.toml`, committed `poetry.lock`) |
| Validation | Plain function signatures and checks for simple input; **Cerberus** schemas for complex input (all WebSocket and HTTP request bodies) |
| HTTP and WebSocket clients | `requests` for sync calls and `aiohttp` for async calls. **Do not use `httpx`.** In v1 they are used only by the test suite (dev dependencies) |
| Frontend | HTML, CSS and vanilla JavaScript only. No frameworks, no bundler, no npm |
| Styling | Tailwind CSS plus daisyUI 5+, built with the **Tailwind standalone CLI** so Node is not required |
| Tests | pytest and pytest-asyncio, Ruff for lint and format. Integration tests run a real uvicorn server on a free local port (see Phase 3). They do not use Starlette's `TestClient`, which requires `httpx` |
| State | In memory only |
| Deployment (later) | Docker image, ECS on Fargate, single task |

**Python style rules (strict)**
- Functional style. **Do not define classes.** Use module-level functions and plain `dict`, `list`, `tuple` and `str` data.
- **No Pydantic models** of our own. FastAPI uses Pydantic internally, and that is fine. Do not declare `BaseModel` subclasses or use `dataclass`.
- Raise built-in `ValueError` with a clear message for rule violations. Do not create exception classes.
- Game logic functions are pure where practical: they take a room dict and return a new room dict (or raise `ValueError`). Keep I/O (WebSockets, time, randomness sources) at the edges and pass them in so logic is testable.
- Type hints on all function signatures. Small functions with one job. No global mutable state except the room registry module described below.
- Add dependencies only when needed, and say why in the commit message.

---

## 3. Repository layout

```
.
├── CLAUDE.md
├── docs/
│   └── PLAN.md                 # this file
├── pyproject.toml
├── poetry.lock
├── Dockerfile
├── .dockerignore
├── .gitignore
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app, HTTP routes, WebSocket endpoint, static mount
│   ├── config.py               # constants: limits, alphabets, timeouts
│   ├── cards.py                # make_deck, shuffle, card id helpers
│   ├── game.py                 # pure functions that transform a room dict
│   ├── views.py                # build the per-player view of a room (hides private info)
│   ├── rooms.py                # in-memory registry, locks, create/join/cleanup
│   ├── connections.py          # live WebSocket registry and broadcast helpers
│   ├── schemas.py              # Cerberus schemas for every client message and HTTP body
│   └── handlers.py             # message type -> handler function dispatch table
├── static/
│   ├── index.html
│   ├── app.js
│   ├── tailwind/
│   │   ├── input.css           # @import "tailwindcss"; @plugin for daisyUI
│   │   └── daisyui.mjs         # downloaded per the daisyUI standalone-CLI instructions
│   └── css/
│       └── app.css             # built output (gitignored, produced by the build)
├── scripts/
│   └── build_css.sh            # runs the Tailwind standalone CLI
└── tests/
    ├── test_cards.py
    ├── test_game.py
    ├── test_views.py
    ├── test_schemas.py
    ├── test_rooms.py
    └── test_ws.py
```

---

## 4. Data model (plain dicts)

**Card id**: a string `RANK + SUIT`. Ranks `A 2 3 4 5 6 7 8 9 10 J Q K`, suits `S H D C`. Examples: `"AS"`, `"10H"`, `"KD"`. The deck is 52 unique ids.

**Room**
```python
{
    "code": "K7QM2X",
    "created_at": 1760000000.0,  # epoch seconds, injected by caller
    "last_active": 1760000000.0,
    "host_id": "p_ab12",
    "phase": "lobby" | "playing",  # "lobby" = all cards in the stack, nothing dealt
    "players": {  # keyed by player id; dict preserves seat order
        "p_ab12": {
            "id": "p_ab12",
            "name": "Ryan",
            "token": "...",
            "connected": True,
            "hand": ["AS", "10H"],
        },
    },
    "stack": ["..."],  # face-down draw pile; index -1 is the top
    "table": [  # cards played to the table
        {"slot": 1, "card": "KD", "owner": "p_ab12", "face_up": True},
    ],
    "next_slot": 2,
    "log": [{"seq": 1, "text": "Ryan dealt 5 cards each"}],  # keep the last 50
    "next_seq": 2,
}
```

**New room**: `phase = "lobby"`, `stack` = the full 52-card deck in a fixed order, `table` empty, one player (the host).

**Per-player view** (what the server sends; produced by `views.py`)
```python
{
    "code": "K7QM2X",
    "phase": "playing",
    "max_players": 8,
    "you": {"id": "p_ab12", "name": "Ryan", "is_host": True, "hand": ["AS", "10H"]},
    "players": [
        {
            "id": "p_ab12",
            "name": "Ryan",
            "connected": True,
            "hand_count": 5,
            "is_host": True,
        }
    ],
    "stack_count": 12,  # never the contents
    "table": [{"slot": 1, "owner": "p_ab12", "face_up": True, "card": "KD"}],
    "log": [...],
    "limits": {"max_per_player": 6},  # 52 // number of players
}
```
Table entries with `face_up: False` include `"card"` only when the viewer is the owner. For everyone else `"card"` is `null`.

**Invariant (assert in tests after every action)**: the cards across all hands, the stack and the table are exactly the 52 unique cards, with no duplicates and none missing.

---

## 5. Game rules and actions

All state changes happen on the server. Each action validates the sender, mutates under the room's lock, appends a log line, then broadcasts a fresh per-player view to everyone in the room.

| Action | Who | Behavior |
|---|---|---|
| `deal` `{per_player}` | host | Collect everything first, shuffle, deal round-robin so every player gets exactly `per_player` cards, and leave the rest as the face-down stack. Require `1 <= per_player <= 52 // player_count`. Set `phase = "playing"`. Can be used mid-hand to redeal. |
| `collect` | host | Move every card from all hands and the table back into one stack and clear the table. Set `phase = "lobby"`. Order does not matter, because `deal` shuffles. |
| `shuffle_stack` | host | Shuffle the cards currently in the stack only. |
| `draw` | any player | Move the top card of the stack into the sender's hand. Error if the stack is empty. |
| `play` `{card, face_up}` | any player | Move a card from the sender's hand to the table, with a new slot id. Face-down plays stay hidden from others. |
| `take` `{slot}` | any player | Face-up table card: any player may take it into their hand. Face-down table card: only its owner may. |
| `flip` `{slot}` | owner of the card | Toggle `face_up` on a table card. |
| `pass_card` `{card, to}` | any player | Move a card from the sender's hand to another player's hand. The sender's and receiver's names go in the log, but not the card, unless the card is face-up elsewhere. |
| `kick` `{player_id}` | host | Remove the player. Their hand returns to the stack. Their table cards go back to the stack too. Cannot kick yourself. |
| `make_host` `{player_id}` | host | Transfer host rights. |
| `ping` | any player | Keepalive. No state change and no broadcast. |

**Joining and leaving**
- Max 8 players per room. Joining is allowed in any phase. A late joiner starts with an empty hand until the host deals again.
- Disconnecting does not remove a player. They keep their seat and cards and show as "disconnected".
- Reconnecting uses the player token. The server replays the current view on connect.
- Removing a player (kick) returns their cards to the stack, so the 52-card invariant holds.

**Log lines** are short and neutral, for example "Sam drew a card", "Ana played a card face down", "Ryan dealt 5 cards each". Do not reveal hidden cards in the log.

**Randomness**: use `random.SystemRandom().shuffle`, or accept an injectable shuffle function in `game.py` so tests can pass a deterministic one.

---

## 6. API and protocol

**HTTP** (all bodies validated with Cerberus)

| Route | Body | Response |
|---|---|---|
| `POST /api/rooms` | `{"name": str}` | `{"code", "player_id", "token"}` |
| `POST /api/rooms/{code}/join` | `{"name": str}` | `{"code", "player_id", "token"}` or 404 or 409 (room full) |
| `GET /healthz` | none | `{"status": "ok"}` |

Names: 1–20 characters after trimming, unique within the room (case-insensitive). Normalize room codes to uppercase.

**WebSocket**: `GET /ws/{code}?token=...`
- Reject (close code 4401) if the room or token is invalid.
- On connect: mark the player connected, send `{"type": "state", "state": <view>}`, and broadcast to the others.
- Client to server: `{"type": "<action>", ...fields}` as in section 5.
- Server to client: `{"type": "state", "state": <view>}` after every change, and `{"type": "error", "message": "..."}` to the sender only for invalid actions.
- On disconnect: mark the player disconnected and broadcast.
- Cap incoming message size (for example 2 KB) and ignore or close on malformed JSON.

**Dispatch**: `handlers.py` holds a dict `{"deal": handle_deal, ...}`. Each handler takes `(room, player_id, message)` and returns a new room or raises `ValueError`. Each message type has a Cerberus schema in `schemas.py`. Unknown types return an error.

---

## 7. Server concerns

- **One process, one worker.** Run `uvicorn app.main:app --workers 1`. State is in memory, so multiple workers or tasks would each hold different rooms.
- **Concurrency**: one `asyncio.Lock` per room, kept in `rooms.py`. Apply each action while holding it.
- **Registry**: a module-level dict `{code: room}` in `rooms.py`. No classes.
- **Room codes**: 6 characters from an unambiguous alphabet (no `0 O 1 I L`), generated with `secrets`. Retry on collision.
- **Player ids and tokens**: ids like `p_` plus a short random string. Tokens from `secrets.token_urlsafe(16)`. Tokens are only ever returned to their owner and never included in a view.
- **Cleanup**: a background task removes rooms with no connected players and no activity for 6 hours. Cap total rooms (for example 50) so the process cannot be filled by accident or abuse.
- **Static files**: mount `static/` at `/` after the API routes, with `html=True`.
- **Logging**: standard `logging`, JSON or plain lines to stdout. Do not log tokens.
- **Config**: limits and timeouts live in `config.py`, overridable by environment variables.

---

## 8. Frontend

Vanilla JS in one file at first (`static/app.js`), split into a few modules if it passes roughly 400 lines. Mobile-first, since people will mostly be on phones.

**Screens**
1. **Home**: "Create table" (enter a name) and "Join table" (enter a name and code). A `?code=ABC123` link pre-fills the code.
2. **Table**:
   - Top bar: room code with a copy-link button, a connection status indicator, and your name.
   - Seats: a compact list or ring of players showing name, card count, host badge and a disconnected badge.
   - Centre: the table area (played cards, face down shown as a card back) and the stack (card-back image with the count).
   - Bottom: your hand as a row of cards that wraps or scrolls horizontally.
   - Controls: Draw, Play face up, Play face down, Take, Flip, Pass to… (a player picker), and Sort (by suit, by rank).
   - Host panel (host only): number-of-cards stepper capped by `limits.max_per_player`, a Deal button, Collect, Shuffle stack, Make host, and Remove player.
   - Activity log: collapsible, newest first.

**Interaction model**: tap a card to select it, then use the action buttons. This works on touch without drag and drop. Sorting is client-side only and does not change what the server stores.

**Rendering**: cards are styled with daisyUI and Tailwind utility classes. Use text suits (♠ ♥ ♦ ♣), with red for hearts and diamonds and a dark colour for spades and clubs. Include `aria-label`s such as "Ace of Spades".

**Networking**
- Store `{code, player_id, token}` in `localStorage` after create or join.
- Open the WebSocket on load if a session exists. Auto-reconnect with exponential backoff (1s up to 15s). Show a "Reconnecting…" banner.
- Send `ping` every 25 seconds, so load balancers do not close idle connections.
- Render purely from the latest `state` message. Do not keep optimistic local game state.
- Escape all player-supplied text. Use `textContent`, never `innerHTML`, for names and log lines.

**CSS build**
- `scripts/build_css.sh` runs the Tailwind standalone CLI: input `static/tailwind/input.css`, output `static/css/app.css`, minified.
- `input.css` imports Tailwind, enables daisyUI 5 as a plugin, and points Tailwind at `static/**/*.html` and `static/**/*.js`.
- Follow the current daisyUI and Tailwind docs for the standalone-CLI setup. Check them rather than relying on memory, since the syntax has changed between versions. Pick one light and one dark daisyUI theme.

---

## 9. Phases

Do one phase at a time. At the end of each phase: run lint and tests, update this file's checklist, and commit.

### Phase 0: Project scaffold
- `poetry init` (Python 3.12+), add `fastapi`, `uvicorn[standard]`, `cerberus`. Dev deps: `pytest`, `pytest-asyncio`, `aiohttp`, `requests`, `ruff`. Do not add `httpx`.
- Create the layout from section 3 with minimal stubs, `.gitignore` (including `static/css/app.css`, `.venv`, `__pycache__`), and `GET /healthz`.
- Add a short `README.md` with run and test commands.
- **Done when**: `poetry run uvicorn app.main:app --reload` serves `/healthz`, and `poetry run pytest` and `poetry run ruff check .` pass.

### Phase 1: Cards and game logic (pure functions, test first)
- `cards.py`: `make_deck`, `shuffle` (injectable), `card_label`.
- `game.py`: `new_room`, `add_player`, `remove_player`, `deal`, `collect`, `shuffle_stack`, `draw`, `play`, `take`, `flip`, `pass_card`, `make_host`, plus the log helper.
- `views.py`: `view_for(room, player_id)`.
- Tests cover:
  - The 52-card invariant after every action (a helper `assert_valid_room`).
  - Deal math for 1 to 8 players, including max `per_player`, and a rejection above the limit.
  - Leftover cards form the stack, and the stack count equals `52 - players * per_player`.
  - `collect` returns every card, including cards on the table.
  - Face-down table cards are hidden from everyone but the owner in views.
  - Other players' hands never appear in a view.
  - Permission errors (non-host deal, taking another player's face-down card).
  - Kick returns cards to the stack.
- **Done when**: all logic tests pass with no web code involved.

### Phase 2: Validation, rooms and handlers
- `schemas.py`: Cerberus schemas for each message type and the two HTTP bodies. Use `allow_unknown=False`.
- `rooms.py`: registry, locks, create room, join room, token lookup, idle cleanup function (time injected).
- `handlers.py`: dispatch table.
- Tests: schema accept and reject cases, room code format and collisions, full-room rejection, duplicate names, cleanup of idle rooms.
- **Done when**: you can drive a whole hand through `handlers` in tests without HTTP.

### Phase 3: HTTP and WebSocket layer
- Routes from section 6, `connections.py` for the live socket registry and broadcast, background cleanup task started in the app lifespan.
- Integration tests against a real server. A pytest fixture starts uvicorn programmatically in a background thread on a free port (bind port 0 or pick one with `socket`), waits for `/healthz`, and shuts it down afterwards. Use `requests` for the HTTP routes and `aiohttp` (`ClientSession.ws_connect`) for WebSocket clients in `pytest-asyncio` tests. Do not use Starlette's `TestClient`, because it needs `httpx`.
- Cover: create and join, two clients connected to one room, deal and check each client sees only its own hand, reconnect with the same token, bad token rejected, oversized or malformed messages handled, error message sent only to the sender.
- **Done when**: two test clients can play a short hand over WebSockets.

### Phase 4: Frontend
- `index.html`, `app.js`, CSS build script, and the screens in section 8.
- Manual checklist (include in the PR or commit notes):
  - Open the app in 3 browser windows, create and join, deal 5 cards, and confirm each window sees only its own hand.
  - Play face up, face down, take, flip, pass, draw, collect and redeal.
  - Refresh a window and confirm it returns to the same seat and hand.
  - Stop and restart the server and confirm the UI shows a sensible "table not found" state and returns to Home.
  - Check a phone-sized viewport.
- **Done when**: a family game can be played end to end on localhost.

### Phase 5: Docker, local
- Multi-stage `Dockerfile`:
  1. Build stage: download the Tailwind standalone binary and the daisyUI plugin file, build `static/css/app.css`. Pin versions.
  2. Runtime stage: `python:3.12-slim`, install only main dependencies with Poetry (no virtualenv inside the container), copy `app/` and `static/`, run as a non-root user, expose 8000, and start `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`.
- `.dockerignore` covering `.git`, `.venv`, `tests`, caches and docs.
- Make the image architecture explicit: build for the CPU the Fargate task will use (`linux/arm64` if using Graviton, `linux/amd64` otherwise). The Tailwind binary download must match the build architecture.
- **Done when**: `docker build` and `docker run -p 8000:8000` work and the manual checklist from Phase 4 passes against the container. Image size is reasonable.

### Phase 6 (do NOT start until the owner asks): AWS deployment
The owner wants to learn AWS directly. **Do not run AWS CLI commands that create or change resources.** Explain each step and what it does, give the commands or console steps, and let the owner run them.

Target design:
- **ECR** repository for the image.
- **ECS on Fargate**, one cluster, one service, **desired count 1**. State is in memory, so a second task would hold different rooms.
- **Application Load Balancer** with an HTTPS listener (ACM certificate) and a target group health-checking `/healthz`. WebSockets work through an ALB without extra configuration.
- Set the ALB **idle timeout** above the client's ping interval (the default of 60 seconds is fine with 25-second pings).
- **Route 53** record for a friendly domain.
- **CloudWatch Logs** for container output.
- **IAM**: a task execution role, plus a least-privilege deploy user or role.
- **AWS Budgets** alert created first.
- Deployments end games in progress, because state is in memory. Warn the family before deploying.
- Infrastructure as code (Terraform or CDK) is the owner's call. Ask which they prefer before writing any.

---

## 10. Working agreements for Claude Code

- Start each phase in plan mode and show the plan before editing.
- Write tests first for logic (Phases 1 and 2).
- Run `poetry run ruff check .`, `poetry run ruff format --check .` and `poetry run pytest` before finishing each phase. Fix failures instead of skipping tests.
- Make small, focused commits, one per phase or sub-task.
- Do not add dependencies, files outside the layout, or a frontend build tool without asking.
- Follow the Python style rules in section 2 exactly. If a task seems to need a class or Pydantic, stop and ask.
- Never send one player's private information (hand, face-down cards, tokens) to another player. Every change to `views.py` needs a test proving this.
- Keep this plan current: tick the checklist below and note any decision that changes the design.

---

## 11. Definition of done for v1

- [x] Phase 0: scaffold, health check, tooling passes
- [x] Phase 1: game logic and invariant tests pass
- [x] Phase 2: schemas, rooms and handlers pass
- [x] Phase 3: HTTP and WebSocket flow works with two clients
- [ ] Phase 4: playable in a browser on desktop and phone-sized screens (code done; **manual browser checks pending**, see Phase 4 checklist)
- [ ] Phase 5: runs in Docker locally (Dockerfile written; **not built or run: Docker daemon was not running**)
- [x] README explains how to run, test and build the image
- [x] No player can see another player's hand or face-down cards (covered by tests)

---

## 12. Assumptions and open questions

Assumptions made for v1 (change them in this file if wrong):
- Anyone with the room code can join, with no password. Codes are short-lived and rooms expire when idle.
- The host is whoever creates the room, and can transfer host rights.
- A standard 52-card deck only, with no jokers.
- Rooms disappear on server restart.

Later ideas, in rough order: score keeping, optional room password, saved state (SQLite or DynamoDB), a chat box, drag and drop, multiple decks and jokers, game-specific modes, and multi-instance support (this would need shared state such as Redis).
