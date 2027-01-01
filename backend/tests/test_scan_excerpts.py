import unittest

from backend.app.services.ml.opportunity_engine import Signal, _problem_text, discover_opportunities


class ScanTests(unittest.TestCase):
    def test_multiline(self):
        text = "newsletter header\nManual invoice reconciliation takes hours\nunsubscribe now"
        row = Signal(1, "Monthly billing", text, "")
        self.assertEqual(_problem_text(row), "Monthly billing. Manual invoice reconciliation takes hours")

    def test_article_after_description(self):
        text = "x" * 2000 + "\nManual invoice reconciliation takes hours"
        row = Signal(2, "Billing", text, "")
        self.assertIn("Manual invoice", _problem_text(row))

    def test_minimum(self):
        rows = [
            Signal(1, "Manual invoice reconciliation takes hours", "", ""),
            Signal(2, "Invoice reconciliation is manual and slow", "", ""),
        ]
        self.assertEqual(discover_opportunities(rows, similarity_threshold=.22)["cluster_count"], 1)
        self.assertEqual(discover_opportunities(rows, min_cluster_size=3)["cluster_count"], 0)
