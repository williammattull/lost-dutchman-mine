"""Tests for authentication system."""

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.database.models import Player, Character
from src.server.auth import (
    hash_password,
    verify_password,
    validate_username,
    validate_password,
    validate_character_name,
    create_player,
    authenticate_player,
    create_character,
)


class TestPasswordHashing:
    """Tests for password hashing functions."""

    def test_hash_password(self):
        """Test that passwords are hashed."""
        password = "testpassword123"
        hashed = hash_password(password)
        assert hashed != password
        assert len(hashed) > 0

    def test_verify_password_correct(self):
        """Test password verification with correct password."""
        password = "testpassword123"
        hashed = hash_password(password)
        assert verify_password(password, hashed)

    def test_verify_password_incorrect(self):
        """Test password verification with incorrect password."""
        password = "testpassword123"
        hashed = hash_password(password)
        assert not verify_password("wrongpassword", hashed)


class TestValidation:
    """Tests for input validation functions."""

    def test_validate_username_valid(self):
        """Test valid usernames."""
        valid, error = validate_username("testuser")
        assert valid
        assert error == ""

        valid, error = validate_username("test_user_123")
        assert valid

    def test_validate_username_too_short(self):
        """Test username too short."""
        valid, error = validate_username("ab")
        assert not valid
        assert "at least" in error

    def test_validate_username_too_long(self):
        """Test username too long."""
        valid, error = validate_username("a" * 25)
        assert not valid
        assert "at most" in error

    def test_validate_username_invalid_chars(self):
        """Test username with invalid characters."""
        valid, error = validate_username("test@user")
        assert not valid

        valid, error = validate_username("123test")
        assert not valid

    def test_validate_password_valid(self):
        """Test valid password."""
        valid, error = validate_password("password123")
        assert valid
        assert error == ""

    def test_validate_password_too_short(self):
        """Test password too short."""
        valid, error = validate_password("12345")
        assert not valid
        assert "at least" in error

    def test_validate_character_name_valid(self):
        """Test valid character names."""
        valid, error = validate_character_name("Jake")
        assert valid

        valid, error = validate_character_name("Bill O'Reilly")
        assert valid

    def test_validate_character_name_invalid(self):
        """Test invalid character names."""
        valid, error = validate_character_name("a")
        assert not valid

        valid, error = validate_character_name("123Jake")
        assert not valid


@pytest.mark.asyncio
class TestPlayerCreation:
    """Tests for player creation."""

    async def test_create_player_success(self, db_session):
        """Test successful player creation."""
        player, error = await create_player(db_session, "testuser", "password123")
        assert player is not None
        assert error == ""
        assert player.username == "testuser"

    async def test_create_player_duplicate(self, db_session):
        """Test duplicate username rejection."""
        await create_player(db_session, "testuser", "password123")
        player, error = await create_player(db_session, "testuser", "different123")
        assert player is None
        assert "already taken" in error

    async def test_authenticate_player_success(self, db_session):
        """Test successful authentication."""
        await create_player(db_session, "testuser", "password123")
        player, error = await authenticate_player(db_session, "testuser", "password123")
        assert player is not None
        assert error == ""

    async def test_authenticate_player_wrong_password(self, db_session):
        """Test authentication with wrong password."""
        await create_player(db_session, "testuser", "password123")
        player, error = await authenticate_player(db_session, "testuser", "wrongpassword")
        assert player is None
        assert "Invalid" in error


@pytest.mark.asyncio
class TestCharacterCreation:
    """Tests for character creation."""

    async def test_create_character_success(self, db_session):
        """Test successful character creation."""
        player, _ = await create_player(db_session, "testuser", "password123")
        character, error = await create_character(db_session, player, "Jake")
        assert character is not None
        assert error == ""
        assert character.name == "Jake"
        assert character.hunger == 100
        assert character.health == 100

    async def test_create_character_duplicate(self, db_session):
        """Test duplicate character rejection."""
        player, _ = await create_player(db_session, "testuser", "password123")
        await create_character(db_session, player, "Jake")
        character, error = await create_character(db_session, player, "Bill")
        assert character is None
        assert "already have" in error
