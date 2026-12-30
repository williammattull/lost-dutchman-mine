"""Combat system for Lost Dutchman Mine MUD."""

import logging
import random
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class EnemyType(Enum):
    """Types of enemies in the game."""
    RATTLESNAKE = "rattlesnake"
    BANDIT = "bandit"
    CLAIM_JUMPER = "claim_jumper"
    HOSTILE_PROSPECTOR = "hostile_prospector"


class CombatState(Enum):
    """States of combat."""
    NONE = "none"
    INITIATIVE = "initiative"
    PLAYER_TURN = "player_turn"
    ENEMY_TURN = "enemy_turn"
    VICTORY = "victory"
    DEFEAT = "defeat"
    FLED = "fled"


@dataclass
class Enemy:
    """Represents an enemy in combat."""
    enemy_type: EnemyType
    name: str
    health: int
    max_health: int
    damage_min: int
    damage_max: int
    accuracy: int  # 0-100
    dodge: int  # 0-100
    loot: List[Dict[str, Any]] = field(default_factory=list)
    bounty: Optional[Decimal] = None
    is_wanted: bool = False
    poison_chance: int = 0  # 0-100, only for snakes
    criminal_id: Optional[int] = None  # Set when spawned from a wanted poster
    job_id: Optional[str] = None  # Set when part of a trap from the notice board
    followers: int = 0  # Enemies who step in, one by one, when this one falls

    def is_alive(self) -> bool:
        """Check if enemy is still alive."""
        return self.health > 0

    def take_damage(self, amount: int) -> int:
        """Apply damage to enemy. Returns actual damage taken."""
        actual = min(amount, self.health)
        self.health -= actual
        return actual

    def roll_damage(self, rng: random.Random) -> int:
        """Roll damage for an attack."""
        return rng.randint(self.damage_min, self.damage_max)


@dataclass
class CombatResult:
    """Result of a combat action."""
    success: bool
    message: str
    damage_dealt: int = 0
    damage_taken: int = 0
    enemy_defeated: bool = False
    player_defeated: bool = False
    fled: bool = False
    loot: List[Dict[str, Any]] = field(default_factory=list)
    bounty_earned: Optional[Decimal] = None
    poison_applied: bool = False
    status_effect: Optional[str] = None
    enemy_name: Optional[str] = None
    criminal_id: Optional[int] = None


class CombatSystem:
    """Manages combat encounters."""

    # Enemy definitions
    ENEMY_STATS: Dict[EnemyType, Dict[str, Any]] = {
        EnemyType.RATTLESNAKE: {
            "name": "Rattlesnake",
            "health": 15,
            "damage_min": 5,
            "damage_max": 12,
            "accuracy": 70,
            "dodge": 40,
            "poison_chance": 60,
            "loot": [
                {"item_id": 36, "name": "Snake Meat", "chance": 80, "quantity": 1},
            ],
        },
        EnemyType.BANDIT: {
            "name": "Bandit",
            "health": 40,
            "damage_min": 8,
            "damage_max": 18,
            "accuracy": 60,
            "dodge": 25,
            "loot": [
                {"item_id": 76, "name": "Stolen Goods", "chance": 50, "quantity": 1},
            ],
            "bounty_range": (15, 35),
        },
        EnemyType.CLAIM_JUMPER: {
            "name": "Claim Jumper",
            "health": 35,
            "damage_min": 10,
            "damage_max": 20,
            "accuracy": 55,
            "dodge": 20,
            "loot": [
                {"item_id": 50, "name": "Gold Nugget", "chance": 40, "quantity": 1},
            ],
            "bounty_range": (20, 40),
        },
        EnemyType.HOSTILE_PROSPECTOR: {
            "name": "Hostile Prospector",
            "health": 30,
            "damage_min": 6,
            "damage_max": 14,
            "accuracy": 50,
            "dodge": 15,
            "loot": [
                {"item_id": 51, "name": "Gold Dust", "chance": 60, "quantity": 1},
                {"item_id": 2, "name": "Pickaxe", "chance": 20, "quantity": 1},
            ],
        },
    }

    # Encounter chances by terrain (percentage)
    ENCOUNTER_CHANCES: Dict[str, Dict[EnemyType, int]] = {
        "desert": {
            EnemyType.RATTLESNAKE: 15,
            EnemyType.BANDIT: 5,
            EnemyType.HOSTILE_PROSPECTOR: 3,
        },
        "mountain": {
            EnemyType.RATTLESNAKE: 10,
            EnemyType.CLAIM_JUMPER: 8,
            EnemyType.HOSTILE_PROSPECTOR: 5,
        },
        "river": {
            EnemyType.RATTLESNAKE: 8,
            EnemyType.BANDIT: 3,
        },
        "road": {
            EnemyType.BANDIT: 10,
            EnemyType.RATTLESNAKE: 5,
        },
        "cave": {
            EnemyType.RATTLESNAKE: 12,
            EnemyType.CLAIM_JUMPER: 10,
        },
        "mine": {
            EnemyType.CLAIM_JUMPER: 15,
            EnemyType.HOSTILE_PROSPECTOR: 8,
        },
    }

    # Night multiplier for encounter chances
    NIGHT_ENCOUNTER_MULTIPLIER = 1.5

    # Flee chance based on enemy type (percentage)
    FLEE_CHANCES: Dict[EnemyType, int] = {
        EnemyType.RATTLESNAKE: 70,
        EnemyType.BANDIT: 50,
        EnemyType.CLAIM_JUMPER: 55,
        EnemyType.HOSTILE_PROSPECTOR: 60,
    }

    # Weapon IDs and their damage bonuses
    WEAPON_DAMAGE: Dict[int, int] = {
        20: 15,  # Colt Revolver
        21: 10,  # Hunting Knife
        2: 5,   # Pickaxe (improvised)
    }
    WEAPON_NAMES: Dict[int, str] = {21: "knife", 2: "pickaxe"}

    REVOLVER_ID = 20
    AMMUNITION_ID = 25

    def __init__(self, seed: Optional[int] = None):
        """Initialize combat system."""
        self.rng = random.Random(seed)
        self.active_combats: Dict[int, Dict[str, Any]] = {}  # character_id -> combat state

    def create_enemy(self, enemy_type: EnemyType, is_wanted: bool = False) -> Enemy:
        """Create an enemy instance."""
        stats = self.ENEMY_STATS[enemy_type]

        bounty = None
        if "bounty_range" in stats and is_wanted:
            bounty = Decimal(str(self.rng.randint(*stats["bounty_range"])))

        return Enemy(
            enemy_type=enemy_type,
            name=stats["name"],
            health=stats["health"],
            max_health=stats["health"],
            damage_min=stats["damage_min"],
            damage_max=stats["damage_max"],
            accuracy=stats["accuracy"],
            dodge=stats["dodge"],
            loot=stats.get("loot", []),
            bounty=bounty,
            is_wanted=is_wanted,
            poison_chance=stats.get("poison_chance", 0),
        )

    def check_encounter(
        self,
        terrain: str,
        is_night: bool = False,
    ) -> Optional[EnemyType]:
        """Check if a random encounter occurs."""
        chances = self.ENCOUNTER_CHANCES.get(terrain, {})

        for enemy_type, base_chance in chances.items():
            chance = base_chance
            if is_night:
                chance = int(chance * self.NIGHT_ENCOUNTER_MULTIPLIER)

            if self.rng.randint(1, 100) <= chance:
                return enemy_type

        return None

    def start_combat(
        self,
        character_id: int,
        enemy: Enemy,
    ) -> str:
        """Start a combat encounter."""
        self.active_combats[character_id] = {
            "enemy": enemy,
            "state": CombatState.PLAYER_TURN,
            "rounds": 0,
        }

        return self._get_encounter_message(enemy)

    def _get_encounter_message(self, enemy: Enemy) -> str:
        """Get the encounter start message."""
        messages = {
            EnemyType.RATTLESNAKE: (
                "A rattlesnake slithers into your path, its rattle buzzing a deadly warning!"
            ),
            EnemyType.BANDIT: (
                f"A masked bandit steps out from behind a rock, weapon drawn! "
                f"'Your money or your life, stranger!'"
            ),
            EnemyType.CLAIM_JUMPER: (
                "A rough-looking claim jumper blocks your way, pickaxe raised threateningly!"
            ),
            EnemyType.HOSTILE_PROSPECTOR: (
                "A wild-eyed prospector accuses you of trespassing on his claim and attacks!"
            ),
        }

        msg = messages.get(enemy.enemy_type, f"A {enemy.name} attacks!")

        if enemy.is_wanted:
            msg += f"\n[WANTED: This outlaw has a ${enemy.bounty} bounty!]"

        return msg

    def is_in_combat(self, character_id: int) -> bool:
        """Check if character is in active combat."""
        return character_id in self.active_combats

    def get_combat_state(self, character_id: int) -> Optional[Dict[str, Any]]:
        """Get current combat state for a character."""
        return self.active_combats.get(character_id)

    def player_attack(
        self,
        character_id: int,
        has_revolver: bool = False,
        has_ammo: bool = False,
        weapon_id: Optional[int] = None,
    ) -> CombatResult:
        """Process player attack action."""
        combat = self.active_combats.get(character_id)
        if not combat:
            return CombatResult(
                success=False,
                message="You're not in combat!",
            )

        enemy = combat["enemy"]
        combat["rounds"] += 1

        # Calculate player damage
        base_damage = 5  # Unarmed
        weapon_name = "fists"
        uses_ammo = False

        if has_revolver and has_ammo:
            base_damage = self.WEAPON_DAMAGE.get(self.REVOLVER_ID, 15)
            weapon_name = "revolver"
            uses_ammo = True
        elif weapon_id and weapon_id in self.WEAPON_DAMAGE:
            base_damage = self.WEAPON_DAMAGE[weapon_id]
            weapon_name = self.WEAPON_NAMES.get(weapon_id, "weapon")

        # Roll to hit
        hit_chance = 70  # Base hit chance
        if has_revolver and has_ammo:
            hit_chance = 85

        hit_roll = self.rng.randint(1, 100)
        dodge_roll = self.rng.randint(1, 100)

        if hit_roll > hit_chance or dodge_roll <= enemy.dodge:
            # Miss
            message = f"You swing your {weapon_name} but miss the {enemy.name}!"
            if uses_ammo:
                message = f"You fire your {weapon_name} but the shot goes wide!"

            # Enemy counterattack
            counter_result = self._enemy_attack(character_id)
            if counter_result.damage_taken > 0:
                message += f"\n{counter_result.message}"

            return CombatResult(
                success=False,
                message=message,
                damage_taken=counter_result.damage_taken,
                player_defeated=counter_result.player_defeated,
                poison_applied=counter_result.poison_applied,
                status_effect=counter_result.status_effect,
            )

        # Hit! Calculate damage with some variance
        damage = base_damage + self.rng.randint(-2, 5)
        damage = max(1, damage)

        actual_damage = enemy.take_damage(damage)

        if uses_ammo:
            message = f"BANG! Your shot hits the {enemy.name} for {actual_damage} damage!"
        else:
            message = f"You strike the {enemy.name} with your {weapon_name} for {actual_damage} damage!"

        # Check if enemy defeated
        if not enemy.is_alive():
            return self._handle_victory(character_id, message)

        message += f" [{enemy.name}: {enemy.health}/{enemy.max_health} HP]"

        # Enemy counterattack
        counter_result = self._enemy_attack(character_id)
        if counter_result.damage_taken > 0:
            message += f"\n{counter_result.message}"

        return CombatResult(
            success=True,
            message=message,
            damage_dealt=actual_damage,
            damage_taken=counter_result.damage_taken,
            player_defeated=counter_result.player_defeated,
            poison_applied=counter_result.poison_applied,
            status_effect=counter_result.status_effect,
        )

    def _enemy_attack(self, character_id: int) -> CombatResult:
        """Process enemy attack."""
        combat = self.active_combats.get(character_id)
        if not combat:
            return CombatResult(success=False, message="")

        enemy = combat["enemy"]

        # Roll to hit
        hit_roll = self.rng.randint(1, 100)
        if hit_roll > enemy.accuracy:
            return CombatResult(
                success=False,
                message=f"The {enemy.name} attacks but misses!",
            )

        # Calculate damage
        damage = enemy.roll_damage(self.rng)

        # Check for poison (snakes)
        poison_applied = False
        status_effect = None
        if enemy.poison_chance > 0:
            poison_roll = self.rng.randint(1, 100)
            if poison_roll <= enemy.poison_chance:
                poison_applied = True
                status_effect = "poisoned"

        message = f"The {enemy.name} strikes you for {damage} damage!"
        if poison_applied:
            message += " You feel venom coursing through your veins!"

        return CombatResult(
            success=True,
            message=message,
            damage_taken=damage,
            poison_applied=poison_applied,
            status_effect=status_effect,
        )

    def _handle_victory(self, character_id: int, base_message: str) -> CombatResult:
        """Handle combat victory."""
        combat = self.active_combats.get(character_id)
        if not combat:
            return CombatResult(success=True, message=base_message)

        enemy = combat["enemy"]

        message = base_message + f"\n\nYou have defeated the {enemy.name}!"

        # Generate loot
        loot = []
        for item in enemy.loot:
            if self.rng.randint(1, 100) <= item["chance"]:
                loot.append({
                    "item_id": item["item_id"],
                    "name": item["name"],
                    "quantity": item["quantity"],
                })

        if loot:
            loot_names = [f"{l['name']}" + (f" x{l['quantity']}" if l["quantity"] > 1 else "") for l in loot]
            message += f"\nYou find: {', '.join(loot_names)}"

        bounty = None
        if enemy.is_wanted and enemy.bounty:
            bounty = enemy.bounty
            message += f"\nThis outlaw was wanted! Collect the ${bounty} bounty at the Sheriff's office."

        # Clean up combat
        del self.active_combats[character_id]

        return CombatResult(
            success=True,
            message=message,
            enemy_defeated=True,
            loot=loot,
            bounty_earned=bounty,
            enemy_name=enemy.name,
            criminal_id=enemy.criminal_id,
        )

    def player_flee(self, character_id: int) -> CombatResult:
        """Attempt to flee from combat."""
        combat = self.active_combats.get(character_id)
        if not combat:
            return CombatResult(
                success=False,
                message="You're not in combat!",
            )

        enemy = combat["enemy"]
        flee_chance = self.FLEE_CHANCES.get(enemy.enemy_type, 50)

        flee_roll = self.rng.randint(1, 100)

        if flee_roll <= flee_chance:
            # Successful flee
            del self.active_combats[character_id]
            return CombatResult(
                success=True,
                message=f"You manage to escape from the {enemy.name}!",
                fled=True,
            )

        # Failed to flee - enemy gets a free attack
        message = f"You try to run but the {enemy.name} blocks your escape!"

        counter_result = self._enemy_attack(character_id)
        if counter_result.damage_taken > 0:
            message += f"\n{counter_result.message}"

        return CombatResult(
            success=False,
            message=message,
            damage_taken=counter_result.damage_taken,
            player_defeated=counter_result.player_defeated,
            poison_applied=counter_result.poison_applied,
            status_effect=counter_result.status_effect,
        )

    def resolve_defeat(self, character_id: int) -> str:
        """End combat after the player is defeated. Returns the defeat message."""
        enemy_name = "your attacker"
        combat = self.active_combats.get(character_id)
        if combat:
            enemy_name = f"the {combat['enemy'].name}"
        self.end_combat(character_id)
        return (
            f"You collapse as {enemy_name} strikes you down. "
            "Everything goes black..."
        )

    def end_combat(self, character_id: int) -> None:
        """Force end combat (e.g., on disconnect)."""
        if character_id in self.active_combats:
            del self.active_combats[character_id]


# Singleton instance
_combat_system: Optional[CombatSystem] = None


def get_combat_system() -> CombatSystem:
    """Get or create the combat system singleton."""
    global _combat_system
    if _combat_system is None:
        _combat_system = CombatSystem()
    return _combat_system


def reset_combat_system(seed: Optional[int] = None) -> CombatSystem:
    """Reset combat system (for testing)."""
    global _combat_system
    _combat_system = CombatSystem(seed=seed)
    return _combat_system
