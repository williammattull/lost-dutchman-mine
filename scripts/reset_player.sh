#!/usr/bin/env bash
# Delete a player for good, so they can start again as if they had never played.
#
#   ./scripts/reset_player.sh             list the players
#   ./scripts/reset_player.sh alice       delete alice, after asking
#   ./scripts/reset_player.sh alice --yes delete alice without asking
#
# This removes the account and everything about its character: stats, money,
# bank balance, belongings, jobs, explored map and any claim on the mine.
# On a public server, put COMPOSE_FILE=compose.prod.yaml in front.
set -euo pipefail

cd "$(dirname "$0")/.."

# Runs the SQL on standard input. The name is passed as data, never as SQL.
query() {
    docker compose exec -T db psql -U dutchman -d lost_dutchman \
        -v ON_ERROR_STOP=1 -v username="${username:-}" -qAt -F ' | '
}

list_players() {
    query <<'SQL'
SELECT p.username, COALESCE(c.name, '(no character)')
FROM players p LEFT JOIN characters c ON c.player_id = p.id
ORDER BY p.username;
SQL
}

if [ $# -eq 0 ]; then
    echo "Players (username | character):"
    list_players
    echo
    echo "To delete one: $0 <username>"
    exit 0
fi
if [ $# -gt 2 ] || { [ $# -eq 2 ] && [ "$2" != "--yes" ]; } || [ "${1#-}" != "$1" ]; then
    echo "Usage: $0 [username [--yes]]" >&2
    exit 2
fi
username=$1

found=$(query <<'SQL'
SELECT 'Username:  ' || p.username || E'\nCharacter: ' || COALESCE(c.name, '(none)')
    || E'\nMoney:     $' || COALESCE(c.money, 0) || ', and $' || COALESCE(c.bank_balance, 0)
    || ' in the bank'
    || CASE WHEN EXISTS (SELECT 1 FROM mine_claims m WHERE m.character_id = c.id)
       THEN E'\nHas claimed the Lost Dutchman Mine, and will leave the hall of fame' ELSE '' END
FROM players p LEFT JOIN characters c ON c.player_id = p.id
WHERE p.username = lower(:'username');
SQL
)
if [ -z "$found" ]; then
    echo "There's no player with the username '$username'. The players are:" >&2
    list_players >&2
    exit 1
fi

echo "$found"
if [ "${2:-}" != "--yes" ]; then
    echo
    echo "This deletes them for good. It can't be undone."
    printf 'Type the username to go ahead: '
    read -r answer || answer=
    if [ "$answer" != "$username" ]; then
        echo "Nothing was deleted."
        exit 1
    fi
fi

# Claims outlive a character on purpose, so they go first. The rest goes with
# the account.
query <<'SQL'
BEGIN;
DELETE FROM mine_claims WHERE character_id IN (
    SELECT c.id FROM characters c JOIN players p ON p.id = c.player_id
    WHERE p.username = lower(:'username')
);
DELETE FROM players WHERE username = lower(:'username');
COMMIT;
SQL
echo "Deleted. To start again, connect and type: new"
