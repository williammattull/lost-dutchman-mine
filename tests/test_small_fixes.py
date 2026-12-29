"""Regression tests for small bugs found in live play."""

from contextlib import asynccontextmanager
from decimal import Decimal

import pytest

from src.commands import basic, combat, inventory
from src.database.models import (
    Character, CharacterInventory, ItemDefinition, Player, Room, RoomExit,
)
from src.game.combat import CombatSystem, EnemyType
from src.game.economy import EconomyManager
from src.game.inventory import InventoryManager
from src.server import auth
from src.server.command_parser import registry
from src.server.connection import ConnectionManager, ConnectionState
from src.server.login_handler import give_starting_equipment

CANTEEN = 10


class FakeConnection:
    def __init__(self, connection_id=1, character_id=1):
        self.connection_id = connection_id
        self.character_id = character_id
        self.state = ConnectionState.PLAYING
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def close(self):
        self.state = ConnectionState.DISCONNECTED

    async def type(self, line):
        self.sent = []
        assert await registry.execute(self, line)
        return "\n".join(self.sent)


@pytest.fixture
async def world(db_session, monkeypatch):
    """Two connected rooms and a character with $50 in the first."""
    db_session.add_all([
        Room(id=1, name="Town Square", description="d"),
        Room(id=2, name="Saloon", description="d"),
        RoomExit(from_room_id=1, to_room_id=2, direction="north"),
        ItemDefinition(id=CANTEEN, name="Canteen", category="container", is_stackable=False),
        ItemDefinition(id=21, name="Hunting Knife", category="weapon", is_stackable=False),
        ItemDefinition(id=30, name="Beef Jerky", category="food", is_stackable=True),
        Player(id=1, username="alice", password_hash="x"),
        Character(id=1, player_id=1, name="Alice", money=Decimal("50.00"),
                  bank_balance=Decimal("50.00"), current_room_id=1),
    ])
    await db_session.commit()

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session

    monkeypatch.setattr("src.game.room._room_manager", None)
    for module in (basic, inventory):
        monkeypatch.setattr(module, "get_database", FakeDatabase)
    return db_session


async def test_dropped_canteen_keeps_its_water(world):
    world.add(CharacterInventory(character_id=1, item_definition_id=CANTEEN,
                                 quantity=1, water=2, water_tainted=True))
    await world.commit()
    conn = FakeConnection()

    await conn.type("drop canteen")
    await conn.type("get canteen")

    [canteen] = (await InventoryManager().load_inventory(world, 1)).items
    assert (canteen.water, canteen.water_tainted) == (2, True)


async def test_look_lists_items_on_the_ground(world):
    conn = FakeConnection()
    assert "On the ground" not in await conn.type("look")

    for _ in range(2):
        await InventoryManager().drop_item_to_room(world, 1, 30)
    await InventoryManager().drop_item_to_room(world, 1, CANTEEN)

    assert "On the ground: Beef Jerky (x2), Canteen" in await conn.type("look")


@pytest.mark.parametrize("line", ["go n", "go north", "n", "GO N"])
async def test_directions_can_be_shortened(world, line):
    assert "Saloon" in await FakeConnection().type(line)


@pytest.mark.parametrize("amount", ["0.005", "0.004", "10.001", "NaN", "Infinity", "-1", "0", "1e30"])
async def test_bank_refuses_odd_amounts(world, amount):
    alice = await world.get(Character, 1)
    economy = EconomyManager()

    for move in (economy.deposit_money, economy.withdraw_money):
        success, _ = await move(world, alice, Decimal(amount))
        assert not success
    assert (alice.money, alice.bank_balance) == (50, 50)


async def test_bank_accepts_whole_cents(world):
    alice = await world.get(Character, 1)

    assert (await EconomyManager().deposit_money(world, alice, Decimal("0.010")))[0]
    assert (await EconomyManager().withdraw_money(world, alice, Decimal("50.01")))[0]
    assert (alice.money, alice.bank_balance) == (100, 0)


def test_password_limit():
    assert auth.validate_password("x" * 72)[0]
    assert auth.verify_password("x" * 72, auth.hash_password("x" * 72))
    assert not auth.validate_password("x" * 73)[0]
    assert not auth.validate_password("é" * 40)[0]


async def test_newest_login_wins():
    manager = ConnectionManager()
    old, new, other = FakeConnection(1), FakeConnection(2), FakeConnection(3, character_id=9)
    manager._connections = {conn.connection_id: conn for conn in (old, new, other)}

    await manager.disconnect_others(new)

    assert "logged in from somewhere else" in old.sent[0]
    assert old.state == ConnectionState.DISCONNECTED
    assert manager.get_playing_connections() == [new, other]


async def test_new_characters_start_with_a_working_knife(world):
    await give_starting_equipment(world, 1)

    _, _, weapon_id, _ = await combat._get_character_weapon(world, 1)

    fight = CombatSystem(seed=1)
    enemy = fight.create_enemy(EnemyType.BANDIT)
    enemy.dodge = 0
    fight.start_combat(1, enemy)
    hits = [r for r in (fight.player_attack(1, weapon_id=weapon_id) for _ in range(3)) if r.success]
    assert hits and all(hit.damage_dealt >= 8 and "knife" in hit.message for hit in hits)
