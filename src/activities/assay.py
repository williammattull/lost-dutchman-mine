"""Assay Office system for Lost Dutchman Mine MUD.

Players can exchange ore for cash and register mine claims.
"""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, Tuple, List, Dict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, CharacterInventory, ItemDefinition
from src.game.market import MarketSystem, get_market_system

logger = logging.getLogger(__name__)


@dataclass
class OreAppraisal:
    """Appraisal result for ore."""
    item_name: str
    quantity: int
    unit_value: Decimal
    total_value: Decimal


@dataclass
class PriceLine:
    """One ore's current price at the assay office."""
    item_id: int
    name: str
    price: Decimal
    percent: int  # change from the normal price, in whole percent
    trend: str  # "rising", "falling" or "steady"

    def describe_change(self) -> str:
        """e.g. "+7%, rising" or "normal, steady"."""
        change = "normal" if self.percent == 0 else f"{self.percent:+d}%"
        return f"{change}, {self.trend}"


@dataclass
class AssayResult:
    """Result of selling ore at the assay office."""
    success: bool
    appraisals: List[OreAppraisal]
    total_value: Decimal
    message: str


class AssaySystem:
    """Manages the assay office mechanics."""

    # Ore item IDs and their base values
    ORE_VALUES = {
        50: Decimal("20.00"),  # Gold Nugget
        51: Decimal("4.00"),   # Gold Dust
        52: Decimal("19.00"),  # Gold Ore
        53: Decimal("11.00"),  # Silver Ore
        54: Decimal("5.00"),   # Copper Ore
        55: Decimal("6.00"),   # Quartz Crystal
    }

    # Ore names for display
    ORE_NAMES = {
        50: "Gold Nugget",
        51: "Gold Dust",
        52: "Gold Ore",
        53: "Silver Ore",
        54: "Copper Ore",
        55: "Quartz Crystal",
    }

    # Room ID for Assay Office
    ASSAY_OFFICE_ROOM_ID = 5

    def __init__(self, market: Optional[MarketSystem] = None):
        """Create the assay system.

        Args:
            market: Price source (testing); defaults to the global market
        """
        self._market = market

    @property
    def market(self) -> MarketSystem:
        return self._market or get_market_system()

    def unit_value(self, item_id: int) -> Decimal:
        """What the assayer pays for one unit of an ore right now."""
        base = self.ORE_VALUES.get(item_id)
        if base is None:
            return Decimal("0")
        return self.market.price(item_id, base)

    def price_board(self) -> List[PriceLine]:
        """Current price, change from normal and trend for every ore."""
        market = self.market
        return [
            PriceLine(
                item_id=item_id,
                name=self.ORE_NAMES[item_id],
                price=self.unit_value(item_id),
                percent=market.percent_vs_base(item_id),
                trend=market.trend(item_id),
            )
            for item_id in self.ORE_VALUES
        ]

    async def get_ore_inventory(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> List[Tuple[int, str, int, Decimal]]:
        """Get all ore in character's inventory.

        Args:
            session: Database session
            character_id: Character ID

        Returns:
            List of (item_id, name, quantity, unit_value)
        """
        ore_ids = list(self.ORE_VALUES.keys())

        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character_id)
            .where(CharacterInventory.item_definition_id.in_(ore_ids))
        )
        items = result.scalars().all()

        inventory = []
        for item in items:
            item_id = item.item_definition_id
            name = self.ORE_NAMES.get(item_id, "Unknown Ore")
            value = self.unit_value(item_id)
            inventory.append((item_id, name, item.quantity, value))

        return inventory

    async def appraise_ore(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> List[OreAppraisal]:
        """Appraise all ore in character's inventory.

        Args:
            session: Database session
            character_id: Character ID

        Returns:
            List of OreAppraisal objects
        """
        inventory = await self.get_ore_inventory(session, character_id)

        appraisals = []
        for item_id, name, quantity, unit_value in inventory:
            total = unit_value * quantity
            appraisals.append(OreAppraisal(
                item_name=name,
                quantity=quantity,
                unit_value=unit_value,
                total_value=total,
            ))

        return appraisals

    async def sell_ore(
        self,
        session: AsyncSession,
        character: Character,
        item_name: Optional[str] = None,
        sell_all: bool = False,
    ) -> AssayResult:
        """Sell ore at the assay office.

        Args:
            session: Database session
            character: Character selling ore
            item_name: Specific ore to sell (or None for all)
            sell_all: Whether to sell all ore

        Returns:
            AssayResult with outcome
        """
        inventory = await self.get_ore_inventory(session, character.id)

        if not inventory:
            return AssayResult(
                success=False,
                appraisals=[],
                total_value=Decimal("0"),
                message="You don't have any ore to sell.",
            )

        # Filter by item name if specified
        if item_name and not sell_all:
            item_name_lower = item_name.lower()
            inventory = [
                (item_id, name, qty, val) for item_id, name, qty, val in inventory
                if item_name_lower in name.lower()
            ]
            if not inventory:
                return AssayResult(
                    success=False,
                    appraisals=[],
                    total_value=Decimal("0"),
                    message=f"You don't have any '{item_name}' to sell.",
                )

        # Calculate totals and remove items
        appraisals = []
        total_value = Decimal("0")

        for item_id, name, quantity, unit_value in inventory:
            item_total = unit_value * quantity
            total_value += item_total

            appraisals.append(OreAppraisal(
                item_name=name,
                quantity=quantity,
                unit_value=unit_value,
                total_value=item_total,
            ))

            # Remove ore from inventory
            result = await session.execute(
                select(CharacterInventory)
                .where(CharacterInventory.character_id == character.id)
                .where(CharacterInventory.item_definition_id == item_id)
            )
            inv_item = result.scalar_one_or_none()
            if inv_item:
                await session.delete(inv_item)

        # Add money to character
        character.money = Decimal(str(character.money)) + total_value
        await session.flush()

        # Generate message
        if len(appraisals) == 1:
            message = f"The assayer examines your {appraisals[0].item_name} and pays you ${total_value:.2f}."
        else:
            message = f"The assayer examines your ore and pays you a total of ${total_value:.2f}."

        return AssayResult(
            success=True,
            appraisals=appraisals,
            total_value=total_value,
            message=message,
        )

    async def sell_specific_ore(
        self,
        session: AsyncSession,
        character: Character,
        item_id: int,
        quantity: int,
    ) -> AssayResult:
        """Sell a specific quantity of ore.

        Args:
            session: Database session
            character: Character selling
            item_id: Item definition ID
            quantity: Quantity to sell

        Returns:
            AssayResult with outcome
        """
        if item_id not in self.ORE_VALUES:
            return AssayResult(
                success=False,
                appraisals=[],
                total_value=Decimal("0"),
                message="That's not a type of ore.",
            )

        # Check inventory
        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character.id)
            .where(CharacterInventory.item_definition_id == item_id)
        )
        inv_item = result.scalar_one_or_none()

        if not inv_item or inv_item.quantity < quantity:
            return AssayResult(
                success=False,
                appraisals=[],
                total_value=Decimal("0"),
                message=f"You don't have enough of that ore.",
            )

        # Calculate value
        name = self.ORE_NAMES[item_id]
        unit_value = self.unit_value(item_id)
        total_value = unit_value * quantity

        # Remove from inventory
        if inv_item.quantity == quantity:
            await session.delete(inv_item)
        else:
            inv_item.quantity -= quantity

        # Add money
        character.money = Decimal(str(character.money)) + total_value
        await session.flush()

        appraisal = OreAppraisal(
            item_name=name,
            quantity=quantity,
            unit_value=unit_value,
            total_value=total_value,
        )

        return AssayResult(
            success=True,
            appraisals=[appraisal],
            total_value=total_value,
            message=f"The assayer pays you ${total_value:.2f} for {quantity} {name}.",
        )


# Global assay system instance
_assay_system: Optional[AssaySystem] = None


def get_assay_system() -> AssaySystem:
    """Get the global assay system instance."""
    global _assay_system
    if _assay_system is None:
        _assay_system = AssaySystem()
    return _assay_system
