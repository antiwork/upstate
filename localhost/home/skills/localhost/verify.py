#!/usr/bin/env python3
"""The verifier: every candidate becomes a property that passed every filter, or is dropped. No model runs here.

    verify.py [region]

For each file in candidates/, and each property whose Airbnb check is a month old:
  1. Dealbreakers that the record itself shows (no kitchen, too many nights).
  2. The Airbnb check, from search results only. A property that is found there is kept and says so: every record
     has a booking page on the host's own site, and a match in search results is a match of names, not of houses.
  3. Trust, 0 to 100: the age of the domain (40), a Google Maps listing whose website is this site (30), and the
     reviews on that listing, which the host did not write (30). The listing is the house's, or its manager's when
     the house is on the site of a manager and has none of its own.
  4. The drive from the home base, estimated from the place on the map, with a few minutes of slack.
A property is dropped, not labelled: its file is deleted and its line in the queue says why."""
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import crawlqueue
import lib
import property as schema
import sources

RECHECK_DAYS = 30
def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def on_airbnb(name, results):
    """The address of a search result that shows this property on Airbnb, or "". It is found when a result on Airbnb
    has the name of the house, word after word, in its title or its text; a leading "the" does not count. Search
    results are all this check may read, so a house that is on Airbnb under another name passes it."""
    said = words(name)
    said = said[1:] if said[:1] == ["the"] and len(said) > 1 else said
    for r in results:
        for text in (words(r["title"]), words(r["description"])):
            if lib.is_airbnb(r["url"]) and any(text[i:i + len(said)] == said for i in range(len(text) - len(said) + 1)):
                return r["url"]
    return ""


def trust(domain_day, listing, today=None):
    """(score, the parts as text). 60 is the bar in a new region file."""
    today = today or date.today()
    years = (today - domain_day).days / 365.25 if domain_day else 0
    age = round(min(years, 10) * 4)
    maps = 30 if listing else 0
    reviews = round(min(listing["reviews"], 50) / 50 * 15 + max(0, min(listing["rating"], 5) - 3) / 2 * 15) if listing and listing["reviews"] else 0
    return age + maps + reviews, f"domain {years:.0f}y {age}/40, maps {maps}/30, reviews {reviews}/30"


def listing_of(keys):
    """(the Maps listing whose website is this property's site or None, a place on the map for the drive or None).
    The listing of a manager says the house is real; it does not say where the house is, so the drive is to the town."""
    site = lib.host(keys["booking_url"])
    mine = lambda found: next((p for p in found if p["website"] and lib.host(p["website"]) == site), None)
    own = match = mine(sources.places(f"{keys['name']} {keys['town']}"))
    if not match and (manager := re.split(r"[,(]|\d{3}", str(keys.get("manager") or ""))[0].strip()):
        match = mine(sources.places(f"{manager} {keys['town']}")) or mine(sources.places(manager))
    where = own or next((p for p in sources.places(str(keys["town"])) if p["lat"] is not None), None)
    return match, where


def judge(keys, region):
    """(keys with what the verifier found, "") for a property that passes, or (None, why it is dropped)."""
    if keys.get("kitchen") is not True:
        return None, "no kitchen"
    if keys["min_nights"] > region["nights"]:
        return None, f"needs {keys['min_nights']} nights"
    query = f'"{keys["name"]}" {keys["town"]} airbnb'
    there = bool(on_airbnb(keys["name"], sources.search(query)))
    match, where = listing_of(keys)
    score, parts = trust(sources.registered(lib.host(keys["booking_url"])), match)
    if score < region["trust_threshold"]:
        return None, f"trust {score} is under {region['trust_threshold']} ({parts})"
    if not where or where["lat"] is None:
        return None, "no place on the map, so no drive time"
    minutes = lib.drive_minutes(region["home_lat"], region["home_lng"], where["lat"], where["lng"])
    if lib.too_far(minutes, region):
        return None, f"{minutes} minutes away"
    keys = {k: v for k, v in keys.items() if k != "also_on_airbnb"}
    return {**keys, "drive_minutes": minutes, "trust_score": score, "lat": where["lat"], "lng": where["lng"],
            **({"also_on_airbnb": True} if there else {}), "airbnb_checked": lib.today()}, ""


def verify(folder):
    region = lib.region(folder)
    due = (date.today() - timedelta(days=RECHECK_DAYS)).isoformat()
    paths = sorted((folder / "candidates").glob("*.md")) + [p for p in sorted((folder / "properties").glob("*.md"))
                                                            if str(lib.read(p)[0].get("airbnb_checked", "")) <= due]
    kept = dropped = failed = 0
    for path in paths:
        keys, body = lib.read(path)
        wrong = schema.problems(keys, body, verified=False)
        try:
            new, why = (None, "; ".join(wrong)) if wrong else judge(keys, region)
        except SystemExit:
            raise
        except Exception as e:  # a lookup that failed says nothing about the house: it stays for the next run
            failed += 1
            print(f"  {path.stem}: not verified, {type(e).__name__}: {e}", file=sys.stderr)
            continue
        if new:
            schema.save(folder / "properties" / path.name, new, body)
            kept += 1
        else:
            crawlqueue.mark(folder, keys.get("source") or keys.get("booking_url") or path.stem, "-", f"dropped: {why}")
            dropped += 1
            print(f"  dropped {path.stem}: {why}")
        if not new or path.parent.name == "candidates":
            path.unlink()
    total = len(list((folder / "properties").glob("*.md")))
    return f"{region['name']}: {kept} verified, {dropped} dropped, {total} houses pass every filter" + (f", {failed} to try again" if failed else "")


def main(argv):
    for folder in [lib.REGIONS / argv[0]] if argv else lib.regions():
        print(verify(folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
