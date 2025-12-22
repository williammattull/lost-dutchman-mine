"""Tests for room system."""

import pytest
from src.game.room import Room, RoomExit, RoomManager


class TestRoom:
    """Tests for Room class."""

    def test_room_creation(self):
        """Test creating a room."""
        room = Room(
            id=1,
            name="Test Room",
            description="A test room description.",
            description_night="A dark test room.",
            room_type="town",
        )
        assert room.id == 1
        assert room.name == "Test Room"
        assert room.room_type == "town"

    def test_room_get_description_day(self):
        """Test getting daytime description."""
        room = Room(
            id=1,
            name="Test Room",
            description="Daytime description.",
            description_night="Nighttime description.",
        )
        assert room.get_description(is_night=False) == "Daytime description."

    def test_room_get_description_night(self):
        """Test getting nighttime description."""
        room = Room(
            id=1,
            name="Test Room",
            description="Daytime description.",
            description_night="Nighttime description.",
        )
        assert room.get_description(is_night=True) == "Nighttime description."

    def test_room_get_description_night_fallback(self):
        """Test night description falls back to day when not set."""
        room = Room(
            id=1,
            name="Test Room",
            description="Only daytime description.",
        )
        assert room.get_description(is_night=True) == "Only daytime description."

    def test_room_exits(self):
        """Test room exit management."""
        room = Room(
            id=1,
            name="Test Room",
            description="A room with exits.",
            exits={
                "north": RoomExit(direction="north", to_room_id=2),
                "south": RoomExit(direction="south", to_room_id=3),
            }
        )

        assert room.get_exit_directions() == ["north", "south"]
        assert room.get_exit("north").to_room_id == 2
        assert room.get_exit("NORTH").to_room_id == 2  # Case insensitive
        assert room.get_exit("east") is None


class TestRoomExit:
    """Tests for RoomExit class."""

    def test_exit_creation(self):
        """Test creating an exit."""
        exit = RoomExit(
            direction="north",
            to_room_id=2,
            description="A doorway leads north.",
        )
        assert exit.direction == "north"
        assert exit.to_room_id == 2
        assert exit.description == "A doorway leads north."
