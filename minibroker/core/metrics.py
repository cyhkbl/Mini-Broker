"""Prometheus metrics for the mini broker."""
from prometheus_client import Counter, Histogram

# Order metrics
ORDERS_SUBMITTED = Counter(
    "broker_orders_submitted_total",
    "Total orders submitted",
    ["side", "order_type"],
)

ORDERS_FILLED = Counter(
    "broker_orders_filled_total",
    "Total orders fully filled",
    ["side"],
)

ORDERS_CANCELLED = Counter(
    "broker_orders_cancelled_total",
    "Total orders cancelled",
    ["side"],
)

# Execution metrics
EXECUTIONS = Counter(
    "broker_executions_total",
    "Total executions",
    ["side"],
)

EXECUTION_QUANTITY = Counter(
    "broker_execution_quantity_total",
    "Total quantity executed",
    ["side"],
)

# Fee metrics
FEES_COLLECTED = Counter(
    "broker_fees_collected_total",
    "Total fees collected",
    ["fee_type"],  # commission, stamp_tax, transfer_fee
)

# Latency metrics
ORDER_LATENCY = Histogram(
    "broker_order_latency_seconds",
    "Order processing latency in seconds",
    ["side"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
)

# Matching engine metrics
BOOK_DEPTH = Histogram(
    "broker_book_depth",
    "Order book depth at time of match",
    ["side"],
    buckets=[1, 2, 5, 10, 20, 50, 100],
)
