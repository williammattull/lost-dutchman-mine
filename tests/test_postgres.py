"""Tests against a real PostgreSQL built from scripts/init_db.sql.

The other tests use SQLite tables built from the ORM models, so they can't see
problems in the SQL script. Set TEST_DATABASE_URL to run these; the user needs
permission to create databases. Each test gets its own, dropped afterwards.
"""

import asyncio
import os
import uuid
from decimal import Decimal
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy import delete, func, select

from src.database.connection import Database
from src.database.models import (
    Character, CharacterInventory, ItemDefinition, MineClaim, NpcDefinition, Player, RoomNpc,
)
from src.game import jobs
from src.game.economy import EconomyManager
from src.game.inventory import InventoryManager
from src.game.jobs import JOB_ITEMS

SERVER_URL = os.getenv("TEST_DATABASE_URL")
SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
MERCANTILE = 3
PICKAXE = 2
CANTEEN = 10

pytestmark = pytest.mark.skipif(not SERVER_URL, reason="TEST_DATABASE_URL is not set")


async def run_sql(url, sql):
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


@pytest.fixture
async def url():
    name = f"dutchman_test_{uuid.uuid4().hex[:12]}"
    await run_sql(SERVER_URL, f"CREATE DATABASE {name}")
    try:
        url = f"{SERVER_URL.rsplit('/', 1)[0]}/{name}"
        await run_sql(url, SEED_SQL)
        yield url
    finally:
        await run_sql(SERVER_URL, f"DROP DATABASE {name} WITH (FORCE)")


@pytest.fixture
async def db(url):
    database = Database(url)
    await database.init()
    yield database
    await database.close()


async def add_character(session):
    player = Player(username="alice", password_hash="x")
    session.add(player)
    await session.flush()
    character = Character(player_id=player.id, name="Alice", money=Decimal("500.00"))
    session.add(character)
    await session.flush()
    return character


async def rows_of(session, item_id):
    result = await session.execute(
        select(CharacterInventory).where(CharacterInventory.item_definition_id == item_id)
    )
    return result.scalars().all()


async def test_rerunning_the_script_keeps_shops_open(url, db):
    await run_sql(url, SEED_SQL)

    async with db.session() as session:
        shop = await EconomyManager().get_shop(session, MERCANTILE)
        npcs = await session.scalar(select(func.count()).select_from(RoomNpc))
    assert shop.npc_name == "Mr. Henderson"
    assert npcs == 13


async def test_duplicated_shopkeepers_are_tolerated_then_cleaned_up(url, db):
    await run_sql(url, "DROP INDEX unique_room_npc")
    await run_sql(url, "INSERT INTO room_npcs (room_id, npc_definition_id) VALUES (3, 1)")

    async with db.session() as session:
        assert await EconomyManager().get_shop(session, MERCANTILE)

    await run_sql(url, SEED_SQL)

    async with db.session() as session:
        assert await session.scalar(select(func.count()).select_from(RoomNpc)) == 13


async def test_a_second_identical_tool_can_be_bought(db):
    economy = EconomyManager()
    async with db.session() as session:
        character = await add_character(session)
        for item_id, quantity in [(CANTEEN, 1), (CANTEEN, 1), (PICKAXE, 2)]:
            success, message = await economy.buy_item(session, character, item_id, quantity)
            assert success, message

        # Separate entries, so each wears out or empties on its own
        assert [row.quantity for row in await rows_of(session, CANTEEN)] == [1, 1]
        assert [row.quantity for row in await rows_of(session, PICKAXE)] == [1, 1]


async def test_non_stackable_items_need_a_slot_each(db):
    async with db.session() as session:
        character = await add_character(session)
        success, message = await InventoryManager().add_item(session, character.id, 71, 21)

    assert not success and "full" in message


async def test_startup_adds_claiming_to_an_old_database(url):
    await run_sql(url, "DROP TABLE mine_claims; ALTER TABLE characters DROP COLUMN claim_staked")
    database = Database(url)
    try:
        await database.init()
        async with database.session() as session:
            character = await add_character(session)
            await session.refresh(character)
            assert character.claim_staked is False
            session.add(MineClaim(character_id=character.id, character_name="Alice"))
            await session.flush()
            # The hall of fame outlives the character
            await session.execute(delete(Character))
            assert await session.scalar(select(MineClaim.character_name)) == "Alice"
    finally:
        await database.close()


async def test_startup_adds_the_notice_board_to_an_old_world(url):
    await run_sql(url, """
        DROP TABLE character_jobs;
        DELETE FROM room_npcs WHERE npc_definition_id >= 14;
        DELETE FROM npc_definitions WHERE id >= 14;
        DELETE FROM item_definitions WHERE id IN (77, 78);
    """)

    async def snapshot(database):
        async with database.session() as session:
            people = await session.execute(
                select(RoomNpc.room_id, NpcDefinition.name, NpcDefinition.dialogue,
                       NpcDefinition.description)
                .join(NpcDefinition).order_by(NpcDefinition.id))
            items = await session.execute(
                select(ItemDefinition.name, ItemDefinition.description, ItemDefinition.weight)
                .where(ItemDefinition.id.in_(JOB_ITEMS)).order_by(ItemDefinition.id))
            return people.all(), items.all()

    database = Database(url)
    try:
        for _ in range(2):  # Safe to repeat at every startup
            await database.init()
            upgraded = await snapshot(database)
            assert len(upgraded[0]) == 13 and len(upgraded[1]) == 2
        await run_sql(url, SEED_SQL)
        assert await snapshot(database) == upgraded

        async with database.session() as session:
            character = await add_character(session)
            success, message = await jobs.accept(session, character, "parcel")
            assert success, message
    finally:
        await database.close()


async def test_startup_lifts_the_old_one_of_each_rule(url):
    await run_sql(
        url,
        "ALTER TABLE character_inventory ADD UNIQUE (character_id, item_definition_id, condition)",
    )
    database = Database(url)
    try:
        await database.init()
        async with database.session() as session:
            character = await add_character(session)
            for _ in range(2):
                success, _ = await EconomyManager().buy_item(session, character, PICKAXE)
                assert success
    finally:
        await database.close()


async def test_database_restart_goes_unnoticed(url, db):
    async def use():
        async with db.session() as session:
            assert await session.scalar(select(func.count()).select_from(RoomNpc))
            await asyncio.sleep(0.05)  # Overlap, so that several connections are kept

    await asyncio.gather(*(use() for _ in range(3)))
    # What a restart does to every open connection
    await run_sql(url, "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                       "WHERE datname = current_database() AND pid <> pg_backend_pid()")

    await asyncio.gather(*(use() for _ in range(3)))
