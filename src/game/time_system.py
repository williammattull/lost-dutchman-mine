"""Time and day/night cycle system for Lost Dutchman Mine MUD."""

import asyncio
import logging
from datetime import datetime, time
from typing import Optional, Callable, Awaitable, List
from enum import Enum, auto

logger = logging.getLogger(__name__)


class TimeOfDay(Enum):
    """Periods of the day."""
    DAWN = auto()      # 5:00 - 7:00
    MORNING = auto()   # 7:00 - 12:00
    AFTERNOON = auto() # 12:00 - 17:00
    DUSK = auto()      # 17:00 - 19:00
    EVENING = auto()   # 19:00 - 22:00
    NIGHT = auto()     # 22:00 - 5:00


# Time period boundaries (hour)
TIME_PERIODS = {
    TimeOfDay.DAWN: (5, 7),
    TimeOfDay.MORNING: (7, 12),
    TimeOfDay.AFTERNOON: (12, 17),
    TimeOfDay.DUSK: (17, 19),
    TimeOfDay.EVENING: (19, 22),
    TimeOfDay.NIGHT: (22, 5),  # Wraps around midnight
}


class GameTime:
    """Manages game time and day/night cycle.

    Game time runs faster than real time. By default, 1 real minute = 1 game hour.
    This means a full game day is 24 real minutes.
    """

    def __init__(self, time_scale: float = 60.0):
        """Initialize game time.

        Args:
            time_scale: How many game seconds pass per real second.
                       Default 60.0 means 1 real minute = 1 game hour.
        """
        self._time_scale = time_scale
        self._game_hour = 8  # Start at 8 AM
        self._game_minute = 0
        self._game_day = 1
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._listeners: List[Callable[[TimeOfDay], Awaitable[None]]] = []

    @property
    def hour(self) -> int:
        """Get current game hour (0-23)."""
        return self._game_hour

    @property
    def minute(self) -> int:
        """Get current game minute (0-59)."""
        return self._game_minute

    @property
    def day(self) -> int:
        """Get current game day."""
        return self._game_day

    @property
    def time_of_day(self) -> TimeOfDay:
        """Get current time of day period."""
        hour = self._game_hour

        if 5 <= hour < 7:
            return TimeOfDay.DAWN
        elif 7 <= hour < 12:
            return TimeOfDay.MORNING
        elif 12 <= hour < 17:
            return TimeOfDay.AFTERNOON
        elif 17 <= hour < 19:
            return TimeOfDay.DUSK
        elif 19 <= hour < 22:
            return TimeOfDay.EVENING
        else:
            return TimeOfDay.NIGHT

    @property
    def is_night(self) -> bool:
        """Check if it's currently night (dark)."""
        return self.time_of_day in (TimeOfDay.NIGHT, TimeOfDay.EVENING)

    @property
    def is_day(self) -> bool:
        """Check if it's currently daytime (light)."""
        return not self.is_night

    def get_time_string(self) -> str:
        """Get formatted time string.

        Returns:
            Time in "HH:MM AM/PM" format
        """
        hour_12 = self._game_hour % 12
        if hour_12 == 0:
            hour_12 = 12
        period = "AM" if self._game_hour < 12 else "PM"
        return f"{hour_12}:{self._game_minute:02d} {period}"

    def get_description(self) -> str:
        """Get a description of the current time of day.

        Returns:
            Descriptive string about the time
        """
        tod = self.time_of_day

        descriptions = {
            TimeOfDay.DAWN: "The sun is rising over the mountains, painting the sky in shades of orange and pink.",
            TimeOfDay.MORNING: "The morning sun shines brightly, warming the dusty streets.",
            TimeOfDay.AFTERNOON: "The hot afternoon sun beats down mercilessly from overhead.",
            TimeOfDay.DUSK: "The sun is setting, casting long shadows across the land.",
            TimeOfDay.EVENING: "The evening stars are beginning to appear in the darkening sky.",
            TimeOfDay.NIGHT: "The night sky is filled with stars, and the moon casts pale light over the desert.",
        }

        return descriptions.get(tod, "")

    def add_time_listener(
        self,
        callback: Callable[[TimeOfDay], Awaitable[None]],
    ) -> None:
        """Add a listener for time period changes.

        Args:
            callback: Async function called when time period changes
        """
        self._listeners.append(callback)

    async def _notify_listeners(self, new_period: TimeOfDay) -> None:
        """Notify all listeners of a time period change."""
        for listener in self._listeners:
            try:
                await listener(new_period)
            except Exception as e:
                logger.error(f"Error in time listener: {e}")

    async def _tick(self) -> None:
        """Advance game time by one minute."""
        old_period = self.time_of_day

        self._game_minute += 1
        if self._game_minute >= 60:
            self._game_minute = 0
            self._game_hour += 1

            if self._game_hour >= 24:
                self._game_hour = 0
                self._game_day += 1
                logger.info(f"New game day: {self._game_day}")

        new_period = self.time_of_day
        if new_period != old_period:
            logger.info(f"Time period changed to {new_period.name}")
            await self._notify_listeners(new_period)

    async def _run_loop(self) -> None:
        """Main time advancement loop."""
        # Real seconds between game minute ticks
        # time_scale = 60 means 60 game seconds per real second
        # So 1 game minute = 60 game seconds = 1 real second
        tick_interval = 60.0 / self._time_scale

        while self._running:
            await asyncio.sleep(tick_interval)
            await self._tick()

    def start(self) -> None:
        """Start the game time system."""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info(f"Game time started at {self.get_time_string()}")

    def stop(self) -> None:
        """Stop the game time system."""
        self._running = False
        if self._task:
            self._task.cancel()
            self._task = None
        logger.info("Game time stopped")

    def set_time(self, hour: int, minute: int = 0) -> None:
        """Set the current game time.

        Args:
            hour: Hour (0-23)
            minute: Minute (0-59)
        """
        self._game_hour = hour % 24
        self._game_minute = minute % 60
        logger.info(f"Game time set to {self.get_time_string()}")


# Global game time instance
_game_time: Optional[GameTime] = None


def get_game_time() -> GameTime:
    """Get the global game time instance."""
    global _game_time
    if _game_time is None:
        _game_time = GameTime()
    return _game_time
