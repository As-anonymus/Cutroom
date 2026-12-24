#!/usr/bin/env bash
# Consistent backup of the database, media and encryption key. Usage: scripts/backup.sh [folder]
set -euo pipefail
cd "$(dirname "$0")/.."
D="${CUTROOM_DATA:-data}"; OUT="${1:-backups}"; mkdir -p "$OUT"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
case "${DATABASE_URL:-}" in
  postgres*) pg_dump "${DATABASE_URL/+psycopg/}" >"$T/cutroom.sql" ;;
  *) python3 -c 'import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()' "$D/cutroom.db" "$T/cutroom.db" ;;
esac
F="$OUT/cutroom-$(date +%Y%m%d-%H%M%S).tar.gz"
umask 077; tar -czf "$F" -C "$T" . -C "$(cd "$D" && pwd)" $(cd "$D" && ls -d media renders thumbs secret.key 2>/dev/null)
echo "$F"; echo "This archive contains the encryption key. Keep it private."
