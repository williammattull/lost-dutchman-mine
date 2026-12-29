"""Commands for the hunt for the Lost Dutchman Mine."""

import logging

from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character
from src.game import quest
from src.game.combat import get_combat_system
from src.game.wilderness import get_wilderness_manager
from src.server.command_parser import ParsedCommand, registry
from src.server.connection import ClientConnection
from src.server.output_formatter import Colors, formatter

logger = logging.getLogger(__name__)


async def _load_character(session, character_id: int):
    result = await session.execute(select(Character).where(Character.id == character_id))
    return result.scalar_one_or_none()


@registry.command("read")
async def cmd_read(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Study the pieces of the Lost Dutchman map."""
    if "map" not in cmd.raw_args.lower() and "piece" not in cmd.raw_args.lower():
        await conn.send("Read what? Try READ MAP.")
        return

    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        pieces = await quest.get_pieces(session, character.id)

    if not pieces:
        await conn.send(
            "You don't have any pieces of the Lost Dutchman map. Miss Wells at the "
            "Gazette knows the old stories; type LIST in her office. "
            "(MAP shows the town, WILDMAP the wilderness.)"
        )
        return

    wilderness = get_wilderness_manager()
    position = wilderness.get_coords_for_room_id(character.current_room_id)
    await conn.send("")
    await conn.send(f"=== The Dutchman's Map ({len(pieces)} of {len(quest.ALL_PIECES)} pieces) ===")
    await conn.send("")
    for line in quest.describe_map(wilderness.get_map(), pieces, position):
        await conn.send(line)


@registry.command("search")
async def cmd_search(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Search a landmark for something hidden."""
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send("You can't do that in the middle of a fight! ATTACK or FLEE.")
        return

    wilderness = get_wilderness_manager()
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        position = wilderness.get_coords_for_room_id(character.current_room_id)
        cell = wilderness.get_cell(*position) if position else None
        if not quest.is_searchable(cell):
            await conn.send("There's nothing worth searching here. Try the wilderness landmarks.")
            return
        if quest.PIECE_SW in await quest.get_pieces(session, character.id):
            await conn.send("You've already found what the landmarks were hiding.")
            return
        if character.fatigue >= quest.MAX_SEARCH_FATIGUE:
            await conn.send("You are too exhausted to search. You need to rest.")
            return

        character.fatigue = min(100, character.fatigue + quest.SEARCH_FATIGUE)
        found = None
        if quest.roll(quest.SEARCH_CHANCE):
            found = await quest.give_piece(session, character.id, quest.PIECE_SW)

    await conn.send(f"You search the rocks and hollows around {cell.landmark_name}...")
    if found:
        await conn.send(formatter.color(f"Under a flat stone, wrapped in oilcloth: {found}", Colors.YELLOW))
    else:
        await conn.send("Nothing this time, but there are plenty of places left to look.")
