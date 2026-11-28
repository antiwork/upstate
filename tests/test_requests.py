"""A request is a row and an email, so the validation has to be strict before anything is written."""
import os
import unittest
from datetime import date, timedelta

from upstate import db, requests

try:
    db.init()
    DB = True
except Exception:
    DB = False


@unittest.skipUnless(DB, "no DATABASE_URL")
class RequestTest(unittest.TestCase):
    def setUp(self):
        self.clean()
        self.addCleanup(self.clean)
        with db.connect() as conn:
            self.user = conn.execute(
                "insert into users (name, email, home_base) values ('Fixture', 'fixture@example.com', 'Testville') returning id"
            ).fetchone()["id"]
            self.stay = conn.execute(
                """insert into properties (key, name, url, town, region, status, direct_booking, price_min)
                   values ('fixture:request', 'Fixture Lodge', 'https://fixture.example', 'Testville', 'test',
                           'done', true, 180) returning id"""
            ).fetchone()["id"]
            self.indirect = conn.execute(
                """insert into properties (key, name, url, town, region, status, direct_booking)
                   values ('fixture:indirect', 'Airbnb-ish', 'https://indirect.example', 'Testville', 'test',
                           'done', false) returning id"""
            ).fetchone()["id"]

    @staticmethod
    def clean():
        with db.connect() as conn:
            conn.execute("delete from booking_requests where user_id in (select id from users where name = 'Fixture')")
            conn.execute("delete from users where name = 'Fixture'")
            conn.execute("delete from properties where key like 'fixture:%'")

    def row(self, **kwargs):
        args = dict(user_id=self.user, property_id=self.stay,
                    check_in=date.today() + timedelta(days=10), check_out=date.today() + timedelta(days=12))
        args.update(kwargs)
        return requests.create(**args)

    def assert_refused(self, message, **kwargs):
        with self.assertRaises(requests.RequestError) as caught:
            self.row(**kwargs)
        self.assertIn(message, str(caught.exception))
        self.assertEqual(requests.list_requests(user_id=self.user), [])

    def test_a_valid_request_is_stored_and_pending(self):
        row, user, prop = self.row(party=3, note="two dogs")
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["party"], 3)
        self.assertEqual(user["email"], "fixture@example.com")
        self.assertEqual(prop["name"], "Fixture Lodge")
        self.assertIsNone(row["sent_at"])

    def test_checkout_must_be_after_checkin(self):
        day = date.today() + timedelta(days=10)
        self.assert_refused("after check_in", check_in=day, check_out=day)

    def test_past_dates_are_refused(self):
        self.assert_refused("in the past", check_in=date.today() - timedelta(days=1),
                            check_out=date.today() + timedelta(days=1))

    def test_absurd_lengths_and_party_sizes_are_refused(self):
        self.assert_refused("longer than 30 nights",
                            check_in=date.today() + timedelta(days=1),
                            check_out=date.today() + timedelta(days=60))
        self.assert_refused("between 1 and 20", party=99)

    def test_a_property_without_a_direct_path_is_refused(self):
        self.assert_refused("no direct booking path", property_id=self.indirect)

    def test_unknown_people_and_stays_are_refused(self):
        self.assert_refused("no user 999999", user_id=999999)
        self.assert_refused("no property 999999", property_id=999999)

    def test_the_same_stay_twice_updates_the_note_instead_of_adding_a_row(self):
        first, _, _ = self.row(note="first")
        second, _, _ = self.row(note="second")
        self.assertEqual(first["id"], second["id"])
        rows = requests.list_requests(user_id=self.user)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["note"], "second")

    def test_marking_sent_records_a_time(self):
        row, _, _ = self.row()
        marked = requests.mark(row["id"], "sent")
        self.assertEqual(marked["status"], "sent")
        self.assertIsNotNone(marked["sent_at"])
        self.assertEqual(requests.list_requests(user_id=self.user, status="sent")[0]["email"],
                         "fixture@example.com")

    def test_unknown_status_is_refused(self):
        row, _, _ = self.row()
        with self.assertRaises(requests.RequestError):
            requests.mark(row["id"], "booked")


if __name__ == "__main__":
    unittest.main()
