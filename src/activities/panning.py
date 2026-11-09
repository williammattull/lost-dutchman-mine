"""Gold panning activity for Lost Dutchman Mine MUD.

Players can pan for gold at river locations using a gold pan.
"""

import logging
import random
import time
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Callable, Dict, Hashable, Optional, Tuple, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, CharacterInventory, ItemDefinition
from src.game.tools import get_best_tool, wear_tool

logger = logging.getLogger(__name__)


class GoldQuality(Enum):
    """Quality grades of gold found while panning."""
    DUST = "dust"           # Common, low value
    FLAKES = "flakes"       # Uncommon, medium value
    NUGGET = "nugget"       # Rare, high value
    LARGE_NUGGET = "large"  # Very rare, very high value


@dataclass
class PanningResult:
    """Result of a panning attempt."""
    success: bool
    gold_quality: Optional[GoldQuality] = None
    quantity: int = 0
    message: str = ""
    fatigue_cost: int = 0
    spot_picked_over: bool = False
    tool_message: Optional[str] = None


class PanningSystem:
    """Manages gold panning mechanics."""

    # Item definition IDs for gold types
    GOLD_DUST_ID = 51
    GOLD_NUGGET_ID = 50
    GOLD_ORE_ID = 52
    GOLD_PAN_ID = 1

    # Base success rates
    BASE_SUCCESS_RATE = 0.6  # 60% chance to find something

    # Quality distribution (must sum to 1.0)
    QUALITY_CHANCES = {
        GoldQuality.DUST: 0.60,       # 60% of finds are dust
        GoldQuality.FLAKES: 0.25,     # 25% are flakes (also dust item, more quantity)
        GoldQuality.NUGGET: 0.12,     # 12% are nuggets
        GoldQuality.LARGE_NUGGET: 0.03,  # 3% are large nuggets
    }

    # Fatigue costs
    FATIGUE_PER_PAN = 3

    # Spots wear out: every pan lowers that spot's success rate, and the wear
    # fades with real time. Moving along the river costs fatigue, so it pays to
    # work a spot a few times and then move on.
    DEPLETION_PER_PAN = 1.0
    SUCCESS_PENALTY_PER_WEAR = 0.05   # -5 percentage points per pan
    MIN_SUCCESS_RATE = 0.15
    RECOVERY_SECONDS_PER_WEAR = 60.0  # a spot fully recovers 1 wear per minute
    PICKED_OVER_WEAR = 3.0            # warn once the spot is this worn

    # Quality to item mapping
    QUALITY_ITEMS = {
        GoldQuality.DUST: (51, 1),        # Gold Dust, qty 1
        GoldQuality.FLAKES: (51, 2),      # Gold Dust, qty 2
        GoldQuality.NUGGET: (50, 1),      # Gold Nugget, qty 1
        GoldQuality.LARGE_NUGGET: (50, 2),  # Gold Nugget, qty 2
    }

    # Location bonuses (terrain types that give bonus)
    LOCATION_BONUSES = {
        "river": 0.0,      # Base rate
        "oasis": -0.1,     # Slightly worse at oasis
    }

    def __init__(
        self,
        seed: Optional[int] = None,
        clock: Optional[Callable[[], float]] = None,
    ):
        """Initialize panning system.

        Args:
            seed: Random seed for reproducibility (testing)
            clock: Time source in seconds (testing); defaults to a monotonic clock
        """
        self.rng = random.Random(seed)
        self._clock = clock or time.monotonic
        # spot key -> (wear, time of last update). Shared by all players.
        self._spot_wear: Dict[Hashable, Tuple[float, float]] = {}

    def get_wear(self, spot: Optional[Hashable]) -> float:
        """Current wear at a spot, after recovery. Forgets fully recovered spots."""
        if spot is None or spot not in self._spot_wear:
            return 0.0
        wear, updated = self._spot_wear[spot]
        recovered = (self._clock() - updated) / self.RECOVERY_SECONDS_PER_WEAR
        wear = max(0.0, wear - recovered)
        if wear == 0.0:
            del self._spot_wear[spot]
        return wear

    def _add_wear(self, spot: Optional[Hashable]) -> float:
        """Record a pan at a spot and return its new wear."""
        if spot is None:
            return 0.0
        wear = self.get_wear(spot) + self.DEPLETION_PER_PAN
        self._spot_wear[spot] = (wear, self._clock())
        return wear

    def success_chance_at(self, base_chance: float, spot: Optional[Hashable]) -> float:
        """Apply a spot's wear to a success chance."""
        penalty = self.get_wear(spot) * self.SUCCESS_PENALTY_PER_WEAR
        return max(self.MIN_SUCCESS_RATE, base_chance - penalty)

    async def can_pan(
        self,
        session: AsyncSession,
        character: Character,
        terrain: Optional[str],
    ) -> Tuple[bool, str]:
        """Check if character can pan for gold.

        Args:
            session: Database session
            character: Character attempting to pan
            terrain: Current terrain type

        Returns:
            Tuple of (can_pan, reason if cannot)
        """
        # Check terrain
        if terrain != "river":
            return False, "You can only pan for gold at a river."

        # Check fatigue
        if character.fatigue >= 95:
            return False, "You are too exhausted to pan for gold."

        # Check for gold pan in inventory
        pan = await get_best_tool(session, character.id, self.GOLD_PAN_ID)

        if not pan:
            return False, "You need a gold pan to pan for gold. Buy one at the Mercantile."

        return True, ""

    async def pan_for_gold(
        self,
        session: AsyncSession,
        character: Character,
        terrain: str,
        x: Optional[int] = None,
        y: Optional[int] = None,
        spot_id: Optional[int] = None,
    ) -> PanningResult:
        """Attempt to pan for gold.

        Args:
            session: Database session
            character: Character panning
            terrain: Current terrain type
            x: Optional x coordinate for location-based bonuses
            y: Optional y coordinate for location-based bonuses
            spot_id: Room ID, used to track wear when there are no coordinates

        Returns:
            PanningResult with outcome
        """
        # Calculate success chance with location bonus
        success_chance = self.BASE_SUCCESS_RATE
        success_chance += self.LOCATION_BONUSES.get(terrain, 0)

        # Location-based seed for consistent results at same spot
        if x is not None and y is not None:
            location_seed = x * 1000 + y
            location_bonus = ((location_seed * 31337) % 100) / 500 - 0.1  # -0.1 to +0.1
            success_chance += location_bonus

        # Worn-out spots pay less; every pan wears the spot further
        spot = (x, y) if x is not None and y is not None else spot_id
        success_chance = self.success_chance_at(success_chance, spot)
        picked_over = self._add_wear(spot) >= self.PICKED_OVER_WEAR

        # Apply fatigue, and wear the pan
        character.fatigue = min(100, character.fatigue + self.FATIGUE_PER_PAN)
        wear = await wear_tool(session, character.id, self.GOLD_PAN_ID)
        tool_message = wear.message if wear else None

        # Roll for success
        if self.rng.random() > success_chance:
            messages = [
                "You swirl the pan but find nothing but sand and pebbles.",
                "The water washes away the sediment, revealing only rocks.",
                "You pan carefully but come up empty this time.",
                "Nothing but mud and gravel in this spot.",
            ]
            return PanningResult(
                success=False,
                message=self.rng.choice(messages),
                fatigue_cost=self.FATIGUE_PER_PAN,
                spot_picked_over=picked_over,
                tool_message=tool_message,
            )

        # Determine quality of find
        quality = self._roll_quality()
        item_id, quantity = self.QUALITY_ITEMS[quality]

        # Add gold to inventory
        await self._add_gold_to_inventory(session, character.id, item_id, quantity)

        # Generate success message
        message = self._get_success_message(quality, quantity)

        return PanningResult(
            success=True,
            gold_quality=quality,
            quantity=quantity,
            message=message,
            fatigue_cost=self.FATIGUE_PER_PAN,
            spot_picked_over=picked_over,
            tool_message=tool_message,
        )

    def _roll_quality(self) -> GoldQuality:
        """Roll for gold quality."""
        roll = self.rng.random()
        cumulative = 0.0

        for quality, chance in self.QUALITY_CHANCES.items():
            cumulative += chance
            if roll <= cumulative:
                return quality

        return GoldQuality.DUST  # Fallback

    async def _add_gold_to_inventory(
        self,
        session: AsyncSession,
        character_id: int,
        item_id: int,
        quantity: int,
    ) -> None:
        """Add gold to character's inventory.

        Args:
            session: Database session
            character_id: Character ID
            item_id: Item definition ID
            quantity: Quantity to add
        """
        # Check for existing stack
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

    def _get_success_message(self, quality: GoldQuality, quantity: int) -> str:
        """Get a success message based on find quality."""
        messages = {
            GoldQuality.DUST: [
                "You spot some gold dust glittering in your pan!",
                "A thin layer of gold dust settles at the bottom of your pan.",
                "You've found some gold dust among the sediment.",
            ],
            GoldQuality.FLAKES: [
                "Golden flakes catch the sunlight in your pan!",
                "You find a nice amount of gold flakes!",
                "Several gold flakes shimmer in the water.",
            ],
            GoldQuality.NUGGET: [
                "A gold nugget! Your heart races as you pluck it from the pan!",
                "You can't believe your eyes - a real gold nugget!",
                "Fortune smiles on you - you've found a gold nugget!",
            ],
            GoldQuality.LARGE_NUGGET: [
                "JACKPOT! A large gold nugget sits heavy in your pan!",
                "You've struck it rich! A massive nugget gleams at you!",
                "This is what prospectors dream of - a huge gold nugget!",
            ],
        }

        base_message = self.rng.choice(messages[quality])
        if quantity > 1:
            base_message += f" (x{quantity})"
        return base_message


# Global panning system instance
_panning_system: Optional[PanningSystem] = None


def get_panning_system() -> PanningSystem:
    """Get the global panning system instance."""
    global _panning_system
    if _panning_system is None:
        _panning_system = PanningSystem()
    return _panning_system
