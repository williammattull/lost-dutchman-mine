"""SQLAlchemy ORM models for Lost Dutchman Mine MUD."""

from datetime import datetime
from decimal import Decimal
from typing import Optional, List

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    ARRAY,
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import false, func


Base = declarative_base()


class Player(Base):
    """Player account model."""
    __tablename__ = "players"

    id = Column(Integer, primary_key=True)
    username = Column(String(32), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)

    # Relationships
    character = relationship(
        "Character", back_populates="player", uselist=False, cascade="all, delete-orphan"
    )
    sessions = relationship(
        "Session", back_populates="player", cascade="all, delete-orphan"
    )


class Character(Base):
    """Player character model with survival stats and inventory."""
    __tablename__ = "characters"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id", ondelete="CASCADE"), unique=True)
    name = Column(String(32), nullable=False)

    # Survival stats (0-100)
    hunger = Column(Integer, default=100)
    thirst = Column(Integer, default=100)
    health = Column(Integer, default=100)
    fatigue = Column(Integer, default=0)

    # Economy
    money = Column(Numeric(10, 2), default=Decimal("50.00"))
    bank_balance = Column(Numeric(10, 2), default=Decimal("0.00"))

    # Location
    current_room_id = Column(Integer, default=1)

    # Staked the Lost Dutchman Mine but not registered it in town yet
    claim_staked = Column(Boolean, default=False, server_default=false(), nullable=False)

    # What Zeke Tuttle remembers about them
    met_zeke = Column(Boolean, default=False, server_default=false(), nullable=False)
    deaths = Column(Integer, default=0, server_default="0", nullable=False)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_played = Column(DateTime(timezone=True))

    # Relationships
    player = relationship("Player", back_populates="character")
    inventory = relationship(
        "CharacterInventory", back_populates="character", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("hunger >= 0 AND hunger <= 100", name="check_hunger_range"),
        CheckConstraint("thirst >= 0 AND thirst <= 100", name="check_thirst_range"),
        CheckConstraint("health >= 0 AND health <= 100", name="check_health_range"),
        CheckConstraint("fatigue >= 0 AND fatigue <= 100", name="check_fatigue_range"),
    )


class Room(Base):
    """Room/location model."""
    __tablename__ = "rooms"

    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    description_night = Column(Text)
    room_type = Column(String(32), default="town")

    # For wilderness rooms
    x_coord = Column(Integer)
    y_coord = Column(Integer)
    terrain = Column(String(32))

    # Relationships
    exits = relationship(
        "RoomExit",
        back_populates="from_room",
        foreign_keys="RoomExit.from_room_id",
        cascade="all, delete-orphan"
    )
    items = relationship(
        "RoomItem", back_populates="room", cascade="all, delete-orphan"
    )
    npcs = relationship(
        "RoomNpc", back_populates="room", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("x_coord", "y_coord", name="unique_coordinates"),
    )


class RoomExit(Base):
    """Exit/connection between rooms."""
    __tablename__ = "room_exits"

    id = Column(Integer, primary_key=True)
    from_room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"))
    to_room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"))
    direction = Column(String(16), nullable=False)

    # Relationships
    from_room = relationship("Room", back_populates="exits", foreign_keys=[from_room_id])
    to_room = relationship("Room", foreign_keys=[to_room_id])

    __table_args__ = (
        UniqueConstraint("from_room_id", "direction", name="unique_room_direction"),
    )


class ItemDefinition(Base):
    """Item type definition."""
    __tablename__ = "item_definitions"

    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False)
    description = Column(Text)
    category = Column(String(32), nullable=False)
    weight = Column(Numeric(5, 2), default=Decimal("1.0"))
    base_price = Column(Numeric(10, 2))
    is_stackable = Column(Boolean, default=False)

    # Tool/weapon specific
    durability = Column(Integer)
    damage = Column(Integer)

    # Food specific
    hunger_restore = Column(Integer)
    thirst_restore = Column(Integer)


class CharacterInventory(Base):
    """Items in a character's inventory."""
    __tablename__ = "character_inventory"

    id = Column(Integer, primary_key=True)
    character_id = Column(Integer, ForeignKey("characters.id", ondelete="CASCADE"))
    item_definition_id = Column(Integer, ForeignKey("item_definitions.id"))
    quantity = Column(Integer, default=1)
    condition = Column(Integer, default=100)
    is_equipped = Column(Boolean, default=False)

    # Canteens only: drinks held (None = full) and whether the water is tainted
    water = Column(Integer, nullable=True)
    water_tainted = Column(Boolean, default=False, nullable=False)

    # Relationships
    character = relationship("Character", back_populates="inventory")
    item = relationship("ItemDefinition")


class RoomItem(Base):
    """Items on the ground in a room."""
    __tablename__ = "room_items"

    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"))
    item_definition_id = Column(Integer, ForeignKey("item_definitions.id"))
    quantity = Column(Integer, default=1)
    condition = Column(Integer, default=100)

    # Canteens only, as in CharacterInventory
    water = Column(Integer, nullable=True)
    water_tainted = Column(Boolean, default=False, server_default=false(), nullable=False)

    # Relationships
    room = relationship("Room", back_populates="items")
    item = relationship("ItemDefinition")


class NpcDefinition(Base):
    """NPC type definition."""
    __tablename__ = "npc_definitions"

    id = Column(Integer, primary_key=True)
    name = Column(String(64), nullable=False)
    description = Column(Text)
    npc_type = Column(String(32), nullable=False)
    dialogue = Column(Text)

    # Combat stats
    health = Column(Integer, default=100)
    damage = Column(Integer, default=10)

    # Economy - Using Text instead of ARRAY for SQLite compatibility
    buys_categories = Column(Text)  # JSON string of categories
    sells_items = Column(Text)  # JSON string of item IDs


class RoomNpc(Base):
    """NPC instance in a room."""
    __tablename__ = "room_npcs"

    id = Column(Integer, primary_key=True)
    room_id = Column(Integer, ForeignKey("rooms.id", ondelete="CASCADE"))
    npc_definition_id = Column(Integer, ForeignKey("npc_definitions.id"))
    is_alive = Column(Boolean, default=True)
    current_health = Column(Integer)

    __table_args__ = (
        UniqueConstraint("room_id", "npc_definition_id", name="unique_room_npc"),
    )

    # Relationships
    room = relationship("Room", back_populates="npcs")
    definition = relationship("NpcDefinition")


class Session(Base):
    """Active player session."""
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id", ondelete="CASCADE"))
    session_token = Column(String(255), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True))
    is_active = Column(Boolean, default=True)

    # Relationships
    player = relationship("Player", back_populates="sessions")


class MineClaim(Base):
    """A registered claim on the Lost Dutchman: the hall of fame."""
    __tablename__ = "mine_claims"

    id = Column(Integer, primary_key=True)
    # The entry outlives the character, so the name is kept here too
    character_id = Column(
        Integer, ForeignKey("characters.id", ondelete="SET NULL"), unique=True
    )
    character_name = Column(String(32), nullable=False)
    registered_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CharacterJob(Base):
    """A character's progress on a job from the notice board."""
    __tablename__ = "character_jobs"

    id = Column(Integer, primary_key=True)
    character_id = Column(
        Integer, ForeignKey("characters.id", ondelete="CASCADE"), nullable=False
    )
    job_id = Column(String(32), nullable=False)  # A key of src.game.jobs.JOBS
    status = Column(String(16), nullable=False)
    progress = Column(Integer, default=0, server_default="0", nullable=False)
    times_done = Column(Integer, default=0, server_default="0", nullable=False)
    finished_at = Column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("character_id", "job_id", name="unique_character_job"),
    )


class ExploredCell(Base):
    """Tracks wilderness cells explored by each character (fog-of-war)."""
    __tablename__ = "explored_cells"

    id = Column(Integer, primary_key=True)
    character_id = Column(Integer, ForeignKey("characters.id", ondelete="CASCADE"))
    x_coord = Column(Integer, nullable=False)
    y_coord = Column(Integer, nullable=False)
    discovered_at = Column(DateTime(timezone=True), server_default=func.now())
    discovered_landmark = Column(Boolean, default=False)

    __table_args__ = (
        UniqueConstraint("character_id", "x_coord", "y_coord", name="unique_exploration"),
    )
