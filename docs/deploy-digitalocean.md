# Put the game online with DigitalOcean

This sets up one DigitalOcean server (a Droplet) that runs the game and its database. Players connect with [Mudlet](https://www.mudlet.org/) over an encrypted connection on port 4443. Plain telnet isn't reachable from outside.

You need:

- a DigitalOcean account
- a domain name whose DNS records you can edit
- a terminal on your computer

**Cost:** about $12 a month for the suggested server, plus $2.40 if you turn on weekly backups. Check the [current prices](https://www.digitalocean.com/pricing/droplets).

In the commands below, replace `mine.example.com` with your domain and `203.0.113.10` with your server's IP address. Each step says whether to run a command on your computer or on the server.

## 1. Create the Droplet

1. If you don't have an SSH key, make one on your computer, then print the public half:

   ```bash
   ssh-keygen -t ed25519
   ```

   ```bash
   cat ~/.ssh/id_ed25519.pub
   ```

2. In DigitalOcean, choose **Create → Droplets** and pick:
   - **Region:** the one nearest your players
   - **Image:** the newest Ubuntu LTS
   - **Size:** Basic, $12 a month, with 2 GB of memory
   - **Authentication:** SSH key. Paste the public key from above.

3. Create it and note its IPv4 address.

The $6 size with 1 GB of memory may be enough, but it hasn't been tried. If you choose it, do the swap step in [Prepare the server](#4-prepare-the-server).

## 2. Attach a Cloud Firewall

In DigitalOcean, choose **Networking → Firewalls → Create Firewall**. It's free. Allow only these inbound rules, then apply the firewall to your Droplet:

| Port (TCP) | Sources | Why |
|---|---|---|
| 22 | Your own IP address if it never changes, otherwise everywhere | You, over SSH |
| 80 | Everywhere | Getting and renewing the certificate |
| 4443 | Everywhere | Players |

Leave the outbound rules as they are.

Don't use `ufw` on the server instead. [Ports published by Docker bypass it](https://docs.docker.com/engine/network/packet-filtering-firewalls/).

## 3. Point your domain at the Droplet

Where you manage your domain's DNS, add an **A** record from your domain to the Droplet's IPv4 address. Don't add an AAAA record: the game listens on IPv4 only, so some players couldn't connect.

On your computer, check that it has taken effect. This can take from minutes to hours:

```bash
nslookup mine.example.com
```

It should show your Droplet's address.

## 4. Prepare the server

1. From your computer, sign in as root:

   ```bash
   ssh root@203.0.113.10
   ```

2. On the server, install updates:

   ```bash
   apt-get update && apt-get -y upgrade
   ```

3. Create an admin user named `miner`. Choose a password when asked; you'll need it for `sudo`. The other questions can stay empty.

   ```bash
   adduser miner
   ```

   ```bash
   usermod -aG sudo miner
   ```

   ```bash
   install -d -m 700 -o miner -g miner /home/miner/.ssh && install -m 600 -o miner -g miner /root/.ssh/authorized_keys /home/miner/.ssh/authorized_keys
   ```

4. **Keep this window open.** In a second terminal on your computer, check that the new user can sign in and use `sudo`:

   ```bash
   ssh miner@203.0.113.10
   ```

   ```bash
   sudo whoami
   ```

   It should answer `root`. If it doesn't, fix that before going on, or you could lock yourself out. Use this second window from here on.

5. Turn off password and root sign-in over SSH:

   ```bash
   printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' | sudo tee /etc/ssh/sshd_config.d/00-keys-only.conf
   ```

   ```bash
   sudo sshd -t && sudo systemctl reload ssh
   ```

   Check that `ssh miner@203.0.113.10` still works in a new terminal before you close the root window.

6. Turn on automatic security updates:

   ```bash
   sudo apt-get install -y unattended-upgrades
   ```

   ```bash
   printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' | sudo tee /etc/apt/apt.conf.d/20auto-upgrades
   ```

7. Install Docker from its own repository. These commands follow [Docker's instructions for Ubuntu](https://docs.docker.com/engine/install/ubuntu/); if one fails, check there for changes.

   ```bash
   sudo install -m 0755 -d /etc/apt/keyrings && sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc && sudo chmod a+r /etc/apt/keyrings/docker.asc
   ```

   ```bash
   sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
   Types: deb
   URIs: https://download.docker.com/linux/ubuntu
   Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
   Components: stable
   Architectures: $(dpkg --print-architecture)
   Signed-By: /etc/apt/keyrings/docker.asc
   EOF
   ```

   ```bash
   sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
   ```

   ```bash
   sudo docker compose version
   ```

8. Only for a server with 1 GB of memory, add 2 GB of swap so that building the game doesn't run out:

   ```bash
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
   ```

   ```bash
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

## 5. Get the certificate

The certificate lets Mudlet check that it's talking to your server. It's free, from Let's Encrypt, and needs port 80 and the DNS record from step 3.

```bash
sudo apt-get install -y certbot
```

```bash
sudo certbot certonly --standalone -d mine.example.com
```

Certbot asks for an email address and for you to accept the terms.

It renews the certificate by itself. Check that the timer is there and that a renewal would work:

```bash
systemctl list-timers certbot.timer
```

```bash
sudo certbot renew --dry-run
```

The game looks for a renewed certificate every hour and starts using it without disconnecting anyone.

## 6. Start the game

1. Get the code:

   ```bash
   sudo install -d -o miner -g miner /opt/lost-dutchman-mine && git clone https://github.com/williammattull/lost-dutchman-mine.git /opt/lost-dutchman-mine
   ```

   ```bash
   cd /opt/lost-dutchman-mine
   ```

   Run every later command on the server from this folder.

2. Save a random database password and your domain in a file named `.env`. Do this only once:

   ```bash
   (umask 077; printf 'POSTGRES_PASSWORD=%s\nGAME_DOMAIN=%s\n' "$(openssl rand -hex 24)" mine.example.com > .env)
   ```

3. Build and start:

   ```bash
   sudo docker compose -f compose.prod.yaml up -d --build
   ```

   The first start also creates the database and a new world. To bring a world you already have, follow [Move an existing world](#move-an-existing-world) now, before anyone joins.

4. Check that it's ready:

   ```bash
   sudo docker compose -f compose.prod.yaml logs game-server | grep "Server started"
   ```

   You should see a line for port 4000 (telnet, inside the server only) and one for port 4443 (TLS). If nothing appears, wait a few seconds and try again.

The game and database start by themselves when the server restarts.

## 7. Set up backups

1. Make a backup now, to check that it works:

   ```bash
   sudo /opt/lost-dutchman-mine/scripts/backup.sh
   ```

2. Run it every night at 3:17, server time:

   ```bash
   echo '17 3 * * * root /opt/lost-dutchman-mine/scripts/backup.sh 2>&1 | logger -t lost-dutchman-backup' | sudo tee /etc/cron.d/lost-dutchman-backup
   ```

Backups go to `/var/backups/lost-dutchman`, and the script deletes those over 14 days old after each new one succeeds. To see how the last nights went:

```bash
sudo journalctl -t lost-dutchman-backup
```

These files are lost if the Droplet is. Keep a copy elsewhere too: turn on DigitalOcean's weekly backups of the whole server, which add 20% to its price, or copy a backup to your computer now and then. To copy one, run this on the server:

```bash
sudo sh -c 'cat "$(ls /var/backups/lost-dutchman/lost-dutchman-*.sql.gz | tail -n 1)"' > ~/latest.sql.gz
```

Then this on your computer:

```bash
scp miner@203.0.113.10:latest.sql.gz .
```

Backups contain password hashes, so keep them private.

## 8. Connect from Mudlet

In Mudlet, create a new profile:

- **Server address:** `mine.example.com`
- **Port:** `4443`
- **Secure:** ticked

Connect, then type `new` to create an account. Send players the same three settings.

Then check these:

- [ ] Mudlet connects without a certificate warning.
- [ ] The password stays hidden as you type it.
- [ ] From another network, ports 4000 and 5432 can't be reached. On macOS or Linux, `nc -vz -w 5 mine.example.com 4000` should fail.
- [ ] The game's log shows your real IP address when you connect.
- [ ] After `sudo reboot`, the game comes back by itself.

## Look after the server

Run these on the server, in `/opt/lost-dutchman-mine`.

| To do this | Run |
|---|---|
| Follow the game's log | `sudo docker compose -f compose.prod.yaml logs -f game-server` |
| See what's running | `sudo docker compose -f compose.prod.yaml ps` |
| Restart the game | `sudo docker compose -f compose.prod.yaml restart game-server` |
| Stop everything, keeping the world | `sudo docker compose -f compose.prod.yaml down` |

The log gives away the mine's location each time the game starts. **Never add `-v` to `down`**: it deletes the world.

Restarting disconnects everyone, clears uncollected bounties and resets ore prices.

### Update to a new version

Back up first, then update:

```bash
sudo ./scripts/backup.sh
```

```bash
git pull
```

```bash
sudo docker compose -f compose.prod.yaml up -d --build
```

Old images pile up over time. This removes the unused ones:

```bash
sudo docker image prune -f
```

### Delete a player

This removes one account and everything about its character for good, so they can start again. Ask them to `quit` first.

```bash
sudo COMPOSE_FILE=compose.prod.yaml ./scripts/reset_player.sh alice
```

Leave out the username to list the players.

### Restore a backup

**This replaces the current world.** Everything since the backup is lost to players, including new accounts. The replaced world is kept until you delete it in the last step.

1. Stop the game, so nobody plays in a world that's about to go:

   ```bash
   sudo docker compose -f compose.prod.yaml stop game-server
   ```

2. List the backups and choose one:

   ```bash
   sudo ls -lh /var/backups/lost-dutchman
   ```

   ```bash
   BACKUP=/var/backups/lost-dutchman/lost-dutchman-2027-01-15-031700.sql.gz
   ```

3. Load it into a new, empty database:

   ```bash
   sudo docker compose -f compose.prod.yaml exec db createdb -U dutchman -T template0 restored
   ```

   ```bash
   sudo gunzip -t "$BACKUP" && sudo gunzip -c "$BACKUP" | sudo docker compose -f compose.prod.yaml exec -T db psql -U dutchman -d restored -q -1 -v ON_ERROR_STOP=1 > /dev/null && echo Restored
   ```

   Go on only if it says `Restored`. Otherwise the current world is untouched: remove the failed copy with `sudo docker compose -f compose.prod.yaml exec db dropdb -U dutchman restored`, then start the game again as in step 5.

4. Swap the two:

   ```bash
   sudo docker compose -f compose.prod.yaml exec db psql -U dutchman -d postgres -v ON_ERROR_STOP=1 -c 'ALTER DATABASE lost_dutchman RENAME TO replaced' -c 'ALTER DATABASE restored RENAME TO lost_dutchman'
   ```

5. Start the game:

   ```bash
   sudo docker compose -f compose.prod.yaml up -d
   ```

6. Sign in and look around. When you're sure you don't need the replaced world, delete it for good:

   ```bash
   sudo docker compose -f compose.prod.yaml exec db dropdb -U dutchman replaced
   ```

   You have to do this before you can restore another backup.

### Move an existing world

This brings over the accounts, characters and map from a game you run on your own computer. It replaces the new server's world, so do it before players join.

1. On your computer, in the game's folder, stop the game and save the world:

   ```bash
   docker compose stop game-server
   ```

   ```bash
   docker compose exec -T db pg_dump -U dutchman lost_dutchman | gzip > world.sql.gz
   ```

2. Copy it to the server:

   ```bash
   scp world.sql.gz miner@203.0.113.10:
   ```

3. On the server, follow [Restore a backup](#restore-a-backup), using this in step 2:

   ```bash
   BACKUP=~/world.sql.gz
   ```

Players keep their usernames and passwords.

## If something goes wrong

- **Certbot fails:** check that the domain shows your Droplet's address (step 3) and that the firewall allows port 80 from everywhere (step 2).
- **"Can't use the TLS certificate" in the game's log:** `GAME_DOMAIN` in `.env` must match the domain you gave Certbot. The game never starts without encryption, so it keeps restarting until this is fixed. After changing `.env`, run the start command from step 6 again.
- **Mudlet can't connect:** check that **Secure** is ticked, the port is 4443, and the firewall is attached to the Droplet.
- **Mudlet warns about the certificate:** connect with the domain name, not the IP address. If the certificate has expired, run `sudo certbot renew` and look at what it says.
- **"Too many failed sign-ins from your address":** wait as long as the message says. Players who share an internet connection share this limit. Restarting the game clears it.
- **"password authentication failed" in the game's log:** `.env` was changed after the database was created. Put the old password back.
