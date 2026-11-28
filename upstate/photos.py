"""Photos, and a floor plan when the property has one.

The page the crawl reads is text (`fetch.strip_html`), and no photo URL survives that: a picture is not
prose. So this module reads the raw HTML once, takes the images the page itself declares (its `og:image`,
its JSON-LD, its `<img>` tags), and mirrors the good ones to disk. Mirroring matters twice over — the app
never hotlinks a stranger's server, and a photo does not turn into a broken frame the day a resort
reorganises its site.

Nothing here guesses. A URL is kept because a tag named it, at a plausible size, and a file is kept
because the bytes came back as an image of a plausible size. A floor plan is kept when the page calls it
one; when the page mentions a floor plan but no image is named as one, `possible` says so instead of
inventing a link.
"""
import hashlib
import json
import os
import re
import struct
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from upstate import fetch

CACHE = fetch.CACHE
HTML_DIR = CACHE / "html"
PHOTO_DIR = CACHE / "photos"
UA = fetch.UA
MIN_BYTES = 12_000  # below this it is a logo, a sprite or a tracking pixel
MIN_WIDTH = 800  # a photo of a place is wider than this; a logo or an icon never is
MIN_HEIGHT = 500
ASPECT = (0.45, 2.6)  # w/h: portrait to a tall 9:16, and nothing stranger
MIN_EDGE = 400  # a declared width or height under this is furniture, not a photo
MAX_PHOTOS = 12

FLOOR_PLAN = re.compile(r"(?i)floor\s*[-_]?\s*plan|floorplan|(\bplans?\b.*\b(main|cabin|loft|first|second)\b)")
SITE_MAP = re.compile(r"(?i)site\s*[-_]?\s*map|property\s*[-_]?\s*(map|plan)|resort\s*[-_]?\s*(map|plan)|"
                      r"cabin\s*[-_]?\s*(map|plan)|campus\s*[-_]?\s*(map|plan)|\bmaps?\b.*\b(grounds|cabins)\b|"
                      r"[-_/]map[-_/.]|[-_/]maps?\b|\bmap of\b|\bgrounds? map\b")
NOT_A_PHOTO = re.compile(
    r"(?i)(sprite|logo|icon|favicon|avatar|badge|pixel|spacer|placeholder|loading|spinner|"
    r"facebook|twitter|instagram|pinterest|linkedin|youtube|tiktok|paypal|visa|mastercard|"
    r"amex|tripadvisor|yelp|google[-_]?play|app[-_]?store|bbb|award|"
    r"\.svg(\?|$)|feed|rss|/wp-json/|emoji|flag|background|\bspacer\b|\bblank\b)")
IMG_TAG = re.compile(r"(?is)<img\b([^>]*)>")
SOURCE_TAG = re.compile(r"(?is)<source\b([^>]*)>")
ATTR = re.compile(r"(?is)\b([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")
META = re.compile(r"(?is)<meta\b([^>]*)>")
LD_JSON = re.compile(r"(?is)<script[^>]+application/ld\+json[^>]*>(.*?)</script>")
LINK_IMAGE = re.compile(r"(?is)<link\b([^>]*(?:image_src|preload)[^>]*)>")
CSS_URL = re.compile(r"""(?i)url\(\s*['"]?([^)'"]+\.(?:jpe?g|png|webp))""")


def html_cache_path(key):
    return HTML_DIR / f"{re.sub(r'[^A-Za-z0-9._-]', '_', key)}.html"


def html_for(key, url, force=False, timeout=25):
    """(raw html, source). source is 'cache', 'web' or an error string; never raises."""
    path = html_cache_path(key)
    if path.exists() and not force:
        return path.read_text(errors="replace"), "cache"
    try:
        status, raw, final = fetch.fetch(url, timeout=timeout)
    except urllib.error.HTTPError as e:
        return "", f"http {e.code}"
    except Exception as e:
        return "", f"{type(e).__name__}: {e}"[:120]
    if status >= 400:
        return "", f"http {status}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<!-- {url} final {final} fetched {time.strftime('%Y-%m-%dT%H:%M:%S')} -->\n{raw}",
                    errors="replace")
    return raw, "web"


def absolutize(base, src):
    if not src:
        return ""
    src = src.strip().split()[0] if " " in src.strip() else src.strip()  # a srcset is "url 2x, url 2x"
    if src.startswith("//"):
        return "https:" + src
    if src.startswith(("http://", "https://")):
        return src
    if src.startswith(("data:", "javascript:", "#", "mailto:")):
        return ""
    return urllib.parse.urljoin(base, src)


def _srcset_best(value):
    """The widest candidate in a srcset ('a.jpg 1x, b.jpg 2x' / 'a.jpg 800w, b.jpg 1600w')."""
    best, best_score = "", -1.0
    for part in value.split(","):
        bits = part.strip().split()
        if not bits:
            continue
        url, score = bits[0], 1.0
        if len(bits) > 1:
            try:
                score = float(bits[1].rstrip("wx"))
            except ValueError:
                score = 1.0
        if score > best_score:
            best, best_score = url, score
    return best


def _attrs(chunk):
    out = {}
    for name, value in ATTR.findall(chunk):
        out[name.lower()] = value.strip("\"'")
    return out


def _keep(url, alt=""):
    """A URL worth showing: not furniture, not a sprite, not a social icon."""
    if not url or NOT_A_PHOTO.search(url) or NOT_A_PHOTO.search(alt or ""):
        return False
    ext = urllib.parse.urlparse(url).path.rsplit(".", 1)[-1].lower() if "." in urllib.parse.urlparse(url).path else ""
    return ext in ("", "jpg", "jpeg", "png", "webp", "avif") or "format=" in url or "image" in url


def from_html(raw, base):
    """Every image the page declares, best first: og:image, then JSON-LD, then <img>, then <link>."""
    found = []

    def add(url, alt="", source="img"):
        url = absolutize(base, url)
        if url and _keep(url, alt):
            found.append({"url": url, "alt": re.sub(r"\s+", " ", alt or "").strip()[:200], "source": source})

    for meta in META.findall(raw):
        attrs = _attrs(meta)
        prop = (attrs.get("property") or attrs.get("name") or "").lower()
        if prop in ("og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"):
            add(attrs.get("content", ""), "", "meta")

    for block in LD_JSON.findall(raw):
        try:
            data = json.loads(block.strip())
        except (ValueError, TypeError):
            continue
        for node in data if isinstance(data, list) else [data]:
            if not isinstance(node, dict):
                continue
            for value in (node.get("image"), node.get("photo"), node.get("photos")):
                for item in (value if isinstance(value, list) else [value]):
                    if isinstance(item, str):
                        add(item, str(node.get("name") or ""), "jsonld")
                    elif isinstance(item, dict):
                        add(item.get("url") or item.get("contentUrl") or "", str(item.get("caption") or ""), "jsonld")

    for chunk in IMG_TAG.findall(raw):
        attrs = _attrs(chunk)
        width = attrs.get("width", "")
        height = attrs.get("height", "")
        if (width.isdigit() and int(width) < MIN_EDGE) or (height.isdigit() and int(height) < MIN_EDGE):
            continue
        # A srcset is the page offering the same picture at several sizes: take the widest, because a
        # phone screenshot of a "small" variant is what makes a listing look cheap.
        src = (_srcset_best(attrs["srcset"]) if attrs.get("srcset") else "") or attrs.get("src") \
            or attrs.get("data-src") or attrs.get("data-lazy-src") or attrs.get("data-original") or ""
        add(src, attrs.get("alt", ""), "img")

    for chunk in SOURCE_TAG.findall(raw):
        attrs = _attrs(chunk)
        if attrs.get("srcset") and "image" in (attrs.get("type") or "image"):
            add(_srcset_best(attrs["srcset"]), "", "source")

    for chunk in LINK_IMAGE.findall(raw):
        attrs = _attrs(chunk)
        if (attrs.get("rel") or "").lower() in ("image_src", "preload") and "image" in (attrs.get("as") or "image"):
            add(attrs.get("href", ""), "", "link")

    # A WordPress theme usually puts the hero in a background-image, where no <img> tag exists but the
    # photo is just as real. Anything the CSS points at is a candidate on the same terms as the rest.
    for url in CSS_URL.findall(raw):
        add(url, "", "css")

    seen, ordered = set(), []
    for item in found:
        key = urllib.parse.urlparse(item["url"]).path.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(item)
    return ordered


def is_floor_plan(item):
    haystack = f"{item.get('url', '')} {item.get('alt', '')}"
    return bool(FLOOR_PLAN.search(haystack))


def is_site_map(item):
    return bool(SITE_MAP.search(f"{item.get('url', '')} {item.get('alt', '')}"))


def mentions_floor_plan(page_text):
    return bool(re.search(r"(?i)floor\s*[-_]?\s*plans?\b", page_text or ""))


def _extension(content_type, url):
    kind = (content_type or "").split(";")[0].strip().lower()
    mapped = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp", "image/avif": "avif"}
    if kind in mapped:
        return mapped[kind]
    ext = urllib.parse.urlparse(url).path.rsplit(".", 1)[-1].lower()
    return ext if ext in ("jpg", "jpeg", "png", "webp", "avif") else "jpg"


def dimensions(data):
    """(width, height) read from the bytes themselves: PNG, JPEG or WEBP. None when it is not one of those."""
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                height, width = struct.unpack(">HH", data[i + 5:i + 9])
                return width, height
            i += 2 + length
        return None
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        kind = data[12:16]
        if kind == b"VP8X":
            width = int.from_bytes(data[24:27], "little") + 1
            height = int.from_bytes(data[27:30], "little") + 1
            return width, height
        if kind == b"VP8 ":
            width, height = struct.unpack("<HH", data[26:30])
            return width & 0x3FFF, height & 0x3FFF
        if kind == b"VP8L":
            bits = int.from_bytes(data[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None


def plausible_photo(width, height):
    """A photo of a place is wide and tall enough to be one, and shaped like a photograph.

    A logo is small; a Squarespace "Background.jpg" is a 2,500 x 6,250 blank column that would win any
    sort by pixel count and then render as an empty cream field where the hero should be.
    """
    if not width or not height:
        return True  # a format we cannot measure is not a reason to throw the picture away
    return width >= MIN_WIDTH and height >= MIN_HEIGHT and ASPECT[0] <= width / height <= ASPECT[1]


def mirror(url, referer="", timeout=25, min_width=MIN_WIDTH, min_height=MIN_HEIGHT):
    """Download one image. Returns {file, bytes, content_type} or an error string."""
    req = urllib.request.Request(url, headers={
        # No avif: a CDN that offers it will hand back a file older iOS and Android cameras-in-pocket
        # cannot draw. webp and jpeg are what every client we have actually renders.
        "user-agent": UA, "accept": "image/webp,image/jpeg,image/png;q=0.9,*/*;q=0.8",
        "referer": referer or urllib.parse.urlparse(url).scheme + "://" + urllib.parse.urlparse(url).netloc + "/"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content_type = resp.headers.get("content-type", "")
            body = resp.read(8_000_000)
    except urllib.error.HTTPError as e:
        return f"http {e.code}"
    except Exception as e:
        return f"{type(e).__name__}: {e}"[:120]
    if not content_type.lower().startswith("image/"):
        return f"not an image: {content_type[:40]}"
    if len(body) < MIN_BYTES:
        return f"too small: {len(body)} bytes"
    size = dimensions(body)
    if size and (size[0] < min_width or size[1] < min_height):
        return f"too small to be a photo: {size[0]}x{size[1]}"
    PHOTO_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{hashlib.sha1(body).hexdigest()[:16]}.{_extension(content_type, url)}"
    path = PHOTO_DIR / name
    if not path.exists():
        path.write_bytes(body)
    return {"file": name, "bytes": len(body), "content_type": content_type,
            "width": size[0] if size else None, "height": size[1] if size else None}


def collect(key, url, page_text="", limit=8):
    """Read the raw page, mirror up to `limit` photos, and name a floor plan if the page names one."""
    raw, source = html_for(key, url)
    if not raw:
        return {"photos": [], "floor_plan": None, "floor_plan_possible": mentions_floor_plan(page_text),
                "error": source, "source": source}
    got = _take(raw, url, page_text, limit, MIN_WIDTH, MIN_HEIGHT)
    got["source"] = source
    if not got["photos"]:
        # A place with only small pictures still needs a picture: relax the floor rather than ship an
        # empty card. The entries keep their real size, so a client can decide what to do with them.
        got = _take(raw, url, page_text, limit, 320, 200)
        got["relaxed"] = True
    return got


def _take(raw, url, page_text, limit, min_width, min_height):
    candidates = from_html(raw, url)
    photos, floor_plan, site_map, problems = [], None, None, []
    for item in candidates:
        if len(photos) >= limit and floor_plan and site_map:
            break
        labelled = is_floor_plan(item) or is_site_map(item)
        if len(photos) >= limit and not labelled:
            continue
        got = mirror(item["url"], referer=url, min_width=min_width, min_height=min_height)
        if not isinstance(got, dict):
            problems.append(f"{item['url']}: {got}")
            continue
        entry = {"url": item["url"], "file": got["file"], "alt": item["alt"], "source": item["source"],
                 "bytes": got["bytes"], "width": got.get("width"), "height": got.get("height")}
        if is_floor_plan(item):
            if not floor_plan:
                photos.append({**entry, "floor_plan": True})
                floor_plan = item["url"]
        elif is_site_map(item):
            if not site_map:
                photos.append({**entry, "site_map": True})
                site_map = item["url"]
        elif len(photos) < limit:
            photos.append(entry)
    def shape_rank(p):
        w, h = p.get("width") or 0, p.get("height") or 0
        ratio = (w / h) if w and h else 1.5
        return (abs(ratio - 1.5), -(w * h))  # 3:2 first, then the biggest

    photos.sort(key=shape_rank)
    return {"photos": photos, "floor_plan": floor_plan, "site_map": site_map,
            "floor_plan_possible": bool(floor_plan) or mentions_floor_plan(page_text),
            "candidates": len(candidates), "problems": problems[:5]}


def public_url(file_name, base=""):
    return f"{base.rstrip('/')}/photo/{file_name}" if base else f"/photo/{file_name}"


def for_api(items, base=""):
    """What a client gets: a URL it can fetch, the alt text, and whether it is the floor plan."""
    out = []
    for item in items or []:
        if isinstance(item, str):
            out.append({"url": item, "alt": "", "floor_plan": False})
            continue
        url = public_url(item["file"], base) if item.get("file") else item.get("url", "")
        out.append({"url": url, "alt": item.get("alt", ""), "floor_plan": bool(item.get("floor_plan"))})
    return out
