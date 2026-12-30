import unittest
from datetime import datetime, timezone
from priority import rank
from reminder import due


class PlanningTests(unittest.TestCase):
    def test_priority(self):
        base = dict(product="A", variant="B", price=10, budget=20, balance=30,
                    address_ready=True, payment_ready=True, schedule="2027-01-01T00:00:00+00:00")
        plans = [dict(base, priority=3), dict(base, priority=1)]
        self.assertEqual(rank(plans)[0]["plan"]["priority"], 1)

    def test_invalid_priority(self):
        with self.assertRaises(ValueError):
            rank([{"priority": 0}])

    def test_due(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        plans = [{"schedule": "2026-12-31T23:00:00+00:00"},
                 {"schedule": "2027-01-02T00:00:00+00:00"}]
        self.assertEqual(due(plans, now), plans[:1])

    def test_naive_time_rejected(self):
        with self.assertRaises(ValueError):
            due([{"schedule": "2027-01-01T00:00:00"}], datetime.now(timezone.utc))


if __name__ == "__main__":
    unittest.main()
