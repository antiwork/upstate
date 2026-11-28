import unittest

from upstate import schema

PAGE = """Cedar Hollow Cabin
A 1970s A-frame on four acres above Phoenicia, ten minutes from the Slide Mountain trailhead.
Nightly rate from $280. Two-night minimum on weekends.
Wood stove in the loft, hot tub on the deck, dogs welcome.
Book now: call (845) 555-0142 or use our reservations page.
"""

GOOD = {
    "name": "Cedar Hollow Cabin", "kind": "cabin", "town": "Phoenicia", "url": "https://cedarhollow.example",
    "booking_url": "https://cedarhollow.example/book", "direct_booking": True, "booking_platform": "own",
    "price_min": 280, "price_max": 340, "sleeps": 4, "bedrooms": 2,
    "amenities": ["hot_tub", "fireplace", "pets"],
    "summary": "A 1970s A-frame on four acres above Phoenicia.",
    "why_good": "Hot tub on the deck and the trailhead ten minutes away.",
    "evidence": {"direct": "call (845) 555-0142 or use our reservations page", "price": "Nightly rate from $280"},
}


class QuoteTest(unittest.TestCase):
    def test_quote_forgives_case_and_whitespace(self):
        self.assertTrue(schema.quote_in_page("NIGHTLY   rate from $280", PAGE))

    def test_short_quote_is_not_evidence(self):
        self.assertFalse(schema.quote_in_page("$280", PAGE))

    def test_a_paraphrase_is_caught(self):
        self.assertFalse(schema.quote_in_page("nightly rate starts at $280", PAGE))


class PropertyTest(unittest.TestCase):
    def test_good_property_passes(self):
        clean = schema.check_property(GOOD, page_text=PAGE)
        self.assertEqual(clean["amenities"], ["fireplace", "hot_tub", "pets"])
        self.assertEqual(clean["price_min"], 280)

    def test_invented_price_is_refused(self):
        bad = dict(GOOD, evidence={"direct": GOOD["evidence"]["direct"], "price": "nightly rate from $195"})
        with self.assertRaises(schema.Invalid) as ctx:
            schema.check_property(bad, page_text=PAGE)
        self.assertIn("not in the page", str(ctx.exception))

    def test_amenity_the_page_does_not_say_is_refused(self):
        bad = dict(GOOD, amenities=["hot_tub", "sauna"])
        with self.assertRaises(schema.Invalid) as ctx:
            schema.check_property(bad, page_text=PAGE)
        self.assertIn("sauna", str(ctx.exception))

    def test_direct_booking_needs_evidence(self):
        bad = dict(GOOD, evidence={})
        with self.assertRaises(schema.Invalid):
            schema.check_property(bad, page_text=None)

    def test_price_range_is_ordered(self):
        bad = dict(GOOD, price_min=400, price_max=300)
        with self.assertRaises(schema.Invalid):
            schema.check_property(bad)

    def test_unknown_kind_is_refused(self):
        with self.assertRaises(schema.Invalid):
            schema.check_property(dict(GOOD, kind="castle"))

    def test_no_fake_amenities_when_page_absent(self):
        # without a page to check against, the schema still bounds what can be stored
        clean = schema.check_property(dict(GOOD, amenities=["hot_tub", "helipad"]))
        self.assertIn("helipad", clean["amenities"])

    def test_guess_amenities_reads_the_page(self):
        self.assertIn("hot_tub", schema.guess_amenities(PAGE))
        self.assertIn("pets", schema.guess_amenities(PAGE))
        self.assertNotIn("pool", schema.guess_amenities(PAGE))


class PicksTest(unittest.TestCase):
    IDS = {1, 2, 3, 4, 5, 6}

    def payload(self, **kw):
        base = {"note": "December, snow on the ridge.", "picks": [
            {"property_id": i, "why": f"A cabin in town {i} with a hot tub at $280 a night, which is the thing you keep booking.",
             "watch": "" if i % 2 else "Two-night minimum on weekends."} for i in range(1, 6)]}
        base.update(kw)
        return base

    def test_five_from_the_shelf_pass(self):
        clean = schema.check_picks(self.payload(), self.IDS)
        self.assertEqual([p["property_id"] for p in clean["picks"]], [1, 2, 3, 4, 5])

    def test_id_off_the_shelf_is_refused(self):
        p = self.payload()
        p["picks"][0]["property_id"] = 99
        with self.assertRaises(schema.Invalid):
            schema.check_picks(p, self.IDS)

    def test_four_is_not_five(self):
        p = self.payload()
        p["picks"] = p["picks"][:4]
        with self.assertRaises(schema.Invalid):
            schema.check_picks(p, self.IDS)

    def test_a_repeat_is_refused(self):
        p = self.payload()
        p["picks"][1]["property_id"] = p["picks"][0]["property_id"]
        with self.assertRaises(schema.Invalid):
            schema.check_picks(p, self.IDS)

    def test_markdown_in_a_reason_is_refused(self):
        p = self.payload()
        p["picks"][0]["why"] = "**Great** cabin with a hot tub, ten minutes from the trail."
        with self.assertRaises(schema.Invalid):
            schema.check_picks(p, self.IDS)

    def test_a_three_word_reason_is_refused(self):
        p = self.payload()
        p["picks"][0]["why"] = "Cozy place"
        with self.assertRaises(schema.Invalid):
            schema.check_picks(p, self.IDS)


if __name__ == "__main__":
    unittest.main()
