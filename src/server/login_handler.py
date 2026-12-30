"""Login and character creation flow for Lost Dutchman Mine MUD."""

import logging
from typing import Optional, Tuple

from src.database.connection import get_database
from src.database.models import Player, Character
from .connection import ClientConnection, ConnectionState
from .auth import (
    authenticate_player,
    create_player,
    create_character,
    get_character,
    create_session,
)
from .limits import MAX_FAILURES_PER_CONNECTION, describe_wait, get_sign_in_limits
from .output_formatter import formatter

from src.game.hints import hint, try_typing

logger = logging.getLogger(__name__)

# ASCII art banner
WELCOME_BANNER = r"""
╔═════════════════════════════════════════════════════════════════════════════════════╗
║                                                                                     ║
║                         ██╗      ██████╗ ███████╗████████╗                          ║
║                         ██║     ██╔═══██╗██╔════╝╚══██╔══╝                          ║
║                         ██║     ██║   ██║███████╗   ██║                             ║
║                         ██║     ██║   ██║╚════██║   ██║                             ║
║                         ███████╗╚██████╔╝███████║   ██║                             ║
║                         ╚══════╝ ╚═════╝ ╚══════╝   ╚═╝                             ║
║                                                                                     ║
║ ██████╗ ██╗   ██╗████████╗ ██████╗██╗  ██╗███╗   ███╗ █████╗ ███╗   ██╗ ██╗███████╗ ║
║ ██╔══██╗██║   ██║╚══██╔══╝██╔════╝██║  ██║████╗ ████║██╔══██╗████╗  ██║ ╚═╝██╔════╝ ║
║ ██║  ██║██║   ██║   ██║   ██║     ███████║██╔████╔██║███████║██╔██╗ ██║    ███████╗ ║
║ ██║  ██║██║   ██║   ██║   ██║     ██╔══██║██║╚██╔╝██║██╔══██║██║╚██╗██║    ╚════██║ ║
║ ██████╔╝╚██████╔╝   ██║   ╚██████╗██║  ██║██║ ╚═╝ ██║██║  ██║██║ ╚████║    ███████║ ║
║ ╚═════╝  ╚═════╝    ╚═╝    ╚═════╝╚═╝  ╚═╝╚═╝     ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝    ╚══════╝ ║
║                                                                                     ║
║                       ███╗   ███╗██╗███╗   ██╗███████╗                              ║
║                       ████╗ ████║██║████╗  ██║██╔════╝                              ║
║                       ██╔████╔██║██║██╔██╗ ██║█████╗                                ║
║                       ██║╚██╔╝██║██║██║╚██╗██║██╔══╝                                ║
║                       ██║ ╚═╝ ██║██║██║ ╚████║███████╗                              ║
║                       ╚═╝     ╚═╝╚═╝╚═╝  ╚═══╝╚══════╝                              ║
║                                                                                     ║
║                  A Multi-User Dungeon set in 1860s Arizona                          ║
║                          Seek gold. Stake your claim.                               ║
║                                                                                     ║
╚═════════════════════════════════════════════════════════════════════════════════════╝
"""


async def show_welcome(conn: ClientConnection) -> None:
    """Display the welcome screen.

    Args:
        conn: Client connection
    """
    await conn.send(WELCOME_BANNER)
    await conn.send("")
    await conn.send("Welcome, prospector! The year is 1865, and tales of gold")
    await conn.send("in the Superstition Mountains have drawn you to Goldfield, Arizona.")
    await conn.send("")
    await conn.send("Enter 'new' to create a new account, or your username to log in.")
    await conn.send("")


async def handle_login_flow(conn: ClientConnection) -> bool:
    """Handle the complete login/registration flow.

    Args:
        conn: Client connection

    Returns:
        True if login successful, False if connection should close
    """
    await show_welcome(conn)
    failures = 0

    while True:
        conn.state = ConnectionState.LOGIN_USERNAME
        await conn.send_prompt("Username (or 'new'): ")

        username = await conn.readline()
        if username is None:
            return False

        if username.lower() == "new":
            # Registration flow
            result = await handle_registration(conn)
            if result:
                return True
            continue  # Go back to login prompt if registration failed

        if not username:
            continue

        # Login flow
        if await _refuse_sign_in(conn):
            continue
        conn.state = ConnectionState.LOGIN_PASSWORD
        await conn.send_prompt("Password: ")

        password = await conn.readline_password()
        if password is None:
            return False

        # Authenticate. The attempt counts as failed until it succeeds.
        limit = get_sign_in_limits().failures
        receipt = limit.take(conn.ip)
        if receipt is None:
            await _refuse_sign_in(conn)
            continue
        counts = False
        try:
            async with get_database().session() as session:
                player, error = await authenticate_player(session, username, password)
                character = await get_character(session, player) if player else None
            counts = player is None
        finally:
            if not counts:
                limit.give_back(conn.ip, receipt)

        if player is None:
            failures += 1
            logger.info(f"Failed sign-in from {conn.address}")
            await conn.send(formatter.error(error))
            await conn.send("")
            if failures >= MAX_FAILURES_PER_CONNECTION:
                if not await _refuse_sign_in(conn):
                    await conn.send(
                        "That's too many failed sign-ins on one connection. "
                        "You can connect and try again now."
                    )
                return False
            continue

        if character is None:
            # Need to create character
            await conn.send("")
            await conn.send("You don't have a character yet. Let's create one!")
            character = await handle_character_creation(conn, player)
            if character is None:
                continue

        await enter_game(conn, player, character)

        await conn.send("")
        await conn.send(formatter.success(f"Welcome back, {character.name}!"))
        await conn.send("")

        return True


async def _refuse_sign_in(conn: ClientConnection) -> bool:
    """Turn away an address with too many failed sign-ins. True if refused."""
    wait = get_sign_in_limits().failures.seconds_left(conn.ip)
    if wait <= 0:
        return False
    await conn.send(formatter.error("Too many failed sign-ins from your address."))
    await conn.send(hint(f"try again in {describe_wait(wait)}."))
    await conn.send("")
    return True


async def _refuse_sign_up(conn: ClientConnection) -> bool:
    """Turn away an address that made too many accounts. True if refused."""
    wait = get_sign_in_limits().accounts.seconds_left(conn.ip)
    if wait <= 0:
        return False
    await conn.send(formatter.error("Too many new accounts from your address."))
    await conn.send(
        hint(f"try again in {describe_wait(wait)}. You can still sign in to an account you have.")
    )
    await conn.send("")
    return True


async def enter_game(
    conn: ClientConnection,
    player: Player,
    character: Character,
) -> None:
    """Record the login session and mark the connection as playing.

    A character can only be played from one place: the newest login wins.
    """
    from .game_loop import get_connection_manager

    async with get_database().session() as session:
        await create_session(session, player)

    conn.player_id = player.id
    conn.character_id = character.id
    conn.username = player.username
    conn.state = ConnectionState.PLAYING

    await get_connection_manager().disconnect_others(conn)


async def handle_registration(conn: ClientConnection) -> bool:
    """Handle new player registration.

    Args:
        conn: Client connection

    Returns:
        True if registration and login successful
    """
    if await _refuse_sign_up(conn):
        return False

    await conn.send("")
    await conn.send("=== New Prospector Registration ===")
    await conn.send("")

    # Get username
    conn.state = ConnectionState.CREATE_USERNAME
    await conn.send("Choose a username (3-20 characters, letters/numbers/underscores):")
    await conn.send_prompt("Username: ")

    username = await conn.readline()
    if username is None:
        return False

    if not username:
        await conn.send(formatter.error("Registration cancelled."))
        return False

    # Get password
    conn.state = ConnectionState.CREATE_PASSWORD
    await conn.send_prompt("Choose a password (6+ characters): ")

    password = await conn.readline_password()
    if password is None:
        return False

    # Confirm password
    conn.state = ConnectionState.CREATE_PASSWORD_CONFIRM
    await conn.send_prompt("Confirm password: ")

    password_confirm = await conn.readline_password()
    if password_confirm is None:
        return False

    if password != password_confirm:
        await conn.send(formatter.error("Passwords don't match."))
        return False

    # Create account
    limit = get_sign_in_limits().accounts
    receipt = limit.take(conn.ip)
    if receipt is None:
        await _refuse_sign_up(conn)
        return False
    created = False
    try:
        async with get_database().session() as session:
            player, error = await create_player(session, username, password)
        created = player is not None
    finally:
        if not created:
            limit.give_back(conn.ip, receipt)

    if player is None:
        await conn.send(formatter.error(error))
        return False

    await conn.send(formatter.success("Account created!"))
    await conn.send("")

    # Create character
    character = await handle_character_creation(conn, player)
    if character is None:
        return False

    await enter_game(conn, player, character)

    await conn.send("")
    await conn.send(formatter.success(f"Welcome to Goldfield, {character.name}!"))
    await conn.send(f"For a list of commands {try_typing('help')}")
    await conn.send(hint("new in town? Start with the notice board in the Town Square."))
    await conn.send("")

    return True


async def give_starting_equipment(session, character_id: int) -> None:
    """Give a new character their starting equipment.

    Args:
        session: Database session
        character_id: Character ID
    """
    from src.database.models import CharacterInventory

    # Starting items: canteen, beef jerky x3, hunting knife
    starting_items = [
        (10, 1, False),  # Canteen
        (30, 3, False),  # Beef Jerky x3
        (21, 1, True),   # Hunting Knife, ready to use
    ]

    for item_id, quantity, equipped in starting_items:
        inv_item = CharacterInventory(
            character_id=character_id,
            item_definition_id=item_id,
            quantity=quantity,
            condition=100,
            is_equipped=equipped,
        )
        session.add(inv_item)

    await session.flush()


async def handle_character_creation(
    conn: ClientConnection,
    player: Player,
) -> Optional[Character]:
    """Handle character creation.

    No database session is open while waiting for the player to type a name.

    Args:
        conn: Client connection
        player: Player account

    Returns:
        Character or None if cancelled
    """
    await conn.send("")
    await conn.send("=== Create Your Character ===")
    await conn.send("")
    await conn.send("What shall we call you, prospector?")
    await conn.send("(2-20 characters, letters and spaces only)")

    conn.state = ConnectionState.CREATE_CHARACTER_NAME
    await conn.send_prompt("Character name: ")

    name = await conn.readline()
    if name is None or not name:
        await conn.send(formatter.error("Character creation cancelled."))
        return None

    async with get_database().session() as session:
        character, error = await create_character(session, player, name)
        if character is not None:
            await give_starting_equipment(session, character.id)

    if character is None:
        await conn.send(formatter.error(error))
        return None

    await conn.send("")
    await conn.send(f"You arrive in Goldfield with $50 in your pocket,")
    await conn.send("a canteen, some jerky, and a hunting knife.")
    await conn.send("Dreams of striking it rich fill your head.")
    await conn.send("")

    return character
