"""Inventory system for Lost Dutchman Mine MUD.

Manages character inventory, items, and equipment.
"""

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional, List, Tuple, Dict

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    Character,
    ItemDefinition,
    CharacterInventory,
    RoomItem,
)

logger = logging.getLogger(__name__)


class ItemCategory(Enum):
    """Item categories."""
    FOOD = "food"
    DRINK = "drink"
    TOOL = "tool"
    WEAPON = "weapon"
    AMMO = "ammo"
    ORE = "ore"
    CONTAINER = "container"
    MAP = "map"
    MISC = "misc"


@dataclass
class Item:
    """Represents an item instance."""
    id: int
    definition_id: int
    name: str
    description: str
    category: ItemCategory
    weight: Decimal
    base_price: Optional[Decimal]
    quantity: int = 1
    condition: int = 100
    is_equipped: bool = False

    # Optional properties
    durability: Optional[int] = None
    damage: Optional[int] = None
    hunger_restore: Optional[int] = None
    thirst_restore: Optional[int] = None
    is_stackable: bool = False

    # Canteens only: drinks held (None = full) and whether the water is tainted
    water: Optional[int] = None
    water_tainted: bool = False

    @property
    def total_weight(self) -> Decimal:
        """Get total weight including quantity."""
        return self.weight * self.quantity

    @property
    def display_name(self) -> str:
        """Get display name with quantity if > 1."""
        if self.quantity > 1:
            return f"{self.name} (x{self.quantity})"
        return self.name

    @property
    def condition_desc(self) -> str:
        """Get condition description."""
        if self.condition >= 90:
            return "pristine"
        elif self.condition >= 70:
            return "good"
        elif self.condition >= 50:
            return "fair"
        elif self.condition >= 30:
            return "worn"
        elif self.condition >= 10:
            return "damaged"
        else:
            return "broken"


@dataclass
class Inventory:
    """Represents a character's inventory."""
    character_id: int
    items: List[Item] = field(default_factory=list)
    max_weight: Decimal = Decimal("50.0")  # Base carry capacity
    max_slots: int = 20  # Maximum item stacks

    @property
    def current_weight(self) -> Decimal:
        """Get total weight of all items."""
        return sum(item.total_weight for item in self.items)

    @property
    def available_weight(self) -> Decimal:
        """Get remaining weight capacity."""
        return self.max_weight - self.current_weight

    @property
    def slots_used(self) -> int:
        """Get number of inventory slots used."""
        return len(self.items)

    @property
    def slots_available(self) -> int:
        """Get remaining slots."""
        return self.max_slots - self.slots_used

    def can_add(self, item: Item) -> Tuple[bool, str]:
        """Check if an item can be added to inventory.

        Args:
            item: Item to check

        Returns:
            Tuple of (can_add, reason if cannot)
        """
        # Check weight
        if item.total_weight > self.available_weight:
            return False, "That would be too heavy to carry."

        # Check slots (stackable items might fit in existing stack)
        if item.is_stackable:
            for inv_item in self.items:
                if inv_item.definition_id == item.definition_id:
                    return True, ""

        # Non-stackable items take a slot each
        slots_needed = 1 if item.is_stackable else item.quantity
        if slots_needed > self.slots_available:
            return False, "Your inventory is full."

        return True, ""

    def get_item_by_name(self, name: str) -> Optional[Item]:
        """Find an item by name (case-insensitive partial match).

        Args:
            name: Item name to search for

        Returns:
            Item or None
        """
        name_lower = name.lower()

        # Try exact match first
        for item in self.items:
            if item.name.lower() == name_lower:
                return item

        # Try partial match
        for item in self.items:
            if name_lower in item.name.lower():
                return item

        return None

    def get_equipped_item(self, category: ItemCategory) -> Optional[Item]:
        """Get the equipped item of a category.

        Args:
            category: Item category

        Returns:
            Equipped item or None
        """
        for item in self.items:
            if item.is_equipped and item.category == category:
                return item
        return None


class InventoryManager:
    """Manages inventory operations."""

    async def load_inventory(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> Inventory:
        """Load a character's inventory from database.

        Args:
            session: Database session
            character_id: Character ID

        Returns:
            Inventory object
        """
        result = await session.execute(
            select(CharacterInventory, ItemDefinition)
            .join(ItemDefinition)
            .where(CharacterInventory.character_id == character_id)
        )
        rows = result.all()

        items = []
        for inv_item, item_def in rows:
            items.append(Item(
                id=inv_item.id,
                definition_id=item_def.id,
                name=item_def.name,
                description=item_def.description or "",
                category=ItemCategory(item_def.category),
                weight=item_def.weight or Decimal("1.0"),
                base_price=item_def.base_price,
                quantity=inv_item.quantity,
                condition=inv_item.condition,
                is_equipped=inv_item.is_equipped,
                durability=item_def.durability,
                damage=item_def.damage,
                hunger_restore=item_def.hunger_restore,
                thirst_restore=item_def.thirst_restore,
                is_stackable=item_def.is_stackable,
                water=inv_item.water,
                water_tainted=bool(inv_item.water_tainted),
            ))

        return Inventory(character_id=character_id, items=items)

    async def add_item(
        self,
        session: AsyncSession,
        character_id: int,
        item_def_id: int,
        quantity: int = 1,
        condition: int = 100,
        water: Optional[int] = None,
        water_tainted: bool = False,
    ) -> Tuple[bool, str]:
        """Add an item to character's inventory.

        Args:
            session: Database session
            character_id: Character ID
            item_def_id: Item definition ID
            quantity: Number of items
            condition: Item condition (0-100)
            water: Canteens only: drinks held (None = full)
            water_tainted: Canteens only: whether the water is tainted

        Returns:
            Tuple of (success, message)
        """
        # Get item definition
        result = await session.execute(
            select(ItemDefinition).where(ItemDefinition.id == item_def_id)
        )
        item_def = result.scalar_one_or_none()

        if not item_def:
            return False, "Item not found."

        # Load current inventory to check capacity
        inventory = await self.load_inventory(session, character_id)

        # Create temp item to check capacity
        temp_item = Item(
            id=0,
            definition_id=item_def.id,
            name=item_def.name,
            description=item_def.description or "",
            category=ItemCategory(item_def.category),
            weight=item_def.weight or Decimal("1.0"),
            base_price=item_def.base_price,
            quantity=quantity,
            condition=condition,
            is_stackable=item_def.is_stackable,
        )

        can_add, reason = inventory.can_add(temp_item)
        if not can_add:
            return False, reason

        # Check if stackable item already exists
        if item_def.is_stackable:
            existing = await session.execute(
                select(CharacterInventory).where(
                    CharacterInventory.character_id == character_id,
                    CharacterInventory.item_definition_id == item_def_id,
                ).order_by(CharacterInventory.id)
            )
            existing_item = existing.scalars().first()

            if existing_item:
                existing_item.quantity += quantity
                await session.flush()
                return True, f"Added {quantity}x {item_def.name} to your inventory."

        # Add one stack, or one entry per item when they don't stack: each
        # tool wears and each canteen holds water on its own
        stacks = [quantity] if item_def.is_stackable else [1] * quantity
        for stack_quantity in stacks:
            session.add(CharacterInventory(
                character_id=character_id,
                item_definition_id=item_def_id,
                quantity=stack_quantity,
                condition=condition,
                is_equipped=False,
                water=water,
                water_tainted=water_tainted,
            ))
        await session.flush()

        return True, f"You pick up {item_def.name}."

    async def remove_item(
        self,
        session: AsyncSession,
        inventory_id: int,
        quantity: int = 1,
    ) -> Tuple[bool, str, Optional[ItemDefinition]]:
        """Remove an item from inventory.

        Args:
            session: Database session
            inventory_id: Inventory entry ID
            quantity: Number to remove

        Returns:
            Tuple of (success, message, item definition)
        """
        result = await session.execute(
            select(CharacterInventory, ItemDefinition)
            .join(ItemDefinition)
            .where(CharacterInventory.id == inventory_id)
        )
        row = result.one_or_none()

        if not row:
            return False, "Item not found.", None

        inv_item, item_def = row

        if quantity >= inv_item.quantity:
            # Remove entire stack
            await session.delete(inv_item)
            await session.flush()
            return True, f"You drop {item_def.name}.", item_def
        else:
            # Reduce quantity
            inv_item.quantity -= quantity
            await session.flush()
            return True, f"You drop {quantity}x {item_def.name}.", item_def

    async def equip_item(
        self,
        session: AsyncSession,
        inventory_id: int,
    ) -> Tuple[bool, str]:
        """Equip an item.

        Args:
            session: Database session
            inventory_id: Inventory entry ID

        Returns:
            Tuple of (success, message)
        """
        result = await session.execute(
            select(CharacterInventory, ItemDefinition)
            .join(ItemDefinition)
            .where(CharacterInventory.id == inventory_id)
        )
        row = result.one_or_none()

        if not row:
            return False, "Item not found."

        inv_item, item_def = row

        # Check if item is equippable
        if item_def.category not in ("tool", "weapon"):
            return False, "You can't equip that."

        # Unequip any existing item of same category
        await session.execute(
            select(CharacterInventory)
            .join(ItemDefinition)
            .where(
                CharacterInventory.character_id == inv_item.character_id,
                CharacterInventory.is_equipped == True,
                ItemDefinition.category == item_def.category,
            )
        )
        existing = await session.execute(
            select(CharacterInventory)
            .join(ItemDefinition)
            .where(
                CharacterInventory.character_id == inv_item.character_id,
                CharacterInventory.is_equipped == True,
                ItemDefinition.category == item_def.category,
            )
        )
        for existing_item in existing.scalars():
            existing_item.is_equipped = False

        # Equip the new item
        inv_item.is_equipped = True
        await session.flush()

        return True, f"You equip {item_def.name}."

    async def unequip_item(
        self,
        session: AsyncSession,
        inventory_id: int,
    ) -> Tuple[bool, str]:
        """Unequip an item.

        Args:
            session: Database session
            inventory_id: Inventory entry ID

        Returns:
            Tuple of (success, message)
        """
        result = await session.execute(
            select(CharacterInventory, ItemDefinition)
            .join(ItemDefinition)
            .where(CharacterInventory.id == inventory_id)
        )
        row = result.one_or_none()

        if not row:
            return False, "Item not found."

        inv_item, item_def = row

        if not inv_item.is_equipped:
            return False, "That item is not equipped."

        inv_item.is_equipped = False
        await session.flush()

        return True, f"You unequip {item_def.name}."

    async def get_room_items(
        self,
        session: AsyncSession,
        room_id: int,
    ) -> List[Item]:
        """Get items on the ground in a room.

        Args:
            session: Database session
            room_id: Room ID

        Returns:
            List of items
        """
        result = await session.execute(
            select(RoomItem, ItemDefinition)
            .join(ItemDefinition)
            .where(RoomItem.room_id == room_id)
        )
        rows = result.all()

        items = []
        for room_item, item_def in rows:
            items.append(Item(
                id=room_item.id,
                definition_id=item_def.id,
                name=item_def.name,
                description=item_def.description or "",
                category=ItemCategory(item_def.category),
                weight=item_def.weight or Decimal("1.0"),
                base_price=item_def.base_price,
                quantity=room_item.quantity,
                condition=room_item.condition,
                is_stackable=item_def.is_stackable,
                water=room_item.water,
                water_tainted=bool(room_item.water_tainted),
            ))

        return items

    async def drop_item_to_room(
        self,
        session: AsyncSession,
        room_id: int,
        item_def_id: int,
        quantity: int = 1,
        condition: int = 100,
        water: Optional[int] = None,
        water_tainted: bool = False,
    ) -> None:
        """Drop an item onto the ground in a room.

        Args:
            session: Database session
            room_id: Room ID
            item_def_id: Item definition ID
            quantity: Number of items
            condition: Item condition
            water: Canteens only: drinks held (None = full)
            water_tainted: Canteens only: whether the water is tainted
        """
        room_item = RoomItem(
            room_id=room_id,
            item_definition_id=item_def_id,
            quantity=quantity,
            condition=condition,
            water=water,
            water_tainted=water_tainted,
        )
        session.add(room_item)
        await session.flush()

    async def pickup_room_item(
        self,
        session: AsyncSession,
        room_item_id: int,
        character_id: int,
        quantity: Optional[int] = None,
    ) -> Tuple[bool, str]:
        """Pick up an item from the ground.

        Args:
            session: Database session
            room_item_id: Room item ID
            character_id: Character picking up
            quantity: Number to pick up (None = all)

        Returns:
            Tuple of (success, message)
        """
        result = await session.execute(
            select(RoomItem, ItemDefinition)
            .join(ItemDefinition)
            .where(RoomItem.id == room_item_id)
        )
        row = result.one_or_none()

        if not row:
            return False, "Item not found."

        room_item, item_def = row

        pickup_qty = quantity or room_item.quantity

        # Try to add to inventory
        success, message = await self.add_item(
            session,
            character_id,
            item_def.id,
            pickup_qty,
            room_item.condition,
            water=room_item.water,
            water_tainted=bool(room_item.water_tainted),
        )

        if success:
            # Remove from ground
            if pickup_qty >= room_item.quantity:
                await session.delete(room_item)
            else:
                room_item.quantity -= pickup_qty
            await session.flush()

        return success, message

    async def get_item_definition(
        self,
        session: AsyncSession,
        name: str,
    ) -> Optional[ItemDefinition]:
        """Get item definition by name.

        Args:
            session: Database session
            name: Item name (partial match)

        Returns:
            ItemDefinition or None
        """
        # Try exact match first
        result = await session.execute(
            select(ItemDefinition).where(ItemDefinition.name.ilike(name))
        )
        item_def = result.scalar_one_or_none()

        if item_def:
            return item_def

        # Try partial match
        result = await session.execute(
            select(ItemDefinition).where(ItemDefinition.name.ilike(f"%{name}%"))
        )
        return result.scalar_one_or_none()


# Global instance
_inventory_manager: Optional[InventoryManager] = None


def get_inventory_manager() -> InventoryManager:
    """Get the global inventory manager instance."""
    global _inventory_manager
    if _inventory_manager is None:
        _inventory_manager = InventoryManager()
    return _inventory_manager
