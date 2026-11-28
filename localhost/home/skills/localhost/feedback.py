#!/usr/bin/env python3
"""What the person did with the picks, moved from the state into the files, where the next picks can read it.

    feedback.py sync            write new responses into picks/<month>.md and new verdicts into stays/. It prints only
                                what is new, so the calendar event calls no model when nothing happened
    feedback.py golden <slug>   a stay that was rated highly joins the golden set of its region

The app writes `client` in the state: {"responses": {slug: {"response": "booked" | "not_for_me" | "more_like_this", "at": t}},
"verdicts": {slug: {"text": "one line", "at": t}}}. A write there starts no turn and costs no tokens."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib
import picks
import session

STAYS = lib.HOME / "stays"
SAID = {"booked": "booked", "not_for_me": "not for me", "more_like_this": "more like this"}


def stay(slug):
    return next(iter(sorted(STAYS.glob(f"*-{slug}.md"), reverse=True)), None)


def sync():
    users = {lib.region(folder)["user"] for folder in lib.regions()}
    for user in sorted(users):
        client = session.state(user).get("client") or {}
        for slug, said in sorted((client.get("responses") or {}).items()):
            response = (said or {}).get("response")
            path = next((p for p in reversed(picks.months()) if slug in picks.load(p)[1]), None)
            if response not in SAID or not path:
                continue
            keys, month = picks.load(path)
            pick = month[slug]
            if pick.get("response") != response:
                pick["response"] = response
                picks.store(path, keys, month)
                print(f"response: {pick.get('name')} in {pick.get('town')} ({slug}): {SAID[response]}. It was picked because: {pick.get('why')}")
            if response == "booked" and not stay(slug):
                house, _ = lib.read(lib.REGIONS / str(pick.get("region")) / "properties" / f"{slug}.md") if pick.get("region") else ({}, "")
                lib.write(STAYS / f"{keys.get('weekend')}-{slug}.md",
                          {"slug": slug, "name": pick.get("name"), "town": pick.get("town"), "region": pick.get("region"),
                           "weekend": keys.get("weekend"), "booking_url": house.get("booking_url", ""), "verdict": ""},
                          f"Picked because: {pick.get('why')}")
        for slug, said in sorted((client.get("verdicts") or {}).items()):
            text, path = " ".join(str((said or {}).get("text") or "").split()), stay(slug)
            if not text or not path:
                continue
            keys, body = lib.read(path)
            if keys.get("verdict") != text:
                lib.write(path, {**keys, "verdict": text}, body)
                print(f"verdict after the stay at {keys.get('name')} in {keys.get('town')} ({slug}): {text}")
    return 0


def golden(slug):
    path = stay(slug)
    keys = lib.read(path)[0] if path else {}
    if not keys.get("booking_url") or not keys.get("region"):
        print(f"no stay with a booking address for {slug}")
        return 1
    file = lib.REGIONS / str(keys["region"]) / "golden.md"
    have = file.read_text() if file.exists() else "# Golden set\n\nStays that were rated highly. The crawl must find each of them without being told: it never reads this file.\n\n"
    if keys["booking_url"] in have:
        print("already in the golden set")
        return 0
    file.write_text(have.rstrip("\n") + f"\n- {keys['booking_url']} | {keys.get('name')}\n")
    print(f"{keys.get('name')} joined the golden set")
    return 0


def main(argv):
    if argv == ["sync"]:
        return sync()
    if len(argv) == 2 and argv[0] == "golden":
        return golden(argv[1])
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
