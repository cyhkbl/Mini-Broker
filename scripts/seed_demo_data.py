"""Seed demo accounts and risk rules."""
from decimal import Decimal

from minibroker.core.config import get_settings
from minibroker.database import crud, models
from minibroker.database.session import SessionLocal, engine


def main() -> None:
    settings = get_settings()
    print(f"Using database: {settings.database_url}")

    models.Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        buyer = crud.get_account_by_code(db, "buyer-1")
        if not buyer:
            buyer = crud.create_account(db, account_id="buyer-1", name="Buyer One")
            crud.update_account_balances(db, account=buyer, available_balance=Decimal("100000"), total_equity=Decimal("100000"))
            print("Created account buyer-1 (balance: 100,000)")

        seller = crud.get_account_by_code(db, "seller-1")
        if not seller:
            seller = crud.create_account(db, account_id="seller-1", name="Seller One")
            for sym in ("AAPL", "MSFT", "GOOG"):
                pos = crud.ensure_position(db, account=seller, symbol=sym)
                crud.update_position(db, position=pos, quantity=Decimal("1000"), available_quantity=Decimal("1000"), average_price=Decimal("100"), market_value=Decimal("100000"))
            print("Created account seller-1 (positions: AAPL/MSFT/GOOG x1000)")

        if not crud.get_risk_rule(db, "max-order-qty"):
            crud.create_risk_rule(db, rule_key="max-order-qty", max_order_quantity=Decimal("1000"))
            print("Created risk rule max-order-qty")

        if not crud.get_risk_rule(db, "pos-per-symbol"):
            crud.create_risk_rule(db, rule_key="pos-per-symbol", max_position_per_symbol=Decimal("5000"))
            print("Created risk rule pos-per-symbol")


if __name__ == "__main__":
    main()
