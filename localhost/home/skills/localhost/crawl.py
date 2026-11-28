#!/usr/bin/env python3
"""The crawl: find addresses that may be a house with its own booking page, and put the new ones in the queue.
No model runs here. It is a calendar event with a `run:` and no prompt.

    crawl.py [region]     every region, or one

For each region it runs the seed queries of the region file through web search, asks Google Places for lodging in
each town and keeps the listings that have a website of their own, asks OpenStreetMap for the holiday houses inside
the `box` of the region file when there is one, and puts verified houses whose last check is a week old back in the
queue, so prices stay fresh. One source that fails does not stop the others. It prints one line per region."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import crawlqueue
import lib
import sources

REFRESH_DAYS = 7


def crawl(folder):
    region = lib.region(folder)
    found = failed = 0
    for query in region["queries"]:
        try:
            found += crawlqueue.add(folder, [r["url"] for r in sources.search(query)], f"search: {query}")
        except (Exception, SystemExit) as e:  # one bad query, or a key that is not set, must not stop the rest
            failed += 1
            print(f"  search failed: {query}: {e}", file=sys.stderr)
    for town in region["towns"]:
        try:
            sites = [p["website"] for p in sources.places(f"vacation rental house in {town}", lodging=True) if p["website"]]
            found += crawlqueue.add(folder, sites, f"places: {town}")
        except (Exception, SystemExit) as e:
            failed += 1
            print(f"  places failed: {town}: {e}", file=sys.stderr)
    if region["box"]:
        try:
            found += crawlqueue.add(folder, [p["website"] for p in sources.osm(region["box"])], "osm")
        except Exception as e:
            failed += 1
            print(f"  osm failed: {e}", file=sys.stderr)
    stale = 0
    for path in sorted((folder / "properties").glob("*.md")):
        keys, _ = lib.read(path)
        if str(keys.get("last_checked", "")) <= (date.today() - timedelta(days=REFRESH_DAYS)).isoformat() and keys.get("source"):
            crawlqueue.mark(folder, keys["source"], " ", f"refresh: {path.stem}")
            stale += 1
    return f"{region['name']}: {found} new addresses, {stale} houses to refresh, {len(crawlqueue.pending(folder))} to visit" + (f", {failed} lookups failed" if failed else "")


def main(argv):
    folders = [lib.REGIONS / argv[0]] if argv else lib.regions()
    for folder in folders:
        print(crawl(folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
