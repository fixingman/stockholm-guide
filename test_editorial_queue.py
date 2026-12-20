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

    def test_official_alternatives_reach_worker(self):
        src = self.registry["sources"][0]
        src["alternate_public_research_urls"] = ["https://a.example/calendar", "https://a.example/stage", src["official_calendar_url"]]
        row = plan(self.draft, self.registry, now=self.now)["pending_sources"][0]
        self.assertEqual(row["discovery_urls"], [src["official_calendar_url"], "https://a.example/calendar", "https://a.example/stage"])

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

    def test_issue009_research_milestone_is_not_publication_minimum(self):
        self.now = datetime(2026, 12, 19, 16, tzinfo=timezone.utc)
        self.draft.update(issue_number="009", window_start="2026-12-20", window_end="2027-01-02")
        self.registry["sources"] = [
            {"id": str(k), "official_calendar_url": f"https://{k}.example/events"}
            for k in range(43)]
        self.draft["research_coverage"]["source_scans"] = [self.row(str(k)) for k in range(18)]
        q = plan(self.draft, self.registry, now=self.now)
        self.assertTrue(q["publication_minimum_met"])
        self.assertEqual(q["minimum_reviewed_count"], 18)
        self.assertEqual(q["operational_review_milestone"], 30)
        self.assertEqual(q["reviews_to_milestone"], 12)
        self.assertFalse(q["operational_milestone_met"])
        self.assertEqual(q["stage"], "REVIEW")
        self.draft["research_coverage"]["source_scans"] += [self.row(str(k)) for k in range(18,30)]
        q = plan(self.draft, self.registry, now=self.now)
        self.assertTrue(q["operational_milestone_met"])
        self.assertEqual(q["stage"], "CURATE")
        self.assertEqual(q["target_reviewed_count"], 43)
        self.assertEqual(q["pending_count"], 13)
        self.assertEqual(q["actionable_count"], 13)
        self.assertFalse(q["coverage_complete"])

    def test_expired_same_window_review_does_not_return_to_research_queue(self):
        self.now = datetime.fromisoformat("2026-12-17T09:15:00+01:00")
        self.draft.update(issue_number="009", window_start="2026-12-20", window_end="2027-01-02")
        self.draft["research_coverage"]["source_scans"] = [self.row("a")]
        initial = plan(self.draft, self.registry, now=self.now)
        later = plan(self.draft, self.registry, now=datetime.fromisoformat("2026-12-20T22:00:00+01:00"))
        self.assertEqual(initial["reviewed_count"], later["reviewed_count"])
        self.assertEqual(later["reviewed_count"], 1)
        self.assertEqual(later["fresh_reviewed_count"], 0)
        self.assertEqual(later["freshness_recheck_ids"], ["a"])
        self.assertNotIn("a", [s["source_id"] for s in later["pending_sources"]])

    def test_all_rows_complete_only_enables_curation_not_release(self):
        self.draft["research_coverage"]["source_scans"] = [self.row(k) for k in ("a", "b", "c", "d")]
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["stage"], "CURATE")
        self.assertTrue(p["coverage_complete"])
        self.assertEqual(p["pending_count"], 0)


    def test_partial_resume_has_bounded_priority_and_all_discovery_urls(self):
        self.registry["sources"][0].update(
            official_calendar_en_url="https://a.example/en",
            organizer_ticket_calendar_url="https://tickets.example/a",
            additional_discovery_urls=["https://a.example/en", "https://a.example/extra"])
        self.draft["review_progress"] = {"attempts": {"a": {"count": 2}},
            "index_checks": {"a": {"checked_at": self.now.isoformat(),
                "window_start": self.draft["window_start"],
                "window_end": self.draft["window_end"],
                "listing_pages": ["https://a.example/events"],
                "unresolved_relevant_leads": ["https://a.example/detail"]}}}
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["reviewed_count"], 0)
        self.assertEqual([x["source_id"] for x in p["research_batch"]], ["a","b","c","d"])
        self.assertEqual(p["research_batch"][0]["discovery_urls"],
            ["https://a.example/events","https://a.example/en","https://tickets.example/a","https://a.example/extra"])
        self.assertEqual(p["research_batch"][0]["resume_hint"]["unresolved_relevant_leads"],
            ["https://a.example/detail"])

    def test_stale_and_wrong_window_partial_cannot_be_reused(self):
        base = {"checked_at": self.now.isoformat(), "window_start": self.draft["window_start"],
                "window_end": self.draft["window_end"], "listing_pages":["https://a.example/events"]}
        self.draft["review_progress"] = {"attempts":{"a":{"count":1},"b":{"count":1}},
            "index_checks":{"a":dict(base, checked_at=(self.now-timedelta(days=4)).isoformat()),
                            "b":dict(base, window_start="2026-11-22")}}
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["reviewed_count"],0)
        self.assertTrue(all(x["resume_hint"] is None for x in p["pending_sources"]))
        self.assertEqual(p["next_sources"][0]["source_id"],"c")


    def test_all_waves_cover_registry_and_continue_after_first_wave(self):
        self.registry["sources"] = [
            {"id": str(k), "official_calendar_url": f"https://{k}.example/events"}
            for k in range(49)]
        p = plan(self.draft, self.registry, now=self.now)
        flat = [x["source_id"] for wave in p["research_waves"] for x in wave]
        self.assertEqual(flat, [str(k) for k in range(49)])
        self.assertEqual(len(p["research_waves"]), 9)
        self.draft["research_coverage"]["source_scans"] = [self.row(str(k)) for k in range(4)]
        self.draft["review_progress"] = {"attempts": {"4":{"count":1},"5":{"count":1}}}
        p = plan(self.draft, self.registry, now=self.now,
                 attempted_this_run=[str(k) for k in range(6)])
        self.assertEqual(p["reviewed_count"], 4)
        self.assertEqual(p["pending_count"], 45)
        self.assertEqual(p["actionable_count"], 43)
        self.assertEqual([x["source_id"] for x in p["research_batch"]],
                         ["6","7","8","9","10","11"])
        self.assertIn("4", p["remaining_review_ids"])
        self.assertIn("5", p["remaining_review_ids"])
        self.assertEqual(len(p["remaining_review_ids"]), 45)
        # New run retries unresolved sources; no durable completion is fabricated.
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["actionable_count"],45)
        self.assertEqual(set(x["source_id"] for wave in p["research_waves"] for x in wave),
                         {str(k) for k in range(4,49)})

    def test_documented_blocked_source_remains_in_retry_waves(self):
        row = self.row("a")
        row.update(status="blocked_after_retry",
                   attempts=[{"url":"https://a.example/events","outcome":"Access denied"},
                             {"url":"https://a.example/events","outcome":"Access denied again"}],
                   alternate_search="Searched official organizer alternatives")
        self.draft["research_coverage"]["source_scans"] = [row]
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["blocked_ids"], ["a"])
        self.assertEqual(p["reviewed_count"], 0)
        self.assertFalse(p["coverage_complete"])
        self.assertEqual([x["source_id"] for wave in p["research_waves"] for x in wave],["b","c","d","a"])
        self.assertIn("a", p["remaining_review_ids"])

    def test_tier_policy_defers_retired_seasonal_and_documented_fallback(self):
        self.draft.update(issue_number="007", window_start="2026-12-06", window_end="2026-12-19")
        self.registry["sources"][0]["research_tier"] = "retired"
        self.registry["sources"][1].update(research_tier="seasonal", active_months=[10, 11])
        self.registry["sources"][2]["research_tier"] = "fallback"
        row = self.row("c")
        row.update(status="blocked_after_retry",
                   attempts=[{"url":"https://c.example/events","outcome":"Access denied"},
                             {"url":"https://c.example/events","outcome":"Access denied again"}],
                   alternate_search="Searched official organizer alternatives")
        self.draft["research_coverage"]["source_scans"] = [row]
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["registry_count"], 2)
        self.assertEqual(p["historical_registry_count"], 4)
        self.assertEqual(p["reviewed_count"], 0)
        self.assertEqual(p["pending_count"], 2)
        self.assertEqual(p["actionable_count"], 1)
        self.assertEqual(p["blocked_ids"], ["c"])
        self.assertEqual([x["source_id"] for x in p["next_sources"]], ["d"])
        self.assertEqual({x["source_id"] for x in p["policy_deferred_sources"]}, {"a", "b", "c"})
        self.assertFalse(p["coverage_complete"])
        # A new issue has no inherited blocked review; season becomes active.
        self.draft.update(issue_number="008", window_start="2027-10-25", window_end="2027-11-07")
        self.draft["research_coverage"]["source_scans"] = []
        p = plan(self.draft, self.registry, now=self.now)
        self.assertEqual(p["registry_count"], 3)
        self.assertEqual([x["source_id"] for x in p["next_sources"]], ["b", "d", "c"])


if __name__ == "__main__":
    unittest.main()
