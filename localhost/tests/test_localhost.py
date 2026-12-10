"""Tests of the Localhost scripts. No network and no model: the outside services are replaced, and `mote` is the real one
when it is installed (the state tests are skipped without it).

    python3 -m unittest discover tests"""
import base64
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import contextlib
import io
import urllib.error
import urllib.parse
import urllib.request
import zlib
from unittest import mock
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(tempfile.mkdtemp(prefix="localhost-test-"))
os.environ["MOTE_HOME"] = str(HOME)
sys.path.insert(0, str(ROOT / "home" / "skills" / "localhost"))
sys.path.insert(0, str(ROOT / "bin"))

import bookings  # noqa: E402
import crawl  # noqa: E402
import crawlqueue  # noqa: E402
import dates  # noqa: E402
import feedback  # noqa: E402
import fetch_page  # noqa: E402
import gcal  # noqa: E402
import golden  # noqa: E402
import lib  # noqa: E402
import picks  # noqa: E402
import propose  # noqa: E402
import property as schema  # noqa: E402
import session  # noqa: E402
import sources  # noqa: E402
import verify  # noqa: E402

REGION = "test-valley"
FOLDER = HOME / "regions" / REGION
HAND = ROOT / "tests" / "fixtures" / "hand-written.md"
RECORD = {"queue_url": "https://millhouse.example.org/", "name": "The Mill House", "town": "Milltown, NY", "whole_house": True,
          "sleeps": 5, "kitchen": True, "min_nights": 2, "price_from": 240, "booking_url": "https://millhouse.example.org/book",
          "manager": "The Hale family, 555-0101", "source": "https://millhouse.example.org/",
          "description": "A stone mill house on a creek, with three bedrooms and a full kitchen, let by the same family since 1979.",
          "evidence": {"kitchen": "a full kitchen with a gas range", "booking": "Call 555-0101 to reserve",
                       "price": "From $240 a night, two-night minimum"},
          "photos": ["https://millhouse.example.org/a.jpg", "https://millhouse.example.org/b.jpg"],
          "why": "A long-standing owner with a plain site and a phone number, under the price of its neighbours."}
PAGE = ("The Mill House. A stone mill house on a creek in Milltown, let by the Hale family since 1979. Three bedrooms and "
        "a full kitchen with a gas range. From $240 a night, two-night minimum. Call 555-0101 to reserve.")
LISTING = {"name": "The Mill House", "website": "https://www.millhouse.example.org", "lat": 41.9, "lng": -74.2, "rating": 4.8,
           "reviews": 60, "address": "1 Mill Rd, Milltown, NY"}


def fresh():
    """An empty home with one region in it. Nothing in the scripts names this region or this user."""
    for name in ("regions", "picks", "stays", "sessions", "logs", "requests", "proposals"):
        shutil.rmtree(HOME / name, ignore_errors=True)
    FOLDER.mkdir(parents=True)
    lib.write(FOLDER / "region.md", {"name": "Test Valley", "user": "robin", "home_base": "Testopolis", "home_lat": 40.68,
                                     "home_lng": -73.94, "max_drive_hours": 3, "nights": 2, "budget_per_night": 300, "adults": 2,
                                     "children": 1, "trust_threshold": 60},
              "## Seed queries\n- test valley house book direct\n\n## Towns\n- Milltown, NY\n")
    # What the extractor read: the page of the house, kept by fetch_page.py. A record is checked against it.
    lib.remember("https://millhouse.example.org/", PAGE, ["https://millhouse.example.org/a.jpg", "https://millhouse.example.org/b.jpg"])


def outside(test, search=(), places=(LISTING,), registered=date(2004, 5, 1)):
    """Replace the three outside services for one test."""
    old = sources.search, sources.places, sources.registered
    sources.search = lambda query, count=20: list(search)
    sources.places = lambda query, lodging=False: list(places)
    sources.registered = lambda domain: registered
    test.addCleanup(lambda: [setattr(sources, n, f) for n, f in zip(("search", "places", "registered"), old)])


def verified(name="The Mill House", **more):
    """A house in properties/ that passed every filter. Returns its slug."""
    slug = lib.slug(f"{name} Milltown, NY")
    keys = {**{k: RECORD[k] for k in ("town", "sleeps", "kitchen", "min_nights", "price_from", "booking_url", "manager", "source")},
            "name": name, "drive_minutes": 130, "trust_score": 80, "airbnb_checked": lib.today(), "last_checked": lib.today(), **more}
    schema.save(FOLDER / "properties" / f"{slug}.md", keys, schema.body_of(RECORD["description"], RECORD["photos"], RECORD["why"]))
    return slug


class Schema(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_a_hand_written_property_passes_the_check(self):
        self.assertEqual(schema.check(HAND), [])
        done = subprocess.run([sys.executable, str(ROOT / "home/skills/localhost/property.py"), "check", str(HAND)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_a_record_with_a_missing_field_fails(self):
        keys, body = lib.read(HAND)
        for name in [k for k in schema.ORDER if k not in schema.OPTIONAL]:
            wrong = schema.problems({k: v for k, v in keys.items() if k != name}, body, verified=True)
            self.assertTrue(any(f"`{name}` is missing" in w for w in wrong), name)
        self.assertTrue(schema.problems(keys, "## Description\nshort\n", verified=True))

    def test_a_place_on_the_map_goes_in_twos_and_inside_the_world(self):
        keys, body = lib.read(HAND)
        self.assertEqual(schema.problems({**keys, "lat": 41.9, "lng": -74.2}, body, True), [])
        self.assertTrue(any("go together" in w for w in schema.problems({**keys, "lat": 41.9}, body, True)))
        self.assertTrue(any("not a place on the map" in w for w in schema.problems({**keys, "lat": 91, "lng": -74.2}, body, True)))
        self.assertTrue(any("go together" in w for w in schema.problems({**keys, "lat": "41.9", "lng": -74.2}, body, True)))

    def test_dealbreakers_and_platforms_fail(self):
        keys, body = lib.read(HAND)
        self.assertTrue(any("kitchen" in w for w in schema.problems({**keys, "kitchen": False}, body, True)))
        for url in ("https://www.airbnb.com/rooms/1", "https://www.vrbo.com/1", "https://airbnb.co.uk/rooms/2"):
            self.assertTrue(any("not the host's own site" in w for w in schema.problems({**keys, "booking_url": url}, body, True)), url)

    def test_write_rejects_what_is_missing_and_writes_nothing(self):
        for name in ("name", "town", "sleeps", "kitchen", "min_nights", "price_from", "booking_url", "manager", "source", "description", "photos", "why", "whole_house", "evidence"):
            path, wrong = schema.write(FOLDER, {k: v for k, v in RECORD.items() if k != name})
            self.assertIsNone(path, name)
            self.assertTrue(wrong, name)
        self.assertEqual(list((FOLDER / "candidates").glob("*.md")) if (FOLDER / "candidates").exists() else [], [])

    def test_write_rejects_dealbreakers(self):
        for change in ({"min_nights": 3}, {"kitchen": False}, {"whole_house": False}, {"price_from": 0}, {"photos": ["https://airbnb.com/x.jpg"]}):
            self.assertIsNone(schema.write(FOLDER, {**RECORD, **change})[0], change)

    def test_write_makes_a_candidate_and_marks_the_queue(self):
        crawlqueue.add(FOLDER, [RECORD["queue_url"]], "search: test")
        path, wrong = schema.write(FOLDER, RECORD)
        self.assertEqual(wrong, [])
        self.assertEqual(path.parent.name, "candidates")
        self.assertEqual(schema.check(path), [])
        self.assertEqual(crawlqueue.load(FOLDER)["https://millhouse.example.org"], ["x", "kept: the-mill-house-milltown-ny"])
        self.assertEqual(crawlqueue.pending(FOLDER), [])

    def test_a_quote_that_is_not_in_the_page_is_rejected(self):
        for name, quote in (("price", "From $180 a night"), ("kitchen", "chef's kitchen with marble counters"), ("booking", "short")):
            path, wrong = schema.write(FOLDER, {**RECORD, "evidence": {**RECORD["evidence"], name: quote}})
            self.assertIsNone(path, name)
            self.assertTrue(any(f"evidence.{name}" in w for w in wrong), wrong)
        self.assertIsNone(schema.write(FOLDER, {**RECORD, "evidence": {"kitchen": RECORD["evidence"]["kitchen"]}})[0])
        # case, spacing and curly quotes are forgiven; a paraphrase is not
        self.assertIsNotNone(schema.write(FOLDER, {**RECORD, "evidence": {**RECORD["evidence"], "price": "from  $240 A NIGHT"}})[0])

    def test_a_picture_that_no_page_showed_is_rejected(self):
        path, wrong = schema.write(FOLDER, {**RECORD, "photos": ["https://millhouse.example.org/a.jpg", "https://millhouse.example.org/invented.jpg"]})
        self.assertIsNone(path)
        self.assertTrue(any("invented.jpg" in w for w in wrong))

    def test_a_record_of_a_site_nobody_read_is_rejected(self):
        other = {**RECORD, "queue_url": "https://unread.example.net/", "source": "https://unread.example.net/", "booking_url": "https://unread.example.net/book"}
        path, wrong = schema.write(FOLDER, other)
        self.assertIsNone(path)
        self.assertTrue(any("no page of this site was read" in w for w in wrong))

    def test_a_site_with_no_price_is_recorded_as_unknown_and_never_guessed(self):
        record = {**RECORD, "price_from": None, "evidence": {k: v for k, v in RECORD["evidence"].items() if k != "price"}}
        path, wrong = schema.write(FOLDER, record)
        self.assertEqual(wrong, [])
        self.assertEqual(lib.read(path)[0]["price_from"], "unknown")
        self.assertEqual(schema.check(path), [])
        self.assertIn("## Evidence", path.read_text())
        self.assertIsNone(schema.write(FOLDER, {**RECORD, "price_from": "about 200"})[0])

    def test_a_price_in_another_money_is_not_written_as_dollars(self):
        """The record holds dollars. A page that prices in euros, pounds or Canadian dollars states no dollar price,
        so the record says unknown rather than calling €180 $180."""
        page = PAGE.replace("From $240 a night", "From \u20ac180 a night")
        lib.remember("https://millhouse.example.org/", page, ["https://millhouse.example.org/a.jpg", "https://millhouse.example.org/b.jpg"])
        quote = "From \u20ac180 a night"
        path, wrong = schema.write(FOLDER, {**RECORD, "price_from": 180, "evidence": {**RECORD["evidence"], "price": quote}})
        self.assertIsNone(path)
        self.assertTrue(any("another money" in w for w in wrong), wrong)
        path, wrong = schema.write(FOLDER, {**RECORD, "price_from": None, "evidence": {k: v for k, v in RECORD["evidence"].items() if k != "price"}})
        self.assertEqual(wrong, [])
        self.assertEqual(lib.read(path)[0]["price_from"], "unknown")

    def test_a_refresh_keeps_what_the_verifier_found(self):
        slug = verified(price_from=200, last_checked="2026-01-01")
        path, _ = schema.write(FOLDER, RECORD)
        keys, _ = lib.read(path)
        self.assertEqual((path.parent.name, path.stem, keys["price_from"], keys["trust_score"], keys["last_checked"]),
                         ("properties", slug, 240, 80, lib.today()))


class Queue(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_an_address_is_added_once_and_platforms_never(self):
        urls = ["https://www.millhouse.example.org/?utm_source=x", "http://millhouse.example.org/#top", "https://www.airbnb.com/rooms/5",
                "https://www.vrbo.com/9", "https://www.booking.com/h", "https://www.facebook.com/millhouse", "https://other.example.net/cabin/"]
        self.assertEqual(crawlqueue.add(FOLDER, urls, "search: q"), 2)
        self.assertEqual(crawlqueue.add(FOLDER, urls, "search: q"), 0)
        self.assertEqual([u for u, _ in crawlqueue.pending(FOLDER)], ["https://millhouse.example.org", "https://other.example.net/cabin"])

    def test_a_drop_stays_dropped(self):
        crawlqueue.add(FOLDER, ["https://inn.example.com"], "places: Milltown")
        crawlqueue.mark(FOLDER, "https://inn.example.com/", "-", "dropped: an inn")
        self.assertEqual(crawlqueue.add(FOLDER, ["https://inn.example.com"], "search: again"), 0)
        self.assertEqual(crawlqueue.pending(FOLDER), [])

    def test_an_address_offered_twice_with_nothing_to_show_is_dropped(self):
        crawlqueue.add(FOLDER, ["https://stuck.example.com", "https://fine.example.com"], "search: q")
        self.assertEqual(len(crawlqueue.offer(FOLDER, 5)), 2)
        crawlqueue.mark(FOLDER, "https://fine.example.com", "x", "kept: fine")
        self.assertEqual(crawlqueue.offer(FOLDER, 5), [("https://stuck.example.com", "search: q")])
        self.assertEqual(crawlqueue.offer(FOLDER, 5), [])
        self.assertEqual(crawlqueue.load(FOLDER)["https://stuck.example.com"], ["-", "dropped: not resolved after 2 tries (search: q)"])

    def test_an_address_a_person_adds_is_kept_and_then_read(self):
        self.assertEqual(propose.add("robin", "https://www.airbnb.com/rooms/5"), ("refused", "That address is on airbnb.com, which is a platform or a directory. Send the house's own site."))
        self.assertEqual(propose.add("robin", "millhouse")[0], "refused")
        self.assertEqual(propose.add("nobody", "https://millhouse.example.org")[0], "refused")  # no region, nowhere to look
        self.assertEqual(propose.add("robin", "http://www.millhouse.example.org/#top"), ("added", "https://millhouse.example.org"))
        self.assertEqual(propose.add("robin", "https://millhouse.example.org/")[:2], ("known", "https://millhouse.example.org waits for the next crawl already."))
        self.assertEqual([keys["url"] for _, keys in propose.waiting("robin")], ["https://millhouse.example.org"])
        self.assertEqual(propose.take(), 1)
        self.assertEqual(propose.waiting(), [])
        self.assertEqual(crawlqueue.pending(FOLDER), [("https://millhouse.example.org", "from the app")])
        self.assertEqual(propose.add("robin", "https://millhouse.example.org")[:2], ("known", "https://millhouse.example.org is in the crawl already."))

    def test_two_addresses_of_one_host_are_both_kept(self):
        self.assertEqual(propose.add("robin", "https://inn.example.com/rooms")[0], "added")
        self.assertEqual(propose.add("robin", "https://inn.example.com/about")[0], "added")
        both = [keys["url"] for _, keys in propose.waiting("robin")]
        self.assertEqual([u for u in both if u.startswith("https://inn.example.com")], ["https://inn.example.com/about", "https://inn.example.com/rooms"])
        self.assertIn("2 addresses a person added in the app", self.batch())

    def batch(self):
        return subprocess.run([sys.executable, str(ROOT / "home/skills/localhost/crawlqueue.py"), "batch", "5"], capture_output=True, text=True).stdout

    def test_the_batch_command_says_nothing_when_nothing_is_left(self):
        run = lambda: subprocess.run([sys.executable, str(ROOT / "home/skills/localhost/crawlqueue.py"), "batch", "5"], capture_output=True, text=True).stdout
        self.assertEqual(run(), "")
        crawlqueue.add(FOLDER, ["https://millhouse.example.org"], "search: q")
        self.assertEqual(run().strip(), f"{REGION} | https://millhouse.example.org | search: q")


class Network(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_airbnb_is_never_fetched_and_the_refusal_is_logged(self):
        for url in ("https://www.airbnb.com/rooms/1", "https://airbnb.co.uk/x", "https://abnb.me/abc", "http://m.airbnb.ca/"):
            with self.assertRaises(lib.Blocked):
                lib.request(url)
            self.assertEqual(fetch_page.main([url]), 1)
        rows = [json.loads(line) for line in lib.LOG.read_text().splitlines()]
        self.assertTrue(rows and all(r["status"] == "blocked" for r in rows))

    def test_a_redirect_to_airbnb_is_refused(self):
        class Hop(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "https://www.airbnb.com/rooms/1")
                self.end_headers()

            def log_message(self, *a):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Hop)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        old = os.environ.pop("http_proxy", None), os.environ.pop("HTTP_PROXY", None)
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) for k, v in zip(("http_proxy", "HTTP_PROXY"), old) if v])
        with self.assertRaises(lib.Blocked):
            lib.request(f"http://127.0.0.1:{server.server_port}/")

    def test_a_page_is_read_as_text_links_and_pictures(self):
        html = b"""<html><head><title>Mill House</title><script>ignore()</script></head><body><h1>The Mill House</h1>
        <p>Sleeps 5. From $240 a night.</p><a href="/book">Reserve</a><a href="https://www.airbnb.com/rooms/1">Also here</a>
        <img src="/a.jpg"><img src="/logo.png"></body></html>"""

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(html)

            def log_message(self, *a):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        old = os.environ.pop("http_proxy", None), os.environ.pop("HTTP_PROXY", None)
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) for k, v in zip(("http_proxy", "HTTP_PROXY"), old) if v])
        base = f"http://127.0.0.1:{server.server_port}"
        text, links, images = fetch_page.read(base + "/")
        self.assertIn("From $240 a night.", text)
        self.assertNotIn("ignore()", text)
        self.assertEqual(links, [(base + "/book", "Reserve")])
        self.assertEqual(images, [base + "/a.jpg"])

    def test_a_picture_is_read_at_its_largest_and_not_as_its_blur(self):
        """A gallery lazy-loads: a 2 KB blur stands in `src` while the picture is in `data-src`, and a site that
        resizes its own pictures puts the wide ones in `srcset`. Either way the record gets the house, not the stand-in."""
        blur = "https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg/v1/fill/w_98,h_74,al_c,q_80,blur_2,x.jpg"
        wide = "https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg"
        self.assertEqual(fetch_page.picture({"src": blur}), wide)  # the resize and the blur are undone
        self.assertEqual(fetch_page.picture({"src": blur, "data-src": wide}), wide)
        self.assertEqual(fetch_page.picture({"src": "/small.jpg", "srcset": "/small.jpg 480w, /large.jpg 1600w, /mid.jpg 800w"}), "/large.jpg")
        self.assertEqual(fetch_page.picture({"src": "/one.jpg", "srcset": "/one.jpg 1x, /two.jpg 3x, /three.jpg 2x"}), "/two.jpg")
        self.assertEqual(fetch_page.picture({"src": "data:image/gif;base64,R0lGOD", "data-src": "/real.jpg"}), "/real.jpg")
        self.assertEqual(fetch_page.picture({"src": "data:image/gif;base64,R0lGOD"}), "")
        self.assertEqual(fetch_page.picture({"src": "/plain.jpg"}), "/plain.jpg")
        self.assertEqual(fetch_page.picture({"src": "/a.jpg", "srcset": "/a.jpg 480w,/b.jpg 1600w"}), "/b.jpg")
        wix = ("https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg/v1/fill/w_98,h_74,al_c,q_80,blur_2,x.jpg 1x, "
               "https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg/v1/fill/w_196,h_148,al_c,q_80,blur_2,x.jpg 2x")
        self.assertEqual(fetch_page.picture({"src": "/blur.jpg", "srcset": wix}),            "https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg")

    def test_a_card_shows_a_wix_picture_whole_even_from_a_record_read_before_the_fix(self):
        """A record read before the resize was undone still lists the 98-pixel thumbnail: the card undoes it."""
        blur = "https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg/v1/fill/w_98,h_74,al_c,q_80,blur_2,x.jpg"
        keys = {k: 1 for k in ("name", "town", "drive_minutes", "sleeps", "min_nights", "manager", "booking_url", "price_from")}
        body = f"## Description\nA cabin.\n\n## Photos\n- {blur}\n- https://example.com/b.jpg\n\n## Why it fits\nIt does.\n"
        card = picks.card("c", {"folder": Path("r"), "nights": 2}, keys, body, "why", date(2026, 12, 11))
        self.assertEqual(card["photos"], ["https://static.wixstatic.com/media/c6c409_0d3f~mv2.jpg", "https://example.com/b.jpg"])



class Crawl(unittest.TestCase):
    def setUp(self):
        fresh()

    def test_the_crawl_fills_the_queue_from_search_and_places(self):
        outside(self, search=[{"url": "https://cabins.example.com/one", "title": "", "description": ""},
                              {"url": "https://www.airbnb.com/rooms/7", "title": "", "description": ""}])
        line = crawl.crawl(FOLDER)
        self.assertIn("2 new addresses", line)
        self.assertEqual(dict(crawlqueue.pending(FOLDER)), {"https://cabins.example.com/one": "search: test valley house book direct",
                                                            "https://millhouse.example.org": "places: Milltown, NY"})

    def test_a_region_with_a_box_also_asks_openstreetmap(self):
        outside(self, places=[])
        keys, body = lib.read(FOLDER / "region.md")
        lib.write(FOLDER / "region.md", {**keys, "box": "41.0,-75.4,42.4,-73.5"}, body)
        asked = []
        old = sources.osm
        sources.osm = lambda box, limit=600: asked.append(box) or [{"name": "Brook Chalet", "website": "http://brookchalet.example.com/", "kind": "chalet"},
                                                                   {"name": "On a platform", "website": "https://www.vrbo.com/1", "kind": "chalet"}]
        self.addCleanup(lambda: setattr(sources, "osm", old))
        self.assertIn("1 new addresses", crawl.crawl(FOLDER))
        self.assertEqual((asked, crawlqueue.pending(FOLDER)), ([[41.0, -75.4, 42.4, -73.5]], [("https://brookchalet.example.com", "osm")]))

    def test_one_source_without_its_key_does_not_stop_the_others(self):
        outside(self)
        sources.search = lambda *a, **k: sources.key("A_KEY_THAT_IS_NOT_SET")
        self.assertIn("1 new addresses", crawl.crawl(FOLDER))
        self.assertIn("1 lookups failed", crawl.crawl(FOLDER))

    def test_a_house_checked_a_week_ago_goes_back_in_the_queue(self):
        outside(self, places=[])
        fresh_one, stale = verified("New House"), verified("Old House", source="https://old.example.com/", last_checked=(date.today() - timedelta(days=8)).isoformat())
        self.assertIn("1 houses to refresh", crawl.crawl(FOLDER))
        self.assertEqual(crawlqueue.pending(FOLDER), [("https://old.example.com", f"refresh: {stale}")])


class Verify(unittest.TestCase):
    def setUp(self):
        fresh()
        schema.write(FOLDER, RECORD)
        self.slug = "the-mill-house-milltown-ny"

    def kept(self):
        return (FOLDER / "properties" / f"{self.slug}.md").exists()

    def test_a_good_house_passes_every_filter(self):
        outside(self)
        self.assertIn("1 verified, 0 dropped, 1 houses pass every filter", verify.verify(FOLDER))
        keys, _ = lib.read(FOLDER / "properties" / f"{self.slug}.md")
        self.assertEqual(schema.check(FOLDER / "properties" / f"{self.slug}.md"), [])
        self.assertEqual((keys["trust_score"], keys["airbnb_checked"]), (98, lib.today()))
        self.assertTrue(60 < keys["drive_minutes"] <= 180)
        self.assertFalse((FOLDER / "candidates" / f"{self.slug}.md").exists())

    def test_the_place_the_verifier_found_is_kept_on_the_record(self):
        outside(self)
        verify.verify(FOLDER)
        keys = lib.read(FOLDER / "properties" / f"{self.slug}.md")[0]
        self.assertEqual((keys["lat"], keys["lng"]), (LISTING["lat"], LISTING["lng"]))

    def test_a_house_on_airbnb_is_kept_and_says_so(self):
        outside(self, search=[{"url": "https://www.airbnb.com/rooms/123", "title": "The Mill House - Houses for Rent in Milltown", "description": "Entire home"}])
        self.assertIn("1 verified, 0 dropped", verify.verify(FOLDER))
        self.assertIs(lib.read(FOLDER / "properties" / f"{self.slug}.md")[0]["also_on_airbnb"], True)

    def test_another_house_on_airbnb_does_not_drop_this_one(self):
        outside(self, search=[{"url": "https://www.airbnb.com/rooms/9", "title": "Creekside Cabin in Milltown", "description": "A house near the old mill"},
                              {"url": "https://blog.example.com/mill-house", "title": "The Mill House, Milltown", "description": "not on airbnb"}])
        verify.verify(FOLDER)
        self.assertTrue(self.kept())
        self.assertNotIn("also_on_airbnb", lib.read(FOLDER / "properties" / f"{self.slug}.md")[0])

    def test_a_house_on_the_site_of_a_manager_is_scored_on_the_listing_of_the_manager(self):
        outside(self)
        office = {**LISTING, "lat": 40.68, "lng": -73.94}  # the manager's office is at the home base, and the house is not
        sources.places = lambda query, lodging=False: [office] if query.startswith("The Hale family") else [{**LISTING, "website": ""}]
        self.assertIn("1 verified", verify.verify(FOLDER))
        keys = lib.read(FOLDER / "properties" / f"{self.slug}.md")[0]
        self.assertEqual(keys["trust_score"], 98)
        self.assertGreater(keys["drive_minutes"], 60)  # the drive is to the town of the house

    def test_a_drive_a_few_minutes_over_still_passes(self):
        region = lib.region(FOLDER)
        self.assertFalse(lib.too_far(190, region))
        self.assertTrue(lib.too_far(196, region))

    def test_a_house_under_the_trust_threshold_is_dropped(self):
        outside(self, places=[{**LISTING, "website": ""}], registered=date.today() - timedelta(days=200))
        self.assertIn("1 dropped", verify.verify(FOLDER))
        self.assertFalse(self.kept())
        self.assertIn("trust", crawlqueue.load(FOLDER)["https://millhouse.example.org"][1])

    def test_a_house_too_far_away_is_dropped(self):
        outside(self, places=[{**LISTING, "lat": 44.9, "lng": -74.9}])
        verify.verify(FOLDER)
        self.assertFalse(self.kept())

    def test_a_lookup_that_fails_leaves_the_candidate_for_the_next_run(self):
        outside(self)
        sources.search = lambda *a, **k: (_ for _ in ()).throw(OSError("no network"))
        self.assertIn("1 to try again", verify.verify(FOLDER))
        self.assertTrue((FOLDER / "candidates" / f"{self.slug}.md").exists())

    def test_a_verified_house_that_turns_up_on_airbnb_later_says_so(self):
        outside(self)
        verify.verify(FOLDER)
        path = FOLDER / "properties" / f"{self.slug}.md"
        keys, body = lib.read(path)
        schema.save(path, {**keys, "airbnb_checked": (date.today() - timedelta(days=31)).isoformat()}, body)
        sources.search = lambda *a, **k: [{"url": "https://airbnb.com/rooms/1", "title": "The Mill House", "description": ""}]
        verify.verify(FOLDER)
        self.assertIs(lib.read(path)[0]["also_on_airbnb"], True)

    def test_trust_is_age_maps_and_reviews(self):
        day = date(2026, 1, 1)
        self.assertEqual(verify.trust(None, None, day)[0], 0)
        self.assertEqual(verify.trust(date(2021, 1, 1), None, day)[0], 20)
        self.assertEqual(verify.trust(date(2000, 1, 1), {**LISTING, "reviews": 0}, day)[0], 70)
        self.assertEqual(verify.trust(date(2000, 1, 1), LISTING, day)[0], 98)


@unittest.skipUnless(shutil.which("mote"), "mote is not installed")
class Dates(unittest.TestCase):
    """Each way of reading a calendar, against what such a site returns."""
    REGION = {"nights": 2, "adults": 2, "children": 0}
    KEYS = {"source": "https://millhouse.example.org/property/mill-house/", "booking_url": "https://millhouse.example.org/property/mill-house/"}

    def site(self, pages):
        asked = []

        def request(url, data=None, headers=None, timeout=30, limit=2_000_000):
            asked.append(url)
            for part, body in pages.items():
                if part in url:
                    return 200, {}, (body if isinstance(body, str) else json.dumps(body)).encode()
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)
        old = lib.request
        lib.request = request
        self.addCleanup(lambda: setattr(lib, "request", old))
        return asked

    def read(self):
        return dates.read(self.KEYS, date(2026, 12, 11), self.REGION)

    def test_a_quote_document(self):
        asked = self.site({".quote.md": "Stay: 2026-12-11 to 2026-12-13\nAvailability: available\n- Nightly rates (2 nights): $1,366\n- Cleaning fee: $0\n"})
        self.assertEqual((self.read()["dates"], self.read()["nights_total"]), ("open", 1366.0))
        self.assertIn("mill-house.quote.md?stay=2026-12-11_2026-12-13&party=2-0-0", asked[0])
        self.site({".quote.md": "Availability: not available (night not available (2026-12-11))\n"})
        self.assertEqual({k: v for k, v in self.read().items() if k != "read_at"}, {"dates": "taken"})

    def test_a_calendar_of_nights(self):
        night = lambda free, price=300, least=2: {"price": price, "min_stay": least, "available": free}
        self.site({"properties?slug=mill-house": [{"id": 7}], "properties/7/calendar": {"2026-12-11": night(1), "2026-12-12": night(1, 320), "2026-12-13": night(0)}})
        self.assertEqual((self.read()["dates"], self.read()["nights_total"]), ("open", 620.0))  # the day of leaving is not a night
        self.site({"properties?slug=mill-house": [{"id": 7}], "properties/7/calendar": {"2026-12-11": night(1), "2026-12-12": night(0)}})
        self.assertEqual(self.read()["dates"], "taken")
        self.site({"properties?slug=mill-house": [{"id": 7}], "properties/7/calendar": {"2026-12-11": night(1, least=3), "2026-12-12": night(1)}})
        self.assertEqual(self.read()["dates"], "taken")  # free, and not for two nights
        self.site({"properties?slug=mill-house": [{"id": 7}], "properties/7/calendar": {"2026-11-01": night(1)}})
        self.assertEqual(self.read(), {})  # a calendar that does not reach the weekend says nothing

    def test_a_booking_engine_that_fills_the_page(self):
        made = lambda valid: 'self.__next_f.push([1,"53:{\\"unitAvailabilityOption\\":{\\"validRateTypeAvailabilities\\":[' + valid + ']}} secure.thinkreservations.com"])'
        asked = self.site({"startDate=2026-12-11&endDate=2026-12-13": made('{\\"type\\":\\"VALID\\",\\"price\\":690,\\"fees\\":0,\\"taxes\\":55.2,\\"total\\":745.2}')})
        self.assertEqual((self.read()["dates"], self.read()["nights_total"]), ("open", 690.0))
        self.assertTrue(asked[-1].endswith("numberOfAdults=2&numberOfChildren=0"))
        self.site({"startDate=": made("")})
        self.assertEqual(self.read()["dates"], "taken")

    def test_a_beds24_booking_page_linked_from_the_site(self):
        """A Beds24 page marks each day of the month, and the nights of the stay asked for."""
        def board(days, prices, money="$"):
            day = lambda cls, n: f'<td class="{cls}">{n}</td>'
            price = lambda amount: (f'<td class="bt br at_pricetd at_pricestay at_dateavailable">'
                                    f'<span class="bookingpagecurrency">{money}</span><span>{amount}</span><span>.00</span></td>')
            row = "".join(day(cls, n) for cls, n in days)
            return f"<html><body><table><tr>{row}</tr><tr>{''.join(price(p) for p in prices)}</tr></table></body></html>"
        free = [("dayfri dateavail datestay datecheckin", 8), ("daysat dateavail datestay", 9)]
        taken = [("dayfri dateavail datestay datecheckin", 8), ("daysat datenotavail datestay", 9)]
        link = '<a href="https://beds24.com/booking.php?propid=4103&amp;roomid=1">Book</a>'
        asked = self.site({"mill-house": f"<html>{link}</html>",
                           "booking.php?propid=4103&checkin=2026-12-11&checkout=2026-12-13&guest=2": board(free, ["1,400", "1,400"])})
        found = self.read()
        self.assertEqual((found["dates"], found["nights_total"]), ("open", 2800.0))
        self.assertTrue(asked[-1].startswith("https://beds24.com/booking.php?"))
        # A page that prices in another money says open or taken, and states no dollar amount.
        self.site({"mill-house": f"<html>{link}</html>",
                   "booking.php?propid=4103&checkin=2026-12-11&checkout=2026-12-13&guest=2": board(free, ["1,400", "1,400"], money="\u20ac")})
        self.assertEqual(self.read().get("dates"), "open")
        self.assertNotIn("nights_total", self.read())
        self.site({"mill-house": f"<html>{link}</html>",
                   "booking.php?propid=4103&checkin=2026-12-11&checkout=2026-12-13&guest=2": board(taken, ["1,400", ""])})
        self.assertEqual(self.read()["dates"], "taken")
        self.site({"mill-house": "<html>Call us to reserve.</html>"})
        self.assertEqual(self.read(), {})  # a site that names no Beds24 page says nothing

    def test_a_site_that_no_way_knows_is_not_read(self):
        self.site({"startDate=": "<html>Call us to reserve.</html>"})
        self.assertEqual(self.read(), {})
        self.assertEqual(dates.line({}), "dates not read")


@unittest.skipUnless(shutil.which("mote"), "mote is not installed")
class Picks(unittest.TestCase):
    def setUp(self):
        fresh()
        self.a, self.b = verified("The Mill House"), verified("Orchard Cottage", booking_url="https://orchard.example.com/book")
        self.sent, self.calendars = [], {}
        read = dates.read
        dates.read = lambda keys, friday, region: self.calendars.get(keys["name"], {})  # no calendar is read from the network
        self.addCleanup(lambda: setattr(dates, "read", read))
        old = picks.lib.post_json
        picks.lib.post_json = lambda url, body, headers=None: self.sent.append((url, body)) or {"data": {"status": "ok"}}
        self.addCleanup(lambda: setattr(picks.lib, "post_json", old))

    def client(self, patch):
        session.SESSIONS.mkdir(parents=True, exist_ok=True)
        path = session.path("robin").with_suffix(".state.json")
        now = json.loads(path.read_text()) if path.exists() else {}
        path.write_text(json.dumps({**now, "client": {**now.get("client", {}), **patch}, "at": now.get("at", 0) + 1}))

    def test_only_houses_inside_the_settings_can_be_picked(self):
        verified("Too Dear", price_from=301)
        verified("Too Small", sleeps=2)
        verified("Not Trusted", trust_score=59)
        self.assertEqual(sorted(slug for slug, *_ in picks.houses()), sorted([self.a, self.b]))
        self.assertEqual(picks.choose([("too-dear-milltown-ny", "cheap")], date(2026, 12, 11)), 1)
        self.assertEqual(picks.months(), [])

    def test_a_house_is_never_picked_for_a_weekend_outside_its_season(self):
        summer = verified("Summer Cabin", open="04-15 to 10-15")
        self.assertNotIn(summer, [slug for slug, *_ in picks.houses(friday=date(2026, 12, 11))])
        self.assertIn(summer, [slug for slug, *_ in picks.houses(friday=date(2026, 6, 12))])
        self.assertNotIn(summer, [slug for slug, *_ in picks.houses(friday=date(2026, 10, 14))])  # the last night is past the season
        self.assertIn(verified("Winter Lodge", open="11-01 to 03-31"), [slug for slug, *_ in picks.houses(friday=date(2026, 12, 11))])
        self.assertEqual(picks.choose([(summer, "Let by one family since 1979.")], date(2026, 12, 11)), 1)
        self.assertTrue(schema.problems({**lib.read(FOLDER / "properties" / f"{summer}.md")[0], "open": "summer"}, "", True)[0].startswith("`open`"))

    def test_a_house_that_is_taken_that_weekend_is_not_offered_and_one_that_is_open_says_so(self):
        self.calendars = {"The Mill House": {"dates": "taken", "read_at": "https://millhouse.example.org/calendar"},
                          "Orchard Cottage": {"dates": "open", "nights_total": 480.0, "read_at": "https://orchard.example.com/calendar"}}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            picks.candidates()
        self.assertNotIn(self.a, out.getvalue())
        self.assertIn("dates open, $480 for the nights before fees and taxes", out.getvalue())
        self.assertEqual(picks.choose([(self.a, "Let by one family since 1979.")], date(2026, 12, 11)), 1)
        self.assertEqual(picks.choose([(self.b, "Let by one family since 1979.")], date(2026, 12, 11)), 0)
        shown = session.state("robin")["display"]["picks"][self.b]
        self.assertEqual((shown["dates"], shown["nights_total"]), ("open", 480.0))

    def test_a_house_with_no_stated_price_can_be_picked_and_says_so(self):
        quiet = verified("No Price House", price_from="unknown")
        self.assertIn(quiet, [slug for slug, *_ in picks.houses()])
        self.assertEqual(picks.choose([(quiet, "Let by one family since 1979.")], date(2026, 12, 11)), 0)
        self.assertNotIn("price_from", session.state("robin")["display"]["picks"][quiet])  # absent, and the app says "no price stated"

    def test_the_map_position_of_a_pick_reaches_the_app_with_the_home_it_starts_from(self):
        at_map = verified("Map House", lat=41.9, lng=-74.2)
        self.assertEqual(picks.choose([(at_map, "Let by one family since 1979.")], date(2026, 12, 11)), 0)
        display = session.state("robin")["display"]
        self.assertEqual((display["picks"][at_map]["lat"], display["picks"][at_map]["lng"]), (41.9, -74.2))
        self.assertEqual(display["home"], {"lat": 40.68, "lng": -73.94})
        self.assertEqual(picks.choose([(self.a, "Let by one family since 1979.")], date(2026, 12, 11)), 0)  # no place, no key
        self.assertNotIn("lat", session.state("robin")["display"]["picks"][self.a])

    def test_a_reason_that_is_a_cliche_is_refused(self):
        self.assertEqual(picks.choose([(self.a, "A hidden gem nestled in the hills.")], date(2026, 12, 11)), 1)
        self.assertEqual(picks.months(), [])

    def test_no_more_than_three_and_each_with_a_reason(self):
        slugs = [self.a, self.b, verified("Third"), verified("Fourth")]
        self.assertEqual(picks.choose([(s, "why") for s in slugs], date(2026, 12, 11)), 1)
        self.assertEqual(picks.choose([(self.a, " ")], date(2026, 12, 11)), 1)

    def test_picks_reach_the_display_the_month_file_and_the_phone(self):
        self.client({"push_token": "ExponentPushToken[test]"})
        self.assertEqual(picks.choose([(self.a, "Run by one family since 1979."), (self.b, "Plain, cheap and close.")], date(2026, 12, 11)), 0)
        keys, month = picks.load(picks.PICKS / "2026-12.md")
        self.assertEqual((keys["weekend"], list(month)), ("2026-12-11", [self.a, self.b]))
        now = session.state("robin")
        shown = now["display"]
        self.assertEqual((shown["month"], shown["weekend"], shown["nights"], sorted(shown["picks"])), ("2026-12", "2026-12-11", 2, sorted([self.a, self.b])))
        card = shown["picks"][self.a]
        self.assertEqual((card["name"], card["price_from"], card["booking_url"], card["why"], len(card["photos"])),
                         ("The Mill House", 240, "https://millhouse.example.org/book", "Run by one family since 1979.", 2))
        self.assertEqual(now["client"], {"push_token": "ExponentPushToken[test]"})  # the app's part is not touched
        (url, body), = self.sent
        self.assertEqual((url, body["to"], body["title"]), (picks.PUSH, "ExponentPushToken[test]", "2 picks for Dec 11 to 13"))

    def test_a_house_is_picked_once_and_what_was_not_wanted_leaves_the_display(self):
        picks.choose([(self.a, "one"), (self.b, "two")], date(2026, 12, 11))
        self.assertEqual(picks.choose([(self.a, "again")], date(2027, 1, 15)), 1)
        self.client({"responses": {self.a: {"response": "not_for_me", "at": 1}, self.b: {"response": "more_like_this", "at": 2}}})
        third = verified("Third")
        self.assertEqual(picks.choose([(third, "three")], date(2027, 1, 15)), 0)
        shown = session.state("robin")["display"]
        self.assertEqual((shown["month"], sorted(shown["picks"])), ("2027-01", sorted([self.b, third])))

    def test_no_push_without_a_token_and_none_when_nothing_is_picked(self):
        picks.choose([(self.a, "one")], date(2026, 12, 11))
        self.assertEqual(self.sent, [])
        self.assertEqual(picks.choose([], date(2027, 1, 15)), 0)
        self.assertEqual(self.sent, [])

    def test_the_weekend_is_a_friday_two_weeks_out_or_more(self):
        for start in (date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1)):
            friday = picks.weekend(start)
            self.assertEqual(friday.weekday(), 4)
            self.assertTrue(14 <= (friday - start).days < 21)
        self.assertEqual(picks.span(date(2027, 1, 29), 3), "Jan 29 to Feb 1")

    def test_a_weekend_the_person_is_away_is_passed_over(self):
        self.assertEqual(picks.weekend(date(2026, 12, 4)), date(2026, 12, 18))
        self.assertEqual(picks.weekend(date(2026, 12, 4), {"2026-12-18", "2026-12-25"}), date(2027, 1, 1))
        self.client({"away": ["2026-12-18"]})
        self.assertEqual(picks.away(), {"2026-12-18"})

    def test_a_trip_or_a_full_day_makes_a_weekend_away_and_a_chore_does_not(self):
        day = lambda a, b, **more: {"start": {"date": a}, "end": {"date": b}, **more}
        hour = lambda a, b, **more: {"start": {"dateTime": a + "-05:00"}, "end": {"dateTime": b + "-05:00"}, **more}
        found = [day("2026-12-18", "2026-12-27"),  # a trip
                 hour("2026-12-11T09:30:00", "2026-12-11T15:30:00"), hour("2026-12-12T07:50:00", "2026-12-12T08:00:00"),  # work, and a chore
                 day("2027-01-02", "2027-01-03"),  # one whole day is a birthday or a holiday, not a trip
                 hour("2027-01-09T10:00:00", "2027-01-09T16:00:00"),  # a Saturday that is full
                 hour("2027-01-16T10:00:00", "2027-01-16T16:00:00", transparency="transparent"),
                 hour("2027-01-23T10:00:00", "2027-01-23T16:00:00", attendees=[{"self": True, "responseStatus": "declined"}]),
                 day("2027-01-28", "2027-01-30"), day("2027-02-07", "2027-02-10")]  # home on Friday, and leaving on Sunday
        self.assertEqual(gcal.away(found, date(2026, 12, 4)), ["2026-12-18", "2026-12-25", "2027-01-08"])

    def test_responses_and_verdicts_move_from_the_state_into_the_files(self):
        picks.choose([(self.a, "Run by one family since 1979."), (self.b, "Plain.")], date(2026, 12, 11))
        run = lambda *args: subprocess.run([sys.executable, str(ROOT / "home/skills/localhost/feedback.py"), *args], capture_output=True, text=True).stdout
        self.assertEqual(run("sync"), "")  # nothing happened: no output, so no model is called
        self.client({"responses": {self.a: {"response": "booked", "at": 1}, self.b: {"response": "not_for_me", "at": 2}}})
        said = run("sync")
        self.assertIn("The Mill House in Milltown, NY", said)
        self.assertIn("not for me", said)
        self.assertEqual(run("sync"), "")
        self.assertEqual({s: p["response"] for s, p in picks.load(picks.PICKS / "2026-12.md")[1].items()}, {self.a: "booked", self.b: "not_for_me"})
        stay = feedback.STAYS / f"2026-12-11-{self.a}.md"
        self.assertEqual(lib.read(stay)[0]["booking_url"], "https://millhouse.example.org/book")
        self.client({"verdicts": {self.a: {"text": "Best  weekend of the year.", "at": 3}}})
        self.assertIn("Best weekend of the year.", run("sync"))
        self.assertEqual(lib.read(stay)[0]["verdict"], "Best weekend of the year.")
        self.assertEqual(run("sync"), "")
        self.assertIn("joined the golden set", run("golden", self.a))
        self.assertEqual(golden.check(FOLDER), 0)
        (FOLDER / "properties" / f"{self.a}.md").unlink()
        self.assertEqual(golden.check(FOLDER), 1)


class OtherAgents(unittest.TestCase):
    """bin/mcp: what another agent can read and ask for. It never books."""

    def setUp(self):
        fresh()
        self.a, self.b = verified("The Mill House"), verified("Orchard Cottage", booking_url="https://orchard.example.com/book", price_from="unknown", sleeps=8)
        verified("Not Trusted", trust_score=10)
        picks.store(picks.PICKS / "2026-12.md", {"month": "2026-12", "weekend": "2026-12-11", "sent": "2026-12-01"},
                    {self.a: {"name": "The Mill House", "town": "Milltown, NY", "region": REGION, "why": "Run by one family since 1979.", "response": "booked"}})
        self.day = date.today() + timedelta(days=20)

    def call(self, *messages):
        lines = "".join(json.dumps({"jsonrpc": "2.0", "id": i, **m}) + "\n" for i, m in enumerate(messages, 1))
        done = subprocess.run([sys.executable, str(ROOT / "bin" / "mcp")], input=lines, capture_output=True, text=True)
        return [json.loads(line) for line in done.stdout.splitlines()]

    def tool(self, name, **arguments):
        result = self.call({"method": "tools/call", "params": {"name": name, "arguments": arguments}})[0]["result"]
        return json.loads(result["content"][0]["text"]), result["isError"]

    def test_it_speaks_the_protocol(self):
        hello, tools, _ = self.call({"method": "initialize", "params": {}}, {"method": "tools/list"}, {"method": "ping"})
        self.assertEqual(hello["result"]["serverInfo"]["name"], "localhost")
        self.assertEqual([t["name"] for t in tools["result"]["tools"]], ["monthly_picks", "search_stays", "request_booking", "pending_requests"])
        done = subprocess.run([sys.executable, str(ROOT / "bin" / "mcp")], capture_output=True, text=True,
                              input='{"jsonrpc": "2.0", "method": "notifications/initialized"}\nnot json\n{"jsonrpc": "2.0", "id": 9, "method": "nope"}\n')
        codes = [json.loads(line)["error"]["code"] for line in done.stdout.splitlines()]
        self.assertEqual(codes, [-32700, -32601])  # a notification gets no answer at all

    def test_the_picks_of_a_month(self):
        said, failed = self.tool("monthly_picks")
        self.assertFalse(failed)
        (pick,) = said["picks"]
        self.assertEqual((said["month"], pick["house"], pick["why"], pick["response"], pick["price"], pick["booking_url"]),
                         ("2026-12", self.a, "Run by one family since 1979.", "booked", "from $240, check dates on site", "https://millhouse.example.org/book"))
        self.assertTrue(self.tool("monthly_picks", month="2031-01")[1])

    def test_search_shows_only_houses_that_can_be_shown(self):
        said, _ = self.tool("search_stays")
        self.assertEqual([s["house"] for s in said["stays"]], [self.a, self.b])  # cheapest first, no stated price last, the untrusted one never
        self.assertEqual(said["stays"][1]["price"], "no price stated, check price and dates on site")
        self.assertEqual([s["house"] for s in self.tool("search_stays", sleeps=6)[0]["stays"]], [self.b])
        self.assertEqual(self.tool("search_stays", town="nowhere")[0]["count"], 0)
        self.assertEqual(self.tool("search_stays", words="stone creek", max_price=250)[0]["count"], 2)

    def test_a_request_is_recorded_and_books_nothing(self):
        first, last = self.day.isoformat(), (self.day + timedelta(days=2)).isoformat()
        said, failed = self.tool("request_booking", house=self.a, check_in=first, check_out=last, note="Late  arrival, around 9pm.")
        self.assertFalse(failed, said)
        self.assertEqual((said["request"]["status"], said["request"]["party"], said["request"]["booking_url"]), ("recorded", 3, "https://millhouse.example.org/book"))
        self.assertIn("Nothing is booked", said["next"])
        self.assertIn("no push sent", said["request"]["notified"])
        keys, body = lib.read(bookings.REQUESTS / f"{first}-{self.a}.md")
        self.assertEqual((keys["house"], keys["check_out"], body.strip()), (self.a, last, "Late arrival, around 9pm."))
        self.tool("request_booking", house=self.a, check_in=first, check_out=last)  # the same request again is the same file
        pending, _ = self.tool("pending_requests")
        self.assertEqual((pending["count"], pending["requests"][0]["name"]), (1, "The Mill House"))
        self.assertEqual(self.tool("pending_requests", status="sent")[0]["count"], 0)

    def test_a_request_that_cannot_be_passed_on_is_refused_and_writes_nothing(self):
        first, last = self.day.isoformat(), (self.day + timedelta(days=2)).isoformat()
        for arguments, why in (({"house": "not-trusted-milltown-ny", "check_in": first, "check_out": last}, "not a house that can be shown"),
                               ({"house": self.a, "check_in": last, "check_out": first}, "after check_in"),
                               ({"house": self.a, "check_in": "2020-01-03", "check_out": "2020-01-05"}, "in the past"),
                               ({"house": self.a, "check_in": first, "check_out": (self.day + timedelta(days=1)).isoformat()}, "2 nights or more"),
                               ({"house": self.a, "check_in": first, "check_out": last, "party": 9}, "sleeps 5"),
                               ({"house": self.a, "check_in": "next friday", "check_out": last}, "must be a date")):
            said, failed = self.tool("request_booking", **arguments)
            self.assertTrue(failed, arguments)
            self.assertIn(why, said["error"])
        self.assertEqual(list(bookings.REQUESTS.glob("*.md")) if bookings.REQUESTS.exists() else [], [])


class Runner(unittest.TestCase):
    def test_no_run_without_a_cost_cap(self):
        env = {k: v for k, v in os.environ.items() if k != "LOCALHOST_COST_CAP"}
        done = subprocess.run([sys.executable, str(ROOT / "bin" / "tick")], capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 2)
        self.assertIn("no run without a cost cap", done.stderr)

    def test_the_cost_of_a_run_is_counted_from_what_mote_writes(self):
        import importlib.machinery
        import importlib.util
        import time
        loader = importlib.machinery.SourceFileLoader("tick", str(ROOT / "bin" / "tick"))
        tick = importlib.util.module_from_spec(importlib.util.spec_from_loader("tick", loader))
        loader.exec_module(tick)
        fresh()
        tick.HOME = HOME
        (HOME / "sessions").mkdir()
        new, old = time.strftime("%Y%m%d-%H%M%S"), "20200101-000000"
        for name, model in ((f"{new}-aaaa", "claude-haiku-5-5"), (f"{new}-bbbb", "claude-opus-5-5"), (f"{old}-cccc", "claude-opus-5-5")):
            (HOME / "sessions" / f"{name}.jsonl").write_text(json.dumps({"system": "", "model": model}) + "\n")
            (HOME / "sessions" / f"{name}.usage").write_text(json.dumps({"in": 1_000_000, "read": 0, "write": 0, "out": 100_000, "secs": 1}) + "\n")
        dollars, tokens = tick.spent(time.time() - 5)
        self.assertAlmostEqual(dollars, (0.1 + 0.05) + (4 + 2))
        self.assertEqual(tokens, 2_200_000)


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class Authenticator:
    """A passkey as a phone keeps one, for the tests: a P-256 key, and the bytes WebAuthn has it sign."""

    def __init__(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        self.key, self.id, self.count = ec.generate_private_key(ec.SECP256R1()), os.urandom(16), 0

    def data(self, rp, flags, attested=b""):
        return hashlib.sha256(rp.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count) + attested

    def create(self, options, origin):
        import cbor2
        numbers = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32, "big"), -3: numbers.y.to_bytes(32, "big")})
        attested = bytes(16) + struct.pack(">H", len(self.id)) + self.id + cose
        client = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": origin}).encode()
        made = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": self.data(options["rp"]["id"], 0x45, attested)})
        self.handle = options["user"]["id"]
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "clientExtensionResults": {},
                "response": {"clientDataJSON": b64(client), "attestationObject": b64(made), "transports": ["internal"]}}

    def get(self, options, origin, tamper=False):
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        self.count += 1
        client = json.dumps({"type": "webauthn.get", "challenge": options["challenge"], "origin": origin}).encode()
        data = self.data(options["rpId"], 0x05)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "clientExtensionResults": {},
                "response": {"clientDataJSON": b64(client), "authenticatorData": b64(data if not tamper else data[:-1] + b"\x09"),
                             "signature": b64(signature), "userHandle": self.handle}}


class Front(unittest.TestCase):
    """bin/front with a fake `mote serve` behind it: accounts, their sessions and passkeys, and the state of each."""

    def setUp(self):
        self.seen, self.states = [], {}
        test = self

        class Mote(BaseHTTPRequestHandler):
            def do_GET(self):
                ask = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                test.seen.append((self.command, ask, self.headers.get("Authorization"), body))
                if self.command == "PATCH":
                    patch, kept = json.loads(body)["client"], test.states.setdefault(ask["user"], {"at": 1})
                    kept.pop("client", None) if patch is None else kept.setdefault("client", {}).update(patch)
                    kept["at"] += 1
                found = test.states.get(ask["user"])
                self.send_response(200 if found else 404)
                self.end_headers()
                self.wfile.write(json.dumps({**found, "tool_calls": {"1": {"title": "cat secrets"}}, "plan": "p"} if found else {}).encode())
            do_PATCH = do_POST = do_GET

            def log_message(self, *a):
                pass
        mote = ThreadingHTTPServer(("127.0.0.1", 0), Mote)
        threading.Thread(target=mote.serve_forever, daemon=True).start()
        self.addCleanup(mote.server_close)
        self.addCleanup(mote.shutdown)
        class Google(BaseHTTPRequestHandler):
            def do_GET(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                test.google.append((self.command, self.path.split("?")[0], body or self.headers.get("Authorization")))
                answer = ({"items": [{"start": {"date": test.trip.isoformat()}, "end": {"date": (test.trip + timedelta(days=5)).isoformat()}}]}
                          if self.path.startswith("/events") else {"refresh_token": "kept-by-the-front", "access_token": "for-an-hour"})
                self.send_response(400 if "code=wrong" in body else 200)
                self.end_headers()
                self.wfile.write(json.dumps(answer).encode())
            do_POST = do_GET

            def log_message(self, *a):
                pass
        today = date.today()
        self.google, self.trip = [], today + timedelta(days=(4 - today.weekday()) % 7 + 14)  # a Friday
        google = ThreadingHTTPServer(("127.0.0.1", 0), Google)
        threading.Thread(target=google.serve_forever, daemon=True).start()
        self.addCleanup(google.server_close)
        self.addCleanup(google.shutdown)
        dist, store = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (dist / "index.html").write_text("<html>the app</html>")
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.site = f"http://localhost:{self.port}"
        self.env = {**{k: v for k, v in os.environ.items() if "proxy" not in k.lower()}, "MOTE_KEY": "m" * 16, "SITE": self.site,
                    "MOTE_URL": f"http://127.0.0.1:{mote.server_port}", "APP_DIST": str(dist), "ACCOUNTS": str(store / "accounts.sqlite3"),
                    "GOOGLE_CLIENT_ID": "client", "GOOGLE_CLIENT_SECRET": "secret", **{f"GOOGLE_{name.upper()}_URL": f"http://127.0.0.1:{google.server_port}/{name}"
                                                                                       for name in ("token", "events", "revoke")}}
        front = subprocess.Popen([sys.executable, str(ROOT / "bin" / "front"), str(self.port)], env=self.env, stdout=subprocess.PIPE, text=True)
        for done in (front.stdout.close, front.wait, front.kill):
            self.addCleanup(done)
        front.stdout.readline()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ask(self, method, path, body=None, token=None, cookie=None, kind="application/json", origin=None):
        """(status, the JSON of the answer, the cookie it sets)."""
        headers = {**({"Authorization": f"Bearer {token}"} if token else {}), **({"Cookie": cookie} if cookie else {}),
                   **({"Origin": origin} if origin else {}), **({"Content-Type": kind} if body is not None else {})}
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, headers, method=method)
        try:
            with self.opener.open(request, timeout=10) as r:
                status, data, cookie = r.status, r.read(), r.headers.get("Set-Cookie")
        except urllib.error.HTTPError as e:
            status, data, cookie = e.code, e.read(), e.headers.get("Set-Cookie")
        try:
            return status, json.loads(data), cookie
        except ValueError:
            return status, data, cookie

    def accounts(self, *args, given=""):
        return subprocess.run([sys.executable, str(ROOT / "bin" / "accounts"), *args], env=self.env, input=given, capture_output=True, text=True)

    def invite(self, *user):
        """The token of a new invite, from the link that bin/accounts prints."""
        made = self.accounts("invite", *user)
        self.assertRegex(made.stdout, rf"^{self.site}/join\?invite=[\w-]{{32}}\n$")
        return made.stdout.strip().split("=")[1]

    def test_an_account_reads_and_writes_only_its_own_state(self):
        self.assertEqual(self.ask("GET", "/v1/state")[0], 401)
        self.assertEqual(self.ask("GET", "/v1/state", token="wrong")[0], 401)
        self.assertEqual(self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "short", "app": True})[0], 400)
        self.assertEqual(self.ask("POST", "/v1/account", {"email": "robin", "password": "long enough", "app": True})[0], 400)
        status, robin, cookie = self.ask("POST", "/v1/account", {"email": " Robin@Example.com", "password": "long enough", "app": True, "invite": self.invite()})
        self.assertEqual((status, robin["email"], robin["passkeys"], cookie), (201, "robin@example.com", [], None))  # the phone gets a token
        self.assertEqual(self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "another one", "app": True, "invite": self.invite()})[0], 409)
        token = robin["token"]
        self.assertEqual(self.ask("GET", "/v1/state?user=first-guest&session=x", token=token)[0], 404)  # nothing written yet
        user = self.seen[-1][1]["user"]
        self.assertTrue(user.startswith("a-") and self.seen[-1][1] == {"user": user} and self.seen[-1][2] == "Bearer " + "m" * 16)
        status, state, _ = self.ask("PATCH", "/v1/state?user=first-guest", {"client": {"push_token": "ExponentPushToken[x]"}}, token=token)
        self.assertEqual((status, state), (200, {"at": 2, "client": {"push_token": "ExponentPushToken[x]"}}))  # not what the agent did
        self.assertEqual(self.seen[-1][:2], ("PATCH", {"user": user}))
        self.assertEqual(self.ask("PATCH", "/v1/state", b"x", token=token, kind="text/plain")[0], 415)

        status, sam, cookie = self.ask("POST", "/v1/account", {"email": "sam@example.com", "password": "long enough", "invite": self.invite()})
        self.assertEqual((status, "token" in sam), (201, False))  # a browser gets a cookie that its pages cannot read
        self.assertRegex(cookie, r"^__Host-session=[\w-]{40,}; Path=/; Max-Age=\d+; HttpOnly; Secure; SameSite=Lax$")
        jar = cookie.split(";")[0]
        self.assertEqual(self.ask("GET", "/v1/state", cookie=jar)[0], 404)  # Sam has no state, and sees none of Robin's
        self.assertNotEqual(self.seen[-1][1]["user"], user)
        self.assertEqual(self.ask("GET", "/v1/account", cookie=jar)[1], {"email": "sam@example.com", "passkeys": [], "tokens": [], "calendar": None})
        _, sam, _ = self.ask("POST", "/v1/session", {"email": "sam@example.com", "password": "long enough", "app": True})
        self.assertEqual(self.ask("PATCH", "/v1/state", {"client": {}}, cookie=jar, origin="https://elsewhere.example")[0], 403)
        self.assertEqual(self.ask("PATCH", "/v1/state", {"client": {}}, cookie=jar, origin=self.site)[0], 200)
        self.assertEqual(self.ask("POST", "/v1/session", {"email": "sam@example.com", "password": "long enough"}, origin="null")[0], 403)
        self.assertEqual(self.ask("DELETE", "/v1/session", cookie=jar)[2].split(";")[:3], ["__Host-session=", " Path=/", " Max-Age=0"])
        self.assertEqual(self.ask("GET", "/v1/account", cookie=jar)[0], 401)  # signed out is over on the server too

        self.assertEqual(self.ask("GET", "/v1/state?at=x", token=token)[0], 400)
        self.assertEqual(self.ask("GET", "/v1/state?at=2&wait=nan", token=token)[0], 400)
        self.assertEqual(self.ask("GET", "/v1/state?at=2&wait=999&user=x", token=token)[0], 200)
        self.assertEqual(self.seen[-1][1], {"user": user, "at": "2.0", "wait": "60.0"})
        for method, path in (("POST", "/v1/chat/completions"), ("GET", "/v1/chat/completions"), ("GET", "/v1/elsewhere")):
            self.assertEqual(self.ask(method, path, {} if method == "POST" else None, token=token)[0], 404)
        self.assertEqual(self.ask("GET", "/property/some-house")[:2], (200, b"<html>the app</html>"))  # a route of the app is the app
        self.assertNotIn(b"python", self.ask("GET", "/../bin/front")[1])  # nothing outside the web build is served
        self.assertNotIn("POST", [seen[0] for seen in self.seen])

        for _ in range(5):  # five wrong passwords, and the right one waits too
            self.assertEqual(self.ask("POST", "/v1/session", {"email": "sam@example.com", "password": "wrong one"})[1], {"error": "Wrong email or password."})
        self.assertEqual(self.ask("POST", "/v1/session", {"email": "sam@example.com", "password": "long enough"})[0], 429)
        self.assertEqual(self.ask("POST", "/v1/session", {"email": "nobody@example.com", "password": "long enough"})[1], {"error": "Wrong email or password."})
        self.assertEqual(self.ask("POST", "/v1/session", {"email": "robin@example.com", "password": "long enough", "app": True})[0], 200)

        self.assertEqual(self.accounts("link", "sam@example.com", "first-guest").returncode, 0)  # Sam gets the user that a region names
        self.assertRegex(self.accounts("list").stdout, r"^robin@example\.com  a-[0-9a-f]{12}  0 passkeys  \d{4}-\d\d-\d\d\nsam@example\.com  first-guest  ")
        self.states["first-guest"] = {"at": 5, "display": {"month": "2027-01"}}
        self.assertEqual(self.ask("GET", "/v1/state", token=sam["token"])[1], {"at": 5, "display": {"month": "2027-01"}})
        self.assertEqual(self.ask("DELETE", "/v1/account", token=sam["token"])[0], 200)
        self.assertEqual(self.states["first-guest"], {"at": 5, "display": {"month": "2027-01"}})  # the state of a region stays the region's
        self.assertEqual(self.accounts("password", "robin@example.com", given="a new password\n").returncode, 0)
        self.assertEqual(self.ask("GET", "/v1/state", token=token)[0], 401)  # a new password signs out every session
        _, robin, _ = self.ask("POST", "/v1/session", {"email": "robin@example.com", "password": "a new password", "app": True})
        self.assertEqual(self.ask("DELETE", "/v1/account", token=robin["token"])[0], 200)  # Robin's own state goes with the account
        self.assertEqual((self.seen[-1][0], self.seen[-1][1], self.seen[-1][3]), ("PATCH", {"user": user}, b'{"client": null}'))
        self.assertNotIn("client", self.states[user])
        self.assertEqual(self.ask("POST", "/v1/session", {"email": "robin@example.com", "password": "a new password"})[0], 401)
        self.assertEqual(self.accounts("list").stdout, "")

    def test_an_address_a_person_adds_in_the_app_goes_to_their_own_crawl(self):
        self.assertEqual(self.ask("POST", "/v1/places", {"url": "https://millhouse.example.org"})[0], 401)
        _, robin, _ = self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "long enough", "app": True, "invite": self.invite()})
        token = robin["token"]
        self.assertEqual(self.ask("POST", "/v1/places", {"url": "https://millhouse.example.org"}, token=token)[0], 400)  # no region yet
        fresh()  # this front writes the test home, where one region names one user: the account is linked to it
        self.assertEqual(self.accounts("link", "robin@example.com", "robin").returncode, 0)
        status, said, _ = self.ask("POST", "/v1/places", {"url": "https://www.millhouse.example.org/#top"}, token=token)
        self.assertEqual((status, said), (202, {"status": "added", "url": "https://millhouse.example.org"}))
        self.assertEqual(self.ask("POST", "/v1/places", {"url": "https://millhouse.example.org"}, token=token)[0], 200)  # waiting already
        self.assertEqual(self.ask("POST", "/v1/places", {"url": "https://www.airbnb.com/rooms/1"}, token=token)[1]["error"],
                         "That address is on airbnb.com, which is a platform or a directory. Send the house's own site.")
        self.assertEqual([(keys["user"], keys["url"]) for _, keys in propose.waiting()], [("robin", "https://millhouse.example.org")])  # the account's own user
        self.assertEqual(propose.take(), 1)
        self.assertEqual(crawlqueue.pending(FOLDER), [("https://millhouse.example.org", "from the app")])

    def rpc(self, token, message, version=None, origin=None, method="POST"):
        """(status, the JSON of the answer or None, its headers) of one JSON-RPC message to /mcp."""
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   **({"Authorization": f"Bearer {token}"} if token else {}), **({"MCP-Protocol-Version": version} if version else {}),
                   **({"Origin": origin} if origin else {})}
        data = None if method == "GET" else json.dumps({"jsonrpc": "2.0", **message}).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/mcp", data, headers, method=method)
        try:
            with self.opener.open(request, timeout=10) as r:
                status, data, got = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, data, got = e.code, e.read(), e.headers
        return status, json.loads(data) if data else None, got

    def tool(self, token, name, **arguments):
        status, said, _ = self.rpc(token, {"id": 7, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, "2025-06-18")
        self.assertEqual(status, 200, said)
        return json.loads(said["result"]["content"][0]["text"]), said["result"]["isError"]

    def test_an_account_connects_its_own_calendar_and_its_weekends_away_reach_its_state(self):
        _, robin, _ = self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "long enough", "app": True, "invite": self.invite()})
        _, sam, cookie = self.ask("POST", "/v1/account", {"email": "sam@example.com", "password": "long enough", "invite": self.invite()})
        jar = cookie.split(";")[0]
        self.assertEqual(self.ask("POST", "/v1/calendar", {})[0], 401)
        status, made, _ = self.ask("POST", "/v1/calendar", {}, token=robin["token"])
        ask = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(made["url"]).query))
        self.assertEqual((status, ask["client_id"], ask["redirect_uri"], ask["scope"], ask["access_type"]),
                         (200, "client", f"{self.site}/v1/calendar/callback", gcal.SCOPE, "offline"))
        self.assertEqual(self.ask("GET", f"/v1/calendar/callback?state={ask['state']}&code=fine")[0], 200)  # it ends at the app
        self.assertIn("code=fine", self.google[0][2])
        self.assertEqual(self.google[1][:2] + self.google[2], ("POST", "/token", "GET", "/events", "Bearer for-an-hour"))
        user = next(u for u, s in self.states.items() if "client" in s)
        self.assertEqual(self.states[user]["client"]["away"], [self.trip.isoformat()])  # Fridays, and nothing of the events
        self.assertEqual(self.ask("GET", "/v1/state", token=robin["token"])[1]["client"]["away"], [self.trip.isoformat()])
        self.assertTrue(self.ask("GET", "/v1/account", token=robin["token"])[1]["calendar"]["read"])
        self.assertNotIn("kept-by-the-front", json.dumps(self.ask("GET", "/v1/account", token=robin["token"])[1]))
        self.ask("GET", f"/v1/calendar/callback?state={ask['state']}&code=fine")  # a ticket works once
        self.assertEqual(len(self.google), 3)

        # A ticket made in a browser works only in that browser: no one is led to connect a calendar to another's account.
        state = lambda: dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.ask("POST", "/v1/calendar", {}, cookie=jar)[1]["url"]).query))["state"]
        self.ask("GET", f"/v1/calendar/callback?state={state()}&code=fine")
        self.assertIsNone(self.ask("GET", "/v1/account", cookie=jar)[1]["calendar"])
        self.ask("GET", f"/v1/calendar/callback?state={state()}&code=wrong", cookie=jar)  # Google does not take the code
        self.assertIsNone(self.ask("GET", "/v1/account", cookie=jar)[1]["calendar"])
        self.ask("GET", f"/v1/calendar/callback?state={state()}&code=fine", cookie=jar)
        self.assertTrue(self.ask("GET", "/v1/account", cookie=jar)[1]["calendar"])

        status, shown, _ = self.ask("DELETE", "/v1/calendar", token=robin["token"])
        self.assertEqual((status, shown["calendar"]), (200, None))
        self.assertEqual(self.google[-1][:2], ("POST", "/revoke"))
        self.assertIsNone(self.states[user]["client"]["away"])
        self.assertTrue(self.ask("GET", "/v1/account", cookie=jar)[1]["calendar"])  # Sam's is Sam's

    def test_an_agent_token_reads_its_own_account_through_mcp_and_nothing_else(self):
        fresh()
        mill, _ = verified("The Mill House"), verified("Orchard Cottage", booking_url="https://orchard.example.com/book")
        picks.store(picks.PICKS / "2026-12.md", {"month": "2026-12", "weekend": "2026-12-11", "sent": "2026-12-01"},
                    {mill: {"name": "The Mill House", "town": "Milltown, NY", "region": REGION, "why": "Run by one family since 1979.", "response": ""}})
        _, robin, _ = self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "long enough", "app": True, "invite": self.invite("robin")})
        _, sam, _ = self.ask("POST", "/v1/account", {"email": "sam@example.com", "password": "long enough", "app": True, "invite": self.invite()})
        self.assertEqual(self.ask("POST", "/v1/tokens", {})[0], 401)
        status, made, _ = self.ask("POST", "/v1/tokens", {}, token=robin["token"])
        self.assertEqual((status, [t["used"] for t in made["tokens"]], made["passkeys"]), (201, [None], []))
        self.assertRegex(made["token"], r"^lh_[\w-]{32}$")
        key, other = made["token"], self.ask("POST", "/v1/tokens", {}, token=sam["token"])[1]["token"]
        self.assertNotIn("token", self.ask("GET", "/v1/account", token=robin["token"])[1]["tokens"][0])  # shown once, kept as its hash

        hello = {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
        status, said, got = self.rpc(None, hello)
        self.assertEqual((status, got["WWW-Authenticate"]), (401, 'Bearer realm="Localhost"'))
        self.assertEqual(self.rpc(robin["token"], hello)[0], 401)  # a session of the app is not an agent token
        for path in ("/v1/state", "/v1/account"):
            self.assertEqual(self.ask("GET", path, token=key)[0], 401)  # and an agent token is not a session
        status, said, _ = self.rpc(key, hello)
        self.assertEqual((status, said["id"], said["result"]["protocolVersion"], said["result"]["serverInfo"]["name"]), (200, 1, "2025-06-18", "localhost"))
        older = {**hello, "params": {**hello["params"], "protocolVersion": "2024-11-05"}}
        self.assertEqual(self.rpc(key, older)[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(self.rpc(key, {"method": "notifications/initialized"}, "2025-06-18")[:2], (202, None))
        tools = self.rpc(key, {"id": 2, "method": "tools/list"}, "2025-06-18")[1]["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["monthly_picks", "search_stays", "request_booking", "pending_requests"])
        self.assertEqual(self.rpc(key, {"id": 3, "method": "tools/call", "params": []}, "2025-06-18")[1]["error"]["code"], -32602)

        said, failed = self.tool(key, "monthly_picks")
        self.assertEqual((failed, said["month"], [(p["house"], p["why"]) for p in said["picks"]]), (False, "2026-12", [(mill, "Run by one family since 1979.")]))
        self.assertEqual(self.tool(key, "search_stays")[0]["count"], 2)
        self.assertIn("YYYY-MM", self.tool(key, "monthly_picks", month="../regions/test-valley/region")[0]["error"])
        said, failed = self.tool(other, "monthly_picks")  # Sam's account names no region: none of Robin's picks
        self.assertEqual((failed, said["error"]), (True, "no picks yet: no region is set up for this account"))
        self.assertEqual((self.tool(other, "search_stays")[0]["count"], self.tool(other, "pending_requests")[0]["count"]), (0, 0))
        first, last = (date.today() + timedelta(days=20)).isoformat(), (date.today() + timedelta(days=22)).isoformat()
        said, failed = self.tool(other, "request_booking", house=mill, check_in=first, check_out=last)
        self.assertTrue(failed and "not a house that can be shown" in said["error"])
        self.assertFalse(list(bookings.REQUESTS.glob("*.md")) if bookings.REQUESTS.exists() else [])
        said, failed = self.tool(key, "request_booking", house=mill, check_in=first, check_out=last)
        self.assertEqual((failed, said["request"]["status"]), (False, "recorded"))
        self.assertEqual((self.tool(key, "pending_requests")[0]["count"], self.tool(other, "pending_requests")[0]["count"]), (1, 0))

        status, _, got = self.rpc(key, None, method="GET")
        self.assertEqual((status, got["Allow"]), (405, "POST"))
        self.assertEqual(self.rpc(key, hello, origin="https://elsewhere.example")[0], 403)
        status, said, _ = self.rpc(key, hello, "1999-01-01")
        self.assertEqual((status, said["error"]["code"]), (400, -32600))
        (mine,) = self.ask("GET", "/v1/account", token=robin["token"])[1]["tokens"]
        self.assertIsNotNone(mine["used"])
        self.assertEqual(self.ask("DELETE", "/v1/tokens/nope", token=robin["token"])[0], 404)
        self.assertEqual(self.ask("DELETE", f"/v1/tokens/{mine['id']}", token=sam["token"])[0], 404)  # only its own account removes it
        self.assertEqual(self.ask("DELETE", f"/v1/tokens/{mine['id']}", token=robin["token"])[1]["tokens"], [])
        self.assertEqual(self.rpc(key, hello)[0], 401)
        for _ in range(9):
            self.assertEqual(self.ask("POST", "/v1/tokens", {}, token=sam["token"])[0], 201)
        self.assertEqual(self.ask("POST", "/v1/tokens", {}, token=sam["token"])[0], 409)
        self.assertEqual(self.ask("DELETE", "/v1/account", token=sam["token"])[0], 200)
        self.assertEqual(self.rpc(other, hello)[0], 401)  # the tokens go with the account

    def test_a_passkey_is_added_and_then_signs_in(self):
        phone = Authenticator()
        _, robin, _ = self.ask("POST", "/v1/account", {"email": "robin@example.com", "password": "long enough", "app": True, "invite": self.invite()})
        token = robin["token"]
        self.assertEqual(self.ask("POST", "/v1/passkeys/challenge", {}, token=token)[0], 400)  # not at the site: no passkey there
        self.assertEqual(self.ask("POST", "/v1/passkeys/challenge", {}, origin=self.site)[0], 401)
        status, asked, _ = self.ask("POST", "/v1/passkeys/challenge", {}, token=token, origin=self.site)
        options = asked["options"]
        self.assertEqual((status, options["rp"], options["authenticatorSelection"]["residentKey"]), (200, {"name": "Localhost", "id": "localhost"}, "required"))
        made = phone.create(options, self.site)
        status, robin, _ = self.ask("POST", "/v1/passkeys", {"ticket": asked["ticket"], "credential": made}, token=token, origin=self.site)
        self.assertEqual((status, [key["id"] for key in robin["passkeys"]]), (201, [b64(phone.id)]))
        self.assertEqual(self.ask("POST", "/v1/passkeys", {"ticket": asked["ticket"], "credential": made}, token=token, origin=self.site)[0], 400)
        status, again, _ = self.ask("POST", "/v1/passkeys/challenge", {}, token=token, origin=self.site)
        self.assertEqual([key["id"] for key in again["options"]["excludeCredentials"]], [b64(phone.id)])

        _, asked, _ = self.ask("POST", "/v1/session/challenge", {}, origin=self.site)
        self.assertEqual(self.ask("POST", "/v1/session/passkey", {"ticket": asked["ticket"], "credential": phone.get(asked["options"], self.site, tamper=True)},
                                  origin=self.site)[0], 401)
        _, asked, _ = self.ask("POST", "/v1/session/challenge", {}, origin=self.site)
        self.assertEqual(self.ask("POST", "/v1/session/passkey", {"ticket": asked["ticket"], "credential": phone.get(asked["options"], "https://elsewhere.example")},
                                  origin=self.site)[0], 401)
        _, asked, _ = self.ask("POST", "/v1/session/challenge", {}, origin=self.site)
        status, signed, cookie = self.ask("POST", "/v1/session/passkey", {"ticket": asked["ticket"], "credential": phone.get(asked["options"], self.site)}, origin=self.site)
        self.assertEqual((status, signed["email"]), (200, "robin@example.com"))
        self.assertEqual(self.ask("GET", "/v1/account", cookie=cookie.split(";")[0])[1]["passkeys"][0]["id"], b64(phone.id))
        self.assertEqual(self.ask("DELETE", f"/v1/passkeys/{b64(phone.id)}", token=token)[1]["passkeys"], [])
        _, asked, _ = self.ask("POST", "/v1/session/challenge", {}, origin=self.site)
        self.assertEqual(self.ask("POST", "/v1/session/passkey", {"ticket": asked["ticket"], "credential": phone.get(asked["options"], self.site)},
                                  origin=self.site)[0], 401)  # a passkey taken off the account signs no one in


    def test_an_account_takes_an_invite_and_anyone_else_joins_the_waitlist(self):
        robin = {"email": "robin@example.com", "password": "long enough", "app": True}
        self.assertEqual(self.ask("POST", "/v1/account", robin)[:2], (403, {"error": "Making an account takes an invite. Join the waitlist."}))
        self.assertEqual(self.ask("POST", "/v1/account", {**robin, "invite": "made-up"})[:2],
                         (403, {"error": "This invite is used or out of date. Ask for a new one."}))
        for email in ("kim@example.com", " Kim@Example.com", "lee@example.com"):  # the same answer, on the list or not
            self.assertEqual(self.ask("POST", "/v1/waitlist", {"email": email})[:2], (200, {"listed": True}))
        self.assertEqual(self.ask("POST", "/v1/waitlist", {"email": "kim"})[0], 400)
        self.assertEqual(self.ask("POST", "/v1/waitlist", b'{"email": "a@example.com"}', kind="text/plain")[0], 415)
        self.assertEqual(self.ask("POST", "/v1/waitlist", {"email": "a@example.com"}, origin="https://elsewhere.example")[0], 403)
        self.assertRegex(self.accounts("waitlist").stdout, r"^kim@example\.com  \d{4}-\d\d-\d\d\nlee@example\.com  \d{4}-\d\d-\d\d\n$")

        invite = self.invite("first-guest")  # an invite that names the user of a region
        status, kim, _ = self.ask("POST", "/v1/account", {"email": "kim@example.com", "password": "long enough", "app": True, "invite": invite})
        self.assertEqual(status, 201)
        self.states["first-guest"] = {"at": 5, "display": {"month": "2027-01"}}
        self.assertEqual(self.ask("GET", "/v1/state", token=kim["token"])[1], {"at": 5, "display": {"month": "2027-01"}})
        self.assertEqual(self.ask("POST", "/v1/account", {**robin, "invite": invite})[0], 403)  # an invite makes one account
        self.assertEqual(self.ask("POST", "/v1/waitlist", {"email": "kim@example.com"})[:2], (200, {"listed": True}))
        self.assertRegex(self.accounts("waitlist").stdout, r"^lee@example\.com  [\d-]+\n$")  # Kim left it, and an account stays off it
        self.assertEqual(self.accounts("unlist", "Lee@example.com").returncode, 0)
        self.assertEqual(self.accounts("unlist", "lee@example.com").returncode, 1)
        self.assertEqual(self.accounts("waitlist").stdout, "")

        late = self.invite()
        db = sqlite3.connect(self.env["ACCOUNTS"])
        db.execute("UPDATE invites SET created = created - 14 * 86400 - 1")
        db.commit()
        db.close()
        self.assertEqual(self.ask("POST", "/v1/account", {**robin, "invite": late})[0], 403)  # 14 days, and it is over
        self.assertEqual(self.ask("POST", "/v1/account", {**robin, "invite": self.invite()})[0], 201)
        self.assertRegex(self.accounts("list").stdout, r"^kim@example\.com  first-guest  0 passkeys  [\d-]+\nrobin@example\.com  a-[0-9a-f]{12}  ")
        self.assertEqual(self.accounts("invite", " ").returncode, 2)

        answers = [self.ask("POST", "/v1/waitlist", {"email": f"p{n}@example.com"})[0] for n in range(100)]
        self.assertEqual((answers[:96], answers[96:]), ([200] * 96, [429] * 4))  # 100 in an hour, these and the four above


def frame(headers, payload):
    """One message of an AWS event stream with string headers, as Bedrock sends it."""
    raw = b"".join(bytes([len(name)]) + name.encode() + b"\x07" + struct.pack(">H", len(value)) + value.encode() for name, value in headers.items())
    prelude = struct.pack(">II", 16 + len(raw) + len(payload), len(raw))
    message = prelude + struct.pack(">I", zlib.crc32(prelude)) + raw + payload
    return message + struct.pack(">I", zlib.crc32(message))


def chunk(event):
    return frame({":message-type": "event", ":event-type": "chunk", ":content-type": "application/json"},
                 json.dumps({"bytes": base64.b64encode(json.dumps(event).encode()).decode()}).encode())


class ModelRelay(unittest.TestCase):
    """deploy/model-relay between mote and a fake Bedrock: the token, the body Bedrock takes, its stream, its errors."""
    TOKEN = "t" * 48
    ASK = {"model": "claude-haiku-5-5", "max_tokens": 8, "messages": [{"role": "user", "content": "hi"}]}

    @classmethod
    def setUpClass(cls):
        loader = importlib.machinery.SourceFileLoader("model_relay", str(ROOT / "deploy" / "model-relay"))
        cls.relay = importlib.util.module_from_spec(importlib.util.spec_from_loader("model_relay", loader))
        loader.exec_module(cls.relay)

    def setUp(self):
        self.seen, self.answer = [], (200, {"Content-Type": "application/json"}, b"{}")
        self.sign = lambda url, data, headers: {**headers, "Authorization": "signed"}
        test = self

        class Bedrock(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.seen.append((self.path, self.headers.get("Authorization"), body))
                status, headers, data = test.answer
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.bedrock = ThreadingHTTPServer(("127.0.0.1", 0), Bedrock)
        self.server = self.relay.server(("127.0.0.1", 0), self.TOKEN, "us-east-2", base=f"http://127.0.0.1:{self.bedrock.server_address[1]}",
                                        sign=lambda url, data, headers: self.sign(url, data, headers))
        for httpd in (self.bedrock, self.server):
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            self.addCleanup(httpd.server_close)
            self.addCleanup(httpd.shutdown)

    def call(self, body, headers=None):
        url = f"http://127.0.0.1:{self.server.server_address[1]}/v1/messages"
        request = urllib.request.Request(url, json.dumps(body).encode(), {"x-api-key": self.TOKEN, **(headers or {})})
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read()

    def test_a_model_name_gets_the_global_profile_and_an_exception_its_status(self):
        self.assertEqual(self.relay.model_id("claude-opus-5-5"), "global.anthropic.claude-opus-5-5")
        self.assertEqual(self.relay.model_id("us.anthropic.claude-haiku-5-5"), "us.anthropic.claude-haiku-5-5")
        self.assertEqual(self.relay.exception("ValidationException:http://internal.amazon.com/coral/"), (400, "invalid_request_error"))
        self.assertEqual(self.relay.exception("modelStreamErrorException"), (500, "api_error"))
        self.assertEqual(self.relay.exception("", 503), (503, "api_error"))

    def test_a_call_reaches_bedrock_in_the_form_it_takes(self):
        self.answer = (200, {"Content-Type": "application/json"}, json.dumps({"type": "message", "content": [{"type": "text", "text": "ok"}]}).encode())
        status, data = self.call(self.ASK, {"anthropic-beta": "a, b"})
        self.assertEqual((status, json.loads(data)["content"][0]["text"]), (200, "ok"))
        self.assertEqual(self.seen, [("/model/global.anthropic.claude-haiku-5-5/invoke", "signed", {
            "max_tokens": 8, "messages": self.ASK["messages"], "anthropic_version": "bedrock-2023-05-31", "anthropic_beta": ["a", "b"]})])

    def test_a_stream_comes_out_as_server_sent_events(self):
        start, delta = {"type": "message_start", "message": {"id": "m"}}, {"type": "content_block_delta", "delta": {"text": "ok"}}
        refusal = frame({":message-type": "exception", ":exception-type": "throttlingException", ":content-type": "application/json"},
                        json.dumps({"message": "Too many tokens"}).encode())
        self.answer = (200, {"Content-Type": "application/vnd.amazon.eventstream"}, chunk(start) + chunk(delta) + refusal)
        status, data = self.call({**self.ASK, "stream": True})
        self.assertEqual(status, 200)
        self.assertEqual(self.seen[0][0], "/model/global.anthropic.claude-haiku-5-5/invoke-with-response-stream")
        self.assertNotIn("stream", self.seen[0][2])
        events = [block.split("\n") for block in data.decode().strip().split("\n\n")]
        self.assertEqual([lines[0] for lines in events], ["event: message_start", "event: content_block_delta", "event: error"])
        self.assertEqual([json.loads(lines[1].removeprefix("data: ")) for lines in events[:2]], [start, delta])
        self.assertEqual(json.loads(events[2][1].removeprefix("data: "))["error"], {"type": "rate_limit_error", "message": "Bedrock: Too many tokens"})

    def test_an_error_of_bedrock_is_an_error_of_the_messages_api(self):
        for status, name, expected in ((429, "ThrottlingException:http://internal.amazon.com/coral/", (429, "rate_limit_error")),
                                       (400, "ValidationException", (400, "invalid_request_error")),
                                       (503, "ServiceUnavailableException", (529, "overloaded_error"))):
            self.answer = (status, {"Content-Type": "application/json", "x-amzn-ErrorType": name}, json.dumps({"message": "no"}).encode())
            code, data = self.call(self.ASK)
            self.assertEqual((code, json.loads(data)["error"]), (expected[0], {"type": expected[1], "message": "Bedrock: no"}))

    def test_only_its_token_passes(self):
        self.answer = (200, {"Content-Type": "application/json"}, b"{}")
        for headers in ({"x-api-key": "t" * 47}, {"x-api-key": ""}):
            status, data = self.call(self.ASK, headers)
            self.assertEqual((status, json.loads(data)["error"]["type"]), (401, "authentication_error"))
        self.assertEqual(self.seen, [])
        request = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}/v1/messages", json.dumps(self.ASK).encode(),
                                         {"Authorization": "Bearer " + self.TOKEN})
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)

    def test_a_server_without_a_role_says_so_and_sends_nothing(self):
        def sign(url, data, headers):
            raise PermissionError("this server has no AWS credentials: give it the role of deploy/aws.yaml")

        self.sign = sign
        status, data = self.call(self.ASK)
        self.assertEqual((status, json.loads(data)["error"]["type"]), (403, "permission_error"))
        self.assertIn("deploy/aws.yaml", json.loads(data)["error"]["message"])
        self.assertEqual(self.seen, [])

    @unittest.skipUnless(importlib.util.find_spec("botocore"), "botocore is not installed")
    def test_the_role_signs_for_bedrock_in_its_region(self):
        nowhere = str(HOME / "no-aws-files-here")
        url = "https://bedrock-runtime.us-east-2.amazonaws.com/model/global.anthropic.claude-haiku-5-5/invoke"
        with mock.patch.dict(os.environ, {"AWS_SHARED_CREDENTIALS_FILE": nowhere, "AWS_CONFIG_FILE": nowhere, "AWS_EC2_METADATA_DISABLED": "true"}):
            for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE", "AWS_CONTAINER_CREDENTIALS_FULL_URI",
                         "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI", "AWS_WEB_IDENTITY_TOKEN_FILE"):
                os.environ.pop(name, None)
            with self.assertRaises(PermissionError):
                self.relay.role("us-east-2")(url, b"{}", {"Content-Type": "application/json"})
            os.environ.update(AWS_ACCESS_KEY_ID="AKIDEXAMPLE", AWS_SECRET_ACCESS_KEY="s" * 40)
            headers = self.relay.role("us-east-2")(url, b"{}", {"Content-Type": "application/json"})
        self.assertTrue(headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/"))
        self.assertIn("/us-east-2/bedrock/aws4_request", headers["Authorization"])
        self.assertIn("X-Amz-Date", headers)


class NothingIsHardcoded(unittest.TestCase):
    def test_no_script_names_a_region_or_a_home_base(self):
        # The home base comes from the region file itself, so no name of a place is written into this test either.
        places = {str(lib.read(f / "region.md")[0]["home_base"]).split(",")[0].lower() for f in (ROOT / "home" / "regions").iterdir()}
        for path in [*(ROOT / "home" / "skills" / "localhost").glob("*.py"), ROOT / "bin" / "tick", ROOT / "bin" / "front", ROOT / "bin" / "mcp", ROOT / "deploy" / "setup.sh", ROOT / "deploy" / "aws.yaml", ROOT / "deploy" / "model-relay",
                     *(ROOT / "app" / "src").rglob("*.ts*")]:
            text = path.read_text().lower()
            for word in ("hudson", "catskill", *places):
                self.assertNotIn(word, text, f"{path.name} names {word}")

    def test_the_setup_script_is_valid_shell(self):
        for script in ("deploy/setup.sh", "sandbox/run", "sandbox/serve"):
            self.assertEqual(subprocess.run(["sh", "-n", str(ROOT / script)]).returncode, 0, script)

    def test_the_real_region_file_is_complete(self):
        for folder in (ROOT / "home" / "regions").iterdir():
            region = lib.region(folder)
            self.assertTrue(region["queries"] and region["towns"], folder.name)


if __name__ == "__main__":
    unittest.main()
