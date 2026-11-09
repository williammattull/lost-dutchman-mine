"""Resting rules: a full rest in town and a slower, riskier camp in the wilderness.

Town rest (``rest`` at the saloon) is instant and costs gold plus some hunger and
thirst, as if the night had passed. Camping (``camp`` in the wilderness) is free
but takes real time, recovers less, and can be interrupted by typing anything.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

# --- Town rest -------------------------------------------------------------

# Dusty Nugget Saloon: the only place to rent a bed
REST_ROOM_ID = 2
REST_COST = Decimal("5.00")

# A night's sleep leaves you hungry and thirsty
REST_HUNGER_COST = 15
REST_THIRST_COST = 20

# Below this a stat starts damaging health (see survival.py), so a rest must
# never leave the player at or under it.
CRITICAL_STAT = 10

# --- Camping ---------------------------------------------------------------

CAMP_SECONDS = 30
CAMP_FATIGUE_RECOVERY = 25
CAMP_HEALTH_RECOVERY = 10


@dataclass
class RestResult:
    """What a rest or camp changed."""
    fatigue_recovered: int = 0
    health_recovered: int = 0
    cost: Decimal = Decimal("0.00")
    hunger_used: int = 0
    thirst_used: int = 0

    def summary(self) -> str:
        """Player-facing description of the rest."""
        parts = []
        if self.fatigue_recovered:
            parts.append(f"-{self.fatigue_recovered} fatigue")
        if self.health_recovered:
            parts.append(f"+{self.health_recovered} health")
        if self.hunger_used:
            parts.append(f"-{self.hunger_used} hunger")
        if self.thirst_used:
            parts.append(f"-{self.thirst_used} thirst")
        if self.cost:
            parts.append(f"${self.cost} paid")
        return ", ".join(parts) if parts else "no change"


def check_can_rest_in_town(character, is_poisoned: bool) -> Optional[str]:
    """Return why the character can't take a full rest, or None if they can."""
    if is_poisoned:
        return (
            "The poison in your blood keeps you tossing and turning. "
            "See Doc Morrison or use antivenom first."
        )
    if character.fatigue <= 0 and character.health >= 100:
        return "You're already well rested."
    if Decimal(str(character.money or 0)) < REST_COST:
        return f"A bed costs ${REST_COST}, and you can't afford it."
    if character.hunger - REST_HUNGER_COST <= CRITICAL_STAT:
        return "You're too hungry to sleep through the night. Eat something first."
    if character.thirst - REST_THIRST_COST <= CRITICAL_STAT:
        return "You're too thirsty to sleep through the night. Drink something first."
    return None


def apply_town_rest(character) -> RestResult:
    """Pay for a bed: fatigue to 0, health to full, at the cost of hunger and thirst.

    Mutates the character; the caller commits. Call ``check_can_rest_in_town`` first.
    """
    result = RestResult(
        fatigue_recovered=character.fatigue,
        health_recovered=100 - character.health,
        cost=REST_COST,
        hunger_used=REST_HUNGER_COST,
        thirst_used=REST_THIRST_COST,
    )
    character.money = Decimal(str(character.money)) - REST_COST
    character.fatigue = 0
    character.health = 100
    character.hunger -= REST_HUNGER_COST
    character.thirst -= REST_THIRST_COST
    return result


def needs_rest(character) -> bool:
    """True if there is anything for a rest to recover."""
    return character.fatigue > 0 or character.health < 100


def apply_camp(character, elapsed_seconds: float) -> RestResult:
    """Apply camp recovery in proportion to how long the player actually rested.

    Breaking camp early recovers proportionally less, so interrupting is never
    better than finishing. Mutates the character; the caller commits.
    """
    fraction = max(0.0, min(1.0, elapsed_seconds / CAMP_SECONDS))
    fatigue = min(character.fatigue, int(CAMP_FATIGUE_RECOVERY * fraction))
    health = min(100 - character.health, int(CAMP_HEALTH_RECOVERY * fraction))
    character.fatigue -= fatigue
    character.health += health
    return RestResult(fatigue_recovered=fatigue, health_recovered=health)
