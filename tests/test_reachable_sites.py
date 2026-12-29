"""Every cave and mine, above all the Lost Dutchman, must be reachable on foot."""

import pytest
from sqlalchemy import func, select

from src.database.models import ExploredCell, Room, RoomExit
from src.game.wilderness import WildernessManager
from src.world_gen.map_generator import MapGenerator, WildernessMap

SERVER_SEED = 42
DESERT_ROAD = 10


def sites(wilderness):
    return [wilderness.lost_dutchman_location, *wilderness.caves, *wilderness.mines]


def walkable(wilderness):
    """Cells reachable from the entry point, by a plain flood fill."""
    seen, todo = {wilderness.entry_point}, [wilderness.entry_point]
    while todo:
        for step in wilderness.get_steps(*todo.pop()):
            if step not in seen and wilderness.cells[step].is_passable:
                seen.add(step)
                todo.append(step)
    return seen


async def rooms_reachable_by_exits(session):
    exits = {}
    for row in await session.execute(select(RoomExit.from_room_id, RoomExit.to_room_id)):
        exits.setdefault(row.from_room_id, []).append(row.to_room_id)
    seen, todo = {DESERT_ROAD}, [DESERT_ROAD]
    while todo:
        for room_id in exits.get(todo.pop(), []):
            if room_id not in seen:
                seen.add(room_id)
                todo.append(room_id)
    return seen


@pytest.mark.parametrize("seed", [SERVER_SEED, *range(40)])
def test_generated_sites_are_reachable(seed):
    wilderness = MapGenerator(seed=seed).generate()

    assert wilderness.lost_dutchman_location
    assert set(sites(wilderness)) <= walkable(wilderness)


def test_most_peaks_stay_impassable():
    wilderness = MapGenerator(seed=SERVER_SEED).generate()

    assert sum(not cell.is_passable for cell in wilderness.cells.values()) > 100


@pytest.fixture
async def town(db_session, monkeypatch):
    monkeypatch.setattr("src.game.room._room_manager", None)
    db_session.add(Room(id=DESERT_ROAD, name="Desert Road", description="d", room_type="town"))
    await db_session.commit()
    return db_session


async def test_saved_exits_reach_the_lost_dutchman(town):
    manager = WildernessManager()
    wilderness = await manager.initialize(town, seed=SERVER_SEED)

    reachable = await rooms_reachable_by_exits(town)

    assert {manager.get_room_id_for_coords(*site) for site in sites(wilderness)} <= reachable


async def test_restart_keeps_special_cells(town):
    before = await WildernessManager().initialize(town, seed=SERVER_SEED)
    after = await WildernessManager().initialize(town, seed=SERVER_SEED)

    assert after.lost_dutchman_location == before.lost_dutchman_location
    assert after.cells[after.lost_dutchman_location].is_lost_dutchman
    assert sum(cell.is_lost_dutchman for cell in after.cells.values()) == 1
    for position, cell in before.cells.items():
        restored = after.cells[position]
        assert restored.landmark_name == cell.landmark_name
        assert restored.has_landmark == cell.has_landmark
    # Exits, and so the walkable world, must not drift from restart to restart
    assert walkable(after) == walkable(before)


async def test_old_blocked_world_is_repaired_on_load(town, monkeypatch):
    # A world saved before paths were guaranteed
    with monkeypatch.context() as patch:
        patch.setattr(WildernessMap, "open_paths_to_sites", lambda self: [])
        old = WildernessManager()
        await old.initialize(town, seed=SERVER_SEED)
    dutchman = old.get_room_id_for_coords(*old.get_map().lost_dutchman_location)
    assert dutchman not in await rooms_reachable_by_exits(town)
    town.add(ExploredCell(character_id=1, x_coord=25, y_coord=49))
    await town.commit()

    wilderness = await WildernessManager().initialize(town, seed=SERVER_SEED)

    reachable = await rooms_reachable_by_exits(town)
    assert {old.get_room_id_for_coords(*site) for site in sites(wilderness)} <= reachable
    assert await town.scalar(select(func.count()).select_from(ExploredCell)) == 1

    # Repairing is a one-off: the next restart adds nothing
    count = select(func.count()).select_from(RoomExit)
    exits = await town.scalar(count)
    await WildernessManager().initialize(town, seed=SERVER_SEED)
    assert await town.scalar(count) == exits
