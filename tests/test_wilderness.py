"""Tests for the wilderness system."""

import pytest
from src.game.wilderness import (
    WildernessManager,
    TERRAIN_DESCRIPTIONS,
    TERRAIN_NIGHT_DESCRIPTIONS,
)
from src.world_gen.map_generator import TerrainType


class TestTerrainDescriptions:
    """Test terrain description definitions."""

    def test_all_terrain_types_have_descriptions(self):
        """Test all terrain types have day descriptions."""
        for terrain in TerrainType:
            assert terrain in TERRAIN_DESCRIPTIONS
            assert len(TERRAIN_DESCRIPTIONS[terrain]) > 0

    def test_all_terrain_types_have_night_descriptions(self):
        """Test all terrain types have night descriptions."""
        for terrain in TerrainType:
            assert terrain in TERRAIN_NIGHT_DESCRIPTIONS
            assert len(TERRAIN_NIGHT_DESCRIPTIONS[terrain]) > 0

    def test_descriptions_are_strings(self):
        """Test descriptions are non-empty strings."""
        for terrain, descs in TERRAIN_DESCRIPTIONS.items():
            for desc in descs:
                assert isinstance(desc, str)
                assert len(desc) > 0

    def test_night_descriptions_are_strings(self):
        """Test night descriptions are non-empty strings."""
        for terrain, desc in TERRAIN_NIGHT_DESCRIPTIONS.items():
            assert isinstance(desc, str)
            assert len(desc) > 0


class TestWildernessManager:
    """Test WildernessManager class."""

    def test_manager_creation(self):
        """Test creating wilderness manager."""
        manager = WildernessManager()
        assert manager.get_map() is None  # Not initialized yet

    def test_room_id_for_coords(self):
        """Test room ID calculation from coordinates."""
        manager = WildernessManager()
        # Manually set a map for testing
        from src.world_gen.map_generator import WildernessMap
        manager._wilderness_map = WildernessMap(width=50, height=50)

        # Room ID = base + y * width + x
        room_id = manager.get_room_id_for_coords(5, 10)
        expected = 1000 + 10 * 50 + 5  # 1505
        assert room_id == expected

    def test_coords_for_room_id(self):
        """Test coordinate calculation from room ID."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessMap
        manager._wilderness_map = WildernessMap(width=50, height=50)

        # Test a known room ID
        room_id = 1000 + 10 * 50 + 5  # (5, 10)
        coords = manager.get_coords_for_room_id(room_id)
        assert coords == (5, 10)

    def test_coords_for_invalid_room_id(self):
        """Test invalid room ID returns None."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessMap
        manager._wilderness_map = WildernessMap(width=50, height=50)

        # Room ID below base
        coords = manager.get_coords_for_room_id(500)
        assert coords is None

    def test_coords_for_uninitialized_manager(self):
        """Test getting coords when not initialized."""
        manager = WildernessManager()
        coords = manager.get_coords_for_room_id(1500)
        assert coords is None

    def test_get_cell(self):
        """Test getting a cell."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessMap, WildernessCell
        manager._wilderness_map = WildernessMap(width=50, height=50)
        manager._wilderness_map.cells[(5, 5)] = WildernessCell(
            x=5, y=5, terrain=TerrainType.DESERT
        )

        cell = manager.get_cell(5, 5)
        assert cell is not None
        assert cell.terrain == TerrainType.DESERT

    def test_get_cell_not_found(self):
        """Test getting a non-existent cell."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessMap
        manager._wilderness_map = WildernessMap(width=50, height=50)

        cell = manager.get_cell(999, 999)
        assert cell is None

    def test_wilderness_room_base(self):
        """Test wilderness room base ID."""
        assert WildernessManager.WILDERNESS_ROOM_BASE == 1000


class TestRoomNameGeneration:
    """Test room name generation."""

    def test_lost_dutchman_name(self):
        """Test Lost Dutchman Mine gets special name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=10,
            terrain=TerrainType.MINE_ENTRANCE,
            is_lost_dutchman=True
        )
        name = manager._generate_room_name(cell, 10, 10)
        assert name == "The Lost Dutchman Mine"

    def test_landmark_name(self):
        """Test landmark gets its name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=10,
            terrain=TerrainType.MOUNTAIN,
            has_landmark=True,
            landmark_name="Weaver's Needle"
        )
        name = manager._generate_room_name(cell, 10, 10)
        assert name == "Weaver's Needle"

    def test_high_peak_name(self):
        """Test high mountain gets special name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=10,
            terrain=TerrainType.MOUNTAIN,
            elevation=8
        )
        name = manager._generate_room_name(cell, 10, 10)
        assert name == "High Mountain Peak"

    def test_mountain_ridge_name(self):
        """Test mid-elevation mountain gets ridge name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=10,
            terrain=TerrainType.MOUNTAIN,
            elevation=6
        )
        name = manager._generate_room_name(cell, 10, 10)
        assert name == "Mountain Ridge"

    def test_generic_terrain_name(self):
        """Test generic terrain gets coordinate name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=15,
            terrain=TerrainType.DESERT
        )
        name = manager._generate_room_name(cell, 10, 15)
        assert "Desert" in name
        assert "(10, 15)" in name

    def test_cave_entrance_name(self):
        """Test cave entrance gets proper name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=15,
            terrain=TerrainType.CAVE_ENTRANCE
        )
        name = manager._generate_room_name(cell, 10, 15)
        assert "Cave" in name

    def test_oasis_name(self):
        """Test oasis gets proper name."""
        manager = WildernessManager()
        from src.world_gen.map_generator import WildernessCell

        cell = WildernessCell(
            x=10, y=15,
            terrain=TerrainType.OASIS
        )
        name = manager._generate_room_name(cell, 10, 15)
        assert "Oasis" in name
