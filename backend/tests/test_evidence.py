import unittest
from types import SimpleNamespace
from backend.app.services.evidence import terms, cited_sources, excerpts


class EvidenceTests(unittest.TestCase):
    def test_terms(self):
        self.assertEqual(terms("What is the AI? AI"), ["ai"])
        self.assertEqual(terms("!?"), [])
        self.assertIn("भारत", terms("भारत"))

    def test_references(self):
        sources = [{"record_id": 4}, {"record_id": 9}]
        self.assertEqual(cited_sources("claim [4]", sources), sources[:1])
        for text in ("[4] [88]", "no references", None):
            self.assertEqual(cited_sources(text, sources), [])

    def test_local(self):
        self.assertFalse(excerpts([], [])["is_ai_generated"])
        r = SimpleNamespace(id=4, title="One", description=None)
        result = excerpts([r], [{"record_id": 4}])
        self.assertIn("[4] One", result["answer"])
        self.assertFalse(result["is_ai_generated"])
