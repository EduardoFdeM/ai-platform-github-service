#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --noinput
exec gunicorn --bind=0.0.0.0:${PORT:-8003} --timeout 90 --workers 2 config.wsgi:application
