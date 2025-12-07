"""Generic helper utilities."""
import uuid


def generate_id(prefix: str = "id") -> str:
    """Generate a deterministic-looking identifier placeholder."""

    return f"{prefix}-{uuid.uuid4().hex[:8]}"
