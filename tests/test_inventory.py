"""Tests for the inventory system."""

import pytest
from decimal import Decimal
from src.game.inventory import Item, Inventory, ItemCategory


class TestItem:
    """Test Item class."""

    def test_item_creation(self):
        """Test creating an item."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="A leather canteen",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=Decimal("3.00"),
            quantity=1,
            condition=100,
        )
        assert item.name == "Canteen"
        assert item.category == ItemCategory.CONTAINER
        assert item.weight == Decimal("1.0")

    def test_total_weight_single(self):
        """Test total weight for single item."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.5"),
            base_price=None,
            quantity=1,
        )
        assert item.total_weight == Decimal("1.5")

    def test_total_weight_stacked(self):
        """Test total weight for stacked items."""
        item = Item(
            id=1,
            definition_id=30,
            name="Beef Jerky",
            description="",
            category=ItemCategory.FOOD,
            weight=Decimal("0.3"),
            base_price=Decimal("1.00"),
            quantity=5,
            is_stackable=True,
        )
        assert item.total_weight == Decimal("1.5")

    def test_display_name_single(self):
        """Test display name for single item."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=None,
            quantity=1,
        )
        assert item.display_name == "Canteen"

    def test_display_name_stacked(self):
        """Test display name for stacked items."""
        item = Item(
            id=1,
            definition_id=30,
            name="Beef Jerky",
            description="",
            category=ItemCategory.FOOD,
            weight=Decimal("0.3"),
            base_price=None,
            quantity=5,
        )
        assert item.display_name == "Beef Jerky (x5)"

    def test_condition_pristine(self):
        """Test pristine condition description."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=None,
            condition=95,
        )
        assert item.condition_desc == "pristine"

    def test_condition_good(self):
        """Test good condition description."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=None,
            condition=75,
        )
        assert item.condition_desc == "good"

    def test_condition_worn(self):
        """Test worn condition description."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=None,
            condition=35,
        )
        assert item.condition_desc == "worn"

    def test_condition_broken(self):
        """Test broken condition description."""
        item = Item(
            id=1,
            definition_id=10,
            name="Canteen",
            description="",
            category=ItemCategory.CONTAINER,
            weight=Decimal("1.0"),
            base_price=None,
            condition=5,
        )
        assert item.condition_desc == "broken"


class TestInventory:
    """Test Inventory class."""

    def test_empty_inventory(self):
        """Test empty inventory properties."""
        inv = Inventory(character_id=1)
        assert inv.current_weight == Decimal("0")
        assert inv.available_weight == Decimal("50.0")
        assert inv.slots_used == 0
        assert inv.slots_available == 20

    def test_current_weight_calculation(self):
        """Test inventory weight calculation."""
        inv = Inventory(character_id=1)
        inv.items = [
            Item(id=1, definition_id=10, name="Canteen", description="",
                 category=ItemCategory.CONTAINER, weight=Decimal("1.0"), base_price=None, quantity=1),
            Item(id=2, definition_id=2, name="Pickaxe", description="",
                 category=ItemCategory.TOOL, weight=Decimal("8.0"), base_price=None, quantity=1),
        ]
        assert inv.current_weight == Decimal("9.0")
        assert inv.available_weight == Decimal("41.0")

    def test_can_add_within_capacity(self):
        """Test can add item when within capacity."""
        inv = Inventory(character_id=1)
        item = Item(id=1, definition_id=10, name="Canteen", description="",
                   category=ItemCategory.CONTAINER, weight=Decimal("1.0"), base_price=None)
        can_add, reason = inv.can_add(item)
        assert can_add is True
        assert reason == ""

    def test_cannot_add_too_heavy(self):
        """Test cannot add item when too heavy."""
        inv = Inventory(character_id=1, max_weight=Decimal("10.0"))
        item = Item(id=1, definition_id=2, name="Heavy Item", description="",
                   category=ItemCategory.TOOL, weight=Decimal("15.0"), base_price=None)
        can_add, reason = inv.can_add(item)
        assert can_add is False
        assert "heavy" in reason.lower()

    def test_cannot_add_inventory_full(self):
        """Test cannot add item when inventory is full."""
        inv = Inventory(character_id=1, max_slots=2)
        inv.items = [
            Item(id=1, definition_id=10, name="Item 1", description="",
                 category=ItemCategory.MISC, weight=Decimal("0.1"), base_price=None),
            Item(id=2, definition_id=11, name="Item 2", description="",
                 category=ItemCategory.MISC, weight=Decimal("0.1"), base_price=None),
        ]
        item = Item(id=3, definition_id=12, name="Item 3", description="",
                   category=ItemCategory.MISC, weight=Decimal("0.1"), base_price=None)
        can_add, reason = inv.can_add(item)
        assert can_add is False
        assert "full" in reason.lower()

    def test_can_add_stackable_to_full_inventory(self):
        """Test can add stackable item to existing stack even when full."""
        inv = Inventory(character_id=1, max_slots=1)
        inv.items = [
            Item(id=1, definition_id=30, name="Beef Jerky", description="",
                 category=ItemCategory.FOOD, weight=Decimal("0.3"), base_price=None,
                 quantity=3, is_stackable=True),
        ]
        item = Item(id=0, definition_id=30, name="Beef Jerky", description="",
                   category=ItemCategory.FOOD, weight=Decimal("0.3"), base_price=None,
                   quantity=2, is_stackable=True)
        can_add, reason = inv.can_add(item)
        assert can_add is True

    def test_get_item_by_name_exact(self):
        """Test finding item by exact name."""
        inv = Inventory(character_id=1)
        inv.items = [
            Item(id=1, definition_id=10, name="Canteen", description="",
                 category=ItemCategory.CONTAINER, weight=Decimal("1.0"), base_price=None),
            Item(id=2, definition_id=2, name="Pickaxe", description="",
                 category=ItemCategory.TOOL, weight=Decimal("8.0"), base_price=None),
        ]
        item = inv.get_item_by_name("canteen")
        assert item is not None
        assert item.name == "Canteen"

    def test_get_item_by_name_partial(self):
        """Test finding item by partial name."""
        inv = Inventory(character_id=1)
        inv.items = [
            Item(id=1, definition_id=30, name="Beef Jerky", description="",
                 category=ItemCategory.FOOD, weight=Decimal("0.3"), base_price=None),
        ]
        item = inv.get_item_by_name("jerky")
        assert item is not None
        assert item.name == "Beef Jerky"

    def test_get_item_by_name_not_found(self):
        """Test finding non-existent item."""
        inv = Inventory(character_id=1)
        item = inv.get_item_by_name("sword")
        assert item is None

    def test_get_equipped_item(self):
        """Test getting equipped item by category."""
        inv = Inventory(character_id=1)
        inv.items = [
            Item(id=1, definition_id=21, name="Hunting Knife", description="",
                 category=ItemCategory.WEAPON, weight=Decimal("1.0"), base_price=None,
                 is_equipped=True),
            Item(id=2, definition_id=2, name="Pickaxe", description="",
                 category=ItemCategory.TOOL, weight=Decimal("8.0"), base_price=None,
                 is_equipped=False),
        ]
        weapon = inv.get_equipped_item(ItemCategory.WEAPON)
        assert weapon is not None
        assert weapon.name == "Hunting Knife"

        tool = inv.get_equipped_item(ItemCategory.TOOL)
        assert tool is None  # Not equipped
