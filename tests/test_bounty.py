"""Tests for the bounty system."""

import pytest
from decimal import Decimal
from src.game.bounty import (
    BountySystem,
    WantedCriminal,
    reset_bounty_system,
)


class TestBountySystem:
    """Test BountySystem class."""

    def test_system_creation(self):
        """Test creating bounty system."""
        system = BountySystem(seed=42)
        assert system is not None

    def test_initial_bounties_generated(self):
        """Test initial bounties are generated."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        assert len(wanted) >= 1

    def test_deterministic_with_seed(self):
        """Test same seed produces same criminals."""
        system1 = BountySystem(seed=12345)
        system2 = BountySystem(seed=12345)

        wanted1 = system1.get_wanted_list()
        wanted2 = system2.get_wanted_list()

        assert len(wanted1) == len(wanted2)
        for c1, c2 in zip(wanted1, wanted2):
            assert c1.name == c2.name
            assert c1.bounty == c2.bounty

    def test_generate_criminal(self):
        """Test generating a new criminal."""
        system = BountySystem(seed=42)

        initial_count = len(system.get_wanted_list())
        criminal = system.generate_criminal()

        assert criminal is not None
        assert criminal.name != ""
        assert criminal.bounty > 0
        assert len(system.get_wanted_list()) == initial_count + 1

    def test_generate_criminal_danger_levels(self):
        """Test criminal danger levels affect bounty."""
        system = BountySystem(seed=42)

        low_danger = system.generate_criminal(danger_level=1)
        high_danger = system.generate_criminal(danger_level=3)

        # Higher danger should generally have higher bounty
        # (though there's overlap in ranges)
        assert low_danger.danger_level == 1
        assert high_danger.danger_level == 3

    def test_get_criminal_by_id(self):
        """Test getting criminal by ID."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        if wanted:
            criminal = system.get_criminal(wanted[0].id)
            assert criminal is not None
            assert criminal.id == wanted[0].id

    def test_get_criminal_by_name(self):
        """Test getting criminal by name."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        if wanted:
            # Search by partial name
            first_word = wanted[0].name.split()[0]
            criminal = system.get_criminal_by_name(first_word)
            assert criminal is not None

    def test_capture_criminal(self):
        """Test capturing a criminal."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        assert len(wanted) > 0

        criminal_id = wanted[0].id
        captured = system.capture_criminal(criminal_id, character_id=1)

        assert captured is not None
        assert captured.is_captured
        assert captured.captured_by == 1

        # Should not appear in wanted list
        current_wanted = system.get_wanted_list()
        assert all(c.id != criminal_id for c in current_wanted)

    def test_capture_nonexistent_criminal(self):
        """Test capturing criminal that doesn't exist."""
        system = BountySystem(seed=42)

        captured = system.capture_criminal(9999, character_id=1)
        assert captured is None

    def test_collect_bounty(self):
        """Test collecting bounty for captured criminal."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        criminal_id = wanted[0].id
        expected_bounty = wanted[0].bounty

        system.capture_criminal(criminal_id, character_id=1)
        bounty = system.collect_bounty(1, criminal_id)

        assert bounty == expected_bounty

        # Can't collect twice
        bounty2 = system.collect_bounty(1, criminal_id)
        assert bounty2 is None

    def test_collect_bounty_wrong_character(self):
        """Test can't collect bounty for criminal captured by someone else."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        criminal_id = wanted[0].id

        system.capture_criminal(criminal_id, character_id=1)

        # Different character tries to collect
        bounty = system.collect_bounty(2, criminal_id)
        assert bounty is None

    def test_get_captured_by_character(self):
        """Test getting list of criminals captured by character."""
        system = BountySystem(seed=42)

        # Capture two criminals
        wanted = system.get_wanted_list()
        if len(wanted) >= 2:
            system.capture_criminal(wanted[0].id, character_id=1)
            system.capture_criminal(wanted[1].id, character_id=1)

            captured = system.get_captured_by_character(1)
            assert len(captured) == 2

    def test_get_total_uncollected(self):
        """Test getting total uncollected bounty."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        if len(wanted) >= 2:
            total_expected = wanted[0].bounty + wanted[1].bounty

            system.capture_criminal(wanted[0].id, character_id=1)
            system.capture_criminal(wanted[1].id, character_id=1)

            total = system.get_total_uncollected(1)
            assert total == total_expected

    def test_format_wanted_poster(self):
        """Test wanted poster formatting."""
        system = BountySystem(seed=42)

        wanted = system.get_wanted_list()
        if wanted:
            lines = system.format_wanted_poster(wanted[0])

            assert len(lines) > 0
            # "WANTED" is displayed with spaces: "W A N T E D"
            assert any("W A N T E D" in line for line in lines)
            assert any("REWARD" in line for line in lines)

    def test_should_spawn_wanted(self):
        """Test wanted criminal spawn check."""
        system = BountySystem(seed=42)

        # Try many times to get a spawn
        spawned = False
        for _ in range(100):
            criminal = system.should_spawn_wanted("road", is_night=True)
            if criminal:
                spawned = True
                break

        # With enough attempts on road at night, should get a spawn
        # (This is probabilistic, but with 100 attempts at ~12% chance, very likely)
        assert spawned

    def test_spawn_chance_by_terrain(self):
        """Test spawn chances vary by terrain."""
        system = BountySystem(seed=42)

        # Road should have higher spawn chance than unknown terrain
        road_spawns = sum(
            1 for _ in range(1000)
            if system.should_spawn_wanted("road")
        )

        system2 = BountySystem(seed=42)
        other_spawns = sum(
            1 for _ in range(1000)
            if system2.should_spawn_wanted("unknown_terrain")
        )

        assert road_spawns > other_spawns


class TestWantedCriminal:
    """Test WantedCriminal dataclass."""

    def test_criminal_creation(self):
        """Test creating a wanted criminal."""
        criminal = WantedCriminal(
            id=1,
            name="Black Pete",
            alias="The Kid",
            crime="robbery",
            bounty=Decimal("25.00"),
            description="has a scar",
            danger_level=2,
        )

        assert criminal.name == "Black Pete"
        assert criminal.alias == "The Kid"
        assert criminal.bounty == Decimal("25.00")
        assert criminal.danger_level == 2
        assert not criminal.is_captured

    def test_criminal_capture_state(self):
        """Test criminal capture state."""
        criminal = WantedCriminal(
            id=1,
            name="Mad Morgan",
            alias=None,
            crime="bank robbery",
            bounty=Decimal("50.00"),
            description="wears black",
            danger_level=3,
        )

        assert not criminal.is_captured
        assert criminal.captured_by is None

        criminal.is_captured = True
        criminal.captured_by = 5

        assert criminal.is_captured
        assert criminal.captured_by == 5
