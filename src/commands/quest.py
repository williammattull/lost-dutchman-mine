"""Commands for the hunt for the Lost Dutchman Mine."""

import logging

from sqlalchemy import select

from src.commands.jobs import read_board, wants_board
from src.database.connection import get_database
from src.database.models import Character
from src.game import claim, quest
from src.game.combat import get_combat_system
from src.game.wilderness import get_wilderness_manager
from src.game.hints import hint, try_typing
from src.server.command_parser import ParsedCommand, registry
from src.server.connection import ClientConnection
from src.server.output_formatter import Colors, formatter

logger = logging.getLogger(__name__)


async def _load_character(session, character_id: int):
    result = await session.execute(select(Character).where(Character.id == character_id))
    return result.scalar_one_or_none()


@registry.command("read")
async def cmd_read(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Read the notice board, or study the pieces of the Lost Dutchman map."""
    if wants_board(cmd):
        await read_board(conn, cmd)
        return
    if "map" not in cmd.raw_args.lower() and "piece" not in cmd.raw_args.lower():
        await conn.send(f"Read what? {try_typing('read map', 'read board')}")
        return

    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        pieces = await quest.get_pieces(session, character.id)

    if not pieces:
        await conn.send(
            "You don't have any pieces of the Lost Dutchman map.\n"
            + hint("Miss Wells at the Gazette knows the old stories.")
            + f"\nFor a map of the town or the wilderness {try_typing('map', 'wildmap')}"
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
        await conn.send(f"You can't do that in the middle of a fight! {try_typing('attack', 'flee')}")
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
            await conn.send("There's nothing worth searching here.\n" + hint("try the wilderness landmarks."))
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


@registry.command("claim")
async def cmd_claim(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Stake the Lost Dutchman Mine, or register the stake in town."""
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send(f"You can't do that in the middle of a fight! {try_typing('attack', 'flee')}")
        return

    wilderness = get_wilderness_manager()
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        position = wilderness.get_coords_for_room_id(character.current_room_id)
        cell = wilderness.get_cell(*position) if position else None
        result = await claim.make_claim(
            session, character, at_mine=bool(cell and cell.is_lost_dutchman)
        )

    if result.rank is None:
        color = Colors.YELLOW if result.staked else None
        await conn.send(formatter.color(result.message, color) if color else result.message)
        return

    logger.info(f"{character.name} won the game (claim {result.rank})")
    await _celebrate(conn, character.name, result)


async def _celebrate(conn: ClientConnection, name: str, result: claim.ClaimResult) -> None:
    """Show the victory screen and tell everyone online."""
    from src.server.game_loop import get_connection_manager

    first = result.rank == 1
    rule = "*" * 60
    await conn.send("")
    await conn.send(result.message)
    await conn.send("")
    for line in (rule, "THE LOST DUTCHMAN MINE IS YOURS!".center(60).rstrip(), rule):
        await conn.send(formatter.color(line, Colors.YELLOW))
    await conn.send("")
    if first:
        await conn.send("So many died looking for it. You are the very first to bring back proof.")
    else:
        await conn.send(f"You are prospector number {result.rank} to conquer the Superstitions.")
    await conn.send(f"Your name is in the hall of fame. {try_typing('fame')}")
    await conn.send("The gold is still in the rock, so keep playing as long as you like.")

    news = (
        f"The church bells ring in Goldfield! {name} is the first to find and claim "
        "the Lost Dutchman Mine!" if first
        else f"The church bells ring in Goldfield! {name} has claimed the Lost Dutchman Mine!"
    )
    await get_connection_manager().broadcast(
        "\n" + formatter.color(news, Colors.YELLOW), exclude=conn
    )


@registry.command("fame")
async def cmd_fame(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """List everyone who has claimed the Lost Dutchman Mine."""
    async with get_database().session() as session:
        claims = await claim.get_hall_of_fame(session)

    await conn.send("")
    await conn.send("=== Hall of Fame: The Lost Dutchman Mine ===")
    await conn.send("")
    if not claims:
        await conn.send("Nobody has claimed the Lost Dutchman. Will you be the first?")
        return
    for rank, entry in enumerate(claims, start=1):
        date = f"{entry.registered_at:%Y-%m-%d}"
        note = "  (discoverer)" if rank == 1 else ""
        await conn.send(f"  {rank:>2}. {entry.character_name:<20} {date}{note}")
