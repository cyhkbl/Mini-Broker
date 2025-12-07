# Mini Broker

Miniature brokerage simulator built with FastAPI, SQLAlchemy, and Pydantic. Implements order capture, matching, risk checks, account/position tracking, and reconciliation, with API and test coverage.

## Quickstart

```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
pip install -r requirements.txt
uvicorn main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- Default DB: SQLite `./minibroker.db` (override via `DATABASE_URL`)

## Running tests

```bash
pytest
```

Tests use in-memory SQLite via dependency overrides and fixture sessions.

## Docker

```bash
docker-compose up --build
```

Environment variable `DATABASE_URL` may be provided to use Postgres or another database.

## Migrations (Alembic)

```bash
alembic upgrade head
```

Uses `DATABASE_URL` for the target database (falls back to SQLite).

## Configuration

| Env Var        | Description                               | Default                   |
| -------------- | ----------------------------------------- | ------------------------- |
| `DATABASE_URL` | SQLAlchemy database URL                   | `sqlite:///./minibroker.db` |
| `ENVIRONMENT`  | Environment name                          | `development`             |

## Seeding demo data

Optionally seed sample accounts and risk rules:

```bash
python scripts/seed_demo_data.py
```

This creates accounts `buyer-1`, `seller-1` and basic risk rules if they do not exist.
