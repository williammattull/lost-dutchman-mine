# Guided Playtest

A script for playing the game and finding out whether it's fun, clear and fair. It has five short sessions. Do them in order, but stop whenever you like: each one is useful on its own.

To check that rooms and exits work, use [manual_test.md](manual_test.md) instead.

**The one rule:** don't fix or excuse anything while you play. If you're confused, that is the finding. Write it down and carry on.

This guide contains mild spoilers about how jobs work. It doesn't say where the mine is or which notices to trust.

## Before you start

1. Start the game (see the [README](../../README.md)).
2. Record the session, so you don't have to remember exact words.

   macOS:

   ```bash
   script playtest-1.log telnet localhost 4000
   ```

   Linux:

   ```bash
   script -c "telnet localhost 4000" playtest-1.log
   ```

   Type `quit` to finish. Use a new number for each session. Git ignores `.log` files.
3. Create a **new character** for session 1, and keep it for the rest.
4. Copy the [notes page](#notes-page) somewhere you can type while playing.

Write down the real time and your money (`balance`) at the start and end of each session. Those two numbers answer most of the balance questions.

---

## Session 1: The first ten minutes

**Finding out:** does a new player know what to do?

Don't type `help` until you're truly stuck, and note the moment you do.

1. Create the character and read what's on the screen. What do you want to do first?
2. Follow the hints. Talk to Zeke, and let him finish without hurrying him.
3. Make the choice he offers. Then read the notice board and at least three notices.
4. Hear out someone a notice names with `talk`, then decide whether to `accept`.
5. If you took a job, check it with `jobs`.
6. Go back to Zeke and ask him about something you're unsure of.
7. Stop after ten minutes, wherever you are.

**Write down**
- How long until your first real decision? (The target is five minutes.)
- Was Zeke's speech too long, too slow or about right? What do you remember from it?
- Anything you asked Zeke that he couldn't answer
- Every command you typed that the game didn't understand
- Any `(try typing: ...)` or `hint:` that was missing, wrong or annoying

---

## Session 2: Making a living

**Finding out:** does work pay sensibly, and is it any fun?

1. Note your money. Fill your canteen at the well and buy what you think you need.
2. **Do Mr. Henderson's parcel job** at the Mercantile. Time it.
3. **Pan for gold.** Buy a gold pan, find the river (note how long that took), and `pan` until you're too tired or bored to go on. Count your attempts.
4. **Do Bartender Jake's fish job** if you have a fishing pole. Count your casts.
5. Sell your gold at the Assay Office (`prices`, then `assay all`).
6. Rest at the Saloon and note your money again.

**Write down**

| Work | Minutes | Attempts | Money made |
|---|---|---|---|
| Parcel | | - | |
| Panning | | | |
| Fishing for Jake | | | |

- Which would you do again? Which felt like a chore?
- Were hunger and thirst interesting decisions, or just nagging?

---

## Session 3: Trouble

**Finding out:** is danger exciting and fair?

1. Put most of your money in the Bank (`deposit 40`), so dying costs less.
2. Prepare however you like: bandages, antivenom, a revolver and ammunition, or nothing at all.
3. **Take Red's bandit job** at the Saloon and try to finish it.
4. **Take a job you don't trust.** Look for clues in the notice and in what the person says. Decide in advance whether you'll go through with it.
5. Try `flee` at least once.
6. If you die, carry on. Note what it cost you and how long recovering took.

**Write down**

| Fight | Weapon | Health before | Health after | Won, fled or died |
|---|---|---|---|---|
| | | | | |
| | | | | |

- Did the job you didn't trust give itself away? Was there a fair chance to turn back?
- Was $45 for Red worth it?
- Did dying feel fair, too harsh or too gentle?

---

## Session 4: The hunt

**Finding out:** is searching for the mine worth the walk? This is the long one. Split it up as you like.

1. Visit Miss Wells at the Goldfield Gazette and `list` the rumors.
2. Follow them. Use `survey` and `wildmap` to find your way, and `camp` when you're tired.
3. After each map piece, `read map`. Write down when you found it and where you think the mine is.
4. When you're ready, buy a claim deed and go.

**Write down**

| Piece | Real time to find it | Fun, fine or tedious |
|---|---|---|
| First | | |
| Second | | |
| Third | | |
| Fourth | | |

- At what point did you want to quit? What brought you back, if anything did?
- Did the clues make you feel clever, or lost?
- Did you run out of anything on the way?
- If you won: was the ending worth it? What did you want to do next?

---

## Session 5: Two players (optional)

**Finding out:** is it better with someone else? Use a friend, or a second terminal window with a second account.

1. Meet in the Saloon. Use `who`, `say` and `shout`.
2. Both take the same job.
3. Pan at the same spot. Does it wear out for both of you?
4. Drop something for the other player to pick up.
5. One player types `quit` in the wilderness, then logs in again. Is everything still there?

**Write down** what you tried to do together that the game wouldn't let you.

---

## If you're stuck

- **Finding the river:** Mr. Henderson gives directions when you buy a gold pan or fishing pole, or `talk` to him while carrying one. Jake does the same once you've taken his fish job. The river runs roughly north to south through the middle of the map, but mountains break it up. Go `south` twice from the Town Square, step `east` or `west`, then head north. `survey` names the land on every side of you, and `wildmap` shows where you've been. If you're still looking after ten minutes, write that down, then run this outside the game to get the position of the river nearest the road to town:

  ```bash
  docker compose exec db psql -U dutchman lost_dutchman -c "SELECT x_coord, y_coord FROM rooms WHERE terrain='river' ORDER BY abs(x_coord-25)+abs(y_coord-49) LIMIT 1"
  ```

  Compare it with `coordinates`. The first number grows as you go east, and the second gets smaller as you go north.
- **Finding the way home:** `coordinates` shows where you are. The road to town leaves from **(25, 49)**, on the southern edge. From there, `north` takes you back to town.
- **Too tired to move:** `camp` in the wilderness, or `rest` at the Saloon for $5.
- **Poisoned:** `use antivenom`, or see Doc Morrison and type `cure all`.
- **No money:** you can still fish, pan or do Mr. Henderson's job if you have the tools. Note how you got there, because that matters.

## If something breaks

Note the time and what you typed, then save the last ten minutes of the server's log:

```bash
docker compose logs --since 10m game-server > server.log
```

If the server started in those ten minutes, the log also gives away where the mine is.

---

## Notes page

```
Session:            Date:
Start time:         End time:
Money at start:     Money at end (carried + bank):

CONFUSING  (I didn't know what to do)
-

BORING  (I wanted to skip this)
-

UNFAIR  (I couldn't have seen it coming)
-

FUN  (I'd tell a friend about this)
-

BROKEN  (this looks like a bug)
-

WISHED FOR  (I tried to do this and couldn't)
-

Would I play again tomorrow? Why?

```

## Afterwards

Three to five notes are plenty, and rough ones are fine. The most useful are what you were trying to do, what you typed and what happened. Compare them with the open questions in [game-design.md](../../docs/game-design.md#6-open-questions), and update the answers there.
