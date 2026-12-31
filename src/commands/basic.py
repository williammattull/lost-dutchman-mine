"""Basic commands for Lost Dutchman Mine MUD."""

import logging
from collections import Counter

from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, Room, RoomExit
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter, Colors
from src.commands import jobs as jobs_commands
from src.game import jobs, quest
from src.game.advice import add_advice
from src.game.claim import get_titles
from src.game.economy import get_economy_manager
from src.game.inventory import get_inventory_manager
from src.game.room import get_room_manager
from src.game.time_system import get_game_time
from src.game.hints import try_typing

logger = logging.getLogger(__name__)


@registry.command("look")
async def cmd_look(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Look at the current room or an object."""
    if cmd.verb == "look" and set(cmd.raw_args.lower().split()) & jobs_commands.BOARD_WORDS:
        await jobs_commands.read_board(conn, cmd)
        return

    db = get_database()
    room_manager = get_room_manager()
    game_time = get_game_time()

    async with db.session() as session:
        # Get character's current room
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get room using room manager
        room = await room_manager.get_room(session, character.current_room_id)

        if not room:
            await conn.send(formatter.error("You are in a void..."))
            return

        # Display room
        await conn.send("")
        await conn.send(formatter.room_title(room.name))
        await conn.send("")

        # Get appropriate description based on time of day
        description = room.get_description(is_night=game_time.is_night)
        await conn.send(formatter.room_description(description))
        await conn.send("")

        # Show time of day description
        from src.server.output_formatter import Colors
        await conn.send(formatter.color(game_time.get_description(), Colors.DIM))
        await conn.send("")

        if room.id == jobs.BOARD_ROOM_ID:
            await conn.send(
                f"A notice board stands by the well, thick with papers. {try_typing('read board')}"
            )
            await conn.send("")

        # Show who is here
        people = await jobs.get_people(session, room.id)
        if people:
            names = ", ".join(person.name for person in people)
            await conn.send(f"You see: {names} {try_typing(f'talk {jobs.call_name(people[0])}')}")
            await conn.send("")

        # Show what LIST is good for here
        if room.id == quest.GAZETTE_ROOM_ID:
            offer = "Miss Wells has heard rumors about a lost map."
        else:
            shop = await get_economy_manager().get_shop(session, room.id)
            offer = f"{shop.npc_name} has goods for sale." if shop and shop.sells_items else None
        if offer:
            await conn.send(f"{offer} {try_typing('list')}")
            await conn.send("")

        # Show items on the ground
        ground = Counter()
        for item in await get_inventory_manager().get_room_items(session, room.id):
            ground[item.name] += item.quantity
        if ground:
            names = [f"{name} (x{n})" if n > 1 else name for name, n in ground.items()]
            await conn.send(f"On the ground: {', '.join(names)}")
            await conn.send("")

        # Show exits
        exit_directions = room.get_exit_directions()
        await conn.send(formatter.exits(exit_directions))


@registry.command("go")
async def cmd_go(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Move in a direction."""
    from src.game.survival import get_survival_system
    from src.game.wilderness import get_wilderness_manager
    from src.game.combat import get_combat_system
    from src.commands.combat import check_for_encounter

    # Check if in combat
    combat_system = get_combat_system()
    if combat_system.is_in_combat(conn.character_id):
        await conn.send(f"You can't leave while in combat! {try_typing('attack', 'flee')}")
        return

    if not cmd.noun:
        await conn.send("Go where? Specify a direction.")
        return

    direction = registry.parser.normalize_direction(cmd.noun) or cmd.noun.lower()

    db = get_database()
    room_manager = get_room_manager()
    survival = get_survival_system()
    wilderness = get_wilderness_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if character can move
        can_move, reason = survival.can_move(character)
        if not can_move:
            await conn.send(formatter.error(reason))
            return

        # Get current room
        current_room = await room_manager.get_room(session, character.current_room_id)
        if not current_room:
            await conn.send(formatter.error("You are lost in a void..."))
            return

        # Find exit in that direction
        room_exit = current_room.get_exit(direction)

        if not room_exit:
            await conn.send("You can't go that way.")
            return

        # Get the destination room to check terrain
        dest_room = await room_manager.get_room(session, room_exit.to_room_id)
        terrain = dest_room.terrain if dest_room else None

        # Apply movement effects based on terrain
        effect_messages = survival.apply_movement_effects(character, terrain)
        effect_messages = await add_advice(session, character, effect_messages)

        # Move character
        character.current_room_id = room_exit.to_room_id

        # If moving into wilderness, mark as explored
        if dest_room and dest_room.room_type == "wilderness":
            coords = wilderness.get_coords_for_room_id(room_exit.to_room_id)
            if coords:
                is_new = await wilderness.mark_explored(
                    session, conn.character_id, coords[0], coords[1]
                )
                if is_new:
                    cell = wilderness.get_cell(coords[0], coords[1])
                    if cell and cell.has_landmark:
                        effect_messages.append(
                            f"You have discovered: {cell.landmark_name}!"
                        )

        await session.commit()

    # Show movement effects
    for msg in effect_messages:
        await conn.send(formatter.color(msg, Colors.YELLOW))

    # Show new room (outside the session so cmd_look gets committed data)
    await cmd_look(conn, cmd)

    # Check for random encounter in wilderness
    if dest_room and dest_room.room_type == "wilderness":
        game_time = get_game_time()
        if not await jobs_commands.travel_for_job(conn, terrain or "desert"):
            await check_for_encounter(conn, terrain or "desert", is_night=game_time.is_night)


@registry.command("enter")
async def cmd_enter(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Enter a building or location."""
    if not cmd.raw_args:
        await conn.send("Enter where?")
        return

    # Try "enter <target>" as a direction
    target = cmd.raw_args.lower()
    direction = f"enter {target}"

    db = get_database()
    room_manager = get_room_manager()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        current_room = await room_manager.get_room(session, character.current_room_id)
        if not current_room:
            await conn.send(formatter.error("You are lost..."))
            return

        # Try compound direction first (e.g., "enter saloon")
        room_exit = current_room.get_exit(direction)

        # If not found, try just "enter"
        if not room_exit:
            room_exit = current_room.get_exit("enter")

        if not room_exit:
            await conn.send(f"You can't enter '{target}' from here.")
            return

        # Move character
        character.current_room_id = room_exit.to_room_id
        await session.commit()

    # Show new room (outside the session so cmd_look gets committed data)
    await cmd_look(conn, cmd)


@registry.command("exit")
async def cmd_exit_room(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Exit current building."""
    db = get_database()
    room_manager = get_room_manager()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        current_room = await room_manager.get_room(session, character.current_room_id)
        if not current_room:
            await conn.send(formatter.error("You are lost..."))
            return

        # Try "exit" direction
        room_exit = current_room.get_exit("exit")

        # Also try "leave"
        if not room_exit:
            room_exit = current_room.get_exit("leave")

        # Try "out"
        if not room_exit:
            room_exit = current_room.get_exit("out")

        if not room_exit:
            await conn.send("There's no obvious exit here. Try a direction.")
            return

        # Move character
        character.current_room_id = room_exit.to_room_id
        await session.commit()

    # Show new room (outside the session so cmd_look gets committed data)
    await conn.send("You exit the building.")
    await cmd_look(conn, cmd)


# Alias "leave" to exit
@registry.command("leave")
async def cmd_leave(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Leave current building (alias for exit)."""
    await cmd_exit_room(conn, cmd)


@registry.command("time")
async def cmd_time(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show the current game time."""
    game_time = get_game_time()

    await conn.send("")
    await conn.send(f"It is currently {game_time.get_time_string()} on Day {game_time.day}.")
    await conn.send(game_time.get_description())


@registry.command("weather")
async def cmd_weather(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show the current weather conditions."""
    from src.game.weather import get_weather_system

    weather = get_weather_system()
    conditions = weather.get_current()

    await conn.send("")
    await conn.send("=== Weather Conditions ===")
    await conn.send("")
    await conn.send(conditions.get_description())
    await conn.send(f"Temperature: {conditions.temperature}F")
    await conn.send(weather.get_temperature_description())

    if conditions.visibility_modifier:
        await conn.send("")
        await conn.send(conditions.visibility_modifier)

    if conditions.travel_warning:
        await conn.send("")
        await conn.send(formatter.color(conditions.travel_warning, Colors.YELLOW))


@registry.command("status")
async def cmd_status(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Display character status."""
    from src.game.survival import get_survival_system

    db = get_database()
    survival = get_survival_system()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        await conn.send("")
        await conn.send(f"=== {character.name} ===")
        await conn.send("")

        # Health
        health_status = survival.get_health_status(character.health)
        await conn.send(formatter.stat_bar("Health", character.health))

        # Hunger
        hunger_status = survival.get_hunger_status(character.hunger)
        await conn.send(formatter.stat_bar("Hunger", character.hunger))

        # Thirst
        thirst_status = survival.get_thirst_status(character.thirst)
        await conn.send(formatter.stat_bar("Thirst", character.thirst))

        # Fatigue (display inverted - 0 is good, 100 is bad)
        fatigue_status = survival.get_fatigue_status(character.fatigue)
        await conn.send(formatter.stat_bar("Energy", 100 - character.fatigue))

        await conn.send("")

        # Show any warnings
        from src.game.survival import StatLevel
        warnings = []
        if health_status.level in (StatLevel.CRITICAL, StatLevel.DANGER):
            warnings.append(health_status.message)
        if hunger_status.level in (StatLevel.CRITICAL, StatLevel.DANGER):
            warnings.append(hunger_status.message)
        if thirst_status.level in (StatLevel.CRITICAL, StatLevel.DANGER):
            warnings.append(thirst_status.message)
        if fatigue_status.level in (StatLevel.CRITICAL, StatLevel.DANGER):
            warnings.append(fatigue_status.message)

        if warnings:
            for warning in warnings:
                await conn.send(formatter.color(f"! {warning}", Colors.YELLOW))
            await conn.send("")

        await conn.send(f"Money: {formatter.money(float(character.money))}")
        await conn.send(f"Bank:  {formatter.money(float(character.bank_balance))}")


@registry.command("help")
async def cmd_help(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Display help information."""
    await conn.send("")
    await conn.send("=== Lost Dutchman Mine - Commands ===")
    await conn.send("")
    await conn.send("Movement:")
    await conn.send("  north/n, south/s, east/e, west/w - Move in a direction")
    await conn.send("  look/l                           - Look around")
    await conn.send("  enter <place>                    - Enter a building")
    await conn.send("  exit/leave                       - Exit current building")
    await conn.send("")
    await conn.send("Items:")
    await conn.send("  inventory/i                      - View your belongings")
    await conn.send("  get/take <item>                  - Pick up an item")
    await conn.send("  drop <item>                      - Drop an item")
    await conn.send("  examine <item>                   - Look at an item closely")
    await conn.send("  equip <item>                     - Equip a tool or weapon")
    await conn.send("  use <item>                       - Use an item")
    await conn.send("")
    await conn.send("Survival:")
    await conn.send("  eat <food>                       - Eat food to restore hunger")
    await conn.send("  drink [item]                     - Drink from canteen or item")
    await conn.send("  fill                             - Fill canteen (river, oasis, well, saloon)")
    await conn.send("  status/stats                     - View your condition")
    await conn.send("  rest/sleep                       - Rent a bed at the saloon ($5)")
    await conn.send("  camp                             - Rest outdoors (slow, risky)")
    await conn.send("")
    await conn.send("Economy:")
    await conn.send("  list (or shop, browse)           - See what's for sale here")
    await conn.send("  buy <item> [qty]                 - Purchase an item (e.g. buy jerky 5)")
    await conn.send("  sell <item> [qty|all]            - Sell an item (e.g. sell raw fish all)")
    await conn.send("  balance                          - Check your finances")
    await conn.send("  deposit <amount>                 - Deposit money at bank")
    await conn.send("  withdraw <amount>                - Withdraw from bank")
    await conn.send("")
    await conn.send("Exploration:")
    await conn.send("  survey                           - Survey wilderness area")
    await conn.send("  coordinates                      - Show your position")
    await conn.send("  wildmap                          - View explored wilderness")
    await conn.send("  exploration                      - Show exploration progress")
    await conn.send("")
    await conn.send("People and jobs:")
    await conn.send("  read board, read <number>        - Read the notices in the Town Square")
    await conn.send("  talk <person>                    - Talk to someone")
    await conn.send("  ask zeke about <topic>           - Ask Zeke, in the Town Square, anything")
    await conn.send("  accept                           - Take the job they offered")
    await conn.send("  jobs                             - Check on your job")
    await conn.send("  abandon                          - Give up your job")
    await conn.send("")
    await conn.send("The Lost Dutchman:")
    await conn.send("  list (at the Gazette)            - Hear rumors about the lost map")
    await conn.send("  search                           - Search a wilderness landmark")
    await conn.send("  read map                         - Study your map pieces")
    await conn.send("  claim                            - Stake the mine, then register it in town")
    await conn.send("  fame                             - See who has claimed the mine")
    await conn.send("")
    await conn.send("Activities:")
    await conn.send("  pan                              - Pan for gold (at river)")
    await conn.send("  mine                             - Mine for ore (in cave/mine)")
    await conn.send("  fish                             - Fish (at river)")
    await conn.send("  appraise                         - Appraise ore value")
    await conn.send("  prices                           - Today's ore prices (at assay office)")
    await conn.send("  assay [all]                      - Sell ore at assay office")
    await conn.send("")
    await conn.send("Combat:")
    await conn.send("  attack/kill                      - Attack an enemy")
    await conn.send("  flee/run                         - Try to escape combat")
    await conn.send("  wanted                           - View wanted posters (at Sheriff)")
    await conn.send("  bounty [collect]                 - Check/collect bounties")
    await conn.send("  effects                          - View status effects")
    await conn.send("  cure [poison|all]                - Use antivenom or see doctor")
    await conn.send("")
    await conn.send("Information:")
    await conn.send("  time                             - Check the time of day")
    await conn.send("  weather                          - Check weather conditions")
    await conn.send("  map                              - View town map")
    await conn.send("  who                              - List online players")
    await conn.send("  help/?                           - This help screen")
    await conn.send("")
    await conn.send("Communication:")
    await conn.send("  say <message>                    - Speak to the room")
    await conn.send("  shout <message>                  - Yell to the area")
    await conn.send("")
    await conn.send("System:")
    await conn.send("  quit                             - Leave the game")
    await conn.send("")


@registry.command("quit")
async def cmd_quit(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Quit the game."""
    await conn.send("")
    await conn.send("Thanks for playing Lost Dutchman Mine!")
    await conn.send("Your progress has been saved. See you next time, prospector!")
    await conn.send("")
    from src.server.connection import ConnectionState
    conn.state = ConnectionState.DISCONNECTED


@registry.command("who")
async def cmd_who(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """List online players."""
    from src.server.game_loop import get_connection_manager

    manager = get_connection_manager()
    playing = manager.get_playing_connections()
    async with get_database().session() as session:
        titles = await get_titles(session, [other.character_id for other in playing])

    await conn.send("")
    await conn.send(f"=== Online Players ({len(playing)}) ===")
    await conn.send("")

    if not playing:
        await conn.send("No one else is here.")
    else:
        for player_conn in playing:
            name = player_conn.username or "Unknown"
            title = titles.get(player_conn.character_id)
            await conn.send(f"  {name}, {title}" if title else f"  {name}")

    await conn.send("")


@registry.command("say")
async def cmd_say(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Say something to the room."""
    if not cmd.raw_args:
        await conn.send("Say what?")
        return

    db = get_database()
    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()
        name = character.name if character else "Someone"

    # Send to self
    await conn.send(f'You say, "{cmd.raw_args}"')

    # Send to others in room (placeholder - need room-based messaging)
    # For now, broadcast to all
    from src.server.game_loop import get_connection_manager
    manager = get_connection_manager()
    await manager.broadcast(
        formatter.speech(name, cmd.raw_args),
        exclude=conn
    )


@registry.command("shout")
async def cmd_shout(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Shout something to the area."""
    if not cmd.raw_args:
        await conn.send("Shout what?")
        return

    db = get_database()
    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()
        name = character.name if character else "Someone"

    message = cmd.raw_args.upper()
    await conn.send(f'You shout, "{message}!"')

    from src.server.game_loop import get_connection_manager
    manager = get_connection_manager()
    await manager.broadcast(
        f'{name} shouts, "{message}!"',
        exclude=conn
    )


@registry.command("map")
async def cmd_map(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Display a simple map of Goldfield."""
    await conn.send("")
    await conn.send("=== Map of Goldfield ===")
    await conn.send("")
    await conn.send("                    [Bank]---[Sheriff]---[Gazette]")
    await conn.send("                       |                     |")
    await conn.send("                    [Assay]              [Doctor]")
    await conn.send("                       |")
    await conn.send("    [Livery]---[Town Square]---[Mercantile]")
    await conn.send("                       |")
    await conn.send("                 [Desert Road]")
    await conn.send("                       |")
    await conn.send("                   (Wilderness)")
    await conn.send("")
    await conn.send("You are in Goldfield, Arizona Territory.")
