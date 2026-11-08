"""Tests for the combat system."""

import pytest
from decimal import Decimal
from src.game.combat import (
    CombatSystem,
    CombatState,
    EnemyType,
    Enemy,
    CombatResult,
    reset_combat_system,
)


class TestCombatSystem:
    """Test CombatSystem class."""

    def test_system_creation(self):
        """Test creating combat system."""
        system = CombatSystem(seed=42)
        assert system is not None

    def test_deterministic_with_seed(self):
        """Test same seed produces same results."""
        system1 = CombatSystem(seed=12345)
        system2 = CombatSystem(seed=12345)

        # Both should produce same encounter sequence
        results1 = [system1.check_encounter("desert") for _ in range(10)]
        results2 = [system2.check_encounter("desert") for _ in range(10)]
        assert results1 == results2

    def test_create_enemy(self):
        """Test creating enemy instances."""
        system = CombatSystem(seed=42)

        snake = system.create_enemy(EnemyType.RATTLESNAKE)
        assert snake.name == "Rattlesnake"
        assert snake.health > 0
        assert snake.poison_chance > 0

        bandit = system.create_enemy(EnemyType.BANDIT)
        assert bandit.name == "Bandit"
        assert bandit.health > 0
        assert bandit.poison_chance == 0

    def test_create_wanted_enemy(self):
        """Test creating wanted criminal enemy."""
        system = CombatSystem(seed=42)

        wanted = system.create_enemy(EnemyType.BANDIT, is_wanted=True)
        assert wanted.is_wanted is True
        assert wanted.bounty is not None
        assert wanted.bounty > 0

    def test_check_encounter_terrain(self):
        """Test encounter chances vary by terrain."""
        system = CombatSystem(seed=42)

        # Run many checks to get distribution
        desert_encounters = sum(
            1 for _ in range(1000) if system.check_encounter("desert")
        )
        road_encounters = sum(
            1 for _ in range(1000) if system.check_encounter("road")
        )

        # Both should have encounters
        assert desert_encounters > 0
        assert road_encounters > 0

    def test_night_increases_encounters(self):
        """Test night time increases encounter chance."""
        system = CombatSystem(seed=42)

        day_encounters = sum(
            1 for _ in range(1000) if system.check_encounter("desert", is_night=False)
        )

        system2 = CombatSystem(seed=42)
        night_encounters = sum(
            1 for _ in range(1000) if system2.check_encounter("desert", is_night=True)
        )

        # Night should have more encounters
        assert night_encounters >= day_encounters

    def test_start_combat(self):
        """Test starting combat."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.RATTLESNAKE)
        message = system.start_combat(1, enemy)

        assert "rattlesnake" in message.lower()
        assert system.is_in_combat(1)
        assert not system.is_in_combat(2)

    def test_combat_state_tracking(self):
        """Test combat state is tracked correctly."""
        system = CombatSystem(seed=42)

        assert not system.is_in_combat(1)

        enemy = system.create_enemy(EnemyType.BANDIT)
        system.start_combat(1, enemy)

        assert system.is_in_combat(1)

        state = system.get_combat_state(1)
        assert state is not None
        assert state["enemy"] == enemy

    def test_player_attack_hits(self):
        """Test player attack can hit."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.RATTLESNAKE)
        system.start_combat(1, enemy)

        # Attack multiple times to ensure at least one hit
        hit = False
        for _ in range(10):
            result = system.player_attack(1)
            if result.damage_dealt > 0:
                hit = True
                break

        assert hit

    def test_player_attack_with_revolver(self):
        """Test player attack with revolver is more effective."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.BANDIT)
        system.start_combat(1, enemy)

        result = system.player_attack(1, has_revolver=True, has_ammo=True)
        assert "revolver" in result.message.lower() or "shot" in result.message.lower()

    def test_player_attack_unarmed(self):
        """Test player can attack unarmed."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.RATTLESNAKE)
        system.start_combat(1, enemy)

        result = system.player_attack(1)
        assert result is not None
        assert "fists" in result.message.lower() or "miss" in result.message.lower()

    def test_enemy_defeated(self):
        """Test enemy can be defeated."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.RATTLESNAKE)
        enemy.health = 1  # Low health for quick defeat
        system.start_combat(1, enemy)

        # Attack until defeated
        for _ in range(20):
            result = system.player_attack(1, has_revolver=True, has_ammo=True)
            if result.enemy_defeated:
                break

        assert result.enemy_defeated
        assert "defeated" in result.message.lower()
        assert not system.is_in_combat(1)

    def test_enemy_drops_loot(self):
        """Test enemies can drop loot."""
        system = CombatSystem(seed=42)

        # Create and defeat many snakes to get loot
        loot_found = False
        for _ in range(20):
            enemy = system.create_enemy(EnemyType.RATTLESNAKE)
            enemy.health = 1
            system.start_combat(1, enemy)

            result = system.player_attack(1, has_revolver=True, has_ammo=True)
            if result.loot:
                loot_found = True
                break

        assert loot_found

    def test_flee_success(self):
        """Test flee can succeed."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.RATTLESNAKE)
        system.start_combat(1, enemy)

        # Try to flee multiple times
        fled = False
        for _ in range(20):
            # Restart combat if needed
            if not system.is_in_combat(1):
                system.start_combat(1, enemy)

            result = system.player_flee(1)
            if result.fled:
                fled = True
                break

        assert fled
        assert not system.is_in_combat(1)

    def test_flee_failure_takes_damage(self):
        """Test failed flee can take damage."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.BANDIT)
        system.start_combat(1, enemy)

        # Try to flee, looking for failed attempt
        took_damage = False
        for _ in range(20):
            if not system.is_in_combat(1):
                system.start_combat(1, enemy)

            result = system.player_flee(1)
            if not result.fled and result.damage_taken > 0:
                took_damage = True
                break

        assert took_damage

    def test_poison_from_snake(self):
        """Test snakes can poison player."""
        system = CombatSystem(seed=42)

        # Fight many snakes to get poisoned
        poisoned = False
        for _ in range(30):
            enemy = system.create_enemy(EnemyType.RATTLESNAKE)
            system.start_combat(1, enemy)

            for _ in range(5):
                if not system.is_in_combat(1):
                    break
                result = system.player_attack(1)
                if result.poison_applied:
                    poisoned = True
                    break

            if poisoned:
                break

        assert poisoned

    def test_end_combat(self):
        """Test force ending combat."""
        system = CombatSystem(seed=42)

        enemy = system.create_enemy(EnemyType.BANDIT)
        system.start_combat(1, enemy)

        assert system.is_in_combat(1)

        system.end_combat(1)

        assert not system.is_in_combat(1)


class TestEnemy:
    """Test Enemy dataclass."""

    def test_enemy_creation(self):
        """Test creating an enemy."""
        import random
        enemy = Enemy(
            enemy_type=EnemyType.BANDIT,
            name="Test Bandit",
            health=50,
            max_health=50,
            damage_min=5,
            damage_max=15,
            accuracy=60,
            dodge=20,
        )

        assert enemy.name == "Test Bandit"
        assert enemy.health == 50
        assert enemy.is_alive()

    def test_enemy_take_damage(self):
        """Test enemy taking damage."""
        enemy = Enemy(
            enemy_type=EnemyType.RATTLESNAKE,
            name="Snake",
            health=20,
            max_health=20,
            damage_min=5,
            damage_max=10,
            accuracy=70,
            dodge=40,
        )

        damage = enemy.take_damage(15)
        assert damage == 15
        assert enemy.health == 5
        assert enemy.is_alive()

        damage = enemy.take_damage(10)
        assert damage == 5  # Can't do more than remaining health
        assert enemy.health == 0
        assert not enemy.is_alive()

    def test_enemy_roll_damage(self):
        """Test enemy damage roll."""
        import random
        enemy = Enemy(
            enemy_type=EnemyType.BANDIT,
            name="Bandit",
            health=40,
            max_health=40,
            damage_min=8,
            damage_max=18,
            accuracy=60,
            dodge=25,
        )

        rng = random.Random(42)
        damages = [enemy.roll_damage(rng) for _ in range(100)]

        assert min(damages) >= 8
        assert max(damages) <= 18


class TestCombatResult:
    """Test CombatResult dataclass."""

    def test_result_creation(self):
        """Test creating a combat result."""
        result = CombatResult(
            success=True,
            message="You hit the enemy!",
            damage_dealt=15,
        )

        assert result.success is True
        assert result.damage_dealt == 15
        assert result.damage_taken == 0
        assert not result.enemy_defeated

    def test_defeat_result(self):
        """Test enemy defeat result."""
        result = CombatResult(
            success=True,
            message="Victory!",
            damage_dealt=20,
            enemy_defeated=True,
            loot=[{"item_id": 36, "name": "Snake Meat", "quantity": 1}],
        )

        assert result.enemy_defeated
        assert len(result.loot) == 1

    def test_flee_result(self):
        """Test flee result."""
        result = CombatResult(
            success=True,
            message="You escaped!",
            fled=True,
        )

        assert result.fled
        assert result.damage_taken == 0
