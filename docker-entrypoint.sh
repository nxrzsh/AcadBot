#!/bin/sh
set -e
# Bring the database schema up to date, then serve. Safe to run on every start.
alembic upgrade head
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1}"
