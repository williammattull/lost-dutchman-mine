"""Economy commands for Lost Dutchman Mine MUD."""

import logging
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, ItemDefinition
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter
from src.game import jobs, quest
from src.game.economy import get_economy_manager
from src.game.inventory import get_inventory_manager
from src.game.hints import try_typing

logger = logging.getLogger(__name__)

MAX_QUANTITY = 99


def parse_quantity(raw_args: str, allow_all: bool = False):
    """Split "jerky 5", "5 jerky" or "raw fish all" into (name, quantity).

    The name comes back lowercase. The quantity is an int, 1 when none is
    given, or "all" (only when ``allow_all``). A quantity outside 1..MAX_QUANTITY
    comes back as None so the caller can refuse it.
    """
    tokens = raw_args.lower().split()
    quantity = 1

    if len(tokens) > 1 and tokens[-1].isdigit():
        quantity = int(tokens.pop())
    elif len(tokens) > 1 and tokens[0].isdigit():
        quantity = int(tokens.pop(0))
    elif allow_all and len(tokens) > 1 and tokens[-1] == "all":
        tokens.pop()
        quantity = "all"

    if quantity != "all" and not 1 <= quantity <= MAX_QUANTITY:
        quantity = None
    return " ".join(tokens), quantity


@registry.command("buy")
async def cmd_buy(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Buy an item from a shop."""
    if not cmd.raw_args:
        await conn.send(f"Buy what? {try_typing('list')}")
        return

    item_name, quantity = parse_quantity(cmd.raw_args)
    if quantity is None:
        await conn.send(f"You can buy between 1 and {MAX_QUANTITY} at a time.")
        return

    db = get_database()
    econ_manager = get_economy_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Miss Wells sells one thing, and only to the right customer
        if character.current_room_id == quest.GAZETTE_ROOM_ID and (
            "map" in item_name or "piece" in item_name
        ):
            _, message = await quest.buy_gazette_piece(session, character)
            await session.commit()
            await conn.send(message)
            return

        # Check if there's a shop in this room
        shop = await econ_manager.get_shop(session, character.current_room_id)
        if not shop:
            await conn.send("There's nothing to buy here.")
            return

        # Find matching item in shop inventory
        target_item = None
        for shop_item in shop.sells_items:
            if item_name in shop_item.name.lower():
                target_item = shop_item
                break

        if not target_item:
            await conn.send(f"{shop.npc_name} doesn't sell '{item_name}'.")
            return

        # Try to buy
        success, message = await econ_manager.buy_item(
            session, character, target_item.definition_id, quantity
        )

        await session.commit()
        await conn.send(message)

        if success:
            await conn.send(f"Money remaining: ${character.money:.2f}")
            if target_item.definition_id in jobs.RIVER_GEAR:
                directions = jobs.henderson_directions()
                if directions:
                    await conn.send(directions)


@registry.command("sell")
async def cmd_sell(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Sell an item to a shop."""
    if not cmd.raw_args:
        await conn.send("Sell what?")
        return

    item_name, quantity = parse_quantity(cmd.raw_args, allow_all=True)
    if quantity is None:
        await conn.send(f"You can sell between 1 and {MAX_QUANTITY} at a time, or ALL.")
        return

    db = get_database()
    econ_manager = get_economy_manager()
    inv_manager = get_inventory_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if there's a shop in this room
        shop = await econ_manager.get_shop(session, character.current_room_id)
        if not shop:
            await conn.send("There's no one here to buy your items.")
            return

        # Load inventory and find item
        inventory = await inv_manager.load_inventory(session, character.id)
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{item_name}'.")
            return

        if quantity == "all":
            quantity = target_item.quantity

        # Try to sell
        success, message = await econ_manager.sell_item(
            session, character, target_item.id, quantity, shop
        )

        await session.commit()
        await conn.send(message)

        if success:
            await conn.send(f"Money on hand: ${character.money:.2f}")


@registry.command("list")
async def cmd_list(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """List items for sale in a shop."""
    db = get_database()
    econ_manager = get_economy_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        if character.current_room_id == quest.GAZETTE_ROOM_ID:
            pieces = await quest.get_pieces(session, character.id)
            await conn.send("")
            await conn.send("Miss Wells looks up from her desk.")
            for line in quest.describe_gazette(pieces):
                await conn.send(line)
            return

        # Check if there's a shop in this room
        shop = await econ_manager.get_shop(session, character.current_room_id)
        if not shop:
            await conn.send("There's nothing for sale here.")
            return

        await conn.send("")
        await conn.send(f"=== {shop.npc_name}'s Goods ===")
        await conn.send("")

        if not shop.sells_items:
            await conn.send("Nothing is currently for sale.")
        else:
            # Group by category
            by_category = {}
            for item in shop.sells_items:
                if item.category not in by_category:
                    by_category[item.category] = []
                by_category[item.category].append(item)

            for category, items in sorted(by_category.items()):
                await conn.send(f"  [{category.upper()}]")
                for item in items:
                    await conn.send(f"    {item.name:<25} ${item.price:.2f}")
                await conn.send("")

        if shop.buys_categories:
            cats = ", ".join(shop.buys_categories)
            await conn.send(f"This shop buys: {cats}")

        await conn.send("")
        await conn.send(f"Your money: ${character.money:.2f}")
        await conn.send("")


@registry.command("deposit")
async def cmd_deposit(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Deposit money into the bank."""
    if not cmd.raw_args:
        await conn.send("Deposit how much?")
        return

    # Parse amount
    try:
        amount = Decimal(cmd.raw_args.replace("$", "").replace(",", ""))
    except InvalidOperation:
        await conn.send("That's not a valid amount.")
        return

    db = get_database()
    econ_manager = get_economy_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if in bank (room 6)
        if character.current_room_id != 6:
            await conn.send("You need to be at the Bank of Goldfield to deposit money.")
            return

        success, message = await econ_manager.deposit_money(session, character, amount)
        await session.commit()
        await conn.send(message)


@registry.command("withdraw")
async def cmd_withdraw(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Withdraw money from the bank."""
    if not cmd.raw_args:
        await conn.send("Withdraw how much?")
        return

    # Parse amount
    try:
        amount = Decimal(cmd.raw_args.replace("$", "").replace(",", ""))
    except InvalidOperation:
        await conn.send("That's not a valid amount.")
        return

    db = get_database()
    econ_manager = get_economy_manager()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if in bank (room 6)
        if character.current_room_id != 6:
            await conn.send("You need to be at the Bank of Goldfield to withdraw money.")
            return

        success, message = await econ_manager.withdraw_money(session, character, amount)
        await session.commit()
        await conn.send(message)


@registry.command("balance")
async def cmd_balance(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Check your bank balance."""
    db = get_database()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        await conn.send("")
        await conn.send("=== Your Finances ===")
        await conn.send("")
        await conn.send(f"Money on hand: ${character.money:.2f}")
        await conn.send(f"Bank balance:  ${character.bank_balance:.2f}")
        await conn.send(f"Total:         ${character.money + character.bank_balance:.2f}")
        await conn.send("")
