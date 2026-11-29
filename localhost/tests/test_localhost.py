"""Tests of the Localhost scripts. No network and no model: the outside services are replaced, and `mote` is the real one
when it is installed (the state tests are skipped without it).

    python3 -m unittest discover tests"""
import base64
import importlib.machinery
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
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

import bookings  # noqa: E402
import crawl  # noqa: E402
import crawlqueue  # noqa: E402
import feedback  # noqa: E402
import fetch_page  # noqa: E402
import golden  # noqa: E402
import lib  # noqa: E402
import picks  # noqa: E402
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
    for name in ("regions", "picks", "stays", "sessions", "logs", "requests"):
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
        for name in schema.ORDER:
            wrong = schema.problems({k: v for k, v in keys.items() if k != name}, body, verified=True)
            self.assertTrue(any(f"`{name}` is missing" in w for w in wrong), name)
        self.assertTrue(schema.problems(keys, "## Description\nshort\n", verified=True))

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

    def test_a_house_on_airbnb_is_dropped_not_labelled(self):
        outside(self, search=[{"url": "https://www.airbnb.com/rooms/123", "title": "The Mill House - Houses for Rent in Milltown", "description": "Entire home"}])
        self.assertIn("0 verified, 1 dropped", verify.verify(FOLDER))
        self.assertFalse(self.kept())
        self.assertFalse((FOLDER / "candidates" / f"{self.slug}.md").exists())
        sign, note = crawlqueue.load(FOLDER)["https://millhouse.example.org"]
        self.assertEqual(sign, "-")
        self.assertIn("on Airbnb", note)

    def test_another_house_on_airbnb_does_not_drop_this_one(self):
        outside(self, search=[{"url": "https://www.airbnb.com/rooms/9", "title": "Creekside Cabin in Milltown", "description": "A house near the old mill"},
                              {"url": "https://blog.example.com/mill-house", "title": "The Mill House, Milltown", "description": "not on airbnb"}])
        verify.verify(FOLDER)
        self.assertTrue(self.kept())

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

    def test_a_verified_house_that_turns_up_on_airbnb_later_is_dropped(self):
        outside(self)
        verify.verify(FOLDER)
        path = FOLDER / "properties" / f"{self.slug}.md"
        keys, body = lib.read(path)
        schema.save(path, {**keys, "airbnb_checked": (date.today() - timedelta(days=31)).isoformat()}, body)
        sources.search = lambda *a, **k: [{"url": "https://airbnb.com/rooms/1", "title": "The Mill House", "description": ""}]
        verify.verify(FOLDER)
        self.assertFalse(self.kept())

    def test_trust_is_age_maps_and_reviews(self):
        day = date(2026, 1, 1)
        self.assertEqual(verify.trust(None, None, day)[0], 0)
        self.assertEqual(verify.trust(date(2021, 1, 1), None, day)[0], 20)
        self.assertEqual(verify.trust(date(2000, 1, 1), {**LISTING, "reviews": 0}, day)[0], 70)
        self.assertEqual(verify.trust(date(2000, 1, 1), LISTING, day)[0], 98)


@unittest.skipUnless(shutil.which("mote"), "mote is not installed")
class Picks(unittest.TestCase):
    def setUp(self):
        fresh()
        self.a, self.b = verified("The Mill House"), verified("Orchard Cottage", booking_url="https://orchard.example.com/book")
        self.sent = []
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

    def test_a_house_with_no_stated_price_can_be_picked_and_says_so(self):
        quiet = verified("No Price House", price_from="unknown")
        self.assertIn(quiet, [slug for slug, *_ in picks.houses()])
        self.assertEqual(picks.choose([(quiet, "Let by one family since 1979.")], date(2026, 12, 11)), 0)
        self.assertNotIn("price_from", session.state("robin")["display"]["picks"][quiet])  # absent, and the app says "no price stated"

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


class Front(unittest.TestCase):
    def test_anyone_reads_what_the_app_shows_and_only_the_app_key_writes(self):
        seen, now = [], {"at": 1}
        whole = {"display": {"month": "2027-01", "picks": {}}, "client": {"push_token": "ExponentPushToken[x]", "responses": {"a": {"response": "booked"}}},
                 "tool_calls": {"1": {"title": "cat secrets"}}, "thought": {"text": "hm"}, "plan": "p", "messages": {}}

        class Mote(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.command, self.path, self.headers.get("Authorization")))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({**whole, **now}).encode())
            do_PATCH = do_POST = do_GET

            def log_message(self, *a):
                pass
        mote = ThreadingHTTPServer(("127.0.0.1", 0), Mote)
        threading.Thread(target=mote.serve_forever, daemon=True).start()
        self.addCleanup(mote.shutdown)
        dist = Path(tempfile.mkdtemp())
        (dist / "index.html").write_text("<html>the app</html>")
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = {**{k: v for k, v in os.environ.items() if "proxy" not in k.lower()}, "APP_KEY": "a" * 16, "MOTE_KEY": "m" * 16,
               "MOTE_URL": f"http://127.0.0.1:{mote.server_port}", "APP_DIST": str(dist)}
        front = subprocess.Popen([sys.executable, str(ROOT / "bin" / "front"), str(port)], env=env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(front.kill)
        front.stdout.readline()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def ask(method, path, key="a" * 16, body=None):
            request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", body, {"Authorization": f"Bearer {key}"} if key else {}, method=method)
            try:
                with opener.open(request, timeout=10) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()
        status, body = ask("GET", "/v1/state?user=robin")
        self.assertEqual((status, json.loads(body)), (200, {**whole, "at": 1}))  # the phone app, with the key, gets it whole
        status, body = ask("GET", "/v1/state?user=robin&session=other", key=None)
        self.assertEqual((status, json.loads(body)), (200, {"at": 1, "display": whole["display"], "client": {"responses": whole["client"]["responses"]}}))
        self.assertEqual(ask("GET", "/v1/state?user=robin", key="wrong")[0], 401)  # a wrong key is an error, not a reader
        self.assertEqual(ask("PATCH", "/v1/state?user=robin", body=b'{"client": {}}')[0], 200)
        self.assertEqual(ask("PATCH", "/v1/state?user=robin", key=None, body=b'{"client": {}}')[0], 401)
        self.assertEqual(ask("PATCH", "/v1/state?user=robin", key="wrong", body=b'{"client": {}}')[0], 401)
        self.assertEqual(ask("GET", "/v1/state?session=other", key=None)[0], 404)
        self.assertEqual(ask("GET", "/v1/state?user=robin&at=x", key=None)[0], 400)
        for _ in range(5):
            self.assertEqual(ask("GET", "/v1/state?user=robin&wait=nan", key=None)[0], 200)
        self.assertLessEqual(len([s for s in seen if s[0] == "GET"]), 4)  # the first, and readers without the key share one read a second
        self.assertTrue(all(a == "Bearer " + "m" * 16 for c, p, a in seen) and not any("session" in p for c, p, a in seen))

        started = time.monotonic()  # a reader who has the newest state waits for the next one
        threading.Timer(1.5, lambda: now.update(at=2)).start()
        status, body = ask("GET", "/v1/state?user=robin&at=1&wait=8", key=None)
        self.assertEqual((status, json.loads(body)["at"]), (200, 2))
        self.assertTrue(1.4 < time.monotonic() - started < 4.5)
        started = time.monotonic()
        self.assertEqual(ask("GET", "/v1/state?user=robin&at=2&wait=1", key=None)[0], 200)  # or until the time is up
        self.assertTrue(0.9 < time.monotonic() - started < 3.5)

        self.assertEqual(ask("GET", "/property/some-house", key=None), (200, b"<html>the app</html>"))  # a route of the app is the app
        self.assertIn(ask("POST", "/v1/chat/completions", body=b"{}")[0], (404, 405, 501))  # a prompt never passes
        self.assertEqual(ask("PATCH", "/v1/chat/completions", body=b"{}")[0], 404)
        self.assertNotIn(b"python", ask("GET", "/../bin/front")[1])  # nothing outside the web build is served
        self.assertNotIn("POST", [c for c, p, a in seen])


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
