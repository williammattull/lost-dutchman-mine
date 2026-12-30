"""Resting commands: rent a bed in town, or camp in the wilderness."""

import logging
import time

from sqlalchemy import select

from src.commands.combat import check_for_encounter
from src.database.connection import get_database
from src.database.models import Character
from src.game import rest
from src.game.combat import get_combat_system
from src.game.room import get_room_manager
from src.game.status_effects import StatusEffectType, get_status_system
from src.game.time_system import get_game_time
from src.game.hints import hint, try_typing
from src.server.command_parser import ParsedCommand, registry
from src.server.connection import ClientConnection
from src.server.output_formatter import Colors, formatter

logger = logging.getLogger(__name__)


async def _load_character(session, character_id: int):
    result = await session.execute(select(Character).where(Character.id == character_id))
    return result.scalar_one_or_none()


@registry.command("rest")
async def cmd_rest(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Rent a bed at the saloon for a full night's rest."""
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send(f"You can't rest in the middle of a fight! {try_typing('attack', 'flee')}")
        return

    db = get_database()
    async with db.session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        if character.current_room_id != rest.REST_ROOM_ID:
            await conn.send(
                "There's nowhere to sleep here.\n"
                + hint("rent a bed at the Dusty Nugget Saloon, or camp out in the wilderness.")
            )
            return

        poisoned = get_status_system().has_effect(
            character.id, StatusEffectType.POISONED
        )
        reason = rest.check_can_rest_in_town(character, poisoned)
        if reason:
            await conn.send(reason)
            return

        result = rest.apply_town_rest(character)
        await session.commit()

    await conn.send(
        f"You pay ${result.cost} for a room upstairs and sleep until morning."
    )
    await conn.send(formatter.color(f"You wake rested. ({result.summary()})", Colors.GREEN))


@registry.command("sleep")
async def cmd_sleep(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Alias for rest."""
    await cmd_rest(conn, cmd)


@registry.command("camp")
async def cmd_camp(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Make camp in the wilderness: free, slow, interruptible and risky."""
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send(f"You can't make camp in the middle of a fight! {try_typing('attack', 'flee')}")
        return

    db = get_database()
    room_manager = get_room_manager()

    # Validate, then release the database session before waiting
    async with db.session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        room = await room_manager.get_room(session, character.current_room_id)
        if not room or room.room_type != "wilderness":
            await conn.send(
                "You can only make camp out in the wilderness.\n"
                + hint("in town, rest at the Dusty Nugget Saloon.")
            )
            return

        if not rest.needs_rest(character):
            await conn.send("You're rested and healthy; there's no need to make camp.")
            return

        room_id = room.id
        terrain = room.terrain or "desert"

    await conn.send(
        f"You make camp and settle in for a rest. "
        f"(about {rest.CAMP_SECONDS} seconds; type anything to break camp)"
    )

    started = time.monotonic()
    interrupted = await conn.wait_for_interrupt(rest.CAMP_SECONDS)
    elapsed = time.monotonic() - started

    async with db.session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            return

        # Something moved the player while they slept (e.g. they died); no recovery
        if character.current_room_id != room_id:
            return

        result = rest.apply_camp(character, elapsed)
        await session.commit()

    if interrupted:
        await conn.send("You break camp early.")
    else:
        await conn.send("You finish your rest and break camp.")
    await conn.send(formatter.color(f"You rest. ({result.summary()})", Colors.GREEN))

    # The risk of sleeping out in the open: one encounter roll per camp
    await check_for_encounter(conn, terrain, get_game_time().is_night)
