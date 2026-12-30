"""Activity commands for Lost Dutchman Mine MUD.

Commands for gold panning, mining, fishing, and assay office.
"""

import logging
from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, Room
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter, Colors
from src.game.room import get_room_manager
from src.game.wilderness import get_wilderness_manager
from src.game.time_system import get_game_time
from src.game.death import apply_death
from src.game import quest
from src.game.hints import hint, try_typing
from src.activities.panning import get_panning_system
from src.activities.mining import get_mining_system
from src.activities.fishing import get_fishing_system
from src.activities.assay import get_assay_system

logger = logging.getLogger(__name__)


@registry.command("pan")
async def cmd_pan(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Pan for gold at a river location."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()
    panning = get_panning_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get current room
        room = await room_manager.get_room(session, character.current_room_id)
        if not room:
            await conn.send(formatter.error("You are lost..."))
            return

        terrain = room.terrain

        # Check if can pan
        can_pan, reason = await panning.can_pan(session, character, terrain)
        if not can_pan:
            await conn.send(reason)
            return

        # Get coordinates for location-based variation
        x, y = None, None
        if room.room_type == "wilderness":
            coords = wilderness.get_coords_for_room_id(room.id)
            if coords:
                x, y = coords

        # Perform panning
        await conn.send("You dip your pan into the river and swirl the water...")
        result = await panning.pan_for_gold(
            session, character, terrain, x, y, spot_id=room.id
        )

        await session.commit()

        # Display result
        if result.success:
            await conn.send(formatter.color(result.message, Colors.YELLOW))
        else:
            await conn.send(result.message)

        if result.tool_message:
            await conn.send(formatter.color(result.tool_message, Colors.YELLOW))

        if result.spot_picked_over:
            await conn.send(
                formatter.color(
                    "This spot is getting picked over.\n"
                    + hint("try somewhere upstream or downstream, or come back later."),
                    Colors.YELLOW,
                )
            )

        # Show fatigue warning if high
        if character.fatigue >= 75:
            await conn.send(formatter.color("You're getting tired from panning.", Colors.YELLOW))


@registry.command("mine")
async def cmd_mine(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Mine for ore in a cave or mine."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()
    mining = get_mining_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get current room
        room = await room_manager.get_room(session, character.current_room_id)
        if not room:
            await conn.send(formatter.error("You are lost..."))
            return

        terrain = room.terrain

        # Check if can mine
        can_mine, reason = await mining.can_mine(session, character, terrain)
        if not can_mine:
            await conn.send(reason)
            return

        # Check for lantern in caves
        if terrain == "cave":
            has_lantern = await mining.has_lantern(session, character.id)
            if not has_lantern:
                await conn.send("It's too dark to mine safely without a lantern.")
                return

        # Get coordinates and check for Lost Dutchman Mine
        x, y = None, None
        is_lost_dutchman = False

        if room.room_type == "wilderness":
            coords = wilderness.get_coords_for_room_id(room.id)
            if coords:
                x, y = coords
                cell = wilderness.get_cell(x, y)
                if cell and cell.is_lost_dutchman:
                    is_lost_dutchman = True

        # Perform mining
        await conn.send("You swing your pickaxe at the rock face...")
        result = await mining.mine_ore(session, character, terrain, is_lost_dutchman, x, y)

        death = apply_death(character) if character.health <= 0 else None

        piece = None
        if terrain == "cave" and not death and quest.roll(quest.CAVE_CHANCE):
            piece = await quest.give_piece(session, character.id, quest.PIECE_SE)

        await session.commit()

        # Display hazard if occurred
        if result.hazard_occurred:
            await conn.send(formatter.color(result.hazard_message, Colors.RED))
            if result.damage_taken > 0 and not death:
                await conn.send(f"Health: {character.health}/100")

        if result.tool_message:
            await conn.send(formatter.color(result.tool_message, Colors.YELLOW))

        if death:
            await conn.send(formatter.color(result.message, Colors.RED))
            await conn.send(death.summary())
            return

        # Display result
        if result.success:
            await conn.send(formatter.color(result.message, Colors.YELLOW))
        else:
            await conn.send(result.message)

        if piece:
            await conn.send(formatter.color(
                f"Something flutters out of a crack in the rock. {piece}", Colors.YELLOW
            ))

        # Show fatigue warning if high
        if character.fatigue >= 75:
            await conn.send(formatter.color("You're getting exhausted from mining.", Colors.YELLOW))


@registry.command("fish")
async def cmd_fish(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Fish at a river location."""
    db = get_database()
    room_manager = get_room_manager()
    wilderness = get_wilderness_manager()
    fishing = get_fishing_system()
    game_time = get_game_time()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get current room
        room = await room_manager.get_room(session, character.current_room_id)
        if not room:
            await conn.send(formatter.error("You are lost..."))
            return

        terrain = room.terrain

        # Check if can fish
        can_fish, reason = await fishing.can_fish(session, character, terrain)
        if not can_fish:
            await conn.send(reason)
            return

        # Get coordinates for location-based variation
        x, y = None, None
        if room.room_type == "wilderness":
            coords = wilderness.get_coords_for_room_id(room.id)
            if coords:
                x, y = coords

        # Perform fishing
        await conn.send("You cast your line into the river...")
        result = fishing.fish(character, game_time.hour, x, y)

        # Add fish to inventory if successful
        if result.success:
            await fishing.add_fish_to_inventory(session, character.id, result.quantity)

        await session.commit()

        # Display result
        if result.success:
            await conn.send(formatter.color(result.message, Colors.GREEN))
        else:
            await conn.send(result.message)

        # Show fatigue warning if high
        if character.fatigue >= 75:
            await conn.send(formatter.color("You're getting tired.", Colors.YELLOW))


@registry.command("appraise")
async def cmd_appraise(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Appraise your ore at the assay office."""
    db = get_database()
    room_manager = get_room_manager()
    assay = get_assay_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if in assay office
        room = await room_manager.get_room(session, character.current_room_id)
        if not room or room.id != assay.ASSAY_OFFICE_ROOM_ID:
            await conn.send("You need to be at the Assay Office to appraise ore.")
            return

        # Get appraisals
        appraisals = await assay.appraise_ore(session, character.id)

        if not appraisals:
            await conn.send("You don't have any ore to appraise.")
            return

        await conn.send("")
        await conn.send("=== Ore Appraisal ===")
        await conn.send("")

        total = 0
        for appraisal in appraisals:
            await conn.send(
                f"  {appraisal.item_name} x{appraisal.quantity}: "
                f"${appraisal.unit_value:.2f} each = ${appraisal.total_value:.2f}"
            )
            total += float(appraisal.total_value)

        await conn.send("")
        await conn.send(f"Total value: ${total:.2f}")
        await conn.send("")
        await conn.send(f"Prices change through the day. {try_typing('prices')}")
        await conn.send(f"To sell your ore {try_typing('assay', 'assay all')}")


@registry.command("prices")
async def cmd_prices(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show today's ore prices at the assay office."""
    db = get_database()
    room_manager = get_room_manager()
    assay = get_assay_system()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        room = await room_manager.get_room(session, character.current_room_id)
        if not room or room.id != assay.ASSAY_OFFICE_ROOM_ID:
            await conn.send("The assay office posts the day's ore prices. Go there to read them.")
            return

    await conn.send("")
    await conn.send("=== Assay Office Prices ===")
    await conn.send("")
    for line in assay.price_board():
        await conn.send(f"  {line.name:<16} ${line.price:>6.2f}   ({line.describe_change()})")
    await conn.send("")


@registry.command("assay")
async def cmd_assay(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Sell ore at the assay office."""
    db = get_database()
    room_manager = get_room_manager()
    assay = get_assay_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if in assay office
        room = await room_manager.get_room(session, character.current_room_id)
        if not room or room.id != assay.ASSAY_OFFICE_ROOM_ID:
            await conn.send("You need to be at the Assay Office to sell ore.")
            return

        # Determine what to sell
        sell_all = cmd.raw_args.lower() in ("all", "everything") if cmd.raw_args else True
        item_name = cmd.raw_args if cmd.raw_args and not sell_all else None

        # Sell ore
        result = await assay.sell_ore(session, character, item_name, sell_all)

        await session.commit()

        if not result.success:
            await conn.send(result.message)
            return

        await conn.send("")
        await conn.send("The assayer examines your ore carefully...")
        await conn.send("")

        for appraisal in result.appraisals:
            await conn.send(
                f"  {appraisal.item_name} x{appraisal.quantity}: ${appraisal.total_value:.2f}"
            )

        await conn.send("")
        await conn.send(formatter.color(
            f"Total payment: ${result.total_value:.2f}",
            Colors.GREEN
        ))
        await conn.send(f"Your money: ${character.money:.2f}")
