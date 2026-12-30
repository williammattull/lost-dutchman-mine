"""Limits on signing in and signing up, counted per network address.

Accounts are never locked by username: that would let anyone lock out another
player. Counts are kept in memory and start again with the server.
"""

import math
import time
from collections import deque
from typing import Callable, Deque, Dict, Optional

MAX_FAILURES_PER_CONNECTION = 5

FAILURES_PER_ADDRESS = 20
FAILURE_WINDOW_SECONDS = 15 * 60

ACCOUNTS_PER_ADDRESS = 5
ACCOUNT_WINDOW_SECONDS = 60 * 60


class AddressLimit:
    """Allows so many events per address within a sliding window of time."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._events: Dict[str, Deque[float]] = {}
        self._next_sweep = 0.0

    def seconds_left(self, address: str) -> float:
        """How long until this address may try again. 0 if it may now."""
        events = self._current(address)
        if len(events) < self.limit:
            return 0.0
        return events[-self.limit] + self.window - self._clock()

    def take(self, address: str) -> Optional[float]:
        """Count an event now. Returns a receipt for ``give_back``, or None if refused.

        Counting before the outcome is known stops many attempts at the same
        moment from slipping past the limit together.
        """
        self._sweep()
        if self.seconds_left(address) > 0:
            return None
        now = self._clock()
        self._events.setdefault(address, deque()).append(now)
        return now

    def give_back(self, address: str, receipt: float) -> None:
        """Forget an event that turned out not to count."""
        events = self._events.get(address)
        if events and receipt in events:
            events.remove(receipt)
            if not events:
                del self._events[address]

    def _current(self, address: str) -> Deque[float]:
        events = self._events.get(address)
        if events is None:
            return deque()
        while events and events[0] + self.window <= self._clock():
            events.popleft()
        if not events:
            del self._events[address]
        return events

    def _sweep(self) -> None:
        """Drop addresses with nothing recent, once per window."""
        if self._clock() < self._next_sweep:
            return
        for address in list(self._events):
            self._current(address)
        self._next_sweep = self._clock() + self.window


class SignInLimits:
    """The limits for one server."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.failures = AddressLimit(FAILURES_PER_ADDRESS, FAILURE_WINDOW_SECONDS, clock)
        self.accounts = AddressLimit(ACCOUNTS_PER_ADDRESS, ACCOUNT_WINDOW_SECONDS, clock)


def describe_wait(seconds: float) -> str:
    """A wait in whole minutes, such as "12 minutes", never too short."""
    minutes = max(1, math.ceil(seconds / 60))
    return "1 minute" if minutes == 1 else f"{minutes} minutes"


_limits: Optional[SignInLimits] = None


def get_sign_in_limits() -> SignInLimits:
    """Get the global sign-in limits."""
    global _limits
    if _limits is None:
        _limits = SignInLimits()
    return _limits


def reset_sign_in_limits(clock: Callable[[], float] = time.monotonic) -> SignInLimits:
    """Start counting again (for testing)."""
    global _limits
    _limits = SignInLimits(clock)
    return _limits
