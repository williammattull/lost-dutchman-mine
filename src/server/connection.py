"""Client connection handling for Lost Dutchman Mine MUD."""

import asyncio
import logging
from typing import Optional, Callable, Awaitable
from enum import Enum, auto

logger = logging.getLogger(__name__)

# Telnet protocol constants
IAC = bytes([255])   # Interpret As Command
WILL = bytes([251])  # Will option
WONT = bytes([252])  # Won't option
DO = bytes([253])    # Do option
DONT = bytes([254])  # Don't option
ECHO = bytes([1])    # Echo option

# A client that has stopped reading is dropped once this much output is waiting
# for it, or if it hasn't caught up this long after its last command.
MAX_PENDING_OUTPUT = 256 * 1024
FLUSH_TIMEOUT = 30.0
CLOSE_TIMEOUT = 5.0


class ConnectionState(Enum):
    """States for client connection."""
    CONNECTED = auto()
    LOGIN_USERNAME = auto()
    LOGIN_PASSWORD = auto()
    CREATE_USERNAME = auto()
    CREATE_PASSWORD = auto()
    CREATE_PASSWORD_CONFIRM = auto()
    CREATE_CHARACTER_NAME = auto()
    PLAYING = auto()
    DISCONNECTED = auto()


class ClientConnection:
    """Represents a single client connection."""

    def __init__(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        connection_id: int,
    ):
        self.reader = reader
        self.writer = writer
        self.connection_id = connection_id
        self.state = ConnectionState.CONNECTED
        self.player_id: Optional[int] = None
        self.character_id: Optional[int] = None
        self.username: Optional[str] = None
        self._pending_input: Optional[str] = None  # For multi-step processes
        # A line typed while a command was waiting (e.g. camping); the main
        # loop runs it next instead of reading a new line.
        self.queued_line: Optional[str] = None

        # Get client address
        peername = writer.get_extra_info("peername")
        self.address = f"{peername[0]}:{peername[1]}" if peername else "unknown"
        self.ip = peername[0] if peername else "unknown"

    async def send(self, message: str, newline: bool = True) -> None:
        """Queue a message for the client without waiting for it to be read.

        Never blocks, so one stalled client can't hold up another player's
        command, a broadcast or the game tick.

        Args:
            message: Text to send
            newline: Whether to append newline
        """
        try:
            if newline:
                message = message + "\r\n"
            self.writer.write(message.encode("utf-8"))
            if self.writer.transport.get_write_buffer_size() > MAX_PENDING_OUTPUT:
                self._drop("too much unread output")
        except Exception as e:
            logger.error(f"Error sending to {self.address}: {e}")
            self.state = ConnectionState.DISCONNECTED

    async def send_prompt(self, prompt: str = "> ") -> None:
        """Send a command prompt, then wait for the client to catch up.

        This is the only wait on the client's reading speed. It must not be
        called while holding a database session.
        """
        await self.send(prompt, newline=False)
        try:
            await asyncio.wait_for(self.writer.drain(), timeout=FLUSH_TIMEOUT)
        except asyncio.TimeoutError:
            self._drop("stopped reading")
        except Exception as e:
            logger.debug(f"Error flushing to {self.address}: {e}")
            self.state = ConnectionState.DISCONNECTED

    def _drop(self, reason: str) -> None:
        """Disconnect at once, discarding any unread output."""
        logger.warning(f"Dropping {self.address}: {reason}")
        self.state = ConnectionState.DISCONNECTED
        self.writer.transport.abort()

    async def _set_echo(self, enabled: bool) -> None:
        """Enable or disable server-side echo (for password hiding).

        When we send WILL ECHO, we're telling the client that WE will handle
        echoing, so the client should stop local echo. This hides passwords.

        When we send WONT ECHO, we're telling the client we won't echo,
        so the client should resume local echo.

        Args:
            enabled: True to enable local echo (normal), False to disable (password mode)
        """
        try:
            if enabled:
                # Tell client we WON'T echo (so client should echo locally)
                self.writer.write(IAC + WONT + ECHO)
            else:
                # Tell client we WILL echo (so client should NOT echo locally)
                self.writer.write(IAC + WILL + ECHO)
            await self.writer.drain()
        except Exception as e:
            logger.debug(f"Error setting echo mode: {e}")

    async def readline_password(self) -> Optional[str]:
        """Read a password with asterisk masking.

        Returns:
            Password string or None if connection closed
        """
        # Disable client echo
        await self._set_echo(False)

        try:
            password = ""
            while True:
                # Read one byte at a time
                try:
                    data = await asyncio.wait_for(
                        self.reader.read(1),
                        timeout=300.0
                    )
                except asyncio.TimeoutError:
                    await self.send("\r\nConnection timed out.")
                    return None

                if not data:
                    return None

                byte = data[0]

                # Handle telnet IAC sequences
                if byte == 255:
                    # Read the command and option bytes
                    try:
                        cmd = await self.reader.read(1)
                        opt = await self.reader.read(1)
                    except Exception:
                        pass
                    continue

                # Enter/Return key (CR or LF)
                if byte in (13, 10):
                    # Consume any following LF after CR
                    if byte == 13:
                        # Peek for LF
                        try:
                            next_byte = await asyncio.wait_for(
                                self.reader.read(1),
                                timeout=0.1
                            )
                            if next_byte and next_byte[0] != 10:
                                # Not LF, this shouldn't happen but handle it
                                pass
                        except asyncio.TimeoutError:
                            pass
                    await self.send("")  # New line
                    break

                # Backspace (BS or DEL)
                if byte in (8, 127):
                    if password:
                        password = password[:-1]
                        # Erase the asterisk: backspace, space, backspace
                        self.writer.write(b'\b \b')
                        await self.writer.drain()
                    continue

                # Printable character
                if 32 <= byte < 127:
                    password += chr(byte)
                    # Echo asterisk
                    self.writer.write(b'*')
                    await self.writer.drain()

            return password

        finally:
            # Re-enable client echo
            await self._set_echo(True)

    async def readline(self) -> Optional[str]:
        """Read a line of input from the client.

        Returns:
            Input string or None if connection closed
        """
        try:
            data = await asyncio.wait_for(
                self.reader.readline(),
                timeout=300.0  # 5 minute timeout
            )
            if not data:
                return None

            # Decode and clean input
            line = data.decode("utf-8", errors="ignore").strip()

            # Handle telnet control sequences (strip them)
            # IAC (255) followed by command bytes
            cleaned = ""
            i = 0
            while i < len(line):
                if ord(line[i]) == 255 and i + 2 < len(line):
                    i += 3  # Skip IAC + command + option
                elif ord(line[i]) >= 32 or line[i] in "\t":
                    cleaned += line[i]
                    i += 1
                else:
                    i += 1
            return cleaned.strip()

        except asyncio.TimeoutError:
            await self.send("Connection timed out due to inactivity.")
            return None
        except Exception as e:
            logger.error(f"Error reading from {self.address}: {e}")
            return None

    async def wait_for_interrupt(self, seconds: float) -> bool:
        """Wait up to ``seconds`` for the player to type something.

        Returns True if the player typed a line or disconnected (the line is
        kept in ``queued_line`` so the main loop still runs it), or False if
        the time elapsed quietly.
        """
        try:
            line = await asyncio.wait_for(self.readline(), timeout=seconds)
        except asyncio.TimeoutError:
            return False
        self.queued_line = line
        return True

    async def close(self) -> None:
        """Close the connection."""
        self.state = ConnectionState.DISCONNECTED
        try:
            self.writer.close()
            await asyncio.wait_for(self.writer.wait_closed(), timeout=CLOSE_TIMEOUT)
        except asyncio.TimeoutError:
            self.writer.transport.abort()
        except Exception as e:
            logger.debug(f"Error closing connection {self.address}: {e}")

    def __repr__(self) -> str:
        return f"<ClientConnection {self.connection_id} from {self.address}>"


class ConnectionManager:
    """Manages all client connections."""

    def __init__(self):
        self._connections: dict[int, ClientConnection] = {}
        self._next_id = 1
        self._lock = asyncio.Lock()

    async def add(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> ClientConnection:
        """Add a new connection.

        Args:
            reader: Stream reader
            writer: Stream writer

        Returns:
            New ClientConnection instance
        """
        async with self._lock:
            conn_id = self._next_id
            self._next_id += 1

        conn = ClientConnection(reader, writer, conn_id)
        self._connections[conn_id] = conn
        logger.info(f"New connection: {conn}")
        return conn

    async def remove(self, connection: ClientConnection) -> None:
        """Remove a connection.

        Args:
            connection: Connection to remove
        """
        if connection.connection_id in self._connections:
            del self._connections[connection.connection_id]
            await connection.close()
            logger.info(f"Connection removed: {connection}")

    async def disconnect_others(self, connection: ClientConnection) -> None:
        """Disconnect every other connection playing the same character."""
        others = [
            conn for conn in self._connections.values()
            if conn is not connection and conn.character_id == connection.character_id
        ]
        for conn in others:
            await conn.send("\nYou have logged in from somewhere else. Goodbye!")
            await self.remove(conn)

    def get_by_player_id(self, player_id: int) -> Optional[ClientConnection]:
        """Get connection by player ID.

        Args:
            player_id: Player database ID

        Returns:
            ClientConnection or None
        """
        for conn in self._connections.values():
            if conn.player_id == player_id:
                return conn
        return None

    def get_by_character_id(self, character_id: int) -> Optional[ClientConnection]:
        """Get connection by character ID.

        Args:
            character_id: Character database ID

        Returns:
            ClientConnection or None
        """
        for conn in self._connections.values():
            if conn.character_id == character_id:
                return conn
        return None

    def get_playing_connections(self) -> list[ClientConnection]:
        """Get all connections in PLAYING state.

        Returns:
            List of active playing connections
        """
        return [
            conn for conn in self._connections.values()
            if conn.state == ConnectionState.PLAYING
        ]

    async def broadcast(
        self,
        message: str,
        exclude: Optional[ClientConnection] = None,
    ) -> None:
        """Broadcast a message to all playing connections.

        Args:
            message: Message to send
            exclude: Connection to exclude from broadcast
        """
        for conn in self.get_playing_connections():
            if conn != exclude:
                await conn.send(message)

    @property
    def count(self) -> int:
        """Get number of active connections."""
        return len(self._connections)

    @property
    def playing_count(self) -> int:
        """Get number of players in game."""
        return len(self.get_playing_connections())
