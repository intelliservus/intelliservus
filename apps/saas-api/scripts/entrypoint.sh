#!/bin/sh
set -eu

python scripts/migrate.py
python scripts/seed.py
exec uvicorn saas_api.main:app --host 0.0.0.0 --port "${PORT:-3000}"
