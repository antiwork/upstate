#!/usr/bin/env python3
"""An address a person adds in the app, on its way to the crawl queue.

    propose.py add <user> <url>     one file in proposals/ for the address, or the reason it is not one
    propose.py take                 every waiting address into the queue of the region of its person
    propose.py list                 what waits, one line each

The front of the app runs `add`: that server writes only a few folders of the home, and the queue of a region is not
one of them. `crawlqueue.py batch` runs `take` first, so an address a person adds reaches the extractor within the
half hour, like an address the crawl found. No record is written here: a record is still the extractor's, and it is
still checked against the pages it read."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import crawlqueue
import lib

PROPOSALS = lib.HOME / "proposals"
WAITING = 20  # the most one person has waiting: this is a crawl queue, not a form


def waiting(user=None):
    """[(path, keys)] of the proposals on file, oldest first."""
    rows = []
    for path in sorted(PROPOSALS.glob("*.md")):
        keys, _ = lib.read(path)
        if keys.get("url") and (user is None or keys.get("user") == user):
            rows.append((path, keys))
    return rows


def add(user, url):
    """(how it went, the address or the reason): `added`, `known`, `refused` or `full`."""
    url = str(url or "").strip()
    if not url or len(url) > 500:
        return "refused", "Send one website address."
    if not lib.is_direct(url):
        return "refused", f"That address is on {lib.host(url) or 'no site'}, which is a platform or a directory. Send the house's own site."
    if "." not in lib.host(url):
        return "refused", "Send the address of the house's own website, such as https://millhouse.com."
    folders = lib.regions(user)
    if not folders:
        return "refused", "No region is set up for this account yet, so there is nowhere to look."
    mine = lib.normal(url)
    if any(mine in crawlqueue.load(folder) for folder in folders):
        return "known", f"{mine} is in the crawl already."
    if any(mine == keys["url"] for _, keys in waiting(user)):
        return "known", f"{mine} waits for the next crawl already."
    if len(waiting(user)) >= WAITING:
        return "full", "That is enough waiting for now. Try again after the next crawl."
    PROPOSALS.mkdir(parents=True, exist_ok=True)
    name, n = f"{time.strftime('%Y%m%d-%H%M%S')}-{lib.slug(lib.host(mine))}", 2
    while (PROPOSALS / f"{name}.md").exists():  # two addresses in the same second, or the same host twice: neither file is lost
        name, n = f"{name}-{n}", n + 1
    lib.write(PROPOSALS / f"{name}.md", {"url": mine, "user": user, "at": time.strftime("%Y-%m-%d %H:%M")}, "")
    return "added", mine


def take():
    """Every waiting address into the queue of its person's region. Returns how many were new to the queue."""
    added = 0
    for path, keys in waiting():
        folders = lib.regions(keys.get("user"))
        if folders:
            added += crawlqueue.add(folders[0], [keys["url"]], "from the app")
        else:  # the region of that person is gone: nothing will read it, and it is not left to wait forever
            lib.log(keys["url"], "no region for this account, so the address was dropped")
        path.unlink()
    return added


def main(argv):
    if argv[:1] == ["add"] and len(argv) == 3:
        how, said = add(argv[1], argv[2])
        print(f"{how}: {said}")
        return 0 if how == "added" else 1
    if argv[:1] == ["take"] and len(argv) == 1:
        print(f"{take()} addresses from the app went into the queue")
        return 0
    if argv[:1] == ["list"] and len(argv) == 1:
        for path, keys in waiting():
            print(f"{keys.get('at', '')} | {keys.get('user', '')} | {keys['url']} | {path.name}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
