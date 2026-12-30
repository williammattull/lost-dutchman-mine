"""Staking and registering the Lost Dutchman: winning the game."""

from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import pytest

from src.commands import basic, quest as quest_commands
from src.database.models import (
    Character, CharacterInventory, ItemDefinition, Player, Room,
)
from src.game import claim, quest
from src.game.combat import CombatSystem
from src.game.death import apply_death
from src.game.status_effects import StatusEffectSystem
from src.game.wilderness import WildernessManager
from src.server.command_parser import registry
from src.server.connection import ConnectionManager, ConnectionState
from src.world_gen.map_generator import MapGenerator

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
TOWN_SQUARE = 1
MINE = 1000 + 1 * 50 + 3  # (3, 1) on seed 42


class FakeConnection:
    state = ConnectionState.PLAYING

    def __init__(self, character_id, username):
        self.character_id = self.connection_id = character_id
        self.username = username
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def type(self, line):
        self.sent.clear()
        assert await registry.execute(self, line)
        return "\n".join(self.sent)


@pytest.fixture
async def players(db_session, monkeypatch):
    """Alice and Bob, both online in the Town Square, and a way to move them."""
    db_session.add_all([
        Room(id=TOWN_SQUARE, name="Town Square", description="d"),
        *(ItemDefinition(id=piece, name=f"Map Piece {piece}", category="map")
          for piece in quest.ALL_PIECES),
        ItemDefinition(id=claim.DEED_ID, name="Mining Claim Deed", category="misc"),
    ])
    for player_id, name in ((1, "Alice"), (2, "Bob")):
        db_session.add(Player(id=player_id, username=name.lower(), password_hash="x"))
        db_session.add(Character(id=player_id, player_id=player_id, name=name,
                                 money=Decimal("40.00"), current_room_id=TOWN_SQUARE))
    await db_session.commit()

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session
            await db_session.commit()

    for module in (basic, quest_commands):
        monkeypatch.setattr(module, "get_database", FakeDatabase)
    wilderness = WildernessManager()
    wilderness._wilderness_map = MapGenerator(seed=42).generate()
    monkeypatch.setattr("src.game.wilderness._wilderness_manager", wilderness)

    alice, bob = FakeConnection(1, "alice"), FakeConnection(2, "bob")
    manager = ConnectionManager()
    manager._connections = {1: alice, 2: bob}
    monkeypatch.setattr("src.server.game_loop._connection_manager", manager)
    return alice, bob


@pytest.fixture
def move(db_session):
    async def _move(player, room_id):
        character = await db_session.get(Character, player.character_id)
        character.current_room_id = room_id
        await db_session.commit()
        return character
    return _move


async def equip(session, player, pieces=quest.ALL_PIECES, deed=True):
    for item_id in [*pieces, *([claim.DEED_ID] if deed else [])]:
        session.add(CharacterInventory(character_id=player.character_id, item_definition_id=item_id))
    await session.commit()


async def win(session, move, player):
    await equip(session, player)
    await move(player, MINE)
    assert "hammer your stake" in await player.type("claim")
    await move(player, claim.ASSAY_OFFICE_ROOM_ID)
    return await player.type("claim")


async def test_winning(db_session, players, move):
    alice, bob = players
    assert "Nobody has claimed" in await alice.type("fame")

    text = await win(db_session, move, alice)

    assert "MINE IS YOURS" in text and "very first" in text
    assert "Alice is the first to find and claim" in bob.sent[-1]
    assert await claim._get_deed(db_session, 1) is None
    assert await quest.has_full_map(db_session, 1)
    fame = await alice.type("fame")
    assert "1. Alice" in fame and "(discoverer)" in fame
    assert "already yours" in await alice.type("claim")


async def test_everyone_can_win_but_only_one_is_first(db_session, players, move):
    alice, bob = players
    await win(db_session, move, alice)

    text = await win(db_session, move, bob)

    assert "prospector number 2" in text
    assert "Bob has claimed" in alice.sent[-1]
    who = await bob.type("who")
    assert "alice, Discoverer of the Lost Dutchman" in who
    assert "bob, Owner of the Lost Dutchman" in who


async def test_who_without_winners(players):
    assert "Dutchman" not in await players[0].type("who")


@pytest.mark.parametrize("pieces, deed, reason", [
    (quest.ALL_PIECES - {quest.PIECE_NE}, True, "all four pieces"),
    (quest.ALL_PIECES, False, "need a mining claim deed"),
])
async def test_staking_needs_the_map_and_a_deed(db_session, players, move, pieces, deed, reason):
    alice, _ = players
    await equip(db_session, alice, pieces, deed)
    character = await move(alice, MINE)

    assert reason in await alice.type("claim")
    assert not character.claim_staked


async def test_guidance_away_from_the_mine(db_session, players, move):
    alice, _ = players
    await equip(db_session, alice)
    assert "nothing here to claim" in await alice.type("claim")
    await move(alice, claim.ASSAY_OFFICE_ROOM_ID)
    assert "Find the Lost Dutchman first" in await alice.type("claim")

    await move(alice, MINE)
    await alice.type("claim")
    assert "already here" in await alice.type("claim")
    await move(alice, TOWN_SQUARE)
    assert "hint: get to the Assay Office" in await alice.type("claim")


async def test_registering_needs_the_deed(db_session, players, move):
    alice, _ = players
    await equip(db_session, alice)
    await move(alice, MINE)
    await alice.type("claim")
    await db_session.delete(await claim._get_deed(db_session, 1))
    await move(alice, claim.ASSAY_OFFICE_ROOM_ID)

    assert "Where's your deed" in await alice.type("claim")
    assert not await claim.has_won(db_session, 1)


async def test_dying_loses_the_stake_but_not_the_map_or_deed(db_session, players, move):
    alice, _ = players
    await equip(db_session, alice)
    character = await move(alice, MINE)
    await alice.type("claim")

    death = apply_death(character, StatusEffectSystem(), CombatSystem())
    await db_session.commit()

    assert "stake at the Lost Dutchman is lost" in death.summary()
    await move(alice, claim.ASSAY_OFFICE_ROOM_ID)
    assert "Find the Lost Dutchman first" in await alice.type("claim")
    assert await quest.has_full_map(db_session, 1) and await claim._get_deed(db_session, 1)


async def test_dying_after_winning_changes_nothing(db_session, players, move):
    alice, _ = players
    await win(db_session, move, alice)
    character = await db_session.get(Character, 1)

    death = apply_death(character, StatusEffectSystem(), CombatSystem())

    assert "stake" not in death.summary()
    assert await claim.has_won(db_session, 1)


def test_ids_match_the_seed_data():
    assert f"({claim.DEED_ID}, 'Mining Claim Deed'" in SEED_SQL
    assert f"({claim.ASSAY_OFFICE_ROOM_ID}, 'Territorial Assay Office'" in SEED_SQL
