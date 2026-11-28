"""Photos are picked from what the page declares, so the picking is tested against markup, not a model."""
import unittest

from upstate import photos

PAGE = """<!doctype html><html><head>
<meta property="og:image" content="/media/hero-cabin.jpg">
<meta name="twitter:image" content="https://cdn.example.com/twitter.jpg">
<meta property="og:site_name" content="Not a photo">
<link rel="preload" as="image" href="/media/preload.jpg">
<script type="application/ld+json">
{"@type": "LodgingBusiness", "name": "Cabin", "image": ["https://cdn.example.com/a.jpg", {"url": "https://cdn.example.com/b.jpg", "caption": "the porch"}]}
</script>
</head><body>
<img src="/img/logo.png" alt="Our logo" width="120" height="40">
<img src="/img/sprite.svg">
<img data-src="/media/lazy.jpg" alt="The lake at dusk">
<img src="/media/small.jpg 1x, /media/big.jpg 2x" srcset="/media/small.jpg 1x, /media/big.jpg 2x" alt="Kitchen">
<img src="/media/tiny.jpg" width="60" height="60" alt="icon">
<img src="/media/plans/floor-plan-main.png" alt="Floor plan, main floor">
<img src="/media/hero-cabin.jpg" alt="duplicate of the hero">
<a href="/media/not-an-image.html">pricing</a>
</body></html>"""


class PickingTest(unittest.TestCase):
    def setUp(self):
        self.items = photos.from_html(PAGE, "https://example.com/stays/cabin")
        self.urls = [i["url"] for i in self.items]

    def test_the_page_image_comes_first_because_it_is_the_one_it_chose(self):
        self.assertEqual(self.urls[0], "https://example.com/media/hero-cabin.jpg")

    def test_jsonld_images_are_found_before_plain_img_tags(self):
        self.assertIn("https://cdn.example.com/a.jpg", self.urls)
        self.assertIn("https://cdn.example.com/b.jpg", self.urls)
        self.assertLess(self.urls.index("https://cdn.example.com/b.jpg"),
                        self.urls.index("https://example.com/media/lazy.jpg"))

    def test_a_lazy_loaded_photo_is_found_by_its_data_src(self):
        self.assertIn("https://example.com/media/lazy.jpg", self.urls)

    def test_a_srcset_gives_the_widest_candidate(self):
        self.assertIn("https://example.com/media/big.jpg", self.urls)
        self.assertNotIn("https://example.com/media/small.jpg", self.urls)

    def test_logos_icons_sprites_and_declared_small_images_are_dropped(self):
        joined = " ".join(self.urls)
        for noise in ("logo", "sprite", "tiny", "small.jpg"):
            self.assertNotIn(noise, joined)
        self.assertFalse(any(u.endswith(".svg") for u in self.urls))

    def test_the_same_photo_is_not_listed_twice(self):
        self.assertEqual(self.urls.count("https://example.com/media/hero-cabin.jpg"), 1)

    def test_a_relative_url_is_made_absolute_against_the_page(self):
        self.assertTrue(all(u.startswith("https://") for u in self.urls))

    def test_alt_text_survives_for_a_screen_reader(self):
        lazy = next(i for i in self.items if i["url"].endswith("lazy.jpg"))
        self.assertEqual(lazy["alt"], "The lake at dusk")

    def test_a_picture_element_source_is_found(self):
        page = '<picture><source type="image/webp" srcset="/media/a.webp 800w, /media/b.webp 1600w"><img src="/media/c.jpg"></picture>'
        urls = [i["url"] for i in photos.from_html(page, "https://example.com/p")]
        self.assertIn("https://example.com/media/b.webp", urls)
        self.assertIn("https://example.com/media/c.jpg", urls)

    def test_captions_from_jsonld_are_kept_as_alt_text(self):
        b = next(i for i in self.items if i["url"].endswith("/b.jpg"))
        self.assertEqual(b["alt"], "the porch")


class FloorPlanTest(unittest.TestCase):
    def test_an_image_named_as_a_floor_plan_is_recognised(self):
        items = photos.from_html(PAGE, "https://example.com/stays/cabin")
        plans = [i for i in items if photos.is_floor_plan(i)]
        self.assertEqual([i["url"] for i in plans], ["https://example.com/media/plans/floor-plan-main.png"])

    def test_a_page_that_mentions_a_floor_plan_but_shows_none_is_marked_possible(self):
        self.assertTrue(photos.mentions_floor_plan("Two bedrooms; the floor plan is available on request."))
        self.assertFalse(photos.mentions_floor_plan("Two bedrooms and a porch."))

    def test_floorplan_without_a_space_counts(self):
        self.assertTrue(photos.is_floor_plan({"url": "https://x.example/floorplan.png", "alt": ""}))
        self.assertTrue(photos.is_floor_plan({"url": "https://x.example/images/fp-3.jpg", "alt": "Floor Plan"}))

    def test_a_porch_photo_is_not_a_floor_plan(self):
        self.assertFalse(photos.is_floor_plan({"url": "https://x.example/porch.jpg", "alt": "The porch"}))


class SizeTest(unittest.TestCase):
    def test_a_png_reports_its_own_size(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 4 + b"IHDR" + (1200).to_bytes(4, "big") + (800).to_bytes(4, "big")
        self.assertEqual(photos.dimensions(png), (1200, 800))

    def test_a_jpeg_reports_the_size_in_its_frame_header(self):
        jpeg = b"\xff\xd8\xff\xc0\x00\x11\x08" + (600).to_bytes(2, "big") + (800).to_bytes(2, "big") + b"\x00" * 12
        self.assertEqual(photos.dimensions(jpeg), (800, 600))

    def test_a_webp_reports_the_size_in_its_header(self):
        body = b"RIFF" + b"\x00" * 4 + b"WEBPVP8X" + b"\x00" * 8 + (1332).to_bytes(3, "little") + (1999).to_bytes(3, "little")
        self.assertEqual(photos.dimensions(body), (1333, 2000))

    def test_something_that_is_not_an_image_has_no_size(self):
        self.assertIsNone(photos.dimensions(b"<html>not an image</html>"))

    def test_a_blank_background_column_is_not_a_photo(self):
        # Squarespace's "Background.jpg" is 2,500 x 6,250: biggest pixel count on the page, empty when drawn.
        self.assertFalse(photos.plausible_photo(2500, 6250))
        # a wide banner is still a picture of the place; only the tall spacer column is not
        self.assertTrue(photos.plausible_photo(6250, 2500))

    def test_a_normal_photograph_shape_is_kept(self):
        for w, h in ((2500, 1667), (1333, 2000), (1200, 1200), (1600, 900)):
            self.assertTrue(photos.plausible_photo(w, h), f"{w}x{h}")

    def test_a_logo_is_not_a_photo_and_a_picture_is(self):
        self.assertFalse(photos.plausible_photo(320, 120))
        self.assertFalse(photos.plausible_photo(1200, 300))
        self.assertTrue(photos.plausible_photo(2000, 1333))
        self.assertTrue(photos.plausible_photo(None, None))


    def test_a_site_or_property_map_is_recognised_and_is_not_a_floor_plan(self):
        for url, alt in (("https://x.example/property-map.jpg", ""),
                         ("https://x.example/cabin-map.png", "Cabin map"),
                         ("https://x.example/media/resort-plan-2026.webp", "")):
            item = {"url": url, "alt": alt}
            self.assertTrue(photos.is_site_map(item), url)
            self.assertFalse(photos.is_floor_plan(item), url)

    def test_a_bedroom_photo_is_neither_a_plan_nor_a_map(self):
        item = {"url": "https://x.example/bedroom-2.jpg", "alt": "Second bedroom"}
        self.assertFalse(photos.is_site_map(item))
        self.assertFalse(photos.is_floor_plan(item))


class UrlTest(unittest.TestCase):
    def test_protocol_relative_and_absolute_are_handled(self):
        self.assertEqual(photos.absolutize("https://a.example/x/", "//cdn.example/p.jpg"), "https://cdn.example/p.jpg")
        self.assertEqual(photos.absolutize("https://a.example/x/", "https://b.example/p.jpg"), "https://b.example/p.jpg")
        self.assertEqual(photos.absolutize("https://a.example/x/page", "img/p.jpg"), "https://a.example/x/img/p.jpg")

    def test_data_uris_and_anchors_are_not_photos(self):
        for bad in ("data:image/png;base64,AAA", "#top", "mailto:x@y.z", ""):
            self.assertEqual(photos.absolutize("https://a.example/", bad), "")

    def test_the_public_url_prefers_a_host_when_it_is_given(self):
        self.assertEqual(photos.public_url("abc.jpg", "https://upstate.gumroad.dev/"),
                         "https://upstate.gumroad.dev/photo/abc.jpg")
        self.assertEqual(photos.public_url("abc.jpg"), "/photo/abc.jpg")


if __name__ == "__main__":
    unittest.main()
