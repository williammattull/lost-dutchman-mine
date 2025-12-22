"""Room system for Lost Dutchman Mine MUD."""

import logging
from typing import Optional, Dict, List
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Room as RoomModel, RoomExit as RoomExitModel

logger = logging.getLogger(__name__)


@dataclass
class RoomExit:
    """Represents an exit from a room."""
    direction: str
    to_room_id: int
    description: Optional[str] = None


@dataclass
class Room:
    """Represents a room/location in the game."""
    id: int
    name: str
    description: str
    description_night: Optional[str] = None
    room_type: str = "town"
    x_coord: Optional[int] = None
    y_coord: Optional[int] = None
    terrain: Optional[str] = None
    exits: Dict[str, RoomExit] = field(default_factory=dict)

    def get_description(self, is_night: bool = False) -> str:
        """Get the appropriate description based on time of day.

        Args:
            is_night: Whether it's nighttime

        Returns:
            Room description
        """
        if is_night and self.description_night:
            return self.description_night
        return self.description

    def get_exit_directions(self) -> List[str]:
        """Get list of available exit directions.

        Returns:
            List of direction strings
        """
        return list(self.exits.keys())

    def get_exit(self, direction: str) -> Optional[RoomExit]:
        """Get an exit by direction.

        Args:
            direction: Direction to look for

        Returns:
            RoomExit or None
        """
        return self.exits.get(direction.lower())


class RoomManager:
    """Manages room loading and caching."""

    def __init__(self):
        self._cache: Dict[int, Room] = {}

    async def get_room(
        self,
        session: AsyncSession,
        room_id: int,
        use_cache: bool = True,
    ) -> Optional[Room]:
        """Get a room by ID.

        Args:
            session: Database session
            room_id: Room ID to fetch
            use_cache: Whether to use cached room

        Returns:
            Room or None
        """
        # Check cache first
        if use_cache and room_id in self._cache:
            return self._cache[room_id]

        # Load from database
        result = await session.execute(
            select(RoomModel).where(RoomModel.id == room_id)
        )
        room_model = result.scalar_one_or_none()

        if room_model is None:
            return None

        # Load exits
        exits_result = await session.execute(
            select(RoomExitModel).where(RoomExitModel.from_room_id == room_id)
        )
        exit_models = exits_result.scalars().all()

        exits = {}
        for exit_model in exit_models:
            exits[exit_model.direction] = RoomExit(
                direction=exit_model.direction,
                to_room_id=exit_model.to_room_id,
            )

        # Create room object
        room = Room(
            id=room_model.id,
            name=room_model.name,
            description=room_model.description,
            description_night=room_model.description_night,
            room_type=room_model.room_type,
            x_coord=room_model.x_coord,
            y_coord=room_model.y_coord,
            terrain=room_model.terrain,
            exits=exits,
        )

        # Cache it
        self._cache[room_id] = room

        return room

    async def get_room_by_coords(
        self,
        session: AsyncSession,
        x: int,
        y: int,
    ) -> Optional[Room]:
        """Get a wilderness room by coordinates.

        Args:
            session: Database session
            x: X coordinate
            y: Y coordinate

        Returns:
            Room or None
        """
        result = await session.execute(
            select(RoomModel).where(
                RoomModel.x_coord == x,
                RoomModel.y_coord == y
            )
        )
        room_model = result.scalar_one_or_none()

        if room_model is None:
            return None

        return await self.get_room(session, room_model.id)

    def invalidate_cache(self, room_id: Optional[int] = None) -> None:
        """Invalidate room cache.

        Args:
            room_id: Specific room to invalidate, or None for all
        """
        if room_id is None:
            self._cache.clear()
        elif room_id in self._cache:
            del self._cache[room_id]

    async def preload_rooms(
        self,
        session: AsyncSession,
        room_type: Optional[str] = None,
    ) -> int:
        """Preload rooms into cache.

        Args:
            session: Database session
            room_type: Optional room type filter

        Returns:
            Number of rooms loaded
        """
        query = select(RoomModel)
        if room_type:
            query = query.where(RoomModel.room_type == room_type)

        result = await session.execute(query)
        room_models = result.scalars().all()

        count = 0
        for room_model in room_models:
            await self.get_room(session, room_model.id)
            count += 1

        logger.info(f"Preloaded {count} rooms into cache")
        return count


# Global room manager instance
_room_manager: Optional[RoomManager] = None


def get_room_manager() -> RoomManager:
    """Get the global room manager instance."""
    global _room_manager
    if _room_manager is None:
        _room_manager = RoomManager()
    return _room_manager
