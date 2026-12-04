"""What every Localhost script shares: the home, front matter, the region file, and the only doors to the network.

Every request a script makes goes through `get` or `post` here, so every one is logged in logs/fetch.jsonl and
none can reach Airbnb: the Airbnb check reads search results only."""
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

HOME = Path(os.environ.get("MOTE_HOME") or Path(__file__).resolve().parents[2]).resolve()
REGIONS = HOME / "regions"
LOG = HOME / "logs" / "fetch.jsonl"
PAGES = HOME / "logs" / "pages"  # what the extractor read, kept so that what it writes can be checked against it
AIRBNB = re.compile(r"(^|\.)(airbnb\.[a-z.]+|abnb\.me|airbnb)$", re.I)
# Hosts that are a platform or a directory and never a host's own site.
NOT_DIRECT = ("airbnb.", "abnb.me", "vrbo.com", "homeaway.", "booking.com", "expedia.", "hotels.com", "tripadvisor.",
              "facebook.com", "instagram.com", "yelp.com", "google.com", "youtube.com", "pinterest.", "x.com", "twitter.com",
              "linkedin.com", "tiktok.com", "reddit.com", "zillow.com", "realtor.com", "trulia.com", "hipcamp.com",
              "glampinghub.com", "vacasa.com", "evolve.com", "flipkey.com", "kayak.", "trivago.", "agoda.", "hotwire.com",
              "priceline.com", "wikipedia.org", "nytimes.com", "cntraveler.com", "timeout.com", "thrillist.com",
              # Listing sites that resell or scrape other hosts' houses: the first real crawl queued 150 of these in 351.
              "bluepillow.com", "hometogo.", "cozycozy.com", "rentbyowner.com", "byowner.com", "newyorkrentalbyowner.com",
              "vacationcottage.com", "freecancellations.com", "houfy.com", "holidayhomes.com", "tripping.com",
              "a1vacationhomes.com", "vacationrenter.com", "hichee.com", "findamericanrentals.com", "whimstay.com",
              "wimdu.", "redawning.com", "findrentals.com", "vacationhomerents.com", "vacationsrental.com",
              "rentalsource.com", "plumguide.com", "wander.com", "avantstay.com", "sabbaticalhomes.com", "bringfido.com",
              "peerspace.com", "orbitz.com", "despegar.com", "marriott.com", "sunoutdoors.com", "fivestarrelax.com",
              "holidaykeepers.com", "bookdirectvacationrental.com", "rentacaza.com", "stay30.com",
              # Homes to rent by the year or to buy, not for a weekend.
              "redfin.com", "homes.com", "rent.com", "compass.com", "apartments.com", "apartmenthomeliving.com",
              "forrent.com", "zumper.com", "forsalebyowner.com", "renttoownlabs.com",
              # Software for hosts and writing about them, not houses. A host's own site on a builder's subdomain
              # (name.lodgify.com) still passes: only the bare domain is named here.
              "capterra.com", "hosthub.com", "igms.com", "stayfi.com", "usewheelhouse.com", "stewardengine.com",
              "homerunner.io", "deckard.com", "hoteltechnologynews.com", "therealestatecpa.com", "savvy.com",
              "chronogram.com", "fieldmag.com", "remodelista.com")
BARE = ("lodgify.com", "ownerrez.com", "hostaway.com")  # the builder itself; a host's subdomain of it is a host's site


class Blocked(Exception):
    pass


def host(url):
    return (urllib.parse.urlsplit(url if "//" in url else "//" + url).hostname or "").lower().removeprefix("www.")


def is_airbnb(url):
    return bool(AIRBNB.search(host(url)))


def is_direct(url):
    """Whether a URL can be a host's own site: http(s), and not a platform or a directory."""
    h = host(url)
    if "." not in h:
        return False
    if h in BARE:
        return False
    for name in NOT_DIRECT:  # `airbnb.` is the label in any country; `vrbo.com` is that site and what is under it
        if (name[:-1] in h.split(".")) if name.endswith(".") else (h == name or h.endswith("." + name)):
            return False
    return True


def normal(url):
    """One spelling for one page: https, no www, no fragment, no tracking query, no trailing slash."""
    url = url.strip()
    parts = urllib.parse.urlsplit(url if re.match(r"https?://", url) else "https://" + url)
    query = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(parts.query) if not re.match(r"utm_|fbclid|gclid|ref$", k)])
    return urllib.parse.urlunsplit(("https", host(url), parts.path.rstrip("/"), query, ""))


def log(url, status, size=0):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "by": os.environ.get("LOCALHOST_EVENT") or Path(sys.argv[0]).stem,
            "url": re.sub(r"(key|token)=[^&]+", r"\1=...", url), "status": status, "bytes": size}
    with LOG.open("a") as f:
        f.write(json.dumps(line) + "\n")


class Guarded(urllib.request.HTTPRedirectHandler):
    """A redirect is a fetch too: it is refused when it leads to Airbnb."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if is_airbnb(newurl):
            raise Blocked(f"{req.full_url} redirects to Airbnb")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, data=None, headers=None, timeout=30, limit=2_000_000):
    """(status, headers, body bytes) of one request. Airbnb is never fetched, and every request is logged."""
    if is_airbnb(url):
        log(url, "blocked")
        raise Blocked(f"never fetch Airbnb pages: {url}")
    req = urllib.request.Request(url, data, {"User-Agent": "Mozilla/5.0 (compatible; localhost-crawl)", **(headers or {})})
    try:
        with urllib.request.build_opener(Guarded).open(req, timeout=timeout) as r:
            body = r.read(limit)
            log(url, r.status, len(body))
            return r.status, r.headers, body
    except urllib.error.HTTPError as e:
        log(url, e.code)
        raise
    except Blocked:
        log(url, "blocked")
        raise
    except Exception as e:
        log(url, type(e).__name__)
        raise


def get_json(url, headers=None):
    return json.loads(request(url, headers=headers)[2])


def post_json(url, body, headers=None):
    return json.loads(request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **(headers or {})})[2])


# The memory of pages. A model may summarise a page; it may not remember a price. So every page the extractor reads is
# kept, and a record is written only when its quotes and its pictures are in a page that was really read.

def remember(url, text, images):
    path = PAGES / host(url) / (hashlib.sha256(normal(url).encode()).hexdigest()[:16] + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": url, "text": text, "images": images}))


def remembered(*urls):
    """The pages that were read on the sites of these addresses."""
    pages = []
    for name in {host(u) for u in urls if u}:
        for path in sorted((PAGES / name).glob("*.json")) if name else []:
            try:
                pages.append(json.loads(path.read_text()))
            except ValueError:
                continue
    return pages


def squeeze(text):
    """Text as it is compared: one case, one kind of quote mark, one space between words."""
    for a, b in (("\u2019", "'"), ("\u2018", "'"), ("\u201c", '"'), ("\u201d", '"'), ("\u00a0", " ")):
        text = text.replace(a, b)
    return " ".join(text.lower().split())


def quoted(quote, pages):
    """Whether a quote is in one of these pages, word for word."""
    q = squeeze(str(quote))
    return len(q) >= 6 and any(q in squeeze(page.get("text", "")) for page in pages)


# Front matter: `key: value` lines between two `---` lines, then the body. No nesting, so no YAML library.

def value(text):
    text = text.strip()
    if text in ("true", "false"):
        return text == "true"
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    return text[1:-1] if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'" else text


def parse(text):
    """(keys, body) of a Markdown file with front matter. A file without it has no keys."""
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not m:
        return {}, text
    pairs = (line.split(":", 1) for line in m.group(1).splitlines() if ":" in line and not line.startswith("#"))
    return {k.strip(): value(v) for k, v in pairs}, m.group(2)


def read(path):
    return parse(Path(path).read_text(errors="replace"))


def show(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return " ".join(str(v).split())


def dump(keys, body):
    head = "\n".join(f"{k}: {show(v)}" for k, v in keys.items())
    return f"---\n{head}\n---\n\n{body.strip()}\n"


def write(path, keys, body):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".new").write_text(dump(keys, body))
    os.replace(path.with_suffix(".new"), path)


def section(body, title):
    """The lines under `## title`, up to the next heading."""
    m = re.search(rf"^## {re.escape(title)}[ \t]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return m.group(1).strip() if m else ""


def items(body, title):
    return [line[2:].strip() for line in section(body, title).splitlines() if line.startswith("- ") and line[2:].strip()]


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


REGION = {"name": str, "user": str, "home_base": str, "home_lat": (int, float), "home_lng": (int, float),
          "max_drive_hours": (int, float), "nights": int, "budget_per_night": (int, float), "adults": int, "children": int,
          "trust_threshold": int}


def regions(user=None):
    """The folders of the regions, or of those whose region file names this user."""
    found = sorted(p.parent for p in REGIONS.glob("*/region.md"))
    return found if user is None else [f for f in found if read(f / "region.md")[0].get("user") == user]


def region(folder):
    """The settings of one region, with its seed queries and towns. Nothing about a region or a user is in the code."""
    keys, body = read(Path(folder) / "region.md")
    for name, kind in REGION.items():
        if not isinstance(keys.get(name), kind) or isinstance(keys.get(name), bool):
            raise SystemExit(f"{folder}/region.md: `{name}` is missing or not a {kind.__name__ if isinstance(kind, type) else 'number'}")
    box = None
    if keys.get("box"):  # optional: south, west, north, east. With it the crawl also asks OpenStreetMap
        try:
            box = [float(n) for n in str(keys["box"]).split(",")]
            assert len(box) == 4 and box[0] < box[2] and box[1] < box[3]
        except (ValueError, AssertionError):
            raise SystemExit(f"{folder}/region.md: `box` is not south, west, north, east")
    return {**keys, "box": box, "folder": Path(folder), "queries": items(body, "Seed queries"), "towns": items(body, "Towns")}


def drive_minutes(lat1, lng1, lat2, lng2):
    """An estimate, not a route: the straight line in miles, 1.3 times as long by road, at 45 miles an hour."""
    a, b, d = math.radians(lat1), math.radians(lat2), math.radians(lng2 - lng1)
    arc = 2 * math.asin(math.sqrt(math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(d / 2) ** 2))
    return round(3959 * arc * 1.3 / 45 * 60)


DRIVE_SLACK = 15  # minutes over the longest drive that still pass: the drive is an estimate, and it is wrong by this much


def too_far(minutes, region):
    return minutes > region["max_drive_hours"] * 60 + DRIVE_SLACK


SEASON = re.compile(r"(\d\d)-(\d\d) to (\d\d)-(\d\d)")


def is_season(text):
    """`all year`, or the first and the last day a house takes guests, as `04-15 to 10-15`."""
    m = SEASON.fullmatch(str(text))
    return text == "all year" or bool(m and all(1 <= int(a) <= 12 and 1 <= int(b) <= 31 for a, b in (m.groups()[:2], m.groups()[2:])))


def open_on(text, day):
    """Whether a house with this season takes guests on this day. No season stated is a house that is open."""
    m = SEASON.fullmatch(str(text or ""))
    if not m:
        return True
    first, last, now = m.group(1, 2), m.group(3, 4), (f"{day.month:02d}", f"{day.day:02d}")
    return first <= now <= last if first <= last else now >= first or now <= last


def today():
    return date.today().isoformat()
