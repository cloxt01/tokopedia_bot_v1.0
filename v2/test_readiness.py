import unittest
from readiness import evaluate


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(product="A", variant="B", price=100, budget=120,
                         balance=150, address_ready=True, payment_ready=True,
                         schedule="2027-01-01T12:00:00+07:00")

    def test_ready(self):
        self.assertEqual(evaluate(self.plan), [])

    def test_budget_and_balance(self):
        self.plan.update(price=200)
        self.assertEqual(len(evaluate(self.plan)), 2)

    def test_missing_fields(self):
        self.assertTrue(evaluate({}))

    def test_invalid_types(self):
        self.plan.update(price=True, address_ready="true", schedule="bad")
        self.assertEqual(len(evaluate(self.plan)), 3)


if __name__ == "__main__":
    unittest.main()
