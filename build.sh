#!/usr/bin/env bash
set -Eeuo pipefail

# Without this the app would fall back to SQLite, which Render wipes on every deploy.
: "${DATABASE_URL:?DATABASE_URL must point to the Supabase database}"

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
