"""Tests for the mining system."""

import pytest
from src.activities.mining import (
    MiningSystem,
    MiningResult,
    OreType,
)


class TestMiningSystem:
    """Test MiningSystem class."""

    def test_system_creation(self):
        """Test creating mining system."""
        system = MiningSystem(seed=42)
        assert system is not None

    def test_deterministic_with_seed(self):
        """Test same seed produces same results."""
        system1 = MiningSystem(seed=12345)
        system2 = MiningSystem(seed=12345)

        # Both should produce same ore type sequence
        ores1 = [system1._roll_ore_type(system1.NORMAL_ORE_CHANCES) for _ in range(10)]
        ores2 = [system2._roll_ore_type(system2.NORMAL_ORE_CHANCES) for _ in range(10)]
        assert ores1 == ores2

    def test_ore_distribution_normal(self):
        """Test normal ore distribution is reasonable."""
        system = MiningSystem(seed=42)

        results = [system._roll_ore_type(system.NORMAL_ORE_CHANCES) for _ in range(1000)]

        # Copper should be most common, gold nuggets the rarest
        counts = {ore: results.count(ore) for ore in set(results)}
        assert max(counts, key=counts.get) == OreType.COPPER
        assert min(counts, key=counts.get) == OreType.GOLD_NUGGET
        assert counts[OreType.COPPER] > counts[OreType.GOLD_NUGGET] * 3

    def test_ore_distribution_lost_dutchman(self):
        """Test Lost Dutchman Mine has better gold chances."""
        system = MiningSystem(seed=42)

        normal_results = [system._roll_ore_type(system.NORMAL_ORE_CHANCES) for _ in range(1000)]
        ld_results = [system._roll_ore_type(system.LOST_DUTCHMAN_ORE_CHANCES) for _ in range(1000)]

        # Count gold in each
        normal_gold = normal_results.count(OreType.GOLD_ORE) + normal_results.count(OreType.GOLD_NUGGET)
        ld_gold = ld_results.count(OreType.GOLD_ORE) + ld_results.count(OreType.GOLD_NUGGET)

        # Lost Dutchman should have much more gold
        assert ld_gold > normal_gold * 3

    def test_cave_in_chance(self):
        """Test cave-in happens at expected rate."""
        system = MiningSystem(seed=42)

        cave_ins = sum(1 for _ in range(1000) if system._check_cave_in())

        # Should be around 50 (5% of 1000)
        assert 20 < cave_ins < 100

    def test_fatigue_cost(self):
        """Test fatigue cost is set."""
        assert MiningSystem.FATIGUE_PER_MINE == 5

    def test_ore_item_ids(self):
        """Test ore item IDs are correct."""
        system = MiningSystem()

        assert system.ORE_ITEMS[OreType.COPPER] == 54
        assert system.ORE_ITEMS[OreType.SILVER] == 53
        assert system.ORE_ITEMS[OreType.GOLD_NUGGET] == 50

    def test_pickaxe_required(self):
        """Test pickaxe ID is set."""
        system = MiningSystem()
        assert system.PICKAXE_ID == 2

    def test_lantern_required(self):
        """Test lantern ID is set."""
        system = MiningSystem()
        assert system.LANTERN_ID == 5

    def test_success_rates_by_terrain(self):
        """Test different success rates for terrain."""
        system = MiningSystem()

        assert system.SUCCESS_RATES["mine"] > system.SUCCESS_RATES["cave"]

    def test_success_message_includes_quantity(self):
        """Test success message includes quantity when > 1."""
        system = MiningSystem(seed=42)

        msg = system._get_success_message(OreType.COPPER, 2, False)
        assert "(x2)" in msg

        msg = system._get_success_message(OreType.COPPER, 1, False)
        assert "(x" not in msg

    def test_lost_dutchman_message(self):
        """Test Lost Dutchman special messages."""
        system = MiningSystem(seed=42)

        msg = system._get_success_message(OreType.GOLD_NUGGET, 1, True)
        assert "Lost Dutchman" in msg


class TestOreType:
    """Test OreType enum."""

    def test_all_ore_types_have_values(self):
        """Test all ore types have string values."""
        for ore in OreType:
            assert isinstance(ore.value, str)

    def test_ore_values_unique(self):
        """Test ore type values are unique."""
        values = [o.value for o in OreType]
        assert len(values) == len(set(values))


class TestMiningResult:
    """Test MiningResult dataclass."""

    def test_result_creation(self):
        """Test creating a mining result."""
        result = MiningResult(
            success=True,
            ore_type=OreType.GOLD_ORE,
            quantity=1,
            message="Found gold!",
            fatigue_cost=5,
        )
        assert result.success is True
        assert result.ore_type == OreType.GOLD_ORE
        assert result.quantity == 1

    def test_hazard_result(self):
        """Test result with hazard."""
        result = MiningResult(
            success=False,
            hazard_occurred=True,
            hazard_message="Rocks fall!",
            damage_taken=10,
            fatigue_cost=5,
        )
        assert result.hazard_occurred is True
        assert result.damage_taken == 10

    def test_default_values(self):
        """Test default values are set correctly."""
        result = MiningResult(success=False)
        assert result.ore_type is None
        assert result.quantity == 0
        assert result.hazard_occurred is False
        assert result.damage_taken == 0
