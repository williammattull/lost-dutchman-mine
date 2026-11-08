"""Status effects system for Lost Dutchman Mine MUD."""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class StatusEffectType(Enum):
    """Types of status effects."""
    POISONED = "poisoned"
    WOUNDED = "wounded"
    EXHAUSTED = "exhausted"
    DEHYDRATED = "dehydrated"
    STARVING = "starving"


@dataclass
class StatusEffect:
    """Represents an active status effect."""
    effect_type: StatusEffectType
    severity: int  # 1-3 (mild, moderate, severe)
    duration: int  # Game ticks remaining (-1 for permanent until cured)
    damage_per_tick: int = 0
    stat_modifier: Dict[str, int] = None

    def __post_init__(self):
        if self.stat_modifier is None:
            self.stat_modifier = {}


class StatusEffectSystem:
    """Manages status effects on characters."""

    # Effect definitions
    EFFECT_DEFINITIONS: Dict[StatusEffectType, Dict[str, Any]] = {
        StatusEffectType.POISONED: {
            "name": "Poisoned",
            "description": "Venom courses through your veins",
            "damage_per_tick": {1: 2, 2: 4, 3: 6},
            "duration": {1: 10, 2: 15, 3: 20},
            "cure_item": 81,  # Antivenom
            "cure_npc": "doctor",
            "messages": {
                1: "You feel slightly nauseous from the poison.",
                2: "The poison burns in your blood. You need treatment!",
                3: "The venom is killing you! Seek help immediately!",
            },
        },
        StatusEffectType.WOUNDED: {
            "name": "Wounded",
            "description": "You have sustained injuries",
            "damage_per_tick": {1: 0, 2: 1, 3: 2},
            "duration": {1: -1, 2: -1, 3: -1},  # Permanent until healed
            "cure_npc": "doctor",
            "stat_modifiers": {
                1: {},
                2: {"movement_penalty": 1},
                3: {"movement_penalty": 2, "combat_penalty": 10},
            },
            "messages": {
                1: "You have minor scrapes and bruises.",
                2: "Your wounds ache with every movement.",
                3: "You're badly hurt and bleeding. See a doctor!",
            },
        },
        StatusEffectType.EXHAUSTED: {
            "name": "Exhausted",
            "description": "You are completely worn out",
            "damage_per_tick": {1: 0, 2: 0, 3: 1},
            "duration": {1: -1, 2: -1, 3: -1},
            "cure_action": "sleep",
            "stat_modifiers": {
                1: {"combat_penalty": 5},
                2: {"combat_penalty": 15, "movement_penalty": 1},
                3: {"combat_penalty": 25, "movement_penalty": 2},
            },
            "messages": {
                1: "You're feeling tired.",
                2: "Exhaustion weighs heavily on you.",
                3: "You can barely keep your eyes open!",
            },
        },
    }

    # Antivenom item ID
    ANTIVENOM_ID = 81

    # Doctor room ID
    DOCTOR_ROOM_ID = 9

    # Treatment costs
    TREATMENT_COSTS: Dict[StatusEffectType, Dict[int, int]] = {
        StatusEffectType.POISONED: {1: 5, 2: 10, 3: 20},
        StatusEffectType.WOUNDED: {1: 3, 2: 8, 3: 15},
    }

    def __init__(self):
        """Initialize status effect system."""
        # Track active effects per character: character_id -> list of StatusEffect
        self.active_effects: Dict[int, List[StatusEffect]] = {}

    def apply_effect(
        self,
        character_id: int,
        effect_type: StatusEffectType,
        severity: int = 1,
    ) -> str:
        """Apply a status effect to a character."""
        severity = max(1, min(3, severity))  # Clamp to 1-3

        definition = self.EFFECT_DEFINITIONS.get(effect_type)
        if not definition:
            return ""

        # Check if character already has this effect
        if character_id not in self.active_effects:
            self.active_effects[character_id] = []

        existing = None
        for effect in self.active_effects[character_id]:
            if effect.effect_type == effect_type:
                existing = effect
                break

        if existing:
            # Upgrade severity if new is worse
            if severity > existing.severity:
                existing.severity = severity
                existing.duration = definition["duration"].get(severity, 10)
                existing.damage_per_tick = definition["damage_per_tick"].get(severity, 0)
                return f"Your {definition['name'].lower()} condition has worsened!"
            return ""

        # Create new effect
        effect = StatusEffect(
            effect_type=effect_type,
            severity=severity,
            duration=definition["duration"].get(severity, 10),
            damage_per_tick=definition["damage_per_tick"].get(severity, 0),
            stat_modifier=definition.get("stat_modifiers", {}).get(severity, {}),
        )

        self.active_effects[character_id].append(effect)
        return definition["messages"].get(severity, f"You are now {definition['name'].lower()}.")

    def remove_effect(
        self,
        character_id: int,
        effect_type: StatusEffectType,
    ) -> bool:
        """Remove a status effect from a character."""
        if character_id not in self.active_effects:
            return False

        for i, effect in enumerate(self.active_effects[character_id]):
            if effect.effect_type == effect_type:
                self.active_effects[character_id].pop(i)
                return True

        return False

    def clear_effects(self, character_id: int) -> None:
        """Remove all status effects from a character."""
        self.active_effects.pop(character_id, None)

    def get_effects(self, character_id: int) -> List[StatusEffect]:
        """Get all active effects for a character."""
        return self.active_effects.get(character_id, [])

    def has_effect(self, character_id: int, effect_type: StatusEffectType) -> bool:
        """Check if character has a specific effect."""
        for effect in self.active_effects.get(character_id, []):
            if effect.effect_type == effect_type:
                return True
        return False

    def get_effect(
        self,
        character_id: int,
        effect_type: StatusEffectType,
    ) -> Optional[StatusEffect]:
        """Get a specific effect if active."""
        for effect in self.active_effects.get(character_id, []):
            if effect.effect_type == effect_type:
                return effect
        return None

    def process_tick(self, character_id: int) -> List[Dict[str, Any]]:
        """Process effects for one game tick. Returns list of effect results."""
        results = []

        if character_id not in self.active_effects:
            return results

        effects_to_remove = []

        for effect in self.active_effects[character_id]:
            definition = self.EFFECT_DEFINITIONS.get(effect.effect_type)
            if not definition:
                continue

            result = {
                "effect_type": effect.effect_type,
                "damage": effect.damage_per_tick,
                "message": None,
                "expired": False,
            }

            # Apply tick damage
            if effect.damage_per_tick > 0:
                result["message"] = f"The {definition['name'].lower()} deals {effect.damage_per_tick} damage!"

            # Decrease duration
            if effect.duration > 0:
                effect.duration -= 1
                if effect.duration == 0:
                    result["expired"] = True
                    result["message"] = f"The {definition['name'].lower()} effect has worn off."
                    effects_to_remove.append(effect)

            results.append(result)

        # Remove expired effects
        for effect in effects_to_remove:
            self.active_effects[character_id].remove(effect)

        return results

    def get_status_display(self, character_id: int) -> List[str]:
        """Get display strings for active effects."""
        lines = []

        for effect in self.active_effects.get(character_id, []):
            definition = self.EFFECT_DEFINITIONS.get(effect.effect_type)
            if not definition:
                continue

            severity_text = ["Mild", "Moderate", "Severe"][effect.severity - 1]
            lines.append(f"  {definition['name']} ({severity_text})")

            message = definition["messages"].get(effect.severity)
            if message:
                lines.append(f"    {message}")

        return lines

    def get_combat_penalty(self, character_id: int) -> int:
        """Get total combat penalty from effects."""
        penalty = 0

        for effect in self.active_effects.get(character_id, []):
            penalty += effect.stat_modifier.get("combat_penalty", 0)

        return penalty

    def get_movement_penalty(self, character_id: int) -> int:
        """Get total movement penalty from effects."""
        penalty = 0

        for effect in self.active_effects.get(character_id, []):
            penalty += effect.stat_modifier.get("movement_penalty", 0)

        return penalty

    def can_cure_with_item(
        self,
        effect_type: StatusEffectType,
        item_id: int,
    ) -> bool:
        """Check if an item can cure an effect."""
        definition = self.EFFECT_DEFINITIONS.get(effect_type)
        if not definition:
            return False

        return definition.get("cure_item") == item_id

    def get_treatment_cost(
        self,
        effect_type: StatusEffectType,
        severity: int,
    ) -> int:
        """Get doctor treatment cost for an effect."""
        costs = self.TREATMENT_COSTS.get(effect_type, {})
        return costs.get(severity, 10)

    def apply_poison(self, character_id: int, severity: int = 1) -> str:
        """Convenience method to apply poison."""
        return self.apply_effect(character_id, StatusEffectType.POISONED, severity)

    def apply_wound(self, character_id: int, damage_taken: int) -> str:
        """Apply wound based on damage taken."""
        if damage_taken < 10:
            return ""
        elif damage_taken < 20:
            return self.apply_effect(character_id, StatusEffectType.WOUNDED, 1)
        elif damage_taken < 35:
            return self.apply_effect(character_id, StatusEffectType.WOUNDED, 2)
        else:
            return self.apply_effect(character_id, StatusEffectType.WOUNDED, 3)

    def cure_poison(self, character_id: int) -> bool:
        """Cure poison effect."""
        return self.remove_effect(character_id, StatusEffectType.POISONED)

    def heal_wounds(self, character_id: int) -> bool:
        """Heal wound effect."""
        return self.remove_effect(character_id, StatusEffectType.WOUNDED)


# Singleton instance
_status_system: Optional[StatusEffectSystem] = None


def get_status_system() -> StatusEffectSystem:
    """Get or create the status effect system singleton."""
    global _status_system
    if _status_system is None:
        _status_system = StatusEffectSystem()
    return _status_system


def reset_status_system() -> StatusEffectSystem:
    """Reset status effect system (for testing)."""
    global _status_system
    _status_system = StatusEffectSystem()
    return _status_system
