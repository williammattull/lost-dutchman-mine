"""The Desert Road must lead into the wilderness on a freshly built database.

Regression test: the server caches the town rooms at startup, before the
wilderness exists. The Desert Road was cached with only its north exit, so on
a new database nobody could walk south out of town.
"""

import pytest

from src.database.models import Room, RoomExit
from src.game.room import RoomManager
from src.game.wilderness import WildernessManager

DESERT_ROAD = 10
TOWN_SQUARE = 1


@pytest.fixture
async def town(db_session):
    db_session.add(Room(id=TOWN_SQUARE, name="Town Square", description="d", room_type="town"))
    db_session.add(Room(id=DESERT_ROAD, name="Desert Road", description="d", room_type="town"))
    db_session.add(RoomExit(from_room_id=DESERT_ROAD, to_room_id=TOWN_SQUARE, direction="north"))
    await db_session.commit()
    return db_session


async def test_desert_road_leads_south_after_a_first_start(town, monkeypatch):
    rooms = RoomManager()
    monkeypatch.setattr("src.game.room._room_manager", rooms)

    # Startup order: preload the town, then build the wilderness
    await rooms.preload_rooms(town, room_type="town")
    assert set(rooms._cache[DESERT_ROAD].exits) == {"north"}

    wilderness = WildernessManager()
    await wilderness.initialize(town, seed=42)

    road = await rooms.get_room(town, DESERT_ROAD)
    assert "south" in road.exits
    entry = await rooms.get_room(town, road.exits["south"].to_room_id)
    assert entry.room_type == "wilderness"
    assert entry.exits["north"].to_room_id == DESERT_ROAD
