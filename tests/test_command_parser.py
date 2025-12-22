"""Tests for command parser."""

import pytest
from src.server.command_parser import CommandParser, ParsedCommand


class TestCommandParser:
    """Tests for CommandParser class."""

    def setup_method(self):
        """Set up test fixtures."""
        self.parser = CommandParser()

    def test_parse_simple_command(self):
        """Test parsing a simple single-word command."""
        result = self.parser.parse("look")
        assert result is not None
        assert result.verb == "look"
        assert result.args == []
        assert result.noun is None

    def test_parse_command_with_noun(self):
        """Test parsing a command with one argument."""
        result = self.parser.parse("get pan")
        assert result is not None
        assert result.verb == "take"  # 'get' is aliased to 'take'
        assert result.args == ["pan"]
        assert result.noun == "pan"

    def test_parse_command_with_multiple_args(self):
        """Test parsing a command with multiple arguments."""
        result = self.parser.parse("say hello there friend")
        assert result is not None
        assert result.verb == "say"
        assert result.args == ["hello", "there", "friend"]
        assert result.raw_args == "hello there friend"

    def test_parse_alias(self):
        """Test that aliases are resolved."""
        result = self.parser.parse("n")
        assert result is not None
        assert result.verb == "north"

        result = self.parser.parse("i")
        assert result is not None
        assert result.verb == "inventory"

    def test_parse_empty_input(self):
        """Test that empty input returns None."""
        assert self.parser.parse("") is None
        assert self.parser.parse("   ") is None

    def test_parse_say_shortcut(self):
        """Test the say shortcut with quote."""
        result = self.parser.parse("'hello there")
        assert result is not None
        assert result.verb == "say"
        assert result.raw_args == "hello there"

    def test_is_direction(self):
        """Test direction detection."""
        assert self.parser.is_direction("north")
        assert self.parser.is_direction("n")
        assert self.parser.is_direction("east")
        assert not self.parser.is_direction("look")
        assert not self.parser.is_direction("get")

    def test_normalize_direction(self):
        """Test direction normalization."""
        assert self.parser.normalize_direction("n") == "north"
        assert self.parser.normalize_direction("north") == "north"
        assert self.parser.normalize_direction("enter") == "enter"
        assert self.parser.normalize_direction("look") is None

    def test_case_insensitive(self):
        """Test that parsing is case insensitive."""
        result = self.parser.parse("LOOK")
        assert result.verb == "look"

        result = self.parser.parse("North")
        assert result.verb == "north"
