# Mini Broker Technical Design

## Architecture

- **API layer (FastAPI)**: routes in `minibroker/api/routes` for trade, account, and risk. Shared dependencies in `api/dependencies.py`.
- **Service layer**: business logic in `minibroker/core/services/` (trading, matching, risk, reconciliation).
- **Domain models**: Pydantic schemas in `minibroker/core/models` and SQLAlchemy models in `minibroker/database/models.py`.
- **Data access**: CRUD helpers in `minibroker/database/crud/`.
- **Configuration & utils**: settings in `core/config.py`, logging in `utils/logger.py`.

## Data model highlights

- Accounts, positions, orders, executions, cash flows, risk rules/usage, reconciliation records.
- Constraints enforce positive quantities/prices, unique account/symbol positions, and order price validity.

## Core flows

- **Order submit**: API -> risk checks -> trading service -> match via in-memory engine -> persist order/executions -> update positions/order status.
- **Matching**: Price/time priority, FIFO queues per price level; market orders cross best prices.
- **Risk**: Rule checks for max order qty, per-symbol/total positions, daily trade count; hooks for time/price deviation.
- **Reconciliation**: Builds daily record, sums deposits, calculates simple realized PnL from sells vs. average price, flags balance status.

## Testing

- Service tests: matching, trading, risk, reconciliation using in-memory SQLite.
- API tests: trade/risk/account endpoints via FastAPI TestClient with dependency override.

## Deployment

- Default SQLite; override with `DATABASE_URL` for Postgres.
- Dockerfile + docker-compose for local containerized run.
- Seed script `scripts/seed_demo_data.py` populates demo accounts and risk rules.
