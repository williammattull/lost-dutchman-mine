"""Main game loop for Lost Dutchman Mine MUD."""

import asyncio
import logging
import os
from typing import List, Optional

from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character
from src.game.advice import add_advice
from src.game.time_system import get_game_time
from src.game.room import get_room_manager
from src.game.survival import get_survival_system
from src.game.death import apply_death
from src.game.market import get_market_system
from src.game.hints import try_typing
from .connection import ClientConnection, ConnectionManager, ConnectionState
from .command_parser import registry
from .login_handler import handle_login_flow
from .tls import HANDSHAKE_SECONDS, TlsSettings
from .output_formatter import formatter

# Import commands to register them
import src.commands.basic  # noqa: F401
import src.commands.inventory  # noqa: F401
import src.commands.economy  # noqa: F401
import src.commands.wilderness  # noqa: F401
import src.commands.activities  # noqa: F401
import src.commands.combat  # noqa: F401
import src.commands.rest  # noqa: F401
import src.commands.quest  # noqa: F401
import src.commands.jobs  # noqa: F401

logger = logging.getLogger(__name__)

# Global connection manager
_connection_manager: Optional[ConnectionManager] = None


def get_connection_manager() -> ConnectionManager:
    """Get the global connection manager."""
    if _connection_manager is None:
        raise RuntimeError("Connection manager not initialized.")
    return _connection_manager


async def handle_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
) -> None:
    """Handle a single client connection.

    Args:
        reader: Stream reader
        writer: Stream writer
    """
    manager = get_connection_manager()
    conn = await manager.add(reader, writer)

    try:
        # Handle login/registration
        success = await handle_login_flow(conn)

        if not success:
            await manager.remove(conn)
            return

        # Show initial room
        from src.commands.basic import cmd_look
        from src.server.command_parser import ParsedCommand
        await cmd_look(conn, ParsedCommand("look", [], "", "look"))

        # Main game loop
        while conn.state == ConnectionState.PLAYING:
            if conn.queued_line is not None:
                # Typed while a command (like camping) was waiting
                line, conn.queued_line = conn.queued_line, None
            else:
                await conn.send_prompt("\n> ")
                line = await conn.readline()
            if line is None:
                break

            if not line.strip():
                continue

            # Execute command
            handled = await registry.execute(conn, line)
            if not handled:
                await conn.send(f"I don't understand '{line}'. {try_typing('help')}")

            # Check if disconnected by command
            if conn.state == ConnectionState.DISCONNECTED:
                break

    except Exception as e:
        logger.exception(f"Error handling client {conn.address}: {e}")
        await conn.send(formatter.error("An unexpected error occurred."))

    finally:
        logger.info(f"Client disconnecting: {conn.address}")
        await manager.remove(conn)


async def survival_tick() -> None:
    """Apply survival stat decay to all online players.

    Called periodically to update hunger, thirst, and fatigue.
    Also advances weather simulation and processes status effects.
    """
    from src.game.weather import get_weather_system
    from src.game.status_effects import get_status_system

    manager = get_connection_manager()
    survival = get_survival_system()
    room_manager = get_room_manager()
    db = get_database()
    weather = get_weather_system()
    game_time = get_game_time()
    status_system = get_status_system()

    # Ore prices drift every tick, whether or not anyone is online
    get_market_system().tick()

    # Tick weather
    weather_msg = weather.tick(is_day=not game_time.is_night)
    if weather_msg:
        # Broadcast weather change to all players
        await manager.broadcast(f"\n{weather_msg}")

    playing = manager.get_playing_connections()
    if not playing:
        return

    async with db.session() as session:
        for conn in playing:
            if not conn.character_id:
                continue

            # Get character
            result = await session.execute(
                select(Character).where(Character.id == conn.character_id)
            )
            character = result.scalar_one_or_none()

            if not character:
                continue

            # Get current room for terrain info
            room = await room_manager.get_room(session, character.current_room_id)
            terrain = room.terrain if room else None

            # Get weather thirst multiplier
            weather_mult = weather.get_current().thirst_multiplier

            # Apply stat decay
            died, messages = survival.apply_stat_decay(
                character, terrain, weather_thirst_mult=weather_mult
            )

            messages = await add_advice(session, character, messages)

            # Process status effects (poison, wounds, etc.)
            effect_results = status_system.process_tick(conn.character_id)
            for effect_result in effect_results:
                if effect_result["damage"] > 0:
                    character.health = max(0, character.health - effect_result["damage"])
                    if character.health == 0:
                        died = True
                if effect_result["message"]:
                    messages.append(effect_result["message"])

            # Send warning messages to player
            for msg in messages:
                try:
                    await conn.send(f"\n{msg}")
                except Exception:
                    pass

            if died:
                death = apply_death(character)
                try:
                    await conn.send("\nYou have died!")
                    await conn.send(death.summary())
                except Exception:
                    pass

        await session.commit()


async def survival_tick_loop() -> None:
    """Run the survival tick loop."""
    # Tick every 30 seconds (real time)
    while True:
        await asyncio.sleep(30)
        try:
            await survival_tick()
        except Exception as e:
            logger.error(f"Error in survival tick: {e}")


def get_wilderness_seed() -> Optional[int]:
    """Seed for a new world from WILDERNESS_SEED, or None for a random one.

    Only used when the database has no wilderness yet.
    """
    value = os.getenv("WILDERNESS_SEED", "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"WILDERNESS_SEED must be a whole number, not {value!r}") from None


async def start_world() -> None:
    """Load the world and start its clocks, ready for players."""
    from src.game.wilderness import get_wilderness_manager

    global _connection_manager
    _connection_manager = ConnectionManager()

    # Start the game time system
    game_time = get_game_time()
    game_time.start()
    logger.info("Game time system started")

    # Start the survival tick loop
    asyncio.create_task(survival_tick_loop())
    logger.info("Survival tick system started")

    # Preload town rooms into cache
    db = get_database()
    room_manager = get_room_manager()
    async with db.session() as session:
        count = await room_manager.preload_rooms(session, room_type="town")
        logger.info(f"Preloaded {count} town rooms")

    # Initialize wilderness map
    wilderness = get_wilderness_manager()
    async with db.session() as session:
        wilderness_map = await wilderness.initialize(session, seed=get_wilderness_seed())
        logger.info(f"Wilderness initialized: {wilderness_map.width}x{wilderness_map.height}")
        if wilderness_map.lost_dutchman_location:
            logger.info(f"Lost Dutchman Mine at: {wilderness_map.lost_dutchman_location}")


async def open_listeners(
    host: str, port: int, tls: Optional[TlsSettings] = None
) -> List[asyncio.Server]:
    """Let players in over telnet, and over TLS when it's set up.

    Args:
        host: Host to bind to
        port: Port for plain telnet
        tls: Certificate and port for encrypted connections

    Returns:
        The telnet server, then the TLS server if there is one
    """
    servers = [await asyncio.start_server(handle_client, host, port)]
    if tls:
        try:
            servers.append(await asyncio.start_server(
                handle_client, host, tls.port,
                ssl=tls.context, ssl_handshake_timeout=HANDSHAKE_SECONDS,
            ))
        except Exception:
            servers[0].close()
            raise

    for server, kind in zip(servers, ("telnet, not encrypted", "TLS, encrypted")):
        addr = server.sockets[0].getsockname()
        logger.info(f"Server started on {addr[0]}:{addr[1]} ({kind})")
    return servers


async def run_server(
    host: str = "0.0.0.0", port: int = 4000, tls: Optional[TlsSettings] = None
) -> None:
    """Run the game server until interrupted.

    Args:
        host: Host to bind to
        port: Port for plain telnet
        tls: Certificate and port for encrypted connections
    """
    await start_world()
    servers = await open_listeners(host, port, tls)
    jobs = [server.serve_forever() for server in servers]
    if tls:
        jobs.append(tls.watch())
    try:
        await asyncio.gather(*jobs)
    finally:
        for server in servers:
            server.close()
