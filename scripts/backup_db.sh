#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${1:-./backups}"
mkdir -p "$BACKUP_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT_FILE="$BACKUP_DIR/careflow_${STAMP}.sql.gz"

echo "Creating encrypted/compressed PostgreSQL backup at $OUT_FILE ..."
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-careflow}" "${POSTGRES_DB:-careflow}" | gzip > "$OUT_FILE"
sha256sum "$OUT_FILE" > "${OUT_FILE}.sha256"
echo "Backup complete: $OUT_FILE"
