"""Tests for gold pans and pickaxes wearing out."""

import re
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select

from src.activities.mining import MiningSystem
from src.activities.panning import PanningSystem
from src.database.models import Character, CharacterInventory, ItemDefinition, Player
from src.game.tools import (
    GOLD_PAN_ID,
    PICKAXE_ID,
    TOOL_WEAR,
    get_best_tool,
    wear_tool,
)

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
LANTERN_ID = 5


@pytest.fixture
async def character(db_session):
    db_session.add(Player(id=1, username="tester", password_hash="x"))
    char = Character(id=1, player_id=1, name="Tester", fatigue=0, money=Decimal("0"))
    db_session.add(char)
    await db_session.commit()
    return char


async def give(session, item_id, condition=100):
    session.add(CharacterInventory(character_id=1, item_definition_id=item_id, condition=condition))
    await session.commit()


async def conditions(session, item_id):
    result = await session.execute(
        select(CharacterInventory.condition)
        .where(CharacterInventory.item_definition_id == item_id)
        .order_by(CharacterInventory.condition)
    )
    return [c for (c,) in result.all()]


class TestWearTool:
    async def test_pan_loses_condition_per_use(self, db_session, character):
        await give(db_session, GOLD_PAN_ID)

        wear = await wear_tool(db_session, 1, GOLD_PAN_ID)

        assert wear.condition == 100 - TOOL_WEAR[GOLD_PAN_ID]
        assert await conditions(db_session, GOLD_PAN_ID) == [wear.condition]

    async def test_pickaxe_loses_condition_per_use(self, db_session, character):
        await give(db_session, PICKAXE_ID)

        wear = await wear_tool(db_session, 1, PICKAXE_ID)

        assert wear.condition == 100 - TOOL_WEAR[PICKAXE_ID]

    async def test_no_tool_means_no_wear(self, db_session, character):
        assert await wear_tool(db_session, 1, GOLD_PAN_ID) is None

    async def test_other_items_do_not_wear(self, db_session, character):
        await give(db_session, LANTERN_ID)

        assert await wear_tool(db_session, 1, LANTERN_ID) is None
        assert await conditions(db_session, LANTERN_ID) == [100]

    async def test_tool_breaks_and_is_removed(self, db_session, character):
        await give(db_session, GOLD_PAN_ID, condition=2)

        wear = await wear_tool(db_session, 1, GOLD_PAN_ID)

        assert wear.broke
        assert "snaps" in wear.message
        assert await conditions(db_session, GOLD_PAN_ID) == []

    async def test_a_tool_lasts_34_uses(self, db_session, character):
        await give(db_session, GOLD_PAN_ID)

        uses = 0
        while True:
            uses += 1
            if (await wear_tool(db_session, 1, GOLD_PAN_ID)).broke:
                break

        assert uses == 34

    async def test_best_condition_tool_is_used_first(self, db_session, character):
        await give(db_session, GOLD_PAN_ID, condition=40)
        await give(db_session, GOLD_PAN_ID, condition=90)

        await wear_tool(db_session, 1, GOLD_PAN_ID)

        assert await conditions(db_session, GOLD_PAN_ID) == [40, 87]

    async def test_get_best_tool_with_spares_does_not_crash(self, db_session, character):
        await give(db_session, GOLD_PAN_ID, condition=40)
        await give(db_session, GOLD_PAN_ID, condition=90)

        best = await get_best_tool(db_session, 1, GOLD_PAN_ID)

        assert best.condition == 90

    async def test_wear_can_match_a_spare(self, db_session, character):
        """Two tools may sit at the same condition."""
        await give(db_session, GOLD_PAN_ID, condition=40)
        await give(db_session, GOLD_PAN_ID, condition=43)  # wears to 40, like the spare

        wear = await wear_tool(db_session, 1, GOLD_PAN_ID)

        assert wear.condition == 40
        assert await conditions(db_session, GOLD_PAN_ID) == [40, 40]

    async def test_only_one_of_a_stacked_row_breaks(self, db_session, character):
        """Older saves can hold two pickaxes in one row."""
        await give(db_session, PICKAXE_ID, condition=3)
        tool = await get_best_tool(db_session, 1, PICKAXE_ID)
        tool.quantity = 2

        wear = await wear_tool(db_session, 1, PICKAXE_ID)

        assert wear.broke
        tool = await get_best_tool(db_session, 1, PICKAXE_ID)
        assert (tool.quantity, tool.condition) == (1, 100)


class TestWarnings:
    async def warnings_until_broken(self, db_session, item_id):
        await give(db_session, item_id)
        warnings = []
        while True:
            wear = await wear_tool(db_session, 1, item_id)
            if wear.message and not wear.broke:
                warnings.append(wear.condition)
            if wear.broke:
                return warnings

    async def test_warns_once_at_twenty_and_once_at_ten(self, db_session, character):
        warnings = await self.warnings_until_broken(db_session, GOLD_PAN_ID)

        assert len(warnings) == 2
        assert warnings[0] <= 20 < warnings[0] + TOOL_WEAR[GOLD_PAN_ID]
        assert warnings[1] <= 10 < warnings[1] + TOOL_WEAR[GOLD_PAN_ID]


class TestActivities:
    async def test_panning_wears_the_pan_and_reports_it(self, db_session, character):
        await give(db_session, GOLD_PAN_ID, condition=22)
        panning = PanningSystem(seed=1)

        result = await panning.pan_for_gold(db_session, character, "river", 25, 40)

        assert await conditions(db_session, GOLD_PAN_ID) == [19]
        assert "badly worn" in result.tool_message

    async def test_a_pan_that_breaks_cannot_be_used_again(self, db_session, character):
        await give(db_session, GOLD_PAN_ID, condition=3)
        panning = PanningSystem(seed=1)

        result = await panning.pan_for_gold(db_session, character, "river", 25, 40)
        can_pan, reason = await panning.can_pan(db_session, character, "river")

        assert "snaps" in result.tool_message
        assert not can_pan and "gold pan" in reason

    async def test_can_pan_with_two_pans(self, db_session, character):
        """Two rows of the same tool used to crash the lookup."""
        await give(db_session, GOLD_PAN_ID, condition=50)
        await give(db_session, GOLD_PAN_ID, condition=100)

        can_pan, _ = await PanningSystem(seed=1).can_pan(db_session, character, "river")

        assert can_pan

    async def test_mining_wears_the_pickaxe(self, db_session, character):
        await give(db_session, PICKAXE_ID)
        mining = MiningSystem(seed=1)

        await mining.mine_ore(db_session, character, "mine", False, 10, 10)

        assert await conditions(db_session, PICKAXE_ID) == [100 - TOOL_WEAR[PICKAXE_ID]]

    async def test_pickaxe_breaks_mid_swing_and_stops_further_mining(self, db_session, character):
        await give(db_session, PICKAXE_ID, condition=3)
        mining = MiningSystem(seed=1)

        result = await mining.mine_ore(db_session, character, "mine", False, 10, 10)
        can_mine, reason = await mining.can_mine(db_session, character, "mine")

        assert "snaps" in result.tool_message
        assert not can_mine and "pickaxe" in reason

    async def test_can_mine_with_two_pickaxes(self, db_session, character):
        await give(db_session, PICKAXE_ID, condition=50)
        await give(db_session, PICKAXE_ID, condition=100)

        can_mine, _ = await MiningSystem(seed=1).can_mine(db_session, character, "mine")

        assert can_mine


class TestWearIsAModerateSink:
    """Replacement costs should be a noticeable but not crushing share of income."""

    def price(self, item_id):
        match = re.search(
            rf"^\({item_id}, '[^']+', '[^']+', 'tool', [\d.]+, ([\d.]+)", SEED_SQL, re.MULTILINE
        )
        assert match, f"tool {item_id} not found in seed data"
        return float(match.group(1))

    def test_pan_costs_a_few_percent_of_panning_income(self):
        uses = 100 / TOOL_WEAR[GOLD_PAN_ID]
        income_per_pan = 8.0 * PanningSystem.BASE_SUCCESS_RATE  # ~$4.80 at a fresh spot
        tax = self.price(GOLD_PAN_ID) / uses / income_per_pan
        assert 0.03 <= tax <= 0.12

    def test_pickaxe_costs_a_noticeable_share_of_mining_income(self):
        uses = 100 / TOOL_WEAR[PICKAXE_ID]
        income_per_swing = 7.65  # a normal mine, see test_economy_balance
        tax = self.price(PICKAXE_ID) / uses / income_per_swing
        assert 0.05 <= tax <= 0.15

    def test_the_starting_kit_is_affordable_with_starting_money(self):
        assert self.price(GOLD_PAN_ID) + self.price(PICKAXE_ID) <= 50
