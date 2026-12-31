"""Zeke Tuttle: his first speech, his advice, and whether it's true."""

import re
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path

import pytest

import src.server.game_loop  # noqa: F401  (registers every command)
from src.commands import basic, inventory, jobs as job_commands, zeke as zeke_commands
from src.database.models import (
    Character, CharacterInventory, CharacterJob, ItemDefinition, NpcDefinition, Player, Room,
    RoomNpc,
)
from src.game import claim, jobs, quest, rest, zeke
from src.game.death import DEATH_GOLD_LOSS_RATE, apply_death
from src.game.status_effects import get_status_system, reset_status_system
from src.server.command_parser import registry

SEED_SQL = (Path(__file__).parent.parent / "scripts" / "init_db.sql").read_text()
SQUARE, SALOON = 1, 2
CANTEEN, JERKY = 10, 30


class Pilgrim:
    """A player who types commands and records what comes back."""
    character_id = 1

    def __init__(self, session):
        self.session = session
        self.sent = []
        self.waits = 0
        self.interrupts = []  # What gets typed during each pause; nothing after that
        self.queued_line = None

    async def send(self, message, newline=True):
        self.sent.append(message)

    async def wait_for_interrupt(self, seconds):
        self.waits += 1
        if not self.interrupts:
            return False
        self.queued_line = self.interrupts.pop(0)
        return True

    async def type(self, line):
        self.sent = []
        assert await registry.execute(self, line)
        return " ".join("\n".join(self.sent).split())

    async def character(self):
        return await self.session.get(Character, 1)

    async def become(self, **stats):
        character = await self.character()
        for name, value in stats.items():
            setattr(character, name, value)
        await self.session.commit()

    async def give(self, *item_ids, **details):
        for item_id in item_ids:
            self.session.add(CharacterInventory(
                character_id=1, item_definition_id=item_id, quantity=1, **details))
        await self.session.commit()

    async def lose(self, item_id):
        for row in await self.session.run_sync(lambda s: s.query(CharacterInventory).filter_by(
                item_definition_id=item_id).all()):
            await self.session.delete(row)
        await self.session.commit()


@pytest.fixture
async def pilgrim(db_session, monkeypatch):
    """Someone new in the Town Square, with Zeke on his bucket."""
    reset_status_system()
    db_session.add_all([
        Room(id=SQUARE, name="Town Square", description="d", room_type="town"),
        Room(id=SALOON, name="Saloon", description="d", room_type="town"),
        ItemDefinition(id=zeke.PAN, name="Gold Pan", category="tool"),
        ItemDefinition(id=zeke.PICKAXE, name="Pickaxe", category="tool",
                       base_price=Decimal("30.00")),
        ItemDefinition(id=zeke.LANTERN, name="Lantern", category="tool",
                       base_price=Decimal("6.00")),
        ItemDefinition(id=CANTEEN, name="Canteen", category="container"),
        ItemDefinition(id=JERKY, name="Beef Jerky", category="food", hunger_restore=15),
        ItemDefinition(id=zeke.BANDAGES, name="Bandages", category="misc"),
        ItemDefinition(id=zeke.ANTIVENOM, name="Antivenom", category="misc"),
        ItemDefinition(id=claim.DEED_ID, name="Deed", category="misc"),
        *(ItemDefinition(id=i, name=f"Map Piece {i}", category="misc") for i in quest.ALL_PIECES),
        NpcDefinition(id=jobs.ZEKE, name="Zeke Tuttle", npc_type="friendly",
                      description="A sun-cured old man."),
        NpcDefinition(id=jobs.JAKE, name="Bartender Jake", npc_type="friendly"),
        RoomNpc(room_id=SQUARE, npc_definition_id=jobs.ZEKE, is_alive=True),
        RoomNpc(room_id=SALOON, npc_definition_id=jobs.JAKE, is_alive=True),
        Player(id=1, username="alice", password_hash="x"),
        Character(id=1, player_id=1, name="Alice", money=Decimal("50.00"),
                  current_room_id=SQUARE),
    ])
    await db_session.commit()

    class FakeDatabase:
        @asynccontextmanager
        async def session(self):
            yield db_session
            await db_session.commit()

    for module in (basic, inventory, job_commands, zeke_commands):
        monkeypatch.setattr(module, "get_database", FakeDatabase)
    pilgrim = Pilgrim(db_session)
    await pilgrim.give(CANTEEN, JERKY)
    yield pilgrim
    reset_status_system()


@pytest.fixture
async def regular(pilgrim):
    """Someone who has met Zeke and has a pan, so isn't new."""
    await pilgrim.give(zeke.PAN)
    await pilgrim.become(met_zeke=True, money=Decimal("10.00"))
    return pilgrim


# --- The first meeting -----------------------------------------------------


async def test_first_meeting_is_told_in_order_and_only_once(pilgrim):
    text = await pilgrim.type("talk zeke")
    places = [text.index(part) for part in (
        "She's out.", "Don't fib", "coming ever since", "torn in four",
        "Fill your canteen", "Which'll it be?", "(try typing: RIVER or PARCEL)",
    )]
    assert places == sorted(places)
    assert pilgrim.waits == 5

    again = await pilgrim.type("talk zeke")
    assert "torn in four" not in again and "RIVER or PARCEL" in again
    assert pilgrim.waits == 5


async def test_typing_hurries_him_and_is_kept(pilgrim):
    pilgrim.interrupts = ["river"]
    text = await pilgrim.type("talk zeke")
    assert "Which'll it be?" in text and "Fill your canteen" in text
    assert pilgrim.waits == 1
    assert pilgrim.queued_line == "river"  # The game loop runs this next


async def test_hanging_up_midway_means_hearing_it_again(pilgrim):
    pilgrim.interrupts = [None]
    assert "Which'll it be?" not in await pilgrim.type("talk zeke")
    assert "She's out." in await pilgrim.type("talk zeke")


async def test_the_dying_get_help_before_a_speech(pilgrim):
    await pilgrim.become(thirst=5)
    text = await pilgrim.type("talk zeke")
    assert "(try typing: DRINK)" in text and "torn in four" not in text
    await pilgrim.become(thirst=100)
    assert "torn in four" in await pilgrim.type("talk zeke")


async def test_old_hands_and_winners_are_not_called_new(pilgrim, monkeypatch):
    await pilgrim.give(zeke.PAN)
    text = await pilgrim.type("talk zeke")
    assert "walking past me" in text and "New!" not in text

    await pilgrim.become(met_zeke=False)

    async def won(session, character_id):
        return True

    monkeypatch.setattr(claim, "has_won", won)
    text = await pilgrim.type("talk zeke")
    assert "owner of the Lost Dutchman" in text and "torn in four" not in text


# --- The two paths ---------------------------------------------------------


async def test_both_paths(pilgrim):
    assert "Buy a pan" in await pilgrim.type("river")
    assert "Buy a pan" in await pilgrim.type("ask zeke about the river")
    assert "Ask him about his parcel" in await pilgrim.type("parcel")
    await pilgrim.give(zeke.PAN)
    assert "got the pan already" in await pilgrim.type("river")

    pilgrim.session.add(CharacterJob(character_id=1, job_id="parcel", status=jobs.ACTIVE,
                                     progress=0, times_done=0))
    await pilgrim.session.commit()
    assert "Take the parcel to Doc Morrison" in await pilgrim.type("parcel")

    await pilgrim.become(current_room_id=SALOON)
    assert "by the notice board in the Town Square" in await pilgrim.type("river")


# --- The oracle ------------------------------------------------------------


async def test_most_pressing_advice_comes_first(regular):
    """Each problem is added on top of the ones before, and must win."""
    async def job():
        regular.session.add(CharacterJob(character_id=1, job_id="bandits", status=jobs.ACTIVE,
                                         progress=1, times_done=0))
        await regular.session.commit()

    async def expect(text):
        regular.zeke_advice = None
        assert text in await regular.type("talk zeke")

    await regular.become(money=Decimal("36.00"))
    await expect("go digging")
    await regular.give(quest.PIECE_SW)
    await expect("Miss Wells")
    await regular.give(*(quest.ALL_PIECES - {quest.PIECE_SW, quest.PIECE_NW}))
    await expect("holding out")
    await regular.give(quest.PIECE_NW)
    await expect("Buy a deed")
    await regular.give(claim.DEED_ID)
    await expect("(try typing: READ MAP)")
    await regular.become(money=Decimal("100.00"))
    await expect("the bank")
    await job()
    await expect("Beat 3 bandits in the desert (1 so far)")
    await regular.lose(CANTEEN)
    await expect("Where's your canteen?")
    await regular.give(CANTEEN, water=0)
    await expect("(try typing: FILL)")
    await regular.become(fatigue=80)
    await expect("bed in the Saloon for $5")
    await regular.become(claim_staked=True)
    await expect("stand up")
    await regular.become(hunger=40)
    await expect("(try typing: EAT BEEF JERKY)")
    await regular.become(thirst=40)
    await expect("(try typing: FILL)")
    await regular.become(health=30)
    await expect("Doc Morrison sells tonics")
    await regular.give(zeke.BANDAGES)
    await expect("(try typing: USE BANDAGES)")
    get_status_system().apply_poison(1)
    await expect("That's poison")
    await regular.give(zeke.ANTIVENOM)
    await expect("(try typing: CURE POISON)")


async def test_urgent_advice_repeats_and_the_rest_takes_turns_with_stories(regular):
    await regular.become(fatigue=80)
    assert await regular.type("talk zeke") == await regular.type("talk zeke")

    await regular.become(fatigue=0, money=Decimal("200.00"))
    assert "You jingle" in await regular.type("talk zeke")
    assert "You jingle" not in await regular.type("talk zeke")
    assert "You jingle" in await regular.type("talk zeke")


async def test_stories_never_repeat_back_to_back(regular):
    told = [await regular.type("talk zeke") for _ in zeke.TALES]
    assert len(set(told)) == len(zeke.TALES)
    about_her = [await regular.type("ask zeke about gertrude") for _ in zeke.GERTRUDE_TALES]
    assert len(set(about_her)) == len(zeke.GERTRUDE_TALES)


async def test_broke_and_tired_is_sent_to_camp(regular):
    await regular.become(fatigue=80, money=Decimal("4.99"))
    assert "Make camp" in await regular.type("talk zeke")


async def test_dying_makes_you_a_neighbor(regular):
    await regular.become(claim_staked=True)
    assert "Now, pilgrim!" in await regular.type("talk zeke")
    character = await regular.character()
    apply_death(character)
    assert character.deaths == 1
    await regular.become(claim_staked=True, health=100, hunger=100, thirst=100,
                         current_room_id=SQUARE)
    assert "Now, neighbor!" in await regular.type("talk zeke")


# --- Questions -------------------------------------------------------------


@pytest.mark.parametrize("question, reply", [
    ("ask zeke about water", "Fill your canteen"),
    ("ask zeke about the board", "Paper talks, people tell."),
    ("ask Zeke Tuttle about the BOARD?", "Paper talks, people tell."),
    ("ask about the legend", "Don't fib"),
    ("ask zeke about the dutchman's mine", "Don't fib"),
    ("ask zeke about the map", "torn in four"),
    ("ask zeke where is the map", "torn in four"),
    ("ask zeke about the mine", "I told a man once"),
    ("ask zeke where is the lost dutchman mine", "I told a man once"),
    ("ask zeke how do i find the mine", "I told a man once"),
    ("ask zeke about mines", "want a pickaxe"),
    ("ask zeke about caves", "want a pickaxe"),
    ("ask zeke about slim", "Those are good boots"),
    ("ask zeke about the red rags", "Those are good boots"),
    ("ask zeke about red", "laughs at my jokes"),
    ("ask zeke about mr smith", "couldn't look at"),
    ("ask zeke about miss wells", "calls them corrections"),
    ("ask zeke is it true", "It was a Tuesday."),
    ("ask zeke about railroads", "Gertrude's looking"),
    ("ask zeke for advice", "Same two ways to start"),
    ("talk to zeke about selling ore", "Assay Office"),
    ("examine zeke", "sun-cured old man"),
])
async def test_questions(pilgrim, question, reply):
    await pilgrim.become(met_zeke=True)
    assert reply in await pilgrim.type(question)


def test_every_topic_he_offers_has_an_answer():
    offered = zeke.TOPICS.replace(", or anyone in town", "").split(", ")
    for topic in offered:
        assert zeke.answer(topic) is not zeke.UNKNOWN or zeke.words_of(topic) & zeke.RIVER_WORDS


async def test_others_can_be_asked_too(pilgrim):
    await pilgrim.become(current_room_id=SALOON)
    assert "FISH" not in await pilgrim.type("ask zeke about water")
    assert "3 raw fish" in await pilgrim.type("ask jake about fish")


async def test_the_square_points_to_him(pilgrim):
    assert "You see: Zeke Tuttle (try typing: TALK ZEKE)" in await pilgrim.type("look")
    assert "can explain how the board works" in await pilgrim.type("read board")
    await pilgrim.become(met_zeke=True)
    assert "can explain how the board works" not in await pilgrim.type("read board")


# --- His advice is never wrong ---------------------------------------------


def seeded_exits():
    section = SEED_SQL.split("-- ROOM EXITS")[1].split("-- ITEM DEFINITIONS")[0]
    return {(int(a), d): int(b)
            for a, b, d in re.findall(r"\((\d+), (\d+), '([a-z ]+)'\)", section)}


def test_every_route_he_gives_leads_there():
    exits = seeded_exits()
    for destination, steps in zeke.ROUTES.items():
        room = SQUARE
        for step in steps:
            room = exits[(room, step)]
        assert room == destination
    assert zeke.way_to(zeke.DOC) == "east, then north twice, then east twice, then south"


def test_the_facts_in_his_lines_match_the_game():
    assert DEATH_GOLD_LOSS_RATE == Decimal("0.25")  # "a quarter of your purse"
    assert rest.REST_COST == int(rest.REST_COST)  # He quotes whole dollars
    assert rest.REST_ROOM_ID == zeke.SALOON
    assert claim.ASSAY_OFFICE_ROOM_ID == zeke.ASSAY
    assert quest.GAZETTE_ROOM_ID == zeke.GAZETTE
    for item_id, name in ((zeke.PAN, "Gold Pan"), (zeke.PICKAXE, "Pickaxe"),
                          (zeke.LANTERN, "Lantern"), (zeke.POLE, "Fishing Pole"),
                          (zeke.BANDAGES, "Bandages"), (zeke.ANTIVENOM, "Antivenom")):
        assert f"({item_id}, '{name}'" in SEED_SQL


def test_he_never_names_a_trap_or_gives_away_the_mine():
    everything = " ".join(
        [*zeke.first_meeting(True), *zeke.TALES, *zeke.GERTRUDE_TALES, *zeke.SECRET.paragraphs]
        + [p for _, speech in zeke.ANSWERS for p in speech.paragraphs]).lower()
    for word in ("trap", "ambush", "slim", "smith", "red rags"):
        assert word not in everything
