"""Main entry point for Lost Dutchman Mine MUD server."""

import asyncio
import logging
import os
import signal
import sys
from typing import Optional

from dotenv import load_dotenv

from src.server.tls import TlsConfigError, TlsSettings, load_tls_settings

# Load environment variables
load_dotenv()


def setup_logging() -> None:
    """Configure logging for the application."""
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    # Create formatter
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # File handler (optional)
    log_file = os.getenv("LOG_FILE")
    handlers = [console_handler]

    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)

    # Configure root logger
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        handlers=handlers,
    )

    # Quiet noisy loggers
    logging.getLogger("asyncio").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if log_level == "DEBUG" else logging.WARNING
    )


async def init_database() -> None:
    """Initialize database connection and tables."""
    from src.database.connection import init_database

    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql://dutchman:goldmine@localhost:5432/lost_dutchman"
    )

    db = init_database(database_url)
    await db.init()

    logging.getLogger(__name__).info("Database initialized")


async def serve(host: str, port: int, tls: Optional[TlsSettings] = None) -> None:
    """Initialize the database and run the game server until cancelled."""
    await init_database()

    from src.server.game_loop import run_server

    logger = logging.getLogger(__name__)
    logger.info("Starting server. Press Ctrl+C to stop")

    await run_server(host, port, tls)


async def cleanup() -> None:
    """Cancel whatever is still running, then close the database."""
    logger = logging.getLogger(__name__)
    logger.info("Shutting down...")

    tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    try:
        from src.database.connection import get_database
        await get_database().close()
    except Exception as e:
        logger.error(f"Error closing database: {e}")


def main() -> None:
    """Main entry point."""
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("=" * 60)
    logger.info("Lost Dutchman Mine MUD Server")
    logger.info("=" * 60)

    # Get configuration
    host = os.getenv("SERVER_HOST", "0.0.0.0")
    port = int(os.getenv("SERVER_PORT", "4000"))

    # Never fall back to telnet alone when encryption was asked for
    try:
        tls = load_tls_settings()
    except TlsConfigError as e:
        logger.error(f"Not starting: {e}")
        sys.exit(1)

    # Create event loop
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def stop(sig: signal.Signals) -> None:
        # Cancel every task, not just the server: it waits for its clients
        logger.info(f"Received exit signal {sig.name}")
        for task in asyncio.all_tasks(loop):
            task.cancel()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop, sig)

    failed = False
    try:
        loop.run_until_complete(serve(host, port, tls))
    except asyncio.CancelledError:
        pass  # Asked to stop
    except Exception as e:
        logger.exception(f"Server error: {e}")
        failed = True
    finally:
        loop.run_until_complete(cleanup())
        loop.close()
        logger.info("Server stopped")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
