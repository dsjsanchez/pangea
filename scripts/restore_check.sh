#!/bin/sh
# Prueba de restauración: restaura un dump en una base temporal y compara conteos de tablas clave.
# Uso: scripts/restore_check.sh backups/pangea_YYYYMMDDTHHMMSSZ.dump
set -eu

DUMP="${1:?indique el archivo .dump}"
DB_USER="${POSTGRES_USER:-pangea}"
DB_NAME="${POSTGRES_DB:-pangea}"
TMP_DB="${DB_NAME}_restore_check"
TABLES="accounts_user catalog_product catalog_offer orders_order payments_paymentattempt inventory_inventory"

psql_cmd() { docker compose exec -T db psql -U "$DB_USER" -v ON_ERROR_STOP=1 -At "$@"; }

psql_cmd -d postgres -c "DROP DATABASE IF EXISTS \"$TMP_DB\"" >/dev/null
psql_cmd -d postgres -c "CREATE DATABASE \"$TMP_DB\"" >/dev/null
docker compose exec -T db pg_restore -U "$DB_USER" -d "$TMP_DB" --no-owner < "$DUMP"

status=0
for t in $TABLES; do
  a="$(psql_cmd -d "$DB_NAME" -c "SELECT count(*) FROM $t")"
  b="$(psql_cmd -d "$TMP_DB" -c "SELECT count(*) FROM $t")"
  if [ "$a" = "$b" ]; then echo "OK   $t: $a filas"; else echo "DIFF $t: origen=$a restaurado=$b"; status=1; fi
done

psql_cmd -d postgres -c "DROP DATABASE \"$TMP_DB\"" >/dev/null
exit $status
