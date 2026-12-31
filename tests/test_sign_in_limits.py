"""Limits on guessing passwords and making accounts."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from src.server import login_handler
from src.server.auth import create_player
from src.server.connection import ConnectionManager, ConnectionState
from src.server.limits import (
    ACCOUNT_WINDOW_SECONDS, FAILURE_WINDOW_SECONDS, AddressLimit, describe_wait,
    reset_sign_in_limits,
)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    clock = Clock()
    reset_sign_in_limits(clock)
    yield clock
    reset_sign_in_limits()


@pytest.fixture
async def accounts(db_session, clock, monkeypatch):
    """A database with one account: alice, password secret1."""
    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session
            await db_session.commit()

    monkeypatch.setattr(login_handler, "get_database", FakeDatabase)
    monkeypatch.setattr("src.server.game_loop._connection_manager", ConnectionManager())
    # The real hashing is slow on purpose
    monkeypatch.setattr("src.server.auth.hash_password", lambda password: password)
    monkeypatch.setattr("src.server.auth.verify_password", lambda typed, stored: typed == stored)
    await create_player(db_session, "alice", "secret1")
    await db_session.commit()


class Typist:
    """A connection that types each answer in turn, then hangs up."""

    def __init__(self, *answers, ip="198.51.100.1"):
        self.answers = list(answers)
        self.ip = ip
        self.address = f"{ip}:5000"
        self.sent = []
        self.state = ConnectionState.CONNECTED
        self.player_id = self.character_id = self.username = None

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def readline(self):
        return self.answers.pop(0) if self.answers else None

    send_prompt = send
    readline_password = readline

    async def run(self):
        self.signed_in = await login_handler.handle_login_flow(self)
        return self

    @property
    def text(self):
        return "\n".join(self.sent)


async def fail(times, **kwargs):
    return await Typist(*["alice", "wrong"] * times, **kwargs).run()


async def sign_up(username, **kwargs):
    # Hangs up at the character's name, which still leaves an account
    return await Typist("new", username, "secret1", "secret1", **kwargs).run()


async def test_fifth_failure_on_a_connection_ends_it(accounts):
    four = await Typist(*["alice", "wrong"] * 4, "alice", "secret1", "Alice").run()
    assert four.signed_in

    five = await Typist(*["alice", "wrong"] * 5, "alice", "secret1").run()
    assert not five.signed_in
    assert five.answers == ["alice", "secret1"]  # Never read
    assert "too many failed sign-ins on one connection" in five.text


async def test_twentieth_failure_from_an_address_blocks_it_for_a_while(accounts, clock):
    for _ in range(4):
        last = await fail(5)
    assert "try again in 15 minutes" in last.text

    # Even the right password has to wait, and the password isn't asked for
    clock.now += 60
    blocked = await Typist("alice", "secret1").run()
    assert not blocked.signed_in
    assert "Too many failed sign-ins from your address." in blocked.text
    assert "try again in 14 minutes" in blocked.text
    assert "Password: " not in blocked.text

    # Nobody else is affected, including on the same account
    assert (await Typist("alice", "secret1", "Alice", ip="198.51.100.2").run()).signed_in

    clock.now += FAILURE_WINDOW_SECONDS - 61
    assert not (await Typist("alice", "secret1").run()).signed_in
    clock.now += 1
    assert (await Typist("alice", "secret1").run()).signed_in


async def test_successful_sign_ins_never_count(accounts):
    await Typist("alice", "secret1", "Alice").run()
    for _ in range(30):
        assert (await Typist("alice", "secret1").run()).signed_in


async def test_sixth_account_in_an_hour_is_refused(accounts, clock):
    for number in range(5):
        assert "Account created!" in (await sign_up(f"miner{number}")).text

    sixth = await sign_up("miner5")
    assert "Too many new accounts from your address." in sixth.text
    assert "try again in 60 minutes" in sixth.text
    assert "Account created!" not in sixth.text

    # Existing accounts and other addresses still work
    assert (await Typist("alice", "secret1", "Alice").run()).signed_in
    assert "Account created!" in (await sign_up("other", ip="198.51.100.2")).text

    clock.now += ACCOUNT_WINDOW_SECONDS
    assert "Account created!" in (await sign_up("miner5")).text


async def test_failed_sign_ups_do_not_count(accounts):
    for _ in range(10):
        assert "already taken" in (await sign_up("alice")).text
    assert "Account created!" in (await sign_up("bob")).text


async def test_simultaneous_guesses_cannot_slip_past(accounts, monkeypatch):
    tried = 0

    async def slow_check(session, username, password):
        nonlocal tried
        tried += 1
        await asyncio.sleep(0.01)
        return None, "Invalid username or password."

    monkeypatch.setattr(login_handler, "authenticate_player", slow_check)
    await asyncio.gather(*(fail(1) for _ in range(50)))
    assert tried == 20


async def test_a_database_error_is_not_a_failed_sign_in(accounts, monkeypatch):
    async def broken(session, username, password):
        raise RuntimeError("database is down")

    with monkeypatch.context() as patch:
        patch.setattr(login_handler, "authenticate_player", broken)
        for _ in range(25):
            with pytest.raises(RuntimeError):
                await fail(1)
    assert (await Typist("alice", "secret1", "Alice").run()).signed_in


def test_old_addresses_are_forgotten():
    clock = Clock()
    limit = AddressLimit(5, 60, clock)
    for number in range(100):
        limit.take(f"10.0.0.{number}")
    clock.now += 61
    limit.take("10.0.1.1")
    assert list(limit._events) == ["10.0.1.1"]


def test_wait_is_never_understated():
    assert describe_wait(1) == "1 minute"
    assert describe_wait(61) == "2 minutes"
