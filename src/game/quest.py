"""The hunt for the Lost Dutchman: map pieces and the clues they hold.

Four torn pieces make up the map. Each comes from a different part of the game
and carries one clue, worked out from where the mine really is, so the hunt
suits any generated world. All four together give the exact spot.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import CharacterInventory
from src.world_gen.map_generator import MapGenerator, WildernessCell, WildernessMap

from src.game.hints import hint, try_typing

# Item definition IDs, see scripts/init_db.sql
PIECE_NE = 60
PIECE_NW = 61
PIECE_SE = 62
PIECE_SW = 63

PIECE_NAMES = {
    PIECE_NW: "northwest",
    PIECE_NE: "northeast",
    PIECE_SW: "southwest",
    PIECE_SE: "southeast",
}
ALL_PIECES = set(PIECE_NAMES)

# --- Where the pieces come from --------------------------------------------

SEARCH_CHANCE = 0.25  # Southwest: per search of a landmark
SEARCH_FATIGUE = 5
MAX_SEARCH_FATIGUE = 95  # Too tired to search from here up

CAVE_CHANCE = 0.10  # Southeast: per swing of the pickaxe in a cave

GAZETTE_ROOM_ID = 8  # Northwest: sold here once the other three are found
GAZETTE_PRICE = Decimal("50.00")

# Northeast: always comes with the bounty on an outlaw from a wanted poster

RUMORS = {
    PIECE_SW: "Old prospectors hid things at the landmarks out there. SEARCH them well.",
    PIECE_SE: "A miner swore he saw a scrap of map in one of the caves, deep in the rock.",
    PIECE_NE: "One of the outlaws on the Sheriff's wanted posters is said to carry a piece.",
}


def is_searchable(cell: Optional[WildernessCell]) -> bool:
    """True at a named landmark. Oases and the mine itself hide nothing."""
    return bool(cell and cell.has_landmark
                and cell.landmark_name in MapGenerator.LANDMARK_NAMES)


def roll(chance: float, rng: Optional[random.Random] = None) -> bool:
    """True with the given probability."""
    return (rng or random).random() < chance


async def get_pieces(session: AsyncSession, character_id: int) -> Set[int]:
    """Item IDs of the map pieces the character is carrying."""
    result = await session.execute(
        select(CharacterInventory.item_definition_id)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id.in_(ALL_PIECES))
    )
    return set(result.scalars().all())


async def has_full_map(session: AsyncSession, character_id: int) -> bool:
    """True if the character carries all four pieces."""
    return await get_pieces(session, character_id) == ALL_PIECES


async def give_piece(
    session: AsyncSession,
    character_id: int,
    piece_id: int,
) -> Optional[str]:
    """Give a map piece the character doesn't hold yet.

    A scrap of paper always fits, even in a full pack. Returns the message to
    show, or None if they already have it. The caller commits.
    """
    pieces = await get_pieces(session, character_id)
    if piece_id in pieces:
        return None

    session.add(CharacterInventory(
        character_id=character_id,
        item_definition_id=piece_id,
        quantity=1,
        condition=100,
        is_equipped=False,
    ))
    await session.flush()

    found = len(pieces) + 1
    message = (
        f"You have the {PIECE_NAMES[piece_id]} piece of an old, torn map! "
        f"({found} of {len(ALL_PIECES)}) "
    )
    if found == len(ALL_PIECES):
        message += "The map to the Lost Dutchman is complete! "
    return message + try_typing("read map")


# --- Clues -----------------------------------------------------------------


@dataclass
class Bearing:
    """How far one cell is from another, in steps along each axis."""
    dx: int
    dy: int

    def compass(self) -> str:
        """Direction such as "northwest"; the longer axis wins when lopsided."""
        ns = "north" if self.dy < 0 else "south" if self.dy > 0 else ""
        ew = "west" if self.dx < 0 else "east" if self.dx > 0 else ""
        if abs(self.dx) > 2 * abs(self.dy):
            return ew
        if abs(self.dy) > 2 * abs(self.dx):
            return ns
        return ns + ew

    def steps(self) -> str:
        """Exact offset such as "48 north and 22 west"."""
        parts = []
        if self.dy:
            parts.append(f"{abs(self.dy)} {'north' if self.dy < 0 else 'south'}")
        if self.dx:
            parts.append(f"{abs(self.dx)} {'west' if self.dx < 0 else 'east'}")
        return " and ".join(parts)


def _band(value: int, size: int, limit: int) -> Tuple[int, int]:
    """The block of ``size`` coordinates that holds a value."""
    low = value // size * size
    return low, min(low + size, limit) - 1


def _landmark_clue(wilderness: WildernessMap, mine: Tuple[int, int]) -> str:
    x, y = mine
    landmarks = [cell for cell in wilderness.cells.values() if is_searchable(cell)]
    if not landmarks:
        return "A skull is drawn over the mountains, but the names have worn away."
    nearest = min(landmarks, key=lambda c: (abs(c.x - x) + abs(c.y - y), c.x, c.y))
    direction = Bearing(x - nearest.x, y - nearest.y).compass()
    return f"An arrow points {direction} from {nearest.landmark_name}."


def _approach_clue(wilderness: WildernessMap, mine: Tuple[int, int]) -> str:
    x, y = mine
    ways = [
        Bearing(nx - x, ny - y).compass()
        for nx, ny in wilderness.get_steps(x, y)
        if wilderness.cells[(nx, ny)].is_passable
    ]
    if len(ways) == 1:
        return f'A note reads: "Sheer rock all around. The only way in is from the {ways[0]}."'
    return f'A note reads: "Ways in from the {", ".join(ways[:-1])} and {ways[-1]}."'


def get_clues(wilderness: WildernessMap) -> Dict[int, str]:
    """The clue on each map piece."""
    mine = wilderness.lost_dutchman_location
    if mine is None:
        return {piece: "The ink has run. Nothing can be made out." for piece in ALL_PIECES}

    west, east = _band(mine[0], 10, wilderness.width)
    north, south = _band(mine[1], 4, wilderness.height)
    return {
        PIECE_SW: f"Numbers along the bottom edge: the mine lies between {west} and {east} across.",
        PIECE_SE: f"Numbers down the right edge: the mine lies between {north} and {south} down.",
        PIECE_NE: _landmark_clue(wilderness, mine),
        PIECE_NW: _approach_clue(wilderness, mine),
    }


def describe_mine_position(
    wilderness: WildernessMap,
    position: Optional[Tuple[int, int]] = None,
) -> str:
    """What the finished map says, from the player's position if they're out there."""
    mine = wilderness.lost_dutchman_location
    if mine is None:
        return "The pieces fit, but the mark itself has faded away."
    text = f"X marks the Lost Dutchman Mine at {mine}."
    if position == mine:
        return text + " You are standing on it!"
    if position:
        offset = Bearing(mine[0] - position[0], mine[1] - position[1])
        text += f" From here that's {offset.steps()}."
    return text


def describe_map(
    wilderness: WildernessMap,
    pieces: Set[int],
    position: Optional[Tuple[int, int]] = None,
) -> List[str]:
    """Lines shown by ``read map``."""
    clues = get_clues(wilderness)
    lines = [
        f"  [{name.title()}] {clues[piece] if piece in pieces else '(missing)'}"
        for piece, name in PIECE_NAMES.items()
    ]
    if pieces == ALL_PIECES:
        lines += ["", describe_mine_position(wilderness, position),
                  f"The mark is on your wilderness map too. {try_typing('wildmap')}"]
    else:
        lines += ["", hint("Miss Wells at the Gazette may know where to find more.")]
    return lines


def describe_gazette(pieces: Set[int]) -> List[str]:
    """What Miss Wells tells a visitor, depending on what they've found."""
    if pieces == ALL_PIECES:
        return ['"You have the whole map! Go find that mine, and give me the story."']
    missing = [piece for piece in RUMORS if piece not in pieces]
    if missing:
        return [
            '"The Lost Dutchman? They say his map was torn in four. Here\'s what I\'ve heard:"',
            *(f"  - {RUMORS[piece]}" for piece in missing),
            "",
            '"Bring me the other three pieces and we\'ll talk about the one I have."',
        ]
    return [
        '"Three pieces! Then this one belongs with them. My paper paid good money for it."',
        f"    Map Piece (NW)            ${GAZETTE_PRICE}",
        try_typing("buy map piece"),
    ]


async def buy_gazette_piece(session: AsyncSession, character) -> Tuple[bool, str]:
    """Buy the northwest piece from Miss Wells. The caller commits."""
    pieces = await get_pieces(session, character.id)
    if PIECE_NW in pieces:
        return False, "You already have Miss Wells' piece of the map."
    if pieces != ALL_PIECES - {PIECE_NW}:
        return False, (
            'Miss Wells shakes her head. "Not until you\'ve found the other three pieces."'
        )
    if character.money < GAZETTE_PRICE:
        return False, f"Miss Wells wants ${GAZETTE_PRICE}, and you can't afford it."

    character.money -= GAZETTE_PRICE
    message = await give_piece(session, character.id, PIECE_NW)
    return True, f"You pay Miss Wells ${GAZETTE_PRICE}. {message}"
