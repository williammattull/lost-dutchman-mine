#!/usr/bin/env bash
# Back up the production database. Run nightly by cron as root; see
# docs/deploy-digitalocean.md. Set BACKUP_DIR to write somewhere else.
set -euo pipefail
umask 077  # Backups hold password hashes: only their owner may read them

backup_dir=${BACKUP_DIR:-/var/backups/lost-dutchman}
keep_days=14

cd "$(dirname "$0")/.."
mkdir -p "$backup_dir"
chmod 700 "$backup_dir"

# A failed dump keeps this name only until the script ends, so it's never
# mistaken for a complete one
partial=$(mktemp "$backup_dir/.partial.XXXXXX")
trap 'rm -f "$partial"' EXIT

docker compose -f compose.prod.yaml exec -T db \
    pg_dump -U dutchman lost_dutchman </dev/null | gzip >"$partial"

finished="$backup_dir/lost-dutchman-$(date +%Y-%m-%d-%H%M%S).sql.gz"
mv "$partial" "$finished"

# Only reached when the new backup worked
find "$backup_dir" -maxdepth 1 -type f -name 'lost-dutchman-*.sql.gz' \
    -mtime "+$keep_days" -delete

echo "Backed up to $finished ($(du -h "$finished" | cut -f1))"
