"""Combat commands for Lost Dutchman Mine MUD."""

import logging
from decimal import Decimal
from typing import Optional
from sqlalchemy import select

from src.database.connection import get_database
from src.database.models import Character, CharacterInventory, ItemDefinition, Room
from src.server.command_parser import registry, ParsedCommand
from src.server.connection import ClientConnection
from src.server.output_formatter import formatter, Colors
from src.game.combat import get_combat_system, Enemy, EnemyType
from src.game.status_effects import get_status_system, StatusEffectType
from src.game.bounty import get_bounty_system
from src.game.death import apply_death
from src.game import jobs, quest
from src.game.hints import try_typing

logger = logging.getLogger(__name__)


async def announce_combat(conn: ClientConnection, enemy: Enemy, intro: Optional[str] = None) -> None:
    """Start a fight and tell the player, with their own intro if given."""
    message = get_combat_system().start_combat(conn.character_id, enemy)

    await conn.send("")
    await conn.send(formatter.color("═" * 40, Colors.RED))
    await conn.send(formatter.color("! COMBAT !", Colors.RED))
    await conn.send(formatter.color("═" * 40, Colors.RED))
    await conn.send("")
    await conn.send(intro or message)
    await conn.send("")
    await conn.send(try_typing("attack", "flee"))


async def check_for_encounter(conn: ClientConnection, terrain: str, is_night: bool = False) -> bool:
    """Check for random encounter when moving. Returns True if encounter started."""
    combat_system = get_combat_system()
    bounty_system = get_bounty_system()

    # Don't trigger if already in combat
    if combat_system.is_in_combat(conn.character_id):
        return False

    # Check for wanted criminal encounter first
    wanted = bounty_system.should_spawn_wanted(terrain, is_night)
    if wanted:
        # Create a bandit enemy for the wanted criminal
        enemy = combat_system.create_enemy(EnemyType.BANDIT, is_wanted=True)
        enemy.name = wanted.name
        enemy.bounty = wanted.bounty
        enemy.criminal_id = wanted.id

        # Harder based on danger level
        enemy.health = 30 + (wanted.danger_level * 15)
        enemy.max_health = enemy.health
        enemy.damage_max = 15 + (wanted.danger_level * 5)

        message = combat_system.start_combat(conn.character_id, enemy)
        await conn.send("")
        await conn.send(formatter.color("═" * 40, Colors.RED))
        await conn.send(formatter.color(f"WANTED CRIMINAL: {wanted.name}!", Colors.RED))
        await conn.send(formatter.color("═" * 40, Colors.RED))
        await conn.send("")
        await conn.send(message)
        await conn.send("")
        await conn.send(try_typing("attack", "flee"))
        return True

    # Check for regular encounter
    enemy_type = combat_system.check_encounter(terrain, is_night)
    if enemy_type:
        # Check if this could be a wanted criminal (bandits/claim jumpers)
        is_wanted = False
        if enemy_type in (EnemyType.BANDIT, EnemyType.CLAIM_JUMPER):
            is_wanted = combat_system.rng.random() < 0.2  # 20% chance to be wanted

        enemy = combat_system.create_enemy(enemy_type, is_wanted=is_wanted)
        await announce_combat(conn, enemy)
        return True

    return False


async def _get_character_weapon(session, character_id: int) -> tuple:
    """Get character's equipped weapon info. Returns (has_revolver, has_ammo, weapon_id)."""
    combat_system = get_combat_system()

    # Check for equipped revolver
    revolver_query = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == combat_system.REVOLVER_ID)
        .where(CharacterInventory.is_equipped == True)
    )
    has_revolver = revolver_query.scalars().first() is not None

    # Check for ammo
    ammo_query = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.item_definition_id == combat_system.AMMUNITION_ID)
        .where(CharacterInventory.quantity > 0)
    )
    ammo_item = ammo_query.scalars().first()
    has_ammo = ammo_item is not None

    # Check for other equipped weapons (knife, pickaxe) and use the best one
    weapon_query = await session.execute(
        select(CharacterInventory)
        .where(CharacterInventory.character_id == character_id)
        .where(CharacterInventory.is_equipped == True)
        .where(CharacterInventory.item_definition_id.in_(list(combat_system.WEAPON_NAMES)))
    )
    weapon_id = max(
        (weapon.item_definition_id for weapon in weapon_query.scalars()),
        key=combat_system.WEAPON_DAMAGE.get,
        default=None,
    )

    return has_revolver, has_ammo, weapon_id, ammo_item


def _record_capture(character_id: int, result) -> None:
    """Record a slain outlaw as captured so its bounty can be collected."""
    if not result.bounty_earned:
        return

    bounty_system = get_bounty_system()
    if result.criminal_id is not None:
        # Spawned from a wanted poster
        if bounty_system.capture_criminal(result.criminal_id, character_id) is None:
            logger.warning(
                f"Criminal {result.criminal_id} was already captured; "
                f"no bounty recorded for character {character_id}"
            )
    else:
        # Random wanted outlaw with no poster on the board
        bounty_system.record_kill(
            result.enemy_name or "Outlaw", result.bounty_earned, character_id
        )


def _apply_defeat(character: Character, character_id: int) -> str:
    """Apply defeat: narrate it, then apply the shared death penalty.

    Mutates the character; the caller is responsible for committing.
    Returns the defeat narration and what it cost.
    """
    message = get_combat_system().resolve_defeat(character_id)
    death = apply_death(character)
    return f"{message}\n{death.summary()}"


@registry.command("attack")
async def cmd_attack(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Attack an enemy in combat."""
    combat_system = get_combat_system()
    status_system = get_status_system()
    bounty_system = get_bounty_system()

    if not combat_system.is_in_combat(conn.character_id):
        await conn.send("You're not in combat! There's nothing to attack.")
        return

    db = get_database()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Get weapon info
        has_revolver, has_ammo, weapon_id, ammo_item = await _get_character_weapon(
            session, conn.character_id
        )

        # Perform attack
        enemy = combat_system.get_combat_state(conn.character_id)["enemy"]
        result = combat_system.player_attack(
            conn.character_id,
            has_revolver=has_revolver,
            has_ammo=has_ammo,
            weapon_id=weapon_id,
        )

        # Consume ammo if used
        if has_revolver and has_ammo and ammo_item:
            ammo_item.quantity -= 1
            if ammo_item.quantity <= 0:
                await session.delete(ammo_item)

        # Apply damage to player
        if result.damage_taken > 0:
            character.health = max(0, character.health - result.damage_taken)

            # Check for wound
            wound_msg = status_system.apply_wound(conn.character_id, result.damage_taken)
            if wound_msg:
                result.message += f"\n{wound_msg}"

        # Apply poison if applicable
        if result.poison_applied:
            poison_msg = status_system.apply_poison(conn.character_id, severity=2)
            if poison_msg:
                result.message += f"\n{formatter.color(poison_msg, Colors.GREEN)}"

        # Handle loot
        if result.loot:
            for loot_item in result.loot:
                # Add to an existing stack, or as a new entry if it doesn't stack
                existing = await session.execute(
                    select(CharacterInventory)
                    .join(ItemDefinition)
                    .where(ItemDefinition.is_stackable.is_(True))
                    .where(CharacterInventory.character_id == conn.character_id)
                    .where(CharacterInventory.item_definition_id == loot_item["item_id"])
                )
                existing_item = existing.scalars().first()

                if existing_item:
                    existing_item.quantity += loot_item["quantity"]
                else:
                    new_item = CharacterInventory(
                        character_id=conn.character_id,
                        item_definition_id=loot_item["item_id"],
                        quantity=loot_item["quantity"],
                    )
                    session.add(new_item)

        # Record captured outlaws so the bounty can be collected at the sheriff
        if result.enemy_defeated:
            _record_capture(conn.character_id, result)
            job_event = await jobs.record_victory(session, character, enemy, combat_system)

        # Defeat: end combat and wake the player up at the doctor's office
        if character.health <= 0 and not result.enemy_defeated:
            result.player_defeated = True
            result.message += f"\n{_apply_defeat(character, conn.character_id)}"

        await session.commit()

    # Display result
    await conn.send("")
    await conn.send(result.message)

    if result.player_defeated:
        await conn.send("")
        await conn.send(formatter.color("You have been defeated!", Colors.RED))

    elif result.enemy_defeated:
        await conn.send("")
        await conn.send(formatter.color("Victory!", Colors.GREEN))
        if job_event.enemy:
            await announce_combat(conn, job_event.enemy, intro=job_event.message)
        elif job_event.message:
            await conn.send(formatter.color(job_event.message, Colors.YELLOW))

    elif combat_system.is_in_combat(conn.character_id):
        await conn.send("")
        await conn.send(try_typing("attack", "flee"))


@registry.command("kill")
async def cmd_kill(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Alias for attack."""
    await cmd_attack(conn, cmd)


@registry.command("fight")
async def cmd_fight(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Alias for attack."""
    await cmd_attack(conn, cmd)


@registry.command("flee")
async def cmd_flee(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Attempt to flee from combat."""
    combat_system = get_combat_system()
    status_system = get_status_system()

    if not combat_system.is_in_combat(conn.character_id):
        await conn.send("You're not in combat! There's nothing to flee from.")
        return

    db = get_database()

    async with db.session() as session:
        # Get character
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Attempt flee
        result = combat_system.player_flee(conn.character_id)

        # Apply damage if failed
        if result.damage_taken > 0:
            character.health = max(0, character.health - result.damage_taken)
            if character.health <= 0:
                result.player_defeated = True

        # Apply poison if applicable
        if result.poison_applied:
            poison_msg = status_system.apply_poison(conn.character_id, severity=2)
            if poison_msg:
                result.message += f"\n{formatter.color(poison_msg, Colors.GREEN)}"

        if result.player_defeated:
            result.message += f"\n{_apply_defeat(character, conn.character_id)}"

        await session.commit()

    await conn.send("")
    await conn.send(result.message)

    if result.fled:
        await conn.send(formatter.color("You escaped!", Colors.YELLOW))
    elif result.player_defeated:
        await conn.send("")
        await conn.send(formatter.color("You have been defeated!", Colors.RED))
    elif combat_system.is_in_combat(conn.character_id):
        await conn.send("")
        await conn.send(try_typing("attack", "flee"))


@registry.command("run")
async def cmd_run(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Alias for flee."""
    await cmd_flee(conn, cmd)


@registry.command("wanted")
async def cmd_wanted(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """View wanted posters at the sheriff's office."""
    bounty_system = get_bounty_system()
    db = get_database()

    async with db.session() as session:
        # Check if at sheriff's office
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        if character.current_room_id != bounty_system.SHERIFF_ROOM_ID:
            await conn.send("You need to be at the Sheriff's Office to view wanted posters.")
            return

    wanted = bounty_system.get_wanted_list()

    if not wanted:
        await conn.send("")
        await conn.send("The wanted board is empty. All criminals have been brought to justice!")
        return

    await conn.send("")
    await conn.send("=== WANTED POSTERS ===")

    for criminal in wanted:
        await conn.send("")
        for line in bounty_system.format_wanted_poster(criminal):
            await conn.send(line)


@registry.command("bounty")
async def cmd_bounty(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Check your uncollected bounties or collect them."""
    bounty_system = get_bounty_system()
    db = get_database()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        captured = bounty_system.get_captured_by_character(conn.character_id)

        if not captured:
            await conn.send("")
            await conn.send("You haven't captured any wanted criminals.")
            await conn.send("Hunt them in the wilderness and bring them to justice!")
            return

        # Check if at sheriff's office
        at_sheriff = character.current_room_id == bounty_system.SHERIFF_ROOM_ID

        await conn.send("")
        await conn.send("=== Your Captured Criminals ===")
        await conn.send("")

        total = Decimal("0")
        for criminal in captured:
            await conn.send(f"  {criminal.name}: ${criminal.bounty}")
            total += criminal.bounty

        await conn.send("")
        await conn.send(f"Total uncollected: ${total}")

        if at_sheriff:
            # Collect all bounties
            if cmd.raw_args and cmd.raw_args.lower() == "collect":
                collected = Decimal("0")
                for criminal in captured:
                    amount = bounty_system.collect_bounty(conn.character_id, criminal.id)
                    if amount:
                        collected += amount

                character.money += collected
                piece = None
                if any(criminal.has_poster for criminal in captured):
                    piece = await quest.give_piece(session, character.id, quest.PIECE_NE)
                await session.commit()

                await conn.send("")
                await conn.send(formatter.color(f"Bounty collected: ${collected}!", Colors.GREEN))
                await conn.send(f"Your money: ${character.money}")
                if piece:
                    await conn.send("")
                    await conn.send(formatter.color(
                        f"\"This was in the outlaw's coat,\" says the Sheriff. {piece}",
                        Colors.YELLOW,
                    ))
            else:
                await conn.send("")
                await conn.send(try_typing("bounty collect"))
        else:
            await conn.send("")
            await conn.send("Visit the Sheriff's Office to collect your bounties.")


@registry.command("effects")
async def cmd_effects(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """View active status effects."""
    status_system = get_status_system()

    effects = status_system.get_effects(conn.character_id)

    await conn.send("")
    await conn.send("=== Status Effects ===")
    await conn.send("")

    if not effects:
        await conn.send("You have no active status effects.")
        return

    lines = status_system.get_status_display(conn.character_id)
    for line in lines:
        # Color based on severity
        if "Severe" in line:
            await conn.send(formatter.color(line, Colors.RED))
        elif "Moderate" in line:
            await conn.send(formatter.color(line, Colors.YELLOW))
        else:
            await conn.send(line)


@registry.command("cure")
async def cmd_cure(conn: ClientConnection, cmd: ParsedCommand) -> None:
    """Use antivenom or get treatment from doctor."""
    status_system = get_status_system()
    db = get_database()

    async with db.session() as session:
        char_result = await session.execute(
            select(Character).where(Character.id == conn.character_id)
        )
        character = char_result.scalar_one_or_none()

        if not character:
            await conn.send(formatter.error("Character not found."))
            return

        # Check if poisoned
        poison_effect = status_system.get_effect(conn.character_id, StatusEffectType.POISONED)
        wound_effect = status_system.get_effect(conn.character_id, StatusEffectType.WOUNDED)

        if not poison_effect and not wound_effect:
            await conn.send("You don't have any conditions that need treatment.")
            return

        # Check for antivenom in inventory
        antivenom_query = await session.execute(
            select(CharacterInventory)
            .where(CharacterInventory.character_id == conn.character_id)
            .where(CharacterInventory.item_definition_id == status_system.ANTIVENOM_ID)
            .where(CharacterInventory.quantity > 0)
        )
        antivenom = antivenom_query.scalars().first()

        # At doctor?
        at_doctor = character.current_room_id == status_system.DOCTOR_ROOM_ID

        # Handle specific item/treatment
        target = cmd.raw_args.lower() if cmd.raw_args else None

        if target == "poison" and antivenom and poison_effect:
            # Use antivenom
            antivenom.quantity -= 1
            if antivenom.quantity <= 0:
                await session.delete(antivenom)

            status_system.cure_poison(conn.character_id)
            await session.commit()

            await conn.send("")
            await conn.send(formatter.color("You drink the antivenom...", Colors.GREEN))
            await conn.send("The burning in your veins subsides. The poison is neutralized!")
            return

        if at_doctor:
            # Doctor treatment
            total_cost = Decimal("0")
            treatments = []

            if poison_effect:
                cost = status_system.get_treatment_cost(
                    StatusEffectType.POISONED, poison_effect.severity
                )
                total_cost += cost
                treatments.append(("poison", cost))

            if wound_effect:
                cost = status_system.get_treatment_cost(
                    StatusEffectType.WOUNDED, wound_effect.severity
                )
                total_cost += cost
                treatments.append(("wounds", cost))

            if not treatments:
                await conn.send("The doctor examines you. 'You're fit as a fiddle!'")
                return

            if target == "all" or target == "treat":
                if character.money < total_cost:
                    await conn.send(f"Treatment costs ${total_cost} but you only have ${character.money}.")
                    return

                character.money -= total_cost

                if poison_effect:
                    status_system.cure_poison(conn.character_id)
                if wound_effect:
                    status_system.heal_wounds(conn.character_id)
                    character.health = min(100, character.health + 30)

                await session.commit()

                await conn.send("")
                await conn.send("The doctor treats your ailments...")
                await conn.send(formatter.color(f"You feel much better! (-${total_cost})", Colors.GREEN))
                return

            # Show treatment options
            await conn.send("")
            await conn.send("The doctor can treat the following:")
            for treatment, cost in treatments:
                await conn.send(f"  {treatment.title()}: ${cost}")
            await conn.send(f"\nTotal: ${total_cost}")
            await conn.send(f"\n{try_typing('cure all')}")
            return

        # Not at doctor, no antivenom
        await conn.send("")
        if poison_effect:
            if antivenom:
                await conn.send(f"You have antivenom. {try_typing('cure poison')}")
            else:
                await conn.send("You're poisoned! Find antivenom or see the doctor.")
        if wound_effect:
            await conn.send("You're wounded. See the doctor for treatment.")
