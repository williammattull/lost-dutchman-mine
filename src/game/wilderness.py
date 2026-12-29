"""Wilderness exploration system for Lost Dutchman Mine MUD.

Manages wilderness rooms, exploration tracking, and terrain effects.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Set, Tuple

from sqlalchemy import select, insert, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.database.models import Room, RoomExit, Character
from src.game.room import get_room_manager
from src.database.models import ExploredCell as ExploredCellModel
from src.world_gen.map_generator import (
    IMPASSABLE_ELEVATION,
    MapGenerator,
    WildernessMap,
    WildernessCell,
    TerrainType,
)

logger = logging.getLogger(__name__)


DIRECTIONS = {(0, -1): "north", (0, 1): "south", (1, 0): "east", (-1, 0): "west"}

# Landmark rooms are saved under the landmark's own name
LANDMARK_ROOM_NAMES = {
    *MapGenerator.LANDMARK_NAMES,
    MapGenerator.OASIS_NAME,
    MapGenerator.LOST_DUTCHMAN_NAME,
}

# Terrain descriptions for room generation
TERRAIN_DESCRIPTIONS = {
    TerrainType.DESERT: [
        "You stand in the harsh Sonoran Desert. Saguaro cacti dot the landscape, their arms reaching toward the cloudless sky. The sun beats down mercilessly, and heat shimmers rise from the sandy ground.",
        "The desert stretches endlessly before you. Creosote bushes and prickly pear cactus cling to life in the arid soil. A roadrunner darts between the rocks.",
        "Sunbaked earth crunches beneath your boots. The occasional mesquite tree provides scant shade. Lizards scurry across the hot stones.",
        "You traverse a sandy wash between low hills. Dried arroyos show where water once flowed. The desert seems lifeless, yet you sense unseen eyes watching.",
    ],
    TerrainType.MOUNTAIN: [
        "You climb among the rugged peaks of the Superstition Mountains. Jagged volcanic rock rises around you, and the trail grows treacherous. Ancient petroglyphs mark some of the boulders.",
        "The mountain terrain is unforgiving. Loose scree slides beneath your feet, and sheer cliffs force you to find alternate routes. The view of the desert below is breathtaking.",
        "You navigate through a rocky canyon. The walls rise high on either side, casting deep shadows. The wind whistles through narrow passages.",
        "Boulder-strewn slopes challenge your every step. Hardy juniper and piñon pine cling to crevices. Hawks circle overhead, riding the thermal currents.",
    ],
    TerrainType.RIVER: [
        "You stand at the edge of the Salt River. Cool water flows over smooth stones, a welcome sight in this harsh land. Cottonwood trees line the banks, their leaves rustling in the breeze.",
        "The river stretches before you, its waters sparkling in the sunlight. Fish dart in the shallows, and you can see gold flecks glinting in the sandy bottom.",
        "You've found a bend in the river where the current slows. The water is clear and inviting. Tracks in the mud suggest animals come here to drink.",
    ],
    TerrainType.ROAD: [
        "You follow the dusty road that winds through the desert. Wagon wheel ruts mark the passage of prospectors who came before. The way is easier here than in the wild terrain.",
        "The road stretches northward toward the mountains. A weathered signpost points toward various mining claims. Horse droppings suggest recent traffic.",
    ],
    TerrainType.CAVE_ENTRANCE: [
        "A dark cave mouth yawns before you in the mountainside. Cool air drifts from within, carrying the scent of damp stone. The darkness inside is complete.",
        "You've discovered a cave entrance partially hidden by scrub brush. Scratch marks on the rocks suggest this might be a mountain lion's den... or something else.",
    ],
    TerrainType.MINE_ENTRANCE: [
        "An old mine entrance has been cut into the rock here. Rotting timber supports frame the opening, and rusted mine cart tracks disappear into the darkness. A faded 'DANGER' sign hangs askew.",
        "You've found an abandoned mine shaft. The entrance is partially collapsed, but a narrow passage remains. Old prospectors left their mark here long ago.",
    ],
    TerrainType.OASIS: [
        "You've discovered a desert oasis! Palm trees provide blessed shade, and a small spring bubbles up from the rocks. The water looks clean and inviting.",
        "An unexpected patch of green marks this desert oasis. A natural spring feeds a small pool surrounded by cattails and willows. Birds sing in the branches.",
    ],
}

TERRAIN_NIGHT_DESCRIPTIONS = {
    TerrainType.DESERT: "The desert night is cold and still. Stars blaze overhead in countless numbers. Coyotes howl in the distance, and you hear the rustle of nocturnal creatures.",
    TerrainType.MOUNTAIN: "The mountains loom as dark silhouettes against the star-filled sky. The cold wind bites at your skin. An owl hoots somewhere in the darkness.",
    TerrainType.RIVER: "The river glitters under the moonlight. Night sounds of frogs and insects fill the air. The water looks black and mysterious in the darkness.",
    TerrainType.ROAD: "The road is a pale ribbon in the darkness. Travel at night is dangerous, but at least the way is clear. Something howls in the distance.",
    TerrainType.CAVE_ENTRANCE: "The cave mouth is an absolute void in the darkness. Strange sounds echo from within. Only a fool would enter without a lantern.",
    TerrainType.MINE_ENTRANCE: "The mine entrance is utterly dark. The timber creaks ominously in the night wind. This is no place to be after sundown.",
    TerrainType.OASIS: "The oasis is peaceful under the stars. The spring still bubbles softly, and palm fronds sway in the night breeze. A good place to make camp.",
}


class WildernessManager:
    """Manages wilderness exploration and room generation."""

    # Base room ID offset for wilderness rooms
    # Wilderness rooms use IDs starting from 1000
    WILDERNESS_ROOM_BASE = 1000

    def __init__(self):
        self._wilderness_map: Optional[WildernessMap] = None
        self._room_cache: Dict[Tuple[int, int], Room] = {}

    async def initialize(
        self,
        session: AsyncSession,
        seed: Optional[int] = None,
        regenerate: bool = False,
    ) -> WildernessMap:
        """Initialize or load the wilderness map.

        Args:
            session: Database session
            seed: Random seed for generation
            regenerate: Force regeneration of the map

        Returns:
            The wilderness map
        """
        if self._wilderness_map is not None and not regenerate:
            return self._wilderness_map

        # Check if wilderness rooms already exist in database
        result = await session.execute(
            select(Room).where(Room.room_type == "wilderness").limit(1)
        )
        existing = result.scalar_one_or_none()

        if existing and not regenerate:
            # Load map parameters from database
            logger.info("Loading existing wilderness map from database")
            self._wilderness_map = await self._load_map_from_db(session)
            await self._open_blocked_sites(session, self._wilderness_map)
        else:
            # Generate new map
            logger.info(f"Generating new wilderness map with seed {seed}")
            generator = MapGenerator(seed=seed)
            self._wilderness_map = generator.generate()

            # Save to database
            await self._save_map_to_db(session, self._wilderness_map)

        return self._wilderness_map

    async def _load_map_from_db(self, session: AsyncSession) -> WildernessMap:
        """Load wilderness map from database rooms."""
        result = await session.execute(
            select(Room).where(Room.room_type == "wilderness")
        )
        rooms = result.scalars().all()

        # Elevation isn't stored, but impassable cells were saved without exits
        result = await session.execute(
            select(RoomExit.from_room_id)
            .where(RoomExit.from_room_id >= self.WILDERNESS_ROOM_BASE)
            .distinct()
        )
        rooms_with_exits = set(result.scalars().all())

        # Find map dimensions
        max_x = max(r.x_coord for r in rooms if r.x_coord is not None)
        max_y = max(r.y_coord for r in rooms if r.y_coord is not None)

        wilderness = WildernessMap(
            width=max_x + 1,
            height=max_y + 1,
        )

        for room in rooms:
            if room.x_coord is not None and room.y_coord is not None:
                terrain = TerrainType(room.terrain) if room.terrain else TerrainType.DESERT
                cell = WildernessCell(
                    x=room.x_coord,
                    y=room.y_coord,
                    terrain=terrain,
                    elevation=self._restore_elevation(
                        room, terrain, room.id in rooms_with_exits
                    ),
                )
                if room.name in LANDMARK_ROOM_NAMES:
                    cell.has_landmark = True
                    cell.landmark_name = room.name
                wilderness.cells[(room.x_coord, room.y_coord)] = cell

                # Track special locations
                if terrain == TerrainType.CAVE_ENTRANCE:
                    wilderness.caves.append((room.x_coord, room.y_coord))
                elif terrain == TerrainType.MINE_ENTRANCE:
                    if room.name == MapGenerator.LOST_DUTCHMAN_NAME:
                        cell.is_lost_dutchman = True
                        wilderness.lost_dutchman_location = (room.x_coord, room.y_coord)
                    else:
                        wilderness.mines.append((room.x_coord, room.y_coord))

        return wilderness

    @staticmethod
    def _restore_elevation(room: Room, terrain: TerrainType, has_exits: bool) -> int:
        """Approximate a saved mountain's elevation from its exits and name."""
        if terrain != TerrainType.MOUNTAIN:
            return 0
        if not has_exits:
            return IMPASSABLE_ELEVATION
        return {"High Mountain Peak": 8, "Mountain Ridge": 6}.get(room.name, 5)

    async def _open_blocked_sites(
        self,
        session: AsyncSession,
        wilderness: WildernessMap,
    ) -> None:
        """Repair a saved map whose caves, mines or landmarks are walled off by peaks.

        Only adds exits, so rooms and players' explored cells are kept.
        """
        opened = wilderness.open_paths_to_sites()
        if not opened:
            return

        # Opened cells need exits out, and their neighbors need exits in
        affected = set(opened)
        for x, y in opened:
            affected.update(wilderness.get_neighbors(x, y))
        room_ids = [self._room_id(wilderness, x, y) for x, y in affected]

        result = await session.execute(
            select(RoomExit.from_room_id, RoomExit.direction)
            .where(RoomExit.from_room_id.in_(room_ids))
        )
        existing = {(row.from_room_id, row.direction) for row in result}

        for x, y in affected:
            for room_exit in self._build_exits(wilderness, x, y):
                if (room_exit.from_room_id, room_exit.direction) not in existing:
                    session.add(room_exit)
        await session.flush()

        for room_id in room_ids:
            get_room_manager().invalidate_cache(room_id)
        logger.info(f"Opened {len(opened)} mountain cells to reach every site")

    def _room_id(self, wilderness: WildernessMap, x: int, y: int) -> int:
        return self.WILDERNESS_ROOM_BASE + y * wilderness.width + x

    def _build_exits(self, wilderness: WildernessMap, x: int, y: int) -> List[RoomExit]:
        """Exits from a cell to its passable neighbors (none if impassable)."""
        if not wilderness.cells[(x, y)].is_passable:
            return []
        return [
            RoomExit(
                from_room_id=self._room_id(wilderness, x, y),
                to_room_id=self._room_id(wilderness, nx, ny),
                direction=DIRECTIONS[(nx - x, ny - y)],
            )
            for nx, ny in wilderness.get_steps(x, y)
            if wilderness.cells[(nx, ny)].is_passable
        ]

    async def _save_map_to_db(
        self,
        session: AsyncSession,
        wilderness: WildernessMap,
    ) -> None:
        """Save wilderness map to database as rooms."""
        import random

        # Clear existing exits involving wilderness rooms (ID >= 1000)
        await session.execute(
            delete(RoomExit).where(RoomExit.from_room_id >= self.WILDERNESS_ROOM_BASE)
        )
        await session.execute(
            delete(RoomExit).where(RoomExit.to_room_id >= self.WILDERNESS_ROOM_BASE)
        )

        # Clear existing wilderness rooms
        await session.execute(
            delete(Room).where(Room.room_type == "wilderness")
        )

        rooms_created = 0

        for (x, y), cell in wilderness.cells.items():
            # Generate room description based on terrain
            descriptions = TERRAIN_DESCRIPTIONS.get(cell.terrain, TERRAIN_DESCRIPTIONS[TerrainType.DESERT])
            description = random.choice(descriptions)

            # Add landmark info to description
            if cell.has_landmark and cell.landmark_name:
                description += f"\n\nA notable landmark rises here: {cell.landmark_name}."

            if cell.is_lost_dutchman:
                description = (
                    "You stand before the legendary Lost Dutchman Mine! The entrance is "
                    "carved into the mountain, its timbers ancient but still standing. "
                    "Gold-bearing quartz glitters in the exposed rock. This is it - "
                    "the fortune that so many have died seeking."
                )

            night_desc = TERRAIN_NIGHT_DESCRIPTIONS.get(cell.terrain)

            # Generate room name
            name = self._generate_room_name(cell, x, y)

            room_id = self.WILDERNESS_ROOM_BASE + y * wilderness.width + x

            room = Room(
                id=room_id,
                name=name,
                description=description,
                description_night=night_desc,
                room_type="wilderness",
                x_coord=x,
                y_coord=y,
                terrain=cell.terrain.value,
            )
            session.add(room)
            rooms_created += 1

        await session.flush()

        # Calculate entry point coordinates
        south_entry_x, south_entry_y = wilderness.entry_point

        # Create exits between adjacent rooms
        for x, y in wilderness.cells:
            session.add_all(self._build_exits(wilderness, x, y))

        # Add exit from Desert Road (room 10) to wilderness
        wilderness_entry_id = self.WILDERNESS_ROOM_BASE + south_entry_y * wilderness.width + south_entry_x

        # From Desert Road to wilderness
        exit_to_wild = RoomExit(
            from_room_id=10,  # Desert Road
            to_room_id=wilderness_entry_id,
            direction="south",
        )
        session.add(exit_to_wild)

        # From wilderness back to Desert Road
        exit_to_town = RoomExit(
            from_room_id=wilderness_entry_id,
            to_room_id=10,
            direction="north",
        )
        session.add(exit_to_town)

        await session.flush()

        # Town rooms are cached at startup, before the map exists. The Desert
        # Road was cached without its south exit, so drop the stale copies.
        room_manager = get_room_manager()
        room_manager.invalidate_cache(10)
        room_manager.invalidate_cache(wilderness_entry_id)

        logger.info(f"Saved {rooms_created} wilderness rooms to database")

    def _generate_room_name(self, cell: WildernessCell, x: int, y: int) -> str:
        """Generate a room name based on terrain and location."""
        if cell.is_lost_dutchman:
            return "The Lost Dutchman Mine"

        if cell.has_landmark and cell.landmark_name:
            return cell.landmark_name

        base_names = {
            TerrainType.DESERT: "Desert",
            TerrainType.MOUNTAIN: "Mountain Trail",
            TerrainType.RIVER: "Riverside",
            TerrainType.ROAD: "Desert Road",
            TerrainType.CAVE_ENTRANCE: "Cave Entrance",
            TerrainType.MINE_ENTRANCE: "Abandoned Mine",
            TerrainType.OASIS: "Desert Oasis",
        }

        base = base_names.get(cell.terrain, "Wilderness")

        # Add directional context
        if cell.terrain == TerrainType.MOUNTAIN:
            if cell.elevation >= 8:
                return "High Mountain Peak"
            elif cell.elevation >= 6:
                return "Mountain Ridge"

        return f"{base} ({x}, {y})"

    def get_room_id_for_coords(self, x: int, y: int) -> int:
        """Get the room ID for wilderness coordinates."""
        if self._wilderness_map is None:
            raise RuntimeError("Wilderness not initialized")
        return self.WILDERNESS_ROOM_BASE + y * self._wilderness_map.width + x

    def get_coords_for_room_id(self, room_id: int) -> Optional[Tuple[int, int]]:
        """Get coordinates from a wilderness room ID."""
        if self._wilderness_map is None or room_id < self.WILDERNESS_ROOM_BASE:
            return None

        offset = room_id - self.WILDERNESS_ROOM_BASE
        y = offset // self._wilderness_map.width
        x = offset % self._wilderness_map.width

        if self._wilderness_map.is_valid_coord(x, y):
            return (x, y)
        return None

    def get_cell(self, x: int, y: int) -> Optional[WildernessCell]:
        """Get the wilderness cell at coordinates."""
        if self._wilderness_map is None:
            return None
        return self._wilderness_map.get_cell(x, y)

    def get_map(self) -> Optional[WildernessMap]:
        """Get the wilderness map."""
        return self._wilderness_map

    async def get_explored_cells(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> Set[Tuple[int, int]]:
        """Get set of coordinates explored by a character."""
        result = await session.execute(
            select(ExploredCellModel.x_coord, ExploredCellModel.y_coord)
            .where(ExploredCellModel.character_id == character_id)
        )
        return {(row.x_coord, row.y_coord) for row in result.fetchall()}

    async def mark_explored(
        self,
        session: AsyncSession,
        character_id: int,
        x: int,
        y: int,
    ) -> bool:
        """Mark a cell as explored by a character.

        Returns True if this is a new discovery, False if already explored.
        """
        # Check if already explored
        result = await session.execute(
            select(ExploredCellModel)
            .where(ExploredCellModel.character_id == character_id)
            .where(ExploredCellModel.x_coord == x)
            .where(ExploredCellModel.y_coord == y)
        )
        existing = result.scalar_one_or_none()

        if existing:
            return False

        # Mark as explored
        cell = self.get_cell(x, y)
        explored = ExploredCellModel(
            character_id=character_id,
            x_coord=x,
            y_coord=y,
            discovered_landmark=cell.has_landmark if cell else False,
        )
        session.add(explored)
        await session.flush()
        return True

    async def get_exploration_stats(
        self,
        session: AsyncSession,
        character_id: int,
    ) -> Dict[str, int]:
        """Get exploration statistics for a character."""
        if self._wilderness_map is None:
            return {"explored": 0, "total": 0, "landmarks": 0}

        explored = await self.get_explored_cells(session, character_id)

        # Count landmarks discovered
        result = await session.execute(
            select(ExploredCellModel)
            .where(ExploredCellModel.character_id == character_id)
            .where(ExploredCellModel.discovered_landmark == True)
        )
        landmarks = len(result.scalars().all())

        return {
            "explored": len(explored),
            "total": len(self._wilderness_map.cells),
            "landmarks": landmarks,
        }


# Global wilderness manager instance
_wilderness_manager: Optional[WildernessManager] = None


def get_wilderness_manager() -> WildernessManager:
    """Get the global wilderness manager instance."""
    global _wilderness_manager
    if _wilderness_manager is None:
        _wilderness_manager = WildernessManager()
    return _wilderness_manager
