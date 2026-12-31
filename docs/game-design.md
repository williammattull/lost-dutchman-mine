# Lost Dutchman Mine: Game Design

**Status: first draft, for editing.** This says what the game should feel like and why. When a new feature is planned, check it against this page. When a decision changes, change it here first.

Other documents cover the rest:
- [PROJECT_PLAN.md](../PROJECT_PLAN.md): what to build, and in what order
- [current-game-mechanics.md](mechanics/current-game-mechanics.md): what the code does today, with exact numbers (contains spoilers)
- [characters/zeke-tuttle.md](characters/zeke-tuttle.md): the old-timer at the notice board, who he is and how to write him

Each point is marked:
- **[Decided]**: chosen or approved while building the game
- **[Proposed]**: a suggestion that still needs a yes, a no or a rewrite

---

## 1. Vision

You are a prospector with $50, a knife and a rumor. Somewhere in the Superstition Mountains is the richest gold mine in Arizona, and everyone who went looking for it is either dead or lying.

The game is a multiplayer text adventure set in the 1860s, inspired by the 1989 Amiga game *Lost Dutchman Mine*. **[Decided]**

**It should feel like** *(all [Proposed])*
- **A gamble.** Every trip into the desert asks: one more swing, or turn back while I can still walk?
- **A place.** Goldfield has people with names, grudges and bad spelling.
- **A tall tale.** The best thing to take away is a story worth telling the other players.

**It should not become** *(all [Proposed])*
- A grind, where the right answer is to repeat one command for an hour
- A simulator, where staying alive is a chore and not a decision
- A race that one player wins and everyone else loses

### Tone
Dry frontier humor, played straight. The world is dangerous, and the people in it are funny without knowing it. Keep descriptions short: two or three sentences, one good detail. Prefer a good story to strict history. **[Proposed]**

---

## 2. The player's journey

| Stage | The player is asking | What the game offers |
|---|---|---|
| **First 10 minutes** | What do I do? | Zeke's tale and a first choice, the notice board, a short job, a canteen to fill, a first walk into the desert |
| **First hour** | How do I make a living? | Panning, fishing, honest jobs, better gear, the first death |
| **Middle** | How far can I go? | Mines and caves, bounties, traps, the first map pieces |
| **The hunt** | Where is it? | Four map pieces, the clues, the long walk, the claim |
| **Afterwards** | Why stay? | A title, the hall of fame, the richest ore. *This stage is thin today.* |

The stages are **[Proposed]**. The times are targets and have not been measured.

A new player should reach their first real decision within five minutes, without reading `help`. **[Proposed]**

---

## 3. Design rules

### Fairness
1. **Every trap gives itself away.** There is a clue in the notice and another in what the person says. **[Decided]**
2. **There is always a way out.** A warning comes before the danger, and the player can still turn back. **[Decided]**
3. **Danger can be beaten by someone prepared.** A trap should favor a player with basic gear and punish one without. **[Decided]**
4. **Beating danger pays.** Knowingly walking into a trap should be a real choice. **[Decided]**
5. **Survival advice is always true.** People may lie about gold, shortcuts and ghosts. They never lie about water, food or medicine. **[Decided]**
6. **Not everything odd is a trap.** Some honest things look suspicious, so players have to judge. **[Decided]**

### Death
Death should sting without ending the story. You lose a quarter of the gold you carry and any mine stake you haven't registered. You keep your gear, your map and your bank balance. **[Decided]**

### Winning
- **Everyone can win**, once each. The first is honored as the discoverer. **[Decided]**
- **Winning takes the whole journey:** four map pieces from different parts of the game, a deed, and getting home alive. **[Decided]**
- **Luck can find the mine, but not claim it.** Anyone may stumble on it and dig. **[Decided]**
- **The game goes on after winning.** **[Decided]**

### Guiding the player
- `(try typing: READ BOARD)` is for a command that works right here. **[Decided]**
- `hint: ...` is for any other advice. **[Decided]**
- Point people toward things and let them find the answer. Never give away the mine's location or the solution to a trap. **[Proposed]**
- Every new command needs one place in the world that suggests it. **[Proposed]**

### Other players
- One player's progress never blocks another's. Jobs, traps and claims belong to each character. **[Decided]**
- Shared things, like worn-out panning spots, should nudge players apart and not lock anyone out. **[Proposed]**
- Players can't attack each other. That is true today because it hasn't been built. **[Proposed]** as a rule.

---

## 4. Risk and reward

**Farther and more dangerous should always pay better.** **[Decided]** Fatigue is the real currency, because it limits how much anyone can do before resting.

| Activity | Pays per point of fatigue | Risk |
|---|---|---|
| Fishing | about $0.26 | Low. Mainly food |
| Panning, moving along the river | about $1.00 to $1.50 | Low |
| Abandoned mine | about $1.53 | Cave-ins, claim jumpers |
| Cave | about $2.44 | The same, plus a longer walk and a lantern |
| Lost Dutchman | about $4.27 | The farthest walk in the game |

These come from the mechanics document, at normal ore prices and before the cost of walking there.

**What it costs to win:** a pickaxe ($30), a lantern ($6), the Gazette's map piece ($50) and the deed ($25) come to **$111**. A revolver and ammunition add $27. One full day of panning can earn about that much, so finding the mine is limited by courage and distance more than by money.

### Targets *(all [Proposed], none measured)*
- A careful new player earns enough for a pickaxe and lantern on the first trip.
- A first win takes three to five hours of play.
- A death costs about ten minutes of progress.
- Jobs are worth doing for the money as well as the story.

---

## 5. Decisions

| Decision | Why |
|---|---|
| Everyone can win | A single winner would end the game for everybody else |
| The map pieces come from four activities | It makes the hunt a tour of the whole game |
| The stake must be carried home | The walk back is the final test |
| False notices can lead into danger | Reading people becomes a skill, and players have a reason to warn each other |
| Traps spring once | A trap is a story, not a source of income |
| Honest jobs repeat after a game day | There is always some work, but it can't be farmed |
| New worlds get a random map | The mine's location can't be looked up |
| One style for hints | Players learn the commands by playing |

---

## 6. Open questions

**For playtesting to answer**
1. **Do jobs pay enough?** They were raised to compete with panning, which averages almost $5 an attempt: $45 for Red's bandits, $8 for the parcel and $12 for the fish. Do players now choose them, or rely on them too much?
2. Is the ambush fair? In a simulation, a healthy player with the starting knife won about 78% of the time.
3. How long does it really take to find each map piece?
4. Do hunger and thirst create decisions, or just chores?
5. Does the walk to the mine feel epic or tedious?

**For you to decide**
6. What keeps a player here after winning?
7. How much should players help or hinder each other: trading, parties, rivalry, fighting?
8. Is there anything worth saving up for? Once a player owns the basic gear, gold has little use.
9. How many people should one world be built for: a few friends, or a public server?

---

## 7. Where the design points next

Suggested by the gaps above, and not a schedule. **[Proposed]**

1. **Tune job pay and danger** from playtest notes.
2. **The crooked partner.** A notice whose author robs you, then turns up on the Sheriff's wanted board.
3. **Something to spend gold on.** Burros are already in the plan and would make long trips easier.
4. **Poker with Dapper Dan.** A gamble in town to match the gamble in the desert.
5. **The mine's interior,** with its spiders and rope. The place everyone is looking for should be the most memorable room in the game.
