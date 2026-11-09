"""Tests for panning spots wearing out and recovering."""

from decimal import Decimal

import pytest

from src.activities.panning import PanningSystem
from src.database.models import Character, Player

SPOT = (25, 40)


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def panning(clock):
    return PanningSystem(seed=1, clock=clock)


@pytest.fixture
async def character(db_session):
    db_session.add(Player(id=1, username="tester", password_hash="x"))
    char = Character(id=1, player_id=1, name="Tester", fatigue=0, money=Decimal("0"))
    db_session.add(char)
    await db_session.commit()
    return char


class TestWear:
    def test_fresh_spot_has_no_wear(self, panning):
        assert panning.get_wear(SPOT) == 0.0
        assert panning.success_chance_at(0.6, SPOT) == pytest.approx(0.6)

    def test_each_pan_lowers_success_by_five_points(self, panning):
        panning._add_wear(SPOT)
        assert panning.success_chance_at(0.6, SPOT) == pytest.approx(0.55)
        panning._add_wear(SPOT)
        assert panning.success_chance_at(0.6, SPOT) == pytest.approx(0.50)

    def test_success_never_drops_below_the_floor(self, panning):
        for _ in range(50):
            panning._add_wear(SPOT)
        assert panning.success_chance_at(0.6, SPOT) == PanningSystem.MIN_SUCCESS_RATE

    def test_spots_are_independent(self, panning):
        panning._add_wear(SPOT)
        assert panning.get_wear((26, 40)) == 0.0

    def test_wear_is_shared_between_players(self, panning):
        """One system tracks every player, so crowding a spot hurts everyone."""
        panning._add_wear(SPOT)
        panning._add_wear(SPOT)
        assert panning.get_wear(SPOT) == 2.0

    def test_unknown_spot_is_never_worn(self, panning):
        assert panning._add_wear(None) == 0.0
        assert panning.get_wear(None) == 0.0


class TestRecovery:
    def test_wear_fades_over_time(self, panning, clock):
        for _ in range(4):
            panning._add_wear(SPOT)

        clock.advance(PanningSystem.RECOVERY_SECONDS_PER_WEAR * 2)

        assert panning.get_wear(SPOT) == pytest.approx(2.0)

    def test_fully_recovered_spot_is_forgotten(self, panning, clock):
        panning._add_wear(SPOT)

        clock.advance(PanningSystem.RECOVERY_SECONDS_PER_WEAR * 5)

        assert panning.get_wear(SPOT) == 0.0
        assert SPOT not in panning._spot_wear

    def test_recovery_counts_from_the_last_pan(self, panning, clock):
        panning._add_wear(SPOT)
        clock.advance(30)  # 1.0 - 0.5 recovered = 0.5
        panning._add_wear(SPOT)  # 0.5 + 1 = 1.5, timestamped now
        clock.advance(60)  # one more wear recovered

        assert panning.get_wear(SPOT) == pytest.approx(0.5)


class TestPanningCommandPath:
    async def test_pan_wears_the_spot_and_flags_it(self, panning, db_session, character):
        results = []
        for _ in range(3):
            results.append(
                await panning.pan_for_gold(db_session, character, "river", *SPOT)
            )

        assert panning.get_wear(SPOT) == 3.0
        assert [r.spot_picked_over for r in results] == [False, False, True]

    async def test_failed_pans_wear_the_spot_too(self, db_session, character, clock):
        panning = PanningSystem(seed=1, clock=clock)
        panning.BASE_SUCCESS_RATE = 0.0  # always miss (floor applies after wear)

        for _ in range(2):
            await panning.pan_for_gold(db_session, character, "river", *SPOT)

        assert panning.get_wear(SPOT) == 2.0

    async def test_room_id_is_used_when_there_are_no_coordinates(
        self, panning, db_session, character
    ):
        await panning.pan_for_gold(db_session, character, "river", spot_id=77)

        assert panning.get_wear(77) == 1.0
        assert panning.get_wear(SPOT) == 0.0

    async def test_pan_still_costs_fatigue(self, panning, db_session, character):
        await panning.pan_for_gold(db_session, character, "river", *SPOT)

        assert character.fatigue == PanningSystem.FATIGUE_PER_PAN


class TestEconomics:
    """Depletion should reward moving on, without making panning worthless."""

    SUCCESS = PanningSystem.BASE_SUCCESS_RATE
    PER_FIND = 8.0  # roughly the expected value of a find at current prices
    FATIGUE_PER_MOVE = 3  # river terrain

    def income(self, pans_per_spot, total_pans):
        """Expected income when working each spot `pans_per_spot` times then moving."""
        total, wear, done = 0.0, 0, 0
        while done < total_pans:
            if wear == pans_per_spot:
                wear = 0
            chance = max(
                PanningSystem.MIN_SUCCESS_RATE,
                self.SUCCESS - wear * PanningSystem.SUCCESS_PENALTY_PER_WEAR,
            )
            total += chance * self.PER_FIND
            wear += 1
            done += 1
        return total

    def per_fatigue(self, pans_per_spot, total_pans=30):
        moves = total_pans // pans_per_spot - 1
        fatigue = total_pans * PanningSystem.FATIGUE_PER_PAN + moves * self.FATIGUE_PER_MOVE
        return self.income(pans_per_spot, total_pans) / fatigue

    def test_camping_one_spot_pays_far_less_than_moving_on(self):
        assert self.per_fatigue(5) > self.per_fatigue(30) * 1.5

    def test_moving_on_still_costs_something_versus_a_fresh_spot(self):
        fresh = self.SUCCESS * self.PER_FIND / PanningSystem.FATIGUE_PER_PAN
        assert 0.55 * fresh < self.per_fatigue(5) < 0.95 * fresh

    def test_best_strategy_is_to_move_after_a_few_pans(self):
        best = max(range(2, 16), key=self.per_fatigue)
        assert 3 <= best <= 8
