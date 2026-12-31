"""The notice board, the townsfolk behind it, and the jobs they offer.

Notices on the board in the Town Square send players to someone in town. That
person explains the job, and the player takes it on or walks away. Some of the
notices are traps, under these rules:

- The notice, and the person behind it, always give something away.
- There is a warning before the trap springs, and ABANDON still works then.
- Coming out on top pays. A trap can only spring once per player.

Jobs belong to each character, one at a time, and are saved in
``character_jobs``. Honest jobs can be done again after a game day.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    Character, CharacterInventory, CharacterJob, NpcDefinition, RoomNpc,
)
from src.game.combat import CombatSystem, Enemy, EnemyType
from src.game.directions import describe_river
from src.game.inventory import get_inventory_manager
from src.game.hints import hint, try_typing

BOARD_ROOM_ID = 1

# NPC definition IDs, see scripts/init_db.sql
HENDERSON = 1
MURPHY = 2
JAKE = 3
DOC = 4
SHERIFF = 10
DAN = 12
RED = 14
SLIM = 15
SMITH = 16
ZEKE = 17

# Item definition IDs
RAW_FISH = 37
PARCEL = 77
SEALED_BOX = 78
JOB_ITEMS = {PARCEL, SEALED_BOX}
RIVER_GEAR = {1, 4}  # Gold Pan and Fishing Pole

# Job statuses
ACTIVE = "active"
DONE = "done"
ABANDONED = "abandoned"
SPRUNG = "sprung"  # A trap went off and the player hasn't beaten it

# One game day. Real time, because the game clock restarts with the server.
REPEAT_DELAY = timedelta(minutes=24)

# Pay for honest jobs, meant to compete with panning (about $4.80 an attempt)
BANDIT_PAY = Decimal("45.00")
PARCEL_PAY = Decimal("8.00")
FISH_PAY = Decimal("12.00")

BANDITS_WANTED = 3
FISH_WANTED = 3
BANDIT_HUNT_CHANCE = 0.15  # Extra chance per step of meeting a bandit for Red
BANDIT_TERRAIN = {"desert", "road"}
AMBUSH_SIZE = 2
AMBUSHER_HEALTH = 30
SHERIFF_REWARD = Decimal("12.00")

TURN_BACK = hint("you can still turn back and abandon the job.")


@dataclass(frozen=True)
class Job:
    """Something a townsperson will pay for, or says they will."""
    id: str
    title: str
    giver: int
    pay: Decimal  # For traps: what beating the trap is worth
    pitch: str
    briefing: str  # Said once the job is accepted
    goal: str  # Shown by JOBS, with {progress}
    paid: str
    is_trap: bool = False
    item: Optional[int] = None  # Handed over when the job is accepted


JOBS: Dict[str, Job] = {job.id: job for job in [
    Job(
        id="bandits", title="Hunt bandits for Red", giver=RED, pay=BANDIT_PAY,
        pitch=(
            "Red puts down her glass. \"Bandits hit my freight wagon twice this month. "
            f"Put {BANDITS_WANTED} of them in the ground and there's ${BANDIT_PAY:.0f} in it for you, on "
            'top of any bounty. Bring a gun if you can get one, and bandages if you can\'t."'
        ),
        briefing=(
            '"They work the open desert, out past the Desert Road. '
            'Come back and see me when it\'s done."'
        ),
        goal=f"Beat {BANDITS_WANTED} bandits in the desert ({{progress}} so far), then see Red in the Saloon.",
        paid='Red counts out your money. "The road feels safer already."',
    ),
    Job(
        id="parcel", title="Deliver Mr. Henderson's parcel", giver=HENDERSON, pay=PARCEL_PAY,
        pitch=(
            'Mr. Henderson peers over his spectacles. "I have a parcel of bottles for Doc '
            f'Morrison and nobody to mind the store. The Doc will give you ${PARCEL_PAY:.0f} at the door."'
        ),
        briefing=(
            '"His office is off the east side of the square. From here, go north past the '
            'Assay Office and the Bank, east past the Sheriff and the Gazette, then south."'
        ),
        goal="Take the parcel to Doc Morrison's office and talk to him.",
        paid='Doc Morrison checks every bottle. "Not one broken. Good work."',
        item=PARCEL,
    ),
    Job(
        id="fish", title="Bring Bartender Jake fish", giver=JAKE, pay=FISH_PAY,
        pitch=(
            'Jake leans over the bar. "Everybody laughs at my spelling, but the offer\'s real. '
            f"The cook has promised a fish supper. {FISH_WANTED} raw fish, ${FISH_PAY:.0f}. That's better than "
            'Henderson pays."'
        ),
        briefing=(
            '"Henderson sells fishing poles. You\'ll want a river, and dawn or dusk is best."'
        ),
        goal=f"Bring {FISH_WANTED} raw fish ({{progress}} in your pack) to Jake in the Saloon.",
        paid='"Now that\'s a supper!" Jake slaps your money on the bar.',
    ),
    Job(
        id="shortcut", title="Take Slim's shortcut", giver=SLIM, pay=Decimal("18.00"), is_trap=True,
        pitch=(
            'Slim looks at your purse before he looks at you. "The shortcut? Safe as church, '
            'friend. Just follow the red rags out past the Desert Road. Alone, mind. It don\'t work with '
            'company." He won\'t say how he knows there are no bandits on it.'
        ),
        briefing='"Down the Desert Road and on into the desert. You can\'t miss the rags." He is already smiling.',
        goal="Follow the Desert Road out of town and keep going, any way you can. Look for red rags.",
        paid=(
            "Behind the rocks is a strongbox, full of what they took from everyone who came "
            "this way before you. A note inside says: \"Three equal shares. Slim.\""
        ),
    ),
    Job(
        id="box", title="Carry Mr. Smith's box", giver=SMITH, pay=Decimal("8.00"), is_trap=True,
        pitch=(
            'Mr. Smith is sweating. "Twenty-five dollars. You carry one box into the desert and '
            'a man will meet you. Keep it level. Don\'t shake it. And I wouldn\'t hold it too '
            'close." The box on the table moves, very slightly.'
        ),
        briefing='He slides the box over with one finger. "Out past the Desert Road. Don\'t open it."',
        goal="Follow the Desert Road out of town and keep going, any way you can, with the sealed box.",
        paid=(
            "Under the straw is a false bottom, and under that is some of Mr. Smith's money. "
            "Nobody was ever coming to meet you."
        ),
        item=SEALED_BOX,
    ),
]}


# --- The board -------------------------------------------------------------


@dataclass(frozen=True)
class Notice:
    """One paper on the board."""
    headline: str
    text: str
    job: Optional[str] = None


NOTICES: List[Notice] = [
    Notice(
        "BRAVE MEN AND WOMEN WANTED",
        "Looking for brave folk to hunt down bandits. Includes adventure and good pay. "
        "Ask for Red in the Saloon.",
        job="bandits",
    ),
    Notice(
        "Before you cross the desert",
        "A reminder from Doc Morrison: FILL your canteen at the well in this square before "
        "you go, carry something to eat, and keep antivenom for the snakes.",
    ),
    Notice(
        "SAFE SHORTCUT to the gold feilds!!",
        "No bandits, garanteed! Tell no one! See Slim at the Livery Stable.",
        job="shortcut",
    ),
    Notice(
        "Delivery wanted",
        "Honest person needed to carry a parcel across town. Short walk, fair wage. "
        "Apply to Mr. Henderson at the Mercantile.",
        job="parcel",
    ),
    Notice(
        "The Dutchman's map",
        "The Goldfield Gazette will talk to anyone looking for the four pieces of the Lost "
        "Dutchman's map. See Miss Wells, north of here past the Bank and the Sheriff.",
    ),
    Notice(
        "FISH WANTID. PAY REEL GOOD",
        "Need fish. No questons askd. Bring to Jake, Saloon.",
        job="fish",
    ),
    Notice(
        "EASY MONEY",
        "$25 to carry one small box out to the desert. Do not open. Do not ask. "
        "See Mr. Smith, Saloon.",
        job="box",
    ),
    Notice(
        "THE DUTCHMAN'S GHOST IS REAL",
        "I seen him! He walks at the old landmarks and points at the rocks. My wife says it "
        "was the whiskey, but I say SEARCH where he points.",
    ),
    Notice(
        "LOST: one mule",
        "Answers to Gertrude. Does not answer to anything else. Last seen winning an argument "
        "with a cactus. Reward: you may keep her.",
    ),
]


def describe_board(gone: Set[str]) -> List[str]:
    """The headlines, leaving out jobs in ``gone``. Numbers never change."""
    lines = []
    for number, notice in enumerate(NOTICES, start=1):
        headline = "(torn down)" if notice.job in gone else notice.headline
        lines.append(f"  {number}. {headline}")
    return lines + ["", try_typing("read 1")]


# --- Progress --------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def get_records(session: AsyncSession, character_id: int) -> Dict[str, CharacterJob]:
    """Every job the character has ever taken, by job ID."""
    result = await session.execute(
        select(CharacterJob)
        .where(CharacterJob.character_id == character_id)
        .order_by(CharacterJob.id)
    )
    return {record.job_id: record for record in result.scalars() if record.job_id in JOBS}


async def get_active(session: AsyncSession, character_id: int) -> Optional[CharacterJob]:
    """The job the character is on, if any."""
    records = await get_records(session, character_id)
    return next((r for r in records.values() if r.status == ACTIVE), None)


async def get_finished_traps(session: AsyncSession, character_id: int) -> Set[str]:
    """Traps that have already gone off, so are no longer on offer."""
    records = await get_records(session, character_id)
    return {
        job_id for job_id, record in records.items()
        if JOBS[job_id].is_trap and record.status in (DONE, SPRUNG)
    }


def _is_resting(record: Optional[CharacterJob]) -> bool:
    """True if an honest job was done too recently to do again."""
    if record is None or record.status != DONE or record.finished_at is None:
        return False
    finished = record.finished_at
    if finished.tzinfo is None:  # SQLite drops the time zone
        finished = finished.replace(tzinfo=timezone.utc)
    return _now() - finished < REPEAT_DELAY


def _finish(record: CharacterJob, status: str) -> None:
    record.status = status
    record.finished_at = _now()


async def _get_rows(
    session: AsyncSession, character_id: int, item_id: int
) -> List[CharacterInventory]:
    result = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == item_id)
        .order_by(CharacterInventory.id)
    )
    return list(result.scalars())


async def _count(session: AsyncSession, character_id: int, item_id: int) -> int:
    return sum(row.quantity or 1 for row in await _get_rows(session, character_id, item_id))


async def _take(session: AsyncSession, character_id: int, item_id: int, quantity: int) -> None:
    """Remove up to this many of an item from the character's pack."""
    for row in await _get_rows(session, character_id, item_id):
        taken = min(quantity, row.quantity or 1)
        quantity -= taken
        if taken == (row.quantity or 1):
            await session.delete(row)
        else:
            row.quantity -= taken
        if quantity == 0:
            break
    await session.flush()


async def _progress(session: AsyncSession, record: CharacterJob) -> int:
    if record.job_id == "fish":
        return await _count(session, record.character_id, RAW_FISH)
    return record.progress


async def describe_jobs(session: AsyncSession, character_id: int) -> List[str]:
    """Lines shown by ``jobs``."""
    records = await get_records(session, character_id)
    lines = []
    past = []
    for job_id, record in records.items():
        job = JOBS[job_id]
        if record.status == ACTIVE:
            goal = job.goal.format(progress=await _progress(session, record))
            lines += [f"Current job: {job.title}", f"  {goal}", f"  To give it up {try_typing('abandon')}"]
        elif record.status == SPRUNG:
            past.append(f"  {job.title}: it was a trap, and it got the better of you")
        elif record.times_done:
            note = "it was a trap, and you came out ahead" if job.is_trap else "done"
            times = f" x{record.times_done}" if record.times_done > 1 else ""
            past.append(f"  {job.title}: {note}{times}")
    if not lines:
        lines += ["You have no job.", hint("the notice board in the Town Square is the place to find one.")]
    if past:
        lines += ["", "Behind you:", *past]
    return lines


async def describe_goal(session: AsyncSession, record: CharacterJob) -> str:
    """What is left to do on a job."""
    return JOBS[record.job_id].goal.format(progress=await _progress(session, record))


async def is_on_offer(session: AsyncSession, character_id: int, job_id: str) -> bool:
    """False while an honest job is resting after being done."""
    return not _is_resting((await get_records(session, character_id)).get(job_id))


# --- Taking and leaving jobs -----------------------------------------------


async def accept(session: AsyncSession, character: Character, job_id: str) -> Tuple[bool, str]:
    """Take on a job. The caller commits."""
    job = JOBS[job_id]
    records = await get_records(session, character.id)
    active = next((r for r in records.values() if r.status == ACTIVE), None)
    if active:
        return False, (
            f"You already have a job: {JOBS[active.job_id].title}. "
            f"Finish it or give it up first. {try_typing('jobs', 'abandon')}"
        )
    record = records.get(job_id)
    if _is_resting(record) or (job.is_trap and record and record.status in (DONE, SPRUNG)):
        return False, "That job isn't on offer."

    if job.item:
        success, reason = await get_inventory_manager().add_item(session, character.id, job.item)
        if not success:
            return False, f"You can't carry it. {reason}"
    if record is None:
        record = CharacterJob(character_id=character.id, job_id=job_id, times_done=0)
        session.add(record)
    record.status = ACTIVE
    record.progress = 0
    record.finished_at = None
    await session.flush()
    directions = _jake_directions() if job_id == "fish" else ""
    return True, f"You take the job. {job.briefing}{directions}\nTo check on it {try_typing('jobs')}"


async def abandon(session: AsyncSession, character: Character) -> str:
    """Give up the current job. The caller commits."""
    record = await get_active(session, character.id)
    if record is None:
        return "You have no job to abandon."
    job = JOBS[record.job_id]
    _finish(record, ABANDONED)
    if job.item:
        await _take(session, character.id, job.item, 1)
        return f"You give up on the job and get rid of what you were carrying. ({job.title})"
    return f"You give up on the job. ({job.title})"


def _pay(character: Character, record: CharacterJob, status: str = DONE) -> str:
    job = JOBS[record.job_id]
    character.money += job.pay
    record.times_done += 1
    _finish(record, status)
    return f"{job.paid} (+${job.pay})"


# --- Townsfolk -------------------------------------------------------------


@dataclass
class Talk:
    """What someone says, and the job they are offering if any."""
    text: str
    offer: Optional[str] = None


# Said in place of the seeded dialogue, which promises things not in the game yet
SMALL_TALK = {
    MURPHY: '"Every burro I own is hired out just now, stranger. Saddlebags I can sell you."',
    DAN: 'Dapper Dan shuffles without looking down. "Table\'s full today, friend. Another time."',
}


async def get_people(session: AsyncSession, room_id: int) -> List[NpcDefinition]:
    """The townsfolk in a room."""
    result = await session.execute(
        select(NpcDefinition)
        .join(RoomNpc, RoomNpc.npc_definition_id == NpcDefinition.id)
        .where(RoomNpc.room_id == room_id)
        .where(RoomNpc.is_alive.is_(True))
        .order_by(NpcDefinition.id)
    )
    return list(result.scalars().unique())


def call_name(person: NpcDefinition) -> str:
    """The shortest name to suggest for them."""
    return person.name.split()[0 if person.id == ZEKE else -1]


def find_person(people: List[NpcDefinition], name: str) -> Optional[NpcDefinition]:
    """The first person whose name has every word of ``name``, in full or in part.

    So Miss Sarah Wells answers to "wells", "sarah" and "miss wells".
    """
    words = name.lower().split()
    for person in people:
        parts = person.name.lower().split()
        if words and all(any(part.startswith(word) for part in parts) for word in words):
            return person
    return None


async def talk(session: AsyncSession, character: Character, person: NpcDefinition) -> Talk:
    """Talk to someone: hand in a job, hear about one, or pass the time.

    The caller commits.
    """
    result = await _talk(session, character, person)
    if person.id == HENDERSON and await _has_river_gear(session, character.id):
        directions = henderson_directions()
        if directions:
            result.text = f"{directions}\n{result.text}"
    return result


async def _has_river_gear(session: AsyncSession, character_id: int) -> bool:
    return any([await _count(session, character_id, item) for item in sorted(RIVER_GEAR)])


def henderson_directions() -> Optional[str]:
    """What Mr. Henderson tells anyone with a gold pan or a fishing pole."""
    river = describe_river()
    return f'Mr. Henderson nods at your gear. "You\'ll be wanting the river. {river}"' if river else None


def _jake_directions() -> str:
    river = describe_river()
    return f'\n"{river}"' if river else ""


async def _talk(session: AsyncSession, character: Character, person: NpcDefinition) -> Talk:
    records = await get_records(session, character.id)
    active = next((r for r in records.values() if r.status == ACTIVE), None)
    if active:
        reply = await _talk_about_active(session, character, person, active)
        if reply:
            return Talk(reply)

    job = next((job for job in JOBS.values() if job.giver == person.id), None)
    if job:
        record = records.get(job.id)
        if job.is_trap and record and record.status in (DONE, SPRUNG):
            return Talk(f"{person.name} goes pale at the sight of you, and remembers somewhere to be.")
        if not _is_resting(record):
            if active:
                return Talk(f"{job.pitch}\nYou already have a job. Finish it or give it up first. {try_typing('jobs', 'abandon')}")
            return Talk(f"{job.pitch}\n{try_typing('accept')}", offer=job.id)
        return Talk(f'"Good work before," says {person.name}. "Ask me again tomorrow."')

    if person.id in SMALL_TALK:
        return Talk(SMALL_TALK[person.id])
    return Talk(f'"{person.dialogue}"' if person.dialogue else f"{person.name} nods at you.")


async def _talk_about_active(
    session: AsyncSession, character: Character, person: NpcDefinition, record: CharacterJob
) -> Optional[str]:
    """Hand in or discuss the current job, or None if it's not their business."""
    job = JOBS[record.job_id]
    carrying = bool(job.item) and await _count(session, character.id, job.item) > 0

    if job.id == "parcel" and person.id == DOC and carrying:
        await _take(session, character.id, PARCEL, 1)
        return _pay(character, record)

    if job.id == "box" and person.id == SHERIFF and carrying:
        await _take(session, character.id, SEALED_BOX, 1)
        character.money += SHERIFF_REWARD
        record.times_done += 1
        _finish(record, DONE)
        return (
            "The Sheriff listens to the box, then lifts the lid with a broom handle. A "
            'rattlesnake looks back at him. "That\'s the third one this year. You\'ve got more '
            f'sense than most." (+${SHERIFF_REWARD})'
        )

    if person.id != job.giver:
        return None
    if job.id == "bandits" and record.progress >= BANDITS_WANTED:
        return _pay(character, record)
    if job.id == "fish" and await _count(session, character.id, RAW_FISH) >= FISH_WANTED:
        await _take(session, character.id, RAW_FISH, FISH_WANTED)
        return _pay(character, record)
    goal = job.goal.format(progress=await _progress(session, record))
    directions = _jake_directions() if job.id == "fish" else ""
    return f'"Not done yet?" asks {person.name}.{directions}\n{goal}'


# --- Out in the desert -----------------------------------------------------


@dataclass
class Travel:
    """What a job causes on the trail: a message and perhaps an enemy."""
    message: Optional[str] = None
    enemy: Optional[Enemy] = None


def _make_ambusher(combat: CombatSystem, followers: int) -> Enemy:
    enemy = combat.create_enemy(EnemyType.BANDIT)
    enemy.health = enemy.max_health = AMBUSHER_HEALTH
    enemy.job_id = "shortcut"
    enemy.followers = followers
    return enemy


async def travel(
    session: AsyncSession,
    character: Character,
    terrain: str,
    combat: CombatSystem,
    rng: Optional[random.Random] = None,
) -> Travel:
    """Advance the current job after a step into the wilderness. The caller commits.

    A trap warns on the first step and springs on the second. It counts as
    sprung from that moment, however the fight ends, until the player wins.
    """
    record = await get_active(session, character.id)
    if record is None:
        return Travel()
    job = JOBS[record.job_id]

    if job.id == "bandits":
        hunting = record.progress < BANDITS_WANTED and terrain in BANDIT_TERRAIN
        if hunting and (rng or random).random() < BANDIT_HUNT_CHANCE:
            return Travel(enemy=combat.create_enemy(EnemyType.BANDIT))
        return Travel()
    if not job.is_trap:
        return Travel()

    if record.progress == 0:
        record.progress = 1
        if job.id == "shortcut":
            return Travel(
                "A red rag flutters on a bush. The boot prints beside it are fresh. Two men, "
                "and they all lead behind the rocks ahead.\n" + TURN_BACK
            )
        return Travel(
            "Something inside the box shifts its weight, and you hear a dry, papery rattle. "
            f"There's no one waiting out here. {try_typing('examine box')}\n" + TURN_BACK
        )

    _finish(record, SPRUNG)
    if job.id == "shortcut":
        return Travel(
            'Two bandits step out from behind the rocks. "Slim sends his regards!"',
            _make_ambusher(combat, followers=AMBUSH_SIZE - 1),
        )
    await _take(session, character.id, SEALED_BOX, 1)
    snake = combat.create_enemy(EnemyType.RATTLESNAKE)
    snake.job_id = "box"
    return Travel("The bottom of the box gives way, and a furious rattlesnake drops at your feet!", snake)


async def record_victory(
    session: AsyncSession, character: Character, enemy: Enemy, combat: CombatSystem
) -> Travel:
    """Credit a won fight to a job. May start the next fight of an ambush.

    The caller commits, and shows the message.
    """
    records = await get_records(session, character.id)
    if enemy.job_id:
        if enemy.followers > 0:
            return Travel(
                "The second bandit steps over his partner and comes at you!",
                _make_ambusher(combat, enemy.followers - 1),
            )
        record = records.get(enemy.job_id)
        if record and record.status == SPRUNG:
            return Travel(_pay(character, record))
        return Travel()

    record = records.get("bandits")
    if (
        enemy.enemy_type == EnemyType.BANDIT
        and record and record.status == ACTIVE and record.progress < BANDITS_WANTED
    ):
        record.progress += 1
        text = f"That's {record.progress} of {BANDITS_WANTED} bandits for Red."
        if record.progress == BANDITS_WANTED:
            text += " Go and see her in the Saloon for your pay."
        return Travel(text)
    return Travel()
