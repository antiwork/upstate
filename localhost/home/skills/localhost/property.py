#!/usr/bin/env python3
"""The property schema and its check. One Markdown file per property.

    property.py check <file>...        say what is wrong with each file; exit 1 if any is wrong
    property.py write <region> < json  the extractor's only way to make a record: a record with a missing field, a
                                       quote that is not in a page it read, or a picture that no page showed is
                                       rejected, and nothing is written

A file in candidates/ was extracted and is not yet verified. A file in properties/ passed every filter: the verifier
adds drive_minutes, trust_score and airbnb_checked and moves it there. The check asks for those three only there."""
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import crawlqueue
import lib

EXTRACTED = {"name": str, "town": str, "sleeps": int, "kitchen": bool, "min_nights": int, "booking_url": str, "manager": str,
             "source": str, "last_checked": str}
UNKNOWN = "unknown"  # a price the site does not state. Most sites keep their rates inside a booking widget
PROOF = 200  # the most characters of one quote: the shortest part of the page that proves the fact
# Money that is not dollars. The record holds dollars, so a page that prices in another money states no dollar price.
FOREIGN = re.compile(r"[£€¥₹]|\b(?:CAD|AUD|NZD|EUR|GBP|CHF|SEK|NOK|DKK)\b|(?i:\b(?:CA|AU|NZ|HK|SG)\$)")
VERIFIED = {"drive_minutes": int, "trust_score": int, "airbnb_checked": str}
OPTIONAL = ("open", "also_on_airbnb", "lat", "lng")  # the season the site states, what the Airbnb check found, and the house on the map
ORDER = ["name", "town", "drive_minutes", "sleeps", "kitchen", "min_nights", "price_from", "open", "booking_url", "manager", "source",
         "trust_score", "also_on_airbnb", "airbnb_checked", "lat", "lng", "last_checked"]


def is_date(text):
    try:
        return bool(date.fromisoformat(str(text)))
    except ValueError:
        return False


def problems(keys, body, verified):
    """What is wrong with one record, as a list of lines. An empty list is a record that passes."""
    out = []
    for name, kind in {**EXTRACTED, **(VERIFIED if verified else {})}.items():
        v = keys.get(name)
        if v is None or v == "":
            out.append(f"`{name}` is missing")
        elif not isinstance(v, kind) or (isinstance(v, bool) and kind is not bool):
            out.append(f"`{name}` is {v!r}, not {'a number' if kind is not str and kind is not bool else kind.__name__}")
    ok = lambda name, kind=(int, float): isinstance(keys.get(name), kind) and not isinstance(keys.get(name), bool)
    if ok("sleeps") and keys["sleeps"] < 1:
        out.append("`sleeps` is less than 1")
    if ok("min_nights") and keys["min_nights"] < 1:
        out.append("`min_nights` is less than 1")
    price = keys.get("price_from")
    if price is None or price == "":
        out.append(f"`price_from` is missing: the lowest nightly price the site states, or the word {UNKNOWN} when it states none")
    elif price != UNKNOWN and (not ok("price_from") or price <= 0):
        out.append(f"`price_from` is {price!r}: a price in dollars, or the word {UNKNOWN}. Never a guess")
    if keys.get("kitchen") is False:
        out.append("no kitchen: this is a dealbreaker, the property is dropped and not recorded")
    url = keys.get("booking_url")
    if isinstance(url, str) and url:
        if not re.match(r"https?://", url):
            out.append("`booking_url` is not an http(s) address")
        elif not lib.is_direct(url):
            out.append(f"`booking_url` is on {lib.host(url)}, which is not the host's own site")
    for name in ("last_checked", *(("airbnb_checked",) if verified else ())):
        if isinstance(keys.get(name), str) and keys[name] and not is_date(keys[name]):
            out.append(f"`{name}` is not a date like 2026-12-01")
    if keys.get("open") not in (None, "") and not lib.is_season(keys["open"]):
        out.append(f"`open` is {keys['open']!r}: `all year`, or the first and the last day of the season as `04-15 to 10-15`")
    if ok("trust_score") and not 0 <= keys["trust_score"] <= 100:
        out.append("`trust_score` is not between 0 and 100")
    if keys.get("lat") is not None or keys.get("lng") is not None:  # the place on the map, which the app draws
        if not (ok("lat") and ok("lng")):
            out.append(f"`lat` and `lng` go together and are numbers, or neither is there: got {keys.get('lat')!r} and {keys.get('lng')!r}")
        elif not (-90 <= keys["lat"] <= 90 and -180 <= keys["lng"] <= 180):
            out.append(f"`lat` {keys['lat']} and `lng` {keys['lng']} are not a place on the map")
    if len(lib.section(body, "Description")) < 40:
        out.append("the body has no `## Description` of 40 characters or more")
    photos = lib.items(body, "Photos")
    if not photos or not all(re.match(r"https?://", p) for p in photos):
        out.append("the body has no `## Photos` list of http(s) addresses")
    if not lib.section(body, "Why it fits"):
        out.append("the body has no `## Why it fits`")
    return out


def check(path):
    path = Path(path)
    keys, body = lib.read(path)
    return problems(keys, body, verified=path.parent.name != "candidates")


def body_of(description, photos, why, evidence=None):
    proof = "\n\n## Evidence\n" + "\n".join(f"- {k}: {lib.show(v)}" for k, v in evidence.items()) if evidence else ""
    return f"## Description\n{description.strip()}\n\n## Photos\n" + "\n".join(f"- {p}" for p in photos) + f"\n\n## Why it fits\n{why.strip()}{proof}\n"


def unproven(record, keys, photos):
    """What in a record no page that was read bears out. A model may summarise a page; it may not remember a price."""
    pages = lib.remembered(keys.get("source"), keys.get("booking_url"), record.get("queue_url"))
    if not pages:
        return ["no page of this site was read with fetch_page.py, so nothing in the record can be checked"], {}
    wrong, kept = [], {}
    evidence = record.get("evidence") if isinstance(record.get("evidence"), dict) else {}
    needed = ["kitchen", "booking", *(["price"] if keys.get("price_from") != UNKNOWN else [])]
    for name in [*needed, *(k for k in evidence if k not in needed)][:8]:
        quote = evidence.get(name)
        if not isinstance(quote, str) or not quote.strip():
            wrong.append(f"`evidence.{name}` is missing: quote the words of the page that show it")
        elif len(quote) > PROOF:
            wrong.append(f"`evidence.{name}` is longer than {PROOF} characters: quote the shortest part that proves it")
        elif not lib.quoted(quote, pages):
            wrong.append(f"`evidence.{name}` is not in a page you read: {quote[:80]!r}. Quote the page word for word, or drop the claim")
        elif name == "price" and not re.search(r"\d", quote):
            wrong.append("`evidence.price` has no number in it")
        elif name == "price" and FOREIGN.search(quote):
            wrong.append(f"`evidence.price` prices in another money, so the record states no dollar price: {quote[:80]!r}. "
                         f"Write `\"price_from\": null` and no price quote")
        else:
            kept[str(name)[:24]] = " ".join(quote.split())
    shown = {image for page in pages for image in page.get("images", [])}
    wrong += [f"the picture {p[:80]} was on no page you read: use the addresses under `## Pictures`" for p in photos if p not in shown]
    return wrong, kept


def save(path, keys, body):
    lib.write(path, {k: keys[k] for k in ORDER if k in keys}, body)


def write(folder, record):
    """Make candidates/<slug>.md from what the extractor read, or say why not. Returns (path or None, problems)."""
    region = lib.region(folder)
    wrong = []
    if record.get("whole_house") is not True:
        wrong.append("`whole_house` is not true: a shared place, a room, a hotel or anything that is not a house is dropped")
    photos = [p for p in record.get("photos") or [] if isinstance(p, str)]
    keys = {k: record.get(k) for k in [*EXTRACTED, "price_from"] if k != "last_checked"}
    keys["last_checked"] = lib.today()
    if record.get("open"):
        keys["open"] = record["open"]
    if keys.get("price_from") is None and "price_from" in record:
        keys["price_from"] = UNKNOWN  # null is the extractor saying that the site states no price
    missing, evidence = unproven(record, keys, photos)
    body = body_of(str(record.get("description") or ""), photos, str(record.get("why") or ""), evidence)
    wrong += problems(keys, body, verified=False) + missing
    if isinstance(keys.get("min_nights"), int) and keys["min_nights"] > region["nights"]:
        wrong.append(f"needs {keys['min_nights']} nights and the stay is {region['nights']}: a dealbreaker")
    if any(lib.is_airbnb(str(u)) for u in [keys.get("booking_url"), keys.get("source"), *photos]):
        wrong.append("an Airbnb address is in the record")
    if wrong:
        return None, wrong
    name = lib.slug(f"{keys['name']} {keys['town']}")
    kept = folder / "properties" / f"{name}.md"
    if kept.exists():  # a refresh of a verified house: the price and the text change, what the verifier found stays
        old, _ = lib.read(kept)
        save(kept, {**keys, **{k: old[k] for k in (*VERIFIED, "also_on_airbnb") if k in old}}, body)
        path = kept
    else:
        path = folder / "candidates" / f"{name}.md"
        save(path, keys, body)
    crawlqueue.mark(folder, record.get("queue_url") or keys["source"], "x", f"kept: {name}")
    return path, []


def main(argv):
    if len(argv) >= 2 and argv[0] == "check":
        bad = 0
        for name in argv[1:]:
            wrong = check(name)
            bad += bool(wrong)
            print(f"{name}: {'ok' if not wrong else ''}" + "".join(f"\n  - {w}" for w in wrong))
        return 1 if bad else 0
    if len(argv) == 2 and argv[0] == "write":
        try:
            record = json.loads(sys.stdin.read())
        except ValueError as e:
            print(f"rejected: stdin is not JSON ({e})")
            return 1
        path, wrong = write(lib.REGIONS / argv[1], record)
        print(f"wrote {path.relative_to(lib.HOME)}" if path else "rejected, nothing written:" + "".join(f"\n  - {w}" for w in wrong))
        return 0 if path else 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
