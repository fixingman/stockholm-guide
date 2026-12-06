"""Fixed synthetic regression cases; never depend on a live changing draft."""
import unittest

from owner_issue_preflight import assess


class OwnerIssuePreflightTests(unittest.TestCase):
    def setUp(self):
        self.previous = {"issue_number": "006", "published_at": "2026-11-29T12:00:00+01:00",
                         "window_start": "2026-11-29"}
        self.registry = {"sources": [{"id": "venue", "official_calendar_url": "https://example.org/events"}]}
        self.issue = {
            "issue_number": "007", "published_at": "2026-12-06T12:00:00+01:00",
            "window_start": "2026-12-06", "window_end": "2026-12-19",
            "draft_status": "editorial_research_required", "top3": [],
            "new_discoveries": [], "worth_reconsidering": [], "calendar_only_events": [],
            "research_coverage": {"source_scans": [], "eligible_verified_events": []},
        }

    def test_partial_draft_does_not_authorize_email(self):
        result = assess(self.issue, self.registry, previously_sent=self.previous)
        self.assertEqual(result["issue_number"], "007")
        self.assertEqual(result["source_count"], len(self.registry["sources"]))
        self.assertFalse(result["preflight_ready_for_strict_release_validation"])
        self.assertFalse(result["owner_email_allowed"])
        self.assertFalse(result["subscriber_email_allowed"])
        self.assertIn("Source coverage incomplete", " | ".join(result["errors"]))
        self.assertNotIn("Expected Issue", " | ".join(result["errors"]))
        self.assertNotIn("14-day editorial window", " | ".join(result["errors"]))

    def test_verified_owner_window_advances_next_issue_without_public_promotion(self):
        self.issue.update(issue_number="008", window_start="2026-12-13", window_end="2026-12-26")
        records = [{"issue_number":"007", "window_start":"2026-12-06",
                    "window_end":"2026-12-19", "delivery_verified":True,
                    "source_commit_sha":"a"*40, "html_sha256":"b"*64}]
        result = assess(self.issue, self.registry, previously_sent=self.previous, owner_history=records)
        self.assertNotIn("Expected Issue", " | ".join(result["errors"]))
        records[0]["delivery_verified"] = False
        result = assess(self.issue, self.registry, previously_sent=self.previous, owner_history=records)
        self.assertIn("Expected Issue 007", " | ".join(result["errors"]))

    def test_prior_sent_issue_cannot_pass_as_new(self):
        result = assess(self.previous, self.registry, previously_sent=self.previous)
        self.assertFalse(result["preflight_ready_for_strict_release_validation"])
        self.assertIn("Expected Issue 007", " | ".join(result["errors"]))

    def test_reject_wrong_window_without_hardcoded_dates(self):
        self.issue["window_end"] = "2026-12-20"
        result = assess(self.issue, self.registry, previously_sent=self.previous)
        self.assertIn("14-day editorial window", " | ".join(result["errors"]))


if __name__ == "__main__":
    unittest.main()
