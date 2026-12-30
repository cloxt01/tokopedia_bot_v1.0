import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import dashboard


class DashboardTests(unittest.TestCase):
    def test_empty_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(dashboard, "DB", Path(tmp) / "test.sqlite3"):
                self.assertIn("Daftar rencana", dashboard.page())

    def test_render_escapes_product(self):
        plan = dict(product="<script>", variant="A", price=100, budget=120,
                    balance=150, priority=1, address_ready=True, payment_ready=True,
                    schedule="2027-01-01T12:00:00+07:00")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(dashboard, "DB", Path(tmp) / "test.sqlite3"):
                with closing(dashboard.connect()) as db:
                    db.execute("INSERT INTO plans(data) VALUES (?)", (dashboard.json.dumps(plan),))
                    db.commit()
                html = dashboard.page()
                self.assertIn("&lt;script&gt;", html)
                self.assertNotIn("<script>", html)
                self.assertIn("Siap", html)


if __name__ == "__main__":
    unittest.main()
