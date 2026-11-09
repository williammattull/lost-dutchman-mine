"""Tests for bounty capture and player defeat after combat."""

from decimal import Decimal
from types import SimpleNamespace

from src.commands.combat import _apply_defeat, _record_capture
from src.game.bounty import BountySystem
from src.game.combat import CombatSystem, EnemyType
from src.game.death import RESPAWN_HEALTH
from src.game.status_effects import StatusEffectSystem, StatusEffectType

CHARACTER_ID = 7


def _win_fight(combat: CombatSystem, enemy):
    """Attack until the enemy dies and return the winning CombatResult."""
    combat.start_combat(CHARACTER_ID, enemy)
    for _ in range(500):
        result = combat.player_attack(
            CHARACTER_ID, has_revolver=False, has_ammo=False, weapon_id=None
        )
        if result.enemy_defeated:
            return result
    raise AssertionError("enemy never died")


class TestVictoryResult:
    def test_victory_carries_enemy_name_and_criminal_id(self):
        combat = CombatSystem(seed=1)
        enemy = combat.create_enemy(EnemyType.BANDIT, is_wanted=True)
        enemy.health = 1
        enemy.criminal_id = 42
        enemy.bounty = Decimal("30")

        result = _win_fight(combat, enemy)

        assert result.criminal_id == 42
        assert result.enemy_name == "Bandit"
        assert result.bounty_earned == Decimal("30")

    def test_unwanted_enemy_has_no_bounty(self):
        combat = CombatSystem(seed=1)
        enemy = combat.create_enemy(EnemyType.RATTLESNAKE)
        enemy.health = 1

        result = _win_fight(combat, enemy)

        assert result.bounty_earned is None
        assert result.criminal_id is None


class TestRecordKill:
    def test_record_kill_creates_collectable_bounty(self):
        bounty = BountySystem(seed=1)

        criminal = bounty.record_kill("Bandit", Decimal("20"), CHARACTER_ID)

        assert criminal.is_captured
        assert criminal.captured_by == CHARACTER_ID
        assert bounty.get_total_uncollected(CHARACTER_ID) == Decimal("20")
        assert bounty.collect_bounty(CHARACTER_ID, criminal.id) == Decimal("20")

    def test_record_kill_not_listed_as_wanted(self):
        bounty = BountySystem(seed=1)
        before = len(bounty.get_wanted_list())

        bounty.record_kill("Bandit", Decimal("20"), CHARACTER_ID)

        assert len(bounty.get_wanted_list()) == before

    def test_record_kill_danger_levels(self):
        bounty = BountySystem(seed=1)
        assert bounty.record_kill("A", Decimal("25"), 1).danger_level == 1
        assert bounty.record_kill("B", Decimal("40"), 1).danger_level == 2
        assert bounty.record_kill("C", Decimal("75"), 1).danger_level == 3


class TestRecordCapture:
    def test_poster_criminal_is_captured(self, monkeypatch):
        bounty = BountySystem(seed=1)
        monkeypatch.setattr("src.commands.combat.get_bounty_system", lambda: bounty)
        criminal = bounty.get_wanted_list()[0]
        result = SimpleNamespace(
            bounty_earned=criminal.bounty, criminal_id=criminal.id, enemy_name=criminal.name
        )

        _record_capture(CHARACTER_ID, result)

        assert criminal.is_captured
        assert criminal.captured_by == CHARACTER_ID
        assert bounty.get_total_uncollected(CHARACTER_ID) == criminal.bounty

    def test_random_wanted_bandit_gets_a_record(self, monkeypatch):
        bounty = BountySystem(seed=1)
        monkeypatch.setattr("src.commands.combat.get_bounty_system", lambda: bounty)
        result = SimpleNamespace(
            bounty_earned=Decimal("30"), criminal_id=None, enemy_name="Bandit"
        )

        _record_capture(CHARACTER_ID, result)

        assert bounty.get_total_uncollected(CHARACTER_ID) == Decimal("30")

    def test_no_bounty_records_nothing(self, monkeypatch):
        bounty = BountySystem(seed=1)
        monkeypatch.setattr("src.commands.combat.get_bounty_system", lambda: bounty)
        result = SimpleNamespace(bounty_earned=None, criminal_id=None, enemy_name="Snake")

        _record_capture(CHARACTER_ID, result)

        assert bounty.get_total_uncollected(CHARACTER_ID) == Decimal("0")

    def test_already_captured_criminal_pays_once(self, monkeypatch):
        bounty = BountySystem(seed=1)
        monkeypatch.setattr("src.commands.combat.get_bounty_system", lambda: bounty)
        criminal = bounty.get_wanted_list()[0]
        bounty.capture_criminal(criminal.id, 99)  # another player got there first
        result = SimpleNamespace(
            bounty_earned=criminal.bounty, criminal_id=criminal.id, enemy_name=criminal.name
        )

        _record_capture(CHARACTER_ID, result)

        assert bounty.get_total_uncollected(CHARACTER_ID) == Decimal("0")


class TestDefeat:
    def test_resolve_defeat_ends_combat(self):
        combat = CombatSystem(seed=1)
        combat.start_combat(CHARACTER_ID, combat.create_enemy(EnemyType.BANDIT))

        message = combat.resolve_defeat(CHARACTER_ID)

        assert not combat.is_in_combat(CHARACTER_ID)
        assert "Bandit" in message

    def test_apply_defeat_respawns_at_doctor(self, monkeypatch):
        combat = CombatSystem(seed=1)
        status = StatusEffectSystem()
        monkeypatch.setattr("src.commands.combat.get_combat_system", lambda: combat)
        monkeypatch.setattr("src.game.death.get_combat_system", lambda: combat)
        monkeypatch.setattr("src.game.death.get_status_system", lambda: status)
        combat.start_combat(CHARACTER_ID, combat.create_enemy(EnemyType.RATTLESNAKE))
        status.apply_effect(CHARACTER_ID, StatusEffectType.POISONED, severity=2)
        character = SimpleNamespace(
            id=CHARACTER_ID, health=0, hunger=80, thirst=80, fatigue=10,
            money=Decimal("40.00"), current_room_id=1000,
        )

        message = _apply_defeat(character, CHARACTER_ID)

        assert character.health == RESPAWN_HEALTH
        assert character.current_room_id == status.DOCTOR_ROOM_ID
        assert character.money == Decimal("30.00")
        assert "$10.00" in message
        assert not combat.is_in_combat(CHARACTER_ID)
        assert status.get_effects(CHARACTER_ID) == []


class TestClearEffects:
    def test_clear_effects_removes_everything(self):
        status = StatusEffectSystem()
        status.apply_poison(CHARACTER_ID, severity=1)
        status.apply_wound(CHARACTER_ID, 25)

        status.clear_effects(CHARACTER_ID)

        assert status.get_effects(CHARACTER_ID) == []

    def test_clear_effects_unknown_character_is_safe(self):
        StatusEffectSystem().clear_effects(12345)
