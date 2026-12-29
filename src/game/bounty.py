"""Bounty system for Lost Dutchman Mine MUD."""

import logging
import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, List, Dict

logger = logging.getLogger(__name__)


@dataclass
class WantedCriminal:
    """Represents a wanted criminal."""
    id: int
    name: str
    alias: Optional[str]
    crime: str
    bounty: Decimal
    description: str
    danger_level: int  # 1-3
    is_captured: bool = False
    captured_by: Optional[int] = None  # character_id
    has_poster: bool = True  # False for random outlaws never on the board


# Criminal name components for generation
FIRST_NAMES = [
    "Black", "One-Eye", "Dirty", "Mad", "Slim", "Big", "Quick",
    "Wild", "Dead-Eye", "Iron", "Crooked", "Snake", "Dusty", "Red",
]

LAST_NAMES = [
    "Pete", "McGraw", "Jackson", "Morgan", "Thompson", "Williams",
    "Jones", "Johnson", "Smith", "Brown", "Davis", "Wilson", "Miller",
]

CRIMES = [
    "robbery",
    "cattle rustling",
    "claim jumping",
    "horse theft",
    "bank robbery",
    "stagecoach robbery",
    "assault",
    "murder",
]

DESCRIPTIONS = [
    "has a scar across his left cheek",
    "is missing two fingers on his right hand",
    "walks with a limp",
    "has a gold tooth",
    "wears a distinctive black hat",
    "has a snake tattoo on his arm",
    "is known to wear a red bandana",
    "has piercing blue eyes",
]


class BountySystem:
    """Manages bounties and wanted criminals."""

    # Sheriff room ID
    SHERIFF_ROOM_ID = 7

    # Bounty ranges by danger level
    BOUNTY_RANGES = {
        1: (10, 25),
        2: (25, 50),
        3: (50, 100),
    }

    # Maximum active bounties
    MAX_ACTIVE_BOUNTIES = 5

    def __init__(self, seed: Optional[int] = None):
        """Initialize bounty system."""
        self.rng = random.Random(seed)
        self.criminals: Dict[int, WantedCriminal] = {}
        self.next_id = 1
        self.captured_bounties: Dict[int, List[int]] = {}  # character_id -> list of criminal_ids

        # Generate initial bounties
        self._generate_initial_bounties()

    def _generate_initial_bounties(self) -> None:
        """Generate starting wanted criminals."""
        for _ in range(3):
            self.generate_criminal()

    def generate_criminal(self, danger_level: Optional[int] = None) -> WantedCriminal:
        """Generate a new wanted criminal."""
        if danger_level is None:
            # Weight toward lower danger levels
            danger_level = self.rng.choices([1, 2, 3], weights=[50, 35, 15])[0]

        # Generate name
        first = self.rng.choice(FIRST_NAMES)
        last = self.rng.choice(LAST_NAMES)
        name = f"{first} {last}"

        # Maybe add alias
        alias = None
        if self.rng.random() < 0.4:
            alias = f"The {self.rng.choice(['Kid', 'Rattler', 'Ghost', 'Shadow', 'Devil'])}"

        # Generate crime and description
        crime = self.rng.choice(CRIMES)
        description = self.rng.choice(DESCRIPTIONS)

        # Generate bounty
        bounty_range = self.BOUNTY_RANGES[danger_level]
        bounty = Decimal(str(self.rng.randint(*bounty_range)))

        criminal = WantedCriminal(
            id=self.next_id,
            name=name,
            alias=alias,
            crime=crime,
            bounty=bounty,
            description=description,
            danger_level=danger_level,
        )

        self.criminals[self.next_id] = criminal
        self.next_id += 1

        logger.info(f"Generated wanted criminal: {name} (${bounty} bounty)")

        return criminal

    def get_wanted_list(self) -> List[WantedCriminal]:
        """Get list of active (uncaptured) bounties."""
        return [c for c in self.criminals.values() if not c.is_captured]

    def get_criminal(self, criminal_id: int) -> Optional[WantedCriminal]:
        """Get a specific criminal by ID."""
        return self.criminals.get(criminal_id)

    def get_criminal_by_name(self, name: str) -> Optional[WantedCriminal]:
        """Find a criminal by name (partial match)."""
        name_lower = name.lower()
        for criminal in self.criminals.values():
            if not criminal.is_captured:
                if name_lower in criminal.name.lower():
                    return criminal
                if criminal.alias and name_lower in criminal.alias.lower():
                    return criminal
        return None

    def capture_criminal(
        self,
        criminal_id: int,
        character_id: int,
    ) -> Optional[WantedCriminal]:
        """Mark a criminal as captured by a character."""
        criminal = self.criminals.get(criminal_id)
        if not criminal or criminal.is_captured:
            return None

        criminal.is_captured = True
        criminal.captured_by = character_id

        # Track for character
        if character_id not in self.captured_bounties:
            self.captured_bounties[character_id] = []
        self.captured_bounties[character_id].append(criminal_id)

        logger.info(f"Criminal {criminal.name} captured by character {character_id}")

        # Never leave the board empty: other players need an outlaw to hunt
        if not self.get_wanted_list():
            self.generate_criminal()

        return criminal

    def record_kill(
        self,
        name: str,
        bounty: Decimal,
        character_id: int,
    ) -> WantedCriminal:
        """Record an outlaw with no poster (e.g. a random wanted bandit) as captured.

        The criminal is created already captured by the character so the
        bounty can be collected at the Sheriff's Office.
        """
        if bounty <= 25:
            danger_level = 1
        elif bounty <= 50:
            danger_level = 2
        else:
            danger_level = 3

        criminal = WantedCriminal(
            id=self.next_id,
            name=name,
            alias=None,
            crime=self.rng.choice(CRIMES),
            bounty=bounty,
            description=self.rng.choice(DESCRIPTIONS),
            danger_level=danger_level,
            is_captured=True,
            captured_by=character_id,
            has_poster=False,
        )
        self.criminals[self.next_id] = criminal
        self.captured_bounties.setdefault(character_id, []).append(criminal.id)
        self.next_id += 1

        logger.info(f"Outlaw {name} (${bounty}) killed by character {character_id}")

        return criminal

    def collect_bounty(
        self,
        character_id: int,
        criminal_id: int,
    ) -> Optional[Decimal]:
        """Collect bounty for a captured criminal. Returns bounty amount or None."""
        criminal = self.criminals.get(criminal_id)
        if not criminal:
            return None

        if not criminal.is_captured or criminal.captured_by != character_id:
            return None

        bounty = criminal.bounty

        # Remove from captured list
        if character_id in self.captured_bounties:
            if criminal_id in self.captured_bounties[character_id]:
                self.captured_bounties[character_id].remove(criminal_id)

        # Remove criminal from active list
        del self.criminals[criminal_id]

        logger.info(f"Bounty collected: ${bounty} for {criminal.name}")

        # Maybe generate a new criminal to replace
        active_count = len(self.get_wanted_list())
        if active_count < self.MAX_ACTIVE_BOUNTIES:
            if self.rng.random() < 0.5:
                self.generate_criminal()

        return bounty

    def get_captured_by_character(self, character_id: int) -> List[WantedCriminal]:
        """Get list of criminals captured by a character."""
        criminal_ids = self.captured_bounties.get(character_id, [])
        return [self.criminals[cid] for cid in criminal_ids if cid in self.criminals]

    def get_total_uncollected(self, character_id: int) -> Decimal:
        """Get total uncollected bounty for a character."""
        total = Decimal("0")
        for criminal in self.get_captured_by_character(character_id):
            total += criminal.bounty
        return total

    def format_wanted_poster(self, criminal: WantedCriminal) -> List[str]:
        """Format a wanted poster for display."""
        lines = [
            "╔══════════════════════════════════════╗",
            "║            W A N T E D               ║",
            "║              DEAD OR ALIVE           ║",
            "╠══════════════════════════════════════╣",
        ]

        # Name
        name_line = f"  {criminal.name}"
        if criminal.alias:
            name_line += f' a.k.a. "{criminal.alias}"'
        lines.append(f"║{name_line:^38}║")

        lines.append("║                                      ║")

        # Crime
        crime_line = f"For the crime of {criminal.crime}"
        lines.append(f"║{crime_line:^38}║")

        lines.append("║                                      ║")

        # Description
        desc_line = f"Suspect {criminal.description}"
        # Wrap if needed
        if len(desc_line) > 36:
            words = desc_line.split()
            line1 = ""
            line2 = ""
            for word in words:
                if len(line1) + len(word) < 36:
                    line1 += word + " "
                else:
                    line2 += word + " "
            lines.append(f"║  {line1.strip():34}  ║")
            if line2:
                lines.append(f"║  {line2.strip():34}  ║")
        else:
            lines.append(f"║  {desc_line:34}  ║")

        lines.append("║                                      ║")

        # Bounty
        bounty_line = f"REWARD: ${criminal.bounty}"
        lines.append(f"║{bounty_line:^38}║")

        # Danger indicator
        danger_text = ["Low Risk", "Dangerous", "EXTREMELY DANGEROUS"][criminal.danger_level - 1]
        lines.append(f"║{danger_text:^38}║")

        lines.append("╚══════════════════════════════════════╝")

        return lines

    def should_spawn_wanted(self, terrain: str, is_night: bool = False) -> Optional[WantedCriminal]:
        """Check if a wanted criminal should spawn as an encounter."""
        wanted = self.get_wanted_list()
        if not wanted:
            return None

        # Base spawn chance by terrain
        base_chances = {
            "desert": 3,
            "mountain": 5,
            "road": 8,
            "cave": 4,
        }

        chance = base_chances.get(terrain, 2)
        if is_night:
            chance = int(chance * 1.5)

        if self.rng.randint(1, 100) <= chance:
            return self.rng.choice(wanted)

        return None


# Singleton instance
_bounty_system: Optional[BountySystem] = None


def get_bounty_system() -> BountySystem:
    """Get or create the bounty system singleton."""
    global _bounty_system
    if _bounty_system is None:
        _bounty_system = BountySystem()
    return _bounty_system


def reset_bounty_system(seed: Optional[int] = None) -> BountySystem:
    """Reset bounty system (for testing)."""
    global _bounty_system
    _bounty_system = BountySystem(seed=seed)
    return _bounty_system
