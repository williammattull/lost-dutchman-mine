"""One player's connection must never hold up the others."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from src.server import connection as connection_module
from src.server import login_handler
from src.server.connection import ConnectionManager, ConnectionState


@pytest.fixture
async def connect():
    """Open real socket pairs: returns (server-side connection, client writer)."""
    accepted = asyncio.Queue()
    manager = ConnectionManager()

    async def on_connect(reader, writer):
        conn = await manager.add(reader, writer)
        conn.state = ConnectionState.PLAYING
        await accepted.put(conn)

    server = await asyncio.start_server(on_connect, "127.0.0.1", 0)
    clients = []

    async def _connect():
        # A tiny limit makes the client stop reading from its socket early
        reader, writer = await asyncio.open_connection(
            *server.sockets[0].getsockname(), limit=16
        )
        clients.append(writer)
        return await accepted.get(), reader

    yield manager, _connect

    for writer in clients:
        writer.transport.abort()
    server.close()


async def stall(conn):
    """Send until the client's unread output backs up into the server."""
    while conn.writer.transport.get_write_buffer_size() < 100_000:
        await conn.send("x" * 10_000)
        await asyncio.sleep(0)


async def test_broadcast_is_not_held_up_by_a_stalled_client(connect):
    manager, open_client = connect
    stalled, _ = await open_client()
    _, healthy_reader = await open_client()
    await stall(stalled)

    await asyncio.wait_for(manager.broadcast("hello"), timeout=1)

    assert await asyncio.wait_for(healthy_reader.readexactly(5), timeout=1) == b"hello"


async def test_client_with_too_much_unread_output_is_dropped(connect):
    _, open_client = connect
    stalled, _ = await open_client()

    async def flood():
        while stalled.state == ConnectionState.PLAYING:
            await stalled.send("x" * 10_000)
            await asyncio.sleep(0)

    await asyncio.wait_for(flood(), timeout=5)

    assert stalled.writer.transport.is_closing()


async def test_prompt_gives_up_on_a_stalled_client(connect, monkeypatch):
    monkeypatch.setattr(connection_module, "FLUSH_TIMEOUT", 0.05)
    _, open_client = connect
    stalled, _ = await open_client()
    await stall(stalled)

    await asyncio.wait_for(stalled.send_prompt(), timeout=1)

    assert stalled.state == ConnectionState.DISCONNECTED


async def test_signup_holds_no_database_session_while_waiting(db_session, monkeypatch):
    open_sessions = 0

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            nonlocal open_sessions
            open_sessions += 1
            try:
                yield db_session
                await db_session.commit()
            finally:
                open_sessions -= 1

    class ScriptedConnection:
        """Types each answer in turn, checking no session is open meanwhile."""

        def __init__(self, *answers):
            self.answers = list(answers)
            self.sent = []
            self.state = ConnectionState.CONNECTED
            self.ip = "127.0.0.1"
            self.player_id = self.character_id = self.username = None

        async def send(self, message, newline=True):
            self.sent.append(message)

        async def readline(self):
            assert open_sessions == 0
            return self.answers.pop(0) if self.answers else None

        send_prompt = send
        readline_password = readline

    monkeypatch.setattr(login_handler, "get_database", FakeDatabase)
    monkeypatch.setattr("src.server.game_loop._connection_manager", ConnectionManager())

    # Hangs up at the name prompt: the account is kept, without a character
    conn = ScriptedConnection("new", "alice", "secret1", "secret1")
    assert not await login_handler.handle_login_flow(conn)

    # Logging in resumes character creation; a bad name changes nothing
    conn = ScriptedConnection("alice", "secret1", "4lice", "alice", "secret1", "Alice")
    assert await login_handler.handle_login_flow(conn)
    assert conn.state == ConnectionState.PLAYING
    assert conn.character_id

    # And an ordinary login still works
    conn = ScriptedConnection("alice", "secret1")
    assert await login_handler.handle_login_flow(conn)
    assert any("Welcome back, Alice" in line for line in conn.sent)
