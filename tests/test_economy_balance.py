"""Income balance between panning and mining.

These tests compute expected income per point of fatigue from the real game
constants, so a change that unbalances the economy fails here instead of in play.
Mining is meant to pay more than panning, scaling with the extra travel and risk:
a normal mine about equal, caves about 1.5x, and the Lost Dutchman about 2.5x.
"""

import re
from decimal import Decimal
from pathlib import Path

import pytest

from src.activities.assay import AssaySystem
from src.activities.mining import MiningSystem
from src.activities.panning import PanningSystem

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
PRICES = {item_id: float(price) for item_id, price in AssaySystem.ORE_VALUES.items()}


def panning_income_per_fatigue() -> float:
    """Expected income per fatigue point at a fresh river spot."""
    per_find = sum(
        PanningSystem.QUALITY_CHANCES[quality] * qty * PRICES[item_id]
        for quality, (item_id, qty) in PanningSystem.QUALITY_ITEMS.items()
    )
    return per_find * PanningSystem.BASE_SUCCESS_RATE / PanningSystem.FATIGUE_PER_PAN


def mining_income_per_fatigue(chances, success, double_chance) -> float:
    per_ore = sum(
        chance * PRICES[MiningSystem.ORE_ITEMS[ore]] for ore, chance in chances.items()
    )
    return per_ore * success * (1 + double_chance) / MiningSystem.FATIGUE_PER_MINE


def ratio(income: float) -> float:
    return income / panning_income_per_fatigue()


class TestOddsAreSane:
    @pytest.mark.parametrize(
        "table",
        [
            MiningSystem.NORMAL_ORE_CHANCES,
            MiningSystem.CAVE_ORE_CHANCES,
            MiningSystem.LOST_DUTCHMAN_ORE_CHANCES,
        ],
    )
    def test_ore_chances_sum_to_one(self, table):
        assert sum(table.values()) == pytest.approx(1.0)

    def test_panning_quality_chances_sum_to_one(self):
        assert sum(PanningSystem.QUALITY_CHANCES.values()) == pytest.approx(1.0)


class TestMiningScalesWithRisk:
    def test_normal_mine_matches_panning(self):
        income = mining_income_per_fatigue(
            MiningSystem.NORMAL_ORE_CHANCES,
            MiningSystem.SUCCESS_RATES["mine"],
            MiningSystem.DOUBLE_ORE_CHANCE,
        )
        assert 0.9 <= ratio(income) <= 1.1

    def test_cave_pays_about_one_and_a_half_times(self):
        income = mining_income_per_fatigue(
            MiningSystem.CAVE_ORE_CHANCES,
            MiningSystem.SUCCESS_RATES["cave"],
            MiningSystem.DOUBLE_ORE_CHANCE,
        )
        assert 1.35 <= ratio(income) <= 1.65

    def test_lost_dutchman_pays_about_two_and_a_half_times(self):
        income = mining_income_per_fatigue(
            MiningSystem.LOST_DUTCHMAN_ORE_CHANCES,
            0.85,
            MiningSystem.LOST_DUTCHMAN_DOUBLE_ORE_CHANCE,
        )
        assert 2.3 <= ratio(income) <= 2.9

    def test_caves_and_dutchman_beat_normal_mines(self):
        mine = mining_income_per_fatigue(
            MiningSystem.NORMAL_ORE_CHANCES, 0.70, MiningSystem.DOUBLE_ORE_CHANCE
        )
        cave = mining_income_per_fatigue(
            MiningSystem.CAVE_ORE_CHANCES, 0.65, MiningSystem.DOUBLE_ORE_CHANCE
        )
        dutchman = mining_income_per_fatigue(
            MiningSystem.LOST_DUTCHMAN_ORE_CHANCES, 0.85,
            MiningSystem.LOST_DUTCHMAN_DOUBLE_ORE_CHANCE,
        )
        assert mine < cave < dutchman


class TestPricesAreConsistent:
    def test_gold_nugget_is_the_most_valuable_ore(self):
        assert PRICES[50] == max(PRICES.values())

    def test_seed_base_price_matches_assay_value(self):
        """Henderson pays half of the seed price, so it must track the assay price."""
        for item_id, price in AssaySystem.ORE_VALUES.items():
            match = re.search(
                rf"^\({item_id}, '[^']+', '[^']+', 'ore', [\d.]+, ([\d.]+), true\)",
                SEED_SQL,
                re.MULTILINE,
            )
            assert match, f"ore {item_id} not found in seed data"
            assert Decimal(match.group(1)) == price
