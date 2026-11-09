"""Tests for the shared death penalty."""

from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.game.combat import CombatSystem, EnemyType
from src.game.death import (
    RESPAWN_HEALTH,
    apply_death,
    calculate_gold_loss,
)
from src.game.status_effects import StatusEffectSystem, StatusEffectType

CHARACTER_ID = 3


def make_character(**overrides):
    values = dict(
        id=CHARACTER_ID, health=0, hunger=80, thirst=80, fatigue=10,
        money=Decimal("100.00"), bank_balance=Decimal("500.00"), current_room_id=1200,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


class TestGoldLoss:
    @pytest.mark.parametrize(
        "money,expected",
        [
            ("100.00", "25.00"),
            ("50.00", "12.50"),
            ("0.03", "0.00"),
            ("10.07", "2.51"),  # 2.5175 rounds down, never up
            ("0.00", "0.00"),
        ],
    )
    def test_loses_a_quarter_rounded_down(self, money, expected):
        assert calculate_gold_loss(Decimal(money)) == Decimal(expected)

    def test_none_money_is_safe(self):
        assert calculate_gold_loss(None) == Decimal("0.00")


class TestApplyDeath:
    def setup_method(self):
        self.status = StatusEffectSystem()
        self.combat = CombatSystem(seed=1)

    def die(self, character):
        return apply_death(character, self.status, self.combat)

    def test_gold_lost_and_bank_untouched(self):
        character = make_character()

        result = self.die(character)

        assert result.gold_lost == Decimal("25.00")
        assert character.money == Decimal("75.00")
        assert character.bank_balance == Decimal("500.00")

    def test_broke_player_loses_nothing(self):
        character = make_character(money=Decimal("0.00"))

        result = self.die(character)

        assert result.gold_lost == Decimal("0.00")
        assert character.money == Decimal("0.00")
        assert "no gold to lose" in result.summary()

    def test_respawns_at_doctor_with_low_health(self):
        character = make_character()

        result = self.die(character)

        assert character.health == RESPAWN_HEALTH
        assert character.current_room_id == self.status.DOCTOR_ROOM_ID
        assert result.respawn_room_id == self.status.DOCTOR_ROOM_ID

    def test_starved_player_is_not_left_to_die_again(self):
        character = make_character(hunger=0, thirst=0, fatigue=100)

        self.die(character)

        assert character.hunger >= 50
        assert character.thirst >= 50
        assert character.fatigue <= 50

    def test_healthy_stats_are_not_reduced(self):
        character = make_character(hunger=90, thirst=95, fatigue=5)

        self.die(character)

        assert (character.hunger, character.thirst, character.fatigue) == (90, 95, 5)

    def test_clears_status_effects_and_combat(self):
        character = make_character()
        self.status.apply_poison(CHARACTER_ID, severity=3)
        self.combat.start_combat(CHARACTER_ID, self.combat.create_enemy(EnemyType.BANDIT))

        self.die(character)

        assert self.status.get_effects(CHARACTER_ID) == []
        assert not self.combat.is_in_combat(CHARACTER_ID)

    def test_summary_mentions_gold_lost(self):
        result = self.die(make_character())
        assert "$25.00" in result.summary()


class FakeConn:
    def __init__(self, character_id):
        self.character_id = character_id
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)


class FakeScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, character):
        self.character = character
        self.committed = False

    async def execute(self, *args, **kwargs):
        return FakeScalarResult(self.character)

    async def commit(self):
        self.committed = True


class FakeDatabase:
    def __init__(self, session):
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


class FakeRoomManager:
    async def get_room(self, session, room_id):
        return None


class FakeManager:
    def __init__(self, conns):
        self._conns = conns

    def get_playing_connections(self):
        return self._conns

    async def broadcast(self, message):
        pass


async def test_survival_tick_death_applies_penalty(monkeypatch):
    """A starvation death on the survival tick costs gold and wakes at the doctor."""
    from src.server import game_loop
    from src.game.status_effects import get_status_system

    character = make_character(health=1, hunger=0, thirst=0, fatigue=100)
    conn = FakeConn(CHARACTER_ID)
    session = FakeSession(character)
    monkeypatch.setattr(game_loop, "get_connection_manager", lambda: FakeManager([conn]))
    monkeypatch.setattr(game_loop, "get_database", lambda: FakeDatabase(session))
    monkeypatch.setattr(game_loop, "get_room_manager", lambda: FakeRoomManager())

    await game_loop.survival_tick()

    assert session.committed
    assert character.health == RESPAWN_HEALTH
    assert character.current_room_id == get_status_system().DOCTOR_ROOM_ID
    assert character.money == Decimal("75.00")
    assert any("You have died" in line for line in conn.sent)
    assert any("$25.00" in line for line in conn.sent)
