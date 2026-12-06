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
