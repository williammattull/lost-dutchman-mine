"""Tests for the map generator."""

import pytest
from src.world_gen.map_generator import (
    MapGenerator,
    WildernessMap,
    WildernessCell,
    TerrainType,
)


class TestWildernessCell:
    """Test WildernessCell dataclass."""

    def test_cell_creation(self):
        """Test creating a wilderness cell."""
        cell = WildernessCell(x=5, y=10, terrain=TerrainType.DESERT)
        assert cell.x == 5
        assert cell.y == 10
        assert cell.terrain == TerrainType.DESERT
        assert cell.elevation == 0
        assert cell.is_passable is True

    def test_high_mountain_impassable(self):
        """Test that very high mountains are impassable."""
        cell = WildernessCell(
            x=0, y=0, terrain=TerrainType.MOUNTAIN, elevation=9
        )
        assert cell.is_passable is False

    def test_moderate_mountain_passable(self):
        """Test that moderate mountains are passable."""
        cell = WildernessCell(
            x=0, y=0, terrain=TerrainType.MOUNTAIN, elevation=7
        )
        assert cell.is_passable is True

    def test_movement_cost_road(self):
        """Test road has low movement cost."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.ROAD)
        assert cell.movement_cost == 1

    def test_movement_cost_mountain(self):
        """Test mountain has high movement cost."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.MOUNTAIN, elevation=6)
        # Base cost 4 + elevation // 3 = 4 + 2 = 6
        assert cell.movement_cost == 6

    def test_movement_cost_desert(self):
        """Test desert has moderate movement cost."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.DESERT)
        assert cell.movement_cost == 2

    def test_thirst_multiplier_desert(self):
        """Test desert doubles thirst drain."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.DESERT)
        assert cell.thirst_multiplier == 2.0

    def test_thirst_multiplier_river(self):
        """Test river halves thirst drain."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.RIVER)
        assert cell.thirst_multiplier == 0.5

    def test_thirst_multiplier_oasis(self):
        """Test oasis halves thirst drain."""
        cell = WildernessCell(x=0, y=0, terrain=TerrainType.OASIS)
        assert cell.thirst_multiplier == 0.5


class TestWildernessMap:
    """Test WildernessMap dataclass."""

    def test_map_creation(self):
        """Test creating a wilderness map."""
        wilderness = WildernessMap(width=10, height=10)
        assert wilderness.width == 10
        assert wilderness.height == 10
        assert len(wilderness.cells) == 0

    def test_is_valid_coord(self):
        """Test coordinate validation."""
        wilderness = WildernessMap(width=10, height=10)
        assert wilderness.is_valid_coord(0, 0) is True
        assert wilderness.is_valid_coord(9, 9) is True
        assert wilderness.is_valid_coord(-1, 0) is False
        assert wilderness.is_valid_coord(0, 10) is False

    def test_get_cell(self):
        """Test getting a cell."""
        wilderness = WildernessMap(width=10, height=10)
        wilderness.cells[(5, 5)] = WildernessCell(
            x=5, y=5, terrain=TerrainType.DESERT
        )
        cell = wilderness.get_cell(5, 5)
        assert cell is not None
        assert cell.terrain == TerrainType.DESERT

    def test_get_neighbors(self):
        """Test getting neighboring coordinates."""
        wilderness = WildernessMap(width=10, height=10)
        neighbors = wilderness.get_neighbors(5, 5)
        assert len(neighbors) == 4
        assert (5, 6) in neighbors  # South
        assert (5, 4) in neighbors  # North
        assert (6, 5) in neighbors  # East
        assert (4, 5) in neighbors  # West

    def test_get_neighbors_corner(self):
        """Test neighbors at corner."""
        wilderness = WildernessMap(width=10, height=10)
        neighbors = wilderness.get_neighbors(0, 0)
        assert len(neighbors) == 2
        assert (1, 0) in neighbors
        assert (0, 1) in neighbors


class TestMapGenerator:
    """Test MapGenerator class."""

    def test_deterministic_generation(self):
        """Test that same seed produces same map."""
        gen1 = MapGenerator(seed=12345)
        map1 = gen1.generate(width=20, height=20)

        gen2 = MapGenerator(seed=12345)
        map2 = gen2.generate(width=20, height=20)

        # Check same cells
        for coord in map1.cells:
            assert coord in map2.cells
            assert map1.cells[coord].terrain == map2.cells[coord].terrain
            assert map1.cells[coord].elevation == map2.cells[coord].elevation

    def test_generates_all_cells(self):
        """Test that generator creates all cells."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=30, height=30)
        assert len(wilderness.cells) == 30 * 30

    def test_places_caves(self):
        """Test that caves are placed."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50, num_caves=8)
        assert len(wilderness.caves) > 0
        assert len(wilderness.caves) <= 8

    def test_places_mines(self):
        """Test that mines are placed."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50, num_mines=5)
        assert len(wilderness.mines) > 0
        assert len(wilderness.mines) <= 5

    def test_places_lost_dutchman(self):
        """Test that Lost Dutchman Mine is placed."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50)
        assert wilderness.lost_dutchman_location is not None

        x, y = wilderness.lost_dutchman_location
        cell = wilderness.get_cell(x, y)
        assert cell.is_lost_dutchman is True
        assert cell.terrain == TerrainType.MINE_ENTRANCE

    def test_generates_river(self):
        """Test that a river is generated."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50)
        assert len(wilderness.river_path) > 0

        # Verify river cells
        for x, y in wilderness.river_path:
            cell = wilderness.get_cell(x, y)
            assert cell.terrain == TerrainType.RIVER

    def test_generates_road(self):
        """Test that a road is generated."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50)
        assert len(wilderness.road_path) > 0

    def test_places_landmarks(self):
        """Test that landmarks are placed."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50)

        landmarks = [
            cell for cell in wilderness.cells.values()
            if cell.has_landmark
        ]
        assert len(landmarks) > 0

    def test_places_oases(self):
        """Test that oases are placed."""
        gen = MapGenerator(seed=42)
        wilderness = gen.generate(width=50, height=50)

        oases = [
            cell for cell in wilderness.cells.values()
            if cell.terrain == TerrainType.OASIS
        ]
        assert len(oases) > 0


class TestTerrainTypes:
    """Test terrain type definitions."""

    def test_all_terrain_types_have_values(self):
        """Test all terrain types have string values."""
        for terrain in TerrainType:
            assert isinstance(terrain.value, str)

    def test_terrain_values_unique(self):
        """Test terrain type values are unique."""
        values = [t.value for t in TerrainType]
        assert len(values) == len(set(values))
