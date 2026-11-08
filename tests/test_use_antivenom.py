"""Tests for the `use antivenom` command."""

from contextlib import asynccontextmanager

import pytest
from sqlalchemy import select

from src.commands.inventory import cmd_use
from src.database.models import Character, CharacterInventory, ItemDefinition, Player
from src.game.status_effects import (
    StatusEffectSystem,
    StatusEffectType,
)
from src.server.command_parser import ParsedCommand

ANTIVENOM_ID = StatusEffectSystem.ANTIVENOM_ID


class FakeConn:
    """Minimal stand-in for ClientConnection that records output."""

    def __init__(self, character_id: int):
        self.character_id = character_id
        self.sent: list[str] = []

    async def send(self, message: str, newline: bool = True) -> None:
        self.sent.append(message)


class FakeDatabase:
    """Hands out the test session the way Database.session() does."""

    def __init__(self, session):
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


@pytest.fixture
async def setup(db_session, monkeypatch):
    status = StatusEffectSystem()
    monkeypatch.setattr("src.commands.inventory.get_status_system", lambda: status)
    monkeypatch.setattr(
        "src.commands.inventory.get_database", lambda: FakeDatabase(db_session)
    )

    db_session.add(Player(id=1, username="tester", password_hash="x"))
    db_session.add(Character(id=1, player_id=1, name="Tester"))
    db_session.add(
        ItemDefinition(
            id=ANTIVENOM_ID, name="Antivenom", category="misc", is_stackable=True
        )
    )
    db_session.add(
        CharacterInventory(character_id=1, item_definition_id=ANTIVENOM_ID, quantity=2)
    )
    await db_session.commit()
    return status, db_session, FakeConn(character_id=1)


async def _use(conn):
    await cmd_use(
        conn,
        ParsedCommand(
            verb="use", args=["antivenom"], raw_args="antivenom", original="use antivenom"
        ),
    )


async def _quantity(session) -> int:
    result = await session.execute(
        select(CharacterInventory).where(
            CharacterInventory.item_definition_id == ANTIVENOM_ID
        )
    )
    row = result.scalar_one_or_none()
    return row.quantity if row else 0


async def test_antivenom_cures_poison_and_is_consumed(setup):
    status, session, conn = setup
    status.apply_poison(1, severity=2)

    await _use(conn)

    assert not status.has_effect(1, StatusEffectType.POISONED)
    assert await _quantity(session) == 1
    assert any("burning sensation fades" in line for line in conn.sent)


async def test_antivenom_not_wasted_when_not_poisoned(setup):
    status, session, conn = setup

    await _use(conn)

    assert await _quantity(session) == 2
    assert any("aren't poisoned" in line for line in conn.sent)


async def test_antivenom_leaves_wounds_alone(setup):
    status, session, conn = setup
    status.apply_poison(1, severity=1)
    status.apply_wound(1, 25)

    await _use(conn)

    assert not status.has_effect(1, StatusEffectType.POISONED)
    assert status.has_effect(1, StatusEffectType.WOUNDED)
