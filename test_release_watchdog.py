"""Regression tests for the owner-alert release watchdog."""
import unittest
from datetime import datetime, timezone
from release_watchdog import assess, failure_target_week


class ReleaseWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 29, 17, tzinfo=timezone.utc)
        self.old_issue = {"issue_number": "005", "published_at": "2026-11-22T16:46:51+01:00"}
        self.new_issue = {"issue_number": "006", "published_at": "2026-11-29T15:30:00+01:00"}
        self.manifest = {
            "release_channel": "production", "ready_for_delivery": True,
            "issue_number": "006", "source_commit_sha": "x" * 40,
            "html_sha256": "a" * 64,
        }

    def test_previous_week_cannot_pass_as_this_sundays_release(self):
        result = assess(self.old_issue, self.manifest, now=self.now)
        self.assertEqual(result["status"], "alert")
        self.assertEqual(result["issue_week"], "2026-11-29")
        self.assertTrue(any("No current edition" in e for e in result["errors"]))

    def test_new_issue_requires_real_matching_production_manifest(self):
        self.assertEqual(assess(self.new_issue, None, now=self.now)["status"], "alert")
        invalid = dict(self.manifest, issue_number="005")
        self.assertEqual(assess(self.new_issue, invalid, now=self.now)["status"], "alert")
        good = assess(self.new_issue, self.manifest, now=self.now)
        self.assertEqual(good["status"], "technically_ready")
        self.assertEqual(good["email_delivery"], "NOT_VERIFIABLE_FROM_GITHUB")

    def test_monday_recheck_targets_yesterday_not_next_week(self):
        monday = datetime(2026, 11, 30, 8, tzinfo=timezone.utc)
        self.assertEqual(assess(self.new_issue, self.manifest, now=monday)["issue_week"], "2026-11-29")

    def test_source_failure_before_sunday_alerts_on_upcoming_edition(self):
        saturday = datetime(2026, 11, 28, 20, tzinfo=timezone.utc)
        self.assertEqual(failure_target_week(saturday).isoformat(), "2026-11-29")
        monday = datetime(2026, 11, 30, 8, tzinfo=timezone.utc)
        self.assertEqual(failure_target_week(monday).isoformat(), "2026-11-29")

    def test_test_release_never_qualifies(self):
        issue = dict(self.new_issue, rehearsal=True)
        self.assertEqual(assess(issue, self.manifest, now=self.now)["status"], "alert")


if __name__ == "__main__":
    unittest.main()
