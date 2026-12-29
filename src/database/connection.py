"""Database connection management for Lost Dutchman Mine MUD."""

import os
import logging
from typing import Optional, AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from .models import Base

logger = logging.getLogger(__name__)

# Changes create_all can't make to an existing database. Each must be safe to
# run at every startup, and is also in scripts/init_db.sql.
UPGRADES = [
    # Players may carry two of the same item in the same condition
    "ALTER TABLE character_inventory DROP CONSTRAINT IF EXISTS "
    "character_inventory_character_id_item_definition_id_conditi_key",
    # Staking the Lost Dutchman
    "ALTER TABLE characters ADD COLUMN IF NOT EXISTS "
    "claim_staked BOOLEAN NOT NULL DEFAULT FALSE",
    # Dropped canteens keep their water
    "ALTER TABLE room_items ADD COLUMN IF NOT EXISTS water INTEGER",
    "ALTER TABLE room_items ADD COLUMN IF NOT EXISTS "
    "water_tainted BOOLEAN NOT NULL DEFAULT FALSE",
]

# Global database instance
_database: Optional["Database"] = None


class Database:
    """Async database connection manager."""

    def __init__(self, database_url: str):
        """Initialize database with connection URL.

        Args:
            database_url: PostgreSQL connection string (will be converted to async)
        """
        # Convert postgresql:// to postgresql+asyncpg://
        if database_url.startswith("postgresql://"):
            database_url = database_url.replace(
                "postgresql://", "postgresql+asyncpg://", 1
            )

        self._engine = create_async_engine(
            database_url,
            echo=os.getenv("LOG_LEVEL", "INFO").upper() == "DEBUG",
            pool_size=10,
            max_overflow=20,
        )
        self._session_factory = sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def init(self) -> None:
        """Initialize database tables."""
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            if conn.dialect.name == "postgresql":
                for statement in UPGRADES:
                    await conn.execute(text(statement))
        logger.info("Database tables initialized")

    async def close(self) -> None:
        """Close database connections."""
        await self._engine.dispose()
        logger.info("Database connections closed")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a database session context manager.

        Yields:
            AsyncSession for database operations
        """
        async with self._session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    @property
    def engine(self):
        """Get the SQLAlchemy engine."""
        return self._engine


def get_database() -> Database:
    """Get the global database instance.

    Returns:
        Database instance

    Raises:
        RuntimeError: If database not initialized
    """
    if _database is None:
        raise RuntimeError("Database not initialized. Call init_database() first.")
    return _database


def init_database(database_url: Optional[str] = None) -> Database:
    """Initialize the global database instance.

    Args:
        database_url: PostgreSQL connection string. Defaults to DATABASE_URL env var.

    Returns:
        Database instance
    """
    global _database

    if database_url is None:
        database_url = os.getenv(
            "DATABASE_URL",
            "postgresql://dutchman:goldmine@localhost:5432/lost_dutchman"
        )

    _database = Database(database_url)
    return _database
