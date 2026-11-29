"""First owner-only Issue 006 preflight stays red until genuine research is done."""
import json
import unittest
from pathlib import Path

from owner_issue_preflight import assess


class OwnerIssuePreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = Path(__file__).parent
        cls.issue = json.loads((cls.repo / "issues/next-draft.json").read_text())
        cls.registry = json.loads((cls.repo / "discovery_sources.json").read_text())
        cls.previous = json.loads((cls.repo / "issues/current.json").read_text())

    def test_partial_issue006_does_not_authorize_email(self):
        result = assess(self.issue, self.registry, previously_sent=self.previous)
        self.assertEqual(result["issue_number"], "006")
        self.assertEqual(result["source_count"], len(self.registry["sources"]))
        self.assertFalse(result["preflight_ready_for_strict_release_validation"])
        self.assertFalse(result["owner_email_allowed"])
        self.assertFalse(result["subscriber_email_allowed"])
        self.assertIn("Source coverage incomplete", " | ".join(result["errors"]))

    def test_prior_sent_issue_cannot_pass_as_new(self):
        result = assess(self.previous, self.registry, previously_sent=self.previous)
        self.assertFalse(result["preflight_ready_for_strict_release_validation"])
        self.assertIn("Expected Issue 006", " | ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()
