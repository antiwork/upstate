#!/bin/sh
# One index refresh, run by the calendar event in home/calendar/index-refresh.md.
set -eu
cd "${UPSTATE_ROOT:-$(dirname "$0")/../..}"
exec "${PY:-python3}" -m upstate.crawl --turns "${TURNS:-4}" --batch "${BATCH:-6}" --max-usd "${MAX_USD:-2.00}"
