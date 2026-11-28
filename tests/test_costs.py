import os
import tempfile
import unittest
from pathlib import Path

from upstate import costs


class PricesTest(unittest.TestCase):
    def test_usd_math(self):
        tokens = {"in": 1_000_000, "out": 100_000, "read": 2_000_000, "write": 0}
        # haiku defaults: 1.00 in, 5.00 out, 0.10 read
        self.assertAlmostEqual(costs.usd("claude-haiku-5-5", tokens), 1.0 + 0.5 + 0.2, places=4)

    def test_unknown_model_falls_back_to_the_dear_rate(self):
        self.assertGreater(costs.usd("something-new", {"out": 1_000_000}), 50)


class BudgetTest(unittest.TestCase):
    def test_stops_on_dollars(self):
        b = costs.Budget(0.50, 10_000_000)
        b.add(costs.Turn(tokens={"in": 1_000_000, "out": 0}, usd=0.60))
        ok, why = b.left()
        self.assertFalse(ok)
        self.assertIn("$0.60", why)

    def test_stops_on_tokens_even_when_dollars_are_wrong(self):
        costs.prices().update({"cheap": {"in": 0, "out": 0, "read": 0, "write": 0}})
        b = costs.Budget(10.0, 1_000)
        b.add(costs.Turn(tokens={"in": 2_000}, usd=0.0))
        ok, why = b.left()
        self.assertFalse(ok)
        self.assertIn("tokens", why)


class SessionUsageTest(unittest.TestCase):
    def test_reads_the_newest_usage_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = Path(tmp) / "sessions"
            sessions.mkdir()
            (sessions / "20261128-100000-aaaa.usage").write_text('{"in": 10, "out": 5, "secs": 2}\n')
            (sessions / "20261128-110000-bbbb.usage").write_text(
                '{"in": 1000, "out": 200, "read": 500, "secs": 3}\n{"in": 10, "out": 10, "secs": 1}\n')
            os.utime(sessions / "20261128-100000-aaaa.usage", (1, 1))
            turn = costs.session_usage(tmp, since=0, model="claude-haiku-5-5")
            self.assertEqual(turn.session, "20261128-110000-bbbb")
            self.assertEqual(turn.tokens["in"], 1010)
            self.assertEqual(turn.tokens["out"], 210)
            self.assertGreater(turn.usd, 0)


if __name__ == "__main__":
    unittest.main()
