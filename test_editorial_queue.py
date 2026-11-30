"""Tests for resumable per-source progress, not simulated successful editorial research."""
import unittest
from datetime import datetime, timedelta, timezone
from editorial_queue import plan


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 29, 16, tzinfo=timezone.utc)
        self.registry = {"sources": [
            {"id": key, "official_calendar_url": f"https://{key}.example/events"}
            for key in ("a", "b", "c", "d")
        ]}
        self.draft = {"issue_number": "006", "window_start": "2026-11-29",
                      "window_end": "2026-12-12",
                      "research_coverage": {"source_scans": []}}

    def row(self, key):
        return {"source_id": key, "status": "reviewed_no_fit",
                "checked_at": self.now.isoformat(),
                "checked_urls": [f"https://{key}.example/events"],
                "window_review": {"window_start": self.draft["window_start"],
                                  "window_end": self.draft["window_end"],
                                  "pagination_status": "window_exhausted",
                                  "listing_pages": [f"https://{key}.example/events"],
                                  "unresolved_relevant_leads": [],
                                  "completion_evidence": "Test fixture: entire issue-window calendar examined."},
                "finding": f"{key} has no event within the dated issue window.",
                "reviewer": "Test fixture only", "review_method": "public_original_pages"}

    def test_resumes_at_next_source_not_first_batch(self):
        self.draft["research_coverage"]["source_scans"] = [self.row("a")]
        p = plan(self.draft, self.registry, now=self.now, limit=2)
        self.assertEqual(p["reviewed_count"], 1)
        self.assertEqual([s["source_id"] for s in p["next_sources"]], ["b", "c"])
        self.draft["research_coverage"]["source_scans"].append(self.row("b"))
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual([s["source_id"] for s in p["next_sources"]], ["c", "d"])

    def test_blocked_attempt_does_not_starve_other_sources(self):
        self.draft["review_progress"] = {"attempts": {"a": {"count": 1, "last_obstacle": "Too large"}}}
        p = plan(self.draft, self.registry, now=self.now, limit=3)
        self.assertEqual([s["source_id"] for s in p["next_sources"]], ["b", "c", "d"])

    def test_stale_or_invalid_review_is_not_completed(self):
        stale = self.row("a")
        stale["checked_at"] = (self.now - timedelta(days=4)).isoformat()
        invalid = self.row("b")
        invalid["review_method"] = "index_probe"
        self.draft["research_coverage"]["source_scans"] = [stale, invalid]
        self.assertEqual(plan(self.draft, self.registry, now=self.now)["reviewed_count"], 0)

    def test_minimum_enables_curation_with_honest_outstanding_queue(self):
        self.registry['sources'] = [
            {'id': str(k), 'official_calendar_url': f'https://{k}.example/events'}
            for k in range(49)]
        self.draft['research_coverage']['source_scans'] = [self.row(str(k)) for k in range(18)]
        p = plan(self.draft, self.registry, now=self.now)
        self.assertTrue(p['publication_minimum_met'])
        self.assertEqual(p['stage'], 'CURATE')
        self.assertFalse(p['coverage_complete'])
        self.assertEqual(p['pending_count'], 31)
        self.assertEqual(p['next_sources'][0]['source_id'], '18')

    def test_all_rows_complete_only_enables_curation_not_release(self):
        self.draft["research_coverage"]["source_scans"] = [self.row(k) for k in ("a", "b", "c", "d")]
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["stage"], "CURATE")
        self.assertTrue(p["coverage_complete"])
        self.assertEqual(p["pending_count"], 0)


if __name__ == "__main__":
    unittest.main()
