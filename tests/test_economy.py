"""Tests for the economy system."""

import pytest
from decimal import Decimal
from src.game.economy import EconomyManager


class TestPriceCalculation:
    """Test economy price calculations."""

    def test_sell_rate(self):
        """Test that sell rate is 50%."""
        manager = EconomyManager()
        assert manager.SELL_RATE == Decimal("0.5")

    def test_item_value_full_condition(self):
        """Test item value at full condition."""

        class MockItemDef:
            base_price = Decimal("10.00")

        manager = EconomyManager()
        value = manager.get_item_value(MockItemDef(), condition=100)
        # 10.00 * 0.5 * (100 * 0.01) = 10.00 * 0.5 * 1.0 = 5.00
        assert value == Decimal("5.00")

    def test_item_value_half_condition(self):
        """Test item value at half condition."""

        class MockItemDef:
            base_price = Decimal("10.00")

        manager = EconomyManager()
        value = manager.get_item_value(MockItemDef(), condition=50)
        # 10.00 * 0.5 * (50 * 0.01) = 10.00 * 0.5 * 0.5 = 2.50
        assert value == Decimal("2.50")

    def test_item_value_no_base_price(self):
        """Test item with no base price has zero value."""

        class MockItemDef:
            base_price = None

        manager = EconomyManager()
        value = manager.get_item_value(MockItemDef(), condition=100)
        assert value == Decimal("0")


class TestShopItem:
    """Test ShopItem dataclass."""

    def test_shop_item_creation(self):
        """Test creating a shop item."""
        from src.game.economy import ShopItem

        item = ShopItem(
            definition_id=1,
            name="Gold Pan",
            description="A pan for gold",
            category="tool",
            price=Decimal("5.00"),
        )
        assert item.name == "Gold Pan"
        assert item.price == Decimal("5.00")
        assert item.in_stock is True
