"""Assay office ore prices that drift over time.

Each commodity has a price multiplier that does a random walk around 1.0:
every survival tick it moves a little at random and is pulled back toward
normal, and it is kept between 70% and 130% of the base price. Gold dust,
nuggets and gold ore move together as one gold market.

Prices live in memory, like the weather, and reset to normal on restart.
"""

import random
from decimal import Decimal
from typing import Dict, Optional

# Commodity groups: item definition IDs that share a price multiplier
GROUPS = {
    "gold": (50, 51, 52),   # Gold Nugget, Gold Dust, Gold Ore
    "silver": (53,),        # Silver Ore
    "copper": (54,),        # Copper Ore
    "quartz": (55,),        # Quartz Crystal
}

MIN_MULTIPLIER = 0.70
MAX_MULTIPLIER = 1.30

# Largest random move per tick, as a fraction of the base price
VOLATILITY = 0.03

# Share of the distance back to normal recovered each tick
REVERSION = 0.10

# A move smaller than this counts as "steady"
STEADY_BAND = 0.005

CENT = Decimal("0.01")


class MarketSystem:
    """Tracks the current price multiplier of each ore commodity."""

    def __init__(self, seed: Optional[int] = None):
        self.rng = random.Random(seed)
        self.multipliers: Dict[str, float] = {group: 1.0 for group in GROUPS}
        self.last_change: Dict[str, float] = {group: 0.0 for group in GROUPS}
        self._group_of = {
            item_id: group for group, ids in GROUPS.items() for item_id in ids
        }

    def tick(self) -> None:
        """Move every commodity's price one step."""
        for group, multiplier in self.multipliers.items():
            pull = REVERSION * (1.0 - multiplier)
            shock = self.rng.uniform(-VOLATILITY, VOLATILITY)
            new = min(MAX_MULTIPLIER, max(MIN_MULTIPLIER, multiplier + pull + shock))
            self.last_change[group] = new - multiplier
            self.multipliers[group] = new

    def multiplier(self, item_id: int) -> float:
        """Current price multiplier for an ore (1.0 for anything not traded)."""
        group = self._group_of.get(item_id)
        return self.multipliers[group] if group else 1.0

    def price(self, item_id: int, base: Decimal) -> Decimal:
        """Current price of an ore, to the cent."""
        factor = Decimal(str(round(self.multiplier(item_id), 4)))
        return (base * factor).quantize(CENT)

    def percent_vs_base(self, item_id: int) -> int:
        """How far the price is from normal, in whole percent."""
        return round((self.multiplier(item_id) - 1.0) * 100)

    def trend(self, item_id: int) -> str:
        """"rising", "falling" or "steady", from the last move."""
        group = self._group_of.get(item_id)
        change = self.last_change[group] if group else 0.0
        if change > STEADY_BAND:
            return "rising"
        if change < -STEADY_BAND:
            return "falling"
        return "steady"


# Singleton instance
_market: Optional[MarketSystem] = None


def get_market_system() -> MarketSystem:
    """Get or create the market singleton."""
    global _market
    if _market is None:
        _market = MarketSystem()
    return _market


def reset_market_system(seed: Optional[int] = None) -> MarketSystem:
    """Reset the market (for testing)."""
    global _market
    _market = MarketSystem(seed=seed)
    return _market
