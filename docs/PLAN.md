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
│   ├── js/                     # ES modules (no bundler): app, net, render, dnd, chat, scoreboard, cards, store, util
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

## 4. Data model (plain dicts) — updated for v1.1

**Card id**: a string `RANK + SUIT`. Ranks `A 2 3 4 5 6 7 8 9 10 J Q K`, suits `S H D C`. Examples: `"AS"`, `"10H"`, `"KD"`. The deck is 52 unique ids.

**Room**
```python
{
    "code": "K7QM2X",
    "created_at": 1760000000.0,  # epoch seconds, injected by caller
    "last_active": 1760000000.0,
    "host_id": "p_ab12",
    "phase": "lobby" | "playing",  # "lobby" until the first deal and after collect_all
    "players": {  # keyed by player id
        "p_ab12": {
            "id": "p_ab12",
            "name": "Ryan",
            "token": "...",
            "connected": True,
            "hand": ["AS", "10H"],  # order is meaningful and persisted
            "bid": "3",  # short public text, "" = none
            "won": [
                ["KD", "2C"],
                ["9S"],
            ],  # tricks won; each trick is a list of card ids
            "chat_times": [1760000001.0],
        },  # recent chat timestamps (rate limit), never in views
    },
    "seat_order": ["p_ab12", "..."],  # clockwise play order; new players are appended
    "next_player_id": "p_ab12",  # highlighted "deals first" player; defaults to the host
    "stack": ["..."],  # face-down pile; index -1 is the top. New rooms start shuffled.
    "table": [{"slot": 1, "card": "KD", "owner": "p_ab12", "face_up": True}],
    "next_slot": 2,
    "log": [
        {"seq": 1, "ts": 1760000000.0, "text": "Ryan dealt 5 cards each"}
    ],  # last 50
    "next_seq": 2,
    "chat": [
        {
            "seq": 1,
            "player_id": "p_ab12",
            "name": "Ryan",
            "text": "hi",
            "ts": 1760000002.0,
        }
    ],  # last 200
    "next_chat_seq": 2,
    "scorekeeper_id": None,  # the host's pick; None = default (see Scoreboard)
    "scoreboard": {
        "rows": [
            {"id": 1, "cells": {"ryan": {"bid": "3", "made": "yes", "score": "30"}}}
        ],
        "next_row": 2,
        "names": {"ryan": "Ryan"},  # cell keys are lower-cased player names
    },
}
```

**Per-player view** (`views.view_for`; sent as `{"type": "state", "state": view}`)
```python
{
    "code": "K7QM2X",
    "phase": "playing",
    "max_players": 8,
    "you": {"id": "p_ab12", "name": "Ryan", "is_host": True, "hand": ["AS", "10H"]},
    "players": [  # in seat order
        {
            "id": "p_ab12",
            "name": "Ryan",
            "seat": 0,
            "connected": True,
            "hand_count": 5,
            "won_tricks": 2,
            "bid": "3",
            "won_cards": 6,
            "is_host": True,
        }
    ],
    "next_player_id": "p_ab12",
    "stack_count": 12,  # never the contents
    "table": [{"slot": 1, "owner": "p_ab12", "face_up": True, "card": "KD"}],
    "log": [...],
    "scorekeeper_id": "p_ab12",
    "scoreboard": {"columns": [{"key": "ryan", "name": "Ryan"}], "rows": [...]},
    "limits": {"max_per_player": 4},  # stack size // number of players
}
```
- Face-down table cards include `"card"` only for their owner; for everyone else it is `null`.
- Won piles are **counts only**, for everyone including the owner. Chat and tokens are never in the view.

**Invariant (asserted in tests after every action)**: hands + stack + table + every player's won piles are exactly the 52 unique cards, none duplicated or missing.

---

## 5. Game rules and actions — updated for v1.1

All state changes happen on the server. Each action validates the sender, applies under the room's lock, appends a log line, and broadcasts a fresh per-player view. Host-only actions reject non-hosts with an error.

**Host only**

| Action | Behavior |
|---|---|
| `shuffle_stack` | Shuffle the cards currently in the stack. |
| `deal` `{per_player}` | Deal like a dealer: one card at a time from the **top** of the stack, clockwise in `seat_order`, starting at `next_player_id`, until each player has received `per_player` cards. Needs `per_player >= 1` and `per_player * players <= stack size`. Does **not** collect or shuffle; players keep their cards; leftovers stay in the stack. Sets `phase = "playing"`. |
| `set_next_player` `{player_id}` | Move the highlight. The **only** action that changes `next_player_id` (plus the kick fallback below). |
| `collect_all` | Move every card from hands, table and won piles into the stack, shuffle it, `phase = "lobby"`. |
| `reorder_players` `{order}` | Replace `seat_order`; `order` must be an exact permutation of the current players. |
| `kick` `{player_id}` | Remove a player (not yourself). Their hand, table cards and won piles are shuffled back into the stack. If they were highlighted, the highlight falls back to the first seat. |
| `make_host` `{player_id}` | Transfer host rights. |
| `set_scorekeeper` `{player_id}` | Choose who keeps score. |

**Scorekeeper only** (even the host cannot, unless they are the scorekeeper)

| Action | Behavior |
|---|---|
| `score_add_row` | New round, pre-filled with everyone's current bid. At most 100 rows. |
| `score_set` `{row, player, field, value}` | `field` is `bid` (same rules as `set_bid`), `made` (`""`, `yes`, `no`) or `score` (whole number, may be negative). `""` clears. Not logged. |
| `score_delete_row` `{row}` | Remove one round. |
| `score_clear` | Remove every round. |

**Scoreboard**: not tied to any game; every field is optional. The scorekeeper is the host's pick if that player is still seated; otherwise the first player to join whose first name is Jess or Jessica (a family joke, on purpose); otherwise the host. The app never calculates round scores or judges bids. Scores survive `collect_all`, and a removed player with scores keeps their column (and gets it back by rejoining under the same name).

**Any player**

| Action | Behavior |
|---|---|
| `draw` | Top card of the stack to the end of your hand. Error if the stack is empty. |
| `play` `{card, face_up}` | Hand to table, new slot. |
| `take` `{slot}` | Table card to the end of your hand. Face-down cards only by their owner. |
| `flip` `{slot}` | Owner toggles `face_up`. |
| `pass_card` `{card, to}` | Move a card to another player's hand (log omits the card). |
| `reorder_hand` `{order}` | Exact permutation of your current hand; persisted on the server. |
| `sort_hand` `{by: "suit"\|"rank", descending=false, ace_high=true}` | `cards.sort_hand`. Suit order is spades, hearts, clubs, diamonds; ranks ascend within a suit (and suits within a rank); `descending` reverses everything. New cards are appended, never auto-sorted. |
| `collect_trick` `{to?}` | Move all table cards into one new trick in `to`'s won pile (default: yourself). Only the host may name someone else. Error if the table is empty. Log: "Ana collected a trick" / "Ryan gave a trick to Sam". |
| `set_bid` `{bid}` | Set **your own** bid: up to 10 printable characters after trimming ("blind nil", "0"-"6" in Card Football; higher or other text for games like Spades). Numbers go up to 1000. Empty clears it. Visible to everyone. Not logged. `collect_all` clears every bid; `deal` does not. |
| `chat` `{text}` | 1-500 chars after trimming; stored in `room["chat"]` (last 200) with a server timestamp. At most 5 per 10 s per player. Not part of the state view. |
| `ping` | Keepalive; no state change. |

**Joining, leaving, reconnecting**
- Max 8 players. Joining is allowed in any phase; a late joiner starts with an empty hand and the last seat.
- Disconnecting never removes a player. `connected` is true while the player has at least one open socket (phone plus laptop is fine).
- Reconnecting uses the token and keeps seat, hand order, table cards, won piles and host status.
- **Reclaim** (`POST /api/rooms/{code}/reclaim {"name"}`): if the name matches a currently *disconnected* player, return that `player_id` with a **new** token (the old one stops working). Connected player: 409. Unknown name: 404. *Trade-off accepted:* anyone with the room code who knows a disconnected player's name can take the seat; the host can kick them.

**Log lines** are short and neutral and never reveal hidden cards.

**Randomness**: `random.SystemRandom().shuffle`, or an injectable shuffle function so tests are deterministic.

---

## 6. API and protocol — updated for v1.1

**HTTP** (bodies validated with Cerberus)

| Route | Body | Response |
|---|---|---|
| `POST /api/rooms` | `{"name"}` | `{"code", "player_id", "token"}` |
| `POST /api/rooms/{code}/join` | `{"name"}` | credentials, or 404, or 409 (room full or name taken) |
| `POST /api/rooms/{code}/reclaim` | `{"name"}` | credentials with a new token, or 404, or 409 (player connected) |
| `GET /healthz` | none | `{"status": "ok"}` |

Names: 1-20 characters after trimming, unique within the room (case-insensitive). Room codes are normalized to uppercase.

**WebSocket**: `GET /ws/{code}?token=...`
- Every HTTP response has `Cache-Control: no-cache`, so browsers revalidate (ETag) and never run stale JS after an update.
- Invalid room or token: close code 4401. A removed (kicked) player's sockets are closed with 4403.
- On connect: mark connected, send `state`, then `chat_history`, and broadcast state to the others.
- **Client to server**: `{"type": "<action>", ...}` as in section 5.
- **Server to client**: `{"type": "state", "state": view}` after every change; `{"type": "chat_history", "messages": [...]}` on connect; `{"type": "chat", "message": {...}}` per new chat message (to everyone in the room); `{"type": "error", "message": "..."}` to the sender only.
- Incoming frames are capped at 4096 bytes (chat can reach 500 multi-byte characters); oversize closes with 1009; malformed JSON gets an error.

**Dispatch**: `handlers.HANDLERS` maps message type to `handler(room, player_id, message, now)`, which returns a new room or raises `ValueError`. Every type has a Cerberus schema (`allow_unknown=False`) in `schemas.py`. Unknown types return an error. The removed v1 `collect` action is rejected.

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

## 8. Frontend — updated for v1.1

Vanilla JS as ES modules (`<script type="module" src="/js/app.js">`), no bundler. Mobile first. Modules: `app.js` (wiring, home, dialogs), `net.js` (session, WebSocket, backoff, ping), `render.js` (whole UI from the latest state), `dnd.js` (Pointer Events drag and drop), `chat.js`, `cards.js`, `store.js` (local UI state), `util.js`.

**Home**: a centred table illustration with **Create table** and **Join table** (daisyUI dialogs). If a saved session exists, a prominent **Resume your table** button shows above them. A `?code=ABC123` link pre-fills the join dialog. If joining fails with 409 (name taken), a **take my seat back** button calls the reclaim route.

**Round table**: a CSS-gradient felt oval with a wood rim. Seats sit on an ellipse in percentages; the viewer is at the bottom and seat `i` (relative to the viewer) is at angle `90deg + i * 360 / n`, so play runs clockwise on screen (bottom, left, top, right). A nameplate shows a coloured initial avatar, name, host crown, a small dot (green = connected, yellow = not), a fan of up to 7 card backs with an `xN` badge, and the won pile with an `xN` tricks badge. The highlighted player (`next_player_id`) has a glowing ring (no text label); the host clicks a seat to move it. The draw stack and its count sit in a side panel next to the table (above it on phones), not on the felt; click it or drag it to your hand to draw. The centre of the table holds only the played cards, placed toward their owner's side with a stable per-slot rotation, plus the **Trick (N)** drag handle. Your hand is a fanned row under the table that never scrolls: cards overlap more as the hand grows (26 cards fit).

**Controls**: a sticky dealer's tray for the host (**Shuffle**, **Deal [N] each** with a stepper capped by what the stack allows, **Collect trick for [player]**, **Collect all & shuffle**); a toolbar for everyone (Sort: Suit, Sort: Rank, Ace high, Play face down, Chat with unread badge, Activity log with a local `HH:MM` per line, date added if not today) plus **Players** for the host; a **Collect trick** button above the hand while the table has cards (collects to yourself).

**Bids**: a **My bid** control above your hand: `−` / `+` step through none, blind nil, 0, 1, 2, ... (up to 1000), or type a number or short text (suggestions: blind nil, 0-6). Each nameplate shows a `Bid: X` badge to everyone. The app does not score or enforce bids.

**Scoreboard dialog** (everyone, from the toolbar): one row per round; under each player three mini columns: **Bid**, **Made** (a checkbox) and **Score**, what they got that round. A **Total** row sums each player's scores automatically. The scorekeeper gets editable fields, **Add round**, delete-round and **Clear scoreboard** (with confirmation); everyone else sees it read-only, updating live. The host can change the scorekeeper from the dialog.

**Selection** (local only, never sent): tap a hand card to select it, tap again to deselect. The selected card rises 16px with a thick primary border and glow; `aria-pressed` is set. **Play** and **Play face down** appear while a card is selected; Pass uses it too. `Enter` plays it face up, `Escape` deselects. Selection survives state updates, drags, reorders and sorts while the card is still in the hand. A table card can be tapped to select it for **Take** and **Flip**.

**Drag and drop** (Pointer Events, `touch-action: none`, 6px threshold, ghost follows the pointer; taps never start drags):
- Within the hand: placeholder at the insertion point; drop sends `reorder_hand` and applies the order locally until the next state.
- Hand card to the felt: `play` (face down when the toggle is on); to the "Face down" zone: always face down.
- Table card (face-up, or your own) to your hand: `take`. Stack to your hand, or tap the stack: `draw`.
- Trick handle to a seat: `collect_trick {to}`. The host may drop on any seat, others only on their own; valid seats are highlighted and an invalid drop snaps back.
- Keyboard: `Enter`/`Space` selects a focused card, arrow keys move it within the hand.
- State that arrives mid-drag is applied the moment the drag ends.

**Players dialog** (host): a list in seat order, reorderable by dragging the grip or with up/down buttons; the table re-renders live while dragging, and `reorder_players` is sent. Every row but the host's own has **Make host** and **Remove**, each of which asks for confirmation. **Make host** sends `make_host`; the dialog and dealer controls move to the new host. To leave for good, a host hands over first and the new host removes them. **Remove** sends `kick`. The removed player returns to Home; the table, code and everyone else carry on. Removal is not a ban: anyone with the code can join again.

**Chat**: a drawer with daisyUI bubbles (yours on the right), name and local `HH:MM` per message (date added if not today), unread badge, `Enter` to send. Messages are rendered with `textContent`. `chat_history` fills it on connect; `chat` appends.

**Deal animation**: when a new "dealt N cards each" log line arrives, card backs fly from the stack to each seat in deal order (about 80ms apart, capped at 2.5s overall). It is cosmetic, never delays state, and is skipped under `prefers-reduced-motion`.

**Networking**: `{code, player_id, token}` is stored in `localStorage`. The page resumes automatically on load, and after any socket drop with exponential backoff from 1s to 15s and a "Reconnecting..." banner. **Home** keeps the saved session (so Resume works); close code 4401 means you are no longer at that table (session cleared); 4403 means removed. A ping goes out every 25s. Render purely from the latest `state`; escape all player text with `textContent`.

**CSS build**: `scripts/build_css.sh` runs the pinned Tailwind standalone CLI (input `static/tailwind/input.css`, output `static/css/app.css`, minified) with the daisyUI 5 plugin, light and dark themes. Felt, wood and the selected-card glow are plain CSS in `input.css`.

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

## 11. Definition of done for v1 (and v1.1)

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


---

## 13. v1.1 manual browser checklist (owner to verify)

Run `./scripts/build_css.sh` and `poetry run uvicorn app.main:app`, then use 3 windows (use private windows so each has its own `localStorage`) and a phone-sized viewport (about 390px wide) with 2, 4 and 8 players.

1. **Layout**: you are always at the bottom; others run clockwise (left, top, right). Nameplates do not overlap badly at 8 players on 390px. The hand fits without scrolling, including 26 cards with 2 players.
2. **Reconnect**: refresh a window and it returns to the same seat, hand order and host status. Close the tab, reopen, and use **Resume**. Stop and restart the server and confirm "You are no longer at that table" returns to Home. Open the same player in two tabs and confirm `connected` stays green when one closes. Clear storage, then use **Join** with the old name and the **take my seat back** button.
3. **Dealing**: host clicks a seat to highlight it; **Deal N each** hands cards out one at a time from that seat clockwise; nothing moves the highlight automatically. The animation plays and is skipped with reduced motion.
4. **Tricks**: play cards, then **Collect trick** (to yourself), the host's **Collect trick for...**, and dragging the **Trick (N)** handle onto a seat (host: any seat, others: own seat only; an invalid drop snaps back). Won piles show `xN` and nobody sees contents. **Collect all & shuffle** brings the won piles back and shuffles.
5. **Selection**: tap to select and deselect; raised with a primary border and glow; `Enter` plays face up, `Escape` deselects; selection survives sorting and incoming updates.
6. **Drag and drop (mouse and touch)**: reorder within the hand; hand to felt (face up or, with the toggle, face down); hand to the Face down zone; table card to hand (take); stack to hand (draw); arrow keys move a focused card.
7. **Sort**: Suit and Rank buttons, a second click toggles descending, Ace high toggle; the order persists after a refresh.
8. **Players dialog**: drag the grip and use the arrows; all windows update. **Remove** a player (cancel once, then confirm): their window returns to Home with a message, their seat disappears everywhere, and the stack count goes up by their cards. **Make host** another player: your dialog and dealer tray disappear, and they appear for the new host with the crown.
9. **Chat**: messages show on every window with name and local time, your own on the right, unread badge while closed, history on reconnect, rate-limit error after 5 quick messages.
10. **Bids**: set a bid with the stepper and by typing; it appears on that seat in every window; **Collect all & shuffle** clears bids; the badge fits on a phone with 8 players.
11. **Privacy**: no window ever shows another player's hand or face-down cards.
12. **Scoreboard**: open it in every window. The host keeps score until someone named Jess or Jessica joins; the host can pick someone else. As scorekeeper: set bids first, **Add round** (bids are copied in), edit the bid, tick Made and type the round's score (including a negative one); the Total row updates itself in every window, delete a round, clear. Other windows update live and cannot edit. Typing a word as a score shows an error. Check it is usable on a phone with 8 players (the table scrolls sideways).
