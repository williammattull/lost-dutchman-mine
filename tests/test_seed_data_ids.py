"""Guard against hard-coded IDs drifting away from scripts/init_db.sql."""

import re
from pathlib import Path

import pytest

from src.activities.assay import AssaySystem
from src.game.bounty import BountySystem
from src.game.combat import CombatSystem
from src.game.rest import REST_ROOM_ID
from src.game.water import CANTEEN_CAPACITY, SALOON_ROOM_ID, WELL_ROOM_ID
from src.game.status_effects import StatusEffectSystem

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()


def _item_name(item_id: int) -> str:
    """Return the item name the seed data assigns to an item ID."""
    items_sql = "\n".join(
        block
        for block in SEED_SQL.split(";")
        if "INSERT INTO item_definitions" in block
    )
    match = re.search(rf"^\({item_id}, '((?:[^']|'')+)'", items_sql, re.MULTILINE)
    assert match, f"item {item_id} not found in seed data"
    return match.group(1).replace("''", "'")


def _room_name(room_id: int) -> str:
    """Return the room name the seed data assigns to a room ID."""
    rooms_sql = "\n".join(
        block for block in SEED_SQL.split(";") if "INSERT INTO rooms" in block
    )
    match = re.search(rf"^\({room_id}, '((?:[^']|'')+)'", rooms_sql, re.MULTILINE)
    assert match, f"room {room_id} not found in seed data"
    return match.group(1).replace("''", "'")


@pytest.mark.parametrize(
    "item_id,expected",
    [
        (CombatSystem.REVOLVER_ID, "Colt Revolver"),
        (CombatSystem.AMMUNITION_ID, "Revolver Ammunition"),
        (StatusEffectSystem.ANTIVENOM_ID, "Antivenom"),
        (10, "Canteen"),
        (11, "Large Canteen"),
    ],
)
def test_item_constants_match_seed(item_id, expected):
    assert _item_name(item_id) == expected


@pytest.mark.parametrize(
    "room_id,expected",
    [
        (AssaySystem.ASSAY_OFFICE_ROOM_ID, "Territorial Assay Office"),
        (BountySystem.SHERIFF_ROOM_ID, "Sheriff's Office"),
        (StatusEffectSystem.DOCTOR_ROOM_ID, "Doc Morrison's Office"),
        (REST_ROOM_ID, "The Dusty Nugget Saloon"),
        (WELL_ROOM_ID, "Town Square"),
        (SALOON_ROOM_ID, "The Dusty Nugget Saloon"),
    ],
)
def test_room_constants_match_seed(room_id, expected):
    assert _room_name(room_id) == expected


def test_combat_loot_ids_match_item_names():
    """Every loot entry must point at an item with the same name in the seed."""
    for enemy in CombatSystem.ENEMY_STATS.values():
        for loot in enemy["loot"]:
            assert _item_name(loot["item_id"]) == loot["name"]


def test_canteen_capacity_ids_are_canteens():
    for item_id in CANTEEN_CAPACITY:
        assert "Canteen" in _item_name(item_id)
