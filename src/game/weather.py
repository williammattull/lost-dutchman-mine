"""Weather system for Lost Dutchman Mine MUD.

Manages weather conditions that affect gameplay and survival.
"""

import logging
import random
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class WeatherType(Enum):
    """Types of weather conditions."""
    CLEAR = "clear"
    SUNNY = "sunny"
    HOT = "hot"
    SCORCHING = "scorching"
    CLOUDY = "cloudy"
    OVERCAST = "overcast"
    DUST_STORM = "dust_storm"
    RAIN = "rain"
    THUNDERSTORM = "thunderstorm"


class WindLevel(Enum):
    """Wind intensity levels."""
    CALM = "calm"
    LIGHT = "light"
    MODERATE = "moderate"
    STRONG = "strong"
    GALE = "gale"


@dataclass
class WeatherCondition:
    """Current weather conditions."""
    weather: WeatherType
    wind: WindLevel
    temperature: int  # In Fahrenheit (90-120 typical for desert)

    @property
    def thirst_multiplier(self) -> float:
        """Get thirst drain multiplier based on weather."""
        multipliers = {
            WeatherType.CLEAR: 1.0,
            WeatherType.SUNNY: 1.2,
            WeatherType.HOT: 1.5,
            WeatherType.SCORCHING: 2.0,
            WeatherType.CLOUDY: 0.8,
            WeatherType.OVERCAST: 0.7,
            WeatherType.DUST_STORM: 1.3,
            WeatherType.RAIN: 0.5,
            WeatherType.THUNDERSTORM: 0.6,
        }
        return multipliers.get(self.weather, 1.0)

    @property
    def visibility_modifier(self) -> str:
        """Get visibility description."""
        if self.weather == WeatherType.DUST_STORM:
            return "Visibility is severely reduced by the dust storm."
        elif self.weather == WeatherType.THUNDERSTORM:
            return "Rain and lightning reduce visibility."
        elif self.weather == WeatherType.RAIN:
            return "The rain slightly obscures your view."
        return ""

    @property
    def travel_warning(self) -> str:
        """Get travel warning for dangerous conditions."""
        if self.weather == WeatherType.SCORCHING:
            return "WARNING: Extreme heat! Travel is dangerous without water."
        elif self.weather == WeatherType.DUST_STORM:
            return "WARNING: Dust storm! Navigation is difficult."
        elif self.weather == WeatherType.THUNDERSTORM:
            return "WARNING: Thunderstorm! Seek shelter in the mountains."
        elif self.wind == WindLevel.GALE:
            return "WARNING: High winds! Travel is hazardous."
        return ""

    def get_description(self) -> str:
        """Get a full weather description."""
        descriptions = {
            WeatherType.CLEAR: "The sky is clear and blue.",
            WeatherType.SUNNY: "The sun shines brightly overhead.",
            WeatherType.HOT: "The sun beats down mercilessly. It's very hot.",
            WeatherType.SCORCHING: "The heat is brutal and oppressive. Waves shimmer off the ground.",
            WeatherType.CLOUDY: "Scattered clouds dot the sky, providing occasional relief from the sun.",
            WeatherType.OVERCAST: "A blanket of clouds covers the sky.",
            WeatherType.DUST_STORM: "A swirling dust storm obscures your vision. You can barely see.",
            WeatherType.RAIN: "Rain falls from the sky - a rare treat in the desert.",
            WeatherType.THUNDERSTORM: "Thunder rumbles and lightning flashes. Rain pours down.",
        }
        base = descriptions.get(self.weather, "The weather is unremarkable.")

        wind_desc = {
            WindLevel.CALM: "",
            WindLevel.LIGHT: " A light breeze provides some relief.",
            WindLevel.MODERATE: " A moderate wind kicks up dust.",
            WindLevel.STRONG: " Strong winds whip across the landscape.",
            WindLevel.GALE: " Gale-force winds make it hard to stand!",
        }
        return base + wind_desc.get(self.wind, "")


class WeatherSystem:
    """Manages weather simulation."""

    # Weather transition probabilities (from -> to)
    # Higher values = more likely transition
    TRANSITIONS = {
        WeatherType.CLEAR: {
            WeatherType.CLEAR: 0.4,
            WeatherType.SUNNY: 0.3,
            WeatherType.CLOUDY: 0.2,
            WeatherType.HOT: 0.1,
        },
        WeatherType.SUNNY: {
            WeatherType.SUNNY: 0.3,
            WeatherType.HOT: 0.3,
            WeatherType.CLEAR: 0.2,
            WeatherType.CLOUDY: 0.2,
        },
        WeatherType.HOT: {
            WeatherType.HOT: 0.3,
            WeatherType.SCORCHING: 0.2,
            WeatherType.SUNNY: 0.3,
            WeatherType.DUST_STORM: 0.1,
            WeatherType.CLOUDY: 0.1,
        },
        WeatherType.SCORCHING: {
            WeatherType.SCORCHING: 0.3,
            WeatherType.HOT: 0.4,
            WeatherType.DUST_STORM: 0.2,
            WeatherType.SUNNY: 0.1,
        },
        WeatherType.CLOUDY: {
            WeatherType.CLOUDY: 0.3,
            WeatherType.OVERCAST: 0.2,
            WeatherType.CLEAR: 0.2,
            WeatherType.SUNNY: 0.2,
            WeatherType.RAIN: 0.1,
        },
        WeatherType.OVERCAST: {
            WeatherType.OVERCAST: 0.3,
            WeatherType.CLOUDY: 0.2,
            WeatherType.RAIN: 0.3,
            WeatherType.THUNDERSTORM: 0.1,
            WeatherType.CLEAR: 0.1,
        },
        WeatherType.DUST_STORM: {
            WeatherType.DUST_STORM: 0.3,
            WeatherType.HOT: 0.3,
            WeatherType.SUNNY: 0.2,
            WeatherType.CLEAR: 0.2,
        },
        WeatherType.RAIN: {
            WeatherType.RAIN: 0.2,
            WeatherType.THUNDERSTORM: 0.2,
            WeatherType.OVERCAST: 0.3,
            WeatherType.CLOUDY: 0.2,
            WeatherType.CLEAR: 0.1,
        },
        WeatherType.THUNDERSTORM: {
            WeatherType.THUNDERSTORM: 0.2,
            WeatherType.RAIN: 0.4,
            WeatherType.OVERCAST: 0.3,
            WeatherType.CLOUDY: 0.1,
        },
    }

    def __init__(self, seed: Optional[int] = None):
        """Initialize weather system.

        Args:
            seed: Random seed for reproducibility
        """
        self.rng = random.Random(seed)
        self._current = self._generate_initial_weather()
        self._ticks_until_change = self.rng.randint(5, 15)

    def _generate_initial_weather(self) -> WeatherCondition:
        """Generate initial weather conditions."""
        # Start with typical desert weather
        weather = self.rng.choice([
            WeatherType.CLEAR,
            WeatherType.SUNNY,
            WeatherType.HOT,
        ])
        wind = self.rng.choice([WindLevel.CALM, WindLevel.LIGHT, WindLevel.MODERATE])
        temp = self._calculate_temperature(weather, is_day=True)
        return WeatherCondition(weather=weather, wind=wind, temperature=temp)

    def _calculate_temperature(self, weather: WeatherType, is_day: bool) -> int:
        """Calculate temperature based on weather and time.

        Args:
            weather: Current weather type
            is_day: Whether it's daytime

        Returns:
            Temperature in Fahrenheit
        """
        # Base temperature
        if is_day:
            base = 95
        else:
            base = 65

        # Weather modifiers
        modifiers = {
            WeatherType.CLEAR: 0,
            WeatherType.SUNNY: 5,
            WeatherType.HOT: 15,
            WeatherType.SCORCHING: 25,
            WeatherType.CLOUDY: -5,
            WeatherType.OVERCAST: -10,
            WeatherType.DUST_STORM: 10,
            WeatherType.RAIN: -15,
            WeatherType.THUNDERSTORM: -10,
        }

        return base + modifiers.get(weather, 0) + self.rng.randint(-5, 5)

    def tick(self, is_day: bool = True) -> Optional[str]:
        """Advance weather simulation by one tick.

        Args:
            is_day: Whether it's currently daytime

        Returns:
            Weather change announcement if weather changed, None otherwise
        """
        self._ticks_until_change -= 1

        if self._ticks_until_change <= 0:
            old_weather = self._current.weather
            new_weather = self._transition_weather()

            if new_weather != old_weather:
                # Generate new conditions
                wind = self._transition_wind()
                temp = self._calculate_temperature(new_weather, is_day)
                self._current = WeatherCondition(
                    weather=new_weather,
                    wind=wind,
                    temperature=temp
                )

                # Set next change timer
                self._ticks_until_change = self.rng.randint(5, 15)

                return self._get_change_message(old_weather, new_weather)

            # Reset timer even if weather didn't change
            self._ticks_until_change = self.rng.randint(5, 15)

        # Update temperature based on time of day
        self._current.temperature = self._calculate_temperature(
            self._current.weather, is_day
        )

        return None

    def _transition_weather(self) -> WeatherType:
        """Determine next weather state based on transition probabilities."""
        transitions = self.TRANSITIONS.get(self._current.weather, {})
        if not transitions:
            return WeatherType.CLEAR

        choices = list(transitions.keys())
        weights = list(transitions.values())
        return self.rng.choices(choices, weights=weights)[0]

    def _transition_wind(self) -> WindLevel:
        """Determine wind level."""
        # Wind tends to stay similar
        current_idx = list(WindLevel).index(self._current.wind)
        change = self.rng.choice([-1, 0, 0, 0, 1])  # Bias toward no change
        new_idx = max(0, min(len(WindLevel) - 1, current_idx + change))
        return list(WindLevel)[new_idx]

    def _get_change_message(
        self,
        old: WeatherType,
        new: WeatherType,
    ) -> str:
        """Get a message describing the weather change."""
        messages = {
            (WeatherType.CLEAR, WeatherType.CLOUDY): "Clouds begin to gather in the sky.",
            (WeatherType.SUNNY, WeatherType.HOT): "The sun's heat intensifies.",
            (WeatherType.HOT, WeatherType.SCORCHING): "The heat becomes unbearable!",
            (WeatherType.CLOUDY, WeatherType.OVERCAST): "The sky becomes completely overcast.",
            (WeatherType.OVERCAST, WeatherType.RAIN): "Rain begins to fall!",
            (WeatherType.RAIN, WeatherType.THUNDERSTORM): "Thunder rumbles as a storm moves in!",
            (WeatherType.HOT, WeatherType.DUST_STORM): "A dust storm kicks up from the desert!",
            (WeatherType.DUST_STORM, WeatherType.CLEAR): "The dust storm subsides.",
            (WeatherType.THUNDERSTORM, WeatherType.RAIN): "The thunder fades, but rain continues.",
            (WeatherType.RAIN, WeatherType.CLOUDY): "The rain stops, leaving cloudy skies.",
        }

        specific = messages.get((old, new))
        if specific:
            return specific

        # Generic messages
        if new in (WeatherType.HOT, WeatherType.SCORCHING):
            return "The temperature rises noticeably."
        elif new in (WeatherType.RAIN, WeatherType.THUNDERSTORM):
            return "The weather takes a turn for the worse."
        elif new in (WeatherType.CLEAR, WeatherType.SUNNY):
            return "The weather improves."
        else:
            return "The weather changes."

    def get_current(self) -> WeatherCondition:
        """Get current weather conditions."""
        return self._current

    def get_temperature_description(self) -> str:
        """Get a description of the current temperature."""
        temp = self._current.temperature
        if temp >= 110:
            return "It's dangerously hot."
        elif temp >= 100:
            return "It's extremely hot."
        elif temp >= 90:
            return "It's hot."
        elif temp >= 80:
            return "It's warm."
        elif temp >= 70:
            return "The temperature is comfortable."
        elif temp >= 60:
            return "It's cool."
        else:
            return "It's cold for the desert."


# Global weather system instance
_weather_system: Optional[WeatherSystem] = None


def get_weather_system() -> WeatherSystem:
    """Get the global weather system instance."""
    global _weather_system
    if _weather_system is None:
        _weather_system = WeatherSystem()
    return _weather_system
