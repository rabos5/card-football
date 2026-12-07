# Family Card Table

A web app for family members to play cards together virtually (up to 8 players).
See `docs/PLAN.md` for the build plan and `CLAUDE.md` for project conventions.

## Run

```sh
poetry install
poetry run uvicorn app.main:app --reload
```

Then open <http://localhost:8000> (health check: `/healthz`).

## Test and lint

```sh
poetry run pytest
poetry run ruff check .
poetry run ruff format --check .
```

## Frontend CSS

The UI uses Tailwind CSS and daisyUI, built with the Tailwind standalone CLI
(no Node needed). Build before running the app locally:

```sh
./scripts/build_css.sh   # downloads pinned tools on first run; writes static/css/app.css
```

## Docker

```sh
# Pick the CPU the Fargate task will use (linux/arm64 for Graviton, else linux/amd64)
docker build --platform linux/arm64 -t family-cards .
docker run --rm -p 8000:8000 family-cards
```

Then open <http://localhost:8000>. The app keeps all game state in memory, so
run exactly one container; restarting it ends every game in progress.

## How it works

- Server-authoritative: the server shuffles, deals and holds every hand. Each
  player only ever receives their own hand and their own face-down cards.
- Open rules: the app moves cards and keeps a log; the family decides the game.
- Dealing is dealer-style (one card at a time, clockwise from the highlighted seat), tricks go to the winner's pile, hands can be dragged, sorted and reordered, and there is a chat drawer.
- Reconnecting resumes the same seat; if browser storage is cleared, join with the same name and use the "take my seat back" button (works only while that player is disconnected).
- Tests start a real uvicorn server (`tests/conftest.py`) and use `requests`
  and `aiohttp` as clients.
