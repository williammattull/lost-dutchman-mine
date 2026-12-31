"""Encrypted connections, with real sockets and throwaway certificates."""

import asyncio
import logging
import os
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

import pytest

import src.database.connection as database_module
from src.database.connection import Database
from src.database.models import ItemDefinition, Room
from src.server import game_loop, tls
from src.server.connection import ConnectionManager, ConnectionState
from src.server.limits import reset_sign_in_limits
from src.server.tls import TlsConfigError, TlsSettings, load_tls_settings

HOST = "127.0.0.1"


@pytest.fixture(scope="session")
def certificates(tmp_path_factory):
    """Two self-signed certificates: a folder holding a.crt, a.key, b.crt, b.key."""
    folder = tmp_path_factory.mktemp("certificates")
    for name in ("a", "b"):
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
             "-subj", f"/CN={name}.test", "-addext", "subjectAltName=DNS:localhost",
             "-keyout", folder / f"{name}.key", "-out", folder / f"{name}.crt"],
            check=True, capture_output=True,
        )
    return folder


@pytest.fixture
def live(certificates, tmp_path):
    """The certificate files a server uses. Returns a function that replaces them."""
    def install(cert="a", key=None):
        shutil.copy(certificates / f"{cert}.crt", tmp_path / "live.crt")
        shutil.copy(certificates / f"{key or cert}.key", tmp_path / "live.key")

    install()
    install.cert, install.key = str(tmp_path / "live.crt"), str(tmp_path / "live.key")
    return install


@pytest.fixture
async def game(live, tmp_path, monkeypatch):
    """A running game with both listeners, and a small town in a database."""
    database = Database(f"sqlite+aiosqlite:///{tmp_path}/world.db")
    await database.init()
    async with database.session() as session:
        session.add(Room(id=1, name="Town Square", description="Dusty.", room_type="town"))
        for item_id, name, category in (
            (10, "Canteen", "tool"), (21, "Hunting Knife", "weapon"), (30, "Beef Jerky", "food"),
        ):
            session.add(ItemDefinition(id=item_id, name=name, category=category))
    monkeypatch.setattr(database_module, "_database", database)
    monkeypatch.setattr(game_loop, "_connection_manager", ConnectionManager())
    reset_sign_in_limits()

    settings = TlsSettings(live.cert, live.key, port=0)
    servers = await game_loop.open_listeners(HOST, 0, settings)
    clients = []

    async def connect(server, **kwargs):
        client = Client(*await asyncio.open_connection(
            HOST, server.sockets[0].getsockname()[1], **kwargs))
        clients.append(client)
        return client

    class Game:
        manager = game_loop.get_connection_manager()
        tls = settings

        async def telnet(self):
            return await connect(servers[0])

        async def secure(self, trust="a", **kwargs):
            """Connect the way a careful client does: checking the certificate."""
            context = ssl.create_default_context(cafile=live.cert if trust == "a" else trust)
            return await connect(
                servers[1], ssl=context, server_hostname="localhost", **kwargs)

        async def telnet_to_tls_port(self):
            return await connect(servers[1])

    yield Game()

    for client in clients:
        client.writer.transport.abort()
    for server in servers:
        server.close()
    for _ in range(100):
        if not game_loop.get_connection_manager()._connections:
            break
        await asyncio.sleep(0.02)
    await database.close()
    reset_sign_in_limits()


class Client:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer

    async def until(self, text):
        """Read until this text arrives, and return everything before it too."""
        data = await asyncio.wait_for(self.reader.readuntil(text.encode()), timeout=10)
        return data.decode(errors="ignore")

    async def type(self, line, until):
        self.writer.write(line.encode() + b"\r\n")
        return await self.until(until)

    async def register(self, username, name):
        await self.until("(or 'new'): ")
        await self.type("new", "Username: ")
        await self.type(username, "characters): ")
        await self.type("secret1", "Confirm password: ")
        await self.type("secret1", "Character name: ")
        return await self.type(name, "\n> ")

    @property
    def certificate(self):
        """Who the server says it is: "a.test" or "b.test"."""
        return self.writer.get_extra_info("peercert")["subject"][0][0][1]


async def test_register_and_play_over_tls(game):
    player = await game.secure()

    assert "Welcome to Goldfield, Alice!" in await player.register("alice", "Alice")
    assert "Town Square" in await player.type("look", "\n> ")
    assert player.writer.get_extra_info("ssl_object").version() in ("TLSv1.2", "TLSv1.3")


async def test_telnet_and_tls_players_share_the_world(game):
    secure, plain = await game.secure(), await game.telnet()
    await secure.register("alice", "Alice")
    await plain.register("bob", "Bob")

    await game.manager.broadcast("The bank bell rings.")

    await secure.until("The bank bell rings.")
    await plain.until("The bank bell rings.")


async def test_renewed_certificate_is_used_without_disconnecting_anyone(
    game, live, certificates, monkeypatch
):
    player = await game.secure()
    await player.register("alice", "Alice")
    monkeypatch.setattr(tls, "CHECK_SECONDS", 0.02)
    watcher = asyncio.create_task(game.tls.watch())

    live("b")
    await asyncio.sleep(0.3)
    watcher.cancel()

    newcomer = await game.secure(trust=certificates / "b.crt")
    assert (player.certificate, newcomer.certificate) == ("a.test", "b.test")
    assert "Town Square" in await player.type("look", "\n> ")


async def test_broken_renewal_keeps_the_old_certificate_and_is_retried(
    game, live, certificates, caplog
):
    breakages = (
        lambda: live("b", key="a"),  # Halfway through a renewal
        lambda: Path(live.cert).write_text("not a certificate"),
        lambda: os.remove(live.cert),
    )
    for break_it in breakages:
        caplog.clear()
        break_it()
        assert not game.tls.reload_if_changed()
        assert "keeping the old one" in caplog.text
        client = await game.secure(trust=certificates / "a.crt")
        assert client.certificate == "a.test"

    live("b")
    assert game.tls.reload_if_changed()
    assert not game.tls.reload_if_changed()
    assert (await game.secure(trust=certificates / "b.crt")).certificate == "b.test"


async def test_telnet_client_on_the_tls_port_gets_nowhere(game, caplog):
    with caplog.at_level(logging.INFO):
        client = await game.telnet_to_tls_port()
        client.writer.write(b"new\r\n")
        received = await asyncio.wait_for(client.reader.read(), timeout=5)

    assert b"Username" not in received and b"prospector" not in received
    assert not game.manager._connections
    # Port scanners do this all day, so it mustn't fill the log
    assert "Traceback" not in caplog.text
    assert not caplog.records


async def test_stalled_tls_client_is_dropped_without_delaying_others(game):
    stalled = await game.secure(limit=16)
    await asyncio.sleep(0.1)
    (conn,) = game.manager._connections.values()
    conn.state = ConnectionState.PLAYING
    healthy = await game.secure()
    await healthy.register("alice", "Alice")

    async def flood():
        while conn.state == ConnectionState.PLAYING:
            await conn.send("x" * 10_000)
            await asyncio.sleep(0)

    flooding = asyncio.create_task(flood())
    assert "Town Square" in await healthy.type("look", "\n> ")
    await asyncio.wait_for(flooding, timeout=10)

    assert conn.writer.transport.is_closing()
    assert "Town Square" in await healthy.type("look", "\n> ")
    del stalled


def test_tls_is_off_unless_asked_for(monkeypatch):
    monkeypatch.setenv("TLS_CERT_FILE", "")
    monkeypatch.delenv("TLS_KEY_FILE", raising=False)
    assert load_tls_settings() is None


@pytest.mark.parametrize("port", ["abc", "0", "70000"])
def test_bad_tls_port_is_refused(live, monkeypatch, port):
    monkeypatch.setenv("TLS_CERT_FILE", live.cert)
    monkeypatch.setenv("TLS_KEY_FILE", live.key)
    monkeypatch.setenv("TLS_PORT", port)
    with pytest.raises(TlsConfigError, match="TLS_PORT"):
        load_tls_settings()


def test_key_with_a_password_fails_instead_of_asking(live):
    subprocess.run(
        ["openssl", "rsa", "-aes256", "-passout", "pass:secret", "-in", live.key,
         "-out", live.key + ".locked"], check=True, capture_output=True,
    )
    with pytest.raises(TlsConfigError):
        TlsSettings(live.cert, live.key + ".locked")


@pytest.mark.parametrize("cert, key, message", [
    ("live", "", "TLS_KEY_FILE is not set"),
    ("", "live", "TLS_CERT_FILE is not set"),
    ("live", "/no/such/file", "Can't use the TLS certificate"),
    ("/etc/hostname", "live", "Can't use the TLS certificate"),
])
def test_server_refuses_to_start_with_bad_tls_files(live, cert, key, message):
    result = subprocess.run(
        [sys.executable, "-m", "src.server.main"],
        env={**os.environ,
             "TLS_CERT_FILE": live.cert if cert == "live" else cert,
             "TLS_KEY_FILE": live.key if key == "live" else key,
             # Nothing listens here, so getting this far would fail differently
             "DATABASE_URL": "postgresql://nobody@127.0.0.1:1/none", "SERVER_PORT": "0"},
        cwd=Path(__file__).parent.parent, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 1
    assert message in result.stdout
    assert "Traceback" not in result.stdout + result.stderr
