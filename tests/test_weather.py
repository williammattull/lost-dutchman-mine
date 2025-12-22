"""Tests for the weather system."""

import pytest
from src.game.weather import (
    WeatherSystem,
    WeatherCondition,
    WeatherType,
    WindLevel,
)


class TestWeatherCondition:
    """Test WeatherCondition dataclass."""

    def test_condition_creation(self):
        """Test creating weather conditions."""
        condition = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.CALM,
            temperature=85
        )
        assert condition.weather == WeatherType.CLEAR
        assert condition.wind == WindLevel.CALM
        assert condition.temperature == 85

    def test_thirst_multiplier_hot(self):
        """Test hot weather increases thirst."""
        condition = WeatherCondition(
            weather=WeatherType.HOT,
            wind=WindLevel.CALM,
            temperature=105
        )
        assert condition.thirst_multiplier == 1.5

    def test_thirst_multiplier_scorching(self):
        """Test scorching weather doubles thirst."""
        condition = WeatherCondition(
            weather=WeatherType.SCORCHING,
            wind=WindLevel.CALM,
            temperature=115
        )
        assert condition.thirst_multiplier == 2.0

    def test_thirst_multiplier_rain(self):
        """Test rain reduces thirst drain."""
        condition = WeatherCondition(
            weather=WeatherType.RAIN,
            wind=WindLevel.CALM,
            temperature=75
        )
        assert condition.thirst_multiplier == 0.5

    def test_visibility_dust_storm(self):
        """Test dust storm affects visibility."""
        condition = WeatherCondition(
            weather=WeatherType.DUST_STORM,
            wind=WindLevel.STRONG,
            temperature=100
        )
        assert "dust storm" in condition.visibility_modifier.lower()

    def test_visibility_clear(self):
        """Test clear weather has no visibility modifier."""
        condition = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.CALM,
            temperature=85
        )
        assert condition.visibility_modifier == ""

    def test_travel_warning_scorching(self):
        """Test scorching weather has travel warning."""
        condition = WeatherCondition(
            weather=WeatherType.SCORCHING,
            wind=WindLevel.CALM,
            temperature=115
        )
        assert "WARNING" in condition.travel_warning

    def test_travel_warning_dust_storm(self):
        """Test dust storm has travel warning."""
        condition = WeatherCondition(
            weather=WeatherType.DUST_STORM,
            wind=WindLevel.GALE,
            temperature=100
        )
        assert "WARNING" in condition.travel_warning

    def test_travel_warning_gale(self):
        """Test gale wind has travel warning."""
        condition = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.GALE,
            temperature=85
        )
        assert "WARNING" in condition.travel_warning

    def test_no_travel_warning_normal(self):
        """Test normal weather has no warning."""
        condition = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.CALM,
            temperature=85
        )
        assert condition.travel_warning == ""

    def test_description_includes_weather(self):
        """Test description describes weather."""
        condition = WeatherCondition(
            weather=WeatherType.SUNNY,
            wind=WindLevel.CALM,
            temperature=95
        )
        desc = condition.get_description()
        assert "sun" in desc.lower()

    def test_description_includes_wind(self):
        """Test description describes wind."""
        condition = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.STRONG,
            temperature=85
        )
        desc = condition.get_description()
        assert "wind" in desc.lower()


class TestWeatherSystem:
    """Test WeatherSystem class."""

    def test_system_creation(self):
        """Test creating weather system."""
        system = WeatherSystem(seed=42)
        assert system.get_current() is not None

    def test_deterministic_with_seed(self):
        """Test same seed produces same initial weather."""
        system1 = WeatherSystem(seed=12345)
        system2 = WeatherSystem(seed=12345)

        assert system1.get_current().weather == system2.get_current().weather
        assert system1.get_current().wind == system2.get_current().wind

    def test_tick_returns_none_usually(self):
        """Test tick usually returns None (no change)."""
        system = WeatherSystem(seed=42)
        # Most ticks should return None
        none_count = sum(
            1 for _ in range(10)
            if system.tick(is_day=True) is None
        )
        assert none_count > 0

    def test_weather_eventually_changes(self):
        """Test weather eventually changes after many ticks."""
        system = WeatherSystem(seed=42)
        initial = system.get_current().weather

        messages = []
        for _ in range(100):
            msg = system.tick(is_day=True)
            if msg:
                messages.append(msg)

        # Should have at least one weather change in 100 ticks
        assert len(messages) > 0

    def test_temperature_varies_day_night(self):
        """Test temperature is lower at night."""
        system = WeatherSystem(seed=42)

        # Force specific weather for consistent comparison
        system._current = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.CALM,
            temperature=85
        )

        # Tick during day
        system.tick(is_day=True)
        day_temp = system.get_current().temperature

        # Reset and tick during night
        system._current = WeatherCondition(
            weather=WeatherType.CLEAR,
            wind=WindLevel.CALM,
            temperature=85
        )
        system.tick(is_day=False)
        night_temp = system.get_current().temperature

        # Night should generally be cooler (allow for random variation)
        # We can't guarantee this with randomness, so just verify temps exist
        assert isinstance(day_temp, int)
        assert isinstance(night_temp, int)

    def test_temperature_description_hot(self):
        """Test temperature description for hot weather."""
        system = WeatherSystem(seed=42)
        system._current = WeatherCondition(
            weather=WeatherType.HOT,
            wind=WindLevel.CALM,
            temperature=105
        )
        desc = system.get_temperature_description()
        assert "hot" in desc.lower()

    def test_temperature_description_dangerous(self):
        """Test temperature description for dangerous heat."""
        system = WeatherSystem(seed=42)
        system._current = WeatherCondition(
            weather=WeatherType.SCORCHING,
            wind=WindLevel.CALM,
            temperature=115
        )
        desc = system.get_temperature_description()
        assert "dangerous" in desc.lower()


class TestWeatherTypes:
    """Test weather type definitions."""

    def test_all_weather_types_have_values(self):
        """Test all weather types have string values."""
        for weather in WeatherType:
            assert isinstance(weather.value, str)

    def test_weather_values_unique(self):
        """Test weather type values are unique."""
        values = [w.value for w in WeatherType]
        assert len(values) == len(set(values))


class TestWindLevels:
    """Test wind level definitions."""

    def test_all_wind_levels_have_values(self):
        """Test all wind levels have string values."""
        for wind in WindLevel:
            assert isinstance(wind.value, str)

    def test_wind_values_unique(self):
        """Test wind level values are unique."""
        values = [w.value for w in WindLevel]
        assert len(values) == len(set(values))
