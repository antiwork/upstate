#!/usr/bin/env python3
"""Whether a house is free on one weekend, read from the host's own calendar. No model runs here.

    dates.py <region> <slug> <friday YYYY-MM-DD>     one line: open, taken or not read, and where it was read

A calendar is read in the ways below, each a public page or feed of the host's own site that its booking page reads
too. Each way answers only for a site it knows by what the site returns, never by its name, and a site that none of
them knows is `not read`: that is no reason to drop a house, and its card says to check the dates on the site.

  quote    a quote document beside the page of the house: <page>.quote.md?stay=<in>_<out>&party=<adults>-<children>-0
  nights   a calendar of nights from the site's own API: /wp-json/wp/v2/properties?slug=<slug>, then .../<id>/calendar
  rates    a booking engine that fills the page of the house with the rates of a stay: <page>?startDate=<in>&endDate=<out>

Nothing is booked, held or sent: every request is a GET. `nights_total` is the rates of the nights alone, before
cleaning, fees and taxes, when the calendar states them."""
import json
import re
import sys
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lib

OPEN, TAKEN = "open", "taken"


def page(url):
    return lib.request(url)[2].decode("utf-8", "replace")


def quote(house, first, last, adults, children):
    address = house.rstrip("/") + ".quote.md?" + urllib.parse.urlencode({"stay": f"{first}_{last}", "party": f"{adults}-{children}-0"})
    text = page(address)
    said = re.search(r"^Availability: *(not available|available)", text, re.M)
    if not said:
        return None
    rates = re.search(r"^- Nightly rates[^:]*: *\$([\d,]+(?:\.\d+)?)", text, re.M)
    return {"dates": OPEN if said.group(1) == "available" else TAKEN, "read_at": address,
            **({"nights_total": float(rates.group(1).replace(",", ""))} if rates and said.group(1) == "available" else {})}


def nights(house, first, last, adults, children):
    site = urllib.parse.urlsplit(house)
    name = site.path.rstrip("/").rsplit("/", 1)[-1]
    base = f"{site.scheme}://{site.netloc}/wp-json/wp/v2/properties"
    found = lib.get_json(base + "?" + urllib.parse.urlencode({"slug": name, "_fields": "id"}))
    if not isinstance(found, list) or len(found) != 1 or not isinstance(found[0].get("id"), int):
        return None
    address = f"{base}/{found[0]['id']}/calendar"
    calendar = lib.get_json(address)
    days = [(first + timedelta(days=n)).isoformat() for n in range((last - first).days)]
    stay = [calendar.get(day) for day in days] if isinstance(calendar, dict) else []
    if not stay or not all(isinstance(night, dict) and "available" in night for night in stay):
        return None  # the calendar does not reach these nights, or is not a calendar of nights
    free = all(night["available"] == 1 for night in stay) and (stay[0].get("min_stay") or 0) <= len(stay)
    priced = all(isinstance(night.get("price"), (int, float)) for night in stay)
    return {"dates": OPEN if free else TAKEN, "read_at": address, **({"nights_total": float(sum(n["price"] for n in stay))} if free and priced else {})}


def rates(house, first, last, adults, children):
    address = house + ("&" if "?" in house else "?") + urllib.parse.urlencode(
        {"startDate": first, "endDate": last, "numberOfAdults": adults, "numberOfChildren": children})
    text = page(address).replace('\\"', '"')
    if "unitAvailabilityOption" not in text or "thinkreservations" not in text:
        return None
    valid = re.search(r'"validRateTypeAvailabilities":\[(.)', text)
    if not valid or valid.group(1) == "]":
        return {"dates": TAKEN, "read_at": address}
    price = re.search(r'"price":([0-9.]+),"fees"', text)
    return {"dates": OPEN, "read_at": address, **({"nights_total": float(price.group(1))} if price else {})}


WAYS = (quote, nights, rates)


def read(keys, friday, region):
    """{"dates": "open" or "taken", "read_at": where, "nights_total": the rates of the nights when stated}, or {} when
    no way could read the calendar of this house. A way that fails says nothing, and the next one is tried."""
    last = friday + timedelta(days=region["nights"])
    for house in dict.fromkeys(u for u in (keys.get("source"), keys.get("booking_url")) if isinstance(u, str) and lib.is_direct(u)):
        for way in WAYS:
            try:
                found = way(house, friday, last, region["adults"], region["children"])
            except SystemExit:
                raise
            except Exception:
                continue
            if found:
                return found
    return {}


def line(found):
    if not found:
        return "dates not read"
    total = f", ${found['nights_total']:g} for the nights before fees and taxes" if "nights_total" in found else ""
    return f"dates {found['dates']}{total}"


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 1
    folder = lib.REGIONS / argv[0]
    keys, _ = lib.read(folder / "properties" / f"{argv[1]}.md")
    found = read(keys, date.fromisoformat(argv[2]), lib.region(folder))
    print(line(found) + (f" ({found['read_at']})" if found else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
