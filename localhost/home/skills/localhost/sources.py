"""The outside services of the crawl, each behind one function: web search, Google Places, OpenStreetMap, and the age of
a domain.

The keys are SEARCH_API_KEY (Brave Search) and GOOGLE_PLACES_KEY. They are in the environment of the sandbox that
runs the crawl and nowhere in the home."""
import json
import os
import urllib.parse
from datetime import date

import lib

SEARCH = "https://api.search.brave.com/res/v1/web/search"
PLACES = "https://places.googleapis.com/v1/places:searchText"
RDAP = "https://rdap.org/domain/"
OVERPASS = "https://overpass-api.de/api/interpreter"
HOLIDAY = "chalet|guest_house"  # in OpenStreetMap a chalet is a holiday cottage with its own kitchen
FIELDS = "places.id,places.displayName,places.websiteUri,places.location,places.rating,places.userRatingCount,places.formattedAddress"


def key(name):
    if not os.environ.get(name):
        raise SystemExit(f"{name} is not set: it belongs in the environment of the sandbox (see sandbox/README.md)")
    return os.environ[name]


def search(query, count=20):
    """[{url, title, description}] for one web search."""
    data = lib.get_json(f"{SEARCH}?{urllib.parse.urlencode({'q': query, 'count': count})}",
                        {"X-Subscription-Token": key("SEARCH_API_KEY"), "Accept": "application/json"})
    return [{"url": r.get("url", ""), "title": r.get("title", ""), "description": r.get("description", "")}
            for r in (data.get("web") or {}).get("results") or []]


def places(query, lodging=False):
    """[{name, website, lat, lng, rating, reviews, address}] for one Places text search."""
    body = {"textQuery": query, **({"includedType": "lodging"} if lodging else {})}
    data = lib.post_json(PLACES, body, {"X-Goog-Api-Key": key("GOOGLE_PLACES_KEY"), "X-Goog-FieldMask": FIELDS})
    return [{"name": (p.get("displayName") or {}).get("text", ""), "website": p.get("websiteUri", ""),
             "lat": (p.get("location") or {}).get("latitude"), "lng": (p.get("location") or {}).get("longitude"),
             "rating": p.get("rating") or 0, "reviews": p.get("userRatingCount") or 0, "address": p.get("formattedAddress", "")}
            for p in data.get("places") or []]


def osm(box, limit=600):
    """[{name, website, kind}] for the holiday houses of OpenStreetMap inside a box (south, west, north, east) that have a
    website of their own. It needs no key. It knows that a place exists, not what it costs or whether it sells direct."""
    area = ",".join(str(n) for n in box)
    query = f'[out:json][timeout:120];(node["tourism"~"{HOLIDAY}"]({area});way["tourism"~"{HOLIDAY}"]({area}););out center tags {limit};'
    body = lib.request(OVERPASS, urllib.parse.urlencode({"data": query}).encode(), timeout=150)[2]
    out = []
    for element in json.loads(body).get("elements") or []:
        tags = element.get("tags") or {}
        site = tags.get("website") or tags.get("contact:website") or tags.get("url")
        if tags.get("name") and site:
            out.append({"name": tags["name"], "website": site, "kind": tags.get("tourism", "")})
    return out


def registered(domain):
    """The day a domain was registered, or None when the registry does not say."""
    parts = domain.split(".")
    for name in (".".join(parts[-2:]), domain):  # the registry knows the registered name, not a name under it
        try:
            events = lib.get_json(RDAP + name).get("events") or []
        except Exception:
            continue
        for event in events:
            if event.get("eventAction") == "registration":
                return date.fromisoformat(event["eventDate"][:10])
    return None
