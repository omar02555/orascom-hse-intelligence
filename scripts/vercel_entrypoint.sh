#!/bin/sh
set -eu

# Avoid fatal crash if cold-start migration is momentarily contended; run idempotently
python manage.py migrate --noinput
python manage.py seed_verified_standards || true
python manage.py ensure_prod_bootstrap || true

exec gunicorn config.wsgi:application \
  --bind "0.0.0.0:${PORT:-80}" \
  --workers 1 \
  --threads 4 \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -
