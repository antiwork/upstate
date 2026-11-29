"""Booking requests: Localhost does not book.

There is no checkout, no payment and no inventory. A request is one file in requests/, written after everything in it
was checked, and a push to the phone of the person whose picks these are. They, or their own agent, finish the booking
on the host's site. A bad date or a house that cannot be shown never becomes a file someone has to clean up later."""
from datetime import date, timedelta

import lib
import picks
import session

REQUESTS = lib.HOME / "requests"
MAX_NIGHTS = 30


class Refused(ValueError):
    """The request is not one that can be passed on. The message is for the caller."""


def day(value, field):
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise Refused(f"{field} must be a date like 2026-12-12, got {value!r}")


def create(house, check_in, check_out, party=None, note="", today=None, user=None):
    """Write one request and tell the person. Returns the request as a dict. With a user, only a house of that user's
    regions can be asked for."""
    can = {slug: (region, keys) for slug, region, keys, _ in picks.houses(user)}
    if house not in can:
        raise Refused(f"{house!r} is not a house that can be shown: use a slug from monthly_picks or search_stays")
    region, keys = can[house]
    first, last = day(check_in, "check_in"), day(check_out, "check_out")
    nights = (last - first).days
    if nights < 1:
        raise Refused("check_out has to be after check_in")
    if first < (today or date.today()):
        raise Refused(f"check_in {first} is in the past")
    if nights > MAX_NIGHTS:
        raise Refused(f"stays longer than {MAX_NIGHTS} nights are not supported")
    if nights < keys["min_nights"]:
        raise Refused(f"{keys['name']} takes stays of {keys['min_nights']} nights or more")
    try:
        party = int(region["adults"] + region["children"] if party is None else party)
    except (TypeError, ValueError):
        raise Refused(f"party must be a number, got {party!r}")
    if not 1 <= party <= keys["sleeps"]:
        raise Refused(f"{keys['name']} sleeps {keys['sleeps']}: party must be between 1 and {keys['sleeps']}")
    request = {"house": house, "name": keys["name"], "town": keys["town"], "region": region["folder"].name,
               "check_in": first.isoformat(), "check_out": last.isoformat(), "party": party, "booking_url": keys["booking_url"],
               "status": "recorded", "notified": "", "asked": lib.today()}
    token = (session.state(region["user"]).get("client") or {}).get("push_token")
    request["notified"] = picks.push(token, f"Booking requested: {keys['name']}",
                                     f"{picks.span(first, nights)}, for {party}. Nothing is booked yet: finish it on the host's site.")
    lib.write(REQUESTS / f"{first.isoformat()}-{house}.md", request, " ".join(str(note or "").split()) or "No note.")
    return request


def listing(status=None, limit=20, user=None):
    """The requests on file, newest stay first. With a user, only those for a house of that user's regions."""
    folders = None if user is None else {folder.name for folder in lib.regions(user)}
    rows = []
    for path in sorted(REQUESTS.glob("*.md"), reverse=True):
        keys, body = lib.read(path)
        if status in (None, "", keys.get("status")) and (folders is None or keys.get("region") in folders):
            rows.append({**keys, "note": body.strip()})
    return rows[:limit]
