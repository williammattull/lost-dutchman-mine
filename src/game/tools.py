"""Tool wear: gold pans and pickaxes wear out and have to be replaced.

Wear is stored in the inventory row's ``condition`` (100 = new). A tool at 0
breaks and is removed. Tools are used from the best-condition one carried, so
buying a spare never hurts.
"""

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import CharacterInventory

GOLD_PAN_ID = 1
PICKAXE_ID = 2

# Condition lost per use: a tool lasts 34 uses, about one full fatigue bar of
# panning (3 fatigue each) or a bit over a bar of mining (5 fatigue each).
TOOL_WEAR = {GOLD_PAN_ID: 3, PICKAXE_ID: 3}
TOOL_NAMES = {GOLD_PAN_ID: "gold pan", PICKAXE_ID: "pickaxe"}

# Warn once, when wear takes the tool down to or below each of these
WARN_AT = (20, 10)


@dataclass
class ToolWear:
    """What using a tool did to it."""
    condition: int
    broke: bool = False
    message: Optional[str] = None


async def get_best_tool(
    session: AsyncSession,
    character_id: int,
    item_id: int,
) -> Optional[CharacterInventory]:
    """The character's best-condition copy of a tool, or None."""
    result = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == item_id)
        .order_by(CharacterInventory.condition.desc(), CharacterInventory.id)
    )
    return result.scalars().first()


async def wear_tool(
    session: AsyncSession,
    character_id: int,
    item_id: int,
    amount: Optional[int] = None,
) -> Optional[ToolWear]:
    """Wear the character's best copy of a tool by one use.

    Returns None if the character has no such tool or it doesn't wear.
    The caller commits.
    """
    amount = TOOL_WEAR.get(item_id) if amount is None else amount
    if not amount:
        return None

    tool = await get_best_tool(session, character_id, item_id)
    if tool is None:
        return None

    name = TOOL_NAMES.get(item_id, "tool")
    old = tool.condition if tool.condition is not None else 100
    new = old - amount

    if new <= 0:
        await session.delete(tool)
        await session.flush()
        return ToolWear(
            condition=0,
            broke=True,
            message=f"Your {name} snaps! You'll need a new one from the Mercantile.",
        )

    # The inventory is unique per (character, item, condition): step past any
    # spare that already sits at the new condition.
    others = await session.execute(
        select(CharacterInventory.condition)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == item_id)
        .where(CharacterInventory.id != tool.id)
    )
    taken = {c for (c,) in others.all()}
    while new in taken and new > 1:
        new -= 1

    tool.condition = new
    await session.flush()

    message = None
    if any(old > threshold >= new for threshold in WARN_AT):
        message = f"Your {name} is badly worn and won't last much longer."
    return ToolWear(condition=new, message=message)
