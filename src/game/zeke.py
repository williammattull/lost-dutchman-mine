"""Zeke Tuttle, the old-timer at the notice board.

His stories are nonsense and his advice is never wrong. Who he is and how to
write him: docs/characters/zeke-tuttle.md. Read that before changing a line.
"""

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Character, ItemDefinition
from src.game import claim, jobs, quest, rest, water
from src.game.directions import describe_river
from src.game.hints import hint, try_typing
from src.game.inventory import ItemCategory, get_inventory_manager
from src.game.status_effects import StatusEffectSystem

PAN, PICKAXE, POLE, LANTERN = 1, 2, 4, 5
BANDAGES = 80
ANTIVENOM = StatusEffectSystem.ANTIVENOM_ID

# When he speaks up
HURT = 40
THIRSTY = HUNGRY = 50
TIRED = 70
RICH = 100

# The way from the Town Square, by room ID
SALOON, MERCANTILE, ASSAY, BANK, SHERIFF, GAZETTE, DOC = 2, 3, 5, 6, 7, 8, 9
ROUTES: Dict[int, List[str]] = {
    SALOON: ["north"],
    MERCANTILE: ["east"],
    ASSAY: ["east", "north"],
    BANK: ["east", "north", "north"],
    SHERIFF: ["east", "north", "north", "east"],
    GAZETTE: ["east", "north", "north", "east", "east"],
    DOC: ["east", "north", "north", "east", "east", "south"],
}


def way_to(room_id: int) -> str:
    """How to walk there from the square, such as "east, then north twice"."""
    legs: List[Tuple[str, int]] = []
    for step in ROUTES[room_id]:
        if legs and legs[-1][0] == step:
            legs[-1] = (step, legs[-1][1] + 1)
        else:
            legs.append((step, 1))
    return ", then ".join(step + (" twice" if times == 2 else "") for step, times in legs)


@dataclass
class Speech:
    """What Zeke says, and the game's suggestion under it.

    ``key`` names a piece of advice. ``urgent`` advice is repeated for as long
    as it applies; the rest takes turns with his stories.
    """
    paragraphs: List[str]
    suggestion: str = ""
    key: str = ""
    urgent: bool = False


def say(*paragraphs: str, then: str = "", key: str = "", urgent: bool = False) -> Speech:
    return Speech(list(paragraphs), then, key, urgent)


def you(character: Character) -> str:
    """What he calls someone: a pilgrim until the desert has killed them once."""
    return "neighbor" if character.deaths else "pilgrim"


# --- The first meeting -----------------------------------------------------

GREETING = (
    'The old man looks you over from hat to boots. "New! I can tell. You\'ve still got all '
    'your water and all your opinions. Zeke Tuttle. This here\'s Gertrude." He holds up an '
    'empty halter. "She\'s out."'
)
GREETING_AGAIN = (
    'The old man looks you over from hat to boots. "Been walking past me a while now, you '
    'have. Everybody does. Zeke Tuttle. This here\'s Gertrude." He holds up an empty halter. '
    '"She\'s out."'
)
LEGEND = [
    '"You\'re here for the Dutchman\'s mine. Don\'t fib, everybody is. He\'d walk out of those '
    "mountains with gold in both pockets, buy the whole Saloon a drink, and never say one "
    'word about where he\'d been. Then one day he didn\'t walk out."',
    '"They\'ve been coming ever since. Farmers, bankers, a dentist. Hundreds, all bound to be '
    "rich by Sunday. The desert's still got most of them. I found that mine myself once, on "
    'a Tuesday. Lost it again by supper."',
]
MAP_HINT = (
    '"He left a map, and it got torn in four. You\'ll want all of it. Start with the old '
    "landmarks out there. Folks hid things at them, so search, and search again. For the "
    'rest, ask Miss Wells at the Gazette. She hears everything."'
)
SURVIVAL = (
    '"But dead folks find nothing, so listen. Fill your canteen at this well every time you '
    "pass. Drink before you're dry. When the water's half gone, turn around, gold or no "
    "gold. And carry something to eat. Everyone I came with was stronger than me, and I'm "
    'the one who turned around."'
)
CHOICE = (
    '"Now then. Nobody finds her on their first day. There\'s gold in the river, for anyone '
    "who'll get their knees wet. Or there's honest money for carrying a parcel, and you'd "
    'never leave the shade. Which\'ll it be?"'
)
CHOOSE = try_typing("river", "parcel")


def first_meeting(is_new: bool) -> List[str]:
    """The speech everyone hears once, in the parts he tells it in."""
    return [GREETING if is_new else GREETING_AGAIN, *LEGEND, MAP_HINT, SURVIVAL, CHOICE]


async def is_new(session: AsyncSession, character: Character) -> bool:
    """True for someone with no tools who has never taken a job."""
    carried = await _carried(session, character.id)
    records = await jobs.get_records(session, character.id)
    return not records and not carried & {PAN, PICKAXE, POLE} and not carried & quest.ALL_PIECES


async def _carried(session: AsyncSession, character_id: int) -> Set[int]:
    inventory = await get_inventory_manager().load_inventory(session, character_id)
    return {item.definition_id for item in inventory.items}


# --- The two paths ---------------------------------------------------------


async def river_path(session: AsyncSession, character: Character) -> Speech:
    """The gambler's start: panning."""
    if PAN in await _carried(session, character.id):
        route = describe_river()
        where = f'"{route}" ' if route else ""
        return say(
            f'"You\'ve got the pan already." {where}"When a spot stops paying, walk along a '
            "ways. The river's long and she ain't sentimental.\"",
        )
    return say(
        '"Ha! Wet knees it is. Henderson\'s, just east. Buy a pan off him, and he\'ll tell you '
        "where the river's got to. Fill up at this well whenever you pass it. When a spot stops "
        'paying, walk along a ways. The river\'s long and she ain\'t sentimental."',
        then=try_typing("east"),
    )


async def parcel_path(session: AsyncSession, character: Character) -> Speech:
    """The careful start: a delivery across town."""
    active = await jobs.get_active(session, character.id)
    if active:
        return await _about_job(session, active)
    if not await jobs.is_on_offer(session, character.id, "parcel"):
        return say(
            '"You\'ve done it already, and done it right. Henderson will have another by and '
            'by. Meantime that board\'s full of paper."',
            then=try_typing("read board"),
        )
    return say(
        '"Sensible. I was sensible once, for most of a morning. Henderson\'s, just east. Ask him '
        "about his parcel. By the time you've found the Doc's door you'll know this whole town, "
        'and you\'ll want to know where that door is, believe me."',
        then=try_typing("east"),
    )


# --- The oracle ------------------------------------------------------------


async def advise(session: AsyncSession, character: Character, poisoned: bool) -> Optional[Speech]:
    """The most pressing thing to tell someone standing in the square, if any."""
    items = (await get_inventory_manager().load_inventory(session, character.id)).items
    carried = {item.definition_id for item in items}
    return (
        _about_health(character, carried, poisoned)
        or _about_hunger_and_thirst(character, items)
        or _about_stake(character)
        or _about_tiredness(character)
        or _about_canteen(items)
        or await _about_work(session, character)
        or _about_money(character)
        or await _about_fortune(session, character, carried)
    )


def _about_health(character: Character, carried: Set[int], poisoned: bool) -> Optional[Speech]:
    if poisoned and ANTIVENOM in carried:
        return say(
            '"You\'re a bad color. I\'d drink that antivenom, and I\'d do it before I finished '
            'this sentence."', then=try_typing("cure poison"), key="poison", urgent=True)
    if poisoned:
        return say(
            f'"You\'re a bad color, {you(character)}. That\'s poison, and it won\'t get bored and '
            f'leave. Doc Morrison. Go {way_to(DOC)}. Talk to me after."',
            then=try_typing("east"), key="poison", urgent=True)
    if character.health > HURT:
        return None
    if BANDAGES in carried:
        return say(
            '"You\'re leaking. Use those bandages you\'re carrying. They don\'t work from inside '
            'the pack, I\'ve tried it."', then=try_typing("use bandages"), key="hurt", urgent=True)
    return say(
        "\"I've seen healthier things on a fence post. Doc Morrison sells tonics, and a night "
        f'in the Saloon mends most of what he can\'t. The Doc\'s {way_to(DOC)}. The Saloon\'s '
        f'{way_to(SALOON)}, and I know which I\'d crawl to."', key="hurt", urgent=True)


def _about_hunger_and_thirst(character: Character, items: list) -> Optional[Speech]:
    if character.thirst <= THIRSTY:
        canteens = [i for i in items if i.definition_id in water.CANTEEN_CAPACITY]
        if any(i.water is None or i.water > 0 for i in canteens):
            return say(
                '"Your lips are cracking and there\'s water on your hip. I had a partner like '
                'that. He was saving it."', then=try_typing("drink"), key="thirst", urgent=True)
        if canteens:
            return say(
                '"Dry as my jokes, you are. Well\'s right there, and it\'s free. Dying\'s free '
                'too, but there\'s a wait."', then=try_typing("fill"), key="thirst", urgent=True)
        return say(
            '"Dry, and nothing to carry water in! Henderson sells canteens, just east. '
            'Buy it before you buy anything prettier."',
            then=try_typing("east"), key="thirst", urgent=True)
    if character.hunger <= HUNGRY:
        food = [i.name for i in items if i.category == ItemCategory.FOOD and i.hunger_restore]
        if food:
            return say(
                '"That\'s your belly talking. I thought it was Gertrude. Eat something, you\'re '
                'carrying it anyway."', then=try_typing(f"eat {food[0]}"), key="hunger", urgent=True)
        return say(
            '"That\'s your belly talking. I thought it was Gertrude. Henderson sells food, just '
            'east. I ate my hat once. The brim\'s the good part."',
            then=try_typing("east"), key="hunger", urgent=True)
    return None


def _about_stake(character: Character) -> Optional[Speech]:
    if not character.claim_staked:
        return None
    return say(
        "Zeke stands up. You have never seen him stand up. \"You found her. Don't tell me, "
        "don't tell anybody, don't stop for a drink. It ain't yours till the Assayer writes it "
        f'down. Go {way_to(ASSAY)}. Now, {you(character)}!"',
        then=try_typing("east"), key="stake", urgent=True)


def _about_tiredness(character: Character) -> Optional[Speech]:
    if character.fatigue < TIRED:
        return None
    if character.money < rest.REST_COST:
        return say(
            "\"You're walking like a man carrying himself, and there's no bed in your purse. The "
            "ground's free, out past the Desert Road. Make camp, and keep one ear open.\"",
            key="tired", urgent=True)
    return say(
        "\"You're walking like a man carrying himself. There's a bed in the Saloon for "
        f"${rest.REST_COST:.0f}. I knew a fella too proud to lie down. He's lying down now.\"",
        then=try_typing("north"), key="tired", urgent=True)


def _about_canteen(items: list) -> Optional[Speech]:
    canteens = [i for i in items if i.definition_id in water.CANTEEN_CAPACITY]
    if any(i.water is None or i.water > 0 for i in canteens):
        return None
    if canteens:
        return say(
            '"Shake that canteen. Hear that? Neither do I. Well\'s right there."',
            then=try_typing("fill"), key="canteen", urgent=True)
    return say(
        '"Where\'s your canteen? No, don\'t tell me, it\'ll only upset Gertrude. Henderson '
        'sells them, just east."', then=try_typing("east"), key="canteen", urgent=True)


async def _about_work(session: AsyncSession, character: Character) -> Optional[Speech]:
    if await is_new(session, character):
        return say(
            '"Still here! Good, so am I. Same two ways to start: gold in the river, or a parcel '
            'for Henderson. There\'s no wrong one."', then=CHOOSE, key="start")
    active = await jobs.get_active(session, character.id)
    return await _about_job(session, active) if active else None


async def _about_job(session: AsyncSession, record) -> Speech:
    goal = await jobs.describe_goal(session, record)
    return say(
        '"You gave somebody your word, as I hear it. One job at a time, that\'s plenty for '
        'anyone with only the one pair of boots."', then=hint(goal), key=f"job:{record.job_id}")


def _about_money(character: Character) -> Optional[Speech]:
    if character.money < RICH:
        return None
    return say(
        '"You jingle. The desert likes a jingle. Die out there and a quarter of your purse '
        f'stays out there. What\'s in the bank stays yours. It\'s {way_to(BANK)}."',
        then=try_typing("east"), key="money")


async def _about_fortune(
    session: AsyncSession, character: Character, carried: Set[int]
) -> Optional[Speech]:
    if await claim.has_won(session, character.id):
        return say(
            '"Well, if it ain\'t the owner of the Lost Dutchman. I\'ve told you a hundred '
            "stories. You owe me one. Start with the part where you were scared.\"", key="won")
    pieces = carried & quest.ALL_PIECES
    if pieces == quest.ALL_PIECES and claim.DEED_ID not in carried:
        return say(
            "Zeke looks at the four scraps for a long time, and for once he doesn't say "
            'anything funny. "Well. Buy a deed off the Assayer before you go. He\'s '
            f'{way_to(ASSAY)}. I didn\'t have one." He turns the halter over in his hands. "And '
            'then come back. Finding her\'s the easy half."', then=try_typing("east"), key="deed")
    if pieces == quest.ALL_PIECES:
        return say(
            '"You\'ve got the map and you\'ve got the paper. Fill up, pack food, and walk like '
            'you\'ve got all week. And then come back. Finding her\'s the easy half."',
            then=try_typing("read map"), key="map")
    if pieces:
        more = (
            "And if you've found all there is to find, ask her again. She's been holding out."
            if pieces == quest.ALL_PIECES - {quest.PIECE_NW} else
            "She'll know what's being said about the rest."
        )
        return say(
            '"That\'s a piece of his map. I\'d know that bad handwriting anywhere. Go and see '
            f'Miss Wells at the Gazette, {way_to(GAZETTE)}. {more}"',
            then=try_typing("east"), key="pieces")
    if PICKAXE not in carried and character.money >= await _mining_gear_price(session):
        return say(
            '"You\'ve got enough put by to go digging. Henderson sells pickaxes. Get a lantern '
            "too, or the caves won't have you. There's better than river dust in the rock, and "
            'the roof only comes down sometimes."', then=try_typing("east"), key="digging")
    return None


async def _mining_gear_price(session: AsyncSession):
    result = await session.execute(
        select(ItemDefinition.base_price).where(ItemDefinition.id.in_((PICKAXE, LANTERN)))
    )
    return sum(price for price in result.scalars() if price)


# --- Stories ---------------------------------------------------------------

# Each has a true lesson in it. The design guide says which.
TALES = [
    '"Old Pruitt drank his last drop looking at the river. Beautiful view, he said. He was a '
    'mile off. Gertrude carried his hat home."',
    '"One day it got so hot my shadow went home without me. I drank double and still came '
    'back a raisin."',
    '"Amos Bell was always one swing from quitting. The roof agreed with him."',
    '"Met a fella with four hundred dollars in his pocket and a snake on his boot. By morning '
    'he had three hundred, and a bill from the Doc."',
    '"I panned one spot for a week. By Friday the river was asking me for money."',
    '"I\'ve run from everything in that desert, and some of it twice. You\'ll notice who\'s '
    'telling the story."',
    '"That ghost? I seen him too, up by the old landmarks, pointing at the rocks. I thought he '
    'was being rude. He was being helpful."',
    '"Gertrude and that cactus. She didn\'t win, whatever the notice says. The cactus just '
    'stopped arguing." He looks down the south road for a while.',
]
GHOST_TALE = TALES[6]

GERTRUDE_TALES = [
    TALES[7],
    '"She found water once by sitting down on it. I called her stubborn for an hour before my '
    'boots got wet."',
    '"We fell out over a hat. She ate it, and I said something about her mother. Gone by '
    'morning. I still set out her oats."',
    '"Smartest partner I ever had. Whenever she wouldn\'t go in a cave, I didn\'t either. '
    'She was only wrong about people."',
]


# --- Questions -------------------------------------------------------------

TOPICS = (
    "the legend, the map, water, food, the river, mines, fishing, selling ore, bandits, "
    "snakes, dying, rest, the bank, claims, the board, Gertrude, or anyone in town"
)

BOARD = say(
    '"Paper talks, people tell. Read the paper, sure. Then go find whoever wrote it and look '
    'them in the eye before you say yes."',
    '"Some of that board is honest work and some of it ain\'t, and the spelling won\'t tell '
    "you which. Ask yourself what a fella's not saying. I lost two partners to good "
    'penmanship."',
    '"One job at a time. If you don\'t like it, quit. Nobody\'ll chase you. And that one about '
    'the mule is mine, and it\'s true."',
    then=try_typing("read board"),
)
DEAL = '"Those are good boots. I\'d want to know who else had walked there in theirs, and whether I could ask them."'

# The first entry with a word in the question answers it, so the order matters
ANSWERS: List[Tuple[Set[str], Speech]] = [
    ({"true", "truth", "tuesday", "lie", "lying", "liar", "really"}, say('"It was a Tuesday."')),
    ({"ghost"}, say(GHOST_TALE)),
    ({"slim", "rags", "shortcut"}, say(f"Zeke goes quiet and looks at your boots. {DEAL}")),
    ({"smith", "box"}, say(
        '"I never carried a thing I couldn\'t look at. That\'s all I\'ve got to say, and '
        'Gertrude thinks it\'s too much."')),
    ({"board", "notice", "notices", "job", "jobs", "work"}, BOARD),
    ({"legend", "dutchman", "dutchmans"}, say(*LEGEND)),
    ({"map", "maps", "piece", "pieces", "landmark", "landmarks"}, say(MAP_HINT)),
    ({"claim", "claims", "deed", "deeds"}, say(
        '"Finding\'s one thing and owning\'s another. Carry a deed from the Assayer and all '
        "four pieces of the map, stake her when you're standing on her, then get back to the "
        'Assayer alive. Die on the way and your stake dies too."')),
    ({"ore", "sell", "selling", "assay", "assayer", "nugget", "nuggets", "dust"}, say(
        '"Take ore to the Assayer, not Henderson. Henderson\'s honest, but he pays like a man '
        f'buying gravel. The Assay Office is {way_to(ASSAY)}. The price wanders some, so ask it '
        'where it\'s been."')),
    ({"bandit", "bandits", "snake", "snakes", "rattler", "rattlesnake", "poison", "antivenom",
      "fight", "fighting", "gun", "night", "danger"}, say(
        '"It\'s all worse at night, bandits and snakes both. Take a gun if you can buy one, '
        "bandages because you'll need them, and antivenom because you won't have time to come "
        'back for it. And there\'s no shame in running. I\'ve run from all of them, and look how '
        'old I got."')),
    ({"die", "dying", "death", "dead"}, say(
        '"You wake up at the Doc\'s with a sore head and a quarter of your purse gone. You keep '
        'your gear, and what\'s in the bank is safe. It gets less interesting every time."')),
    ({"bank", "banker", "money", "deposit"}, say(
        '"Put it in the bank before you walk. The desert takes a quarter of what\'s on you when '
        f'you die, and nothing of what ain\'t. It\'s {way_to(BANK)}. The manager looks at you '
        'like a stain, but he\'s never lost a cent."')),
    ({"rest", "sleep", "tired", "bed", "camp", "camping"}, say(
        f'"There\'s a bed in the Saloon for ${rest.REST_COST:.0f}, and it puts you right. Out '
        "there you can camp for nothing, and it's worth about that. Something may come by to "
        'see who\'s snoring."')),
    ({"fish", "fishing", "pole"}, say(
        '"Dawn and dusk, that\'s when they bite. You want a pole from Henderson and a river to '
        'put it in. A fish\'ll feed you just as it is, if you don\'t mind the look it gives '
        'you."')),
    ({"food", "eat", "hungry", "hunger"}, say(
        '"Henderson sells it. The river\'s got fish in it. Go hungry long enough and '
        'it\'ll kill you same as a snake, only slower and with more thinking."')),
    ({"water", "well", "desert", "survive", "survival", "canteen", "thirst", "thirsty", "drink",
      "heat", "hot"}, say(
        SURVIVAL,
        '"This well\'s clean. So\'s an oasis. The river\'s free too, but she might poison you, '
        'and she won\'t apologize."')),
    ({"red"}, say('"Red laughs at my jokes. Best judge of character in the territory."')),
    ({"henderson"}, say('"Honest. It\'s cost him a fortune."')),
    ({"doc", "doctor", "morrison"}, say(
        '"He\'s stitched me so often I\'m more thread than man. He\'s '
        f'{way_to(DOC)}. Learn it now, while you can still read."')),
    ({"wells", "gazette", "newspaper"}, say(
        '"She prints my stories and calls them corrections. But if somebody finds a scrap of '
        f'that map, she hears it first. The Gazette\'s {way_to(GAZETTE)}."')),
    ({"dan", "dapper", "poker", "cards"}, say('"I owe him a hat. He knows which one."')),
    ({"jake", "bartender", "saloon"}, say(
        '"Jake can\'t spell and he can\'t water a whiskey either. I\'d trust him with my mule, '
        'if I had her."')),
    ({"murphy", "livery", "burro", "burros"}, say(
        '"Murphy says he\'s never seen Gertrude. He says it before I ask."')),
    ({"sheriff", "brennan", "bounty", "bounties", "outlaw", "outlaws", "wanted"}, say(
        '"He puts faces on his wall and money under them. Hard money. I looked for mine up '
        'there once and was a little hurt."')),
    ({"gertrude", "mule", "halter"}, say(GERTRUDE_TALES[0], key="gertrude")),
    ({"mine", "mines", "mining", "cave", "caves", "pickaxe", "lantern", "dig", "digging"}, say(
        '"You want a pickaxe for either one, and a lantern for a cave, on account of the dark. '
        "There's better than river dust in there. But the roof comes down sometimes, so "
        'go in healthy and come out early."')),
    ({"zeke", "tuttle", "yourself"}, say(
        '"Came for one summer. Stayed for the conversation." He nods at the halter.')),
]
WHERE = {"where", "wheres", "find", "found", "location"}
MINE = {"mine", "dutchman", "dutchmans"}
SECRET = say(
    '"I told a man once. He went straight there, and he wasn\'t ready, and it was my telling '
    'that did it. Get the map. The map makes you ready."')
RIVER_WORDS = {"river", "pan", "panning", "gold"}
STORY_WORDS = {"story", "stories", "tale", "tales", "wisdom", "joke"}
PARCEL_WORDS = {"parcel", "delivery"}
ADVICE_WORDS = {"help", "advice", "next", "start", "begin"}
UNKNOWN = say(
    '"Don\'t know a thing about it. That\'s never stopped me, but Gertrude\'s looking."',
    then=hint(f"Zeke will talk about {TOPICS}."))


def words_of(topic: str) -> Set[str]:
    """The words in a question, without punctuation or capitals."""
    return set(re.findall(r"[a-z]+", topic.lower().replace("'", "")))


def asks_for_the_mine(words: Set[str]) -> bool:
    """True for "the mine", "where is the lost dutchman" and the like."""
    if words & {"map", "piece", "pieces", "landmark", "landmarks"}:
        return False
    return bool(words & WHERE and words & MINE) or ("mine" in words and words <= {"the", "lost", "mine"})


def answer(topic: str) -> Speech:
    """What he says about a topic that has the same answer for everyone."""
    words = words_of(topic)
    if asks_for_the_mine(words):
        return SECRET
    return next((speech for known, speech in ANSWERS if known & words), UNKNOWN)
