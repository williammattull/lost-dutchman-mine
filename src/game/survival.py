"""Survival system for Lost Dutchman Mine MUD.

Manages hunger, thirst, health, and fatigue stats with decay over time.
"""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character

logger = logging.getLogger(__name__)


class StatLevel(Enum):
    """Survival stat severity levels."""
    CRITICAL = 1  # 0-10: Severe penalties, death risk
    DANGER = 2    # 11-25: Significant penalties
    LOW = 3       # 26-50: Minor penalties
    FAIR = 4      # 51-75: No penalties
    GOOD = 5      # 76-100: Optimal


@dataclass
class StatStatus:
    """Status of a survival stat."""
    name: str
    value: int
    level: StatLevel
    message: str


class SurvivalSystem:
    """Manages character survival mechanics."""

    # Decay rates per game tick (roughly every 30 seconds real-time)
    BASE_HUNGER_DECAY = 1
    BASE_THIRST_DECAY = 2  # Thirst depletes faster
    BASE_FATIGUE_GAIN = 1

    # Terrain modifiers for thirst
    DESERT_THIRST_MULTIPLIER = 2.0
    MOUNTAIN_THIRST_MULTIPLIER = 1.5

    # Activity fatigue costs
    FATIGUE_WALK = 1
    FATIGUE_MINE = 5
    FATIGUE_PAN = 3
    FATIGUE_FISH = 2
    FATIGUE_COMBAT = 10

    # Terrain movement costs (fatigue)
    TERRAIN_FATIGUE = {
        "road": 1,
        "desert": 2,
        "river": 3,
        "mountain": 4,
        "cave": 2,
        "mine": 2,
        "oasis": 1,
    }

    # Terrain thirst multipliers
    TERRAIN_THIRST_MULT = {
        "desert": 2.0,
        "mountain": 1.5,
        "road": 1.5,
        "river": 0.5,  # Can drink from river
        "oasis": 0.5,
        "cave": 1.0,
        "mine": 1.0,
    }

    # Stat thresholds
    CRITICAL_THRESHOLD = 10
    DANGER_THRESHOLD = 25
    LOW_THRESHOLD = 50
    FAIR_THRESHOLD = 75

    def get_stat_level(self, value: int) -> StatLevel:
        """Get the severity level for a stat value.

        Args:
            value: Current stat value (0-100)

        Returns:
            StatLevel enum
        """
        if value <= self.CRITICAL_THRESHOLD:
            return StatLevel.CRITICAL
        elif value <= self.DANGER_THRESHOLD:
            return StatLevel.DANGER
        elif value <= self.LOW_THRESHOLD:
            return StatLevel.LOW
        elif value <= self.FAIR_THRESHOLD:
            return StatLevel.FAIR
        else:
            return StatLevel.GOOD

    def get_hunger_status(self, hunger: int) -> StatStatus:
        """Get hunger status with message.

        Args:
            hunger: Current hunger value

        Returns:
            StatStatus with level and message
        """
        level = self.get_stat_level(hunger)
        messages = {
            StatLevel.CRITICAL: "You are starving! Find food immediately!",
            StatLevel.DANGER: "Your stomach growls painfully. You need food soon.",
            StatLevel.LOW: "You're getting hungry.",
            StatLevel.FAIR: "You could eat something.",
            StatLevel.GOOD: "You feel well-fed.",
        }
        return StatStatus("Hunger", hunger, level, messages[level])

    def get_thirst_status(self, thirst: int) -> StatStatus:
        """Get thirst status with message.

        Args:
            thirst: Current thirst value

        Returns:
            StatStatus with level and message
        """
        level = self.get_stat_level(thirst)
        messages = {
            StatLevel.CRITICAL: "You are dying of thirst! Find water now!",
            StatLevel.DANGER: "Your throat is parched. You desperately need water.",
            StatLevel.LOW: "You're getting thirsty.",
            StatLevel.FAIR: "You could use a drink.",
            StatLevel.GOOD: "You feel well-hydrated.",
        }
        return StatStatus("Thirst", thirst, level, messages[level])

    def get_health_status(self, health: int) -> StatStatus:
        """Get health status with message.

        Args:
            health: Current health value

        Returns:
            StatStatus with level and message
        """
        level = self.get_stat_level(health)
        messages = {
            StatLevel.CRITICAL: "You are near death! Seek medical help immediately!",
            StatLevel.DANGER: "You are badly injured and need treatment.",
            StatLevel.LOW: "You have some injuries that should be treated.",
            StatLevel.FAIR: "You have minor scrapes and bruises.",
            StatLevel.GOOD: "You are in good health.",
        }
        return StatStatus("Health", health, level, messages[level])

    def get_fatigue_status(self, fatigue: int) -> StatStatus:
        """Get fatigue status with message.

        Note: For fatigue, higher is worse (more tired).

        Args:
            fatigue: Current fatigue value (0=rested, 100=exhausted)

        Returns:
            StatStatus with level and message
        """
        # Invert for level calculation since high fatigue is bad
        inverted = 100 - fatigue
        level = self.get_stat_level(inverted)
        messages = {
            StatLevel.CRITICAL: "You are completely exhausted! You can barely stand!",
            StatLevel.DANGER: "You are extremely tired. You need to rest soon.",
            StatLevel.LOW: "You're feeling tired.",
            StatLevel.FAIR: "You're a bit weary.",
            StatLevel.GOOD: "You feel well-rested.",
        }
        return StatStatus("Fatigue", fatigue, level, messages[level])

    def apply_stat_decay(
        self,
        character: Character,
        terrain: Optional[str] = None,
        weather_thirst_mult: float = 1.0,
    ) -> Tuple[bool, list[str]]:
        """Apply periodic stat decay to a character.

        Args:
            character: Character to update
            terrain: Current terrain type for modifiers
            weather_thirst_mult: Weather-based thirst multiplier

        Returns:
            Tuple of (character_died, list of warning messages)
        """
        messages = []

        # Calculate thirst decay with terrain and weather modifiers
        thirst_decay = self.BASE_THIRST_DECAY
        if terrain == "desert":
            thirst_decay = int(thirst_decay * self.DESERT_THIRST_MULTIPLIER)
        elif terrain == "mountain":
            thirst_decay = int(thirst_decay * self.MOUNTAIN_THIRST_MULTIPLIER)

        # Apply weather modifier
        thirst_decay = int(thirst_decay * weather_thirst_mult)

        # Apply decay
        old_hunger = character.hunger
        old_thirst = character.thirst
        old_fatigue = character.fatigue

        character.hunger = max(0, character.hunger - self.BASE_HUNGER_DECAY)
        character.thirst = max(0, character.thirst - thirst_decay)
        character.fatigue = min(100, character.fatigue + self.BASE_FATIGUE_GAIN)

        # Check for level transitions and add warnings
        if self._crossed_threshold(old_hunger, character.hunger):
            status = self.get_hunger_status(character.hunger)
            if status.level in (StatLevel.CRITICAL, StatLevel.DANGER, StatLevel.LOW):
                messages.append(status.message)

        if self._crossed_threshold(old_thirst, character.thirst):
            status = self.get_thirst_status(character.thirst)
            if status.level in (StatLevel.CRITICAL, StatLevel.DANGER, StatLevel.LOW):
                messages.append(status.message)

        # Fatigue thresholds (inverted)
        if self._crossed_threshold(100 - old_fatigue, 100 - character.fatigue):
            status = self.get_fatigue_status(character.fatigue)
            if status.level in (StatLevel.CRITICAL, StatLevel.DANGER, StatLevel.LOW):
                messages.append(status.message)

        # Apply health damage from critical hunger/thirst
        if character.hunger <= self.CRITICAL_THRESHOLD:
            character.health = max(0, character.health - 2)
            if character.health <= 20:
                messages.append("Starvation is killing you!")

        if character.thirst <= self.CRITICAL_THRESHOLD:
            character.health = max(0, character.health - 3)
            if character.health <= 20:
                messages.append("Dehydration is killing you!")

        # Check for death
        if character.health <= 0:
            return True, messages + ["You have died..."]

        return False, messages

    def _crossed_threshold(self, old_val: int, new_val: int) -> bool:
        """Check if a value crossed any warning threshold.

        Args:
            old_val: Previous value
            new_val: Current value

        Returns:
            True if crossed a threshold
        """
        thresholds = [
            self.CRITICAL_THRESHOLD,
            self.DANGER_THRESHOLD,
            self.LOW_THRESHOLD,
        ]
        for threshold in thresholds:
            if old_val > threshold >= new_val:
                return True
        return False

    def apply_activity_fatigue(
        self,
        character: Character,
        activity: str,
    ) -> str:
        """Apply fatigue cost for an activity.

        Args:
            character: Character performing activity
            activity: Type of activity

        Returns:
            Warning message if fatigue is high, empty string otherwise
        """
        costs = {
            "walk": self.FATIGUE_WALK,
            "mine": self.FATIGUE_MINE,
            "pan": self.FATIGUE_PAN,
            "fish": self.FATIGUE_FISH,
            "combat": self.FATIGUE_COMBAT,
        }
        cost = costs.get(activity, 1)

        old_fatigue = character.fatigue
        character.fatigue = min(100, character.fatigue + cost)

        if character.fatigue >= 90:
            return "You are exhausted and can barely continue."
        elif character.fatigue >= 75 and old_fatigue < 75:
            return "You're getting very tired."

        return ""

    def restore_stat(
        self,
        character: Character,
        stat: str,
        amount: int,
    ) -> Tuple[int, str]:
        """Restore a survival stat.

        Args:
            character: Character to restore
            stat: Stat name (hunger, thirst, health, fatigue)
            amount: Amount to restore

        Returns:
            Tuple of (actual amount restored, message)
        """
        if stat == "hunger":
            old = character.hunger
            character.hunger = min(100, character.hunger + amount)
            restored = character.hunger - old
            return restored, f"You feel less hungry. (+{restored} hunger)"

        elif stat == "thirst":
            old = character.thirst
            character.thirst = min(100, character.thirst + amount)
            restored = character.thirst - old
            return restored, f"You feel less thirsty. (+{restored} thirst)"

        elif stat == "health":
            old = character.health
            character.health = min(100, character.health + amount)
            restored = character.health - old
            return restored, f"You feel better. (+{restored} health)"

        elif stat == "fatigue":
            # For fatigue, we reduce the value (lower = more rested)
            old = character.fatigue
            character.fatigue = max(0, character.fatigue - amount)
            restored = old - character.fatigue
            return restored, f"You feel more rested. (-{restored} fatigue)"

        return 0, ""

    def can_perform_action(
        self,
        character: Character,
        action: str,
    ) -> Tuple[bool, str]:
        """Check if character can perform an action based on stats.

        Args:
            character: Character attempting action
            action: Action type

        Returns:
            Tuple of (can_perform, reason if cannot)
        """
        # Critical fatigue prevents most actions
        if character.fatigue >= 95:
            if action in ("mine", "pan", "fish", "combat"):
                return False, "You are too exhausted to do that."

        # Critical thirst/hunger reduces effectiveness
        if character.health <= 5:
            return False, "You are too weak to do anything."

        return True, ""

    def apply_movement_effects(
        self,
        character: Character,
        terrain: Optional[str] = None,
    ) -> list[str]:
        """Apply effects of moving through terrain.

        Args:
            character: Character moving
            terrain: Terrain type being entered

        Returns:
            List of warning messages
        """
        messages = []

        # Get terrain-specific fatigue cost
        fatigue_cost = self.TERRAIN_FATIGUE.get(terrain, 2) if terrain else 1
        old_fatigue = character.fatigue
        character.fatigue = min(100, character.fatigue + fatigue_cost)

        # Get terrain-specific thirst drain
        thirst_mult = self.TERRAIN_THIRST_MULT.get(terrain, 1.0) if terrain else 1.0
        thirst_drain = int(1 * thirst_mult)  # Base drain of 1 per move
        old_thirst = character.thirst
        character.thirst = max(0, character.thirst - thirst_drain)

        # Terrain-specific messages
        if terrain == "desert" and thirst_drain > 1:
            messages.append("The desert heat saps your energy.")
        elif terrain == "mountain" and fatigue_cost >= 4:
            messages.append("The steep terrain is exhausting.")
        elif terrain == "river":
            messages.append("You wade through the cool water.")

        # Check for stat warnings
        if self._crossed_threshold(old_thirst, character.thirst):
            status = self.get_thirst_status(character.thirst)
            if status.level in (StatLevel.CRITICAL, StatLevel.DANGER, StatLevel.LOW):
                messages.append(status.message)

        if self._crossed_threshold(100 - old_fatigue, 100 - character.fatigue):
            status = self.get_fatigue_status(character.fatigue)
            if status.level in (StatLevel.CRITICAL, StatLevel.DANGER):
                messages.append(status.message)

        # Exhaustion warning
        if character.fatigue >= 90 and old_fatigue < 90:
            messages.append("You are becoming exhausted!")

        return messages

    def can_move(self, character: Character) -> Tuple[bool, str]:
        """Check if character can move.

        Args:
            character: Character attempting to move

        Returns:
            Tuple of (can_move, reason if cannot)
        """
        if character.fatigue >= 100:
            return False, "You are too exhausted to move. You need to rest."

        if character.health <= 0:
            return False, "You are too injured to move."

        return True, ""


# Global instance
_survival_system: Optional[SurvivalSystem] = None


def get_survival_system() -> SurvivalSystem:
    """Get the global survival system instance."""
    global _survival_system
    if _survival_system is None:
        _survival_system = SurvivalSystem()
    return _survival_system
