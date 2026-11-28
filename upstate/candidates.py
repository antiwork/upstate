"""Where candidates come from: OpenStreetMap, and a short list of places worth checking first.

OSM is the honest bulk source: it lists businesses that exist and often their own website. It does
not know whether they sell direct, what they cost, or whether the site is alive. That is the agent's
job, and `eval/known_great.json` (loaded by `upstate.seed --curated`) is the set the picks are graded
against.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OVERPASS = "https://overpass-api.de/api/interpreter"
ROOT = Path(__file__).resolve().parent.parent

# Named regions as boxes (south, west, north, east) around a home base.
REGIONS = {
    "catskills": (41.55, -75.45, 42.45, -73.85),
    "hudson-valley": (41.00, -74.45, 42.10, -73.55),
    "berkshires": (42.00, -73.60, 42.80, -72.90),
    "poconos": (40.80, -75.90, 41.40, -74.60),
}

TOURISM = "guest_house|chalet|apartment|hotel|motel|camp_site|cottage"


def region_of(lat, lon):
    for name, (s, w, n, e) in REGIONS.items():
        if s <= lat <= n and w <= lon <= e:
            return name
    return None


def overpass(region, limit=600, timeout=180):
    s, w, n, e = REGIONS[region]
    box = f"{s},{w},{n},{e}"
    query = f"""
    [out:json][timeout:{timeout}];
    (
      node["tourism"~"{TOURISM}"]({box});
      way["tourism"~"{TOURISM}"]({box});
    );
    out center tags {limit};
    """
    req = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": query}).encode(),
                                 headers={"user-agent": "upstate-index/0.1 (mote agent)"})
    with urllib.request.urlopen(req, timeout=timeout + 30) as resp:
        data = json.load(resp)
    rows = []
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        name = tags.get("name")
        if not name:
            continue
        site = tags.get("website") or tags.get("contact:website") or tags.get("url")
        phone = tags.get("phone") or tags.get("contact:phone")
        if not (site or phone):
            continue
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        rows.append({
            "key": f"osm:{el['type']}:{el['id']}", "name": name[:120], "url": site,
            "town": (tags.get("addr:city") or tags.get("addr:place") or "")[:60] or None,
            "county": None, "region": region, "lat": lat, "lon": lon,
            "kind": (tags.get("tourism") or "").replace("_", "") or None,
            "source": "osm",
        })
    return rows


def curated():
    path = ROOT / "eval" / "known_great.json"
    if not path.exists():
        return []
    out = []
    for row in json.loads(path.read_text()):
        url = row["url"].rstrip("/")
        key = "curated:" + urllib.parse.urlparse(url).netloc.replace("www.", "")
        out.append({"key": key, "name": row["name"], "url": url, "town": row.get("town"),
                    "county": row.get("county"), "region": row.get("region", "catskills"),
                    "lat": row.get("lat"), "lon": row.get("lon"), "kind": row.get("kind", "inn"),
                    "source": "curated"})
    return out


def seed(region=None, limit=600, curated_first=True):
    rows = []
    if curated_first:
        rows.extend(c for c in curated() if region is None or c["region"] == region)
    regions = [region] if region else list(REGIONS)
    for name in regions:
        try:
            rows.extend(overpass(name, limit=limit))
        except Exception as e:  # a busy Overpass is not a reason to lose the curated rows
            print(f"overpass {name}: {type(e).__name__}: {e}")
        time.sleep(1)
    return rows
