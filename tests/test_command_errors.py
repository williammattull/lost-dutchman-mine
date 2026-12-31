"""An error in one command must not disconnect the player."""

import pytest

from src.server.command_parser import CommandRegistry


class Listener:
    def __init__(self):
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)


@pytest.mark.parametrize("line", ["go north", "north", "n"])
async def test_failed_command_is_reported(line):
    registry = CommandRegistry()

    @registry.command("go")
    async def broken(conn, cmd):
        raise RuntimeError("database is down")

    player = Listener()
    assert await registry.execute(player, line)
    assert player.sent == ["Something went wrong. Please try again."]
