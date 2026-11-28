#!/bin/sh
# One index refresh, run by the calendar event in calendar/index-refresh.md.
set -eu
cd "${UPSTATE_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"
if [ -z "${PY:-}" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi
exec "$PY" -m upstate.crawl --turns "${TURNS:-4}" --batch "${BATCH:-6}" --max-usd "${MAX_USD:-2.00}"
