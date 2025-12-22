"""Tests for the status effects system."""

import pytest
from src.game.status_effects import (
    StatusEffectSystem,
    StatusEffect,
    StatusEffectType,
    reset_status_system,
)


class TestStatusEffectSystem:
    """Test StatusEffectSystem class."""

    def test_system_creation(self):
        """Test creating status effect system."""
        system = StatusEffectSystem()
        assert system is not None

    def test_apply_poison(self):
        """Test applying poison effect."""
        system = StatusEffectSystem()

        message = system.apply_poison(1, severity=1)
        assert message != ""
        assert system.has_effect(1, StatusEffectType.POISONED)

    def test_apply_wound(self):
        """Test applying wound based on damage."""
        system = StatusEffectSystem()

        # Low damage - no wound
        msg = system.apply_wound(1, damage_taken=5)
        assert msg == ""
        assert not system.has_effect(1, StatusEffectType.WOUNDED)

        # Medium damage - mild wound
        msg = system.apply_wound(2, damage_taken=15)
        assert msg != ""
        assert system.has_effect(2, StatusEffectType.WOUNDED)
        effect = system.get_effect(2, StatusEffectType.WOUNDED)
        assert effect.severity == 1

        # High damage - moderate wound
        msg = system.apply_wound(3, damage_taken=25)
        effect = system.get_effect(3, StatusEffectType.WOUNDED)
        assert effect.severity == 2

        # Very high damage - severe wound
        msg = system.apply_wound(4, damage_taken=40)
        effect = system.get_effect(4, StatusEffectType.WOUNDED)
        assert effect.severity == 3

    def test_remove_effect(self):
        """Test removing an effect."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=2)
        assert system.has_effect(1, StatusEffectType.POISONED)

        removed = system.remove_effect(1, StatusEffectType.POISONED)
        assert removed
        assert not system.has_effect(1, StatusEffectType.POISONED)

    def test_remove_nonexistent_effect(self):
        """Test removing effect that doesn't exist."""
        system = StatusEffectSystem()

        removed = system.remove_effect(1, StatusEffectType.POISONED)
        assert not removed

    def test_get_effects(self):
        """Test getting all effects for a character."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=1)
        system.apply_wound(1, damage_taken=20)

        effects = system.get_effects(1)
        assert len(effects) == 2

        types = [e.effect_type for e in effects]
        assert StatusEffectType.POISONED in types
        assert StatusEffectType.WOUNDED in types

    def test_severity_upgrade(self):
        """Test that severity can be upgraded."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=1)
        effect = system.get_effect(1, StatusEffectType.POISONED)
        assert effect.severity == 1

        # Apply worse poison
        msg = system.apply_poison(1, severity=3)
        assert "worsened" in msg.lower()

        effect = system.get_effect(1, StatusEffectType.POISONED)
        assert effect.severity == 3

    def test_no_downgrade(self):
        """Test that severity doesn't downgrade."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=3)

        # Try to apply milder poison
        msg = system.apply_poison(1, severity=1)
        assert msg == ""  # No change message

        effect = system.get_effect(1, StatusEffectType.POISONED)
        assert effect.severity == 3  # Still severe

    def test_process_tick_damage(self):
        """Test tick processing applies damage."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=2)

        results = system.process_tick(1)
        assert len(results) == 1
        assert results[0]["damage"] > 0

    def test_process_tick_expiration(self):
        """Test effects can expire."""
        system = StatusEffectSystem()

        system.apply_effect(1, StatusEffectType.POISONED, severity=1)
        effect = system.get_effect(1, StatusEffectType.POISONED)

        # Set duration very low
        effect.duration = 1

        results = system.process_tick(1)
        assert results[0]["expired"]
        assert not system.has_effect(1, StatusEffectType.POISONED)

    def test_get_combat_penalty(self):
        """Test combat penalty calculation."""
        system = StatusEffectSystem()

        # No effects - no penalty
        penalty = system.get_combat_penalty(1)
        assert penalty == 0

        # Add exhausted effect with combat penalty
        system.apply_effect(1, StatusEffectType.EXHAUSTED, severity=2)

        penalty = system.get_combat_penalty(1)
        assert penalty > 0

    def test_get_movement_penalty(self):
        """Test movement penalty calculation."""
        system = StatusEffectSystem()

        penalty = system.get_movement_penalty(1)
        assert penalty == 0

        system.apply_effect(1, StatusEffectType.WOUNDED, severity=3)

        penalty = system.get_movement_penalty(1)
        assert penalty > 0

    def test_cure_poison(self):
        """Test curing poison."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=2)
        assert system.has_effect(1, StatusEffectType.POISONED)

        cured = system.cure_poison(1)
        assert cured
        assert not system.has_effect(1, StatusEffectType.POISONED)

    def test_heal_wounds(self):
        """Test healing wounds."""
        system = StatusEffectSystem()

        system.apply_wound(1, damage_taken=30)
        assert system.has_effect(1, StatusEffectType.WOUNDED)

        healed = system.heal_wounds(1)
        assert healed
        assert not system.has_effect(1, StatusEffectType.WOUNDED)

    def test_status_display(self):
        """Test status display formatting."""
        system = StatusEffectSystem()

        system.apply_poison(1, severity=2)

        lines = system.get_status_display(1)
        assert len(lines) > 0
        assert any("Poison" in line for line in lines)
        assert any("Moderate" in line for line in lines)

    def test_can_cure_with_item(self):
        """Test checking if item can cure effect."""
        system = StatusEffectSystem()

        # Antivenom cures poison
        assert system.can_cure_with_item(StatusEffectType.POISONED, system.ANTIVENOM_ID)

        # Wrong item doesn't cure
        assert not system.can_cure_with_item(StatusEffectType.POISONED, 999)

    def test_treatment_cost(self):
        """Test treatment costs."""
        system = StatusEffectSystem()

        cost1 = system.get_treatment_cost(StatusEffectType.POISONED, 1)
        cost3 = system.get_treatment_cost(StatusEffectType.POISONED, 3)

        assert cost1 > 0
        assert cost3 > cost1  # More severe = more expensive


class TestStatusEffect:
    """Test StatusEffect dataclass."""

    def test_effect_creation(self):
        """Test creating a status effect."""
        effect = StatusEffect(
            effect_type=StatusEffectType.POISONED,
            severity=2,
            duration=10,
            damage_per_tick=4,
        )

        assert effect.effect_type == StatusEffectType.POISONED
        assert effect.severity == 2
        assert effect.duration == 10
        assert effect.damage_per_tick == 4

    def test_effect_with_modifiers(self):
        """Test effect with stat modifiers."""
        effect = StatusEffect(
            effect_type=StatusEffectType.WOUNDED,
            severity=3,
            duration=-1,
            stat_modifier={"combat_penalty": 10, "movement_penalty": 2},
        )

        assert effect.stat_modifier["combat_penalty"] == 10
        assert effect.stat_modifier["movement_penalty"] == 2


class TestStatusEffectType:
    """Test StatusEffectType enum."""

    def test_all_types_have_values(self):
        """Test all effect types have string values."""
        for effect_type in StatusEffectType:
            assert isinstance(effect_type.value, str)

    def test_effect_values_unique(self):
        """Test effect type values are unique."""
        values = [e.value for e in StatusEffectType]
        assert len(values) == len(set(values))
