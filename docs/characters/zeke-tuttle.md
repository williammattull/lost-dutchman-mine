# Zeke Tuttle

**Status: first draft, for editing. He isn't in the game yet.** Zeke is the crazy old-timer at the notice board. He greets new players, explains the board, and is the person to ask whenever you don't know what to do next.

Part 1 says who he is. Part 2 says how to write and build him. As in the [game design](../game-design.md), points are **[Decided]** or **[Proposed]**. Everything here is **[Proposed]** except what was asked for: a crazy old-timer at the board, who gets new players started with a choice of paths, explains the board, tells anecdotes, and serves as an oracle.

> **The one rule: his stories are nonsense, and his advice is never wrong.**

---

# Part 1: Character sheet

| | |
|---|---|
| **Name** | Ezekiel Tuttle. Everyone says Zeke |
| **Age** | "Seventy, or else sixty twice" |
| **Found** | On an upturned bucket beside the notice board, day and night |
| **Trade** | Prospector, retired. He says the desert retired him |
| **Looks** | Sun-cured, more beard than face, one boot older than the other, a hat with a bite out of it |
| **Always carrying** | A mule's halter, with no mule in it |
| **Wants** | His mule Gertrude back, and someone to listen |
| **Fears** | Dying before he has passed on what he knows. He'd never say so |
| **Believes** | The desert is a person, that she cheats at cards, and that she likes him |

**What you see when you examine him:**

> A sun-cured old man on an upturned bucket, talking to an empty halter. He stops when you come near, as if the halter had asked for privacy.

## His story

He came to the Superstitions as a young man to spend one summer looking for gold. That was thirty-some summers ago.

He says he found the Lost Dutchman Mine once, on a Tuesday, and had lost it again by supper. Nobody believes him. **The game never says whether it's true.**

Every prospector he started out with is dead, most of them from something small: an empty canteen, one more swing of the pick, a trail that looked shorter. That's why he sits at the board. He can't stop people from going out there, so he makes sure they know what his friends didn't.

## Personality

| He is | He isn't |
|---|---|
| Cheerful about terrible things | Cruel or gloomy |
| Certain of everything | Boastful. The mule is the hero of his stories |
| Kind, by way of insults | A scold |
| Odd because he spent too long alone | Ill, drunk, or a joke about either |
| Sharper than he looks | Secretly a wizard, a ghost or the Dutchman |

## People he knows

| Who | What he thinks |
|---|---|
| **Gertrude**, his mule | The love of his life. She left after an argument. Notice 9 is his |
| **Mr. Henderson** | "Honest. It's cost him a fortune." |
| **Doc Morrison** | "He's stitched me so often I'm more thread than man." |
| **Miss Wells** | Prints his stories and calls them corrections |
| **Red** | Approves of her. She laughs at his jokes |
| **Dapper Dan** | Owes Dan a hat |
| **Slim and Mr. Smith** | Never says a word against them. He goes quiet and looks at your boots |
| **The Dutchman's ghost** | They nod to each other |

## How he talks

- Short sentences. A plain fact, then a swerve.
- He answers the question he was asked, sooner or later.
- He asks Gertrude's halter for a second opinion, and she usually disagrees.
- He calls people *pilgrim* until they have died once. After that, he calls them *neighbor*.
- He uses few dropped letters and no spelled-out accent. *Ain't* and *reckon* are plenty.

| Sounds like Zeke | Doesn't |
|---|---|
| "Water's free at that well. Dying's free too, but there's a wait." | "Yeehaw! Ya gots ta git yerself some worter, sonny!" |
| "I had a partner who never turned back. Good man. Very flat." | "The desert is dangerous. Be careful." |
| "Gertrude says east. I'd go east." | "Your objective is the Mercantile." |

---

# Part 2: Design guide

## What he is for

1. **Greeter.** Gives a new player a first choice within a minute of arriving.
2. **Teacher.** Explains the notice board.
3. **Oracle.** Tells anyone, at any point in the game, what to do next.
4. **Storyteller.** Gives the town a voice worth coming back to.

## Rules for writing him

1. **Useful first, or useful last, but always useful.** Every speech has one thing the player can act on.
2. **Three sentences of story at most.** Then the advice, then the suggestion.
3. **His advice is always true.** The game already promises this for water, food and medicine. Zeke goes further: it covers everything he tells you to do.
4. **Never spoil.** He doesn't reveal where the mine is, name a trap, or say which notices are false. He teaches people to judge for themselves.
5. **He knows only what he could know.** He can see that you're limping or carrying an empty canteen. He hears town gossip. He never quotes numbers such as "health 24".
6. **Commands stay out of his mouth.** The game adds `(try typing: ...)` on its own line, in the usual style.
7. **He never blocks anyone.** Players can ignore him forever and lose nothing.
8. **Never the same story twice running.**

---

## First meeting

A new player sees him in the square, and the welcome message points to him. `talk zeke` gives:

> The old man looks you over from hat to boots. "New! I can tell. You've still got all your water and all your opinions."
>
> "Zeke Tuttle. This here's Gertrude." He holds up an empty halter. "She's out."
>
> "I came for one summer, thirty-some summers back. Everyone I came with was stronger than me, and I'm the only one left. Know why? I turn around. Best trick there is. When the canteen's half gone, turn around."
>
> "Now then. Two ways to start in this town. There's gold in the river, for anyone who'll get their knees wet. **Or** there's honest money for carrying a parcel, and you'd never leave the shade. Which'll it be?"
>
> (try typing: RIVER or PARCEL)

### The two paths

Both begin next door at the Mercantile, so neither choice is wrong. Choosing only gives directions. It locks nothing, and a player can ask about the other one afterwards.

| | **River**: the gambler's start | **Parcel**: the careful start |
|---|---|---|
| **Teaches** | Shopping, travel, water, turning back | Walking the town, talking, taking a job |
| **Steps** | Buy a Gold Pan ($10) from Mr. Henderson, who then gives directions to the river | Talk to Mr. Henderson, accept, carry the parcel to Doc Morrison |
| **Risk** | Thirst, tired legs, snakes and bandits | None |
| **Pays** | About $5 a pan at a fresh spot | $8 |

**River:**

> "Ha! Wet knees it is. Henderson's, just east. He'll sell you a pan, and tell you where the river's got to. Fill up at that well whenever you pass it. When a spot stops paying, walk along a ways. The river's long and she ain't sentimental."
>
> (try typing: EAST)

**Parcel:**

> "Sensible. I was sensible once, for most of a morning. Henderson's, just east. Ask him about his parcel. By the time you've found the Doc's door you'll know this whole town, and you'll want to know where that door is, believe me."
>
> (try typing: EAST)

A player who types neither has still met him. Next time, he offers the choice again in one line.

## Explaining the board

`ask zeke about the board`:

> "Paper talks, people tell. Read the paper, sure. Then go find whoever wrote it and look them in the eye before you say yes."
>
> "Some of that board is honest work and some of it ain't, and the spelling won't tell you which. Ask yourself what a fella's *not* saying. I lost two partners to good penmanship."
>
> "One job at a time. If you don't like it, quit. Nobody'll chase you. And that one about the mule is mine, and it's *true*."
>
> (try typing: READ BOARD)

This covers what a player needs: read a notice, talk to its author, accept or walk away, hold one job at a time, and know that some notices lie.

---

## The oracle

There are two ways to use him, and both work forever:

- **`talk zeke`**: "What should I do next?" He looks at how you're doing and gives the most important advice.
- **`ask zeke about <something>`**: answers on one topic.

### What he notices, most urgent first

He speaks about the first line that fits.

| # | If you... | He tells you to... |
|---|---|---|
| 1 | are poisoned or badly hurt | see Doc Morrison |
| 2 | are thirsty or hungry | drink or eat, or where to get some if you have none |
| 3 | have staked the Lost Dutchman but not registered it | go to the Assay Office. *Now* |
| 4 | are worn out | rest at the Saloon |
| 5 | have an empty canteen | fill it at the well beside him |
| 6 | haven't chosen a first path or earned a dollar | choose: river or parcel |
| 7 | are on a job | what is left to do, without comment on whether it's wise |
| 8 | are carrying a lot of money | put it in the bank, because dying costs a quarter of what you carry |
| 9 | have all four map pieces | read the map, and buy a deed before you go |
| 10 | have one to three pieces | ask Miss Wells about the rest |
| 11 | have a pan but no pickaxe, and can afford one | think about mines, and a lantern for caves |
| 12 | have won | tell *him* a story. He's owed one |
| 13 | need nothing | a tall tale with a true lesson |

Two samples:

> *(4)* "You're walking like a man carrying himself. There's a bed in the Saloon for five dollars. I knew a fella too proud to lie down. He's lying down now."

> *(9)* Zeke looks at the four scraps for a long time, and for once he doesn't say anything funny. "Well. Buy a deed off the Assayer before you go. I didn't have one." He turns the halter over in his hands. "And then come *back*. Finding her's the easy half."

### Topics

| Ask about | Main point |
|---|---|
| water | The well is free and clean. The river is free and might poison you |
| food | Henderson sells it. A fish can be eaten as it is |
| river, gold | Buy a pan, and move along when a spot wears out |
| mines, caves | Pickaxe for both, lantern for caves. The roof sometimes comes down |
| fishing | Dawn and dusk are best |
| selling ore | The Assay Office pays better than Henderson |
| bandits, snakes | It's worse at night. Bring a gun, bandages and antivenom, and there's no shame in running |
| dying | You wake up at the Doc's with a quarter of your purse gone. What's in the bank is safe |
| rest | The Saloon for a price, or camp for free and take your chances |
| the map, the Dutchman | Four pieces, and Miss Wells hears the rumors |
| the board, jobs | As above |
| Gertrude | A different story every time |
| anyone in town | One line of gossip, from the table in Part 1 |
| anything else | "Don't know a thing about it. That's never stopped me, but Gertrude's looking." Then the list of topics |

### Questions he ducks

| Ask about | He says |
|---|---|
| **where the mine is** | "I told a man once. He went straight there, and he wasn't ready, and it was my telling that did it. Get the map. The map makes you ready." |
| **Slim, or red rags** | He looks at your boots. "Those are good boots. I'd want to know who else had walked there in theirs, and whether I could ask them." |
| **Mr. Smith, or his box** | "I never carried a thing I couldn't look at. That's all I've got to say, and Gertrude thinks it's too much." |
| **whether his story is true** | "It was a Tuesday." |

These leave a careful player warned and a careless one free to go, as the fairness rules ask.

---

## Tall tales

Told when a player needs nothing. Each one hides a true lesson.

1. **The half canteen.** "Old Pruitt drank his last drop looking at the river. Beautiful view, he said. He was a mile off. I start home at half."
   *Turn back while you still have water.*
2. **The scorcher.** "One day it got so hot my shadow went home without me. I drank double and still came back a raisin."
   *Hot weather makes you thirstier.*
3. **One more swing.** "Amos Bell was always one swing from quitting. The roof agreed with him."
   *Mines cave in. Leave while you're healthy.*
4. **The rich man.** "Met a fella with four hundred dollars in his pocket and a snake on his boot. By morning he had three hundred, and a bill from the Doc."
   *Bank your money before a trip.*
5. **The lazy river.** "I panned one spot for a week. By Friday the river was asking me for money."
   *Spots wear out. Move along.*
6. **The brave man.** "I've run from everything in that desert, and some of it twice. You'll notice who's telling the story."
   *Running from a fight is fine.*
7. **The ghost.** "I seen him too, up by the old landmarks, pointing at the rocks. I thought he was being rude. He was being *helpful*."
   *Search the landmarks.*
8. **Gertrude and the cactus.** "She didn't win. The cactus just stopped arguing."
   *No lesson. He misses her.*

---

## Building him

What he would need, once this page is agreed:

- An entry in the town's cast, added to existing worlds at startup in the same way as Red, Slim and Mr. Smith
- One saved fact for each character: whether they have met him. Everything else he notices is already known to the game
- `ask <person> about <topic>`, which could later work for the rest of the town
- `river` and `parcel` as answers, only while he is waiting for one
- The welcome message and the notice board both pointing to him
- Tests that his advice stays true. For example, if the price of a bed changes, his line must change with it

Everything he says is written in advance. He isn't connected to an AI model, so he is free to run, always in character, and can't invent bad advice.

## Questions for you

1. **Is the name right?** It has to differ from everyone else in town, so that `talk zeke` can only mean him.
2. **Is Gertrude his mule?** It explains a joke already on the board, and gives him something to want.
3. **Can she ever be found?** A long search for a lost mule would suit the game, and burros are already planned. Nothing here depends on it.
4. **Are river and parcel the right first two paths?** A third could be the legend itself, by way of Miss Wells, but two is an easier choice for a newcomer.
5. **Should he stay in the square,** or could players sometimes meet him in the desert?
