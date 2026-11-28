"""The queue is the resumability: run this against a real Postgres (DATABASE_URL). Skipped without one."""
import os
import unittest

from upstate import db

try:
    db.init()
    DB = True
except Exception:
    DB = False


@unittest.skipUnless(DB, "no DATABASE_URL")
class QueueTest(unittest.TestCase):
    def setUp(self):
        self.clean()
        self.addCleanup(self.clean)

    @staticmethod
    def clean():
        with db.connect() as conn:
            conn.execute("delete from properties where source = 'fixture'")

    def add(self, n):
        db.add_candidates([{"key": f"fixture:{i}", "name": f"Test {i}", "url": f"https://t{i}.example",
                            "town": "Testville", "county": None, "region": "test", "lat": None, "lon": None,
                            "kind": "cabin", "source": "fixture"} for i in range(n)])

    def test_claim_is_exclusive_and_release_returns_to_the_queue(self):
        self.add(3)
        first = db.claim(3, region="test")
        self.assertEqual(len(first), 3)
        self.assertEqual(db.claim(3, region="test"), [], "a claimed row is not handed out twice")
        db.release([first[0]["id"]])
        again = db.claim(3, region="test")
        self.assertEqual([r["id"] for r in again], [first[0]["id"]])

    def test_a_dead_claim_comes_back(self):
        self.add(1)
        row = db.claim(1, region="test")[0]
        with db.connect() as conn:  # pretend the container died mid-turn
            conn.execute("update properties set claimed_at = now() - interval '2 hours' where id = %s", (row["id"],))
        reclaimed = db.claim(1, region="test")
        self.assertEqual([r["id"] for r in reclaimed], [row["id"]])
        self.assertEqual(reclaimed[0]["attempts"], 2)

    def test_a_third_failure_means_failed_not_retried(self):
        self.add(1)
        row = db.claim(1, region="test")[0]
        with db.connect() as conn:
            conn.execute("update properties set attempts = 3 where id = %s", (row["id"],))
        db.release([row["id"]])
        status = db.get_property(row["id"])["status"]
        self.assertEqual(status, "failed")
        self.assertEqual(db.claim(1, region="test"), [])


if __name__ == "__main__":
    unittest.main()
