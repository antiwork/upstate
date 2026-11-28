#!/usr/bin/env python3
"""The crawl queue of a region: queue.txt, one line for each address ever found, so none is visited twice.

    - [ ] https://host/page | search: valley cabin direct booking        still to visit
    - [x] https://host/page | kept: the-slug                              a record was written
    - [-] https://host/page | dropped: on Airbnb                          dropped, with the reason

    crawlqueue.py batch [n]                    the next n addresses to visit (5) of every region; no output when none is left.
                                               An address that was offered twice and still has no record and no reason
                                               is dropped, so one bad page cannot be read again every half hour
    crawlqueue.py add <region> <url> <note>    a property page found on the way, such as one house of a manager
    crawlqueue.py drop <region> <url> <why>    this address is not a house we keep
    crawlqueue.py count <region>"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib

LINE = re.compile(r"- \[(.)\] (\S+)(?: \| (.*))?")
OFFERED = re.compile(r" \(offered (\d+)\)$")
TRIES = 2
HEAD = "Crawl queue. One line for each address the crawl found. `[ ]` is still to visit, `[x]` was kept, `[-]` was dropped.\n\n"


def load(folder):
    """{url: [mark, note]} in the order of the file."""
    path = Path(folder) / "queue.txt"
    rows = {}
    for line in path.read_text().splitlines() if path.exists() else []:
        if m := LINE.fullmatch(line.strip()):
            rows[m[2]] = [m[1], m[3] or ""]
    return rows


def store(folder, rows):
    path = Path(folder) / "queue.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEAD + "".join(f"- [{mark}] {url} | {note}\n" for url, (mark, note) in rows.items()))


def add(folder, urls, note):
    """Add the addresses that are new and can be a host's own site. Returns how many were new."""
    rows, new = load(folder), 0
    for url in urls:
        if lib.is_direct(url) and (u := lib.normal(url)) not in rows:
            rows[u] = [" ", note]
            new += 1
    if new:
        store(folder, rows)
    return new


def mark(folder, url, sign, note):
    rows = load(folder)
    rows[lib.normal(url)] = [sign, " ".join(note.split())]
    store(folder, rows)


def pending(folder, n=None):
    return [(url, OFFERED.sub("", note)) for url, (sign, note) in load(folder).items() if sign == " "][:n]


def offer(folder, n):
    """The next n addresses for the extractor, each counted as offered once more. One that was offered before as often
    as it may be is dropped here: nothing came of it."""
    rows, out = load(folder), []
    for url, row in rows.items():
        if row[0] != " ":
            continue
        tries = int(m[1]) if (m := OFFERED.search(row[1])) else 0
        note = OFFERED.sub("", row[1])
        if tries >= TRIES:
            row[:] = ["-", f"dropped: not resolved after {TRIES} tries ({note})"]
        elif len(out) < n:
            row[1] = f"{note} (offered {tries + 1})"
            out.append((url, note))
    store(folder, rows)
    return out


def main(argv):
    if argv[:1] == ["batch"]:
        for folder in lib.regions():
            for url, note in offer(folder, int(argv[1]) if len(argv) > 1 else 5):
                print(f"{folder.name} | {url} | {note}")
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd, folder, rest = argv[0], lib.REGIONS / argv[1], argv[2:]
    if cmd == "add" and rest:
        print("added" if add(folder, rest[:1], " ".join(rest[1:]) or "found on the way") else "not added: known already, or not a host's own site")
    elif cmd == "drop" and rest:
        mark(folder, rest[0], "-", "dropped: " + (" ".join(rest[1:]) or "no reason given"))
        print("dropped")
    elif cmd == "count":
        signs = [sign for sign, _ in load(folder).values()]
        print(f"{signs.count(' ')} to visit, {signs.count('x')} kept, {signs.count('-')} dropped")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
