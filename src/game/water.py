"""Canteen water: capacity, refills and the risk of dirty water.

Each canteen row tracks how many drinks it holds (``water``) and whether the
water is tainted. ``water`` of ``None`` means "full": canteens that existed before
water tracking, and freshly bought ones, start full without a data migration.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional

# Thirst restored by one drink from a canteen
DRINK_THIRST = 25

# Capacity in drinks, by item definition ID (10 = Canteen, 11 = Large Canteen)
CANTEEN_CAPACITY = {10: 6, 11: 12}

# Chance that a drink from a tainted canteen makes the player sick
TAINTED_SICKNESS_CHANCE = 0.15

# Rooms with water
WELL_ROOM_ID = 1  # Town Square
SALOON_ROOM_ID = 2  # Dusty Nugget Saloon
SALOON_FILL_COST = Decimal("0.10")


@dataclass(frozen=True)
class WaterSource:
    """A place a canteen can be filled."""
    name: str
    clean: bool
    cost: Decimal = Decimal("0.00")


def get_water_source(room) -> Optional[WaterSource]:
    """Return the water source at a room, or None if there isn't one."""
    if room is None:
        return None
    if room.id == WELL_ROOM_ID:
        return WaterSource("the town well", clean=True)
    if room.id == SALOON_ROOM_ID:
        return WaterSource("the saloon's water barrel", clean=True, cost=SALOON_FILL_COST)
    if room.room_type == "wilderness":
        if room.terrain == "river":
            return WaterSource("the river", clean=False)
        if room.terrain == "oasis":
            return WaterSource("the oasis", clean=True)
    return None


def is_canteen(item_definition_id: int) -> bool:
    return item_definition_id in CANTEEN_CAPACITY


def capacity(canteen) -> int:
    """Drinks a canteen row can hold."""
    return CANTEEN_CAPACITY[canteen.item_definition_id]


def current_water(canteen) -> int:
    """Drinks currently in a canteen row (``None`` means full)."""
    if canteen.water is None:
        return capacity(canteen)
    return max(0, min(canteen.water, capacity(canteen)))


def describe(definition_id: int, water: Optional[int], tainted: bool) -> str:
    """Short level text for an inventory listing, e.g. ``4/6 drinks, murky``."""
    cap = CANTEEN_CAPACITY[definition_id]
    level = cap if water is None else max(0, min(water, cap))
    text = f"{level}/{cap} drinks" if level else "empty"
    if tainted and level:
        text += ", murky"
    return text


def total_water(canteens: List) -> int:
    return sum(current_water(c) for c in canteens)


@dataclass
class FillResult:
    """What filling the canteens did."""
    drinks_added: int = 0
    tainted: bool = False


def drinks_missing(canteens: List) -> int:
    """How many drinks it would take to top every canteen up."""
    return sum(capacity(c) - current_water(c) for c in canteens)


def fill_canteens(canteens: List, source: WaterSource) -> FillResult:
    """Top up every canteen from a source.

    Dirty water taints a canteen it goes into. Clean water does not wash a
    tainted canteen clean; the water has to run out first.
    """
    result = FillResult()
    for canteen in canteens:
        added = capacity(canteen) - current_water(canteen)
        if added <= 0:
            continue
        canteen.water = capacity(canteen)
        if not source.clean:
            canteen.water_tainted = True
            result.tainted = True
        result.drinks_added += added
    return result


def pick_canteen(canteens: List):
    """Choose the canteen to drink from: the first one that has water."""
    for canteen in sorted(canteens, key=lambda c: c.id):
        if current_water(canteen) > 0:
            return canteen
    return None


@dataclass
class DrinkResult:
    """What a drink from the canteen did."""
    drinks_left: int
    capacity: int
    sick: bool = False
    emptied: bool = False


def drink_from(canteen, rng: Optional[random.Random] = None) -> DrinkResult:
    """Take one drink. Tainted water may make the player sick.

    Mutates the canteen row; the caller commits and applies thirst and sickness.
    """
    rng = rng or random
    left = current_water(canteen) - 1
    canteen.water = left

    sick = bool(canteen.water_tainted) and rng.random() < TAINTED_SICKNESS_CHANCE
    if left <= 0:
        canteen.water_tainted = False  # the dirty water is gone

    return DrinkResult(
        drinks_left=left,
        capacity=capacity(canteen),
        sick=sick,
        emptied=left <= 0,
    )
