# Lost Dutchman Mine MUD: Current Game Mechanics

A snapshot of what the code does today, written as a baseline for gameplay improvements. Where the code and the design docs disagree, this document describes the **code**. Items marked **[STUB]** or **[BUG]** are called out so they can be prioritised.

Sources: `src/`, `scripts/init_db.sql` (seed data), `PROJECT_PLAN.md`. Numbers were taken from the code at the time of writing. Re-check the cited file before relying on one.

---

## Contents

1. [Quick Summary](#1-quick-summary)
2. [Time and Tick Systems](#2-time-and-tick-systems)
3. [Character and Account](#3-character-and-account)
4. [Survival](#4-survival)
5. [Weather](#5-weather)
6. [Status Effects](#6-status-effects)
7. [World: Town](#7-world-town)
8. [World: Wilderness](#8-world-wilderness)
9. [Commands](#9-commands)
10. [Inventory and Items](#10-inventory-and-items)
11. [Economy](#11-economy)
12. [Activities](#12-activities)
13. [Combat](#13-combat)
14. [Bounty System](#14-bounty-system)
15. [The Lost Dutchman](#15-the-lost-dutchman)
16. [Notice Board and Jobs](#16-notice-board-and-jobs)
17. [Not Implemented](#17-not-implemented)
18. [Known Bugs and Inconsistencies](#18-known-bugs-and-inconsistencies)
19. [Improvement Opportunities](#19-improvement-opportunities)

---

## 1. Quick Summary

| Area | State |
|---|---|
| Account, login, character creation | Implemented |
| Town of Goldfield (10 rooms) | Implemented |
| 50x50 procedural wilderness, fog of war | Implemented |
| Survival (hunger, thirst, health, fatigue) | Implemented (some rules unused) |
| Weather, day/night | Implemented (limited mechanical effect) |
| Inventory, shops, bank | Implemented |
| Panning, mining, fishing, assay | Implemented |
| Combat, random encounters | Implemented, including defeat and the death penalty |
| Bounties | Posters, capture on kill and payout implemented (in memory only) |
| Burros | Not implemented |
| Poker (Dapper Dan) | Not implemented |
| Map pieces, claiming the Lost Dutchman, victory, hall of fame | Implemented |
| Notice board, talking to townsfolk, jobs | Implemented |
| Multiplayer (chat, trade, leaderboards) | Only global `say`/`shout`/`who` |

`PROJECT_PLAN.md` tracks what is done in each phase and what is left.

---

## 2. Time and Tick Systems

### Game clock (`src/game/time_system.py`)
- 1 real minute = 1 game hour, so **one game day = 24 real minutes**.
- The clock starts at **Day 1, 08:00** and lives in memory. A server restart resets it.
- Periods: Dawn 5-7, Morning 7-12, Afternoon 12-17, Dusk 17-19, Evening 19-22, Night 22-5.
- `is_night` is true for **Evening + Night: 19:00 to 05:00** (10 real minutes per day).
- Time of day does **not** change survival decay.

Where `is_night` matters:
- Room descriptions (day and night text exist for every room)
- Weather base temperature (display only)
- Random-encounter chance (x1.5)
- Wanted-criminal spawn chance (x1.5)
- Fishing success

### Survival tick (`src/server/game_loop.py`)
Every **30 real seconds** the server:
1. Advances the weather. This runs even with no players online.
2. For each connected player, applies stat decay using their current terrain and the weather thirst multiplier.
3. Processes status effects (poison and wound damage) and applies the damage.
4. Sends warnings to the player.

**Death**: at health 0 the shared death rule applies (see [Death](#death)).

---

## 3. Character and Account

### Account rules (`src/server/auth.py`)
- Username: 3-20 characters, starts with a letter, then letters, digits or `_`. Stored lowercase.
- Password: 6 to 72 characters, bcrypt hashed. Five failed sign-ins end the connection. From one address, 20 failed sign-ins in 15 minutes block further sign-ins until the window clears, and at most 5 accounts can be created an hour.
- Character name: 2-20 characters, letters, apostrophes and spaces. Names are not unique.
- One character per account. Logging in again disconnects the earlier connection.

### Starting character
| Field | Value |
|---|---|
| Hunger / Thirst / Health | 100 / 100 / 100 |
| Fatigue | 0 (higher is worse) |
| Money | $50.00 |
| Bank | $0.00 |
| Start room | Town Square |
| Items | Canteen x1, Beef Jerky x3, Hunting Knife x1 |

There are no classes, skills, XP or levels. The four survival stats are the only character stats.

### Persisted
Accounts, characters (stats, money, bank, room), inventory, room items and explored map cells.

### Not persisted (lost on restart)
Game clock, weather, status effects, combat state, the bounty board.

---

## 4. Survival

All stats run 0-100 (`src/game/survival.py`).

### Decay per tick (every 30 s)
| Stat | Change per tick |
|---|---|
| Hunger | -1 |
| Fatigue | +1 (capped at 100) |
| Thirst | -2 base, then terrain multiplier, then weather multiplier |

Thirst terrain multipliers apply in the tick only for **desert x2.0** and **mountain x1.5**. Every other terrain, including town, is x1.0. After that, `int(thirst * weather_mult)` is applied. Examples (base 2):

| Weather mult | Desert | Mountain | Other |
|---|---|---|---|
| 0.5 (rain) | 2 | 1 | 1 |
| 1.0 (clear) | 4 | 3 | 2 |
| 1.5 (hot) | 6 | 4 | 3 |
| 2.0 (scorching) | 8 | 6 | 4 |

The weather multiplier also applies in town.

### Health damage
- Hunger <= 10: **-2 health/tick**
- Thirst <= 10: **-3 health/tick**
- Both: -5/tick

There is **no passive health regeneration**. Health comes back from resting (see [Resting](#resting)), items (Bandages +15, Healing Tonic +35) or the doctor.

### Movement costs (`apply_movement_effects`)
Applied on every move, using the **destination** terrain.

| Terrain | Fatigue | Thirst |
|---|---|---|
| Road | 1 | 1 |
| Oasis | 1 | 0 |
| Desert | 2 | 2 |
| Cave | 2 | 1 |
| Mine | 2 | 1 |
| River | 3 | 0 |
| Mountain | 4 | 1 |
| Town | 1 | 1 |

- Movement is **blocked at fatigue >= 100 or health <= 0**.
- Weather does not change movement costs.
- Mountain elevation does not add to the cost. The generator's formula is dead code.

### Warning thresholds
Warnings fire when a stat crosses 50, 25 or 10 (for fatigue, the inverted value `100 - fatigue`). Levels: Critical <= 10, Danger <= 25, Low <= 50, Fair <= 75, Good > 75. Hunger and thirst warnings also suggest what to do, based on what the character carries (`src/game/advice.py`).

### Restoring stats
| Stat | How |
|---|---|
| Hunger | `eat` food (see item table) |
| Thirst | `drink` from the canteen (+25 per drink, see [Canteen and water](#canteen-and-water)), or drink items |
| Fatigue | `rest` at the saloon, `camp` outdoors, or a Fatigue Tonic (-40) |
| Health | `rest`, `camp`, Bandages, Healing Tonic, doctor |

### Resting

(`src/game/rest.py`, `src/commands/rest.py`.) Two ways to recover. Neither makes the player wait an hour: the game clock is not advanced.

| | `rest` (town) | `camp` (wilderness) |
|---|---|---|
| Where | **The Dusty Nugget Saloon** (room 2) | Any wilderness cell |
| Wait | Instant | About **30 real seconds**. Typing anything breaks camp early |
| Cost | **$5** | Free |
| Fatigue | Set to 0 | -25 |
| Health | Set to 100 | +10 |
| Drain | -15 hunger, -20 thirst | None |
| Risk | None | **One random encounter roll** when camp ends (x1.5 at night) |

- `sleep` is an alias for `rest`.
- Breaking camp early recovers **proportionally** less (time rested / 30 s), so interrupting is never better than finishing. The encounter roll happens either way.
- `rest` is refused while **poisoned**, when already fully rested, when you can't afford $5, or when hunger is 25 or below or thirst is 30 or below (the drain must never leave you in the damaging range under 10). Eat or drink first.
- Both commands are refused during combat. `camp` is refused in town and when already fully rested.
- Survival ticks keep running while camping, and poison keeps ticking.
- Status effects are not cured by resting.

### Death

(`src/game/death.py`.) Combat defeat, starvation, dehydration, poison and mining cave-ins all use the same rule:

| | |
|---|---|
| Gold | Lose **25% of gold on hand**, rounded down to the cent. The **bank is safe**. |
| Items and gear | Kept. |
| Respawn | **Doc Morrison's Office (room 9)** |
| Health | Set to **25** |
| Hunger / thirst | Raised to at least 50 (never lowered) |
| Fatigue | Capped at 50 (never raised) |
| Status effects, active combat | Cleared |
| Unregistered stake at the Lost Dutchman | Lost |

A respawned player starts weak and can recover by resting (see [Resting](#resting)), buying bandages or seeing the doctor. Banking gold before a risky trip is now worth doing.

---

## 5. Weather

(`src/game/weather.py`; one global weather state, not persisted.)

- Nine types: Clear, Sunny, Hot, Scorching, Cloudy, Overcast, Dust Storm, Rain, Thunderstorm.
- Changes after a random 5-15 ticks (2.5-7.5 real minutes) using a weighted transition table.
- Wind (Calm to Gale) and temperature are **display only**. Temperature is 95F by day and 65F by night, plus a weather modifier and +/-5 jitter.

**The only mechanical effect of weather is the thirst multiplier:**

| Weather | Thirst x |
|---|---|
| Rain | 0.5 |
| Thunderstorm | 0.6 |
| Overcast | 0.7 |
| Cloudy | 0.8 |
| Clear | 1.0 |
| Sunny | 1.2 |
| Dust Storm | 1.3 |
| Hot | 1.5 |
| Scorching | 2.0 |

Weather has no effect on travel, encounters or visibility.

---

## 6. Status Effects

(`src/game/status_effects.py`; in memory only.)

| Effect | Severity | Dmg/tick | Duration | Other |
|---|---|---|---|---|
| Poisoned | 1 / 2 / 3 | 2 / 4 / 6 | 10 / 15 / 20 ticks | none |
| Wounded | 1 / 2 / 3 | 0 / 1 / 2 | permanent | sev 2: move penalty 1. sev 3: move penalty 2, combat penalty 10 |
| Exhausted | 1 / 2 / 3 | 0 / 0 / 1 | permanent | combat penalties 5 / 15 / 25 |

- **Wounds** come from combat damage: under 10 gives none, 10-19 gives sev 1, 20-34 gives sev 2, 35 or more gives sev 3.
- **Poison** comes from rattlesnake bites (60% on a hit, severity 2).
- A new effect only replaces an existing one if its severity is higher.
- **Treatment**: doctor costs Poison $5 / $10 / $20 and Wound $3 / $8 / $15 by severity. `cure all` at the doctor also heals +30 health if wounded.
- `effects` lists active effects.

**[STUB]** `Dehydrated` and `Starving` are defined but have no behaviour.
**[STUB]** `Exhausted` is never applied automatically.
**[STUB]** Movement and combat penalties are never read by movement or combat.
Antivenom (`use antivenom` or `cure poison`) removes the poisoned effect. `use antivenom` while not poisoned keeps the item.

---

## 7. World: Town

All town rooms have separate day and night descriptions.

| ID | Room | Exits |
|---|---|---|
| 1 | Town Square | N: Saloon, E: Mercantile, W: Livery, S: Desert Road |
| 2 | The Dusty Nugget Saloon | S / exit: Square |
| 3 | Henderson's Mercantile | W / exit: Square, N: Assay Office |
| 4 | Murphy's Livery Stable | E / exit: Square |
| 5 | Territorial Assay Office | S: Mercantile, W: Square, N: Bank |
| 6 | Bank of Goldfield | S: Assay, E: Sheriff, exit: Square |
| 7 | Sheriff's Office | W: Bank, E: Gazette, S: Square |
| 8 | Goldfield Gazette | W: Sheriff, S: Doctor, exit: Square |
| 9 | Doc Morrison's Office | N: Gazette, W: Square, exit: Square |
| 10 | Desert Road | N: Square, S: wilderness (25, 49) |

- `enter <place>` also works from the Square (saloon, mercantile, store, livery, stable).
- **The `map` command's ASCII art does not match these exits**, and it omits the Saloon.
- `talk <person>` works with everyone in town (see section 16). There are no dialogue trees.

---

## 8. World: Wilderness

### Grid
- **50x50 = 2500 cells**, generated once and persisted as rooms. The room ID is `1000 + y*50 + x`.
- Entry point: Desert Road leads **south** to cell **(25, 49)**, the bottom centre.
- Movement is **N/S/E/W only**.
- Mountain cells with elevation >= 9 are **impassable**.

### Terrain
| Symbol | Terrain | Notes |
|---|---|---|
| `.` | Desert | Default, harsh on thirst |
| `^` | Mountain | Fatigue 4. Elevation 9+ is impassable |
| `~` | River | Panning and fishing. No thirst cost |
| `#` | Road | Cheapest travel |
| `O` | Cave | Entrance cell only. No interior |
| `M` | Mine | Abandoned mine, or the Lost Dutchman |
| `*` | Oasis | Fast, no thirst. Cannot pan (river only) |

### Generation (`src/world_gen/map_generator.py`, seedable)
1. Noise-based elevation: 7 or higher is mountain, otherwise desert.
2. A mountain band across x = 16-32, centred near y = 16.
3. One **river** starting near the top centre (y = 12) and flowing south to y = 49.
4. A **road** from (25, 49) north to about y = 26. It can have gaps.
5. **8 caves** on mountains (elevation 5+).
6. **5 abandoned mines**.
7. **1 Lost Dutchman Mine**, on a mountain in the northern quarter (y < 12). If no mountain cell exists there, it is silently not placed.
8. **10 landmarks** drawn from a list of 15.
9. **2-4 oases** in the south half, away from the river.
10. As few peaks as possible are lowered so that **every cave, mine and landmark can be reached** on foot. Saved worlds are repaired the same way at startup.

Water: only the single river and the oases. There are no wells.

**Caveat**: after a server restart, the map is reloaded from the database. Landmarks, the Lost Dutchman and impassable peaks are restored. Elevation is only approximate for other mountains and 0 elsewhere. The seed, river path and road path are not restored.

### Fog of war
- A cell is marked explored when the player **enters** it. Neighbouring cells are not revealed.
- Discovering a landmark prints a message. Exploration is saved per character.

### Navigation commands
- `survey`: position, terrain, elevation, landmark, and the four neighbours.
- `coordinates`: your (x, y). It works anywhere in the wilderness, **no compass needed**.
- `wildmap`: centred view of explored cells (max 40x15) with a percentage.
- `exploration`: progress bar and tips.

---

## 9. Commands

| Category | Commands |
|---|---|
| Movement | `go <dir>`, `n/s/e/w`, `enter`, `exit`, `leave` (diagonals and up/down parse but have no exits) |
| Info | `look` (`l`), `time`, `weather`, `status` (`st`, `stats`), `help`, `map`, `who` |
| Wilderness | `survey`, `coordinates`, `wildmap`, `exploration` |
| Inventory | `inventory` (`i`), `get` / `take`, `drop`, `examine` (`ex`), `equip`, `unequip`, `use`, `eat`, `drink`, `fill` (`refill`) |
| Economy | `buy <item> [qty]`, `sell <item> [qty\|all]`, `list`, `balance`, `deposit`, `withdraw` |
| Activities | `pan`, `mine`, `fish`, `appraise`, `prices`, `assay` |
| Combat | `attack` (`kill`, `k`, `fight`), `flee` (`run`) |
| Bounty and health | `wanted`, `bounty`, `effects`, `cure` |
| Resting | `rest` (`sleep`), `camp` |
| Jobs | `read board`, `read <number>`, `talk <person>` (`ask`), `ask zeke about <topic>`, `river`, `parcel`, `accept`, `jobs` (`quests`), `abandon` |
| Lost Dutchman | `search`, `read map`, `claim`, `fame` |
| Social | `say` (`'`, `"`), `shout`: both reach **all players**, not just the room |
| System | `quit` (`q`) |

Suggestions to players follow one style (`src/game/hints.py`): `(try typing: READ BOARD)` for a command that works right here, and `hint: ...` for any other advice. What characters say aloud is left alone.

Notes:
- `eq` (equipment) and `sc` (score) are aliased but have no handler.
- `buy` and `sell` take a quantity of 1-99: `buy jerky 5`, `buy 5 jerky`, `sell raw fish 3`, or `sell raw fish all`. With no quantity they trade one. You cannot sell more than you hold.
- `drop` drops one unit. `look` lists items on the ground, and a dropped canteen keeps its water.
- Commands are blocked during combat: `go` requires you to `attack` or `flee` first.

---

## 10. Inventory and Items

### Capacity
- **50 lb** and **20 stacks**, fixed for every character. Items that don't stack (tools, weapons, canteens) take a slot each.
- The Saddlebag adds nothing. There are no burros.
- The weight check applies even when stacking.
- Item condition (0-100) only affects sell price. Nothing wears items down.

### Equipping
Only **tools and weapons** are equippable, one of each category at a time.

### Items

**Tools** (the Gold Pan and Pickaxe wear out, see [Tool wear](#tool-wear); the others never do)
| ID | Item | Price | Wt | Use |
|---|---|---|---|---|
| 1 | Gold Pan | $10 | 2.0 | Required to `pan` |
| 2 | Pickaxe | $30 | 8.0 | Required to `mine` |
| 3 | Shovel | $8 | 6.0 | No use |
| 4 | Fishing Pole | $4 | 3.0 | Required to `fish` |
| 5 | Lantern | $6 | 2.0 | Required to `mine` in caves |
| 6 | Compass | $10 | 0.5 | No use |
| 7 | Rope | $3 | 5.0 | No use |

**Containers**: Canteen $3 (holds 6 drinks), Large Canteen $6 (holds 12 drinks), Saddlebag $12 (no effect). See [Canteen and water](#canteen-and-water).

**Weapons / ammo**: Colt Revolver $25 (dmg 25), Hunting Knife $8 (dmg 10), Rifle $45 (dmg 35, **not sold anywhere**), Revolver Ammo $2, Rifle Ammo $3. The weapon damage values in the DB are **not used** by combat, which has its own fixed damage numbers (section 13).

**Food** (hunger restored)
Beef Jerky $1 (+15), Hardtack $0.50 (+10), Canned Beans $1.50 (+25), Canned Peaches $2 (+20), Fresh Bread $0.75 (+20), Cooked Fish $1 (+30), Snake Meat $0.50 (+20), Raw Fish $0.50 (+10).
Raw fish and snake meat can be eaten as is. There is no cooking.

**Drinks** (thirst restored)
Water (+25, free, never stocked), Sarsaparilla $0.50 (+20), Coffee $0.25 (+15), Whiskey $2 (+10). The Whiskey and Coffee side effects in their descriptions aren't implemented.

**Medicine**: Bandages $1 (+15 HP), Healing Tonic $3 (+35 HP), Fatigue Tonic $2.50 (-40 fatigue), Antivenom $5.

**Ore**: see the assay table in section 12.

**Misc**: Tobacco, Playing Cards, Lucky Horseshoe, Newspaper, Mining Claim Deed ($25), Wanted Poster, Stolen Goods ($8, dropped by Bandits, sold to Henderson). None have effects. The four map pieces are covered in [section 15](#15-the-lost-dutchman).

### Canteen and water

(`src/game/water.py`.) Each canteen tracks how much water it holds. `inventory` shows the level, e.g. `Canteen [4/6 drinks]` or `[empty]`.

| | Canteen | Large Canteen |
|---|---|---|
| Capacity | **6 drinks** | **12 drinks** |
| One drink | +25 thirst | +25 thirst |

New and existing canteens start **full**.

**`drink`** (also `drink water`, `drink from canteen` and `use canteen`) takes one drink from the first canteen that has water. It is refused when the canteen is empty, or when thirst is already 100 (the water is kept).

**`fill`** (alias `refill`) tops up every canteen you carry:

| Source | Where | Cost | Water |
|---|---|---|---|
| Town well | Town Square | Free | Clean |
| Saloon barrel | Dusty Nugget Saloon | $0.10 | Clean |
| Oasis | Oasis cells | Free | Clean |
| River | River cells | Free | **Tainted** (murky) |

- A drink from a **tainted** canteen has a **15% chance** of a mild poisoning (severity 1, the normal poisoned effect: cured by antivenom or the doctor, and it blocks `rest`).
- Clean water does **not** wash a tainted canteen clean. The tainted water has to run out first, and the flag clears when the canteen is empty.
- `fill` is refused during combat, when no water is here, when every canteen is already full, or when you can't afford the saloon's $0.10. You are never charged for a refill that adds nothing.
- Water level and the tainted flag are saved with the canteen. Existing databases need the new columns; see below.

**Existing databases.** Re-run `scripts/init_db.sql`. It adds the `water` and `water_tainted` columns with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, and updates the Town Square description to mention the well.

---

## 11. Economy

### Shops
| NPC | Location | Sells | Buys |
|---|---|---|---|
| Mr. Henderson | Mercantile | Pan, pickaxe, shovel, pole, lantern, compass, rope, canteens, revolver, knife, ammo, food (jerky, hardtack, beans, peaches, bread), bandages | **ore, misc, food** |
| Old Murphy | Livery | Saddlebag only | nothing |
| Bartender Jake | Saloon | Whiskey, Sarsaparilla, Coffee | nothing |
| Doc Morrison | Doctor's Office (room 9) | Bandages, Antivenom, Healing Tonic, Fatigue Tonic | nothing |
| The Assayer | Assay Office | Mining Claim Deed | ore |

- `list` shows what is for sale; `shop`, `browse`, `wares` and `goods` do the same. `look` suggests it in every shop and at the Gazette.
- Shop stock is **infinite**.
- Buy price = base price. There are no markups or haggling. Shop prices do not change; only assay ore prices do (see section 12).
- Sell price = **50% of base x condition%**, minimum $0.01.
- **Food** can be sold to Henderson (a Raw Fish sells for $0.75). Tools, weapons and drink **cannot be sold**.
- **Ore is worth more at the Assay Office**: it pays the full current market price (section 12), while Henderson pays 50% of the base price.

### Bank (Bank of Goldfield, room 6)
`deposit <amount>`, `withdraw <amount>`, `balance`. Amounts must be whole cents. There is no interest.
**[STUB]** A 5% / 30 game-day storage fee function exists but is never called.

---

## 12. Activities

### Shared rules
- All three activities need fatigue **below 95**. Each attempt adds fatigue **even on failure**. There is a warning at 75.
- Tools only need to be **in the inventory**, not equipped. The pan and pickaxe wear out (see [Tool wear](#tool-wear)).
- No game-time cost and no cooldown: you can repeat commands at once.
- Each map cell has a fixed hidden luck bonus of -10% to +10% for each activity. Rich and poor spots are stable.

### Panning (`pan`)
| | |
|---|---|
| Needs | River terrain and a Gold Pan |
| Fatigue | +3 |
| Success | 60% base, +/-10% by location (about 50-70%), **minus 5 points per pan already done at this spot** (floor 15%) |
| Find | Dust 60% (1 Gold Dust), Flakes 25% (2 Dust), Nugget 12% (1 Nugget), Large Nugget 3% (2 Nuggets) |
| Value | About $8.00 per success at base prices: **about $4.80 per pan at a fresh spot** ($1.60 per fatigue) |

**Spots wear out.** Each river cell has its own wear, shared by every player. A pan adds 1 wear (hit or miss) and wear fades by 1 per real minute. At 3 wear the game warns that the spot is picked over. Moving along the river costs fatigue, so working a spot 4-5 times and then moving on pays about 60-95% of the fresh rate. Camping one spot for a whole fatigue bar pays far less. Wear is in memory and resets on restart.

### Mining (`mine`)
| | |
|---|---|
| Needs | Mine or cave terrain and a Pickaxe. **Caves also need a Lantern** |
| Fatigue | +5 |
| Cave-in | **5% per swing**: 5-15 damage (checked before the ore roll) |
| Success | Mine 70%, cave 65%, Lost Dutchman 85%, +/-10% by location |
| Quantity | 1, with a 15% chance of 2 (40% at the Lost Dutchman) |

| Ore | Mine | Cave | Lost Dutchman |
|---|---|---|---|
| Copper | 30% | 5% | 2% |
| Quartz | 27% | 5% | 3% |
| Silver | 23% | 20% | 10% |
| Gold Ore | 15% | 40% | 45% |
| Gold Nugget | 5% | 30% | 40% |

Mining pays more as the trip gets harder, measured against panning at a fresh spot ($1.60 per fatigue). At base prices:

| Where | Per swing | Per fatigue | vs panning |
|---|---|---|---|
| Abandoned mine | about $7.65 | $1.53 | 0.96x |
| Cave | about $12.20 | $2.44 | 1.5x |
| Lost Dutchman | about $21.30 | $4.27 | 2.7x |

`tests/test_economy_balance.py` computes these from the real constants and fails if the ratios drift.

A cave-in that takes you to 0 health is a death (see [Death](#death)).

### Fishing (`fish`)
| | |
|---|---|
| Needs | River terrain and a Fishing Pole (no bait is used) |
| Fatigue | +2 |
| Success | 55% base. Dawn (5-7) +15%, dusk (17-19) +15%, night (21-04) -10%, +/-10% by location |
| Catch | Small 40% (1 fish), Medium 40% (1), Large 15% (2), Trophy 5% (3) |

All catches give **Raw Fish** (+10 hunger, or $0.75 each to Henderson). Fishing is a modest income (about $0.26 per fatigue) and mainly a food source.

### Assay Office (`appraise`, `prices`, `assay`)
The assayer pays the **current price**, which drifts around these base prices. There is no purity or fee.

| Ore | Base price | Market |
|---|---|---|
| Gold Nugget | $20.00 | Gold |
| Gold Ore | $19.00 | Gold |
| Silver Ore | $11.00 | Silver |
| Quartz Crystal | $6.00 | Quartz |
| Copper Ore | $5.00 | Copper |
| Gold Dust | $4.00 | Gold |

**Price swings** (`src/game/market.py`). Each market has a multiplier that does a random walk every survival tick (30 s): it moves up to 3% at random and is pulled 10% of the way back toward normal, and it stays between **70% and 130%** of base. Gold nuggets, dust and ore move together. Prices are in memory and reset to normal on restart.

- `prices` (at the Assay Office) lists each ore's current price, its change from normal and its trend (rising, falling or steady).
- `appraise` and `assay` use the same current prices.

- `assay` (alone), `assay all` and `assay everything` sell **all** ore.
- `assay <name>` sells the **whole stack** of every ore matching the name. There is no partial sale command.
- Claims on the Lost Dutchman are registered here too (see [The Lost Dutchman](#15-the-lost-dutchman)).

### Tool wear

(`src/game/tools.py`.) The Gold Pan and Pickaxe lose **3 condition per use**, so a tool lasts **34 uses**: about one full fatigue bar of panning, or a bit over one of mining. A tool at 0 **snaps and is removed**, and a new one costs $10 (pan) or $30 (pickaxe).

- The best-condition copy is used, so a spare never hurts.
- The player is warned once at 20 condition and again at 10.
- Selling a worn tool is not possible, but condition shows in `inventory` once below 100.
- At base prices, replacement costs about 6% of panning income and about 11% of normal mining income. The Pan and Pickaxe together ($40) fit in the $50 starting money.

### Money loop today
Panning is the easy income near town, but spots wear out, so it pays about $1.0-1.5 per fatigue once you move along the river. Mining pays more the farther and riskier it gets (mine, cave, Lost Dutchman). Fishing and selling food add a little. Tools wear out, a night's rest costs $5, and death costs a quarter of carried gold, so the money has things to do. Ore prices move, so the timing of a sale matters a little. Bounties pay $10-100 per outlaw, but only after a fight with a Bandit-class enemy.

---

## 13. Combat

### Encounters (`src/game/combat.py`, `src/commands/combat.py`)
Rolled **only when moving into a wilderness cell**. Not rolled in town, while resting, or during activities. Each enemy listed for the terrain is rolled separately in order, and the first success starts the fight.

| Terrain | Encounter chances (%) per move |
|---|---|
| Desert | Rattlesnake 15, Bandit 5, Hostile Prospector 3 |
| Mountain | Rattlesnake 10, Claim Jumper 8, Hostile Prospector 5 |
| River | Rattlesnake 8, Bandit 3 |
| Road | Bandit 10, Rattlesnake 5 |
| Cave | Rattlesnake 12, Claim Jumper 10 |
| Mine | Claim Jumper 15, Hostile Prospector 8 |

At **night every chance is x1.5** (rounded down).

### Enemies
| Enemy | HP | Damage | Accuracy | Dodge | Special | Loot |
|---|---|---|---|---|---|---|
| Rattlesnake | 15 | 5-12 | 70% | 40% | 60% poison on hit | Snake Meat 80% |
| Bandit | 40 | 8-18 | 60% | 25% | bounty $15-35 | Stolen Goods 50% |
| Claim Jumper | 35 | 10-20 | 55% | 20% | bounty $20-40 | Gold Nugget 40% |
| Hostile Prospector | 30 | 6-14 | 50% | 15% | none | Gold Dust 60%, Pickaxe 20% |

A Bandit or Claim Jumper is "wanted" 20% of the time and displays a bounty.

### Round flow
Turn based. Each `attack` is one round: the player attacks, and if the enemy survives it always counterattacks.

**Player attack**
| Setup | Base damage | Hit chance |
|---|---|---|
| Fists | 5 | 70% |
| Pickaxe equipped | 5 | 70% |
| Hunting Knife equipped (new characters start with it equipped) | 10 | 70% |
| Revolver equipped, with ammo | 15 | 85% |

- Damage = base + random(-2..+5), minimum 1.
- The enemy's dodge is a second roll, so **effective hit chance = hit chance x (1 - dodge)**. Revolver vs Rattlesnake is 51%, and fists vs Bandit is 52.5%.
- A revolver shot uses one round of ammo whether it hits or misses.
- No crits, armor, skills, or fatigue effects on combat.

**Enemy attack**: accuracy roll, then damage in range. Snakes can also poison. A wound effect may follow big hits.

**Flee**: chance to escape is Rattlesnake 70%, Bandit 50%, Claim Jumper 55%, Prospector 60%. A failed flee gives the enemy a free attack. You can retry without limit.

**Victory**: each loot entry is rolled separately. No XP. Killing a wanted enemy records its bounty (see section 14).

### Defeat
When health reaches 0 in a fight (from an attack round or a failed flee), combat ends and the death rule applies (see [Death](#death)).

---

## 14. Bounty System

(`src/game/bounty.py`; in memory only.)

- **3 criminals** are generated at server start, with a random name, 40% chance of an alias, a crime and a description.
- Danger level: 50% Low ($10-25), 35% Dangerous ($25-50), 15% Extremely Dangerous ($50-100).
- `wanted` at the Sheriff's Office shows the posters.
- Criminals can also **spawn as random encounters** while travelling: desert 3%, mountain 5%, road 8%, cave 4%, other 2%, x1.5 at night. They fight like a Bandit with stronger stats: HP 45 / 60 / 75 and max damage 20 / 25 / 30 by danger level.
- `bounty` shows captured criminals and, at the Sheriff's Office, `bounty collect` pays them out. After each payout there is a 50% chance a new criminal is generated if fewer than 5 are active. A new criminal also appears whenever the last one is captured, so the board never empties.

**Capture**: killing an enemy spawned from a wanted poster marks that criminal captured by you. Killing one of the random "wanted" Bandits or Claim Jumpers (20% of those encounters) records a new, already-captured outlaw with the displayed bounty. If another player already captured the same criminal, nothing is recorded. Collect at the Sheriff's Office (room 7) with `bounty collect`.

---

## 15. The Lost Dutchman

(`src/game/quest.py`, `src/commands/quest.py`.)

### Map pieces
Each piece is given only to a character who doesn't already carry it. Pieces always fit in the pack and can be dropped for another player.

| Piece | Source |
|---|---|
| SW | `search` at a named landmark: 25% per try, +5 fatigue |
| SE | `mine` in a cave: 10% per swing |
| NE | Comes with the bounty on any outlaw from a wanted poster |
| NW | Miss Wells at the Gazette (room 8) sells it for $50 once you carry the other three |

`list` at the Gazette gives rumors about the pieces you're missing.

### Clues
`read map` shows one clue per piece, worked out from the mine's real position: a 10-wide band across (SW), a 4-tall band down (SE), the direction from the nearest landmark (NE) and which sides are open (NW). With all four, `read map` and `wildmap` give the exact spot. The mine can be found and dug without the map.

### Claiming and victory
(`src/game/claim.py`.)
1. Buy a Mining Claim Deed ($25) at the Assay Office.
2. `claim` at the mine, carrying the deed and all four map pieces, to stake it.
3. `claim` at the Assay Office to register it. This uses up the deed and wins the game.

Dying before registering loses the stake, but not the map or the deed. Every character can win once and keeps playing afterwards. The win is announced to everyone online, `who` shows a title, and `fame` lists the first 20 winners with the first marked as the discoverer. Claims are saved in `mine_claims`.

### World seed
A new world uses `WILDERNESS_SEED`, or a random seed if it isn't set. Existing worlds are loaded from the database and never change.

---

## 16. Notice Board and Jobs

(`src/game/jobs.py`, `src/commands/jobs.py`.)

`read board` in the Town Square lists nine notices and `read <number>` shows one. Notices name someone in town; `talk <person>` hears them out, `accept` takes the job just offered, `jobs` shows progress and `abandon` gives it up. `look` now lists the people in a room.

**Zeke Tuttle** (`src/game/zeke.py`, `src/commands/zeke.py`; written up in [zeke-tuttle.md](../characters/zeke-tuttle.md)) sits by the board. The first `talk zeke` is a speech in six parts, 5 seconds apart: the legend, a hint about the map, survival and a choice of `river` or `parcel`. Typing anything makes him finish at once. After that he gives the most pressing advice for the character's condition, and tells a story when there is nothing urgent. `ask zeke about <topic>` answers a question. `characters.met_zeke` and `characters.deaths` are what he remembers.

Each character has one job at a time, saved in `character_jobs`.

| Job | Giver | Goal | Pay |
|---|---|---|---|
| Bandits | Red, Saloon | Beat 3 bandits. While hunting, each desert or road step has an extra 15% chance of one | $45 |
| Parcel | Mr. Henderson | Carry it to Doc Morrison | $8 |
| Fish | Bartender Jake | Bring 3 raw fish | $12 |
| Shortcut (trap) | Slim, Livery | Two 30-health bandits, one after the other | $18 |
| Box (trap) | Mr. Smith, Saloon | A rattlesnake | $8, or $12 for taking the box to the Sheriff instead |

Honest jobs can be repeated 24 real minutes (one game day) after they are paid.

Traps warn on the first wilderness step and spring on the second. They can be abandoned before that. A sprung trap is over for good, whether the player wins, flees, dies or disconnects, and only winning pays.

Items carried for a job can't be dropped or sold.

**Directions to the river** (`src/game/directions.py`): Mr. Henderson gives them when you buy a Gold Pan or Fishing Pole, or talk to him while carrying one, and Jake gives them with his fish job. They follow the shortest walkable route on this world's map.

---

## 17. Not Implemented

| Feature | Status |
|---|---|
| **Burros** (max 3, extra storage, care) | No code or data. Only dialogue text. |
| **Poker / Dapper Dan** | Playing Cards item and the Saloon room only |
| **Cave and mine interiors** | Entrance cells only |
| **Cooking** | None |
| **Weapon and other tool durability** | None. Only the Gold Pan and Pickaxe wear out |
| **Trading, whisper, room-local chat, PvP** | None. `say` is global |
| **Leaderboards, world events** | None |
| **Newspaper hints, bank interest, shop price changes** | None. Only assay ore prices move |
| **Night travel danger** (beyond encounter x1.5) | Deferred in the plan |

---

## 18. Known Bugs and Inconsistencies

### Fixed in the `fix/id-mismatches-and-core-bugs` branch
- Hard-coded item and room IDs now match `scripts/init_db.sql` (revolver 20, ammo 25, Assay Office room 5, Sheriff room 7, Doctor room 9, Antivenom 81, Snake Meat 36). `tests/test_seed_data_ids.py` fails if they drift again.
- Bandits now drop **Stolen Goods** (new item 76, $8) instead of a map piece.
- Bounty capture and combat defeat are wired up (sections 13 and 14).
- Every death now goes through one rule (see [Death](#death)).
- Fatigue and health now have a recovery path (see [Resting](#resting)).
- The canteen has a capacity, refills and tainted river water (see [Canteen and water](#canteen-and-water)).
- The ore economy is rebalanced: mining scales with risk, panning spots wear out, tools wear out, fish are sellable, `buy`/`sell` take quantities, and assay prices drift (see sections 11 and 12).
- Antivenom cures poison.

Re-run `scripts/init_db.sql` on an existing database to add item 76.

### Other issues
- `map` draws the wrong town layout.
- `eq` and `sc` aliases have no handler.
- `can_perform_action` and the generic activity-fatigue helpers in `survival.py` have no callers. Fatigue gating is done inside each activity module instead.
- On a status-effect upgrade, the stat penalties keep the old severity's values.
- `say` and `shout` are broadcast to everyone, not the room.
- Oasis panning is blocked (river only), so the oasis terrain-bonus code is dead.
- `assay` still sells whole stacks; `sell_specific_ore` (partial sales) exists but isn't wired to a command.
- Rifle exists but isn't sold anywhere.

---

## 19. Improvement Opportunities

A starting list for the gameplay discussion. Each is grounded in the gaps above.

**Fix first (correctness)**
1. ~~Reconcile hard-coded IDs with the seed data.~~ Done.
2. ~~Wire up bounty capture and player defeat.~~ Done.
3. ~~Make antivenom cure poison.~~ Done.

**Survival loop**
4. ~~Add `sleep` / `rest`.~~ Done (see [Resting](#resting)).
5. ~~Give the canteen a capacity and refills.~~ Done (see [Canteen and water](#canteen-and-water)).
6. Apply Exhausted, Dehydrated and Starving automatically and use their penalties.
7. ~~Add a death penalty.~~ Done (see [Death](#death)).

**Economy**
8. ~~Rebalance the ore income.~~ Done (see section 12).
9. ~~Make fish sellable and let `buy` / `sell` take quantities.~~ Done. Cooking is still open.
10. ~~Add assay price variation.~~ Done. Assay purity or fees, and more uses for surplus gold (bank interest, upgrades), are still open.

**Exploration and goals**
11. ~~Build the map-piece, mine-claim and victory chain.~~ Done (see [The Lost Dutchman](#15-the-lost-dutchman)). Mine interiors are still open.
12. Give compass, lantern, rope and shovel real jobs. Right now they are decorations.
13. Add cave and mine interiors.
14. Use weather and night for gameplay: travel penalties, storm shelter, and so on.

**Content and multiplayer**
15. Burros, poker, room-local chat, trading and leaderboards, per the existing plan.
