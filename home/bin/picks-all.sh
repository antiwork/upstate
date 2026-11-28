#!/bin/sh
# The month's picks, one person at a time, run by calendar/monthly-picks.md.
set -eu
cd "${UPSTATE_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}"
if [ -z "${PY:-}" ]; then
  if [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY=python3; fi
fi
MONTH="${MONTH:-$(date +%Y-%m)}"
for id in $("$PY" -m upstate.cli users); do
  "$PY" -m upstate.picks --user "$id" --month "$MONTH" || echo "user $id failed" >&2
done
