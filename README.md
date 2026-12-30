# Lost Dutchman Mine

A multiplayer text adventure set in the 1860s Arizona gold rush, inspired by the 1989 Amiga game *Lost Dutchman Mine*. Pan for gold, dig in caves, fight snakes and bandits, and hunt for the four pieces of a torn map that lead to the Lost Dutchman Mine.

You play over telnet. The server is written in Python, stores its world in PostgreSQL, and runs in Docker. The code was generated with Claude.

## Start the server

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose, which Docker Desktop includes. If you have an older install, type `docker-compose` instead of `docker compose`.

1. Get the code:

   ```bash
   git clone https://github.com/williammattull/lost-dutchman-mine.git
   cd lost-dutchman-mine
   ```

2. Build and start everything:

   ```bash
   docker compose up -d --build
   ```

   This starts three containers: the game server, PostgreSQL and Redis. The first start also creates the database and generates the wilderness.

3. Check that it's ready:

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

Others on your network can join with your computer's IP address in place of `localhost`. Telnet isn't encrypted, so don't reuse a password that matters, and think twice before opening port 4000 to the internet.

### First steps

Type `read board` in the Town Square. The notices offer advice, paid work and a few lies. `talk` to the person a notice names, `accept` the job if you like the sound of it, and check it with `jobs`.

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

### Start over with a new world

**This permanently deletes every account, character and claim.**

```bash
docker compose down -v
docker compose up -d
```

Each new world gets a random map. To choose the map, create a file named `.env` next to `docker-compose.yml` before the first start, containing a number of your choice:

```
WILDERNESS_SEED=42
```

The setting has no effect on a world that already exists.

## If something goes wrong

- **"Port is already allocated":** another program is using port 4000, 5432 or 6379. Stop it, or change the first port number of that entry in `docker-compose.yml`, for example `"4001:4000"`.
- **Can't connect:** run `docker compose ps` to check that `game-server` is up, then look for errors in its log.

## Development

Run the tests inside the running container:

```bash
docker compose exec game-server pytest
```

This skips the tests that need PostgreSQL. To include them:

```bash
docker compose exec -e TEST_DATABASE_URL=postgresql://dutchman:goldmine@db:5432/lost_dutchman game-server pytest
```

The `src` folder is shared with the container, so after changing code you only need `docker compose restart game-server`. Rebuild when `requirements.txt` changes.

- `src/`: the game server
- `scripts/init_db.sql`: the database tables, town, items and characters
- `tests/`: the automated tests
- [docs/game-design.md](docs/game-design.md): what the game should feel like, and why
- [PROJECT_PLAN.md](PROJECT_PLAN.md): the roadmap
