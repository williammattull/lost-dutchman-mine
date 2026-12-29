"""Finding the four map pieces, and what they reveal."""

from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import pytest

from src.commands import activities, basic, combat, economy, inventory, quest as quest_commands
from src.commands import wilderness as wilderness_commands
from src.database.models import (
    Character, CharacterInventory, ItemDefinition, Player, Room,
)
from src.game import quest
from src.game.bounty import BountySystem
from src.game.wilderness import WildernessManager
from src.server.command_parser import registry
from src.server.game_loop import get_wilderness_seed
from src.world_gen.map_generator import MapGenerator

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
SHERIFF = 7
GAZETTE = quest.GAZETTE_ROOM_ID


class Player1:
    """A connection that records what the player sees."""

    character_id = 1

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def type(self, line):
        self.sent = []
        assert await registry.execute(self, line)
        return "\n".join(self.sent)


@pytest.fixture
async def world(db_session, monkeypatch):
    """A generated wilderness, the Gazette and one character with $60."""
    db_session.add_all([
        Room(id=10, name="Desert Road", description="d"),
        Room(id=GAZETTE, name="Gazette", description="d"),
        Room(id=SHERIFF, name="Sheriff", description="d"),
        ItemDefinition(id=2, name="Pickaxe", category="tool"),
        ItemDefinition(id=5, name="Lantern", category="tool"),
        *(ItemDefinition(id=piece, name=f"Map Piece {piece}", category="map")
          for piece in quest.ALL_PIECES),
        Player(id=1, username="alice", password_hash="x"),
        Character(id=1, player_id=1, name="Alice", money=Decimal("60.00"),
                  current_room_id=GAZETTE),
    ])
    await db_session.commit()

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session
            await db_session.commit()

    monkeypatch.setattr("src.game.room._room_manager", None)
    manager = WildernessManager()
    monkeypatch.setattr("src.game.wilderness._wilderness_manager", manager)
    manager._wilderness_map = MapGenerator(seed=42).generate()
    for module in (activities, basic, combat, economy, inventory, quest_commands, wilderness_commands):
        monkeypatch.setattr(module, "get_database", FakeDatabase)
    return db_session


async def give(session, *pieces):
    for piece in pieces:
        await quest.give_piece(session, 1, piece)
    await session.commit()


async def move_to(session, position):
    """Put Alice in a wilderness cell, saving just that one room."""
    room_id = 1000 + position[1] * 50 + position[0]
    terrain = MapGenerator(seed=42).generate().cells[position].terrain.value
    await session.merge(Room(id=room_id, name="Cell", description="d", room_type="wilderness",
                             x_coord=position[0], y_coord=position[1], terrain=terrain))
    alice = await session.get(Character, 1)
    alice.current_room_id = room_id
    await session.commit()
    return alice


def landmark():
    cells = MapGenerator(seed=42).generate().cells.values()
    return next((c.x, c.y) for c in cells if quest.is_searchable(c))


# --- Clues -----------------------------------------------------------------


@pytest.mark.parametrize("seed", range(15))
def test_clues_are_true_and_none_gives_the_spot_away(seed):
    wilderness = MapGenerator(seed=seed).generate()
    x, y = wilderness.lost_dutchman_location

    clues = quest.get_clues(wilderness)

    low, high = quest._band(x, 10, 50)
    assert low <= x <= high < 50 and f"between {low} and {high} across" in clues[quest.PIECE_SW]
    low, high = quest._band(y, 4, 50)
    assert low <= y <= high and f"between {low} and {high} down" in clues[quest.PIECE_SE]
    assert "from " in clues[quest.PIECE_NE]
    assert not any(f"({x}, {y})" in clue for clue in clues.values())
    partial = quest.describe_map(wilderness, quest.ALL_PIECES - {quest.PIECE_NW})
    assert not any(f"({x}, {y})" in line for line in partial)
    assert any(f"({x}, {y})" in line for line in quest.describe_map(wilderness, quest.ALL_PIECES))


def test_bearings():
    assert quest.Bearing(-3, -4).compass() == "northwest"
    assert quest.Bearing(9, 1).compass() == "east"
    assert quest.Bearing(0, 5).compass() == "south"
    assert quest.Bearing(-22, -48).steps() == "48 north and 22 west"


def test_piece_ids_match_the_seed_data():
    for piece, name in quest.PIECE_NAMES.items():
        short = name.replace("north", "N").replace("south", "S").replace("east", "E").replace("west", "W")
        assert f"({piece}, 'Map Piece ({short})'" in SEED_SQL


# --- Sources ---------------------------------------------------------------


async def test_a_piece_is_given_once_even_to_a_full_pack(world):
    world.add_all([CharacterInventory(character_id=1, item_definition_id=2) for _ in range(20)])

    assert "1 of 4" in await quest.give_piece(world, 1, quest.PIECE_SW)
    assert await quest.give_piece(world, 1, quest.PIECE_SW) is None
    assert await quest.get_pieces(world, 1) == {quest.PIECE_SW}


async def test_searching_a_landmark(world, monkeypatch):
    player = Player1()
    alice = await world.get(Character, 1)
    assert "nothing worth searching" in await player.type("search")

    await move_to(world, landmark())
    monkeypatch.setattr(quest, "SEARCH_CHANCE", 0)
    assert "Nothing this time" in await player.type("search")
    assert alice.fatigue == quest.SEARCH_FATIGUE

    monkeypatch.setattr(quest, "SEARCH_CHANCE", 1)
    alice.fatigue = quest.MAX_SEARCH_FATIGUE
    assert "too exhausted" in await player.type("search")
    alice.fatigue = 0
    assert "southwest piece" in await player.type("search")
    assert "already found" in await player.type("search")


async def test_mine_and_oases_are_not_searchable(world):
    wilderness = MapGenerator(seed=42).generate()
    for cell in wilderness.cells.values():
        if cell.is_lost_dutchman or cell.landmark_name == MapGenerator.OASIS_NAME:
            assert not quest.is_searchable(cell)


@pytest.mark.parametrize("site, found", [("caves", True), ("mines", False)])
async def test_only_caves_hold_the_southeast_piece(world, monkeypatch, site, found):
    monkeypatch.setattr(quest, "CAVE_CHANCE", 1)
    world.add_all([CharacterInventory(character_id=1, item_definition_id=i) for i in (2, 5)])
    await move_to(world, getattr(MapGenerator(seed=42).generate(), site)[0])

    assert ("southeast piece" in await Player1().type("mine")) == found


@pytest.mark.parametrize("from_poster", [True, False])
async def test_poster_bounties_come_with_the_northeast_piece(world, monkeypatch, from_poster):
    bounties = BountySystem(seed=1)
    monkeypatch.setattr("src.game.bounty._bounty_system", bounties)
    if from_poster:
        bounties.capture_criminal(1, 1)
    else:
        bounties.record_kill("Bandit", Decimal("20"), 1)
    (await world.get(Character, 1)).current_room_id = SHERIFF

    assert ("northeast piece" in await Player1().type("bounty collect")) == from_poster


def test_wanted_board_never_empties():
    bounties = BountySystem(seed=1)
    for criminal in bounties.get_wanted_list():
        bounties.capture_criminal(criminal.id, 1)

    assert bounties.get_wanted_list()


async def test_miss_wells_sells_the_last_piece(world):
    player = Player1()
    alice = await world.get(Character, 1)
    assert "wanted posters" in await player.type("list")
    assert "other three" in await player.type("buy map piece")

    await give(world, quest.PIECE_SW, quest.PIECE_SE, quest.PIECE_NE)
    assert "$50.00" in await player.type("list")
    alice.money = Decimal("49.99")
    assert "can't afford" in await player.type("buy map")

    alice.money = Decimal("60.00")
    assert "complete" in await player.type("buy map")
    assert alice.money == Decimal("10.00")
    assert "already have" in await player.type("buy map")
    assert alice.money == Decimal("10.00")


# --- Reading the map -------------------------------------------------------


async def test_read_map_and_wildmap(world):
    player = Player1()
    assert "Miss Wells" in await player.type("read map")

    await give(world, quest.PIECE_SW)
    text = await player.type("read map")
    assert "1 of 4" in text and text.count("(missing)") == 3 and "(3, 1)" not in text

    await move_to(world, (4, 3))
    await WildernessManager.mark_explored(quest_commands.get_wilderness_manager(), world, 1, 4, 3)
    assert "X marks" not in await player.type("wildmap")

    await give(world, *quest.ALL_PIECES)
    assert "at (3, 1). From here that's 2 north and 1 west" in await player.type("read map")
    assert "X marks" in await player.type("wildmap")


# --- World setup -----------------------------------------------------------


def test_every_landmark_can_be_reached():
    for seed in (42, *range(15)):
        wilderness = MapGenerator(seed=seed).generate()
        for position, cell in wilderness.cells.items():
            if cell.has_landmark:
                assert all(step.is_passable for step in wilderness._cheapest_path(position))


@pytest.mark.parametrize("value, seed", [("", None), ("42", 42), (" 7 ", 7)])
def test_seed_setting(monkeypatch, value, seed):
    monkeypatch.setenv("WILDERNESS_SEED", value)
    assert get_wilderness_seed() == seed


def test_bad_seed_setting_is_explained(monkeypatch):
    monkeypatch.setenv("WILDERNESS_SEED", "gold")
    with pytest.raises(ValueError, match="WILDERNESS_SEED"):
        get_wilderness_seed()
