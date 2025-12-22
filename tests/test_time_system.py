"""Tests for game time system."""

import pytest
from src.game.time_system import GameTime, TimeOfDay


class TestGameTime:
    """Tests for GameTime class."""

    def test_initial_time(self):
        """Test initial game time is 8 AM."""
        game_time = GameTime()
        assert game_time.hour == 8
        assert game_time.minute == 0
        assert game_time.day == 1

    def test_time_string_am(self):
        """Test time string formatting for AM."""
        game_time = GameTime()
        game_time.set_time(8, 30)
        assert game_time.get_time_string() == "8:30 AM"

    def test_time_string_pm(self):
        """Test time string formatting for PM."""
        game_time = GameTime()
        game_time.set_time(14, 45)
        assert game_time.get_time_string() == "2:45 PM"

    def test_time_string_noon(self):
        """Test time string formatting for noon."""
        game_time = GameTime()
        game_time.set_time(12, 0)
        assert game_time.get_time_string() == "12:00 PM"

    def test_time_string_midnight(self):
        """Test time string formatting for midnight."""
        game_time = GameTime()
        game_time.set_time(0, 0)
        assert game_time.get_time_string() == "12:00 AM"

    def test_time_of_day_dawn(self):
        """Test dawn time period."""
        game_time = GameTime()
        game_time.set_time(6, 0)
        assert game_time.time_of_day == TimeOfDay.DAWN

    def test_time_of_day_morning(self):
        """Test morning time period."""
        game_time = GameTime()
        game_time.set_time(9, 0)
        assert game_time.time_of_day == TimeOfDay.MORNING

    def test_time_of_day_afternoon(self):
        """Test afternoon time period."""
        game_time = GameTime()
        game_time.set_time(14, 0)
        assert game_time.time_of_day == TimeOfDay.AFTERNOON

    def test_time_of_day_dusk(self):
        """Test dusk time period."""
        game_time = GameTime()
        game_time.set_time(18, 0)
        assert game_time.time_of_day == TimeOfDay.DUSK

    def test_time_of_day_evening(self):
        """Test evening time period."""
        game_time = GameTime()
        game_time.set_time(20, 0)
        assert game_time.time_of_day == TimeOfDay.EVENING

    def test_time_of_day_night(self):
        """Test night time period."""
        game_time = GameTime()
        game_time.set_time(23, 0)
        assert game_time.time_of_day == TimeOfDay.NIGHT

        game_time.set_time(3, 0)
        assert game_time.time_of_day == TimeOfDay.NIGHT

    def test_is_night(self):
        """Test is_night property."""
        game_time = GameTime()

        game_time.set_time(10, 0)  # Morning
        assert not game_time.is_night

        game_time.set_time(20, 0)  # Evening
        assert game_time.is_night

        game_time.set_time(23, 0)  # Night
        assert game_time.is_night

    def test_is_day(self):
        """Test is_day property."""
        game_time = GameTime()

        game_time.set_time(10, 0)  # Morning
        assert game_time.is_day

        game_time.set_time(23, 0)  # Night
        assert not game_time.is_day

    def test_set_time(self):
        """Test setting time directly."""
        game_time = GameTime()
        game_time.set_time(15, 30)
        assert game_time.hour == 15
        assert game_time.minute == 30

    def test_set_time_wraps(self):
        """Test time wrapping on set."""
        game_time = GameTime()
        game_time.set_time(25, 70)  # Should wrap
        assert game_time.hour == 1
        assert game_time.minute == 10

    def test_description_exists(self):
        """Test that descriptions exist for all time periods."""
        game_time = GameTime()

        for hour in range(24):
            game_time.set_time(hour, 0)
            desc = game_time.get_description()
            assert len(desc) > 0, f"No description for hour {hour}"
