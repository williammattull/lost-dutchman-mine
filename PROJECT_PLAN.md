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

## Phase 1: Foundation & Infrastructure
**Estimated Duration: 1-2 weeks**

### 1.1 Project Setup
- [ ] Initialize Git repository with appropriate .gitignore
- [ ] Create Docker development environment
- [ ] Set up Docker Compose with service definitions
- [ ] Configure PostgreSQL container with initial schema
- [ ] Implement basic logging infrastructure
- [ ] Create development vs production configurations

### 1.2 Core Server Architecture
- [ ] Implement TCP/Telnet server for client connections
- [ ] Create connection handler with async I/O
- [ ] Build command parser (verb-noun structure)
- [ ] Implement input sanitization and validation
- [ ] Create output formatter for consistent text display
- [ ] Design plugin/module architecture for game systems

### 1.3 Player Authentication System
- [ ] Design player account database schema
- [ ] Implement account creation flow
- [ ] Build login/authentication system
- [ ] Create password hashing and security
- [ ] Implement session management
- [ ] Add basic character creation (name selection)

### 1.4 Deliverables
- Working Docker environment that starts all services
- Players can connect via telnet/TCP client
- Players can create accounts and log in
- Basic command parsing responds to input

---

## Phase 2: World Foundation
**Estimated Duration: 2-3 weeks**

### 2.1 Room/Location System
- [ ] Design room data structure (description, exits, contents)
- [ ] Implement room database schema
- [ ] Create room loading and caching system
- [ ] Build exit/connection system between rooms
- [ ] Implement look command with dynamic descriptions
- [ ] Add time-of-day descriptions (day/night cycle)

### 2.2 Town of Goldfield
Create the following interconnected locations:
- [ ] **Town Square** - Central hub connecting all buildings
- [ ] **Mercantile/General Store** - Equipment and supply purchases
- [ ] **Saloon** - Drinks, poker, sleeping rooms, NPC interactions
- [ ] **Livery Stable** - Burro purchase/sale and storage
- [ ] **Assay Office** - Gold ore exchange and mine claiming
- [ ] **Bank** - Money deposit/withdrawal (with decay mechanic)
- [ ] **Jail** - Bounty collection, wanted poster viewing
- [ ] **Newspaper Office** - Hints, rumors, and game tips
- [ ] **Doctor's Office** - Healing services (snake bites, injuries)

### 2.3 Movement System
- [ ] Implement cardinal direction movement (n/s/e/w)
- [ ] Add contextual movement (enter building, exit, etc.)
- [ ] Create movement cost system (fatigue/time)
- [ ] Implement terrain-based movement modifiers
- [ ] Add blocked path handling

### 2.4 Deliverables
- Complete town of Goldfield explorable
- Players can move between all town locations
- Each location has unique descriptions
- Time-of-day affects descriptions

---

## Phase 3: Player Character Systems
**Estimated Duration: 2-3 weeks**

### 3.1 Survival Statistics
Implement core stats that must be managed:
- [ ] **Hunger** (0-100, depletes over time, restored by food)
- [ ] **Thirst** (0-100, depletes faster in desert, restored by water/drinks)
- [ ] **Health** (0-100, damaged by combat/environment, healed by doctor/rest)
- [ ] **Fatigue** (0-100, increases with activity, restored by sleep)
- [ ] Stat decay system based on game ticks
- [ ] Death/incapacitation when stats reach critical levels
- [ ] Visual status indicators in prompt

### 3.2 Inventory System
- [ ] Design inventory data structure with weight/slot limits
- [ ] Implement personal inventory (limited capacity)
- [ ] Create item database schema
- [ ] Build get/drop/examine commands
- [ ] Implement item categories (food, tools, weapons, ore, misc)
- [ ] Add item condition/durability where appropriate

### 3.3 Equipment & Tools
Define and implement key items:
- [ ] **Canteen(s)** - Water storage, fillable at river
- [ ] **Gold Pan** - Required for river panning
- [ ] **Pick & Shovel** - Required for mine excavation
- [ ] **Fishing Pole & Hook** - Required for fishing
- [ ] **Revolver & Ammunition** - Combat weapon
- [ ] **Food Items** - Jerky, canned goods, fish, snake meat
- [ ] **Lantern** - Required for deep cave exploration
- [ ] **Map Pieces** - Collectible clues to mine location

### 3.4 Currency & Economy
- [ ] Implement dollar currency system
- [ ] Create buy/sell transaction system
- [ ] Build shop inventory management
- [ ] Add price variation mechanics
- [ ] Implement bank deposit/withdrawal with time decay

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
- [x] Add compass item for coordinate display (coordinates command)

### 4.4 Time & Weather System
- [x] Implement game tick system (real-time with configurable speed)
- [x] Create day/night cycle affecting gameplay
- [x] Add temperature system (hotter during day)
- [x] Implement weather events (affects travel/survival)
- [ ] Night travel more dangerous (increased encounters) - deferred to Phase 6

### 4.5 Deliverables
- [x] Procedurally generated wilderness explorable
- [x] Terrain affects player stats and movement
- [x] Day/night cycle functional
- [x] Map command shows explored areas

---

## Phase 5: Resource Gathering Activities
**Estimated Duration: 2-3 weeks**

### 5.1 Gold Panning (River)
- [ ] Implement panning minigame/command at river locations
- [ ] Create gold yield variation by location
- [ ] Add panning time cost and fatigue increase
- [ ] Generate gold ore items with variable purity
- [ ] Implement pan equipment requirement
- [ ] Track river depletion (optional advanced feature)

### 5.2 Mining (Caves/Mines)
- [ ] Create cave/mine interior room generation
- [ ] Implement mining command with pick requirement
- [ ] Design ore vein discovery system
- [ ] Add cave hazards (cave-ins, getting lost)
- [ ] Create mine depth levels with better rewards
- [ ] Implement support beam system (prevents cave-ins)
- [ ] Special: Lost Dutchman Mine with exceptional yields

### 5.3 Fishing (River)
- [ ] Implement fishing command at river locations
- [ ] Create fish catch probability system
- [ ] Add fishing time cost
- [ ] Generate fish items (food source)
- [ ] Implement fishing equipment requirement
- [ ] Track fish population (optional)

### 5.4 Assay Office Integration
- [ ] Implement ore appraisal command
- [ ] Create gold-to-cash conversion rates
- [ ] Add assay office transaction system
- [ ] Implement mine claim registration
- [ ] Track player claims in database

### 5.5 Deliverables
- Gold panning functional at rivers
- Mining functional in caves/mines
- Fishing provides food source
- Ore convertible to cash at assay office

---

## Phase 6: Combat & Encounters
**Estimated Duration: 2-3 weeks**

### 6.1 Encounter System
- [ ] Design random encounter trigger system
- [ ] Create encounter probability by location/time
- [ ] Implement encounter notification and setup
- [ ] Build flee/escape mechanics

### 6.2 Enemy Types
Implement hostile NPCs:
- [ ] **Rattlesnakes** - Quick, poisonous, drops snake meat
- [ ] **Bandits/Robbers** - Armed, may have bounty, steal items if player flees
- [ ] **Claim Jumpers** - Appear near mines, aggressive
- [ ] **Hostile Prospectors** - Random wilderness encounters

### 6.3 Combat Mechanics
- [ ] Implement turn-based or real-time combat system
- [ ] Create attack/defend/flee command structure
- [ ] Add weapon damage calculations
- [ ] Implement ammunition tracking
- [ ] Create health damage and death handling
- [ ] Add combat rewards (loot, bounty eligibility)

### 6.4 Bounty System
- [ ] Generate wanted criminals with bounties
- [ ] Display wanted posters at jail
- [ ] Implement criminal capture vs kill
- [ ] Create bounty collection at jail
- [ ] Track player's captured criminals

### 6.5 Status Effects
- [ ] Implement poison (from snake bites)
- [ ] Create wounded state (reduced capabilities)
- [ ] Add treatment options (doctor, antivenom)
- [ ] Implement recovery over time

### 6.6 Deliverables
- Random encounters occur during exploration
- Combat system fully functional
- Bounty hunting viable income source
- Poison and wounds require treatment

---

## Phase 7: Poker Minigame
**Estimated Duration: 1-2 weeks**

### 7.1 Five Card Draw Implementation
- [ ] Create deck and card data structures
- [ ] Implement hand dealing
- [ ] Build card exchange phase (draw up to 4)
- [ ] Create betting rounds (ante, bet, call, raise, fold)
- [ ] Implement hand evaluation and ranking
- [ ] Determine winner and pot distribution

### 7.2 NPC Opponent (Dapper Dan)
- [ ] Create Dapper Dan NPC in saloon
- [ ] Implement AI betting strategy (based on hand strength)
- [ ] Replicate original game AI patterns
- [ ] Add dialogue and personality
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

## Phase 8: The Lost Dutchman Mine & Victory
**Estimated Duration: 1-2 weeks**

### 8.1 Map Piece System
- [ ] Create 3-4 map pieces as collectible items
- [ ] Distribute pieces via: poker wins, cave exploration, NPC hints
- [ ] Implement map assembly/viewing
- [ ] Provide clues to mine location when assembled

### 8.2 The Lost Dutchman Mine
- [ ] Create unique mine location (procedurally placed)
- [ ] Design special multi-level mine interior
- [ ] Add spider hazards (from original game)
- [ ] Implement rope climbing mechanics
- [ ] Create "motherlode" gold deposits
- [ ] Glowing gold wall descriptions

### 8.3 Victory Condition
- [ ] Implement mine discovery recognition
- [ ] Create claim staking at assay office
- [ ] Build victory announcement/fanfare
- [ ] Add player to hall of fame/leaderboard
- [ ] Implement post-victory play option

### 8.4 Deliverables
- Map piece collection system functional
- Lost Dutchman Mine discoverable and claimable
- Victory state properly recognized
- Leaderboard tracks successful players

---

## Phase 9: Multiplayer Features
**Estimated Duration: 2-3 weeks**

### 9.1 Player Communication
- [ ] Implement "say" command (local room chat)
- [ ] Add "shout" command (area-wide)
- [ ] Create "whisper" command (private messages)
- [ ] Build "who" command (online player list)
- [ ] Add emote system for roleplay

### 9.2 Player Interaction
- [ ] Implement "give" command for item trading
- [ ] Create basic trade/barter system
- [ ] Add player examination ("look at player")
- [ ] Implement help/assist mechanics

### 9.3 Competition & Cooperation
- [ ] Track individual player statistics
- [ ] Implement leaderboards (wealth, discoveries, bounties)
- [ ] Add competitive mine claiming (first to find wins)
- [ ] Optional: Player vs Player combat toggle
- [ ] Consider cooperative mining parties

### 9.4 World Events
- [ ] Implement server-wide announcements
- [ ] Add timed events (gold rush, bandit raids)
- [ ] Create NPC gossip about player activities
- [ ] Newspaper updates about world state

### 9.5 Deliverables
- Full communication system between players
- Trading functional
- Competitive elements create engagement
- World feels alive with events

---

## Phase 10: Polish & Production
**Estimated Duration: 2-3 weeks**

### 10.1 Game Balance
- [ ] Playtest and adjust survival stat decay rates
- [ ] Balance economic values (prices, gold yields)
- [ ] Tune combat difficulty
- [ ] Adjust encounter frequencies
- [ ] Ensure game is challenging but fair

### 10.2 Content Enhancement
- [ ] Write rich, atmospheric room descriptions
- [ ] Add Old West flavor text and dialogue
- [ ] Create helpful NPC interactions (Old Ned advice)
- [ ] Implement hint system via newspaper
- [ ] Add achievements/milestones

### 10.3 Technical Polish
- [ ] Implement comprehensive error handling
- [ ] Add input edge case handling
- [ ] Optimize database queries
- [ ] Implement connection timeout handling
- [ ] Add graceful shutdown procedures
- [ ] Create automated backup system

### 10.4 Documentation
- [ ] Write player manual/help system
- [ ] Create in-game tutorial for new players
- [ ] Document all commands
- [ ] Write administrator guide
- [ ] Create API documentation (if applicable)

### 10.5 Deliverables
- Balanced, enjoyable gameplay
- Rich atmospheric content
- Stable, production-ready server
- Complete documentation

---

## Phase 11: Deployment & DevOps
**Estimated Duration: 1-2 weeks**

### 11.1 Production Docker Setup
- [ ] Create optimized production Dockerfiles
- [ ] Configure production Docker Compose
- [ ] Set up environment variable management
- [ ] Implement secrets management
- [ ] Configure logging aggregation

### 11.2 Database Management
- [ ] Create database migration system
- [ ] Implement backup/restore procedures
- [ ] Add database health monitoring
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
- [ ] Players can connect, create accounts, and log in
- [ ] Town of Goldfield fully explorable
- [ ] Wilderness procedurally generated and explorable
- [ ] Survival mechanics functional (hunger, thirst, fatigue)
- [ ] Gold panning and mining provide income
- [ ] Combat encounters work correctly
- [ ] Items can be bought, sold, and used

### Full Release (All Phases)
- [ ] All original game features recreated
- [ ] Multiplayer features enhance gameplay
- [ ] Poker minigame fully functional
- [ ] Lost Dutchman Mine discoverable and claimable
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
