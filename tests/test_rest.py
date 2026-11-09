"""Tests for resting in town and camping in the wilderness."""

import asyncio
from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.commands import rest as rest_commands
from src.database.models import Character, Player
from src.game import rest
from src.game.combat import CombatSystem, EnemyType
from src.game.status_effects import StatusEffectSystem
from src.server.command_parser import ParsedCommand
from src.server.connection import ClientConnection

CHARACTER_ID = 1


def make_character(**overrides):
    values = dict(
        id=CHARACTER_ID, health=40, hunger=80, thirst=80, fatigue=70,
        money=Decimal("20.00"), current_room_id=rest.REST_ROOM_ID,
    )
    values.update(overrides)
    return SimpleNamespace(**values)


class TestTownRestRules:
    def test_allowed_when_tired_and_funded(self):
        assert rest.check_can_rest_in_town(make_character(), False) is None

    def test_blocked_while_poisoned(self):
        assert "poison" in rest.check_can_rest_in_town(make_character(), True)

    def test_blocked_when_already_rested(self):
        character = make_character(fatigue=0, health=100)
        assert "well rested" in rest.check_can_rest_in_town(character, False)

    def test_blocked_when_broke(self):
        character = make_character(money=Decimal("4.99"))
        assert "afford" in rest.check_can_rest_in_town(character, False)

    def test_exact_price_is_enough(self):
        character = make_character(money=Decimal("5.00"))
        assert rest.check_can_rest_in_town(character, False) is None

    def test_blocked_when_too_hungry(self):
        # 25 - 15 = 10, which is already in the damaging range
        assert "hungry" in rest.check_can_rest_in_town(make_character(hunger=25), False)
        assert rest.check_can_rest_in_town(make_character(hunger=26), False) is None

    def test_blocked_when_too_thirsty(self):
        assert "thirsty" in rest.check_can_rest_in_town(make_character(thirst=30), False)
        assert rest.check_can_rest_in_town(make_character(thirst=31), False) is None

    def test_rest_never_leaves_player_in_critical_range(self):
        character = make_character(hunger=26, thirst=31)
        rest.apply_town_rest(character)
        assert character.hunger > rest.CRITICAL_STAT
        assert character.thirst > rest.CRITICAL_STAT


class TestApplyTownRest:
    def test_full_recovery_and_costs(self):
        character = make_character()

        result = rest.apply_town_rest(character)

        assert character.fatigue == 0
        assert character.health == 100
        assert character.money == Decimal("15.00")
        assert character.hunger == 65
        assert character.thirst == 60
        assert result.fatigue_recovered == 70
        assert result.health_recovered == 60
        assert result.cost == Decimal("5.00")


class TestApplyCamp:
    def test_full_camp(self):
        character = make_character()

        result = rest.apply_camp(character, rest.CAMP_SECONDS)

        assert result.fatigue_recovered == rest.CAMP_FATIGUE_RECOVERY
        assert result.health_recovered == rest.CAMP_HEALTH_RECOVERY
        assert character.fatigue == 70 - rest.CAMP_FATIGUE_RECOVERY
        assert character.health == 40 + rest.CAMP_HEALTH_RECOVERY

    def test_interrupted_camp_recovers_proportionally(self):
        character = make_character()

        rest.apply_camp(character, rest.CAMP_SECONDS / 2)

        assert character.fatigue == 70 - rest.CAMP_FATIGUE_RECOVERY // 2
        assert character.health == 40 + rest.CAMP_HEALTH_RECOVERY // 2

    def test_instant_interrupt_recovers_nothing(self):
        character = make_character()

        result = rest.apply_camp(character, 0)

        assert result.summary() == "no change"
        assert (character.fatigue, character.health) == (70, 40)

    def test_extra_time_does_not_over_recover(self):
        character = make_character()

        rest.apply_camp(character, rest.CAMP_SECONDS * 10)

        assert character.fatigue == 70 - rest.CAMP_FATIGUE_RECOVERY

    def test_never_goes_past_limits(self):
        character = make_character(fatigue=3, health=95)

        rest.apply_camp(character, rest.CAMP_SECONDS)

        assert character.fatigue == 0
        assert character.health == 100

    def test_needs_rest(self):
        assert rest.needs_rest(make_character())
        assert not rest.needs_rest(make_character(fatigue=0, health=100))


# --- Connection: interruptible wait ----------------------------------------

class FakeWriter:
    def __init__(self):
        self.data = b""

    def write(self, data):
        self.data += data

    async def drain(self):
        pass

    def get_extra_info(self, name):
        return ("127.0.0.1", 1234)


class TestWaitForInterrupt:
    def make_conn(self):
        reader = asyncio.StreamReader()
        return reader, ClientConnection(reader, FakeWriter(), connection_id=1)

    async def test_times_out_quietly(self):
        reader, conn = self.make_conn()

        assert await conn.wait_for_interrupt(0.05) is False
        assert conn.queued_line is None

    async def test_typed_line_is_kept_for_the_main_loop(self):
        reader, conn = self.make_conn()
        reader.feed_data(b"look\r\n")

        assert await conn.wait_for_interrupt(1) is True
        assert conn.queued_line == "look"

    async def test_timeout_does_not_lose_later_input(self):
        reader, conn = self.make_conn()
        assert await conn.wait_for_interrupt(0.05) is False

        reader.feed_data(b"north\r\n")

        assert await conn.readline() == "north"

    async def test_disconnect_counts_as_interrupt(self):
        reader, conn = self.make_conn()
        reader.feed_eof()

        assert await conn.wait_for_interrupt(1) is True
        assert conn.queued_line is None


# --- Commands --------------------------------------------------------------

class FakeConn:
    def __init__(self, interrupt=False):
        self.character_id = CHARACTER_ID
        self.sent = []
        self.interrupt = interrupt

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def wait_for_interrupt(self, seconds):
        await asyncio.sleep(seconds)
        return self.interrupt

    def said(self, text):
        return any(text in line for line in self.sent)


class FakeDatabase:
    def __init__(self, session):
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


class FakeRoomManager:
    def __init__(self, room):
        self.room = room

    async def get_room(self, session, room_id):
        return self.room


WILDERNESS = SimpleNamespace(id=1500, room_type="wilderness", terrain="desert")
TOWN = SimpleNamespace(id=1, room_type="town", terrain=None)


@pytest.fixture
async def world(db_session, monkeypatch):
    status = StatusEffectSystem()
    combat = CombatSystem(seed=1)
    encounters = []

    async def fake_encounter(conn, terrain, is_night=False):
        encounters.append((terrain, is_night))
        return False

    monkeypatch.setattr(rest_commands, "get_database", lambda: FakeDatabase(db_session))
    monkeypatch.setattr(rest_commands, "get_status_system", lambda: status)
    monkeypatch.setattr(rest_commands, "get_combat_system", lambda: combat)
    monkeypatch.setattr(rest_commands, "check_for_encounter", fake_encounter)
    monkeypatch.setattr(rest, "CAMP_SECONDS", 0.05)

    db_session.add(Player(id=1, username="tester", password_hash="x"))
    db_session.add(
        Character(
            id=CHARACTER_ID, player_id=1, name="Tester", health=40, hunger=80,
            thirst=80, fatigue=70, money=Decimal("20.00"), current_room_id=rest.REST_ROOM_ID,
        )
    )
    await db_session.commit()
    return SimpleNamespace(
        status=status, combat=combat, encounters=encounters, session=db_session,
        monkeypatch=monkeypatch,
    )


async def load(session) -> Character:
    result = await session.execute(select(Character).where(Character.id == CHARACTER_ID))
    return result.scalar_one()


def cmd(verb):
    return ParsedCommand(verb=verb, args=[], raw_args="", original=verb)


class TestRestCommand:
    async def test_rest_at_saloon(self, world):
        conn = FakeConn()

        await rest_commands.cmd_rest(conn, cmd("rest"))

        character = await load(world.session)
        assert character.fatigue == 0
        assert character.health == 100
        assert character.money == Decimal("15.00")
        assert conn.said("You wake rested")

    async def test_rest_elsewhere_is_refused_and_free(self, world):
        character = await load(world.session)
        character.current_room_id = 1
        await world.session.commit()
        conn = FakeConn()

        await rest_commands.cmd_rest(conn, cmd("rest"))

        character = await load(world.session)
        assert character.money == Decimal("20.00")
        assert conn.said("Dusty Nugget Saloon")

    async def test_rest_refused_while_poisoned(self, world):
        world.status.apply_poison(CHARACTER_ID, severity=1)
        conn = FakeConn()

        await rest_commands.cmd_rest(conn, cmd("rest"))

        character = await load(world.session)
        assert character.money == Decimal("20.00")
        assert conn.said("poison")

    async def test_rest_refused_in_combat(self, world):
        world.combat.start_combat(CHARACTER_ID, world.combat.create_enemy(EnemyType.BANDIT))
        conn = FakeConn()

        await rest_commands.cmd_rest(conn, cmd("rest"))

        assert (await load(world.session)).money == Decimal("20.00")
        assert conn.said("fight")

    async def test_sleep_is_an_alias(self, world):
        await rest_commands.cmd_sleep(FakeConn(), cmd("sleep"))

        assert (await load(world.session)).fatigue == 0


class TestCampCommand:
    async def test_camp_recovers_and_rolls_one_encounter(self, world):
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(WILDERNESS))
        character = await load(world.session)
        character.current_room_id = WILDERNESS.id
        await world.session.commit()
        conn = FakeConn(interrupt=False)

        await rest_commands.cmd_camp(conn, cmd("camp"))

        character = await load(world.session)
        assert character.fatigue == 70 - rest.CAMP_FATIGUE_RECOVERY
        assert character.health == 40 + rest.CAMP_HEALTH_RECOVERY
        assert character.money == Decimal("20.00")
        assert world.encounters == [("desert", False)]

    async def test_interrupted_camp_still_rolls_encounter(self, world):
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(WILDERNESS))
        character = await load(world.session)
        character.current_room_id = WILDERNESS.id
        await world.session.commit()
        conn = FakeConn(interrupt=True)

        await rest_commands.cmd_camp(conn, cmd("camp"))

        assert conn.said("break camp early")
        assert len(world.encounters) == 1

    async def test_camp_in_town_is_refused(self, world):
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(TOWN))
        conn = FakeConn()

        await rest_commands.cmd_camp(conn, cmd("camp"))

        assert conn.said("only make camp out in the wilderness")
        assert world.encounters == []

    async def test_camp_when_rested_is_refused(self, world):
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(WILDERNESS))
        character = await load(world.session)
        character.current_room_id = WILDERNESS.id
        character.fatigue, character.health = 0, 100
        await world.session.commit()
        conn = FakeConn()

        await rest_commands.cmd_camp(conn, cmd("camp"))

        assert conn.said("no need to make camp")
        assert world.encounters == []

    async def test_camp_refused_in_combat(self, world):
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(WILDERNESS))
        world.combat.start_combat(CHARACTER_ID, world.combat.create_enemy(EnemyType.BANDIT))
        conn = FakeConn()

        await rest_commands.cmd_camp(conn, cmd("camp"))

        assert conn.said("fight")

    async def test_no_recovery_if_player_was_moved_during_camp(self, world):
        """E.g. a survival-tick death moves them to the doctor mid-camp."""
        world.monkeypatch.setattr(rest_commands, "get_room_manager", lambda: FakeRoomManager(WILDERNESS))
        character = await load(world.session)
        character.current_room_id = WILDERNESS.id
        await world.session.commit()

        class MovedWhileSleeping(FakeConn):
            async def wait_for_interrupt(inner, seconds):
                moved = await load(world.session)
                moved.current_room_id = 9
                await world.session.commit()
                return False

        conn = MovedWhileSleeping()

        await rest_commands.cmd_camp(conn, cmd("camp"))

        character = await load(world.session)
        assert (character.fatigue, character.health) == (70, 40)
        assert world.encounters == []
