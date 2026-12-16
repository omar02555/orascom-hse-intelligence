#!/bin/sh
set -eu

# Run idempotent schema/seed/bootstrap in the background so Gunicorn binds $PORT immediately
# within Vercel's 28s container startup probe window, even after Neon DB scale-to-zero.
(
  python manage.py migrate --noinput || true
  python manage.py seed_verified_standards || true
  python manage.py seed_station_diagrams || true
  python manage.py ensure_prod_bootstrap || true
) >/tmp/orascom_bootstrap.log 2>&1 &

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-80}" \
  --workers 1 \
  --threads 4 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
