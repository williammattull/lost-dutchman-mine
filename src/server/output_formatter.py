"""Output formatting utilities for Lost Dutchman Mine MUD."""

import textwrap
from typing import Optional


# ANSI color codes for terminals that support them
class Colors:
    """ANSI color codes."""
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

    # Foreground
    BLACK = "\033[30m"
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"

    # Bright foreground
    BRIGHT_RED = "\033[91m"
    BRIGHT_GREEN = "\033[92m"
    BRIGHT_YELLOW = "\033[93m"
    BRIGHT_BLUE = "\033[94m"
    BRIGHT_MAGENTA = "\033[95m"
    BRIGHT_CYAN = "\033[96m"
    BRIGHT_WHITE = "\033[97m"


class OutputFormatter:
    """Formats output text for the MUD client."""

    def __init__(self, width: int = 80, use_colors: bool = True):
        self.width = width
        self.use_colors = use_colors

    def wrap(self, text: str, indent: str = "") -> str:
        """Wrap text to fit terminal width.

        Args:
            text: Text to wrap
            indent: Indentation for wrapped lines

        Returns:
            Wrapped text
        """
        return textwrap.fill(
            text,
            width=self.width,
            initial_indent=indent,
            subsequent_indent=indent,
        )

    def color(self, text: str, color: str) -> str:
        """Apply color to text.

        Args:
            text: Text to colorize
            color: Color code from Colors class

        Returns:
            Colored text (or plain text if colors disabled)
        """
        if not self.use_colors:
            return text
        return f"{color}{text}{Colors.RESET}"

    def bold(self, text: str) -> str:
        """Make text bold."""
        return self.color(text, Colors.BOLD)

    def room_title(self, name: str) -> str:
        """Format a room title."""
        return self.color(f"[ {name} ]", Colors.BRIGHT_CYAN + Colors.BOLD)

    def room_description(self, description: str) -> str:
        """Format a room description."""
        return self.wrap(description)

    def exits(self, exit_list: list[str]) -> str:
        """Format available exits."""
        if not exit_list:
            return self.color("Exits: none", Colors.DIM)
        exits_str = ", ".join(exit_list)
        return self.color(f"Exits: {exits_str}", Colors.GREEN)

    def error(self, message: str) -> str:
        """Format an error message."""
        return self.color(f"Error: {message}", Colors.RED)

    def success(self, message: str) -> str:
        """Format a success message."""
        return self.color(message, Colors.GREEN)

    def warning(self, message: str) -> str:
        """Format a warning message."""
        return self.color(message, Colors.YELLOW)

    def system(self, message: str) -> str:
        """Format a system message."""
        return self.color(f"[System] {message}", Colors.BRIGHT_MAGENTA)

    def combat(self, message: str) -> str:
        """Format a combat message."""
        return self.color(message, Colors.BRIGHT_RED)

    def speech(self, speaker: str, message: str) -> str:
        """Format speech from a character or NPC."""
        name = self.color(speaker, Colors.BRIGHT_YELLOW)
        return f'{name} says, "{message}"'

    def whisper(self, speaker: str, message: str) -> str:
        """Format a whispered message."""
        name = self.color(speaker, Colors.BRIGHT_MAGENTA)
        return f'{name} whispers, "{message}"'

    def item(self, name: str) -> str:
        """Format an item name."""
        return self.color(name, Colors.BRIGHT_CYAN)

    def money(self, amount: float) -> str:
        """Format a money amount."""
        return self.color(f"${amount:.2f}", Colors.BRIGHT_YELLOW)

    def stat_bar(
        self,
        label: str,
        current: int,
        maximum: int = 100,
        bar_width: int = 20,
    ) -> str:
        """Format a stat bar (health, hunger, etc.).

        Args:
            label: Stat name
            current: Current value
            maximum: Maximum value
            bar_width: Width of the bar in characters

        Returns:
            Formatted stat bar
        """
        percentage = current / maximum if maximum > 0 else 0
        filled = int(bar_width * percentage)
        empty = bar_width - filled

        # Color based on percentage
        if percentage > 0.6:
            bar_color = Colors.GREEN
        elif percentage > 0.3:
            bar_color = Colors.YELLOW
        else:
            bar_color = Colors.RED

        bar = self.color("█" * filled, bar_color) + self.color("░" * empty, Colors.DIM)
        value_str = f"{current}/{maximum}"

        return f"{label}: [{bar}] {value_str}"

    def status_line(
        self,
        hunger: int,
        thirst: int,
        health: int,
        fatigue: int,
        money: float,
    ) -> str:
        """Format the player status line.

        Args:
            hunger: Current hunger (100 = full)
            thirst: Current thirst (100 = hydrated)
            health: Current health
            fatigue: Current fatigue (0 = rested)
            money: Current money

        Returns:
            Formatted status line
        """
        # Simple compact status
        def stat_indicator(value: int, reverse: bool = False) -> str:
            if reverse:
                value = 100 - value
            if value > 60:
                return Colors.GREEN
            elif value > 30:
                return Colors.YELLOW
            else:
                return Colors.RED

        h_color = stat_indicator(hunger)
        t_color = stat_indicator(thirst)
        hp_color = stat_indicator(health)
        f_color = stat_indicator(fatigue, reverse=True)

        parts = [
            self.color(f"HP:{health}", hp_color),
            self.color(f"Hun:{hunger}", h_color),
            self.color(f"Thi:{thirst}", t_color),
            self.color(f"Fat:{fatigue}", f_color),
            self.color(f"${money:.2f}", Colors.YELLOW),
        ]

        return " | ".join(parts)

    def table(
        self,
        headers: list[str],
        rows: list[list[str]],
        column_widths: Optional[list[int]] = None,
    ) -> str:
        """Format a table.

        Args:
            headers: Column headers
            rows: Table rows
            column_widths: Optional fixed column widths

        Returns:
            Formatted table string
        """
        if column_widths is None:
            # Calculate column widths
            column_widths = []
            for i, header in enumerate(headers):
                max_width = len(header)
                for row in rows:
                    if i < len(row):
                        max_width = max(max_width, len(str(row[i])))
                column_widths.append(max_width)

        # Build header
        header_parts = []
        for header, width in zip(headers, column_widths):
            header_parts.append(header.ljust(width))
        header_line = "  ".join(header_parts)
        separator = "-" * len(header_line)

        lines = [
            self.bold(header_line),
            separator,
        ]

        # Build rows
        for row in rows:
            row_parts = []
            for i, (cell, width) in enumerate(zip(row, column_widths)):
                row_parts.append(str(cell).ljust(width))
            lines.append("  ".join(row_parts))

        return "\n".join(lines)


# Default formatter instance
formatter = OutputFormatter()
