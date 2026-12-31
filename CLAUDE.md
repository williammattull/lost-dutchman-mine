# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Lost Dutchman Mine MUD - a text-based Multi-User Dungeon recreation of the classic 1989 Amiga game. Transforms the single-player gold prospecting simulation into a multiplayer text adventure.

**Setting**: 1860s Arizona Gold Rush - Town of Goldfield and Superstition Mountains desert.

**Core Systems**: Survival mechanics (hunger, thirst, health, fatigue), economy (gold panning, mining, fishing, poker, bounty hunting), combat encounters, inventory with pack animals, procedurally generated wilderness, and the ultimate goal of finding/claiming the Lost Dutchman Mine.

## Technology Stack

```
┌─────────────────────────────────────────────────────────┐
│                    Docker Compose                        │
├─────────────────┬─────────────────┬─────────────────────┤
│   Game Server   │    Database     │   Redis (Optional)  │
│   (Python 3.11+)│   (PostgreSQL)  │   (Session/Cache)   │
└─────────────────┴─────────────────┴─────────────────────┘
```

- **Language**: Python 3.11+ with asyncio
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Server**: Custom TCP server: telnet on port 4000, plus TLS on 4443 when `TLS_CERT_FILE` and `TLS_KEY_FILE` are set. Exactly one process may run, because connections, room state and prices live in memory
- **Containerization**: Docker with Docker Compose

## Commands

Once the project is set up:

```bash
# First time only: choose a database password (see README.md)
echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" >> .env

# Start all services
docker-compose up -d

# View logs
docker-compose logs -f game-server

# Run tests
docker-compose exec game-server pytest

# Run single test file
docker-compose exec game-server pytest tests/test_combat.py

# Run specific test
docker-compose exec game-server pytest tests/test_combat.py::test_attack_damage -v

# Include the PostgreSQL tests (each creates and drops its own database)
docker-compose exec game-server sh -c 'TEST_DATABASE_URL=$DATABASE_URL pytest'

# Connect to game (once server is running)
telnet localhost 4000

# Production (public server, TLS only; see docs/deploy-digitalocean.md)
docker compose -f compose.prod.yaml up -d --build

# Database migrations (when implemented)
docker-compose exec game-server alembic upgrade head
```

## Architecture

### Source Layout (Target)

- `src/server/` - TCP server, connection handling, command parsing, output formatting
- `src/game/` - Core game logic: world state, rooms, players, NPCs, items, combat, economy, survival stats
- `src/activities/` - Minigames and activities: mining, panning, fishing, poker, bounty hunting
- `src/world_gen/` - Procedural generation: wilderness map, town setup, mine placement
- `src/commands/` - Command handlers: movement, inventory, social, activities, system
- `src/database/` - ORM models, migrations, connection management
- `data/` - Static content: room definitions, items, NPCs, dialogue trees
- `tests/` - Unit tests organized by system

### Key Design Patterns

- **Command Parser**: Verb-noun structure (e.g., `get pan`, `go north`, `attack snake`)
- **Game Tick System**: Real-time tick-based for survival stat decay and world events
- **Room System**: Interconnected locations with exits, contents, and dynamic descriptions based on time-of-day
- **Wilderness Grid**: Coordinate-based procedural map with terrain types affecting movement/survival

### Core Game Entities

- **Player**: Account, character stats, inventory, position, survival stats (0-100 scale)
- **Room**: Description, exits, items, NPCs, terrain type
- **Item**: Categories - food, tools (pan, pick, fishing pole), weapons (revolver + ammo), ore, misc
- **NPC**: Hostile (snakes, bandits) and friendly (shopkeepers, Dapper Dan poker opponent)
- **Burro**: Pack animal for extended storage (max 3 per player)

## Development Phases

The project follows an 11-phase plan. Check off items in PLAN.md (if created) as completed:

1. **Foundation** - Docker, TCP server, auth, command parsing
2. **World** - Room system, Town of Goldfield locations, movement
3. **Character** - Survival stats, inventory, equipment, economy, burros
4. **Wilderness** - Procedural map, terrain, navigation, day/night cycle
5. **Activities** - Gold panning, mining, fishing, assay office
6. **Combat** - Encounters, enemies, bounty system, status effects
7. **Poker** - Five Card Draw with NPC opponent (Dapper Dan)
8. **Victory** - Map pieces, Lost Dutchman Mine, claiming system
9. **Multiplayer** - Chat, trading, leaderboards, world events
10. **Polish** - Balance, content, error handling
11. **Deployment** - Production Docker, monitoring, backups

## Code Style

- Python: PEP 8, type hints, docstrings for public functions
- Functions under 50 lines where possible
- Use feature branches and descriptive commit messages

## Key Gameplay Reference

**Survival Stats** (all 0-100, deplete over time):
- Hunger - restored by food
- Thirst - depletes faster in desert, restored by water/drinks
- Health - damaged by combat/environment, healed by doctor/rest
- Fatigue - increases with activity, restored by sleep

**Town of Goldfield Locations**: Town Square (hub), Mercantile, Saloon, Livery Stable, Assay Office, Bank, Jail, Newspaper Office, Doctor's Office

**Victory Condition**: Collect map pieces → find Lost Dutchman Mine → stake claim at Assay Office
