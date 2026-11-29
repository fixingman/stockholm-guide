"""Durable sweep-to-editorial handoff with no fabricated reviews."""
import unittest
from datetime import datetime, timedelta, timezone

from editorial_handoff import build_handoff, summarize, empty_draft_scaffold


class EditorialHandoffTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
        self.registry = {"sources": [
            {"id": "venue-a", "name": "Venue A", "official_calendar_url": "https://a.example/events"},
            {"id": "venue-b", "name": "Venue B", "official_calendar_url": "https://b.example/events"},
        ]}
        self.probe = {
            "created_at": self.now.isoformat(), "registered_count": 2, "attempted_count": 2,
            "sources": [
                {"source_id": "venue-a", "probe_status": "index_reachable",
                 "candidate_links": [{"url": "https://a.example/events/x", "label": "Concert 2026"}]},
                {"source_id": "venue-b", "probe_status": "index_unavailable",
                 "candidate_links": []},
            ]}
        self.checklist = {"rows": [
            {"source_id": "venue-a", "status": "NOT_REVIEWED",
             "required_urls": ["https://a.example/events"]},
            {"source_id": "venue-b", "status": "NOT_REVIEWED",
             "required_urls": ["https://b.example/events"]},
        ]}
        self.issue = {"issue_number": "005", "top3": [
            {"url": "https://a.example/events/x"}
        ]}

    def test_full_registry_creates_next_issue_and_unreviewed_batches(self):
        data = build_handoff(self.registry, self.probe, self.checklist, self.issue, now=self.now)
        self.assertEqual(data["target_issue_number"], "006")
        self.assertEqual(data["window_start"], "2026-11-29")
        self.assertEqual(data["window_end"], "2026-12-12")
        self.assertEqual(data["sources_accounted_for"], 2)
        self.assertEqual(data["completed_editorial_reviews"], 0)
        self.assertEqual(data["batches"][0]["sources"][0]["review_status"], "NOT_REVIEWED")
        self.assertTrue(data["batches"][0]["sources"][0]["unverified_candidates"][0]["listed_in_previous_issue"])
        self.assertIn("UNVERIFIED", summarize(data))
        scaffold = empty_draft_scaffold(data)
        self.assertEqual(scaffold["issue_number"], "006")
        self.assertEqual(scaffold["draft_status"], "editorial_research_required")
        self.assertFalse(scaffold["top3"])
        self.assertFalse(scaffold["research_coverage"]["source_scans"])
        self.assertFalse(scaffold["research_coverage"]["eligible_verified_events"])

    def test_missing_source_or_implicitly_reviewed_probe_blocks_packet(self):
        self.probe["sources"].pop()
        with self.assertRaises(ValueError):
            build_handoff(self.registry, self.probe, self.checklist, self.issue, now=self.now)
        self.probe["sources"] = [
            {"source_id": "venue-a", "candidate_links": []},
            {"source_id": "venue-b", "candidate_links": []},
        ]
        self.checklist["rows"][0]["status"] = "reviewed_leads"
        with self.assertRaises(ValueError):
            build_handoff(self.registry, self.probe, self.checklist, self.issue, now=self.now)

    def test_stale_handoff_rejected(self):
        with self.assertRaises(ValueError):
            build_handoff(self.registry, self.probe, self.checklist, self.issue,
                          now=self.now + timedelta(days=5))


if __name__ == "__main__":
    unittest.main()
