#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -e ".[dev]"
cp -n .env.example .env || true
python scripts/detect.py || true

if [ -d apps/web ]; then
  (cd apps/web && npm install)
fi

echo
echo "Backend:  uvicorn apps.api.main:app --reload --host 127.0.0.1 --port 8000"
echo "Console:  cd apps/web && NEXT_PUBLIC_API_URL=http://127.0.0.1:8000 npm run dev"
