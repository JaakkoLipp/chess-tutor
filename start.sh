#!/usr/bin/env bash
# Start Luft. The first run installs what is missing and fetches the models (about 1 GB); after that it takes a few seconds.
#   ./start.sh            on this computer
#   ./start.sh --lan      also for other devices in your home network
#   ./start.sh --lan --https   the same, with the microphone on phones and tablets
set -euo pipefail
cd "$(dirname "$0")"

need() { command -v "$1" >/dev/null 2>&1 || { echo "Luft needs $1. $2" >&2; exit 1; }; }
need uv "Install it from https://docs.astral.sh/uv/"

uv sync --quiet --no-dev

# Build the web app when it is missing or older than its source.
built=web/dist/index.html
if [ ! -f "$built" ] || [ -n "$(find web/src web/public web/index.html web/package-lock.json -newer "$built" -print -quit)" ]; then
  need npm "Install Node 20 or newer from https://nodejs.org"
  (cd web && npm ci --silent --no-audit --no-fund && npm run --silent build)
fi

exec uv run --quiet --no-dev python -m luft "$@"
