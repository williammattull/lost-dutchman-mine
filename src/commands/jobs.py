"""Commands for the notice board, talking to townsfolk and taking jobs."""

import logging
from typing import List, Optional, Tuple

from sqlalchemy import select

from src.commands import zeke as zeke_commands
from src.commands.combat import announce_combat
from src.database.connection import get_database
from src.database.models import Character, NpcDefinition
from src.game import jobs, quest
from src.game.combat import get_combat_system
from src.game.hints import hint, try_typing
from src.server.command_parser import ParsedCommand, registry
from src.server.connection import ClientConnection
from src.server.output_formatter import Colors, formatter

logger = logging.getLogger(__name__)

BOARD_WORDS = {"board", "notice", "notices"}
FILLER_WORDS = {"to", "with", "for"}
WELLS = 11


async def _load_character(session, character_id: int) -> Optional[Character]:
    result = await session.execute(select(Character).where(Character.id == character_id))
    return result.scalar_one_or_none()


async def _refuse_in_combat(conn: ClientConnection) -> bool:
    if get_combat_system().is_in_combat(conn.character_id):
        await conn.send(f"You can't do that in the middle of a fight! {try_typing('attack', 'flee')}")
        return True
    return False


def wants_board(cmd: ParsedCommand) -> bool:
    """True for READ BOARD, READ 3 and the like."""
    words = cmd.raw_args.lower().split()
    return any(word in BOARD_WORDS or word.isdecimal() for word in words)


async def read_board(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show the notice board, or one notice in full."""
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character or character.current_room_id != jobs.BOARD_ROOM_ID:
            await conn.send("There's no notice board here. It stands in the Town Square.")
            return
        gone = await jobs.get_finished_traps(session, character.id)
        met_zeke = character.met_zeke

    number = next((word for word in cmd.args if word.isdecimal()), None)
    await conn.send("")
    if number is None:
        await conn.send("=== Goldfield Notice Board ===")
        await conn.send("")
        for line in jobs.describe_board(gone):
            await conn.send(line)
        if not met_zeke:
            await conn.send(hint("Zeke, on the bucket beside it, can explain how the board works."))
        return

    index = int(number) - 1
    if not 0 <= index < len(jobs.NOTICES):
        await conn.send(f"There are only {len(jobs.NOTICES)} notices on the board.")
        return
    notice = jobs.NOTICES[index]
    if notice.job in gone:
        await conn.send("Only a nail and a torn corner are left.")
        return
    await conn.send(formatter.color(notice.headline, Colors.YELLOW))
    await conn.send(notice.text)


@registry.command("talk")
async def cmd_talk(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Talk to someone in the room."""
    if await _refuse_in_combat(conn):
        return
    words = cmd.raw_args.lower().split()
    while words and words[0] in FILLER_WORDS:
        words.pop(0)
    await _talk_to(conn, words)


def _find_and_ask(people, words: List[str]) -> Tuple[Optional[NpcDefinition], str]:
    """Split "zeke about water" into who is meant and the topic."""
    if "about" in words:
        split = words.index("about")
        name, topic = " ".join(words[:split]), " ".join(words[split + 1:])
    else:
        name, topic = " ".join(words), ""
    person = jobs.find_person(people, name)
    if person is None and len(words) > 1 and not topic:
        # "ask zeke where is the river"
        person, topic = jobs.find_person(people, words[0]), " ".join(words[1:])
    if not name and len(people) == 1:
        person = people[0]
    return person, topic


async def _talk_to(conn: ClientConnection, words: List[str]) -> None:
    conn.job_offer = None
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        people = await jobs.get_people(session, character.current_room_id)
        if not people:
            await conn.send("There's nobody here to talk to.")
            return
        person, topic = _find_and_ask(people, words)
        if person is None:
            here = ", ".join(p.name for p in people)
            await conn.send(f"Talk to whom? You see: {here}.")
            return

        if person.id == jobs.ZEKE:
            lines = None
        elif person.id == WELLS:
            lines = quest.describe_gazette(await quest.get_pieces(session, character.id))
        else:
            result = await jobs.talk(session, character, person)
            lines = result.text.split("\n")
            if result.offer:
                conn.job_offer = (result.offer, character.current_room_id)

    if lines is None:
        await zeke_commands.talk(conn, topic)
        return
    await conn.send("")
    for line in lines:
        await conn.send(line)


@registry.command("accept")
async def cmd_accept(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Accept the job someone just offered."""
    if await _refuse_in_combat(conn):
        return
    job_id, room_id = getattr(conn, "job_offer", None) or (None, None)

    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        if job_id and character.current_room_id != room_id:
            job_id = None
        if job_id and cmd.raw_args:
            # Naming someone else means hearing them out first
            people = await jobs.get_people(session, room_id)
            person = jobs.find_person(people, cmd.raw_args)
            if person and person.id != jobs.JOBS[job_id].giver:
                job_id = None
        message = None
        if job_id:
            success, message = await jobs.accept(session, character, job_id)
            if success:
                conn.job_offer = None

    message = message or (
        "Nobody has offered you that.\n" + hint("talk to someone about a job first.")
    )
    await conn.send(message)


@registry.command("jobs")
async def cmd_jobs(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Show the current job and past ones."""
    async with get_database().session() as session:
        lines = await jobs.describe_jobs(session, conn.character_id)
    await conn.send("")
    for line in lines:
        await conn.send(line)


@registry.command("abandon")
async def cmd_abandon(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Give up the current job."""
    if await _refuse_in_combat(conn):
        return
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            await conn.send(formatter.error("Character not found."))
            return
        message = await jobs.abandon(session, character)
    await conn.send(message)


async def travel_for_job(conn: ClientConnection, terrain: str) -> bool:
    """Let the current job react to a step. Returns True if a fight started."""
    combat = get_combat_system()
    if combat.is_in_combat(conn.character_id):
        return False
    async with get_database().session() as session:
        character = await _load_character(session, conn.character_id)
        if not character:
            return False
        event = await jobs.travel(session, character, terrain, combat)

    if event.enemy:
        await announce_combat(conn, event.enemy, intro=event.message)
        return True
    if event.message:
        await conn.send("")
        await conn.send(formatter.color(event.message, Colors.YELLOW))
    return False
