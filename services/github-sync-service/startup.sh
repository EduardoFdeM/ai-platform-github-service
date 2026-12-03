#!/usr/bin/env bash
set -euo pipefail

python manage.py migrate --noinput
exec gunicorn --bind=0.0.0.0:${PORT:-8002} --timeout 600 --workers 3 config.wsgi:application
