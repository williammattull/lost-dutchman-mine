"""Economy system for Lost Dutchman Mine MUD.

Handles buying, selling, and shop management.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, List, Tuple, Dict
import json

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    Character,
    ItemDefinition,
    CharacterInventory,
    NpcDefinition,
    RoomNpc,
)
from src.game.inventory import get_inventory_manager, Item, ItemCategory

logger = logging.getLogger(__name__)


@dataclass
class ShopItem:
    """Item available for purchase in a shop."""
    definition_id: int
    name: str
    description: str
    category: str
    price: Decimal
    in_stock: bool = True


@dataclass
class Shop:
    """Represents a shop/vendor."""
    npc_id: int
    npc_name: str
    buys_categories: List[str]
    sells_items: List[ShopItem]
    buy_rate: Decimal = Decimal("0.5")  # Pay 50% of base price when buying from player


def _check_amount(amount: Decimal, available: Decimal) -> Optional[str]:
    """Why a bank amount is unusable: 'positive', 'funds' or 'cents', or None."""
    if not amount.is_finite() or amount <= 0:
        return "positive"
    if amount > available:
        return "funds"
    # Smaller fractions would be rounded in both balances, creating money
    if amount != amount.quantize(Decimal("0.01")):
        return "cents"
    return None


class EconomyManager:
    """Manages economic transactions."""

    # Price modifiers
    SELL_RATE = Decimal("0.5")  # Players sell at 50% of base price
    CONDITION_PRICE_MODIFIER = Decimal("0.01")  # 1% price per condition point

    async def get_shop(
        self,
        session: AsyncSession,
        room_id: int,
    ) -> Optional[Shop]:
        """Get shop in a room if one exists.

        Args:
            session: Database session
            room_id: Room ID

        Returns:
            Shop or None
        """
        # Find shopkeeper NPC in room
        result = await session.execute(
            select(RoomNpc, NpcDefinition)
            .join(NpcDefinition)
            .where(
                RoomNpc.room_id == room_id,
                NpcDefinition.npc_type == "shopkeeper",
            )
            .order_by(RoomNpc.id)
        )
        # Older databases may hold the same shopkeeper twice
        row = result.first()

        if not row:
            return None

        room_npc, npc_def = row

        # Parse categories this shop buys
        buys_categories = []
        if npc_def.buys_categories:
            try:
                buys_categories = json.loads(npc_def.buys_categories)
            except json.JSONDecodeError:
                pass

        # Parse items this shop sells
        sells_items = []
        if npc_def.sells_items:
            try:
                item_ids = json.loads(npc_def.sells_items)
                for item_id in item_ids:
                    item_result = await session.execute(
                        select(ItemDefinition).where(ItemDefinition.id == item_id)
                    )
                    item_def = item_result.scalar_one_or_none()
                    if item_def and item_def.base_price:
                        sells_items.append(ShopItem(
                            definition_id=item_def.id,
                            name=item_def.name,
                            description=item_def.description or "",
                            category=item_def.category,
                            price=item_def.base_price,
                        ))
            except json.JSONDecodeError:
                pass

        return Shop(
            npc_id=npc_def.id,
            npc_name=npc_def.name,
            buys_categories=buys_categories,
            sells_items=sells_items,
        )

    async def buy_item(
        self,
        session: AsyncSession,
        character: Character,
        item_def_id: int,
        quantity: int = 1,
    ) -> Tuple[bool, str]:
        """Buy an item from a shop.

        Args:
            session: Database session
            character: Buying character
            item_def_id: Item definition ID
            quantity: Number to buy

        Returns:
            Tuple of (success, message)
        """
        if quantity < 1:
            return False, "You have to buy at least one."

        # Get item definition
        result = await session.execute(
            select(ItemDefinition).where(ItemDefinition.id == item_def_id)
        )
        item_def = result.scalar_one_or_none()

        if not item_def:
            return False, "That item is not available."

        if not item_def.base_price:
            return False, "That item is not for sale."

        # Calculate total cost
        total_cost = item_def.base_price * quantity

        # Check if player has enough money
        if character.money < total_cost:
            return False, f"You don't have enough money. You need ${total_cost:.2f}."

        # Add item to inventory
        inv_manager = get_inventory_manager()
        success, msg = await inv_manager.add_item(
            session,
            character.id,
            item_def_id,
            quantity,
            condition=100,
        )

        if not success:
            return False, msg

        # Deduct money
        character.money -= total_cost
        await session.flush()

        what = item_def.name if quantity == 1 else f"{quantity}x {item_def.name}"
        return True, f"You buy {what} for ${total_cost:.2f}."

    async def sell_item(
        self,
        session: AsyncSession,
        character: Character,
        inventory_id: int,
        quantity: int = 1,
        shop: Optional[Shop] = None,
    ) -> Tuple[bool, str]:
        """Sell an item to a shop.

        Args:
            session: Database session
            character: Selling character
            inventory_id: Inventory entry ID
            quantity: Number to sell
            shop: Shop to sell to (for category validation)

        Returns:
            Tuple of (success, message)
        """
        if quantity < 1:
            return False, "You have to sell at least one."

        # Get inventory item
        result = await session.execute(
            select(CharacterInventory, ItemDefinition)
            .join(ItemDefinition)
            .where(CharacterInventory.id == inventory_id)
        )
        row = result.one_or_none()

        if not row:
            return False, "You don't have that item."

        inv_item, item_def = row

        if quantity > inv_item.quantity:
            return False, f"You only have {inv_item.quantity} {item_def.name}."

        # Check if shop buys this category
        if shop and item_def.category not in shop.buys_categories:
            return False, f"This shop doesn't buy {item_def.category} items."

        if not item_def.base_price:
            return False, "That item has no value."

        # Calculate sell price based on condition
        condition_modifier = Decimal(inv_item.condition) * self.CONDITION_PRICE_MODIFIER
        sell_price = item_def.base_price * self.SELL_RATE * condition_modifier * quantity

        # Ensure minimum price of $0.01
        sell_price = max(Decimal("0.01"), sell_price)

        # Remove item from inventory
        inv_manager = get_inventory_manager()
        success, msg, _ = await inv_manager.remove_item(session, inventory_id, quantity)

        if not success:
            return False, msg

        # Add money
        character.money += sell_price
        await session.flush()

        what = item_def.name if quantity == 1 else f"{quantity}x {item_def.name}"
        return True, f"You sell {what} for ${sell_price:.2f}."

    async def deposit_money(
        self,
        session: AsyncSession,
        character: Character,
        amount: Decimal,
    ) -> Tuple[bool, str]:
        """Deposit money into bank.

        Args:
            session: Database session
            character: Character depositing
            amount: Amount to deposit

        Returns:
            Tuple of (success, message)
        """
        problem = _check_amount(amount, character.money)
        if problem == "positive":
            return False, "You must deposit a positive amount."
        if problem == "funds":
            return False, f"You only have ${character.money:.2f} on hand."
        if problem == "cents":
            return False, "The bank doesn't deal in fractions of a cent."

        character.money -= amount
        character.bank_balance += amount
        await session.flush()

        return True, f"You deposit ${amount:.2f}. Bank balance: ${character.bank_balance:.2f}"

    async def withdraw_money(
        self,
        session: AsyncSession,
        character: Character,
        amount: Decimal,
    ) -> Tuple[bool, str]:
        """Withdraw money from bank.

        Args:
            session: Database session
            character: Character withdrawing
            amount: Amount to withdraw

        Returns:
            Tuple of (success, message)
        """
        problem = _check_amount(amount, character.bank_balance)
        if problem == "positive":
            return False, "You must withdraw a positive amount."
        if problem == "funds":
            return False, f"You only have ${character.bank_balance:.2f} in the bank."
        if problem == "cents":
            return False, "The bank doesn't deal in fractions of a cent."

        character.bank_balance -= amount
        character.money += amount
        await session.flush()

        return True, f"You withdraw ${amount:.2f}. Money on hand: ${character.money:.2f}"

    async def apply_bank_fees(
        self,
        session: AsyncSession,
        character: Character,
        days_passed: int,
    ) -> Tuple[Decimal, str]:
        """Apply storage fees to bank balance.

        Args:
            session: Database session
            character: Character to apply fees to
            days_passed: Number of in-game days

        Returns:
            Tuple of (fees charged, message)
        """
        if character.bank_balance <= 0:
            return Decimal("0"), ""

        # 5% fee per 30 days
        if days_passed < 30:
            return Decimal("0"), ""

        fee_periods = days_passed // 30
        fee_rate = Decimal("0.05")

        total_fee = character.bank_balance * fee_rate * fee_periods
        character.bank_balance -= total_fee

        if character.bank_balance < 0:
            character.bank_balance = Decimal("0")

        await session.flush()

        return total_fee, f"Bank storage fee: ${total_fee:.2f}"

    def get_item_value(
        self,
        item_def: ItemDefinition,
        condition: int = 100,
    ) -> Decimal:
        """Calculate the sell value of an item.

        Args:
            item_def: Item definition
            condition: Item condition (0-100)

        Returns:
            Sell value in dollars
        """
        if not item_def.base_price:
            return Decimal("0")

        condition_modifier = Decimal(condition) * self.CONDITION_PRICE_MODIFIER
        return item_def.base_price * self.SELL_RATE * condition_modifier


# Global instance
_economy_manager: Optional[EconomyManager] = None


def get_economy_manager() -> EconomyManager:
    """Get the global economy manager instance."""
    global _economy_manager
    if _economy_manager is None:
        _economy_manager = EconomyManager()
    return _economy_manager
