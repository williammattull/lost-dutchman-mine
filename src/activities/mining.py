"""Mining activity for Lost Dutchman Mine MUD.

Players can mine for ore in caves and mines using a pickaxe.
"""

import logging
import random
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional, Tuple, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, CharacterInventory, ItemDefinition
from src.game.tools import get_best_tool, wear_tool

logger = logging.getLogger(__name__)


class OreType(Enum):
    """Types of ore that can be mined."""
    COPPER = "copper"
    QUARTZ = "quartz"
    SILVER = "silver"
    GOLD_ORE = "gold_ore"
    GOLD_NUGGET = "gold_nugget"


@dataclass
class MiningResult:
    """Result of a mining attempt."""
    success: bool
    ore_type: Optional[OreType] = None
    quantity: int = 0
    message: str = ""
    fatigue_cost: int = 0
    hazard_occurred: bool = False
    hazard_message: str = ""
    damage_taken: int = 0
    tool_message: Optional[str] = None


class MiningSystem:
    """Manages mining mechanics."""

    # Item definition IDs for ore types
    ORE_ITEMS = {
        OreType.COPPER: 54,      # Copper Ore
        OreType.QUARTZ: 55,      # Quartz Crystal
        OreType.SILVER: 53,      # Silver Ore
        OreType.GOLD_ORE: 52,    # Gold Ore
        OreType.GOLD_NUGGET: 50, # Gold Nugget
    }

    PICKAXE_ID = 2
    LANTERN_ID = 5

    # Base success rates by terrain
    SUCCESS_RATES = {
        "mine": 0.70,      # Abandoned mines have good veins
        "cave": 0.65,      # Caves are less reliable, but richer
    }

    # Ore distribution for regular mines/caves
    NORMAL_ORE_CHANCES = {
        OreType.COPPER: 0.30,
        OreType.QUARTZ: 0.27,
        OreType.SILVER: 0.23,
        OreType.GOLD_ORE: 0.15,
        OreType.GOLD_NUGGET: 0.05,
    }

    # Caves are harder to work (no lantern, no timbers) but hold richer veins
    CAVE_ORE_CHANCES = {
        OreType.COPPER: 0.05,
        OreType.QUARTZ: 0.05,
        OreType.SILVER: 0.20,
        OreType.GOLD_ORE: 0.40,
        OreType.GOLD_NUGGET: 0.30,
    }

    # Ore distribution for Lost Dutchman Mine (much better!)
    LOST_DUTCHMAN_ORE_CHANCES = {
        OreType.COPPER: 0.02,
        OreType.QUARTZ: 0.03,
        OreType.SILVER: 0.10,
        OreType.GOLD_ORE: 0.45,
        OreType.GOLD_NUGGET: 0.40,
    }

    # Chance of pulling out two ore instead of one
    DOUBLE_ORE_CHANCE = 0.15
    LOST_DUTCHMAN_DOUBLE_ORE_CHANCE = 0.40

    # Fatigue costs
    FATIGUE_PER_MINE = 5

    # Hazard chances
    CAVE_IN_CHANCE = 0.05      # 5% chance of minor cave-in
    CAVE_IN_DAMAGE = (5, 15)   # 5-15 damage from cave-in

    def __init__(self, seed: Optional[int] = None):
        """Initialize mining system.

        Args:
            seed: Random seed for reproducibility (testing)
        """
        self.rng = random.Random(seed)

    async def can_mine(
        self,
        session: AsyncSession,
        character: Character,
        terrain: Optional[str],
    ) -> Tuple[bool, str]:
        """Check if character can mine.

        Args:
            session: Database session
            character: Character attempting to mine
            terrain: Current terrain type

        Returns:
            Tuple of (can_mine, reason if cannot)
        """
        # Check terrain
        if terrain not in ("mine", "cave"):
            return False, "You can only mine in caves or mines."

        # Check fatigue
        if character.fatigue >= 95:
            return False, "You are too exhausted to swing a pickaxe."

        # Check for pickaxe in inventory
        pickaxe = await get_best_tool(session, character.id, self.PICKAXE_ID)

        if not pickaxe:
            return False, "You need a pickaxe to mine. Buy one at the Mercantile."

        return True, ""

    async def has_lantern(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> bool:
        """Check if character has a lantern.

        Args:
            session: Database session
            character_id: Character ID

        Returns:
            True if character has lantern
        """
        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character_id)
            .where(CharacterInventory.item_definition_id == self.LANTERN_ID)
        )
        return result.scalar_one_or_none() is not None

    async def mine_ore(
        self,
        session: AsyncSession,
        character: Character,
        terrain: str,
        is_lost_dutchman: bool = False,
        x: Optional[int] = None,
        y: Optional[int] = None,
    ) -> MiningResult:
        """Attempt to mine ore.

        Args:
            session: Database session
            character: Character mining
            terrain: Current terrain type
            is_lost_dutchman: Whether this is the Lost Dutchman Mine
            x: Optional x coordinate for location-based variation
            y: Optional y coordinate for location-based variation

        Returns:
            MiningResult with outcome
        """
        result = MiningResult(
            success=False,
            fatigue_cost=self.FATIGUE_PER_MINE,
        )

        # Apply fatigue, and wear the pickaxe
        character.fatigue = min(100, character.fatigue + self.FATIGUE_PER_MINE)
        wear = await wear_tool(session, character.id, self.PICKAXE_ID)
        result.tool_message = wear.message if wear else None

        # Check for hazards first
        if self._check_cave_in():
            damage = self.rng.randint(*self.CAVE_IN_DAMAGE)
            character.health = max(0, character.health - damage)
            result.hazard_occurred = True
            result.hazard_message = f"Rocks fall from the ceiling! You take {damage} damage!"
            result.damage_taken = damage

            # Still might find ore even with cave-in
            if character.health <= 0:
                result.message = "The cave-in has killed you..."
                return result

        # Calculate success chance
        success_chance = self.SUCCESS_RATES.get(terrain, 0.5)

        # Lost Dutchman Mine has better success rate
        if is_lost_dutchman:
            success_chance = 0.85

        # Location-based variation
        if x is not None and y is not None:
            location_seed = x * 1000 + y
            location_bonus = ((location_seed * 7919) % 100) / 500 - 0.1
            success_chance += location_bonus

        # Roll for success
        if self.rng.random() > success_chance:
            messages = [
                "You swing your pickaxe but only chip away worthless rock.",
                "The rock here is too hard. No ore in this spot.",
                "You break apart some stone but find nothing valuable.",
                "Just rocks and dust. Keep trying.",
            ]
            result.message = self.rng.choice(messages)
            return result

        # Determine ore type
        if is_lost_dutchman:
            ore_chances = self.LOST_DUTCHMAN_ORE_CHANCES
            double_chance = self.LOST_DUTCHMAN_DOUBLE_ORE_CHANCE
        elif terrain == "cave":
            ore_chances = self.CAVE_ORE_CHANCES
            double_chance = self.DOUBLE_ORE_CHANCE
        else:
            ore_chances = self.NORMAL_ORE_CHANCES
            double_chance = self.DOUBLE_ORE_CHANCE
        ore_type = self._roll_ore_type(ore_chances)
        quantity = 1

        # Chance for extra ore
        if self.rng.random() < double_chance:
            quantity = 2

        # Add ore to inventory
        item_id = self.ORE_ITEMS[ore_type]
        await self._add_ore_to_inventory(session, character.id, item_id, quantity)

        # Generate success message
        result.success = True
        result.ore_type = ore_type
        result.quantity = quantity
        result.message = self._get_success_message(ore_type, quantity, is_lost_dutchman)

        return result

    def _check_cave_in(self) -> bool:
        """Check if a cave-in occurs."""
        return self.rng.random() < self.CAVE_IN_CHANCE

    def _roll_ore_type(self, chances: dict) -> OreType:
        """Roll for ore type based on chances."""
        roll = self.rng.random()
        cumulative = 0.0

        for ore_type, chance in chances.items():
            cumulative += chance
            if roll <= cumulative:
                return ore_type

        return OreType.COPPER  # Fallback

    async def _add_ore_to_inventory(
        self,
        session: AsyncSession,
        character_id: int,
        item_id: int,
        quantity: int,
    ) -> None:
        """Add ore to character's inventory."""
        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character_id)
            .where(CharacterInventory.item_definition_id == item_id)
            .where(CharacterInventory.condition == 100)
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.quantity += quantity
        else:
            new_item = CharacterInventory(
                character_id=character_id,
                item_definition_id=item_id,
                quantity=quantity,
                condition=100,
            )
            session.add(new_item)

        await session.flush()

    def _get_success_message(
        self,
        ore_type: OreType,
        quantity: int,
        is_lost_dutchman: bool,
    ) -> str:
        """Get a success message based on ore type."""
        messages = {
            OreType.COPPER: [
                "You break off a chunk of copper ore.",
                "Some greenish copper ore comes loose from the rock.",
            ],
            OreType.QUARTZ: [
                "A beautiful quartz crystal gleams in the lantern light!",
                "You pry loose a chunk of quartz.",
            ],
            OreType.SILVER: [
                "Silver ore! The vein glints promisingly.",
                "You've found some silver ore in the rock face.",
            ],
            OreType.GOLD_ORE: [
                "Gold ore! You can see the golden veins running through it!",
                "Your pickaxe reveals gold-bearing ore!",
            ],
            OreType.GOLD_NUGGET: [
                "A pure gold nugget! This is a prospector's dream!",
                "Incredible! A solid gold nugget breaks free from the rock!",
            ],
        }

        base_message = self.rng.choice(messages[ore_type])

        if is_lost_dutchman and ore_type in (OreType.GOLD_ORE, OreType.GOLD_NUGGET):
            base_message += " The Lost Dutchman's legendary gold!"

        if quantity > 1:
            base_message += f" (x{quantity})"

        return base_message


# Global mining system instance
_mining_system: Optional[MiningSystem] = None


def get_mining_system() -> MiningSystem:
    """Get the global mining system instance."""
    global _mining_system
    if _mining_system is None:
        _mining_system = MiningSystem()
    return _mining_system
