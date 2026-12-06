# Family Cards

Web app for family members to play cards together. Up to 8 players per session.

## Stack
- Python, FastAPI, WebSockets
- Poetry for dependencies
- HTML, CSS, vanilla JS, Tailwind CSS, daisyUI 5+
- Docker, deployed to AWS ECS Fargate

## Python style
- Simple functions in a functional style; no classes or OOP patterns of our own
- No Pydantic unless absolutely necessary
- Validate inputs in plain functions; use Cerberus schemas for complex validation
- aiohttp for async HTTP requests, requests for sync

## Constraints
- Game state is in memory; run a single instance
- The server owns game state; never send a player another player's hand
- No frontend frameworks

## Commands
- Install: `poetry install`
- Run: `poetry run uvicorn app.main:app --reload`
- Test: `poetry run pytest`
