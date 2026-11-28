#!/usr/bin/env python3
"""The golden set: did the crawl find each stay that was rated highly, without being told?

    golden.py [region]     one line for each golden stay; exit 1 when one is missing

A stay is found when a house in properties/ has its booking page on the same site."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib


def check(folder):
    file = folder / "golden.md"
    wanted = [line[2:].split("|")[0].strip() for line in file.read_text().splitlines() if line.startswith("- ")] if file.exists() else []
    sites = {lib.host(str(lib.read(p)[0].get("booking_url", ""))): p.stem for p in (folder / "properties").glob("*.md")}
    missing = 0
    for url in wanted:
        found = sites.get(lib.host(url))
        missing += not found
        print(f"{folder.name}: {'found  ' if found else 'MISSING'} {url}" + (f" as {found}" if found else ""))
    if not wanted:
        print(f"{folder.name}: the golden set is empty")
    return missing


def main(argv):
    return 1 if sum(check(f) for f in ([lib.REGIONS / argv[0]] if argv else lib.regions())) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
