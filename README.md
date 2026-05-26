# Mini Broker

A production-style miniature brokerage simulation built with FastAPI, SQLAlchemy, and Pydantic V2. Implements a complete order lifecycle: capture, risk checks, matching, fee calculation, settlement, and reconciliation.

## Architecture

```mermaid
graph TB
    Client[Client] -->|REST API| FastAPI[FastAPI Server]
    FastAPI --> Auth[JWT Auth]
    FastAPI --> RateLimit[Rate Limiter]
    FastAPI --> TradeAPI[Trade API]
    FastAPI --> AccountAPI[Account API]
    FastAPI --> RiskAPI[Risk API]
    FastAPI --> OpsAPI[Health/Metrics]

    TradeAPI --> RiskService[Risk Service]
    TradeAPI --> TradingService[Trading Service]
    TradingService --> FeeService[Fee Service]
    TradingService --> MatchingEngine[Matching Engine]
    TradingService --> DB[(Database)]

    MatchingEngine --> OrderBook[Order Book]
    OrderBook --> Bids[Bids - SortedList]
    OrderBook --> Asks[Asks - SortedList]

    RiskService --> RiskRules[(Risk Rules)]
    subgraph Observability
        Structlog[Structured Logging]
        Prometheus[Prometheus Metrics]
        TraceID[Trace ID Middleware]
    end
```

## Key Features

### Trading Engine
- **FIFO Price-Time Priority Matching** with O(log n) price level insertion via `sortedcontainers`
- **Order Types**: Limit, Market
- **Time in Force**: Day, GTC, IOC (Immediate or Cancel), FOK (Fill or Kill)
- **Thread-safe** with `threading.Lock` (single-process constraint documented)
- **OrderBookStore ABC** for future Redis-backed horizontal scaling

### Fee Model (A-Share Market Rules)
- **Commission**: 0.025% (min 5 CNY), both sides
- **Stamp Tax**: 0.05%, sell-side only
- **Transfer Fee**: 0.001%, both sides

### Risk Management
- Per-symbol position limits
- Total position limits
- Daily trade count limits
- Price deviation checks
- Trading window enforcement

### Settlement Flow
```
Freeze → Match → Settle → Release
   │         │        │        │
   │         │        │        └─ Release unfilled frozen amount
   │         │        └─ Deduct fees, update positions
   │         └─ FIFO matching engine
   └─ Freeze balance (buy) or position (sell)
```

### Operational Endpoints
- `GET /healthz` - Liveness probe
- `GET /readyz` - Readiness probe
- `GET /metrics` - Prometheus metrics
- `POST /auth/token` - JWT token generation

## Tech Stack

| Component | Technology |
|-----------|------------|
| Framework | FastAPI + Uvicorn |
| ORM | SQLAlchemy 2.0 |
| Validation | Pydantic V2 |
| Matching | Custom FIFO engine with SortedList |
| Auth | JWT (python-jose) |
| Rate Limiting | slowapi |
| Logging | structlog (JSON/console) |
| Metrics | prometheus-client |
| Testing | pytest + Hypothesis + pytest-benchmark |
| Linting | ruff |
| CI | GitHub Actions |

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
pip install -r requirements.txt
uvicorn main:app --reload
```

- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/healthz
- Metrics: http://127.0.0.1:8000/metrics

## Running Tests

```bash
# All tests
pytest minibroker/tests/ -v

# With benchmarks
pytest minibroker/tests/ -v --benchmark-enable

# Property tests only
pytest minibroker/tests/test_services/test_properties.py -v
```

## Docker

```bash
docker build -t mini-broker .
docker run -p 8000:8000 mini-broker
```

**Important**: The matching engine is an in-memory singleton. Use `--workers 1` (already set in Dockerfile).

## Configuration

| Env Var | Description | Default |
|---------|-------------|---------|
| `DATABASE_URL` | SQLAlchemy database URL | `sqlite:///./minibroker.db` |
| `ENVIRONMENT` | Environment name | `development` |
| `SECRET_KEY` | JWT signing key | `dev-secret-change-in-production` |

## API Examples

### Submit an Order

```bash
# Get auth token
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username": "trader", "password": "trader123"}'

# Submit order
curl -X POST http://localhost:8000/api/v1/trade/order \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <token>" \
  -d '{
    "account_id": "buyer-1",
    "symbol": "AAPL",
    "side": "buy",
    "order_type": "limit",
    "quantity": "100",
    "price": "150.00",
    "time_in_force": "day",
    "cl_ord_id": "my-order-001"
  }'
```

### IOC Order

```json
{
  "account_id": "buyer-1",
  "symbol": "AAPL",
  "side": "buy",
  "order_type": "limit",
  "quantity": "100",
  "price": "150.00",
  "time_in_force": "ioc"
}
```

## Performance

Benchmarked on Linux (WSL2):

| Operation | Latency | Throughput |
|-----------|---------|------------|
| Submit + Match | ~8μs | 114K OPS |
| 1000 resting orders | ~4.3ms | - |
| Match against deep book (100 levels) | ~600μs | - |

## Migrations

```bash
alembic upgrade head
```

## Seeding Demo Data

```bash
python scripts/seed_demo_data.py
```

Creates `buyer-1` (100K balance), `seller-1` (1000 shares each in AAPL/MSFT/GOOG), and risk rules.
