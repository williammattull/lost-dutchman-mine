"""Tests for buying and selling more than one item at a time."""

from contextlib import asynccontextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from src.commands import economy as economy_commands
from src.commands.economy import MAX_QUANTITY, parse_quantity
from src.database.models import Character, CharacterInventory, ItemDefinition, Player
from src.game.economy import EconomyManager, Shop, ShopItem
from src.server.command_parser import ParsedCommand

JERKY = 30
FISH = 37


class TestParseQuantity:
    @pytest.mark.parametrize(
        "text,expected",
        [
            ("jerky", ("jerky", 1)),
            ("jerky 5", ("jerky", 5)),
            ("5 jerky", ("jerky", 5)),
            ("beef jerky 12", ("beef jerky", 12)),
            ("Raw Fish 3", ("raw fish", 3)),
            ("gold pan", ("gold pan", 1)),
        ],
    )
    def test_quantities(self, text, expected):
        assert parse_quantity(text) == expected

    def test_all_only_when_allowed(self):
        assert parse_quantity("raw fish all", allow_all=True) == ("raw fish", "all")
        assert parse_quantity("raw fish all") == ("raw fish all", 1)

    @pytest.mark.parametrize("text", ["jerky 0", "jerky 100", "0 jerky"])
    def test_out_of_range_is_rejected(self, text):
        assert parse_quantity(text)[1] is None

    def test_limit_is_inclusive(self):
        assert parse_quantity(f"jerky {MAX_QUANTITY}") == ("jerky", MAX_QUANTITY)

    def test_a_lone_number_is_a_name_not_a_quantity(self):
        assert parse_quantity("5") == ("5", 1)


@pytest.fixture
async def world(db_session):
    db_session.add(Player(id=1, username="tester", password_hash="x"))
    character = Character(id=1, player_id=1, name="Tester", money=Decimal("20.00"))
    db_session.add(character)
    db_session.add(ItemDefinition(
        id=JERKY, name="Beef Jerky", category="food", weight=Decimal("0.3"),
        base_price=Decimal("1.00"), is_stackable=True, hunger_restore=15,
    ))
    db_session.add(ItemDefinition(
        id=FISH, name="Raw Fish", category="food", weight=Decimal("0.8"),
        base_price=Decimal("1.50"), is_stackable=True, hunger_restore=10,
    ))
    await db_session.commit()
    return SimpleNamespace(session=db_session, character=character, econ=EconomyManager())


async def held(session, item_id):
    result = await session.execute(
        select(CharacterInventory).where(CharacterInventory.item_definition_id == item_id)
    )
    row = result.scalar_one_or_none()
    return row.quantity if row else 0


async def give(world, item_id, quantity):
    world.session.add(CharacterInventory(character_id=1, item_definition_id=item_id, quantity=quantity))
    await world.session.commit()


async def inventory_id(world, item_id):
    result = await world.session.execute(
        select(CharacterInventory).where(CharacterInventory.item_definition_id == item_id)
    )
    return result.scalar_one().id


class TestBuyQuantity:
    async def test_buys_several(self, world):
        ok, message = await world.econ.buy_item(world.session, world.character, JERKY, 5)

        assert ok and "5x Beef Jerky" in message
        assert await held(world.session, JERKY) == 5
        assert world.character.money == Decimal("15.00")

    async def test_single_message_is_unchanged(self, world):
        ok, message = await world.econ.buy_item(world.session, world.character, JERKY, 1)

        assert message == "You buy Beef Jerky for $1.00."

    async def test_cannot_afford_the_total(self, world):
        ok, message = await world.econ.buy_item(world.session, world.character, JERKY, 21)

        assert not ok
        assert await held(world.session, JERKY) == 0
        assert world.character.money == Decimal("20.00")

    async def test_zero_is_refused(self, world):
        ok, _ = await world.econ.buy_item(world.session, world.character, JERKY, 0)

        assert not ok
        assert world.character.money == Decimal("20.00")


class TestSellQuantity:
    shop = SimpleNamespace(buys_categories=["food"])

    async def test_sells_part_of_a_stack(self, world):
        await give(world, FISH, 5)

        ok, message = await world.econ.sell_item(
            world.session, world.character, await inventory_id(world, FISH), 3, self.shop
        )

        assert ok and "3x Raw Fish" in message
        assert world.character.money == Decimal("20.00") + Decimal("2.25")
        assert await held(world.session, FISH) == 2

    async def test_sells_the_whole_stack(self, world):
        await give(world, FISH, 4)

        ok, _ = await world.econ.sell_item(
            world.session, world.character, await inventory_id(world, FISH), 4, self.shop
        )

        assert ok
        assert await held(world.session, FISH) == 0
        assert world.character.money == Decimal("23.00")

    async def test_cannot_sell_more_than_you_hold(self, world):
        """Selling 99 of 1 must not pay for 99."""
        await give(world, FISH, 1)

        ok, message = await world.econ.sell_item(
            world.session, world.character, await inventory_id(world, FISH), 99, self.shop
        )

        assert not ok and "only have 1" in message
        assert world.character.money == Decimal("20.00")
        assert await held(world.session, FISH) == 1

    async def test_zero_is_refused(self, world):
        await give(world, FISH, 2)

        ok, _ = await world.econ.sell_item(
            world.session, world.character, await inventory_id(world, FISH), 0, self.shop
        )

        assert not ok
        assert await held(world.session, FISH) == 2


# --- The real commands -----------------------------------------------------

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


class StubEconomy(EconomyManager):
    """The real economy rules with a fixed shop, since the shop needs NPC rows."""

    async def get_shop(self, session, room_id):
        return Shop(
            npc_id=1, npc_name="Henderson", buys_categories=["food"],
            sells_items=[ShopItem(JERKY, "Beef Jerky", "", "food", Decimal("1.00"))],
        )


def cmd(verb, args):
    return ParsedCommand(verb=verb, args=args.split(), raw_args=args, original=f"{verb} {args}")


@pytest.fixture
async def shop_world(world, monkeypatch):
    monkeypatch.setattr(economy_commands, "get_database", lambda: FakeDatabase(world.session))
    monkeypatch.setattr(economy_commands, "get_economy_manager", lambda: StubEconomy())
    return world


class TestCommands:
    async def test_buy_with_a_quantity(self, shop_world):
        conn = FakeConn()

        await economy_commands.cmd_buy(conn, cmd("buy", "beef jerky 4"))

        assert await held(shop_world.session, JERKY) == 4
        assert conn.said("4x Beef Jerky")

    async def test_buy_without_a_quantity_still_buys_one(self, shop_world):
        await economy_commands.cmd_buy(FakeConn(), cmd("buy", "jerky"))

        assert await held(shop_world.session, JERKY) == 1

    async def test_buy_rejects_silly_quantities(self, shop_world):
        conn = FakeConn()

        await economy_commands.cmd_buy(conn, cmd("buy", "jerky 500"))

        assert await held(shop_world.session, JERKY) == 0
        assert conn.said("between 1 and")

    async def test_sell_all(self, shop_world):
        await give(shop_world, FISH, 6)
        conn = FakeConn()

        await economy_commands.cmd_sell(conn, cmd("sell", "raw fish all"))

        assert await held(shop_world.session, FISH) == 0
        assert shop_world.character.money == Decimal("24.50")

    async def test_sell_a_number(self, shop_world):
        await give(shop_world, FISH, 6)

        await economy_commands.cmd_sell(FakeConn(), cmd("sell", "raw fish 2"))

        assert await held(shop_world.session, FISH) == 4

    async def test_sell_more_than_held_is_refused(self, shop_world):
        await give(shop_world, FISH, 2)
        conn = FakeConn()

        await economy_commands.cmd_sell(conn, cmd("sell", "raw fish 50"))

        assert await held(shop_world.session, FISH) == 2
        assert conn.said("only have 2")
        assert shop_world.character.money == Decimal("20.00")
