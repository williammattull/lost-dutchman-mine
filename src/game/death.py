"""Death handling shared by every way a player can die.

Combat defeat, starvation, dehydration, poison and mining cave-ins all use
``apply_death`` so there is one consistent rule:

- The player loses a share of the gold they are carrying. Banked gold is safe.
- They wake up at Doc Morrison's office with low health.
- Status effects and any active combat are cleared.
- A stake at the Lost Dutchman that isn't registered yet is lost.
- Items and equipment are kept.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Optional

from src.game.combat import CombatSystem, get_combat_system
from src.game.status_effects import StatusEffectSystem, get_status_system

# Share of gold on hand lost on death (bank balance is never touched)
DEATH_GOLD_LOSS_RATE = Decimal("0.25")

# Stats a character wakes up with. Hunger and thirst are raised to at least
# the minimums so a starvation death does not kill them again immediately,
# and fatigue is capped so they are not too exhausted to leave the doctor.
RESPAWN_HEALTH = 25
RESPAWN_MIN_HUNGER = 50
RESPAWN_MIN_THIRST = 50
RESPAWN_MAX_FATIGUE = 50

CENT = Decimal("0.01")


@dataclass
class DeathResult:
    """What happened to a player who died."""
    gold_lost: Decimal
    respawn_room_id: int
    stake_lost: bool = False

    def summary(self) -> str:
        """Player-facing description of the cost of dying."""
        if self.gold_lost > 0:
            text = f"You wake up at Doc Morrison's office, ${self.gold_lost} poorer."
        else:
            text = "You wake up at Doc Morrison's office. You had no gold to lose."
        if self.stake_lost:
            text += (
                "\nYour stake at the Lost Dutchman is lost! "
                "You'll have to go back and claim it again."
            )
        return text


def calculate_gold_loss(money) -> Decimal:
    """Gold lost on death: 25% of gold on hand, rounded down to the cent."""
    amount = Decimal(str(money or 0))
    if amount <= 0:
        return Decimal("0.00")
    return (amount * DEATH_GOLD_LOSS_RATE).quantize(CENT, rounding=ROUND_DOWN)


def apply_death(
    character,
    status_system: Optional[StatusEffectSystem] = None,
    combat_system: Optional[CombatSystem] = None,
) -> DeathResult:
    """Apply the death penalty and respawn to a character.

    Mutates the character; the caller is responsible for committing.
    """
    status_system = status_system or get_status_system()
    combat_system = combat_system or get_combat_system()

    gold_lost = calculate_gold_loss(character.money)
    character.money = Decimal(str(character.money or 0)) - gold_lost
    character.deaths = (getattr(character, "deaths", 0) or 0) + 1

    character.health = RESPAWN_HEALTH
    character.hunger = max(character.hunger, RESPAWN_MIN_HUNGER)
    character.thirst = max(character.thirst, RESPAWN_MIN_THIRST)
    character.fatigue = min(character.fatigue, RESPAWN_MAX_FATIGUE)
    character.current_room_id = status_system.DOCTOR_ROOM_ID

    stake_lost = bool(getattr(character, "claim_staked", False))
    character.claim_staked = False

    status_system.clear_effects(character.id)
    combat_system.end_combat(character.id)

    return DeathResult(
        gold_lost=gold_lost,
        respawn_room_id=character.current_room_id,
        stake_lost=stake_lost,
    )
