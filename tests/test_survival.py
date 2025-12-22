"""Tests for the survival system."""

import pytest
from src.game.survival import SurvivalSystem, StatLevel


class TestStatLevel:
    """Test survival stat level calculations."""

    def test_critical_level(self):
        """Test critical stat level threshold."""
        system = SurvivalSystem()
        assert system.get_stat_level(0) == StatLevel.CRITICAL
        assert system.get_stat_level(5) == StatLevel.CRITICAL
        assert system.get_stat_level(10) == StatLevel.CRITICAL

    def test_danger_level(self):
        """Test danger stat level threshold."""
        system = SurvivalSystem()
        assert system.get_stat_level(11) == StatLevel.DANGER
        assert system.get_stat_level(20) == StatLevel.DANGER
        assert system.get_stat_level(25) == StatLevel.DANGER

    def test_low_level(self):
        """Test low stat level threshold."""
        system = SurvivalSystem()
        assert system.get_stat_level(26) == StatLevel.LOW
        assert system.get_stat_level(40) == StatLevel.LOW
        assert system.get_stat_level(50) == StatLevel.LOW

    def test_fair_level(self):
        """Test fair stat level threshold."""
        system = SurvivalSystem()
        assert system.get_stat_level(51) == StatLevel.FAIR
        assert system.get_stat_level(65) == StatLevel.FAIR
        assert system.get_stat_level(75) == StatLevel.FAIR

    def test_good_level(self):
        """Test good stat level threshold."""
        system = SurvivalSystem()
        assert system.get_stat_level(76) == StatLevel.GOOD
        assert system.get_stat_level(90) == StatLevel.GOOD
        assert system.get_stat_level(100) == StatLevel.GOOD


class TestHungerStatus:
    """Test hunger status messages."""

    def test_hunger_critical_message(self):
        """Critical hunger should have starving message."""
        system = SurvivalSystem()
        status = system.get_hunger_status(5)
        assert status.level == StatLevel.CRITICAL
        assert "starving" in status.message.lower()

    def test_hunger_good_message(self):
        """Good hunger should have well-fed message."""
        system = SurvivalSystem()
        status = system.get_hunger_status(90)
        assert status.level == StatLevel.GOOD
        assert "well-fed" in status.message.lower()


class TestThirstStatus:
    """Test thirst status messages."""

    def test_thirst_critical_message(self):
        """Critical thirst should have dying of thirst message."""
        system = SurvivalSystem()
        status = system.get_thirst_status(5)
        assert status.level == StatLevel.CRITICAL
        assert "dying" in status.message.lower() or "thirst" in status.message.lower()

    def test_thirst_good_message(self):
        """Good thirst should have hydrated message."""
        system = SurvivalSystem()
        status = system.get_thirst_status(90)
        assert status.level == StatLevel.GOOD
        assert "hydrated" in status.message.lower()


class TestHealthStatus:
    """Test health status messages."""

    def test_health_critical_message(self):
        """Critical health should have near death message."""
        system = SurvivalSystem()
        status = system.get_health_status(5)
        assert status.level == StatLevel.CRITICAL
        assert "death" in status.message.lower()

    def test_health_good_message(self):
        """Good health should have good health message."""
        system = SurvivalSystem()
        status = system.get_health_status(90)
        assert status.level == StatLevel.GOOD
        assert "good health" in status.message.lower()


class TestFatigueStatus:
    """Test fatigue status messages."""

    def test_fatigue_exhausted_message(self):
        """High fatigue should show exhaustion."""
        system = SurvivalSystem()
        status = system.get_fatigue_status(95)
        assert status.level == StatLevel.CRITICAL
        assert "exhausted" in status.message.lower()

    def test_fatigue_rested_message(self):
        """Low fatigue should show rested."""
        system = SurvivalSystem()
        status = system.get_fatigue_status(10)
        assert status.level == StatLevel.GOOD
        assert "rested" in status.message.lower()


class TestCanPerformAction:
    """Test action permission checks."""

    def test_can_perform_when_healthy(self):
        """Should be able to perform actions when stats are good."""
        system = SurvivalSystem()

        class MockCharacter:
            fatigue = 50
            health = 100

        char = MockCharacter()
        can_do, reason = system.can_perform_action(char, "mine")
        assert can_do is True
        assert reason == ""

    def test_cannot_mine_when_exhausted(self):
        """Should not be able to mine when exhausted."""
        system = SurvivalSystem()

        class MockCharacter:
            fatigue = 95
            health = 100

        char = MockCharacter()
        can_do, reason = system.can_perform_action(char, "mine")
        assert can_do is False
        assert "exhausted" in reason.lower()

    def test_cannot_act_when_near_death(self):
        """Should not be able to act when nearly dead."""
        system = SurvivalSystem()

        class MockCharacter:
            fatigue = 50
            health = 5

        char = MockCharacter()
        can_do, reason = system.can_perform_action(char, "mine")
        assert can_do is False
        assert "weak" in reason.lower()
