"""Tests for price limit checking and call auction."""
from decimal import Decimal

import pytest

from minibroker.core.exceptions import BrokerError
from minibroker.core.models.trade import OrderSide
from minibroker.core.services.auction import AuctionOrder, CallAuction
from minibroker.core.services.price_limit import BoardType, PriceLimitService


# --- Price Limit Tests ---

def test_main_board_limits():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"), board_type=BoardType.MAIN)
    limits = svc.get_limits("600000")
    assert limits == (Decimal("9.00"), Decimal("11.00"))


def test_chinext_limits():
    svc = PriceLimitService()
    svc.register("300001", previous_close=Decimal("50.00"), board_type=BoardType.CHINEXT)
    limits = svc.get_limits("300001")
    assert limits == (Decimal("40.00"), Decimal("60.00"))


def test_st_stock_limits():
    svc = PriceLimitService()
    svc.register("ST0001", previous_close=Decimal("5.00"), board_type=BoardType.ST)
    limits = svc.get_limits("ST0001")
    assert limits == (Decimal("4.75"), Decimal("5.25"))


def test_new_listing_no_limits():
    svc = PriceLimitService()
    svc.register("NEW001", previous_close=Decimal("20.00"), is_new_listing=True)
    assert svc.get_limits("NEW001") is None


def test_unregistered_symbol():
    svc = PriceLimitService()
    assert svc.get_limits("UNKNOWN") is None


def test_check_price_passes():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"))
    svc.check_price("600000", Decimal("10.50"))  # Should not raise


def test_check_price_fails_above():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"))
    with pytest.raises(BrokerError):
        svc.check_price("600000", Decimal("11.01"))


def test_check_price_fails_below():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"))
    with pytest.raises(BrokerError):
        svc.check_price("600000", Decimal("8.99"))


def test_check_price_at_limits():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"))
    svc.check_price("600000", Decimal("9.00"))   # At lower limit
    svc.check_price("600000", Decimal("11.00"))   # At upper limit


def test_is_at_limit():
    svc = PriceLimitService()
    svc.register("600000", previous_close=Decimal("10.00"))
    assert svc.is_at_limit("600000", "buy", Decimal("11.00")) is True
    assert svc.is_at_limit("600000", "sell", Decimal("9.00")) is True
    assert svc.is_at_limit("600000", "buy", Decimal("10.50")) is False


# --- Call Auction Tests ---

def test_auction_single_price_match():
    auction = CallAuction("TEST")
    auction.add_order(AuctionOrder("b1", "acc1", "TEST", OrderSide.BUY, Decimal("10.00"), Decimal("100")))
    auction.add_order(AuctionOrder("s1", "acc2", "TEST", OrderSide.SELL, Decimal("10.00"), Decimal("100")))

    price, qty = auction.determine_price()
    assert price == Decimal("10.00")
    assert qty == Decimal("100")


def test_auction_multiple_prices():
    """Best clearing price maximizes matched quantity."""
    auction = CallAuction("TEST")
    # Buy orders at different prices
    auction.add_order(AuctionOrder("b1", "a1", "TEST", OrderSide.BUY, Decimal("10.50"), Decimal("50")))
    auction.add_order(AuctionOrder("b2", "a2", "TEST", OrderSide.BUY, Decimal("10.00"), Decimal("100")))
    # Sell orders
    auction.add_order(AuctionOrder("s1", "a3", "TEST", OrderSide.SELL, Decimal("9.50"), Decimal("80")))
    auction.add_order(AuctionOrder("s2", "a4", "TEST", OrderSide.SELL, Decimal("10.00"), Decimal("60")))

    # At 10.00: buy_qty=50+100=150, sell_qty=80+60=140, matched=140
    # At 10.50: buy_qty=50, sell_qty=80+60=140, matched=50
    # At 9.50: buy_qty=150, sell_qty=80, matched=80
    price, qty = auction.determine_price()
    assert price == Decimal("10.00")
    assert qty == Decimal("140")


def test_auction_no_match():
    """No match when buy < sell."""
    auction = CallAuction("TEST")
    auction.add_order(AuctionOrder("b1", "a1", "TEST", OrderSide.BUY, Decimal("9.00"), Decimal("100")))
    auction.add_order(AuctionOrder("s1", "a2", "TEST", OrderSide.SELL, Decimal("10.00"), Decimal("100")))

    price, qty = auction.determine_price()
    assert price is None
    assert qty == Decimal("0")


def test_auction_execute():
    auction = CallAuction("TEST")
    auction.add_order(AuctionOrder("b1", "a1", "TEST", OrderSide.BUY, Decimal("10.00"), Decimal("100")))
    auction.add_order(AuctionOrder("s1", "a2", "TEST", OrderSide.SELL, Decimal("10.00"), Decimal("100")))

    result = auction.execute()
    assert result.opening_price == Decimal("10.00")
    assert result.matched_quantity == Decimal("100")
    assert len(result.executions) == 1
    assert result.executions[0]["buy_order_id"] == "b1"
    assert result.executions[0]["sell_order_id"] == "s1"


def test_auction_partial_fill():
    auction = CallAuction("TEST")
    auction.add_order(AuctionOrder("b1", "a1", "TEST", OrderSide.BUY, Decimal("10.00"), Decimal("200")))
    auction.add_order(AuctionOrder("s1", "a2", "TEST", OrderSide.SELL, Decimal("10.00"), Decimal("100")))

    result = auction.execute()
    assert result.matched_quantity == Decimal("100")
    assert result.unmatched_buy == Decimal("100")
    assert result.unmatched_sell == Decimal("0")


def test_auction_clear():
    auction = CallAuction("TEST")
    auction.add_order(AuctionOrder("b1", "a1", "TEST", OrderSide.BUY, Decimal("10.00"), Decimal("100")))
    assert auction.order_count == 1
    auction.clear()
    assert auction.order_count == 0


def test_auction_empty_pool():
    auction = CallAuction("TEST")
    price, qty = auction.determine_price()
    assert price is None
    assert qty == Decimal("0")
