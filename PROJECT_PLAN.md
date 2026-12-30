# Lost Dutchman Mine MUD - Project Plan

A text-based Multi-User Dungeon recreation of the classic 1989 Amiga game "Lost Dutchman Mine" by Magnetic Images. This project transforms the original single-player gold prospecting simulation into a multiplayer text adventure running on Docker containers.

## Project Overview

### Original Game Summary
Lost Dutchman Mine was a non-linear adventure/simulation game set in the 1860s Arizona Gold Rush. Players explored the town of Goldfield and the surrounding Superstition Mountains desert, managing survival needs (hunger, thirst, fatigue) while earning money through various activities. The ultimate goal was to find the legendary Lost Dutchman Mine and stake a claim.

### Core Gameplay Elements to Recreate
- **Town of Goldfield**: Saloon, Mercantile, Livery Stable, Assay Office, Bank, Jail, Newspaper Office
- **Desert Exploration**: Procedurally generated map with mountains, rivers, caves, and mines
- **Survival Mechanics**: Hunger, thirst, health, fatigue management
- **Economic Activities**: Gold panning, mining, fishing, bounty hunting, poker
- **Combat**: Encounters with rattlesnakes, bandits, and hostile NPCs
- **Inventory System**: Personal inventory + burro/mule pack animals
- **Victory Condition**: Locate and claim the Lost Dutchman Mine

### MUD Enhancements
- Multiple simultaneous players in shared world
- Real-time tick-based gameplay
- Player-to-player communication and trade
- Persistent world state with database backing
- Competitive and cooperative gameplay options

---

## Status

**The minimum version is complete.** You can sign up, earn a living, fight, find the Lost Dutchman Mine, claim it and keep playing. Ticks below were checked against the code. An open item marked *partly* says what works or what is missing.

| Phase | Status | Main work left |
|---|---|---|
| 1. Foundation | ✅ Mostly done | Separate production settings |
| 2. World | ✅ Mostly done | Bank decay or interest |
| 3. Character | 🟡 Mostly done | **Burros**; a use for the shovel, rope and compass |
| 4. Wilderness | ✅ Done | |
| 5. Activities | 🟡 Mostly done | **Cave and mine interiors** |
| 6. Combat | ✅ Mostly done | Wounds that slow you down |
| 7. Poker | ❌ Not started | All of it |
| 8. Victory | 🟡 Mostly done | The mine's interior, spiders and rope |
| 9. Multiplayer | 🟠 Started | Room-only `say`, whisper, trading, leaderboards, events |
| 10. Polish | 🟠 Started | Balancing from playtests, a tutorial |
| 11. Deployment | 🟠 Started | Automatic backups, monitoring, versioned migrations |

**Suggested order from here:** playtest and adjust, then poker, burros, mine and cave interiors, and multiplayer. Move multiplayer up if several people will be playing soon.

**Added along the way, not in the original plan:** the notice board with jobs, traps and nonsense; talking to townsfolk; ore prices that move; tools and panning spots that wear out; one style for hints. See [docs/game-design.md](docs/game-design.md) for why.

---

## Technology Stack

### Recommended Architecture
```
┌─────────────────────────────────────────────────────────┐
│                    Docker Compose                        │
├─────────────────┬─────────────────┬─────────────────────┤
│   Game Server   │    Database     │   Redis (Optional)  │
│   Container     │   Container     │   Container         │
│   (Python/Node) │   (PostgreSQL)  │   (Session/Cache)   │
└─────────────────┴─────────────────┴─────────────────────┘
```

### Primary Options
- **Language**: Python 3.11+ (recommended for rapid MUD development) or Node.js
- **MUD Framework**: Custom TCP server or existing framework (Evennia for Python)
- **Database**: PostgreSQL for persistent world/player state
- **Caching**: Redis for session management and real-time state
- **Containerization**: Docker with Docker Compose

---

## Phase 1: Foundation & Infrastructure - ✅ Mostly done
**Estimated Duration: 1-2 weeks**

### 1.1 Project Setup
- [x] Initialize Git repository with appropriate .gitignore
- [x] Create Docker development environment
- [x] Set up Docker Compose with service definitions
- [x] Configure PostgreSQL container with initial schema
- [x] Implement basic logging infrastructure
- [ ] Create development vs production configurations - *partly: only the development setup exists*

### 1.2 Core Server Architecture
- [x] Implement TCP/Telnet server for client connections
- [x] Create connection handler with async I/O
- [x] Build command parser (verb-noun structure)
- [x] Implement input sanitization and validation
- [x] Create output formatter for consistent text display
- [x] Design plugin/module architecture for game systems

### 1.3 Player Authentication System
- [x] Design player account database schema
- [x] Implement account creation flow
- [x] Build login/authentication system
- [x] Create password hashing and security
- [x] Implement session management
- [x] Add basic character creation (name selection)

### 1.4 Deliverables
- Working Docker environment that starts all services
- Players can connect via telnet/TCP client
- Players can create accounts and log in
- Basic command parsing responds to input

---

## Phase 2: World Foundation - ✅ Mostly done
**Estimated Duration: 2-3 weeks**

### 2.1 Room/Location System
- [x] Design room data structure (description, exits, contents)
- [x] Implement room database schema
- [x] Create room loading and caching system
- [x] Build exit/connection system between rooms
- [x] Implement look command with dynamic descriptions
- [x] Add time-of-day descriptions (day/night cycle)

### 2.2 Town of Goldfield
Create the following interconnected locations:
- [x] **Town Square** - Central hub connecting all buildings
- [x] **Mercantile/General Store** - Equipment and supply purchases
- [ ] **Saloon** - Drinks, poker, sleeping rooms, NPC interactions - *partly: no poker yet*
- [ ] **Livery Stable** - Burro purchase/sale and storage - *partly: only a saddlebag to buy, no burros*
- [x] **Assay Office** - Gold ore exchange and mine claiming
- [ ] **Bank** - Money deposit/withdrawal (with decay mechanic) - *partly: no decay or interest*
- [x] **Jail** - Bounty collection, wanted poster viewing
- [ ] **Newspaper Office** - Hints, rumors, and game tips - *partly: rumors about the map only*
- [x] **Doctor's Office** - Healing services (snake bites, injuries)

### 2.3 Movement System
- [x] Implement cardinal direction movement (n/s/e/w)
- [x] Add contextual movement (enter building, exit, etc.)
- [x] Create movement cost system (fatigue/time)
- [x] Implement terrain-based movement modifiers
- [x] Add blocked path handling

### 2.4 Deliverables
- Complete town of Goldfield explorable
- Players can move between all town locations
- Each location has unique descriptions
- Time-of-day affects descriptions

---

## Phase 3: Player Character Systems - 🟡 Mostly done
**Estimated Duration: 2-3 weeks**

### 3.1 Survival Statistics
Implement core stats that must be managed:
- [x] **Hunger** (0-100, depletes over time, restored by food)
- [x] **Thirst** (0-100, depletes faster in desert, restored by water/drinks)
- [x] **Health** (0-100, damaged by combat/environment, healed by doctor/rest)
- [x] **Fatigue** (0-100, increases with activity, restored by sleep)
- [x] Stat decay system based on game ticks
- [x] Death/incapacitation when stats reach critical levels
- [ ] Visual status indicators in prompt - *partly: `status` and warnings, but nothing in the prompt*

### 3.2 Inventory System
- [x] Design inventory data structure with weight/slot limits
- [x] Implement personal inventory (limited capacity)
- [x] Create item database schema
- [x] Build get/drop/examine commands
- [x] Implement item categories (food, tools, weapons, ore, misc)
- [x] Add item condition/durability where appropriate

### 3.3 Equipment & Tools
Define and implement key items:
- [x] **Canteen(s)** - Water storage, fillable at river
- [x] **Gold Pan** - Required for river panning
- [ ] **Pick & Shovel** - Required for mine excavation - *partly: the pickaxe works, the shovel has no use*
- [x] **Fishing Pole & Hook** - Required for fishing - *no hook or bait needed*
- [x] **Revolver & Ammunition** - Combat weapon
- [x] **Food Items** - Jerky, canned goods, fish, snake meat - *no cooking*
- [x] **Lantern** - Required for deep cave exploration
- [x] **Map Pieces** - Collectible clues to mine location

### 3.4 Currency & Economy
- [x] Implement dollar currency system
- [x] Create buy/sell transaction system
- [ ] Build shop inventory management - *partly: shops work, but stock is unlimited*
- [x] Add price variation mechanics - *ore prices only*
- [ ] Implement bank deposit/withdrawal with time decay - *partly: no decay or interest*

### 3.5 Burro/Mule System
- [ ] Create pack animal entity type
- [ ] Implement burro inventory (extended storage)
- [ ] Build burro purchase/sale at Livery
- [ ] Add burro following/leading mechanics
- [ ] Implement burro care (feeding, watering)
- [ ] Maximum of 3 burros per player (as in original)

### 3.6 Deliverables
- All survival stats functional and depleting
- Complete inventory system with item management
- All equipment items implemented
- Burros purchasable and usable for storage
- Economy functional for buying/selling

---

## Phase 4: Desert & Wilderness ✅ COMPLETED
**Estimated Duration: 3-4 weeks**

### 4.1 Procedural Map Generation
- [x] Design wilderness grid system (coordinate-based)
- [x] Implement terrain types (desert, mountain, river, road)
- [x] Create procedural generation algorithm for each new game/server
- [x] Place special locations (caves, mines) randomly
- [x] Generate river paths through the map
- [x] Place the Lost Dutchman Mine in a hidden location
- [x] Store generated map in database

### 4.2 Terrain System
Implement terrain effects:
- [x] **Desert** - Increased thirst drain, slower movement
- [x] **Road** - Normal movement speed, safer travel
- [x] **Mountains** - Very slow movement, may block paths
- [x] **River** - Water source, fishing/panning locations
- [x] **Cave Entrances** - Transition to underground areas

### 4.3 Navigation & Exploration
- [x] Implement coordinate-based wilderness movement
- [x] Create "survey" or "look around" for area description
- [x] Add landmark system for notable locations
- [x] Implement fog-of-war (only visited areas remembered)
- [x] Create in-game map command (ASCII representation)
- [x] Add compass item for coordinate display (coordinates command) - *the command works without a compass*

### 4.4 Time & Weather System
- [x] Implement game tick system (real-time with configurable speed)
- [x] Create day/night cycle affecting gameplay
- [x] Add temperature system (hotter during day)
- [x] Implement weather events (affects travel/survival) - *thirst only*
- [x] Night travel more dangerous (increased encounters)

### 4.5 Deliverables
- [x] Procedurally generated wilderness explorable
- [x] Terrain affects player stats and movement
- [x] Day/night cycle functional
- [x] Map command shows explored areas

---

## Phase 5: Resource Gathering Activities - 🟡 Mostly done
**Estimated Duration: 2-3 weeks**

### 5.1 Gold Panning (River)
- [x] Implement panning minigame/command at river locations
- [x] Create gold yield variation by location
- [x] Add panning time cost and fatigue increase
- [ ] Generate gold ore items with variable purity - *partly: gold has no purity*
- [x] Implement pan equipment requirement
- [x] Track river depletion (optional advanced feature)

### 5.2 Mining (Caves/Mines)
- [ ] Create cave/mine interior room generation
- [x] Implement mining command with pick requirement
- [ ] Design ore vein discovery system
- [ ] Add cave hazards (cave-ins, getting lost) - *partly: cave-ins yes, getting lost no*
- [ ] Create mine depth levels with better rewards
- [ ] Implement support beam system (prevents cave-ins)
- [x] Special: Lost Dutchman Mine with exceptional yields

### 5.3 Fishing (River)
- [x] Implement fishing command at river locations
- [x] Create fish catch probability system
- [x] Add fishing time cost - *fatigue, like panning*
- [x] Generate fish items (food source)
- [x] Implement fishing equipment requirement
- [ ] Track fish population (optional)

### 5.4 Assay Office Integration
- [x] Implement ore appraisal command
- [x] Create gold-to-cash conversion rates
- [x] Add assay office transaction system
- [x] Implement mine claim registration
- [x] Track player claims in database

### 5.5 Deliverables
- Gold panning functional at rivers
- Mining functional in caves/mines
- Fishing provides food source
- Ore convertible to cash at assay office

---

## Phase 6: Combat & Encounters - ✅ Mostly done
**Estimated Duration: 2-3 weeks**

### 6.1 Encounter System
- [x] Design random encounter trigger system
- [x] Create encounter probability by location/time
- [x] Implement encounter notification and setup
- [x] Build flee/escape mechanics

### 6.2 Enemy Types
Implement hostile NPCs:
- [x] **Rattlesnakes** - Quick, poisonous, drops snake meat
- [ ] **Bandits/Robbers** - Armed, may have bounty, steal items if player flees - *partly: they fight and carry bounties, but don't steal*
- [x] **Claim Jumpers** - Appear near mines, aggressive
- [x] **Hostile Prospectors** - Random wilderness encounters

### 6.3 Combat Mechanics
- [x] Implement turn-based or real-time combat system
- [x] Create attack/defend/flee command structure - *no `defend`*
- [x] Add weapon damage calculations
- [x] Implement ammunition tracking
- [x] Create health damage and death handling
- [x] Add combat rewards (loot, bounty eligibility)

### 6.4 Bounty System
- [x] Generate wanted criminals with bounties
- [x] Display wanted posters at jail
- [ ] Implement criminal capture vs kill - *partly: only killing*
- [x] Create bounty collection at jail
- [x] Track player's captured criminals - *forgotten when the server restarts*

### 6.5 Status Effects
- [x] Implement poison (from snake bites)
- [ ] Create wounded state (reduced capabilities) - *partly: wounds hurt, but don't slow you down*
- [x] Add treatment options (doctor, antivenom)
- [x] Implement recovery over time - *poison wears off; wounds need the doctor*

### 6.6 Deliverables
- Random encounters occur during exploration
- Combat system fully functional
- Bounty hunting viable income source
- Poison and wounds require treatment

---

## Phase 7: Poker Minigame - ❌ Not started
**Estimated Duration: 1-2 weeks**

### 7.1 Five Card Draw Implementation
- [ ] Create deck and card data structures
- [ ] Implement hand dealing
- [ ] Build card exchange phase (draw up to 4)
- [ ] Create betting rounds (ante, bet, call, raise, fold)
- [ ] Implement hand evaluation and ranking
- [ ] Determine winner and pot distribution

### 7.2 NPC Opponent (Dapper Dan)
- [x] Create Dapper Dan NPC in saloon
- [ ] Implement AI betting strategy (based on hand strength)
- [ ] Replicate original game AI patterns
- [ ] Add dialogue and personality - *partly: he talks, but won't play*
- [ ] Implement map piece as potential winnings

### 7.3 Multiplayer Poker (Enhancement)
- [ ] Allow multiple players at poker table
- [ ] Implement turn order management
- [ ] Add player-to-player betting
- [ ] Create spectator mode

### 7.4 Deliverables
- Fully functional Five Card Draw poker
- NPC opponent with strategic AI
- Poker winnings affect player economy
- Map piece obtainable through poker

---

## Phase 8: The Lost Dutchman Mine & Victory - 🟡 Mostly done
**Estimated Duration: 1-2 weeks**

### 8.1 Map Piece System
- [x] Create 3-4 map pieces as collectible items
- [x] Distribute pieces via: poker wins, cave exploration, NPC hints - *landmarks, caves, bounties and the Gazette; not poker*
- [x] Implement map assembly/viewing
- [x] Provide clues to mine location when assembled

### 8.2 The Lost Dutchman Mine
- [x] Create unique mine location (procedurally placed)
- [ ] Design special multi-level mine interior
- [ ] Add spider hazards (from original game)
- [ ] Implement rope climbing mechanics
- [x] Create "motherlode" gold deposits
- [ ] Glowing gold wall descriptions

### 8.3 Victory Condition
- [x] Implement mine discovery recognition
- [x] Create claim staking at assay office
- [x] Build victory announcement/fanfare
- [x] Add player to hall of fame/leaderboard
- [x] Implement post-victory play option

### 8.4 Deliverables
- Map piece collection system functional
- Lost Dutchman Mine discoverable and claimable
- Victory state properly recognized
- Leaderboard tracks successful players

---

## Phase 9: Multiplayer Features - 🟠 Started
**Estimated Duration: 2-3 weeks**

### 9.1 Player Communication
- [ ] Implement "say" command (local room chat) - *partly: it reaches everyone, not just the room*
- [x] Add "shout" command (area-wide)
- [ ] Create "whisper" command (private messages)
- [x] Build "who" command (online player list)
- [ ] Add emote system for roleplay

### 9.2 Player Interaction
- [ ] Implement "give" command for item trading - *partly: players can only drop items for each other*
- [ ] Create basic trade/barter system
- [ ] Add player examination ("look at player")
- [ ] Implement help/assist mechanics

### 9.3 Competition & Cooperation
- [ ] Track individual player statistics
- [ ] Implement leaderboards (wealth, discoveries, bounties) - *partly: the hall of fame lists winners only*
- ~~Add competitive mine claiming (first to find wins)~~ - dropped: everyone can win once, and the first is honored as the discoverer
- [ ] Optional: Player vs Player combat toggle
- [ ] Consider cooperative mining parties

### 9.4 World Events
- [x] Implement server-wide announcements - *wins and weather*
- [ ] Add timed events (gold rush, bandit raids)
- [ ] Create NPC gossip about player activities
- [ ] Newspaper updates about world state

### 9.5 Deliverables
- Full communication system between players
- Trading functional
- Competitive elements create engagement
- World feels alive with events

---

## Phase 10: Polish & Production - 🟠 Started
**Estimated Duration: 2-3 weeks**

### 10.1 Game Balance
- [ ] Playtest and adjust survival stat decay rates
- [ ] Balance economic values (prices, gold yields) - *partly: first pass done, needs playtesting*
- [ ] Tune combat difficulty - *partly: first pass done, needs playtesting*
- [ ] Adjust encounter frequencies
- [ ] Ensure game is challenging but fair

### 10.2 Content Enhancement
- [x] Write rich, atmospheric room descriptions
- [x] Add Old West flavor text and dialogue
- [x] Create helpful NPC interactions (Old Ned advice)
- [x] Implement hint system via newspaper - *through the notice board and the Gazette*
- [ ] Add achievements/milestones

### 10.3 Technical Polish
- [ ] Implement comprehensive error handling - *partly: a failing command is caught and logged without stopping the server*
- [ ] Add input edge case handling - *partly: control characters are stripped and lengths checked at sign-up*
- [ ] Optimize database queries
- [x] Implement connection timeout handling
- [x] Add graceful shutdown procedures
- [ ] Create automated backup system - *partly: manual commands in the README*

### 10.4 Documentation
- [x] Write player manual/help system - *`help` and the README*
- [ ] Create in-game tutorial for new players - *partly: hints and the notice board, but no guided tutorial*
- [x] Document all commands
- [ ] Write administrator guide - *partly: the README covers running and backing up*
- [ ] Create API documentation (if applicable)

### 10.5 Deliverables
- Balanced, enjoyable gameplay
- Rich atmospheric content
- Stable, production-ready server
- Complete documentation

---

## Phase 11: Deployment & DevOps - 🟠 Started
**Estimated Duration: 1-2 weeks**

### 11.1 Production Docker Setup
- [ ] Create optimized production Dockerfiles
- [ ] Configure production Docker Compose
- [ ] Set up environment variable management - *partly: settings come from the environment, but the password is fixed in `docker-compose.yml`*
- [ ] Implement secrets management
- [ ] Configure logging aggregation

### 11.2 Database Management
- [ ] Create database migration system - *partly: existing worlds are upgraded at startup, with no versioning*
- [ ] Implement backup/restore procedures - *partly: manual commands in the README*
- [ ] Add database health monitoring - *partly: Docker checks that it is up*
- [ ] Create admin tools for data management

### 11.3 Monitoring & Maintenance
- [ ] Implement health check endpoints
- [ ] Add performance monitoring
- [ ] Create alerting for critical issues
- [ ] Build admin dashboard (optional)

### 11.4 Scaling Considerations
- [ ] Document horizontal scaling approach
- [ ] Consider load balancing for multiple game servers
- [ ] Plan for database scaling if needed

### 11.5 Deliverables
- Production-ready Docker deployment
- Automated backup system
- Monitoring and alerting configured
- Scaling documentation

---

## Command Reference (Target Implementation)

### Navigation
- `look` / `l` - Examine current location
- `north` / `n`, `south` / `s`, `east` / `e`, `west` / `w` - Move in direction
- `enter <location>` - Enter a building or cave
- `exit` / `leave` - Exit current building
- `map` - Display explored area map

### Inventory & Items
- `inventory` / `i` - View carried items
- `get <item>` / `take <item>` - Pick up item
- `drop <item>` - Drop item
- `examine <item>` / `ex <item>` - Look at item details
- `use <item>` - Use an item
- `equip <item>` - Equip weapon or tool

### Survival
- `eat <food>` - Consume food item
- `drink` - Drink from canteen
- `fill canteen` - Fill canteen at river
- `sleep` - Rest at saloon or camp
- `status` / `stats` - View survival statistics

### Activities
- `pan` - Pan for gold (at river, with pan equipped)
- `mine` - Mine for ore (in mine, with pick equipped)
- `fish` - Catch fish (at river, with pole equipped)
- `poker` - Play poker (in saloon)

### Commerce
- `buy <item>` - Purchase from shop
- `sell <item>` - Sell to shop
- `appraise` - Get ore valued at assay office
- `deposit <amount>` - Deposit money at bank
- `withdraw <amount>` - Withdraw from bank
- `claim` - Stake mine claim at assay office

### Combat
- `attack` / `kill` - Attack enemy
- `flee` / `run` - Attempt to escape
- `shoot` - Fire revolver (uses ammunition)

### Social
- `say <message>` - Speak to room
- `shout <message>` - Broadcast to area
- `whisper <player> <message>` - Private message
- `who` - List online players
- `look <player>` - Examine another player

### System
- `help` - Display help information
- `save` - Save character (auto-save also occurs)
- `quit` - Exit game

---

## File Structure (Recommended)

```
lost-dutchman-mud/
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── README.md
├── CLAUDE.md (this file)
├── requirements.txt / package.json
├── src/
│   ├── server/
│   │   ├── __init__.py
│   │   ├── main.py              # Entry point
│   │   ├── connection.py        # Client connection handling
│   │   ├── command_parser.py    # Input parsing
│   │   └── output_formatter.py  # Text formatting
│   ├── game/
│   │   ├── __init__.py
│   │   ├── world.py             # World state management
│   │   ├── room.py              # Room/location logic
│   │   ├── player.py            # Player character
│   │   ├── npc.py               # Non-player characters
│   │   ├── item.py              # Item definitions
│   │   ├── combat.py            # Combat system
│   │   ├── economy.py           # Buy/sell/currency
│   │   └── survival.py          # Hunger/thirst/fatigue
│   ├── activities/
│   │   ├── __init__.py
│   │   ├── mining.py            # Mining mechanics
│   │   ├── panning.py           # Gold panning
│   │   ├── fishing.py           # Fishing mechanics
│   │   ├── poker.py             # Poker minigame
│   │   └── bounty.py            # Bounty hunting
│   ├── world_gen/
│   │   ├── __init__.py
│   │   ├── map_generator.py     # Procedural map generation
│   │   ├── town_builder.py      # Goldfield town setup
│   │   └── mine_placer.py       # Lost Dutchman Mine placement
│   ├── commands/
│   │   ├── __init__.py
│   │   ├── movement.py          # Navigation commands
│   │   ├── inventory.py         # Item commands
│   │   ├── social.py            # Communication commands
│   │   ├── activity.py          # Activity commands
│   │   └── system.py            # System commands
│   └── database/
│       ├── __init__.py
│       ├── models.py            # ORM models
│       ├── connection.py        # DB connection
│       └── migrations/          # Schema migrations
├── data/
│   ├── rooms/                   # Room definition files
│   ├── items/                   # Item definition files
│   ├── npcs/                    # NPC definition files
│   └── dialogue/                # NPC dialogue trees
├── tests/
│   ├── test_combat.py
│   ├── test_economy.py
│   ├── test_poker.py
│   └── ...
└── scripts/
    ├── start_dev.sh
    ├── start_prod.sh
    └── backup_db.sh
```

---

## Development Guidelines

### Code Style
- Follow PEP 8 (Python) or ESLint standard (Node.js)
- Write docstrings for all public functions
- Keep functions focused and under 50 lines where possible
- Use type hints (Python) or TypeScript

### Testing
- Write unit tests for game mechanics
- Test edge cases in combat and economy
- Verify save/load integrity
- Test multiplayer synchronization

### Git Workflow
- Use feature branches for new development
- Write descriptive commit messages
- Create pull requests for code review
- Tag releases with semantic versioning

### Performance Considerations
- Cache frequently accessed room data
- Use database connection pooling
- Implement efficient tick processing
- Profile and optimize hot paths

---

## Success Criteria

### Minimum Viable Product (Phases 1-6)
- [x] Players can connect, create accounts, and log in
- [x] Town of Goldfield fully explorable
- [x] Wilderness procedurally generated and explorable
- [x] Survival mechanics functional (hunger, thirst, fatigue)
- [x] Gold panning and mining provide income
- [x] Combat encounters work correctly
- [x] Items can be bought, sold, and used

### Full Release (All Phases)
- [ ] All original game features recreated
- [ ] Multiplayer features enhance gameplay
- [ ] Poker minigame fully functional
- [x] Lost Dutchman Mine discoverable and claimable
- [ ] Production deployment running in Docker
- [ ] Documentation complete

---

## Notes for Claude Code Development

When developing with Claude Code, approach each phase incrementally:

1. **Start each session** by reviewing this CLAUDE.md to understand context
2. **Focus on one subsection** at a time for manageable progress
3. **Test frequently** - run the Docker environment after each major feature
4. **Commit often** with clear messages describing changes
5. **Update this document** as features are completed (check off items)
6. **Ask for clarification** on game mechanics if original behavior is unclear

### Key Technical Decisions to Make Early
- Async framework choice (asyncio, Twisted, etc.)
- Database ORM selection (SQLAlchemy, etc.)
- Configuration management approach
- Logging strategy
- Error handling philosophy

### Helpful Resources
- Original game manual available at lemonamiga.com
- Gameplay videos may exist on YouTube
- MUD development guides for architectural patterns
- Evennia documentation if using that framework

---

*Last Updated: Project Initialization*
*Version: 1.0*
