"""Inventory and item commands for Lost Dutchman Mine MUD."""

import logging
from decimal import Decimal

from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, ItemDefinition, CharacterInventory, RoomItem
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter, Colors
from src.game import jobs
from src.game.jobs import JOB_ITEMS
from src.game.inventory import get_inventory_manager, ItemCategory
from src.game.survival import get_survival_system
from src.game.room import get_room_manager
from src.game import water as water_system
from src.game.combat import get_combat_system
from src.game.status_effects import get_status_system, StatusEffectType
from src.game.hints import hint, try_typing

logger = logging.getLogger(__name__)


@registry.command("inventory")
async def cmd_inventory(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show inventory contents."""
    db = get_database()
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

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)

        await conn.send("")
        await conn.send("=== Inventory ===")
        await conn.send("")

        if not inventory.items:
            await conn.send("You are not carrying anything.")
        else:
            # Group items by category
            by_category = {}
            for item in inventory.items:
                cat = item.category.value
                if cat not in by_category:
                    by_category[cat] = []
                by_category[cat].append(item)

            for category, items in sorted(by_category.items()):
                await conn.send(f"  [{category.upper()}]")
                for item in items:
                    equipped = " (equipped)" if item.is_equipped else ""
                    condition = f" [{item.condition_desc}]" if item.condition < 100 else ""
                    water = (
                        f" [{water_system.describe(item.definition_id, item.water, item.water_tainted)}]"
                        if water_system.is_canteen(item.definition_id)
                        else ""
                    )
                    await conn.send(f"    {item.display_name}{equipped}{condition}{water}")
                await conn.send("")

        # Show weight
        await conn.send(f"Weight: {inventory.current_weight:.1f}/{inventory.max_weight:.1f} lbs")
        await conn.send(f"Slots: {inventory.slots_used}/{inventory.max_slots}")
        await conn.send("")


@registry.command("get")
async def cmd_get(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Pick up an item from the ground."""
    if not cmd.raw_args:
        await conn.send("Get what?")
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
    inv_manager = get_inventory_manager()
    room_manager = get_room_manager()

    async with db.session() as session:
        # Get character and room
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get items in room
        room_items = await inv_manager.get_room_items(session, character.current_room_id)

        if not room_items:
            await conn.send("There's nothing here to pick up.")
            return

        # Find matching item
        target_item = None
        for item in room_items:
            if item_name in item.name.lower() or item_name == item.name.lower():
                target_item = item
                break

        if not target_item:
            await conn.send(f"You don't see '{cmd.raw_args}' here.")
            return

        # Try to pick it up
        success, message = await inv_manager.pickup_room_item(
            session, target_item.id, character.id
        )

        await session.commit()
        await conn.send(message)


# Alias "take" to "get"
@registry.command("take")
async def cmd_take(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Take an item (alias for get)."""
    await cmd_get(conn, cmd)


@registry.command("drop")
async def cmd_drop(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Drop an item from inventory."""
    if not cmd.raw_args:
        await conn.send("Drop what?")
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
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

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)

        # Find matching item
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        if target_item.definition_id in JOB_ITEMS:
            await conn.send(f"Someone is counting on that. To give up the job {try_typing('abandon')}")
            return

        # Remove from inventory and add to room
        success, message, item_def = await inv_manager.remove_item(
            session, target_item.id, 1
        )

        if success and item_def:
            await inv_manager.drop_item_to_room(
                session,
                character.current_room_id,
                item_def.id,
                1,
                target_item.condition,
                water=target_item.water,
                water_tainted=target_item.water_tainted,
            )

        await session.commit()
        await conn.send(message)


@registry.command("examine")
async def cmd_examine(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Examine an item in detail."""
    if not cmd.raw_args:
        await conn.send("Examine what?")
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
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

        # Check inventory first
        inventory = await inv_manager.load_inventory(session, character.id)
        target_item = inventory.get_item_by_name(item_name)

        # If not in inventory, check room
        if not target_item:
            room_items = await inv_manager.get_room_items(session, character.current_room_id)
            for item in room_items:
                if item_name in item.name.lower():
                    target_item = item
                    break

        if not target_item:
            people = await jobs.get_people(session, character.current_room_id)
            person = jobs.find_person(people, item_name)
            await conn.send(
                person.description if person and person.description
                else f"You don't see '{cmd.raw_args}' here."
            )
            return

        # Display item info
        await conn.send("")
        await conn.send(f"=== {target_item.name} ===")
        await conn.send("")
        await conn.send(target_item.description)
        await conn.send("")
        await conn.send(f"Category: {target_item.category.value}")
        await conn.send(f"Weight: {target_item.weight:.1f} lbs")
        await conn.send(f"Condition: {target_item.condition_desc} ({target_item.condition}%)")

        if target_item.base_price:
            await conn.send(f"Value: ~${target_item.base_price * Decimal('0.5'):.2f}")

        if target_item.damage:
            await conn.send(f"Damage: {target_item.damage}")

        if target_item.hunger_restore:
            await conn.send(f"Restores: {target_item.hunger_restore} hunger")

        if target_item.thirst_restore:
            await conn.send(f"Restores: {target_item.thirst_restore} thirst")

        await conn.send("")


@registry.command("equip")
async def cmd_equip(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Equip a tool or weapon."""
    if not cmd.raw_args:
        await conn.send("Equip what?")
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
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

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        success, message = await inv_manager.equip_item(session, target_item.id)
        await session.commit()
        await conn.send(message)


@registry.command("unequip")
async def cmd_unequip(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Unequip a tool or weapon."""
    if not cmd.raw_args:
        await conn.send("Unequip what?")
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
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

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        success, message = await inv_manager.unequip_item(session, target_item.id)
        await session.commit()
        await conn.send(message)


@registry.command("eat")
async def cmd_eat(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Eat a food item."""
    item_name = cmd.raw_args.lower()

    db = get_database()
    inv_manager = get_inventory_manager()
    survival = get_survival_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)
        if not item_name:
            food = next((i for i in inventory.items if i.category == ItemCategory.FOOD), None)
            suggestion = try_typing(f"eat {food.name}") if food else "You have no food."
            await conn.send(f"Eat what? {suggestion}")
            return
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        # Check if it's food
        if target_item.category != ItemCategory.FOOD:
            await conn.send("You can't eat that!")
            return

        if not target_item.hunger_restore:
            await conn.send("That doesn't look very appetizing...")
            return

        # Consume the item
        success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
        if not success:
            await conn.send(msg)
            return

        # Restore hunger
        restored, restore_msg = survival.restore_stat(
            character, "hunger", target_item.hunger_restore
        )

        await session.commit()
        await conn.send(f"You eat the {target_item.name}. {restore_msg}")


async def _load_canteens(session, character_id: int) -> list:
    """Load the character's canteen rows, oldest first."""
    result = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id.in_(list(water_system.CANTEEN_CAPACITY)))
        .order_by(CharacterInventory.id)
    )
    return list(result.scalars().all())


@registry.command("fill")
async def cmd_fill(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Fill your canteen at a river, oasis, the town well or the saloon."""
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send(f"You can't do that in the middle of a fight! {try_typing('attack', 'flee')}")
        return

    db = get_database()
    room_manager = get_room_manager()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()
        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        room = await room_manager.get_room(session, character.current_room_id)
        source = water_system.get_water_source(room)
        if source is None:
            await conn.send(
                "There's no water here.\n"
                + hint("try a river, an oasis, the town well or the saloon.")
            )
            return

        canteens = await _load_canteens(session, character.id)
        if not canteens:
            await conn.send("You don't have a canteen to fill.")
            return

        if water_system.drinks_missing(canteens) == 0:
            await conn.send("Your canteen is already full.")
            return

        if source.cost > Decimal(str(character.money or 0)):
            await conn.send(f"That costs ${source.cost}, and you can't afford it.")
            return

        result = water_system.fill_canteens(canteens, source)
        character.money = Decimal(str(character.money or 0)) - source.cost
        await session.commit()

    cost = f" for ${source.cost}" if source.cost else ""
    await conn.send(f"You fill your canteen from {source.name}{cost}. (+{result.drinks_added} drinks)")
    if result.tainted:
        await conn.send(
            formatter.color(
                "The water is murky. Drinking it might make you sick.", Colors.YELLOW
            )
        )


@registry.command("refill")
async def cmd_refill(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Alias for fill."""
    await cmd_fill(conn, cmd)


CANTEEN_WORDS = {"water", "canteen", "large"}
CANTEEN_FILLERS = {"from", "of", "out", "the", "my", "a", "some"}


def _means_canteen(text: str) -> bool:
    """True for DRINK on its own, DRINK WATER, DRINK FROM MY CANTEEN and so on."""
    words = set(text.lower().split()) - CANTEEN_FILLERS
    return words <= CANTEEN_WORDS


async def _drink_from_canteen(conn: ClientConnection, session, character: Character) -> None:
    """Take one drink from the first canteen that has water."""
    survival = get_survival_system()
    canteens = await _load_canteens(session, character.id)
    if not canteens:
        await conn.send(
            "You don't have a canteen.\n"
            + hint("Mr. Henderson sells them. For other drinks, drink and the drink's name.")
        )
        return

    if character.thirst >= 100:
        await conn.send("You're not thirsty.")
        return

    canteen = water_system.pick_canteen(canteens)
    if canteen is None:
        await conn.send(
            "Your canteen is empty.\n"
            + hint("fill it at a river, an oasis, the town well or the saloon.")
        )
        return

    drink = water_system.drink_from(canteen)
    restored, restore_msg = survival.restore_stat(
        character, "thirst", water_system.DRINK_THIRST
    )
    if drink.sick:
        get_status_system().apply_poison(character.id, severity=1)
    await session.commit()

    left = water_system.total_water(canteens)
    await conn.send(f"You drink from your canteen. {restore_msg}")
    if drink.sick:
        await conn.send(
            formatter.color(
                "The water tasted foul. Your stomach turns; you feel sick.",
                Colors.GREEN,
            )
        )
    if left == 0:
        await conn.send("Your canteen is now empty.")
    else:
        await conn.send(f"({left} drinks left)")


@registry.command("drink")
async def cmd_drink(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Drink from canteen or consume a drink item."""
    db = get_database()
    inv_manager = get_inventory_manager()
    survival = get_survival_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)

        # DRINK, DRINK WATER, DRINK FROM MY CANTEEN
        if _means_canteen(cmd.raw_args):
            await _drink_from_canteen(conn, session, character)
            return

        # Otherwise look for a drink item
        item_name = cmd.raw_args.lower()
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        # Check if it's a drink
        if target_item.category != ItemCategory.DRINK:
            medicine = any(word in target_item.name.lower() for word in ("tonic", "antivenom"))
            if medicine:
                await conn.send(f"That's medicine. {try_typing(f'use {target_item.name}')}")
            else:
                await conn.send("You can't drink that!")
            return

        if not target_item.thirst_restore:
            await conn.send("That doesn't look drinkable...")
            return

        # Consume the item
        success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
        if not success:
            await conn.send(msg)
            return

        # Restore thirst
        restored, restore_msg = survival.restore_stat(
            character, "thirst", target_item.thirst_restore
        )

        await session.commit()
        await conn.send(f"You drink the {target_item.name}. {restore_msg}")


@registry.command("use")
async def cmd_use(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Use an item."""
    if not cmd.raw_args:
        await conn.send("Use what?")
        return
    if _means_canteen(cmd.raw_args):
        await cmd_drink(conn, cmd)
        return

    item_name = cmd.raw_args.lower()

    db = get_database()
    inv_manager = get_inventory_manager()
    survival = get_survival_system()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Load inventory
        inventory = await inv_manager.load_inventory(session, character.id)
        target_item = inventory.get_item_by_name(item_name)

        if not target_item:
            await conn.send(f"You don't have '{cmd.raw_args}'.")
            return

        # Handle different item types
        item_lower = target_item.name.lower()

        if "bandage" in item_lower:
            # Heal minor damage
            success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
            if success:
                restored, restore_msg = survival.restore_stat(character, "health", 15)
                await session.commit()
                await conn.send(f"You apply the bandages. {restore_msg}")
            return

        elif "healing tonic" in item_lower:
            success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
            if success:
                restored, restore_msg = survival.restore_stat(character, "health", 35)
                await session.commit()
                await conn.send(f"You drink the healing tonic. {restore_msg}")
            return

        elif "fatigue tonic" in item_lower:
            success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
            if success:
                restored, restore_msg = survival.restore_stat(character, "fatigue", 40)
                await session.commit()
                await conn.send(f"You drink the energizing tonic. {restore_msg}")
            return

        elif "antivenom" in item_lower:
            status_system = get_status_system()
            if not status_system.has_effect(character.id, StatusEffectType.POISONED):
                await conn.send("You aren't poisoned, so you save the antivenom.")
                return

            success, msg, _ = await inv_manager.remove_item(session, target_item.id, 1)
            if success:
                status_system.cure_poison(character.id)
                await session.commit()
                await conn.send("You drink the antivenom. The burning sensation fades.")
            return

        elif target_item.category in (ItemCategory.TOOL, ItemCategory.WEAPON):
            await conn.send(f"You need to ready that first. {try_typing(f'equip {target_item.name}')}")
            return

        elif target_item.category == ItemCategory.FOOD:
            await conn.send(f"That's food. {try_typing(f'eat {target_item.name}')}")
            return

        elif target_item.category == ItemCategory.MAP:
            await conn.send(f"It's for reading. {try_typing('read map')}")
            return

        elif target_item.category == ItemCategory.DRINK:
            await conn.send(f"That's a drink. {try_typing(f'drink {target_item.name}')}")
            return

        else:
            await conn.send("You're not sure how to use that.")
