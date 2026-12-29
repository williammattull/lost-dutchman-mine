"""Wilderness exploration commands for Lost Dutchman Mine MUD."""

import logging
from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, Room
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter, Colors
from src.game import quest
from src.game.room import get_room_manager
from src.game.wilderness import get_wilderness_manager
from src.world_gen.map_generator import TerrainType

logger = logging.getLogger(__name__)

# ASCII symbols for terrain types
TERRAIN_SYMBOLS = {
    TerrainType.DESERT: ".",
    TerrainType.MOUNTAIN: "^",
    TerrainType.RIVER: "~",
    TerrainType.ROAD: "#",
    TerrainType.CAVE_ENTRANCE: "O",
    TerrainType.MINE_ENTRANCE: "M",
    TerrainType.OASIS: "*",
}

TERRAIN_COLORS = {
    TerrainType.DESERT: Colors.YELLOW,
    TerrainType.MOUNTAIN: Colors.DIM,
    TerrainType.RIVER: Colors.BLUE,
    TerrainType.ROAD: Colors.WHITE,
    TerrainType.CAVE_ENTRANCE: Colors.DIM,
    TerrainType.MINE_ENTRANCE: Colors.YELLOW,
    TerrainType.OASIS: Colors.GREEN,
}


@registry.command("survey")
async def cmd_survey(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Survey the surrounding wilderness area."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()

    async with db.session() as session:
        # Get character's current room
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get current room
        room = await room_manager.get_room(session, character.current_room_id)

        if not room or room.room_type != "wilderness":
            await conn.send("You need to be in the wilderness to survey the area.")
            return

        # Get coordinates
        coords = wilderness.get_coords_for_room_id(room.id)
        if not coords:
            await conn.send(formatter.error("Cannot determine your position."))
            return

        x, y = coords
        cell = wilderness.get_cell(x, y)

        await conn.send("")
        await conn.send("=== Wilderness Survey ===")
        await conn.send("")
        await conn.send(f"Position: ({x}, {y})")
        await conn.send(f"Terrain: {cell.terrain.value.title() if cell else 'Unknown'}")

        if cell:
            await conn.send(f"Elevation: {cell.elevation}")

            if cell.has_landmark:
                await conn.send(f"Landmark: {cell.landmark_name}")

        await conn.send("")

        # Show what's visible in each direction
        await conn.send("Nearby terrain:")
        wilderness_map = wilderness.get_map()
        if wilderness_map:
            directions = [
                ("North", 0, -1),
                ("South", 0, 1),
                ("East", 1, 0),
                ("West", -1, 0),
            ]
            for dir_name, dx, dy in directions:
                nx, ny = x + dx, y + dy
                neighbor = wilderness_map.get_cell(nx, ny)
                if neighbor:
                    terrain_name = neighbor.terrain.value.title()
                    passable = "passable" if neighbor.is_passable else "impassable"
                    await conn.send(f"  {dir_name}: {terrain_name} ({passable})")
                else:
                    await conn.send(f"  {dir_name}: Edge of the known world")

        await conn.send("")


@registry.command("coordinates")
async def cmd_coordinates(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show your current wilderness coordinates."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        room = await room_manager.get_room(session, character.current_room_id)

        if not room or room.room_type != "wilderness":
            await conn.send("You need a compass to know your coordinates in town.")
            await conn.send("(Coordinates only work in the wilderness)")
            return

        coords = wilderness.get_coords_for_room_id(room.id)
        if coords:
            await conn.send(f"Your coordinates: ({coords[0]}, {coords[1]})")
        else:
            await conn.send("You're not sure of your exact position.")


@registry.command("wildmap")
async def cmd_wildmap(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Display a map of explored wilderness areas."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        room = await room_manager.get_room(session, character.current_room_id)

        # Get current position if in wilderness
        current_coords = None
        if room and room.room_type == "wilderness":
            current_coords = wilderness.get_coords_for_room_id(room.id)

        # Get explored cells
        explored = await wilderness.get_explored_cells(session, conn.character_id)

        if not explored:
            await conn.send("")
            await conn.send("You haven't explored the wilderness yet.")
            await conn.send("Head south from the Desert Road to enter the wilderness.")
            return

        # Get exploration stats
        stats = await wilderness.get_exploration_stats(session, conn.character_id)

        await conn.send("")
        await conn.send("=== Wilderness Map ===")
        await conn.send("")

        # Calculate map bounds based on explored areas
        min_x = min(x for x, y in explored)
        max_x = max(x for x, y in explored)
        min_y = min(y for x, y in explored)
        max_y = max(y for x, y in explored)

        # Add some padding
        min_x = max(0, min_x - 1)
        max_x = min(49, max_x + 1)  # Assuming 50x50 map
        min_y = max(0, min_y - 1)
        max_y = min(49, max_y + 1)

        # Limit display size
        view_width = min(max_x - min_x + 1, 40)
        view_height = min(max_y - min_y + 1, 15)

        # Center on player if in wilderness
        if current_coords:
            cx, cy = current_coords
            min_x = max(0, cx - view_width // 2)
            max_x = min_x + view_width - 1
            min_y = max(0, cy - view_height // 2)
            max_y = min_y + view_height - 1

        # Generate map
        wilderness_map = wilderness.get_map()
        if not wilderness_map:
            await conn.send("The wilderness has not been generated yet.")
            return

        # The finished map marks the mine, explored or not
        mine = None
        if await quest.has_full_map(session, conn.character_id):
            mine = wilderness_map.lost_dutchman_location

        for y in range(min_y, max_y + 1):
            row = ""
            for x in range(min_x, max_x + 1):
                if current_coords and (x, y) == current_coords:
                    row += formatter.color("@", Colors.RED)
                elif (x, y) == mine:
                    row += formatter.color("X", Colors.RED)
                elif (x, y) in explored:
                    cell = wilderness_map.get_cell(x, y)
                    if cell:
                        symbol = TERRAIN_SYMBOLS.get(cell.terrain, "?")
                        color = TERRAIN_COLORS.get(cell.terrain, Colors.WHITE)
                        row += formatter.color(symbol, color)
                    else:
                        row += "?"
                else:
                    row += " "
            await conn.send(row)

        await conn.send("")
        await conn.send("Legend: @ = You  . = Desert  ^ = Mountain  ~ = River")
        await conn.send("        # = Road  O = Cave   M = Mine     * = Oasis")
        await conn.send("")
        if mine:
            await conn.send(quest.describe_mine_position(wilderness_map, current_coords))
            await conn.send("")
        await conn.send(f"Explored: {stats['explored']}/{stats['total']} cells "
                       f"({100 * stats['explored'] // stats['total'] if stats['total'] else 0}%)")
        await conn.send(f"Landmarks discovered: {stats['landmarks']}")


@registry.command("exploration")
async def cmd_exploration(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show your exploration progress."""
    db = get_database()
    wilderness = get_wilderness_manager()

    async with db.session() as session:
        stats = await wilderness.get_exploration_stats(session, conn.character_id)

        await conn.send("")
        await conn.send("=== Exploration Progress ===")
        await conn.send("")

        if stats['total'] == 0:
            await conn.send("The wilderness has not been generated yet.")
            return

        pct = 100 * stats['explored'] // stats['total']
        bar_filled = pct // 5
        bar_empty = 20 - bar_filled
        bar = "[" + "=" * bar_filled + " " * bar_empty + "]"

        await conn.send(f"Wilderness explored: {bar} {pct}%")
        await conn.send(f"Cells explored: {stats['explored']} / {stats['total']}")
        await conn.send(f"Landmarks discovered: {stats['landmarks']}")
        await conn.send("")

        # Exploration tips
        if stats['explored'] == 0:
            await conn.send("Tip: Head south from the Desert Road to enter the wilderness.")
        elif pct < 25:
            await conn.send("Tip: Look for rivers and roads for easier travel.")
        elif pct < 50:
            await conn.send("Tip: Cave entrances are found in the mountains.")
        elif pct < 75:
            await conn.send("Tip: The Lost Dutchman Mine is hidden in the northern mountains.")
        else:
            await conn.send("Tip: You're a seasoned explorer! Keep searching for the Lost Dutchman Mine.")
