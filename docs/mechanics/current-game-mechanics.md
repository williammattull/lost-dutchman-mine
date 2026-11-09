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
15. [Not Implemented](#15-not-implemented)
16. [Known Bugs and Inconsistencies](#16-known-bugs-and-inconsistencies)
17. [Improvement Opportunities](#17-improvement-opportunities)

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
| Map pieces, Lost Dutchman victory, claiming | Not implemented |
| Multiplayer (chat, trade, leaderboards) | Only global `say`/`shout`/`who` |

`PROJECT_PLAN.md` only checks off Phase 4. It is out of date: much of Phases 3, 5 and 6 is built.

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
- Password: 6 or more characters, bcrypt hashed. No lockout and no rate limiting.
- Character name: 2-20 characters, letters, apostrophes and spaces. Names are not unique.
- One character per account.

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
Warnings fire when a stat crosses 50, 25 or 10 (for fatigue, the inverted value `100 - fatigue`). Levels: Critical <= 10, Danger <= 25, Low <= 50, Fair <= 75, Good > 75.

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
- No NPCs are interactive beyond shopkeepers. There are no dialogue trees in use.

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

Water: only the single river and the oases. There are no wells.

**Caveat**: after a server restart, the map is reloaded from the database. Elevation resets to 0 and the landmark data is reduced to room names. The seed, river path and road path are not restored.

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
| Economy | `buy`, `sell`, `list`, `balance`, `deposit`, `withdraw` |
| Activities | `pan`, `mine`, `fish`, `appraise`, `assay` |
| Combat | `attack` (`kill`, `k`, `fight`), `flee` (`run`) |
| Bounty and health | `wanted`, `bounty`, `effects`, `cure` |
| Resting | `rest` (`sleep`), `camp` |
| Social | `say` (`'`, `"`), `shout`: both reach **all players**, not just the room |
| System | `quit` (`q`) |

Notes:
- `eq` (equipment) and `sc` (score) are aliased but have no handler.
- `buy` and `sell` always trade **one** unit.
- `drop` drops one unit.
- Commands are blocked during combat: `go` requires you to `attack` or `flee` first.

---

## 10. Inventory and Items

### Capacity
- **50 lb** and **20 stacks**, fixed for every character.
- The Saddlebag adds nothing. There are no burros.
- The weight check applies even when stacking.
- Item condition (0-100) only affects sell price. Nothing wears items down.

### Equipping
Only **tools and weapons** are equippable, one of each category at a time.

### Items

**Tools** (all durability 100, not consumed)
| ID | Item | Price | Wt | Use |
|---|---|---|---|---|
| 1 | Gold Pan | $5 | 2.0 | Required to `pan` |
| 2 | Pickaxe | $15 | 8.0 | Required to `mine` |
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

**Misc**: Tobacco, Playing Cards, Lucky Horseshoe, Newspaper, Mining Claim Deed ($25), Wanted Poster, Stolen Goods ($8, dropped by Bandits, sold to Henderson). None have effects. Four map pieces (NE/NW/SE/SW) exist as items with no source.

### Canteen and water

(`src/game/water.py`.) Each canteen tracks how much water it holds. `inventory` shows the level, e.g. `Canteen [4/6 drinks]` or `[empty]`.

| | Canteen | Large Canteen |
|---|---|---|
| Capacity | **6 drinks** | **12 drinks** |
| One drink | +25 thirst | +25 thirst |

New and existing canteens start **full**.

**`drink`** (no argument) takes one drink from the first canteen that has water. It is refused when the canteen is empty, or when thirst is already 100 (the water is kept).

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
| Mr. Henderson | Mercantile | Pan, pickaxe, shovel, pole, lantern, compass, rope, canteens, revolver, knife, ammo, food (jerky, hardtack, beans, peaches, bread), bandages | **ore, misc** |
| Old Murphy | Livery | Saddlebag only | nothing |
| Bartender Jake | Saloon | Whiskey, Sarsaparilla, Coffee | nothing |
| Doc Morrison | Doctor's Office (room 9) | Bandages, Antivenom, Healing Tonic, Fatigue Tonic | nothing |
| The Assayer | Assay Office | Mining Claim Deed | ore |

- Shop stock is **infinite**.
- Buy price = base price. There are no markups, haggling or price changes.
- Sell price = **50% of base x condition%**, minimum $0.01.
- Tools, weapons, food and drink **cannot be sold**.
- **Gold is worth more at the Assay Office**: it pays full face value (section 12), while Henderson pays 50% for ore.

### Bank (Bank of Goldfield, room 6)
`deposit <amount>`, `withdraw <amount>`, `balance`. There is no interest.
**[STUB]** A 5% / 30 game-day storage fee function exists but is never called.

---

## 12. Activities

### Shared rules
- All three activities need fatigue **below 95**. Each attempt adds fatigue **even on failure**. There is a warning at 75.
- Tools only need to be **in the inventory**, not equipped, and are never worn out.
- No game-time cost and no cooldown: you can repeat commands at once.
- Each map cell has a fixed hidden luck bonus of -10% to +10% for each activity. Rich and poor spots are stable.

### Panning (`pan`)
| | |
|---|---|
| Needs | River terrain and a Gold Pan |
| Fatigue | +3 |
| Success | 60% base, +/-10% by location (about 50-70%) |
| Find | Dust 60% (1 Gold Dust), Flakes 25% (2 Dust), Nugget 12% (1 Nugget), Large Nugget 3% (2 Nuggets) |
| Value | About $7.30 per success, **about $4.40 per pan** |

### Mining (`mine`)
| | |
|---|---|
| Needs | Mine or cave terrain and a Pickaxe. **Caves also need a Lantern** |
| Fatigue | +5 |
| Cave-in | **5% per swing**: 5-15 damage (checked before the ore roll) |
| Success | Mine 70%, cave 50%, Lost Dutchman 85%, +/-10% by location |
| Quantity | 1, with a 15% chance of 2 |

| Ore | Normal | Lost Dutchman |
|---|---|---|
| Copper | 35% | 5% |
| Quartz | 30% | 10% |
| Silver | 20% | 15% |
| Gold Ore | 12% | 40% |
| Gold Nugget | 3% | 30% |

About $3.70 per success normally and **$8.10 at the Lost Dutchman**.
A cave-in that takes you to 0 health is a death (see [Death](#death)).

### Fishing (`fish`)
| | |
|---|---|
| Needs | River terrain and a Fishing Pole (no bait is used) |
| Fatigue | +2 |
| Success | 55% base. Dawn (5-7) +15%, dusk (17-19) +15%, night (21-04) -10%, +/-10% by location |
| Catch | Small 40% (1 fish), Medium 40% (1), Large 15% (2), Trophy 5% (3) |

All catches give **Raw Fish** (+10 hunger). Fish cannot be sold, so fishing is a food source only.

### Assay Office (`appraise`, `assay`)
Fixed prices per unit, with no purity, fees or fluctuation:

| Ore | Price |
|---|---|
| Gold Nugget | $10.00 |
| Gold Ore | $8.00 |
| Gold Dust | $5.00 |
| Silver Ore | $4.00 |
| Quartz Crystal | $2.00 |
| Copper Ore | $1.50 |

- `assay` (alone), `assay all` and `assay everything` sell **all** ore.
- `assay <name>` sells the **whole stack** of every ore matching the name. There is no partial sale command.
- **[STUB]** Claim registration is not implemented.

### Money loop today
Pan (about $4.40 per action, +3 fatigue) is better per fatigue than mining a normal mine (about $2.60 per action, +5 fatigue). The only reason to mine is the Lost Dutchman. Nothing makes money except ore. Bounties pay $10-100 per outlaw, but only after a fight with a Bandit-class enemy.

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
- `bounty` shows captured criminals and, at the Sheriff's Office, `bounty collect` pays them out. After each payout there is a 50% chance a new criminal is generated if fewer than 5 are active. There is **no timed respawn**, so the board can empty for good.

**Capture**: killing an enemy spawned from a wanted poster marks that criminal captured by you. Killing one of the random "wanted" Bandits or Claim Jumpers (20% of those encounters) records a new, already-captured outlaw with the displayed bounty. If another player already captured the same criminal, nothing is recorded. Collect at the Sheriff's Office (room 7) with `bounty collect`.

---

## 15. Not Implemented

| Feature | Status |
|---|---|
| **Burros** (max 3, extra storage, care) | No code or data. Only dialogue text. |
| **Poker / Dapper Dan** | Playing Cards item and the Saloon room only |
| **Map pieces** | Items exist (IDs 60-63) with no way to find, combine or read them |
| **Lost Dutchman victory / claiming** | The mine location exists. There is no claim command, deed use or win condition |
| **Cave and mine interiors** | Entrance cells only |
| **Cooking** | None |
| **Tool and weapon durability** | None |
| **Trading, whisper, room-local chat, PvP** | None. `say` is global |
| **Leaderboards, world events** | None |
| **Newspaper hints, bank interest, price variation** | None |
| **Night travel danger** (beyond encounter x1.5) | Deferred in the plan |

---

## 16. Known Bugs and Inconsistencies

### Fixed in the `fix/id-mismatches-and-core-bugs` branch
- Hard-coded item and room IDs now match `scripts/init_db.sql` (revolver 20, ammo 25, Assay Office room 5, Sheriff room 7, Doctor room 9, Antivenom 81, Snake Meat 36). `tests/test_seed_data_ids.py` fails if they drift again.
- Bandits now drop **Stolen Goods** (new item 76, $8) instead of a map piece.
- Bounty capture and combat defeat are wired up (sections 13 and 14).
- Every death now goes through one rule (see [Death](#death)).
- Fatigue and health now have a recovery path (see [Resting](#resting)).
- The canteen has a capacity, refills and tainted river water (see [Canteen and water](#canteen-and-water)).
- Antivenom cures poison.

Re-run `scripts/init_db.sql` on an existing database to add item 76.

### Other issues
- `map` draws the wrong town layout.
- `eq` and `sc` aliases have no handler.
- `can_perform_action` and the generic activity-fatigue helpers in `survival.py` have no callers. Fatigue gating is done inside each activity module instead.
- `add_item`, `sell_ore` and combat loot use `scalar_one_or_none`, which would crash if a player holds two rows of the same item with different conditions.
- On a status-effect upgrade, the stat penalties keep the old severity's values.
- `say` and `shout` are broadcast to everyone, not the room.
- Oasis panning is blocked (river only), so the oasis terrain-bonus code is dead.
- `sell_specific_ore` (partial sales) exists but isn't wired to a command.
- Rifle exists but isn't sold anywhere.

---

## 17. Improvement Opportunities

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
8. Rebalance the ore income: panning beats mining, and mining a normal mine is barely worth the fatigue.
9. Make fish sellable or cookable, and let `buy` / `sell` take quantities.
10. Add price variation, assay purity or fees, and a use for surplus gold (bank interest, upgrades).

**Exploration and goals**
11. Build the map-piece, mine-claim and victory chain (the intended end game).
12. Give compass, lantern, rope and shovel real jobs. Right now they are decorations.
13. Add cave and mine interiors.
14. Use weather and night for gameplay: travel penalties, storm shelter, and so on.

**Content and multiplayer**
15. Burros, poker, room-local chat, trading and leaderboards, per the existing plan.
