#!/bin/sh
set -e

# Solo el servicio web migra (RUN_MIGRATIONS=1); worker y beat esperan a que web esté sano.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  python manage.py migrate --noinput
  python manage.py setup_roles
fi
if [ "${COLLECTSTATIC:-0}" = "1" ]; then
  python manage.py collectstatic --noinput
fi

exec "$@"
