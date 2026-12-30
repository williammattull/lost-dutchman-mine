"""Directions the townsfolk give, worked out from this world's own map."""

from collections import deque
from typing import List, Optional, Tuple

from src.game.quest import Bearing
from src.game.wilderness import get_wilderness_manager
from src.world_gen.map_generator import TerrainType, WildernessMap

Cell = Tuple[int, int]

DETOUR = 4  # Extra steps before it's worth warning about the way around


def _route_to_river(wilderness: WildernessMap) -> Optional[List[Cell]]:
    """The shortest walk from the end of the Desert Road to a river."""
    start = wilderness.entry_point
    came_from = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if wilderness.cells[cell].terrain == TerrainType.RIVER:
            route = []
            while cell is not None:
                route.append(cell)
                cell = came_from[cell]
            return route[::-1]
        for step in wilderness.get_steps(*cell):
            if step not in came_from and wilderness.cells[step].is_passable:
                came_from[step] = cell
                queue.append(step)
    return None


def describe_river(wilderness: Optional[WildernessMap] = None) -> Optional[str]:
    """How to walk to the nearest river, or None if there's no way there."""
    wilderness = wilderness or get_wilderness_manager().get_map()
    route = _route_to_river(wilderness) if wilderness else None
    if not route or len(route) < 2:
        return None
    (x, y), first, (river_x, river_y) = route[0], route[1], route[-1]
    start = Bearing(first[0] - x, first[1] - y).compass()
    offset = Bearing(river_x - x, river_y - y)
    detour = len(route) - 1 - abs(offset.dx) - abs(offset.dy)
    around = " You'll have to go around the mountains." if detour >= DETOUR else ""
    return (
        "Take the Desert Road south until it gives out. "
        f"The river is {offset.steps()} of there. Set off {start}.{around}"
    )
