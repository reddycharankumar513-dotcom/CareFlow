#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Usage: restore_db.sh <backup.sql.gz>}"
if [ -f "${BACKUP_FILE}.sha256" ]; then
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

echo "Restoring CareFlow PostgreSQL database from $BACKUP_FILE ..."
gunzip -c "$BACKUP_FILE" | docker compose exec -T postgres psql -U "${POSTGRES_USER:-careflow}" "${POSTGRES_DB:-careflow}"
echo "Restore completed."
