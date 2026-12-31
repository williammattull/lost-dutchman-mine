"""The notice board: reading it, talking to people, and the jobs behind it."""

import random
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

import src.server.game_loop  # noqa: F401  (registers every command)
from src.commands import basic, combat as combat_commands, economy, inventory, jobs as job_commands
from src.commands import quest as quest_commands
from src.database.models import (
    Character, CharacterInventory, CharacterJob, ItemDefinition, NpcDefinition, Player, Room,
    RoomExit, RoomNpc,
)
from src.game import jobs, quest
from src.game.combat import EnemyType, reset_combat_system
from src.game.directions import describe_river
from src.game.hints import hint, try_typing
from src.game.wilderness import WildernessManager
from src.server.command_parser import registry
from src.world_gen.map_generator import MapGenerator, TerrainType

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
SQUARE, SALOON, MERCANTILE, LIVERY, SHERIFFS, DOCS, ROAD = 1, 2, 3, 4, 7, 9, 10
GAZETTE = quest.GAZETTE_ROOM_ID
KNIFE = 21
PEOPLE = [
    (jobs.HENDERSON, "Mr. Henderson", MERCANTILE), (jobs.MURPHY, "Old Murphy", LIVERY),
    (jobs.JAKE, "Bartender Jake", SALOON), (jobs.DOC, "Doc Morrison", DOCS),
    (jobs.SHERIFF, "Sheriff Tom Brennan", SHERIFFS), (jobs.DAN, "Dapper Dan", SALOON),
    (jobs.RED, "Red", SALOON), (jobs.SLIM, "Slim", LIVERY), (jobs.SMITH, "Mr. Smith", SALOON),
]


class Alice:
    character_id = 1

    def __init__(self, session):
        self.session = session
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def type(self, line):
        self.sent = []
        assert await registry.execute(self, line)
        return "\n".join(self.sent)

    async def character(self):
        return await self.session.get(Character, 1)

    async def at(self, room_id):
        (await self.character()).current_room_id = room_id
        await self.session.commit()

    async def give(self, item_id, quantity=1):
        self.session.add(CharacterInventory(
            character_id=1, item_definition_id=item_id, quantity=quantity, is_equipped=True))
        await self.session.commit()

    async def job(self, job_id):
        return await self.session.scalar(select(CharacterJob).where(CharacterJob.job_id == job_id))

    async def take(self, room_id, person):
        await self.at(room_id)
        assert "(try typing: ACCEPT)" in await self.type(f"talk {person}")
        assert "You take the job" in await self.type("accept")


@pytest.fixture
async def alice(db_session, monkeypatch):
    """Alice in the Town Square with $50, and everyone at their posts."""
    names = {SQUARE: "Town Square", SALOON: "Saloon", MERCANTILE: "Mercantile", LIVERY: "Livery",
             SHERIFFS: "Sheriff", DOCS: "Doc", ROAD: "Desert Road"}
    db_session.add_all([
        *(Room(id=i, name=n, description="d", room_type="town") for i, n in names.items()),
        *(Room(id=2001 + i, name=f"Desert {i}", description="d", room_type="wilderness",
               terrain="desert") for i in range(3)),
        RoomExit(from_room_id=ROAD, to_room_id=2001, direction="south"),
        RoomExit(from_room_id=2001, to_room_id=2002, direction="south"),
        RoomExit(from_room_id=2002, to_room_id=2003, direction="south"),
        RoomExit(from_room_id=2001, to_room_id=ROAD, direction="north"),
        ItemDefinition(id=jobs.RAW_FISH, name="Raw Fish", category="food", is_stackable=True),
        ItemDefinition(id=jobs.PARCEL, name="Henderson's Parcel", category="misc"),
        ItemDefinition(id=jobs.SEALED_BOX, name="Sealed Box", category="misc",
                       description="tiny air holes"),
        ItemDefinition(id=KNIFE, name="Hunting Knife", category="weapon"),
        ItemDefinition(id=36, name="Snake Meat", category="food", is_stackable=True),
        ItemDefinition(id=76, name="Stolen Goods", category="misc", is_stackable=True),
        *(NpcDefinition(id=i, name=n, npc_type="friendly", dialogue="Howdy.")
          for i, n, _ in PEOPLE),
        *(RoomNpc(room_id=room, npc_definition_id=i, is_alive=True) for i, _, room in PEOPLE),
        Player(id=1, username="alice", password_hash="x"),
        Character(id=1, player_id=1, name="Alice", money=Decimal("50.00"), health=100,
                  current_room_id=SQUARE),
    ])
    await db_session.commit()

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session
            await db_session.commit()

    for module in (basic, combat_commands, economy, inventory, job_commands, quest_commands):
        monkeypatch.setattr(module, "get_database", FakeDatabase)
    wilderness = WildernessManager()
    wilderness._wilderness_map = MapGenerator(seed=42).generate()
    monkeypatch.setattr("src.game.wilderness._wilderness_manager", wilderness)
    monkeypatch.setattr("src.game.room._room_manager", None)
    reset_combat_system(seed=1).check_encounter = lambda *a: None
    monkeypatch.setattr("src.game.bounty.BountySystem.should_spawn_wanted", lambda *a: None)
    return Alice(db_session)


def current_enemy():
    state = combat_commands.get_combat_system().get_combat_state(1)
    return state["enemy"] if state else None


async def beat_enemy(alice):
    """Win the current fight with one certain blow."""
    system = combat_commands.get_combat_system()
    enemy = current_enemy()
    enemy.health, enemy.dodge, enemy.accuracy = 1, 0, 0
    system.rng.randint = lambda low, high: max(low, 1)
    return await alice.type("attack")


# --- The board -------------------------------------------------------------


async def test_the_square_points_to_the_board_and_look_shows_people(alice):
    assert "thick with papers. (try typing: READ BOARD)" in await alice.type("look")
    await alice.at(SALOON)
    text = await alice.type("look")
    assert "You see: Bartender Jake, Dapper Dan, Red, Mr. Smith (try typing: TALK JAKE)" in text
    assert "READ BOARD" not in text


async def test_shops_point_to_the_list(alice, db_session):
    henderson = await db_session.get(NpcDefinition, jobs.HENDERSON)
    henderson.npc_type, henderson.sells_items = "shopkeeper", f"[{KNIFE}]"
    (await db_session.get(ItemDefinition, KNIFE)).base_price = Decimal("3.00")
    db_session.add(Room(id=GAZETTE, name="Gazette", description="d", room_type="town"))
    await db_session.commit()

    assert "LIST" not in await alice.type("look")
    await alice.at(GAZETTE)
    assert "rumors about a lost map. (try typing: LIST)" in await alice.type("look")
    await alice.at(MERCANTILE)
    assert "Mr. Henderson has goods for sale. (try typing: LIST)" in await alice.type("look")

    goods = await alice.type("list")
    assert "Hunting Knife" in goods and "$3.00" in goods
    for word in ("shop", "browse", "wares", "goods"):
        assert await alice.type(word) == goods

    henderson.sells_items = None  # Only buys
    await db_session.commit()
    assert "LIST" not in await alice.type("look")


async def test_reading_the_board(alice):
    text = await alice.type("read board")
    assert all(notice.headline in text for notice in jobs.NOTICES)
    assert await alice.type("look at board") == text
    assert "Ask for Red" in await alice.type("read 1")
    assert "Ask for Red" in await alice.type("read notice 1")
    assert "only 9 notices" in await alice.type("read 10")
    assert "only 9 notices" in await alice.type("read 0")
    assert "READ BOARD" in await alice.type("read")

    await alice.at(SALOON)
    assert "Town Square" in await alice.type("read board")


def test_every_job_has_a_notice_and_a_seeded_giver_and_item():
    assert {n.job for n in jobs.NOTICES if n.job} == set(jobs.JOBS)
    for npc_id, name, room in PEOPLE:
        assert f"({npc_id}, '{name}'" in SEED_SQL and f"({room}, {npc_id}, true" in SEED_SQL
    assert f"({jobs.PARCEL}, 'Henderson''s Parcel'" in SEED_SQL
    assert f"({jobs.SEALED_BOX}, 'Sealed Box'" in SEED_SQL
    assert f"({jobs.RAW_FISH}, 'Raw Fish'" in SEED_SQL


# --- Talking and accepting -------------------------------------------------


@pytest.mark.parametrize("line", ["talk red", "talk to Red", "ask for red", "TALK WITH RED"])
async def test_ways_to_ask_for_red(alice, line):
    await alice.at(SALOON)
    assert "freight wagon" in await alice.type(line)


async def test_talking_to_nobody_in_particular(alice):
    assert "nobody here" in await alice.type("talk")
    await alice.at(SALOON)
    assert "You see: Bartender Jake" in await alice.type("talk")
    assert "Talk to whom" in await alice.type("talk gertrude")
    assert "Table's full" in await alice.type("talk dan")
    await alice.at(DOCS)
    assert "Howdy." in await alice.type("talk")


async def test_accept_only_takes_what_was_just_offered_here(alice):
    await alice.at(SALOON)
    assert "talk to someone" in await alice.type("accept")
    await alice.type("talk red")
    assert "talk to someone" in await alice.type("accept smith")
    await alice.at(LIVERY)
    assert "talk to someone" in await alice.type("accept")
    assert await alice.job("bandits") is None


async def test_one_job_at_a_time(alice):
    await alice.take(SALOON, "red")
    assert "already have a job" in await alice.type("talk jake")
    alice.job_offer = ("fish", SALOON)
    assert "already have a job" in await alice.type("accept")
    assert "Hunt bandits" in await alice.type("quests")

    assert "give up" in await alice.type("abandon")
    assert "no job to abandon" in await alice.type("abandon")
    await alice.take(SALOON, "jake")


@pytest.mark.parametrize("job_id", ["bandits", "parcel", "fish"])
def test_honest_people_pay_what_they_say(job_id):
    job = jobs.JOBS[job_id]
    assert f"${job.pay:.0f}" in job.pitch


# --- Honest jobs -----------------------------------------------------------


async def test_parcel(alice):
    await alice.take(MERCANTILE, "henderson")
    assert "counting on that" in await alice.type("drop parcel")
    assert "Not done yet" in await alice.type("talk henderson")

    await alice.at(DOCS)
    assert "+$8.00" in await alice.type("talk doc")
    assert (await alice.character()).money == Decimal("58.00")
    assert await jobs._count(alice.session, 1, jobs.PARCEL) == 0
    assert "Howdy." in await alice.type("talk doc")
    assert "Behind you" in await alice.type("jobs")


async def test_parcel_needs_room_in_the_pack(alice):
    for _ in range(20):
        alice.session.add(CharacterInventory(character_id=1, item_definition_id=KNIFE))
    await alice.at(MERCANTILE)
    await alice.type("talk henderson")
    assert "can't carry it" in await alice.type("accept")
    assert await alice.job("parcel") is None


async def test_abandoning_the_parcel_gives_it_up(alice):
    await alice.take(MERCANTILE, "henderson")
    await alice.type("abandon")
    assert await jobs._count(alice.session, 1, jobs.PARCEL) == 0
    await alice.take(MERCANTILE, "henderson")


async def test_fish(alice):
    await alice.take(SALOON, "jake")
    await alice.give(jobs.RAW_FISH, 2)
    assert "2 in your pack" in await alice.type("talk jake")
    await alice.give(jobs.RAW_FISH, 2)

    assert "+$12.00" in await alice.type("talk jake")
    assert await jobs._count(alice.session, 1, jobs.RAW_FISH) == 1


async def test_bandit_hunt(alice, monkeypatch):
    await alice.take(SALOON, "red")
    monkeypatch.setattr(jobs, "BANDIT_HUNT_CHANCE", 1)
    for count in range(1, jobs.BANDITS_WANTED + 1):
        await alice.at(ROAD)
        assert "! COMBAT !" in await alice.type("go south")
        assert f"{count} of 3 bandits" in await beat_enemy(alice)

    await alice.at(ROAD)
    assert "COMBAT" not in await alice.type("go south")
    await alice.at(SALOON)
    assert "+$45.00" in await alice.type("talk red")
    assert (await alice.character()).money == Decimal("95.00")


async def test_only_bandits_count_and_only_on_the_job(alice):
    combat = combat_commands.get_combat_system()
    alice_row = await alice.character()
    bandit = combat.create_enemy(EnemyType.BANDIT)
    assert (await jobs.record_victory(alice.session, alice_row, bandit, combat)).message is None

    await alice.take(SALOON, "red")
    snake = combat.create_enemy(EnemyType.RATTLESNAKE)
    await jobs.record_victory(alice.session, alice_row, snake, combat)
    assert (await alice.job("bandits")).progress == 0


async def test_honest_jobs_come_back_after_a_day(alice):
    await alice.take(MERCANTILE, "henderson")
    await alice.at(DOCS)
    await alice.type("talk doc")
    await alice.at(MERCANTILE)
    assert "tomorrow" in await alice.type("talk henderson")
    assert "talk to someone" in await alice.type("accept")

    (await alice.job("parcel")).finished_at = (
        datetime.now(timezone.utc) - jobs.REPEAT_DELAY - timedelta(seconds=1))
    await alice.take(MERCANTILE, "henderson")
    await alice.at(DOCS)
    await alice.type("talk doc")
    assert "x2" in await alice.type("jobs")


# --- Traps -----------------------------------------------------------------


@pytest.mark.parametrize("room, person, job_id", [
    (LIVERY, "slim", "shortcut"), (SALOON, "smith", "box"),
])
async def test_traps_warn_first_and_can_be_left(alice, room, person, job_id):
    await alice.take(room, person)
    await alice.at(ROAD)

    assert "hint: you can still turn back" in await alice.type("go south")
    assert current_enemy() is None
    await alice.type("go north")
    assert current_enemy() is None
    assert "give up" in await alice.type("abandon")
    await alice.at(ROAD)
    await alice.type("go south")
    await alice.type("go south")
    assert current_enemy() is None


async def spring(alice, room, person):
    await alice.take(room, person)
    await alice.at(ROAD)
    await alice.type("go south")
    return await alice.type("go south")


async def test_beating_the_ambush(alice):
    assert "Slim sends his regards" in await spring(alice, LIVERY, "slim")
    assert current_enemy().max_health == jobs.AMBUSHER_HEALTH

    text = await beat_enemy(alice)
    assert "second bandit" in text and "(try typing: ATTACK or FLEE)" in text
    text = await beat_enemy(alice)
    assert "+$18.00" in text and current_enemy() is None

    assert (await alice.character()).money == Decimal("68.00")
    assert "came out ahead" in await alice.type("jobs")
    await alice.at(LIVERY)
    assert "goes pale" in await alice.type("talk slim")
    await alice.at(SQUARE)
    assert "(torn down)" in await alice.type("read board")
    assert "torn corner" in await alice.type("read 3")


async def test_a_trap_springs_only_once_however_it_ends(alice):
    await spring(alice, LIVERY, "slim")
    combat_commands.get_combat_system().rng.randint = lambda low, high: low
    assert "You escaped" in await alice.type("flee")

    assert (await alice.job("shortcut")).status == jobs.SPRUNG
    assert "got the better of you" in await alice.type("jobs")
    await alice.type("go south")
    assert current_enemy() is None
    await alice.at(LIVERY)
    assert "goes pale" in await alice.type("talk slim")
    alice.job_offer = ("shortcut", LIVERY)
    assert "isn't on offer" in await alice.type("accept")


async def test_the_box(alice):
    await alice.at(SALOON)
    assert "sweating" in await alice.type("talk smith")
    await alice.type("accept")
    assert "air holes" in await alice.type("examine box")
    await alice.type("abandon")

    assert "rattlesnake drops at your feet" in await spring(alice, SALOON, "smith")
    assert await jobs._count(alice.session, 1, jobs.SEALED_BOX) == 0
    assert "+$8.00" in await beat_enemy(alice)


async def test_taking_the_box_to_the_sheriff(alice):
    await alice.take(SALOON, "smith")
    await alice.at(SHERIFFS)
    assert "+$12.00" in await alice.type("talk sheriff")
    assert await jobs._count(alice.session, 1, jobs.SEALED_BOX) == 0
    assert (await alice.job("box")).status == jobs.DONE
    assert "Howdy." in await alice.type("talk sheriff")


async def test_no_job_business_during_a_fight(alice):
    await spring(alice, LIVERY, "slim")
    for line in ("talk red", "accept", "abandon"):
        assert "middle of a fight" in await alice.type(line)


async def test_no_job_means_a_quiet_walk(alice):
    combat = combat_commands.get_combat_system()
    event = await jobs.travel(alice.session, await alice.character(), "desert", combat,
                              rng=random.Random(1))
    assert event.message is None and event.enemy is None


# --- Names and directions -------------------------------------------------


@pytest.mark.parametrize("name, found", [
    ("miss wells", True), ("wells", True), ("sarah", True), ("miss sarah wells", True),
    ("mis wel", True), ("", False), ("miss jones", False), ("jake", False),
])
def test_part_of_a_name_is_enough(name, found):
    wells = NpcDefinition(name="Miss Sarah Wells")
    assert (jobs.find_person([wells], name) is wells) is found


def test_every_word_of_a_name_counts():
    people = [NpcDefinition(name="Mr. Henderson"), NpcDefinition(name="Mr. Smith")]
    assert jobs.find_person(people, "mr smith") is people[1]
    assert jobs.find_person(people, "mr. smith") is people[1]


@pytest.mark.parametrize("seed", range(12))
def test_directions_lead_to_the_river(seed):
    wilderness = MapGenerator(seed=seed).generate()
    text = describe_river(wilderness)
    x, y = wilderness.entry_point
    step = {"east": (x + 1, y), "west": (x - 1, y)}[re.search(r"Set off (\w+)\.", text)[1]]
    assert wilderness.cells[step].is_passable

    offset = re.search(r"river is (.*) of there", text)[1]
    moves = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}
    for count, way in re.findall(r"(\d+) (\w+)", offset):
        x, y = x + int(count) * moves[way][0], y + int(count) * moves[way][1]
    assert wilderness.cells[(x, y)].terrain == TerrainType.RIVER


async def test_the_way_to_the_river(alice):
    river = describe_river()
    assert "river is" in river
    await alice.at(MERCANTILE)
    assert river not in await alice.type("talk henderson")
    alice.session.add(ItemDefinition(id=4, name="Fishing Pole", category="tool"))
    await alice.give(4)
    text = await alice.type("talk henderson")
    assert river in text and text.endswith("(try typing: ACCEPT)")

    await alice.at(SALOON)
    assert river not in await alice.type("talk jake")
    assert river in await alice.type("accept")
    assert river in await alice.type("talk jake")


async def test_no_map_no_directions(alice, monkeypatch):
    monkeypatch.setattr("src.game.wilderness._wilderness_manager", WildernessManager())
    assert describe_river() is None
    await alice.take(SALOON, "jake")


async def test_walking_while_parched_says_what_to_do(alice):
    (await alice.character()).thirst = 11
    await alice.at(SQUARE)
    alice.session.add(RoomExit(from_room_id=SQUARE, to_room_id=ROAD, direction="south"))
    alice.session.add(ItemDefinition(id=10, name="Canteen", category="container"))
    await alice.give(10)
    assert "dying of thirst! (try typing: DRINK)" in await alice.type("go south")


# --- Suggestions -----------------------------------------------------------


def test_suggestion_style():
    assert try_typing("read board") == "(try typing: READ BOARD)"
    assert try_typing("attack", "flee") == "(try typing: ATTACK or FLEE)"
    assert try_typing("a", "b", "c") == "(try typing: A, B or C)"
    assert hint("mind the snakes.") == "hint: mind the snakes."


@pytest.mark.parametrize("room, person", [(room, name) for _, name, room in PEOPLE])
async def test_the_suggested_name_works(alice, room, person):
    """TALK and the last word of a name always finds that person."""
    await alice.at(room)
    people = await jobs.get_people(alice.session, room)
    assert jobs.find_person(people, person.split()[-1]).name == person


def test_no_suggestions_in_the_old_styles():
    old = re.compile(r"""\b(?:[Tt]ype|Use|Try) (?:'|[A-Z]{3,}\b)|Commands: |ATTACK or FLEE""")
    source = Path(__file__).parent.parent / "src"
    found = [
        f"{path.name}: {line.strip()}"
        for path in source.rglob("*.py") if path.name != "hints.py"
        for line in path.read_text().splitlines() if old.search(line)
    ]
    assert found == []
