"""What to do about a hunger or thirst warning, given what the player carries."""

from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character
from src.game import water
from src.game.hints import hint, try_typing
from src.game.inventory import ItemCategory, get_inventory_manager
from src.game.survival import get_survival_system


async def add_advice(session: AsyncSession, character: Character, messages: List[str]) -> List[str]:
    """Add a suggestion to any hunger or thirst warning among ``messages``."""
    survival = get_survival_system()
    thirsty = survival.get_thirst_status(character.thirst).message
    hungry = survival.get_hunger_status(character.hunger).message
    if thirsty not in messages and hungry not in messages:
        return messages

    items = (await get_inventory_manager().load_inventory(session, character.id)).items
    drinks = [i.name for i in items if i.category == ItemCategory.DRINK and i.thirst_restore]
    food = [i.name for i in items if i.category == ItemCategory.FOOD and i.hunger_restore]
    canteens = [i for i in items if i.definition_id in water.CANTEEN_CAPACITY]

    if any(i.water is None or i.water > 0 for i in canteens):
        for_thirst = try_typing("drink")
    elif drinks:
        for_thirst = try_typing(f"drink {drinks[0]}")
    elif canteens:
        for_thirst = "\n" + hint("fill your canteen at a river, an oasis, the town well or the saloon.")
    else:
        for_thirst = "\n" + hint("Mr. Henderson sells canteens, and Jake sells drinks.")
    if food:
        for_hunger = try_typing(f"eat {food[0]}")
    else:
        for_hunger = "\n" + hint("Mr. Henderson sells food, and there are fish in the river.")

    advice = {thirsty: for_thirst, hungry: for_hunger}
    return [f"{m} {advice[m]}".replace(" \n", "\n") if m in advice else m for m in messages]
