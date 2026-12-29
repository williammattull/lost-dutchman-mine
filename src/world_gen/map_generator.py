"""Procedural wilderness map generator for Lost Dutchman Mine MUD.

Generates a coordinate-based wilderness map with various terrain types,
rivers, caves, and the Lost Dutchman Mine.
"""

import heapq
import logging
import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Tuple, Dict, Set

logger = logging.getLogger(__name__)


# Mountains this high can't be walked over
IMPASSABLE_ELEVATION = 9


class TerrainType(Enum):
    """Types of terrain in the wilderness."""
    DESERT = "desert"
    MOUNTAIN = "mountain"
    RIVER = "river"
    ROAD = "road"
    CAVE_ENTRANCE = "cave"
    MINE_ENTRANCE = "mine"
    OASIS = "oasis"


@dataclass
class WildernessCell:
    """Represents a single cell in the wilderness grid."""
    x: int
    y: int
    terrain: TerrainType
    elevation: int = 0  # 0-10, higher = more mountainous
    has_landmark: bool = False
    landmark_name: Optional[str] = None
    is_lost_dutchman: bool = False
    cave_id: Optional[int] = None  # Links to cave system if cave entrance

    @property
    def is_passable(self) -> bool:
        """Check if this cell can be walked through."""
        # Very high mountains are impassable
        if self.terrain == TerrainType.MOUNTAIN and self.elevation >= IMPASSABLE_ELEVATION:
            return False
        return True

    @property
    def movement_cost(self) -> int:
        """Get the fatigue cost to enter this cell."""
        costs = {
            TerrainType.ROAD: 1,
            TerrainType.DESERT: 2,
            TerrainType.RIVER: 3,  # Wading through
            TerrainType.MOUNTAIN: 4,
            TerrainType.CAVE_ENTRANCE: 2,
            TerrainType.MINE_ENTRANCE: 2,
            TerrainType.OASIS: 1,
        }
        base_cost = costs.get(self.terrain, 2)

        # Elevation adds to cost
        if self.terrain == TerrainType.MOUNTAIN:
            base_cost += self.elevation // 3

        return base_cost

    @property
    def thirst_multiplier(self) -> float:
        """Get thirst drain multiplier for this terrain."""
        multipliers = {
            TerrainType.DESERT: 2.0,
            TerrainType.MOUNTAIN: 1.5,
            TerrainType.RIVER: 0.5,  # Can drink from river
            TerrainType.ROAD: 1.5,
            TerrainType.OASIS: 0.5,
            TerrainType.CAVE_ENTRANCE: 1.0,
            TerrainType.MINE_ENTRANCE: 1.0,
        }
        return multipliers.get(self.terrain, 1.0)


@dataclass
class WildernessMap:
    """The complete wilderness map."""
    width: int
    height: int
    cells: Dict[Tuple[int, int], WildernessCell] = field(default_factory=dict)
    caves: List[Tuple[int, int]] = field(default_factory=list)
    mines: List[Tuple[int, int]] = field(default_factory=list)
    lost_dutchman_location: Optional[Tuple[int, int]] = None
    river_path: List[Tuple[int, int]] = field(default_factory=list)
    road_path: List[Tuple[int, int]] = field(default_factory=list)
    seed: int = 0

    def get_cell(self, x: int, y: int) -> Optional[WildernessCell]:
        """Get cell at coordinates."""
        return self.cells.get((x, y))

    def is_valid_coord(self, x: int, y: int) -> bool:
        """Check if coordinates are within map bounds."""
        return 0 <= x < self.width and 0 <= y < self.height

    def get_neighbors(self, x: int, y: int) -> List[Tuple[int, int]]:
        """Get valid neighboring coordinates."""
        neighbors = []
        for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
            nx, ny = x + dx, y + dy
            if self.is_valid_coord(nx, ny):
                neighbors.append((nx, ny))
        return neighbors

    @property
    def entry_point(self) -> Tuple[int, int]:
        """The cell the Desert Road leads into."""
        return self.width // 2, self.height - 1

    def get_steps(self, x: int, y: int) -> List[Tuple[int, int]]:
        """Neighbors a player could step to, ignoring impassable mountains.

        North of the entry point is the way back to town, not the next cell.
        """
        steps = self.get_neighbors(x, y)
        if (x, y) == self.entry_point:
            steps = [step for step in steps if step != (x, y - 1)]
        return steps

    def open_paths_to_sites(self) -> List[Tuple[int, int]]:
        """Make every cave, mine and landmark reachable from the entry point.

        Lowers as few impassable mountains as possible to just under the
        impassable height. Returns the cells that were opened.
        """
        opened = []
        sites = self.caves + self.mines
        if self.lost_dutchman_location:
            sites = [self.lost_dutchman_location] + sites
        sites += [position for position, cell in self.cells.items() if cell.has_landmark]

        for site in sites:
            for cell in self._cheapest_path(site):
                if not cell.is_passable:
                    cell.elevation = IMPASSABLE_ELEVATION - 1
                    opened.append((cell.x, cell.y))
        return opened

    def _cheapest_path(self, target: Tuple[int, int]) -> List[WildernessCell]:
        """Path from the entry point crossing the fewest impassable cells."""
        start = self.entry_point
        blocked = 0 if self.cells[start].is_passable else 1
        best = {start: (blocked, 0)}  # (impassable cells, steps)
        came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
        queue = [(best[start], start)]

        while queue:
            cost, position = heapq.heappop(queue)
            if position == target:
                break
            if cost > best[position]:
                continue
            for step in self.get_steps(*position):
                walls = 0 if self.cells[step].is_passable else 1
                step_cost = (cost[0] + walls, cost[1] + 1)
                if step not in best or step_cost < best[step]:
                    best[step] = step_cost
                    came_from[step] = position
                    heapq.heappush(queue, (step_cost, step))

        path = [target]
        while path[-1] != start:
            path.append(came_from[path[-1]])
        return [self.cells[position] for position in path]


class MapGenerator:
    """Generates procedural wilderness maps."""

    # Landmark names for notable locations
    LANDMARK_NAMES = [
        "Weaver's Needle",
        "Blacktop Mesa",
        "Superstition Peak",
        "Four Peaks",
        "Hieroglyphic Canyon",
        "Peralta Canyon",
        "Massacre Grounds",
        "Dutchman's Trail",
        "Apache Junction",
        "Goldfield Range",
        "Tortilla Flat",
        "Canyon Lake",
        "Horse Mesa",
        "Red Mountain",
        "Picacho Peak",
    ]
    OASIS_NAME = "Desert Oasis"
    LOST_DUTCHMAN_NAME = "The Lost Dutchman Mine"

    def __init__(self, seed: Optional[int] = None):
        """Initialize the map generator.

        Args:
            seed: Random seed for reproducible generation
        """
        self.seed = seed if seed is not None else random.randint(0, 999999)
        self.rng = random.Random(self.seed)

    def generate(
        self,
        width: int = 50,
        height: int = 50,
        num_caves: int = 8,
        num_mines: int = 5,
    ) -> WildernessMap:
        """Generate a complete wilderness map.

        Args:
            width: Map width in cells
            height: Map height in cells
            num_caves: Number of cave entrances to place
            num_mines: Number of mine entrances to place

        Returns:
            Generated WildernessMap
        """
        logger.info(f"Generating wilderness map {width}x{height} with seed {self.seed}")

        wilderness = WildernessMap(
            width=width,
            height=height,
            seed=self.seed,
        )

        # Step 1: Generate base terrain with elevation
        self._generate_base_terrain(wilderness)

        # Step 2: Generate mountain ranges
        self._generate_mountains(wilderness)

        # Step 3: Generate river
        self._generate_river(wilderness)

        # Step 4: Generate road from town
        self._generate_road(wilderness)

        # Step 5: Place cave entrances
        self._place_caves(wilderness, num_caves)

        # Step 6: Place mine entrances
        self._place_mines(wilderness, num_mines)

        # Step 7: Place the Lost Dutchman Mine
        self._place_lost_dutchman(wilderness)

        # Step 8: Add landmarks
        self._place_landmarks(wilderness)

        # Step 9: Add oases
        self._place_oases(wilderness)

        # Step 10: Make sure peaks don't wall off any cave, mine or landmark
        opened = wilderness.open_paths_to_sites()
        if opened:
            logger.info(f"Opened {len(opened)} mountain cells to reach every site")

        logger.info(f"Generated map with {len(wilderness.caves)} caves, "
                   f"{len(wilderness.mines)} mines")

        return wilderness

    def _generate_base_terrain(self, wilderness: WildernessMap) -> None:
        """Generate base desert terrain with varying elevation."""
        for y in range(wilderness.height):
            for x in range(wilderness.width):
                # Base elevation using perlin-like noise simulation
                elevation = self._noise(x, y, wilderness.width, wilderness.height)

                # Determine terrain based on elevation
                if elevation >= 7:
                    terrain = TerrainType.MOUNTAIN
                else:
                    terrain = TerrainType.DESERT

                wilderness.cells[(x, y)] = WildernessCell(
                    x=x,
                    y=y,
                    terrain=terrain,
                    elevation=elevation,
                )

    def _noise(self, x: int, y: int, width: int, height: int) -> int:
        """Generate pseudo-random noise value for terrain generation.

        Creates smooth elevation changes across the map.
        """
        # Use multiple octaves for more natural-looking terrain
        value = 0.0
        amplitude = 1.0
        frequency = 0.1

        for _ in range(3):
            # Simple hash-based noise
            nx = int(x * frequency) + self.seed
            ny = int(y * frequency) + self.seed * 7
            hash_val = (nx * 374761393 + ny * 668265263) ^ self.seed
            noise = ((hash_val >> 13) ^ hash_val) % 1000 / 1000.0

            value += noise * amplitude
            amplitude *= 0.5
            frequency *= 2

        # Higher elevation toward the center-north (Superstition Mountains)
        center_x = width // 2
        center_y = height // 3  # Mountains in upper third

        dist_from_mountains = ((x - center_x) ** 2 + (y - center_y) ** 2) ** 0.5
        max_dist = (width ** 2 + height ** 2) ** 0.5 / 2

        mountain_factor = max(0, 1 - dist_from_mountains / max_dist)
        value += mountain_factor * 0.5

        return int(value * 10) % 11

    def _generate_mountains(self, wilderness: WildernessMap) -> None:
        """Create distinct mountain ranges."""
        # Create a mountain range in the northern part
        range_y = wilderness.height // 3
        range_width = wilderness.width // 3

        for i in range(range_width):
            x = wilderness.width // 3 + i
            y_offset = self.rng.randint(-2, 2)

            for dy in range(-3, 4):
                ny = range_y + y_offset + dy
                if wilderness.is_valid_coord(x, ny):
                    cell = wilderness.cells[(x, ny)]
                    # Increase elevation
                    dist_from_center = abs(dy)
                    elevation_boost = 4 - dist_from_center
                    cell.elevation = min(10, cell.elevation + max(0, elevation_boost))
                    if cell.elevation >= 7:
                        cell.terrain = TerrainType.MOUNTAIN

    def _generate_river(self, wilderness: WildernessMap) -> None:
        """Generate a river flowing through the map."""
        # River starts from mountains and flows south
        start_x = wilderness.width // 2 + self.rng.randint(-5, 5)
        start_y = wilderness.height // 4

        x, y = start_x, start_y
        river_path = []

        while y < wilderness.height - 1:
            if wilderness.is_valid_coord(x, y):
                cell = wilderness.cells[(x, y)]
                if cell.terrain != TerrainType.MOUNTAIN or cell.elevation < 8:
                    cell.terrain = TerrainType.RIVER
                    river_path.append((x, y))

            # Move generally southward with some meandering
            direction = self.rng.choice([
                (0, 1), (0, 1), (0, 1),  # South (more likely)
                (-1, 1), (1, 1),         # Diagonal
                (-1, 0), (1, 0),         # Side to side
            ])
            x += direction[0]
            y += direction[1]

            # Keep within bounds
            x = max(1, min(wilderness.width - 2, x))

        wilderness.river_path = river_path

    def _generate_road(self, wilderness: WildernessMap) -> None:
        """Generate a road from town (south) into the wilderness."""
        # Road starts at south-center and goes north
        x = wilderness.width // 2
        road_path = []

        for y in range(wilderness.height - 1, wilderness.height // 2, -1):
            if wilderness.is_valid_coord(x, y):
                cell = wilderness.cells[(x, y)]
                # Don't overwrite rivers or mountains
                if cell.terrain not in (TerrainType.RIVER, TerrainType.MOUNTAIN):
                    cell.terrain = TerrainType.ROAD
                    road_path.append((x, y))

            # Slight meandering
            if self.rng.random() < 0.2:
                x += self.rng.choice([-1, 1])
                x = max(1, min(wilderness.width - 2, x))

        wilderness.road_path = road_path

    def _place_caves(self, wilderness: WildernessMap, num_caves: int) -> None:
        """Place cave entrances in mountainous areas."""
        caves_placed = 0
        attempts = 0
        max_attempts = num_caves * 20

        while caves_placed < num_caves and attempts < max_attempts:
            attempts += 1

            x = self.rng.randint(0, wilderness.width - 1)
            y = self.rng.randint(0, wilderness.height - 1)

            cell = wilderness.cells.get((x, y))
            if cell and cell.terrain == TerrainType.MOUNTAIN and cell.elevation >= 5:
                # Check not too close to other caves
                too_close = any(
                    abs(x - cx) + abs(y - cy) < 5
                    for cx, cy in wilderness.caves
                )
                if not too_close:
                    cell.terrain = TerrainType.CAVE_ENTRANCE
                    cell.cave_id = caves_placed + 1
                    wilderness.caves.append((x, y))
                    caves_placed += 1

    def _place_mines(self, wilderness: WildernessMap, num_mines: int) -> None:
        """Place abandoned mine entrances."""
        mines_placed = 0
        attempts = 0
        max_attempts = num_mines * 20

        while mines_placed < num_mines and attempts < max_attempts:
            attempts += 1

            x = self.rng.randint(0, wilderness.width - 1)
            y = self.rng.randint(0, wilderness.height - 1)

            cell = wilderness.cells.get((x, y))
            if cell and cell.elevation >= 3:
                # Not on river or existing special terrain
                if cell.terrain in (TerrainType.DESERT, TerrainType.MOUNTAIN):
                    # Check not too close to other mines or caves
                    too_close = any(
                        abs(x - mx) + abs(y - my) < 6
                        for mx, my in wilderness.mines + wilderness.caves
                    )
                    if not too_close:
                        cell.terrain = TerrainType.MINE_ENTRANCE
                        wilderness.mines.append((x, y))
                        mines_placed += 1

    def _place_lost_dutchman(self, wilderness: WildernessMap) -> None:
        """Place the Lost Dutchman Mine in a hidden location."""
        # Place in a hard-to-reach mountainous area
        best_location = None
        best_score = -1

        for y in range(wilderness.height // 4):  # Northern quarter
            for x in range(wilderness.width):
                cell = wilderness.cells.get((x, y))
                if cell and cell.terrain == TerrainType.MOUNTAIN:
                    # Score based on elevation and remoteness
                    score = cell.elevation

                    # Bonus for being surrounded by mountains
                    for nx, ny in wilderness.get_neighbors(x, y):
                        neighbor = wilderness.cells.get((nx, ny))
                        if neighbor and neighbor.terrain == TerrainType.MOUNTAIN:
                            score += 1

                    # Penalty for being near caves/mines
                    for mx, my in wilderness.caves + wilderness.mines:
                        dist = abs(x - mx) + abs(y - my)
                        if dist < 5:
                            score -= 3

                    if score > best_score:
                        best_score = score
                        best_location = (x, y)

        if best_location:
            x, y = best_location
            cell = wilderness.cells[(x, y)]
            cell.terrain = TerrainType.MINE_ENTRANCE
            cell.is_lost_dutchman = True
            cell.landmark_name = self.LOST_DUTCHMAN_NAME
            cell.has_landmark = True
            wilderness.lost_dutchman_location = best_location
            logger.info(f"Lost Dutchman Mine placed at ({x}, {y})")

    def _place_landmarks(self, wilderness: WildernessMap) -> None:
        """Add notable landmarks throughout the map."""
        landmarks_to_place = self.rng.sample(
            self.LANDMARK_NAMES,
            min(len(self.LANDMARK_NAMES), 10)
        )

        for name in landmarks_to_place:
            attempts = 0
            while attempts < 50:
                attempts += 1
                x = self.rng.randint(0, wilderness.width - 1)
                y = self.rng.randint(0, wilderness.height - 1)

                cell = wilderness.cells.get((x, y))
                if cell and not cell.has_landmark:
                    if cell.terrain in (TerrainType.MOUNTAIN, TerrainType.DESERT):
                        cell.has_landmark = True
                        cell.landmark_name = name
                        break

    def _place_oases(self, wilderness: WildernessMap) -> None:
        """Place oases in the desert."""
        num_oases = self.rng.randint(2, 4)

        for _ in range(num_oases):
            attempts = 0
            while attempts < 50:
                attempts += 1
                x = self.rng.randint(5, wilderness.width - 5)
                y = self.rng.randint(wilderness.height // 2, wilderness.height - 5)

                cell = wilderness.cells.get((x, y))
                if cell and cell.terrain == TerrainType.DESERT:
                    # Not too close to river
                    near_river = any(
                        abs(x - rx) + abs(y - ry) < 8
                        for rx, ry in wilderness.river_path
                    )
                    if not near_river:
                        cell.terrain = TerrainType.OASIS
                        cell.has_landmark = True
                        cell.landmark_name = self.OASIS_NAME
                        break
