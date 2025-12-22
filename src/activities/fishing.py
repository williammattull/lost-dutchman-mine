"""Fishing activity for Lost Dutchman Mine MUD.

Players can fish at river locations using a fishing pole.
"""

import logging
import random
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, CharacterInventory, ItemDefinition

logger = logging.getLogger(__name__)


class FishType(Enum):
    """Types of fish that can be caught."""
    SMALL = "small"      # Small fish, less food value
    MEDIUM = "medium"    # Medium fish, normal food value
    LARGE = "large"      # Large fish, more food value
    TROPHY = "trophy"    # Rare trophy fish


@dataclass
class FishingResult:
    """Result of a fishing attempt."""
    success: bool
    fish_type: Optional[FishType] = None
    quantity: int = 0
    message: str = ""
    fatigue_cost: int = 0


class FishingSystem:
    """Manages fishing mechanics."""

    # Item definition IDs
    RAW_FISH_ID = 37       # Raw Fish
    COOKED_FISH_ID = 35    # Cooked Fish (for reference)
    FISHING_POLE_ID = 4

    # Base success rate
    BASE_SUCCESS_RATE = 0.55  # 55% chance to catch something

    # Fish type distribution
    FISH_CHANCES = {
        FishType.SMALL: 0.40,
        FishType.MEDIUM: 0.40,
        FishType.LARGE: 0.15,
        FishType.TROPHY: 0.05,
    }

    # Quantity by fish type
    FISH_QUANTITIES = {
        FishType.SMALL: 1,
        FishType.MEDIUM: 1,
        FishType.LARGE: 2,
        FishType.TROPHY: 3,
    }

    # Fatigue costs
    FATIGUE_PER_CAST = 2

    # Time of day bonuses
    DAWN_BONUS = 0.15    # 5-7 AM
    DUSK_BONUS = 0.15    # 5-7 PM
    NIGHT_PENALTY = -0.10  # Fishing at night is harder

    def __init__(self, seed: Optional[int] = None):
        """Initialize fishing system.

        Args:
            seed: Random seed for reproducibility (testing)
        """
        self.rng = random.Random(seed)

    async def can_fish(
        self,
        session: AsyncSession,
        character: Character,
        terrain: Optional[str],
    ) -> Tuple[bool, str]:
        """Check if character can fish.

        Args:
            session: Database session
            character: Character attempting to fish
            terrain: Current terrain type

        Returns:
            Tuple of (can_fish, reason if cannot)
        """
        # Check terrain
        if terrain != "river":
            return False, "You can only fish at a river."

        # Check fatigue
        if character.fatigue >= 95:
            return False, "You are too exhausted to fish."

        # Check for fishing pole in inventory
        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character.id)
            .where(CharacterInventory.item_definition_id == self.FISHING_POLE_ID)
        )
        pole = result.scalar_one_or_none()

        if not pole:
            return False, "You need a fishing pole to fish. Buy one at the Mercantile."

        return True, ""

    def fish(
        self,
        character: Character,
        hour: int = 12,
        x: Optional[int] = None,
        y: Optional[int] = None,
    ) -> FishingResult:
        """Attempt to catch a fish.

        Args:
            character: Character fishing
            hour: Current game hour (0-23)
            x: Optional x coordinate for location-based variation
            y: Optional y coordinate for location-based variation

        Returns:
            FishingResult with outcome
        """
        # Apply fatigue
        character.fatigue = min(100, character.fatigue + self.FATIGUE_PER_CAST)

        # Calculate success chance
        success_chance = self.BASE_SUCCESS_RATE

        # Time of day bonuses
        if 5 <= hour <= 7:  # Dawn
            success_chance += self.DAWN_BONUS
        elif 17 <= hour <= 19:  # Dusk
            success_chance += self.DUSK_BONUS
        elif hour >= 21 or hour <= 4:  # Night
            success_chance += self.NIGHT_PENALTY

        # Location-based variation
        if x is not None and y is not None:
            location_seed = x * 1000 + y
            location_bonus = ((location_seed * 13337) % 100) / 500 - 0.1
            success_chance += location_bonus

        # Roll for success
        if self.rng.random() > success_chance:
            messages = [
                "You wait patiently but nothing bites.",
                "The fish aren't interested in your bait today.",
                "You feel a nibble but the fish gets away!",
                "The river seems empty at this spot.",
                "A fish takes your bait but escapes at the last moment!",
            ]
            return FishingResult(
                success=False,
                message=self.rng.choice(messages),
                fatigue_cost=self.FATIGUE_PER_CAST,
            )

        # Determine fish type
        fish_type = self._roll_fish_type()
        quantity = self.FISH_QUANTITIES[fish_type]

        # Generate success message
        message = self._get_success_message(fish_type, quantity)

        return FishingResult(
            success=True,
            fish_type=fish_type,
            quantity=quantity,
            message=message,
            fatigue_cost=self.FATIGUE_PER_CAST,
        )

    async def add_fish_to_inventory(
        self,
        session: AsyncSession,
        character_id: int,
        quantity: int,
    ) -> None:
        """Add fish to character's inventory.

        Args:
            session: Database session
            character_id: Character ID
            quantity: Number of fish to add
        """
        result = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == character_id)
            .where(CharacterInventory.item_definition_id == self.RAW_FISH_ID)
            .where(CharacterInventory.condition == 100)
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.quantity += quantity
        else:
            new_item = CharacterInventory(
                character_id=character_id,
                item_definition_id=self.RAW_FISH_ID,
                quantity=quantity,
                condition=100,
            )
            session.add(new_item)

        await session.flush()

    def _roll_fish_type(self) -> FishType:
        """Roll for fish type."""
        roll = self.rng.random()
        cumulative = 0.0

        for fish_type, chance in self.FISH_CHANCES.items():
            cumulative += chance
            if roll <= cumulative:
                return fish_type

        return FishType.SMALL  # Fallback

    def _get_success_message(self, fish_type: FishType, quantity: int) -> str:
        """Get a success message based on fish type."""
        messages = {
            FishType.SMALL: [
                "You catch a small fish. Better than nothing!",
                "A tiny fish wriggles on your hook.",
                "You reel in a small catch.",
            ],
            FishType.MEDIUM: [
                "You catch a nice-sized fish!",
                "A decent fish takes your bait!",
                "You land a good catch!",
            ],
            FishType.LARGE: [
                "A big one! You struggle to reel it in!",
                "What a catch! This fish put up a fight!",
                "You land a large, beautiful fish!",
            ],
            FishType.TROPHY: [
                "INCREDIBLE! You've caught a trophy fish!",
                "This might be the biggest fish ever caught in these waters!",
                "A legendary catch! Other prospectors will be jealous!",
            ],
        }

        base_message = self.rng.choice(messages[fish_type])
        if quantity > 1:
            base_message += f" (x{quantity} Raw Fish)"
        else:
            base_message += " (Raw Fish)"

        return base_message


# Global fishing system instance
_fishing_system: Optional[FishingSystem] = None


def get_fishing_system() -> FishingSystem:
    """Get the global fishing system instance."""
    global _fishing_system
    if _fishing_system is None:
        _fishing_system = FishingSystem()
    return _fishing_system
