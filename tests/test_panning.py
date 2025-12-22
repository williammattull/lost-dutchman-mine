"""Tests for the gold panning system."""

import pytest
from decimal import Decimal
from src.activities.panning import (
    PanningSystem,
    PanningResult,
    GoldQuality,
)


class TestPanningSystem:
    """Test PanningSystem class."""

    def test_system_creation(self):
        """Test creating panning system."""
        system = PanningSystem(seed=42)
        assert system is not None

    def test_deterministic_with_seed(self):
        """Test same seed produces same results."""
        system1 = PanningSystem(seed=12345)
        system2 = PanningSystem(seed=12345)

        # Mock character class for testing
        class MockCharacter:
            fatigue = 0

        char1 = MockCharacter()
        char2 = MockCharacter()

        # Both should produce same quality sequence
        qualities1 = [system1._roll_quality() for _ in range(10)]
        qualities2 = [system2._roll_quality() for _ in range(10)]
        assert qualities1 == qualities2

    def test_roll_quality_distribution(self):
        """Test quality distribution is reasonable."""
        system = PanningSystem(seed=42)

        # Roll many times and check distribution
        results = [system._roll_quality() for _ in range(1000)]

        dust_count = results.count(GoldQuality.DUST) + results.count(GoldQuality.FLAKES)
        nugget_count = results.count(GoldQuality.NUGGET) + results.count(GoldQuality.LARGE_NUGGET)

        # Dust should be much more common than nuggets
        assert dust_count > nugget_count * 3

    def test_fatigue_cost(self):
        """Test fatigue is applied correctly."""
        assert PanningSystem.FATIGUE_PER_PAN == 3

    def test_gold_item_ids(self):
        """Test gold item IDs are correct."""
        system = PanningSystem()
        assert system.GOLD_DUST_ID == 51
        assert system.GOLD_NUGGET_ID == 50
        assert system.GOLD_PAN_ID == 1

    def test_quality_items_mapping(self):
        """Test quality to item mapping."""
        system = PanningSystem()

        # Check that all qualities map to valid items
        for quality in GoldQuality:
            item_id, qty = system.QUALITY_ITEMS[quality]
            assert item_id in (50, 51)  # Gold nugget or dust
            assert qty >= 1

    def test_success_message_contains_quantity(self):
        """Test success message includes quantity when > 1."""
        system = PanningSystem(seed=42)

        # Test with quantity > 1
        msg = system._get_success_message(GoldQuality.FLAKES, 2)
        assert "(x2)" in msg

        # Test with quantity == 1
        msg = system._get_success_message(GoldQuality.DUST, 1)
        assert "(x" not in msg

    def test_location_bonus_range(self):
        """Test location bonuses are reasonable."""
        system = PanningSystem()

        for terrain, bonus in system.LOCATION_BONUSES.items():
            assert -0.5 <= bonus <= 0.5


class TestGoldQuality:
    """Test GoldQuality enum."""

    def test_all_qualities_have_values(self):
        """Test all qualities have string values."""
        for quality in GoldQuality:
            assert isinstance(quality.value, str)

    def test_quality_values_unique(self):
        """Test quality values are unique."""
        values = [q.value for q in GoldQuality]
        assert len(values) == len(set(values))


class TestPanningResult:
    """Test PanningResult dataclass."""

    def test_result_creation(self):
        """Test creating a panning result."""
        result = PanningResult(
            success=True,
            gold_quality=GoldQuality.NUGGET,
            quantity=1,
            message="Found gold!",
            fatigue_cost=3,
        )
        assert result.success is True
        assert result.gold_quality == GoldQuality.NUGGET
        assert result.quantity == 1
        assert result.fatigue_cost == 3

    def test_failed_result(self):
        """Test failed panning result."""
        result = PanningResult(
            success=False,
            message="Nothing found",
            fatigue_cost=3,
        )
        assert result.success is False
        assert result.gold_quality is None
        assert result.quantity == 0
