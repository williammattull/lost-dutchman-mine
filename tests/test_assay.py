"""Tests for the assay office system."""

import pytest
from decimal import Decimal
from src.activities.assay import (
    AssaySystem,
    OreAppraisal,
    AssayResult,
)


class TestAssaySystem:
    """Test AssaySystem class."""

    def test_system_creation(self):
        """Test creating assay system."""
        system = AssaySystem()
        assert system is not None

    def test_ore_values_defined(self):
        """Test all ore values are defined."""
        system = AssaySystem()

        # Check key ores exist
        assert 50 in system.ORE_VALUES  # Gold Nugget
        assert 51 in system.ORE_VALUES  # Gold Dust
        assert 52 in system.ORE_VALUES  # Gold Ore
        assert 53 in system.ORE_VALUES  # Silver Ore
        assert 54 in system.ORE_VALUES  # Copper Ore
        assert 55 in system.ORE_VALUES  # Quartz Crystal

    def test_ore_values_positive(self):
        """Test all ore values are positive."""
        system = AssaySystem()

        for item_id, value in system.ORE_VALUES.items():
            assert value > 0

    def test_gold_most_valuable(self):
        """Test gold is the most valuable ore."""
        system = AssaySystem()

        gold_nugget = system.ORE_VALUES[50]
        gold_ore = system.ORE_VALUES[52]
        silver = system.ORE_VALUES[53]
        copper = system.ORE_VALUES[54]

        assert gold_nugget > silver
        assert gold_ore > silver
        assert silver > copper

    def test_ore_names_defined(self):
        """Test all ore names are defined."""
        system = AssaySystem()

        for item_id in system.ORE_VALUES.keys():
            assert item_id in system.ORE_NAMES
            assert len(system.ORE_NAMES[item_id]) > 0

    def test_assay_office_room_id(self):
        """Test assay office room ID is set."""
        system = AssaySystem()
        assert system.ASSAY_OFFICE_ROOM_ID == 5


class TestOreAppraisal:
    """Test OreAppraisal dataclass."""

    def test_appraisal_creation(self):
        """Test creating an ore appraisal."""
        appraisal = OreAppraisal(
            item_name="Gold Nugget",
            quantity=3,
            unit_value=Decimal("10.00"),
            total_value=Decimal("30.00"),
        )
        assert appraisal.item_name == "Gold Nugget"
        assert appraisal.quantity == 3
        assert appraisal.unit_value == Decimal("10.00")
        assert appraisal.total_value == Decimal("30.00")

    def test_total_calculation(self):
        """Test total is quantity * unit value."""
        unit = Decimal("5.00")
        qty = 4
        total = unit * qty

        appraisal = OreAppraisal(
            item_name="Gold Dust",
            quantity=qty,
            unit_value=unit,
            total_value=total,
        )
        assert appraisal.total_value == Decimal("20.00")


class TestAssayResult:
    """Test AssayResult dataclass."""

    def test_result_creation(self):
        """Test creating an assay result."""
        appraisal = OreAppraisal(
            item_name="Gold Ore",
            quantity=2,
            unit_value=Decimal("8.00"),
            total_value=Decimal("16.00"),
        )
        result = AssayResult(
            success=True,
            appraisals=[appraisal],
            total_value=Decimal("16.00"),
            message="Sold gold ore",
        )
        assert result.success is True
        assert len(result.appraisals) == 1
        assert result.total_value == Decimal("16.00")

    def test_failed_result(self):
        """Test failed assay result."""
        result = AssayResult(
            success=False,
            appraisals=[],
            total_value=Decimal("0"),
            message="No ore to sell",
        )
        assert result.success is False
        assert len(result.appraisals) == 0
        assert result.total_value == Decimal("0")

    def test_multiple_appraisals(self):
        """Test result with multiple ore types."""
        appraisals = [
            OreAppraisal("Gold Nugget", 1, Decimal("10.00"), Decimal("10.00")),
            OreAppraisal("Silver Ore", 3, Decimal("4.00"), Decimal("12.00")),
            OreAppraisal("Copper Ore", 5, Decimal("1.50"), Decimal("7.50")),
        ]
        total = sum(a.total_value for a in appraisals)

        result = AssayResult(
            success=True,
            appraisals=appraisals,
            total_value=total,
            message="Sold multiple ores",
        )

        assert len(result.appraisals) == 3
        assert result.total_value == Decimal("29.50")
