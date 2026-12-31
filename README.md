# Lost Dutchman Mine

A multiplayer text adventure set in the 1860s Arizona gold rush, inspired by the 1989 Amiga game *Lost Dutchman Mine*. Pan for gold, dig in caves, fight snakes and bandits, and hunt for the four pieces of a torn map that lead to the Lost Dutchman Mine.

You play over telnet, or over an encrypted connection with a MUD client such as [Mudlet](https://www.mudlet.org/). The server is written in Python, stores its world in PostgreSQL, and runs in Docker. The code was generated with Claude.

## Start the server

This runs the game on your own computer, for you alone. To let others play, follow [Put the game online](#put-the-game-online).

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose, which Docker Desktop includes. If you have an older install, type `docker-compose` instead of `docker compose`.

1. Get the code:

   ```bash
   git clone https://github.com/williammattull/lost-dutchman-mine.git
   cd lost-dutchman-mine
   ```

2. Choose a database password. This makes a random one and saves it in a file named `.env`:

   ```bash
   echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" >> .env
   ```

   Do this only once. If you'd rather write the file yourself, use only letters and numbers in the password. Git ignores `.env`, so it stays on your computer.

   Already have a world from before this step existed? Follow [Change the database password](#change-the-database-password) instead.

3. Build and start everything:

   ```bash
   docker compose up -d --build
   ```

   This starts three containers: the game server, PostgreSQL and Redis. The first start also creates the database and generates the wilderness.

4. Check that it's ready:

   ```bash
   docker compose logs game-server | grep "Server started"
   ```

   You should see `Server started on 0.0.0.0:4000`. If nothing appears, wait a few seconds and try again.

## Play

```bash
telnet localhost 4000
```

Type `new` to create an account and a character, then `help` to see every command.

If you don't have telnet:

- **macOS:** `brew install telnet`
- **Debian or Ubuntu:** `sudo apt install telnet`
- **Windows:** use [PuTTY](https://www.putty.org/) with connection type Telnet, host `localhost` and port `4000`

Only this computer can connect. Telnet isn't encrypted, so the game doesn't accept it from elsewhere, including other computers on your network.

### First steps

Type `talk zeke` in the Town Square. He's the old man by the notice board, and he'll tell you the legend, how to stay alive and two ways to begin. Come back whenever you're stuck: `talk zeke` for advice, or `ask zeke about water` or anything else.

Then `read board`. The notices offer advice, paid work and a few lies. `talk` to the person a notice names, `accept` the job if you like the sound of it, and check it with `jobs`.

### Finding the mine

1. Visit the Goldfield Gazette and type `list` to hear rumors about the four map pieces.
2. Type `read map` to study the pieces you've found.
3. Buy a claim deed at the Assay Office, then `claim` the mine when you reach it.
4. Get back to the Assay Office alive and `claim` again to win.

The full rules are in [current-game-mechanics.md](docs/mechanics/current-game-mechanics.md). They contain spoilers.

## Manage the server

| To do this | Run |
|---|---|
| Follow the game's log | `docker compose logs -f game-server` |
| See what's running | `docker compose ps` |
| Restart the game | `docker compose restart game-server` |
| Stop everything, keeping the world | `docker compose down` |
| Start again | `docker compose up -d` |

The log gives away the mine's location each time the server starts.

### Update to a new version

```bash
git pull
docker compose up -d --build
```

Accounts, characters and the world are kept. The server updates the database itself when it starts.

### Back up the database

```bash
docker compose exec -T db pg_dump -U dutchman lost_dutchman > backup.sql
```

### Change the database password

The database remembers the password it was created with, so changing `.env` isn't enough on its own. Accounts, characters and the world are kept.

1. Put the new password in `.env` as `POSTGRES_PASSWORD=...`, replacing any line that's already there. If you have no `.env` yet, the command in [Start the server](#start-the-server) creates it.
2. Start the database with the new setting:

   ```bash
   docker compose up -d --wait db
   ```

3. Give the database the same password:

   ```bash
   docker compose exec db sh -c "psql -U dutchman lost_dutchman -c \"ALTER USER dutchman PASSWORD '\$POSTGRES_PASSWORD'\""
   ```

   It should answer `ALTER ROLE`.

4. Start the game:

   ```bash
   docker compose up -d --build
   ```

### Start over with one player

This deletes one account and everything about its character: stats, money, belongings, jobs, explored map and any claim on the mine. The world and the other players aren't touched. **It can't be undone.**

1. In the game, type `quit` if that player is connected.
2. See who there is:

   ```bash
   ./scripts/reset_player.sh
   ```

3. Delete one, using their username. The script shows who it is and asks before deleting:

   ```bash
   ./scripts/reset_player.sh alice
   ```

4. Connect again and type `new`. The same username is free to use.

### Start over with a new world

**This permanently deletes every account, character and claim.**

```bash
docker compose down -v
docker compose up -d
```

Each new world gets a random map. To choose the map, add a line to `.env` before the first start, with a number of your choice:

```
WILDERNESS_SEED=42
```

The setting has no effect on a world that already exists.

## Put the game online

[docs/deploy-digitalocean.md](docs/deploy-digitalocean.md) sets the game up on a DigitalOcean server, step by step. Players connect with Mudlet over an encrypted connection.

To limit password guessing, five failed sign-ins end a connection, and 20 from one address within 15 minutes block sign-ins from it until the oldest is 15 minutes old. One address can create five accounts an hour. Restarting the game clears these counts.

## If something goes wrong

- **"Port is already allocated":** another program is using port 4000, 5432 or 6379. Stop it, or change the first port number of that entry in `docker-compose.yml`, for example `"127.0.0.1:4001:4000"`.
- **"Set POSTGRES_PASSWORD in the .env file":** you have no database password yet. New here? Follow step 2 of [Start the server](#start-the-server). For a world you already had, follow [Change the database password](#change-the-database-password).
- **"password authentication failed" in the game's log:** `.env` and the database disagree. Follow [Change the database password](#change-the-database-password).
- **Can't connect:** run `docker compose ps` to check that `game-server` is up, then look for errors in its log.

## Development

Run the tests inside the running container:

```bash
docker compose exec game-server pytest
```

This skips the tests that need PostgreSQL. To include them:

```bash
docker compose exec game-server sh -c 'TEST_DATABASE_URL=$DATABASE_URL pytest'
```

The `src` folder is shared with the container, so after changing code you only need `docker compose restart game-server`. Rebuild when `requirements.txt` changes.

- `src/`: the game server
- `scripts/init_db.sql`: the database tables, town, items and characters
- `scripts/reset_player.sh`: deletes one player, so they can start again
- `scripts/backup.sh`: backs up a public server's database
- `tests/`: the automated tests
- [scripts/playtest/playtest_guide.md](scripts/playtest/playtest_guide.md): a guided playtest, with a page for notes
- [docs/game-design.md](docs/game-design.md): what the game should feel like, and why
- [PROJECT_PLAN.md](PROJECT_PLAN.md): the roadmap
