#!/bin/sh
# Backup lógico de PostgreSQL (formato custom, comprimido) desde el contenedor `db` de Docker Compose.
# Uso: scripts/backup_db.sh [directorio_destino]   (por defecto ./backups)
# Retención: BACKUP_RETENTION_DAYS (por defecto 14). Programarlo con cron/CI del entorno de despliegue.
set -eu

DEST="${1:-./backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
DB_USER="${POSTGRES_USER:-pangea}"
DB_NAME="${POSTGRES_DB:-pangea}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$DEST"
FILE="$DEST/${DB_NAME}_${STAMP}.dump"
docker compose exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$FILE"
echo "backup: $FILE ($(wc -c < "$FILE") bytes)"

find "$DEST" -name "${DB_NAME}_*.dump" -mtime "+$RETENTION_DAYS" -print -delete
