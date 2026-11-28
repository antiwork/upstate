#!/bin/sh
# The month's picks, one person at a time, run by home/calendar/monthly-picks.md.
set -eu
cd "${UPSTATE_ROOT:-$(dirname "$0")/../..}"
MONTH="${MONTH:-$(date +%Y-%m)}"
for id in $("${PY:-python3}" -m upstate.cli users); do
  "${PY:-python3}" -m upstate.picks --user "$id" --month "$MONTH" || echo "user $id failed" >&2
done
