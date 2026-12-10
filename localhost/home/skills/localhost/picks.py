#!/usr/bin/env python3
"""The monthly picks: what the picks agent chooses from, and how its choice reaches the phone.

    picks.py candidates                     the houses that can be picked this month, one line each. No output when
                                            there is none, so the calendar event calls no model
    picks.py set [--weekend YYYY-MM-DD] [<slug> "<one line on why this one>"]...
                                            up to three picks, and fewer when fewer clear the bar. Writes picks/<month>.md,
                                            sets the display of the user's session, one key per property, and sends the push

A house can be picked when it passes the check, is at or above the trust threshold, fits the budget and the party of
its region file, takes guests on the weekend of the picks, is not taken on it by its own calendar where dates.py can
read one, and was never picked before. A house whose site states no price can be picked too: its card says so.
`set` refuses any other house, and a line of reasons that is a cliche."""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dates
import fetch_page
import lib
import property as schema
import session

PICKS = lib.HOME / "picks"
PUSH = "https://exp.host/--/api/v2/push/send"
MOST, PHOTOS, TEXT = 3, 6, 600
CLICHES = ("nestled", "hidden gem", "perfect for", "cozy getaway", "escape the", "getaway awaits")  # words that say nothing


def load(path):
    """(keys, {slug: {key: value}}) of one month of picks."""
    keys, body = lib.read(path)
    picks, now = {}, None
    for line in body.splitlines():
        if line.startswith("## "):
            now = picks.setdefault(line[3:].strip(), {})
        elif now is not None and ":" in line:
            k, v = line.split(":", 1)
            now[k.strip()] = lib.value(v)
    return keys, picks


def store(path, keys, picks):
    body = "\n\n".join(f"## {slug}\n" + "\n".join(f"{k}: {lib.show(v)}" for k, v in pick.items()) for slug, pick in picks.items())
    lib.write(path, keys, body or "No house cleared the bar this month.")


def months():
    return sorted(PICKS.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9].md"))


def picked():
    return {slug for path in months() for slug in load(path)[1]}


def houses(user=None, friday=None):
    """[(slug, region, keys, body)] for every house that can be shown: it passes the check and every setting of its region.
    With a user, only the houses of that user's regions. With a Friday, only the houses that take guests on that weekend."""
    out = []
    for folder in lib.regions(user):
        region = lib.region(folder)
        for path in sorted((folder / "properties").glob("*.md")):
            keys, body = lib.read(path)
            if (not schema.problems(keys, body, verified=True) and keys["trust_score"] >= region["trust_threshold"]
                    and (keys["price_from"] == schema.UNKNOWN or keys["price_from"] <= region["budget_per_night"]) and keys["sleeps"] >= region["adults"] + region["children"]
                    and keys["min_nights"] <= region["nights"] and not lib.too_far(keys["drive_minutes"], region)
                    and (not friday or all(lib.open_on(keys.get("open"), friday + timedelta(days=n)) for n in range(region["nights"] + 1)))):
                out.append((path.stem, region, keys, body))
    return out


def away():
    """The Fridays of the weekends that a person the picks are for is away: the app's server reads them from the
    calendar that the person connected, and writes them in `client.away` of the state. No calendar is no Friday."""
    users = {lib.region(folder)["user"] for folder in lib.regions()}
    return {day for user in users for day in (session.state(user).get("client") or {}).get("away") or [] if isinstance(day, str)}


def weekend(today=None, gone=()):
    """The Friday of the first weekend that is two weeks away or more: time to book, and still this month's trip.
    A weekend the person is away is passed over, for the next one that is free, up to eight weeks on."""
    day = (today or date.today()) + timedelta(days=14)
    first = day + timedelta(days=(4 - day.weekday()) % 7)
    return next((f for f in (first + timedelta(weeks=n) for n in range(8)) if f.isoformat() not in gone), first)


def card(slug, region, keys, body, why, friday, found=None):
    return {**{k: v for k, v in (found or {}).items() if k in ("dates", "nights_total")},
            "name": keys["name"], "town": keys["town"], "region": region["folder"].name, "drive_minutes": keys["drive_minutes"],
            "sleeps": keys["sleeps"], "min_nights": keys["min_nights"], "manager": keys["manager"],
            "booking_url": keys["booking_url"], **({"also_on_airbnb": True} if keys.get("also_on_airbnb") else {}), "photos": [fetch_page.WIX.sub(r"\1", p) for p in lib.items(body, "Photos")][:PHOTOS], "why": why,
            # Where the house is, when the verifier found it on the map: the app draws the picks on it.
            **({k: keys[k] for k in ("lat", "lng")} if keys.get("lat") is not None and keys.get("lng") is not None else {}),
            # A price that is not stated is left out: the app then says so. A null would be dropped by the merge anyway.
            **({} if keys["price_from"] == schema.UNKNOWN else {"price_from": keys["price_from"]}),
            "description": lib.section(body, "Description")[:TEXT], "month": friday.strftime("%Y-%m"),
            "weekend": friday.isoformat(), "nights": region["nights"]}


def push(token, title, text):
    """Send one notification through Expo's push API. Returns what happened, as a line."""
    if not token:
        return "no push sent: the app has not yet written its push token to the state"
    try:
        answer = lib.post_json(PUSH, {"to": token, "title": title, "body": text, "sound": "default", "data": {"screen": "picks"}},
                               {"Accept": "application/json"})
    except Exception as e:
        return f"push failed: {type(e).__name__}: {e}"
    data = answer.get("data") or {}
    return "push sent" if data.get("status") == "ok" else f"push refused: {data.get('message') or answer}"


def span(friday, nights):
    end = friday + timedelta(days=nights)
    return f"{friday.strftime('%b')} {friday.day} to {end.strftime('%b') + ' ' if end.month != friday.month else ''}{end.day}"


def price(keys):
    return "no price stated" if keys["price_from"] == schema.UNKNOWN else f"from ${keys['price_from']:g}"


def candidates():
    seen, friday = picked(), weekend(gone=away())
    rows = []
    for slug, region, keys, _ in houses(friday=friday):
        found = {} if slug in seen else dates.read(keys, friday, region)
        if slug not in seen and found.get("dates") != dates.TAKEN:  # a house that is taken that weekend is not offered
            rows.append(f"{slug} | {keys['name']} | {keys['town']} | {keys['drive_minutes']} min | {price(keys)} | {dates.line(found)} | sleeps {keys['sleeps']}"
                        f" | trust {keys['trust_score']} | regions/{region['folder'].name}/properties/{slug}.md")
    if rows:
        print(f"{len(rows)} houses can be picked. The weekend starts on Friday {friday.isoformat()} unless you name another.\n" + "\n".join(rows))
    return 0


def choose(pairs, friday):
    can = {slug: rest for slug, *rest in houses(friday=friday)}
    seen, wrong = picked(), []
    if len(pairs) > MOST:
        wrong.append(f"{len(pairs)} picks: three is the most")
    for slug, why in pairs:
        if slug not in can:
            wrong.append(f"{slug}: not a house that can be shown (unknown, under the trust threshold, outside the settings, or closed that weekend)")
        elif slug in seen:
            wrong.append(f"{slug}: was picked in an earlier month")
        if not why.strip():
            wrong.append(f"{slug}: no line on why this one")
        if said := [c for c in CLICHES if c in why.lower()]:
            wrong.append(f"{slug}: the line says \"{said[0]}\", which is true of every house. Say what is true of this one")
    read = {} if wrong else {slug: dates.read(can[slug][1], friday, can[slug][0]) for slug, _ in pairs}
    wrong += [f"{slug}: taken on {span(friday, can[slug][0]['nights'])} by its own calendar ({found['read_at']})"
              for slug, found in read.items() if found.get("dates") == dates.TAKEN]
    if wrong:
        print("nothing set:" + "".join(f"\n  - {w}" for w in wrong))
        return 1
    month = friday.strftime("%Y-%m")
    chosen = {slug: card(slug, *can[slug], why.strip(), friday, read[slug]) for slug, why in pairs}
    store(PICKS / f"{month}.md", {"month": month, "weekend": friday.isoformat(), "sent": lib.today()},
          {slug: {"name": c["name"], "town": c["town"], "region": c["region"], "why": c["why"], "response": ""} for slug, c in chosen.items()})
    users = {region["user"]: region["nights"] for _, region, _, _ in houses()} or {lib.region(f)["user"]: lib.region(f)["nights"] for f in lib.regions()}
    for user, nights in users.items():
        mine = {slug: c for slug, c in chosen.items() if lib.region(lib.REGIONS / c["region"])["user"] == user}
        now = session.state(user)
        said = ((now.get("client") or {}).get("responses") or {})
        gone = {slug: None for slug in (now.get("display") or {}).get("picks") or {}  # what was not wanted leaves the display
                if (said.get(slug) or {}).get("response") == "not_for_me" and slug not in mine}
        # Where the person starts from, so the app can draw the picks and the drive from one place on its map.
        folder = (lib.REGIONS / next(iter(mine.values()))["region"]) if mine else next(iter(lib.regions(user)), None)
        home = lib.region(folder) if folder else None
        session.diff(user, {"month": month, "weekend": friday.isoformat(), "nights": nights,
                            **({"home": {"lat": home["home_lat"], "lng": home["home_lng"]}} if home else {}),
                            "picks": {**gone, **mine}})
        names = ", ".join(c["name"] for c in mine.values())
        title = f"{len(mine)} pick{'s' if len(mine) != 1 else ''} for {span(friday, nights)}"
        print(f"{user}: {len(mine)} picks on the display. " + (push((now.get("client") or {}).get("push_token"), title, names) if mine else "no push: nothing cleared the bar"))
    return 0


def main(argv):
    if argv[:1] == ["candidates"]:
        return candidates()
    if argv[:1] == ["set"]:
        rest, friday = argv[1:], weekend(gone=away())
        if rest[:1] == ["--weekend"]:
            friday, rest = date.fromisoformat(rest[1]), rest[2:]
        if len(rest) % 2:
            print('each pick is a slug and a line on why: picks.py set <slug> "<why>" ...')
            return 1
        return choose(list(zip(rest[::2], rest[1::2])), friday)
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
