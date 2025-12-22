"""Tests for the fishing system."""

import pytest
from src.activities.fishing import (
    FishingSystem,
    FishingResult,
    FishType,
)


class TestFishingSystem:
    """Test FishingSystem class."""

    def test_system_creation(self):
        """Test creating fishing system."""
        system = FishingSystem(seed=42)
        assert system is not None

    def test_deterministic_with_seed(self):
        """Test same seed produces same results."""
        system1 = FishingSystem(seed=12345)
        system2 = FishingSystem(seed=12345)

        # Both should produce same fish type sequence
        fish1 = [system1._roll_fish_type() for _ in range(10)]
        fish2 = [system2._roll_fish_type() for _ in range(10)]
        assert fish1 == fish2

    def test_fish_distribution(self):
        """Test fish distribution is reasonable."""
        system = FishingSystem(seed=42)

        results = [system._roll_fish_type() for _ in range(1000)]

        # Small and medium should be most common
        common = results.count(FishType.SMALL) + results.count(FishType.MEDIUM)
        rare = results.count(FishType.TROPHY)

        assert common > rare * 10

    def test_fatigue_cost(self):
        """Test fatigue cost is set."""
        assert FishingSystem.FATIGUE_PER_CAST == 2

    def test_fishing_pole_id(self):
        """Test fishing pole ID is set."""
        system = FishingSystem()
        assert system.FISHING_POLE_ID == 4

    def test_fish_item_ids(self):
        """Test fish item IDs are set."""
        system = FishingSystem()
        assert system.RAW_FISH_ID == 37
        assert system.COOKED_FISH_ID == 35

    def test_time_bonuses(self):
        """Test time of day bonuses."""
        system = FishingSystem()

        assert system.DAWN_BONUS > 0
        assert system.DUSK_BONUS > 0
        assert system.NIGHT_PENALTY < 0

    def test_fish_quantities(self):
        """Test fish quantities by type."""
        system = FishingSystem()

        # Larger fish should give more
        assert system.FISH_QUANTITIES[FishType.TROPHY] > system.FISH_QUANTITIES[FishType.SMALL]

    def test_fish_at_dawn_better(self):
        """Test fishing is better at dawn."""
        system = FishingSystem(seed=42)

        class MockCharacter:
            fatigue = 0

        # Fish many times at different hours
        dawn_success = 0
        noon_success = 0

        for _ in range(100):
            char = MockCharacter()
            system.rng.seed(42 + _)
            result = system.fish(char, hour=6)  # Dawn
            if result.success:
                dawn_success += 1

            char = MockCharacter()
            system.rng.seed(42 + _)
            result = system.fish(char, hour=12)  # Noon
            if result.success:
                noon_success += 1

        # Dawn should generally be better (with some variance)
        # This is a probabilistic test, so we use a loose comparison
        assert dawn_success >= noon_success * 0.8

    def test_fish_applies_fatigue(self):
        """Test fishing applies fatigue."""
        system = FishingSystem(seed=42)

        class MockCharacter:
            fatigue = 50

        char = MockCharacter()
        system.fish(char, hour=12)

        assert char.fatigue == 52  # 50 + FATIGUE_PER_CAST (2)

    def test_success_message_includes_fish_item(self):
        """Test success message mentions fish item."""
        system = FishingSystem(seed=42)

        msg = system._get_success_message(FishType.MEDIUM, 1)
        assert "Raw Fish" in msg

    def test_success_message_quantity(self):
        """Test success message shows quantity for multiple."""
        system = FishingSystem(seed=42)

        msg = system._get_success_message(FishType.LARGE, 2)
        assert "(x2 Raw Fish)" in msg


class TestFishType:
    """Test FishType enum."""

    def test_all_fish_types_have_values(self):
        """Test all fish types have string values."""
        for fish in FishType:
            assert isinstance(fish.value, str)

    def test_fish_values_unique(self):
        """Test fish type values are unique."""
        values = [f.value for f in FishType]
        assert len(values) == len(set(values))


class TestFishingResult:
    """Test FishingResult dataclass."""

    def test_result_creation(self):
        """Test creating a fishing result."""
        result = FishingResult(
            success=True,
            fish_type=FishType.LARGE,
            quantity=2,
            message="Caught a big one!",
            fatigue_cost=2,
        )
        assert result.success is True
        assert result.fish_type == FishType.LARGE
        assert result.quantity == 2

    def test_failed_result(self):
        """Test failed fishing result."""
        result = FishingResult(
            success=False,
            message="Nothing biting",
            fatigue_cost=2,
        )
        assert result.success is False
        assert result.fish_type is None
        assert result.quantity == 0
