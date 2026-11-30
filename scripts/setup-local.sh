#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -f .env ]]; then
  cp .env.example .env
  python3 - <<'PY'
import secrets
from pathlib import Path
path = Path(".env")
path.write_text(path.read_text().replace("SESSION_SECRET=\n", f"SESSION_SECRET={secrets.token_urlsafe(48)}\n"))
path.chmod(0o600)
PY
fi
docker compose up --build -d
