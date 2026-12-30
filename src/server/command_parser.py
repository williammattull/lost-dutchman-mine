"""Command parser for Lost Dutchman Mine MUD."""

import re
import logging
from typing import Optional, Callable, Awaitable, Any
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ParsedCommand:
    """Represents a parsed command."""
    verb: str
    args: list[str]
    raw_args: str
    original: str

    @property
    def noun(self) -> Optional[str]:
        """Get the first argument (noun) if present."""
        return self.args[0] if self.args else None

    @property
    def target(self) -> Optional[str]:
        """Alias for noun."""
        return self.noun

    def get_arg(self, index: int, default: Optional[str] = None) -> Optional[str]:
        """Get argument by index.

        Args:
            index: Argument index (0-based)
            default: Default value if not found

        Returns:
            Argument value or default
        """
        if index < len(self.args):
            return self.args[index]
        return default


# Command aliases - maps shortcuts to full command names
COMMAND_ALIASES: dict[str, str] = {
    # Movement
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "u": "up",
    "d": "down",
    "l": "look",
    "ex": "examine",

    # Inventory
    "i": "inventory",
    "inv": "inventory",
    "eq": "equipment",
    "get": "take",

    # Communication
    "'": "say",
    '"': "say",

    # Combat
    "k": "kill",

    # System
    "q": "quit",
    "?": "help",
    "h": "help",

    # Status
    "st": "status",
    "stat": "status",
    "stats": "status",
    "sc": "score",

    # Jobs
    "ask": "talk",
    "job": "jobs",
    "quest": "jobs",
    "quests": "jobs",
}


# Direction aliases
DIRECTION_ALIASES: dict[str, str] = {
    "north": "north",
    "south": "south",
    "east": "east",
    "west": "west",
    "up": "up",
    "down": "down",
    "n": "north",
    "s": "south",
    "e": "east",
    "w": "west",
    "u": "up",
    "d": "down",
    "ne": "northeast",
    "nw": "northwest",
    "se": "southeast",
    "sw": "southwest",
    "northeast": "northeast",
    "northwest": "northwest",
    "southeast": "southeast",
    "southwest": "southwest",
    "in": "enter",
    "out": "exit",
    "enter": "enter",
    "exit": "exit",
    "leave": "exit",
}


class CommandParser:
    """Parses player input into structured commands."""

    def __init__(self):
        self._aliases = COMMAND_ALIASES.copy()

    def parse(self, input_str: str) -> Optional[ParsedCommand]:
        """Parse a command string.

        Args:
            input_str: Raw input from player

        Returns:
            ParsedCommand or None if input is empty
        """
        # Clean input
        input_str = input_str.strip()
        if not input_str:
            return None

        original = input_str

        # Handle special say shortcut: 'message or "message
        if input_str.startswith("'") or input_str.startswith('"'):
            return ParsedCommand(
                verb="say",
                args=[input_str[1:].strip()],
                raw_args=input_str[1:].strip(),
                original=original,
            )

        # Split into words
        parts = input_str.split()
        if not parts:
            return None

        verb = parts[0].lower()
        args = parts[1:] if len(parts) > 1 else []
        raw_args = " ".join(args)

        # Apply aliases
        verb = self._aliases.get(verb, verb)

        return ParsedCommand(
            verb=verb,
            args=args,
            raw_args=raw_args,
            original=original,
        )

    def is_direction(self, word: str) -> bool:
        """Check if a word is a direction.

        Args:
            word: Word to check

        Returns:
            True if word is a valid direction
        """
        return word.lower() in DIRECTION_ALIASES

    def normalize_direction(self, word: str) -> Optional[str]:
        """Normalize a direction word.

        Args:
            word: Direction word or alias

        Returns:
            Normalized direction or None
        """
        return DIRECTION_ALIASES.get(word.lower())

    def add_alias(self, alias: str, command: str) -> None:
        """Add a command alias.

        Args:
            alias: Short form
            command: Full command name
        """
        self._aliases[alias.lower()] = command.lower()


# Command handler type
CommandHandler = Callable[["ClientConnection", ParsedCommand], Awaitable[None]]


class CommandRegistry:
    """Registry for command handlers."""

    def __init__(self):
        self._handlers: dict[str, CommandHandler] = {}
        self._parser = CommandParser()

    def register(self, command: str, handler: CommandHandler) -> None:
        """Register a command handler.

        Args:
            command: Command verb
            handler: Async handler function
        """
        self._handlers[command.lower()] = handler
        logger.debug(f"Registered command: {command}")

    def command(self, name: str) -> Callable[[CommandHandler], CommandHandler]:
        """Decorator to register a command handler.

        Args:
            name: Command name

        Returns:
            Decorator function
        """
        def decorator(handler: CommandHandler) -> CommandHandler:
            self.register(name, handler)
            return handler
        return decorator

    def get_handler(self, verb: str) -> Optional[CommandHandler]:
        """Get handler for a command verb.

        Args:
            verb: Command verb

        Returns:
            Handler function or None
        """
        return self._handlers.get(verb.lower())

    async def execute(
        self,
        connection: Any,  # ClientConnection, avoiding circular import
        input_str: str,
    ) -> bool:
        """Parse and execute a command.

        Args:
            connection: Client connection
            input_str: Raw input string

        Returns:
            True if command was handled, False otherwise
        """
        parsed = self._parser.parse(input_str)
        if parsed is None:
            return False

        handler = self.get_handler(parsed.verb)
        if handler is None:
            # Check if it's a direction command
            direction = self._parser.normalize_direction(parsed.verb)
            if direction:
                # Try to handle as movement
                move_handler = self.get_handler("go")
                if move_handler:
                    parsed.args = [direction]
                    parsed.raw_args = direction
                    await move_handler(connection, parsed)
                    return True
            return False

        try:
            await handler(connection, parsed)
            return True
        except Exception as e:
            logger.exception(f"Error executing command {parsed.verb}: {e}")
            await connection.send("Something went wrong. Please try again.")
            return True

    @property
    def commands(self) -> list[str]:
        """Get list of registered commands."""
        return list(self._handlers.keys())

    @property
    def parser(self) -> CommandParser:
        """Get the command parser."""
        return self._parser


# Global command registry
registry = CommandRegistry()
