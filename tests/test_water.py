"""Tests for canteen water: capacity, refills and tainted water."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.commands import inventory as inventory_commands
from src.database.models import Character, CharacterInventory, ItemDefinition, Player
from src.game import water
from src.game.advice import add_advice
from src.game.combat import CombatSystem, EnemyType
from src.game.survival import get_survival_system
from src.game.status_effects import StatusEffectSystem, StatusEffectType
from src.server.command_parser import ParsedCommand

CHARACTER_ID = 1
CANTEEN = 10
LARGE_CANTEEN = 11

RIVER = SimpleNamespace(id=1500, room_type="wilderness", terrain="river")
OASIS = SimpleNamespace(id=1501, room_type="wilderness", terrain="oasis")
DESERT = SimpleNamespace(id=1502, room_type="wilderness", terrain="desert")
WELL = SimpleNamespace(id=water.WELL_ROOM_ID, room_type="town", terrain=None)
SALOON = SimpleNamespace(id=water.SALOON_ROOM_ID, room_type="town", terrain=None)
LIVERY = SimpleNamespace(id=4, room_type="town", terrain=None)


def canteen(water_level=None, tainted=False, definition_id=CANTEEN, row_id=1):
    return SimpleNamespace(
        id=row_id, item_definition_id=definition_id, water=water_level,
        water_tainted=tainted,
    )


class StubRng:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value


class TestCapacity:
    def test_capacities(self):
        assert water.capacity(canteen()) == 6
        assert water.capacity(canteen(definition_id=LARGE_CANTEEN)) == 12

    def test_none_means_full(self):
        assert water.current_water(canteen(None)) == 6
        assert water.current_water(canteen(definition_id=LARGE_CANTEEN)) == 12

    def test_level_is_clamped(self):
        assert water.current_water(canteen(99)) == 6
        assert water.current_water(canteen(-3)) == 0

    def test_describe(self):
        assert water.describe(CANTEEN, None, False) == "6/6 drinks"
        assert water.describe(CANTEEN, 4, True) == "4/6 drinks, murky"
        assert water.describe(CANTEEN, 0, True) == "empty"


class TestWaterSources:
    def test_sources(self):
        assert water.get_water_source(WELL).clean
        assert water.get_water_source(WELL).cost == 0
        saloon = water.get_water_source(SALOON)
        assert saloon.clean and saloon.cost == water.SALOON_FILL_COST
        assert not water.get_water_source(RIVER).clean
        assert water.get_water_source(OASIS).clean

    def test_no_water_elsewhere(self):
        assert water.get_water_source(DESERT) is None
        assert water.get_water_source(LIVERY) is None
        assert water.get_water_source(None) is None


class TestFill:
    def test_fills_to_capacity(self):
        c = canteen(1)

        result = water.fill_canteens([c], water.get_water_source(WELL))

        assert c.water == 6
        assert result.drinks_added == 5
        assert not result.tainted

    def test_river_taints(self):
        c = canteen(1)

        result = water.fill_canteens([c], water.get_water_source(RIVER))

        assert c.water_tainted
        assert result.tainted

    def test_clean_water_does_not_wash_a_tainted_canteen(self):
        c = canteen(2, tainted=True)

        water.fill_canteens([c], water.get_water_source(WELL))

        assert c.water_tainted

    def test_fills_every_canteen(self):
        small, large = canteen(0, row_id=1), canteen(0, definition_id=LARGE_CANTEEN, row_id=2)

        result = water.fill_canteens([small, large], water.get_water_source(OASIS))

        assert (small.water, large.water) == (6, 12)
        assert result.drinks_added == 18

    def test_full_canteen_is_untouched_and_not_tainted(self):
        c = canteen(None)

        result = water.fill_canteens([c], water.get_water_source(RIVER))

        assert result.drinks_added == 0
        assert not c.water_tainted
        assert water.drinks_missing([c]) == 0


class TestDrink:
    def test_drink_uses_one_drink(self):
        c = canteen(None)

        result = water.drink_from(c, StubRng(0.99))

        assert c.water == 5
        assert result.drinks_left == 5
        assert not result.sick

    def test_last_drink_empties(self):
        c = canteen(1)

        result = water.drink_from(c, StubRng(0.99))

        assert c.water == 0
        assert result.emptied

    def test_clean_water_never_sickens(self):
        c = canteen(3, tainted=False)

        assert not water.drink_from(c, StubRng(0.0)).sick

    def test_tainted_water_can_sicken(self):
        c = canteen(3, tainted=True)

        assert water.drink_from(c, StubRng(0.0)).sick

    def test_tainted_water_usually_does_not(self):
        c = canteen(3, tainted=True)

        assert not water.drink_from(c, StubRng(0.99)).sick

    def test_taint_clears_when_the_water_runs_out(self):
        c = canteen(1, tainted=True)

        water.drink_from(c, StubRng(0.99))

        assert not c.water_tainted

    def test_pick_canteen_takes_first_with_water(self):
        empty, full = canteen(0, row_id=1), canteen(5, row_id=2)

        assert water.pick_canteen([full, empty]) is full
        assert water.pick_canteen([empty]) is None


# --- Commands --------------------------------------------------------------

class FakeConn:
    def __init__(self):
        self.character_id = CHARACTER_ID
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)

    def said(self, text):
        return any(text in line for line in self.sent)


class FakeDatabase:
    def __init__(self, session):
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


class FakeRoomManager:
    def __init__(self):
        self.room = DESERT

    async def get_room(self, session, room_id):
        return self.room


def cmd(verb, args=""):
    return ParsedCommand(verb=verb, args=args.split(), raw_args=args, original=f"{verb} {args}".strip())


@pytest.fixture
async def world(db_session, monkeypatch):
    status = StatusEffectSystem()
    combat = CombatSystem(seed=1)
    rooms = FakeRoomManager()
    monkeypatch.setattr(inventory_commands, "get_database", lambda: FakeDatabase(db_session))
    monkeypatch.setattr(inventory_commands, "get_room_manager", lambda: rooms)
    monkeypatch.setattr(inventory_commands, "get_combat_system", lambda: combat)
    monkeypatch.setattr(inventory_commands, "get_status_system", lambda: status)

    db_session.add(Player(id=1, username="tester", password_hash="x"))
    db_session.add(
        Character(
            id=CHARACTER_ID, player_id=1, name="Tester", thirst=50,
            money=Decimal("1.00"), current_room_id=1,
        )
    )
    db_session.add(ItemDefinition(id=CANTEEN, name="Canteen", category="container", weight=1.0))
    db_session.add(ItemDefinition(id=LARGE_CANTEEN, name="Large Canteen", category="container", weight=1.5))
    db_session.add(CharacterInventory(character_id=CHARACTER_ID, item_definition_id=CANTEEN))
    await db_session.commit()
    return SimpleNamespace(session=db_session, status=status, combat=combat, rooms=rooms)


async def the_canteen(session):
    result = await session.execute(
        select(CharacterInventory).where(CharacterInventory.item_definition_id == CANTEEN)
    )
    return result.scalar_one()


async def the_character(session):
    result = await session.execute(select(Character).where(Character.id == CHARACTER_ID))
    return result.scalar_one()


class TestDrinkCommand:
    async def test_new_canteen_starts_full(self, world):
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink"))

        assert (await the_canteen(world.session)).water == 5
        assert (await the_character(world.session)).thirst == 75
        assert conn.said("5 drinks left")

    @pytest.mark.parametrize("words", [
        "water", "canteen", "Canteen", "from canteen", "from my canteen", "water from the canteen",
    ])
    async def test_other_ways_to_say_it(self, world, words):
        """A player with a full canteen once nearly died of thirst typing these."""
        for command, verb in (
            (inventory_commands.cmd_drink, "drink"), (inventory_commands.cmd_use, "use"),
        ):
            character = await the_character(world.session)
            character.thirst = 50
            await world.session.commit()
            conn = FakeConn()
            await command(conn, cmd(verb, words))
            assert conn.said("drink from your canteen")
            assert (await the_character(world.session)).thirst == 75
        assert (await the_canteen(world.session)).water == 4

    async def test_a_drink_by_name_leaves_the_canteen_alone(self, world):
        world.session.add(ItemDefinition(
            id=42, name="Sarsaparilla", category="drink", thirst_restore=20, is_stackable=True))
        world.session.add(ItemDefinition(id=82, name="Healing Tonic", category="misc"))
        world.session.add_all([
            CharacterInventory(character_id=CHARACTER_ID, item_definition_id=i) for i in (42, 82)])
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink", "sarsaparilla"))
        await inventory_commands.cmd_drink(conn, cmd("drink", "healing tonic"))

        assert conn.said("drink the Sarsaparilla")
        assert conn.said("(try typing: USE HEALING TONIC)")
        assert (await the_canteen(world.session)).water is None

    async def test_empty_canteen_refuses(self, world):
        (await the_canteen(world.session)).water = 0
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink"))

        assert (await the_character(world.session)).thirst == 50
        assert conn.said("empty")

    async def test_not_thirsty_keeps_the_water(self, world):
        (await the_character(world.session)).thirst = 100
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink"))

        assert (await the_canteen(world.session)).water is None
        assert conn.said("not thirsty")

    async def test_last_drink_says_empty(self, world):
        (await the_canteen(world.session)).water = 1
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink"))

        assert conn.said("now empty")

    async def test_tainted_water_can_make_you_sick(self, world, monkeypatch):
        monkeypatch.setattr(water, "TAINTED_SICKNESS_CHANCE", 1.0)
        c = await the_canteen(world.session)
        c.water, c.water_tainted = 3, True
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_drink(conn, cmd("drink"))

        assert world.status.has_effect(CHARACTER_ID, StatusEffectType.POISONED)
        assert conn.said("feel sick")

    async def test_clean_water_never_makes_you_sick(self, world, monkeypatch):
        monkeypatch.setattr(water, "TAINTED_SICKNESS_CHANCE", 1.0)
        (await the_canteen(world.session)).water = 3
        await world.session.commit()

        await inventory_commands.cmd_drink(FakeConn(), cmd("drink"))

        assert not world.status.has_effect(CHARACTER_ID, StatusEffectType.POISONED)


class TestFillCommand:
    async def fill_at(self, world, room, **canteen_state):
        world.rooms.room = room
        c = await the_canteen(world.session)
        c.water = canteen_state.get("water", 0)
        await world.session.commit()
        conn = FakeConn()
        await inventory_commands.cmd_fill(conn, cmd("fill"))
        return conn

    async def test_fill_at_river_taints(self, world):
        conn = await self.fill_at(world, RIVER)

        c = await the_canteen(world.session)
        assert (c.water, c.water_tainted) == (6, True)
        assert conn.said("murky")

    async def test_fill_at_well_is_free_and_clean(self, world):
        conn = await self.fill_at(world, WELL)

        c = await the_canteen(world.session)
        assert (c.water, c.water_tainted) == (6, False)
        assert (await the_character(world.session)).money == Decimal("1.00")
        assert not conn.said("murky")

    async def test_fill_at_oasis_is_clean(self, world):
        await self.fill_at(world, OASIS)

        assert (await the_canteen(world.session)).water_tainted is False

    async def test_saloon_charges(self, world):
        await self.fill_at(world, SALOON)

        assert (await the_canteen(world.session)).water == 6
        assert (await the_character(world.session)).money == Decimal("0.90")

    async def test_saloon_refuses_when_broke(self, world):
        (await the_character(world.session)).money = Decimal("0.05")
        await world.session.commit()

        conn = await self.fill_at(world, SALOON)

        assert (await the_canteen(world.session)).water == 0
        assert conn.said("can't afford")

    async def test_no_water_in_the_desert(self, world):
        conn = await self.fill_at(world, DESERT)

        assert (await the_canteen(world.session)).water == 0
        assert conn.said("no water here")

    async def test_full_canteen_is_not_charged(self, world):
        world.rooms.room = SALOON
        conn = FakeConn()

        await inventory_commands.cmd_fill(conn, cmd("fill"))

        assert conn.said("already full")
        assert (await the_character(world.session)).money == Decimal("1.00")

    async def test_no_canteen(self, world):
        await world.session.delete(await the_canteen(world.session))
        await world.session.commit()
        world.rooms.room = WELL
        conn = FakeConn()

        await inventory_commands.cmd_fill(conn, cmd("fill"))

        assert conn.said("don't have a canteen")

    async def test_refused_in_combat(self, world):
        world.combat.start_combat(CHARACTER_ID, world.combat.create_enemy(EnemyType.BANDIT))
        world.rooms.room = WELL
        conn = FakeConn()

        await inventory_commands.cmd_fill(conn, cmd("fill"))

        assert conn.said("fight")

    async def test_refill_is_an_alias(self, world):
        world.rooms.room = WELL
        (await the_canteen(world.session)).water = 0
        await world.session.commit()

        await inventory_commands.cmd_refill(FakeConn(), cmd("refill"))

        assert (await the_canteen(world.session)).water == 6


class TestInventoryDisplay:
    async def test_inventory_shows_water_level(self, world):
        (await the_canteen(world.session)).water = 4
        await world.session.commit()
        conn = FakeConn()

        await inventory_commands.cmd_inventory(conn, cmd("inventory"))

        assert conn.said("4/6 drinks")


class TestWarnings:
    """Hunger and thirst warnings say what to do with what you carry."""

    async def advice(self, world, **stats):
        character = await the_character(world.session)
        character.thirst, character.hunger = stats.get("thirst", 100), stats.get("hunger", 100)
        survival = get_survival_system()
        messages = [survival.get_thirst_status(character.thirst).message,
                    survival.get_hunger_status(character.hunger).message]
        return "\n".join(await add_advice(world.session, character, messages))

    async def test_water_in_the_canteen(self, world):
        text = await self.advice(world, thirst=5)
        assert "dying of thirst! (try typing: DRINK)" in text

    async def test_empty_canteen(self, world):
        (await the_canteen(world.session)).water = 0
        await world.session.commit()
        assert "dying of thirst!\nhint: fill your canteen" in await self.advice(world, thirst=5)

    async def test_no_canteen(self, world):
        await world.session.delete(await the_canteen(world.session))
        await world.session.commit()
        assert "hint: Mr. Henderson sells canteens" in await self.advice(world, thirst=5)

    async def test_food(self, world):
        assert "starving!\nhint: Mr. Henderson sells food" in await self.advice(world, hunger=5)
        world.session.add(ItemDefinition(
            id=30, name="Beef Jerky", category="food", hunger_restore=15, is_stackable=True))
        world.session.add(CharacterInventory(character_id=CHARACTER_ID, item_definition_id=30))
        await world.session.commit()
        assert "starving! (try typing: EAT BEEF JERKY)" in await self.advice(world, hunger=5)
        conn = FakeConn()
        await inventory_commands.cmd_eat(conn, cmd("eat"))
        assert conn.said("(try typing: EAT BEEF JERKY)")

    async def test_other_messages_are_left_alone(self, world):
        character = await the_character(world.session)
        assert await add_advice(world.session, character, ["You wade."]) == ["You wade."]
