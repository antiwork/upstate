"""The one shape a property lands in, and the checks that keep a model's page reading honest.

Nothing here calls a model. `check_property` is the gate between an agent's JSON and Postgres,
and `quote_in_page` is what stops an invented price or amenity from being stored: every evidence
quote has to appear in the page text the agent was given.
"""
import re

KINDS = {"cabin", "inn", "lodge", "house", "farmstay", "glamping", "bnb", "motel", "cottage"}

AMENITIES = {
    "hot_tub": ["hot tub", "jacuzzi", "spa tub", "soaking tub"],
    "sauna": ["sauna"],
    "fireplace": ["fireplace", "wood stove", "woodstove", "wood-burning stove"],
    "pets": ["pet friendly", "pets welcome", "dogs welcome", "dog friendly", "pets are welcome"],
    "pool": ["pool", "swimming hole"],
    "lake": ["lake access", "lakefront", "on the lake", "lake front"],
    "river": ["river", "creek", "stream"],
    "hiking": ["trail", "hiking"],
    "wifi": ["wi-fi", "wifi", "wireless internet"],
    "kitchen": ["full kitchen", "kitchenette", "kitchen"],
    "ac": ["air conditioning", "a/c"],
    "ev": ["ev charger", "electric vehicle"],
}

BOOKING_PLATFORMS = {
    "own": ["reservations", "book now", "check availability", "request a booking"],
    "ownerrez": ["ownerrez"],
    "lodgify": ["lodgify"],
    "beds24": ["beds24"],
    "guesty": ["guesty"],
    "square": ["squareup", "square.site"],
    "airbnb": ["airbnb.com"],
    "vrbo": ["vrbo.com"],
    "booking": ["booking.com"],
}


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def normalize(text):
    return re.sub(r"\s+", " ", (text or "").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')).strip()


def quote_in_page(quote, page_text):
    """True when the quote is really in the page the agent read (case and whitespace forgiven)."""
    q = normalize(quote).lower()
    if len(q) < 6:
        return False
    return q in normalize(page_text).lower()


class Invalid(Exception):
    """The agent's JSON cannot be stored. The message says what to change; the agent retries."""


def _int(value, lo, hi, field):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Invalid(f"{field} must be a number")
    n = int(value)
    if not lo <= n <= hi:
        raise Invalid(f"{field} must be between {lo} and {hi}")
    return n


def _url(value, field):
    if value in (None, ""):
        return None
    if not isinstance(value, str) or not re.match(r"^https?://[^\s]+\.[^\s]+", value):
        raise Invalid(f"{field} must be an http(s) URL")
    return value.strip()


def _bool(value, field):
    if value is None:
        return None
    if not isinstance(value, bool):
        raise Invalid(f"{field} must be true or false")
    return value


def clean_amenities(values):
    if values is None:
        return []
    if not isinstance(values, list):
        raise Invalid("amenities must be a list of strings")
    out = []
    for v in values[:12]:
        if not isinstance(v, str) or not v.strip():
            raise Invalid("each amenity must be a non-empty string")
        if len(v) > 48:
            raise Invalid(f"amenity too long: {v[:48]!r}")
        out.append(v.strip().lower())
    return sorted(set(out))


def guess_amenities(page_text):
    """What the page itself says, matched against the fixed vocabulary. Used to check, never to invent."""
    low = normalize(page_text).lower()
    found = set()
    for name, words in AMENITIES.items():
        if any(w in low for w in words):
            found.add(name)
    return sorted(found)


def check_property(payload, page_text=None, today=None):
    """Validate one property object. Returns the cleaned dict or raises Invalid with a fixable message.

    When `page_text` is given, each evidence quote must appear in it: a model may summarise a page,
    it may not remember a price.
    """
    if not isinstance(payload, dict):
        raise Invalid("the JSON must be one object")
    name = normalize(payload.get("name") or "")
    if not 2 <= len(name) <= 120:
        raise Invalid("name must be 2 to 120 characters")
    kind = (payload.get("kind") or "").strip().lower()
    if kind not in KINDS:
        raise Invalid(f"kind must be one of {sorted(KINDS)}")
    town = normalize(payload.get("town") or "")
    if not 2 <= len(town) <= 60:
        raise Invalid("town must be 2 to 60 characters")
    direct = _bool(payload.get("direct_booking"), "direct_booking")
    if direct is None:
        raise Invalid("direct_booking must be true or false")
    booking_url = _url(payload.get("booking_url"), "booking_url")
    site_url = _url(payload.get("url"), "url")
    contact = normalize(payload.get("contact") or "")
    if len(contact) > 120:
        raise Invalid("contact must be at most 120 characters")
    if direct and not (booking_url or site_url or contact):
        raise Invalid("a direct booking needs booking_url, url or contact")
    price_min = _int(payload.get("price_min"), 25, 10000, "price_min")
    price_max = _int(payload.get("price_max"), 25, 10000, "price_max")
    if price_min and price_max and price_min > price_max:
        raise Invalid("price_min is above price_max")
    sleeps = _int(payload.get("sleeps"), 1, 40, "sleeps")
    bedrooms = _int(payload.get("bedrooms"), 0, 20, "bedrooms")
    platform = (payload.get("booking_platform") or ("own" if direct else None))
    if platform and platform not in BOOKING_PLATFORMS:
        raise Invalid(f"booking_platform must be one of {sorted(BOOKING_PLATFORMS)}")
    summary = normalize(payload.get("summary") or "")
    if len(summary) > 400:
        raise Invalid("summary must be at most 400 characters")
    why = normalize(payload.get("why_good") or "")
    if len(why) > 400:
        raise Invalid("why_good must be at most 400 characters")
    amenities = clean_amenities(payload.get("amenities"))
    season = normalize(payload.get("season_note") or "")[:200]
    evidence = payload.get("evidence") or {}
    if not isinstance(evidence, dict):
        raise Invalid("evidence must be an object of short quotes from the page")
    clean_evidence = {}
    for key, quote in list(evidence.items())[:8]:
        if not isinstance(quote, str) or not quote.strip():
            raise Invalid(f"evidence.{key} must be a quote from the page")
        if len(quote) > 160:
            raise Invalid(f"evidence.{key} is longer than 160 characters; quote the shortest part that proves it")
        if page_text is not None and not quote_in_page(quote, page_text):
            raise Invalid(f"evidence.{key} is not in the page: {quote[:80]!r}. Quote the page exactly, or leave it out.")
        clean_evidence[str(key)[:24]] = normalize(quote)
    if direct and not clean_evidence:
        raise Invalid("direct_booking needs one evidence quote from the page that proves it")
    if page_text is not None and amenities:
        seen = set(guess_amenities(page_text))
        missing = [a for a in amenities if a in AMENITIES and a not in seen]
        if missing:
            raise Invalid(f"the page does not say {missing}; drop them or keep the plain-language amenity only")
    return {
        "name": name, "kind": kind, "town": town, "direct_booking": direct,
        "booking_url": booking_url, "url": site_url, "contact": contact,
        "price_min": price_min, "price_max": price_max, "sleeps": sleeps, "bedrooms": bedrooms,
        "booking_platform": platform, "amenities": amenities, "summary": summary,
        "why_good": why, "season_note": season, "evidence": clean_evidence,
    }


def check_picks(payload, candidate_ids, count=5):
    """Validate the monthly picks object: exactly `count` distinct ids from the candidate set, each with a reason."""
    if not isinstance(payload, dict):
        raise Invalid("the JSON must be one object")
    picks = payload.get("picks")
    if not isinstance(picks, list):
        raise Invalid("picks must be a list")
    if len(picks) != count:
        raise Invalid(f"picks must hold exactly {count} entries, got {len(picks)}")
    seen, out = set(), []
    for p in picks:
        if not isinstance(p, dict):
            raise Invalid("each pick must be an object")
        pid = p.get("property_id")
        if not isinstance(pid, int) or pid not in candidate_ids:
            raise Invalid(f"property_id {pid!r} is not in the candidate list")
        if pid in seen:
            raise Invalid(f"property_id {pid} is picked twice")
        seen.add(pid)
        why = normalize(p.get("why") or "")
        if not 15 <= len(why) <= 320:
            raise Invalid("why must be 15 to 320 characters")
        if "*" in why or "#" in why:
            raise Invalid("why is plain text: no markdown")
        watch = normalize(p.get("watch") or "")
        if len(watch) > 200:
            raise Invalid("watch must be at most 200 characters")
        out.append({"property_id": pid, "why": why, "watch": watch})
    note = normalize(payload.get("note") or "")
    if len(note) > 400:
        raise Invalid("note must be at most 400 characters")
    return {"picks": out, "note": note}
