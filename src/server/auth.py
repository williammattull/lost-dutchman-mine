"""Authentication system for Lost Dutchman Mine MUD."""

import re
import secrets
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import bcrypt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Player, Character, Session
from src.database.connection import get_database

logger = logging.getLogger(__name__)

# Validation constants
USERNAME_MIN_LENGTH = 3
USERNAME_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_BYTES = 72  # bcrypt's limit
CHARACTER_NAME_MIN_LENGTH = 2
CHARACTER_NAME_MAX_LENGTH = 20

# Session duration
SESSION_DURATION_HOURS = 24

# Valid username pattern (alphanumeric, underscore)
USERNAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*$")

# Valid character name pattern (letters, spaces, apostrophes)
CHARACTER_NAME_PATTERN = re.compile(r"^[a-zA-Z][a-zA-Z' ]*$")


def hash_password(password: str) -> str:
    """Hash a password using bcrypt.

    Args:
        password: Plain text password

    Returns:
        Hashed password string
    """
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against its hash.

    Args:
        password: Plain text password
        password_hash: Stored hash

    Returns:
        True if password matches
    """
    try:
        # Older bcrypt versions ignored anything past the limit; newer ones raise
        return bcrypt.checkpw(
            password.encode("utf-8")[:PASSWORD_MAX_BYTES],
            password_hash.encode("utf-8")
        )
    except Exception as e:
        logger.error(f"Password verification error: {e}")
        return False


def validate_username(username: str) -> Tuple[bool, str]:
    """Validate a username.

    Args:
        username: Username to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    if len(username) < USERNAME_MIN_LENGTH:
        return False, f"Username must be at least {USERNAME_MIN_LENGTH} characters."
    if len(username) > USERNAME_MAX_LENGTH:
        return False, f"Username must be at most {USERNAME_MAX_LENGTH} characters."
    if not USERNAME_PATTERN.match(username):
        return False, "Username must start with a letter and contain only letters, numbers, and underscores."
    return True, ""


def validate_password(password: str) -> Tuple[bool, str]:
    """Validate a password.

    Args:
        password: Password to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    if len(password) < PASSWORD_MIN_LENGTH:
        return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        return False, f"Password must be at most {PASSWORD_MAX_BYTES} characters."
    return True, ""


def validate_character_name(name: str) -> Tuple[bool, str]:
    """Validate a character name.

    Args:
        name: Character name to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    if len(name) < CHARACTER_NAME_MIN_LENGTH:
        return False, f"Name must be at least {CHARACTER_NAME_MIN_LENGTH} characters."
    if len(name) > CHARACTER_NAME_MAX_LENGTH:
        return False, f"Name must be at most {CHARACTER_NAME_MAX_LENGTH} characters."
    if not CHARACTER_NAME_PATTERN.match(name):
        return False, "Name must start with a letter and contain only letters, spaces, and apostrophes."
    return True, ""


async def create_player(
    session: AsyncSession,
    username: str,
    password: str,
) -> Tuple[Optional[Player], str]:
    """Create a new player account.

    Args:
        session: Database session
        username: Desired username
        password: Desired password

    Returns:
        Tuple of (Player or None, error_message)
    """
    # Validate username
    valid, error = validate_username(username)
    if not valid:
        return None, error

    # Validate password
    valid, error = validate_password(password)
    if not valid:
        return None, error

    # Check if username exists
    result = await session.execute(
        select(Player).where(Player.username == username.lower())
    )
    if result.scalar_one_or_none():
        return None, "That username is already taken."

    # Create player
    player = Player(
        username=username.lower(),
        password_hash=hash_password(password),
    )
    session.add(player)
    await session.flush()

    logger.info(f"Created new player: {username}")
    return player, ""


async def authenticate_player(
    session: AsyncSession,
    username: str,
    password: str,
) -> Tuple[Optional[Player], str]:
    """Authenticate a player.

    Args:
        session: Database session
        username: Username
        password: Password

    Returns:
        Tuple of (Player or None, error_message)
    """
    # Find player
    result = await session.execute(
        select(Player).where(Player.username == username.lower())
    )
    player = result.scalar_one_or_none()

    if player is None:
        return None, "Invalid username or password."

    if not player.is_active:
        return None, "This account has been deactivated."

    if not verify_password(password, player.password_hash):
        return None, "Invalid username or password."

    # Update last login
    player.last_login = datetime.now(timezone.utc)
    await session.flush()

    logger.info(f"Player authenticated: {username}")
    return player, ""


async def create_character(
    session: AsyncSession,
    player: Player,
    name: str,
) -> Tuple[Optional[Character], str]:
    """Create a character for a player.

    Args:
        session: Database session
        player: Player account
        name: Character name

    Returns:
        Tuple of (Character or None, error_message)
    """
    # Validate name
    valid, error = validate_character_name(name)
    if not valid:
        return None, error

    # Check if player already has a character
    result = await session.execute(
        select(Character).where(Character.player_id == player.id)
    )
    if result.scalar_one_or_none():
        return None, "You already have a character."

    # Create character with starting stats
    character = Character(
        player_id=player.id,
        name=name,
        hunger=100,
        thirst=100,
        health=100,
        fatigue=0,
        current_room_id=1,  # Start in Town Square
    )
    session.add(character)
    await session.flush()

    logger.info(f"Created character {name} for player {player.username}")
    return character, ""


async def get_character(
    session: AsyncSession,
    player: Player,
) -> Optional[Character]:
    """Get a player's character.

    Args:
        session: Database session
        player: Player account

    Returns:
        Character or None
    """
    result = await session.execute(
        select(Character).where(Character.player_id == player.id)
    )
    return result.scalar_one_or_none()


async def create_session(
    session: AsyncSession,
    player: Player,
) -> Session:
    """Create a new session for a player.

    Args:
        session: Database session
        player: Player account

    Returns:
        Session object
    """
    # Invalidate any existing sessions
    await session.execute(
        update(Session)
        .where(Session.player_id == player.id)
        .values(is_active=False)
    )

    # Create new session
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=SESSION_DURATION_HOURS)

    player_session = Session(
        player_id=player.id,
        session_token=token,
        expires_at=expires_at,
    )
    session.add(player_session)
    await session.flush()

    return player_session


async def invalidate_session(
    session: AsyncSession,
    player_id: int,
) -> None:
    """Invalidate all sessions for a player.

    Args:
        session: Database session
        player_id: Player ID
    """
    await session.execute(
        update(Session)
        .where(Session.player_id == player_id)
        .values(is_active=False)
    )
