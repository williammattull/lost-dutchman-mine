"""Talking to Zeke Tuttle. What he says is in src/game/zeke.py."""

import random
from typing import List

from src.database.connection import get_database
from src.database.models import Character
from src.game import claim, jobs, zeke
from src.game.hints import hint
from src.game.status_effects import StatusEffectType, get_status_system
from src.game.zeke import Speech
from src.server.command_parser import ParsedCommand, registry
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter

PAUSE_SECONDS = 5  # Between the parts of his first speech


async def talk(conn: ClientConnection, topic: str = "") -> None:
    """Talk to Zeke, or ask him about something."""
    words = zeke.words_of(topic)
    if words:
        speech = await _answer(conn, topic, words)
        if speech is not zeke.UNKNOWN or not words & zeke.ADVICE_WORDS:
            await _say(conn, speech)
            return

    async with get_database().session() as session:
        character = await session.get(Character, conn.character_id)
        poisoned = get_status_system().has_effect(character.id, StatusEffectType.POISONED)
        speech = await zeke.advise(session, character, poisoned)
        introduce = not character.met_zeke and not (speech and speech.urgent)
        if introduce and await claim.has_won(session, character.id):
            character.met_zeke = True
            introduce = False
        is_new = introduce and await zeke.is_new(session, character)

    if introduce:
        await _introduce(conn, is_new)
    elif speech and (speech.urgent or speech.key != getattr(conn, "zeke_advice", None)):
        conn.zeke_advice = speech.key
        await _say(conn, speech)
    else:
        conn.zeke_advice = None  # Next time, back to the advice
        await _say(conn, Speech([_next(conn, "tale", zeke.TALES)]))


async def _answer(conn: ClientConnection, topic: str, words: set) -> Speech:
    if words & zeke.STORY_WORDS:
        return Speech([_next(conn, "tale", zeke.TALES)])
    speech = zeke.answer(topic)
    if speech.key == "gertrude":
        return Speech([_next(conn, "gertrude", zeke.GERTRUDE_TALES)])
    if speech is not zeke.UNKNOWN:
        return speech
    async with get_database().session() as session:
        character = await session.get(Character, conn.character_id)
        if words & zeke.PARCEL_WORDS:
            return await zeke.parcel_path(session, character)
        if words & zeke.RIVER_WORDS:
            return await zeke.river_path(session, character)
    return speech


def _next(conn: ClientConnection, kind: str, stories: List[str]) -> str:
    """The next story, starting anywhere and never repeating the last one."""
    attribute = f"zeke_{kind}"
    last = getattr(conn, attribute, None)
    index = random.randrange(len(stories)) if last is None else (last + 1) % len(stories)
    setattr(conn, attribute, index)
    return stories[index]


async def _introduce(conn: ClientConnection, is_new: bool) -> None:
    """The first meeting, told in parts. Typing anything hurries him along."""
    parts = zeke.first_meeting(is_new)
    hurried = False
    await conn.send("")
    for number, part in enumerate(parts, start=1):
        await conn.send(formatter.wrap(part))
        await conn.send("")
        if number == 1:
            await conn.send(hint("he takes his time. Press Enter to hurry him along."))
            await conn.send("")
        if not hurried and number < len(parts):
            hurried = await conn.wait_for_interrupt(PAUSE_SECONDS)
            if hurried and conn.queued_line is None:
                return  # Hung up, so he'll start again next time
    await conn.send(zeke.CHOOSE)

    async with get_database().session() as session:
        (await session.get(Character, conn.character_id)).met_zeke = True


async def _say(conn: ClientConnection, speech: Speech) -> None:
    await conn.send("")
    for number, paragraph in enumerate(speech.paragraphs):
        if number:
            await conn.send("")
        await conn.send(formatter.wrap(paragraph))
    if speech.suggestion:
        await conn.send(speech.suggestion)


async def _choose(conn: ClientConnection, cmd: ParsedCommand, path) -> None:
    async with get_database().session() as session:
        character = await session.get(Character, conn.character_id)
        speech = None
        if character.current_room_id == jobs.BOARD_ROOM_ID:
            speech = await path(session, character)
    if speech:
        await _say(conn, speech)
    else:
        await conn.send(hint(
            f"Zeke Tuttle, by the notice board in the Town Square, knows about the {cmd.verb}."))


@registry.command("river")
async def cmd_river(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Answer Zeke's question: start by panning for gold."""
    await _choose(conn, cmd, zeke.river_path)


@registry.command("parcel")
async def cmd_parcel(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Answer Zeke's question: start with a delivery."""
    await _choose(conn, cmd, zeke.parcel_path)
