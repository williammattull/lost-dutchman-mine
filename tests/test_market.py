"""Tests for drifting assay prices."""

from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.activities.assay import AssaySystem
from src.commands import activities as activity_commands
from src.database.models import Character, CharacterInventory, ItemDefinition, Player
from src.game.market import (
    MAX_MULTIPLIER,
    MIN_MULTIPLIER,
    MarketSystem,
    reset_market_system,
)
from src.server.command_parser import ParsedCommand

GOLD_NUGGET, GOLD_DUST, GOLD_ORE, SILVER, COPPER, QUARTZ = 50, 51, 52, 53, 54, 55


class TestPrices:
    def test_prices_start_at_normal(self):
        market = MarketSystem(seed=1)

        assert market.price(GOLD_NUGGET, Decimal("20.00")) == Decimal("20.00")
        assert market.percent_vs_base(GOLD_NUGGET) == 0
        assert market.trend(GOLD_NUGGET) == "steady"

    def test_price_is_rounded_to_the_cent(self):
        market = MarketSystem(seed=1)
        market.multipliers["gold"] = 1.0777

        assert market.price(GOLD_NUGGET, Decimal("20.00")) == Decimal("21.55")

    def test_untraded_items_are_never_repriced(self):
        market = MarketSystem(seed=1)
        market.tick()

        assert market.multiplier(999) == 1.0
        assert market.trend(999) == "steady"

    def test_gold_moves_together_and_other_ores_move_apart(self):
        market = MarketSystem(seed=3)
        for _ in range(5):
            market.tick()

        assert market.multiplier(GOLD_NUGGET) == market.multiplier(GOLD_DUST)
        assert market.multiplier(GOLD_DUST) == market.multiplier(GOLD_ORE)
        assert market.multiplier(SILVER) != market.multiplier(GOLD_NUGGET)
        assert market.multiplier(COPPER) != market.multiplier(QUARTZ)

    def test_same_seed_gives_the_same_prices(self):
        a, b = MarketSystem(seed=9), MarketSystem(seed=9)
        for _ in range(50):
            a.tick()
            b.tick()

        assert a.multipliers == b.multipliers


class TestDrift:
    def test_prices_stay_within_bounds(self):
        market = MarketSystem(seed=1)
        for _ in range(20000):
            market.tick()
            for multiplier in market.multipliers.values():
                assert MIN_MULTIPLIER <= multiplier <= MAX_MULTIPLIER

    def test_prices_actually_move(self):
        market = MarketSystem(seed=1)
        seen = set()
        for _ in range(200):
            market.tick()
            seen.add(round(market.multipliers["gold"], 2))

        assert len(seen) > 20

    def test_prices_are_pulled_back_toward_normal(self):
        """From the ceiling, the next step should on average be lower."""
        steps = []
        for seed in range(300):
            market = MarketSystem(seed=seed)
            market.multipliers["gold"] = MAX_MULTIPLIER
            market.tick()
            steps.append(market.multipliers["gold"])

        assert sum(steps) / len(steps) < MAX_MULTIPLIER - 0.01

    def test_long_run_average_is_near_normal(self):
        market = MarketSystem(seed=5)
        total = 0.0
        for _ in range(20000):
            market.tick()
            total += market.multipliers["silver"]

        assert 0.95 < total / 20000 < 1.05

    def test_trend_follows_the_last_move(self):
        market = MarketSystem(seed=1)
        market.last_change["gold"] = 0.02
        assert market.trend(GOLD_NUGGET) == "rising"
        market.last_change["gold"] = -0.02
        assert market.trend(GOLD_NUGGET) == "falling"
        market.last_change["gold"] = 0.001
        assert market.trend(GOLD_NUGGET) == "steady"


# --- Assay integration -----------------------------------------------------

@pytest.fixture
def rich_market():
    """Gold up 20%, silver down 10%, everything else normal."""
    market = MarketSystem(seed=1)
    market.multipliers["gold"] = 1.2
    market.multipliers["silver"] = 0.9
    market.last_change["gold"] = 0.02
    return market


@pytest.fixture
async def seller(db_session):
    db_session.add(Player(id=1, username="tester", password_hash="x"))
    char = Character(id=1, player_id=1, name="Tester", money=Decimal("0.00"))
    db_session.add(char)
    for item_id, name in [(GOLD_NUGGET, "Gold Nugget"), (SILVER, "Silver Ore")]:
        db_session.add(ItemDefinition(id=item_id, name=name, category="ore", weight=Decimal("1.0")))
        db_session.add(CharacterInventory(character_id=1, item_definition_id=item_id, quantity=2))
    await db_session.commit()
    return char


class TestAssayUsesTheMarket:
    def test_unit_value_follows_the_market(self, rich_market):
        assay = AssaySystem(market=rich_market)

        assert assay.unit_value(GOLD_NUGGET) == Decimal("24.00")  # 20.00 * 1.2
        assert assay.unit_value(SILVER) == Decimal("9.90")  # 11.00 * 0.9
        assert assay.unit_value(COPPER) == Decimal("5.00")  # normal

    def test_unknown_ore_is_worth_nothing(self, rich_market):
        assert AssaySystem(market=rich_market).unit_value(999) == Decimal("0")

    async def test_appraisal_uses_current_prices(self, rich_market, db_session, seller):
        assay = AssaySystem(market=rich_market)

        appraisals = await assay.appraise_ore(db_session, 1)

        by_name = {a.item_name: a for a in appraisals}
        assert by_name["Gold Nugget"].unit_value == Decimal("24.00")
        assert by_name["Gold Nugget"].total_value == Decimal("48.00")
        assert by_name["Silver Ore"].total_value == Decimal("19.80")

    async def test_selling_pays_the_current_price(self, rich_market, db_session, seller):
        assay = AssaySystem(market=rich_market)

        result = await assay.sell_ore(db_session, seller, sell_all=True)

        assert result.total_value == Decimal("67.80")
        assert seller.money == Decimal("67.80")

    async def test_selling_a_specific_amount_pays_the_current_price(
        self, rich_market, db_session, seller
    ):
        assay = AssaySystem(market=rich_market)

        result = await assay.sell_specific_ore(db_session, seller, GOLD_NUGGET, 1)

        assert result.total_value == Decimal("24.00")

    def test_default_assay_follows_the_global_market(self):
        market = reset_market_system(seed=1)
        market.multipliers["copper"] = 1.3

        assert AssaySystem().unit_value(COPPER) == Decimal("6.50")
        reset_market_system()

    def test_price_board(self, rich_market):
        board = {line.name: line for line in AssaySystem(market=rich_market).price_board()}

        assert board["Gold Nugget"].describe_change() == "+20%, rising"
        assert board["Silver Ore"].describe_change() == "-10%, steady"
        assert board["Copper Ore"].describe_change() == "normal, steady"
        assert len(board) == len(AssaySystem.ORE_VALUES)


# --- Commands and game loop ------------------------------------------------

class FakeConn:
    def __init__(self):
        self.character_id = 1
        self.sent = []

    async def send(self, message, newline=True):
        self.sent.append(message)

    def said(self, text):
        return any(text in line for line in self.sent)


class FakeDatabase:
    def __init__(self, session):
        self._session = session

    @asynccontextmanager
    async def session(self):
        yield self._session


class FakeRooms:
    def __init__(self, room_id):
        self.room_id = room_id

    async def get_room(self, session, room_id):
        return SimpleNamespace(id=self.room_id)


def prices_command():
    return ParsedCommand(verb="prices", args=[], raw_args="", original="prices")


class TestPricesCommand:
    async def setup_world(self, db_session, monkeypatch, room_id, market):
        db_session.add(Player(id=1, username="tester", password_hash="x"))
        db_session.add(Character(id=1, player_id=1, name="Tester"))
        await db_session.commit()
        monkeypatch.setattr(activity_commands, "get_database", lambda: FakeDatabase(db_session))
        monkeypatch.setattr(activity_commands, "get_room_manager", lambda: FakeRooms(room_id))
        monkeypatch.setattr(activity_commands, "get_assay_system", lambda: AssaySystem(market=market))

    async def test_prices_shown_at_the_assay_office(self, db_session, monkeypatch, rich_market):
        await self.setup_world(db_session, monkeypatch, AssaySystem.ASSAY_OFFICE_ROOM_ID, rich_market)
        conn = FakeConn()

        await activity_commands.cmd_prices(conn, prices_command())

        assert conn.said("Gold Nugget")
        assert conn.said("$ 24.00")
        assert conn.said("+20%, rising")
        assert conn.said("Copper Ore")

    async def test_prices_are_not_shown_elsewhere(self, db_session, monkeypatch, rich_market):
        await self.setup_world(db_session, monkeypatch, 1, rich_market)
        conn = FakeConn()

        await activity_commands.cmd_prices(conn, prices_command())

        assert conn.said("Go there to read them")
        assert not conn.said("Gold Nugget")


class FakeManager:
    def get_playing_connections(self):
        return []

    async def broadcast(self, message):
        pass


async def test_survival_tick_moves_prices_even_with_nobody_online(monkeypatch):
    from src.server import game_loop

    market = MarketSystem(seed=1)
    monkeypatch.setattr(game_loop, "get_market_system", lambda: market)
    monkeypatch.setattr(game_loop, "get_connection_manager", lambda: FakeManager())
    monkeypatch.setattr(game_loop, "get_database", lambda: None)  # unused with no players
    monkeypatch.setattr(game_loop, "get_room_manager", lambda: None)

    await game_loop.survival_tick()

    assert market.multipliers != {group: 1.0 for group in market.multipliers}
