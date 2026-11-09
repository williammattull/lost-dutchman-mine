"""Raw fish can be sold, so fishing is an income and not only food."""

import json
import re
from decimal import Decimal
from pathlib import Path

from src.game.economy import EconomyManager

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
RAW_FISH_ID = 37


def henderson_buys():
    match = re.search(
        r"\(1, 'Mr\. Henderson'.*?'(\[[^']*\])',\s*'\[[^']*\]'", SEED_SQL, re.DOTALL
    )
    assert match, "Henderson not found in seed data"
    return json.loads(match.group(1))


def raw_fish_price():
    match = re.search(rf"\({RAW_FISH_ID}, 'Raw Fish', '[^']*', 'food', [\d.]+, ([\d.]+)", SEED_SQL)
    assert match, "Raw Fish not found in seed data"
    return Decimal(match.group(1))


def test_henderson_buys_food():
    assert "food" in henderson_buys()


def test_henderson_still_buys_ore_and_misc():
    assert {"ore", "misc"} <= set(henderson_buys())


def test_a_raw_fish_sells_for_seventy_five_cents():
    assert raw_fish_price() * EconomyManager.SELL_RATE == Decimal("0.75")
