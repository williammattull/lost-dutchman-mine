"""Claiming the Lost Dutchman Mine: how the game is won.

1. Stake it: at the mine, carrying a claim deed and all four map pieces.
2. Get back to town alive. Dying on the way loses the stake (see death.py).
3. Register it: at the Assay Office, handing over the deed.

Every character can win, once. Registered claims are the hall of fame, in the
order they were made; the first is honored as the discoverer.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, CharacterInventory, MineClaim
from src.game import quest
from src.game.hints import hint, try_typing

DEED_ID = 73
ASSAY_OFFICE_ROOM_ID = 5
FAME_LIMIT = 20


@dataclass
class ClaimResult:
    """Outcome of a claim attempt."""
    message: str
    staked: bool = False
    rank: Optional[int] = None  # Place in the hall of fame, once registered


async def _get_deed(session: AsyncSession, character_id: int) -> Optional[CharacterInventory]:
    result = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == DEED_ID)
        .order_by(CharacterInventory.id)
    )
    return result.scalars().first()


async def has_won(session: AsyncSession, character_id: int) -> bool:
    """True if the character has registered their claim."""
    result = await session.execute(
        select(MineClaim.id).where(MineClaim.character_id == character_id)
    )
    return result.scalar_one_or_none() is not None


async def make_claim(
    session: AsyncSession,
    character: Character,
    at_mine: bool,
) -> ClaimResult:
    """Stake or register the claim, or explain the next step. The caller commits."""
    if await has_won(session, character.id):
        return ClaimResult(f"The Lost Dutchman Mine is already yours. {try_typing('fame')}")
    if at_mine:
        return await _stake(session, character)
    if character.current_room_id == ASSAY_OFFICE_ROOM_ID:
        return await _register(session, character)
    if character.claim_staked:
        return ClaimResult(
            "Your stake is in the ground.\n"
            + hint("get to the Assay Office alive and claim it there.")
        )
    return ClaimResult("There's nothing here to claim. Only the Lost Dutchman Mine is worth a deed.")


async def _stake(session: AsyncSession, character: Character) -> ClaimResult:
    if character.claim_staked:
        return ClaimResult("Your stake is already here. Register it at the Assay Office.")
    if not await quest.has_full_map(session, character.id):
        return ClaimResult(
            "Nobody will believe this is the Lost Dutchman without the whole map to prove it. "
            "You need all four pieces."
        )
    if await _get_deed(session, character.id) is None:
        return ClaimResult(
            "You need a mining claim deed to stake this.\n" + hint("the Assay Office sells them.")
        )

    character.claim_staked = True
    return ClaimResult(
        "You hammer your stake into the rock and mark the spot on the deed. Now get back to "
        "the Assay Office alive!\n"
        + hint("claim it again at the Assay Office. If you die first, the stake is lost."),
        staked=True,
    )


async def _register(session: AsyncSession, character: Character) -> ClaimResult:
    if not character.claim_staked:
        return ClaimResult(
            '"Find the Lost Dutchman first," the Assayer says. "Take a deed and the whole map '
            'there, stake your CLAIM, then come back to me."'
        )
    deed = await _get_deed(session, character.id)
    if deed is None:
        return ClaimResult('"Where\'s your deed?" the Assayer asks. "I can\'t register a claim without it."')

    if (deed.quantity or 1) > 1:
        deed.quantity -= 1
    else:
        await session.delete(deed)
    character.claim_staked = False
    session.add(MineClaim(character_id=character.id, character_name=character.name))
    await session.flush()

    rank = await session.scalar(select(func.count()).select_from(MineClaim))
    return ClaimResult(
        "The Assayer checks the deed twice, then slowly takes off his hat.", rank=rank
    )


async def get_hall_of_fame(session: AsyncSession) -> List[MineClaim]:
    """The earliest claims, first finder first."""
    result = await session.execute(select(MineClaim).order_by(MineClaim.id).limit(FAME_LIMIT))
    return list(result.scalars().all())


async def get_titles(session: AsyncSession, character_ids: List[int]) -> Dict[int, str]:
    """Titles earned by any of these characters who have won."""
    first = await session.scalar(select(func.min(MineClaim.id)))
    result = await session.execute(
        select(MineClaim).where(MineClaim.character_id.in_(character_ids))
    )
    return {
        claim.character_id: (
            "Discoverer of the Lost Dutchman" if claim.id == first
            else "Owner of the Lost Dutchman"
        )
        for claim in result.scalars()
    }
