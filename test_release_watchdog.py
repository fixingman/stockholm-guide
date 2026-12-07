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

    def test_explicit_matching_owner_only_hold_does_not_claim_missing_subscriber_send(self):
        draft={'issue_number':'006','window_start':'2026-11-29','window_end':'2026-12-12','release_mode':'owner_only'}
        r=assess(self.old_issue,None,now=self.now,draft=draft)
        self.assertEqual(r['status'],'owner_only_hold')
        self.assertFalse(r['subscriber_delivery_expected'])
        self.assertEqual(r['email_delivery'],'NOT_VERIFIABLE_FROM_GITHUB')
        self.assertNotEqual(r['status'],'technically_ready')

    def test_old_owner_hold_cannot_hide_a_later_missing_week(self):
        draft={'issue_number':'006','window_start':'2026-11-29','window_end':'2026-12-12','release_mode':'owner_only'}
        later=datetime(2026,12,6,17,tzinfo=timezone.utc)
        self.assertEqual(assess(self.old_issue,None,now=later,draft=draft)['status'],'alert')
        draft['release_mode']='scheduled'
        self.assertEqual(assess(self.old_issue,None,now=self.now,draft=draft)['status'],'alert')

    def test_old_owner_draft_cannot_hide_actual_current_production_failure(self):
        draft={'issue_number':'006','window_start':'2026-11-29','window_end':'2026-12-12','release_mode':'owner_only'}
        current=dict(self.new_issue,issue_number='007')
        self.assertEqual(assess(current,None,now=self.now,draft=draft)['status'],'alert')
        draft.pop('window_end')
        self.assertEqual(assess(self.old_issue,None,now=self.now,draft=draft)['status'],'alert')

    def test_exact_window_allows_candidate_prepared_before_sunday_and_late_release(self):
        for published_at in ("2026-11-28T15:00:00+01:00", "2026-11-30T15:00:00+01:00"):
            issue=dict(self.new_issue, window_start="2026-11-29", window_end="2026-12-12",
                       published_at=published_at)
            r=assess(issue,self.manifest,now=datetime(2026,11,30,17,tzinfo=timezone.utc))
            self.assertEqual(r["status"],"technically_ready")
        issue["window_start"]="2026-11-22"
        self.assertEqual(assess(issue,self.manifest,now=self.now)["status"],"alert")

    def test_manual_delivery_is_not_a_validated_artifact_or_later_week(self):
        current={"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
                 "release_mode":"production","published_at":"2026-12-07T20:19:21+01:00"}
        receipt={"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
                 "delivery_verified":True,"provider_sent_label_verified":True,"prior_recipient_set_match":True,
                 "delivery_method":"manual-approved-owner-html","validation_status":"not_ci_sealed",
                 "bcc_count":7,"cc_count":0}
        history={"records":[receipt]}
        now=datetime(2026,12,7,21,tzinfo=timezone.utc)
        r=assess(current,None,now=now,manual_history=history)
        self.assertEqual(r["status"],"manual_delivery_recorded")
        self.assertEqual(r["email_delivery"],"PUBLIC_ATTESTATION_ONLY")
        self.assertEqual(assess(current,None,now=datetime(2026,12,13,17,tzinfo=timezone.utc),
                                manual_history=history)["status"],"alert")
        receipt["prior_recipient_set_match"]=False
        self.assertEqual(assess(current,None,now=now,manual_history=history)["status"],"alert")

    def test_test_release_never_qualifies(self):
        issue = dict(self.new_issue, rehearsal=True)
        self.assertEqual(assess(issue, self.manifest, now=self.now)["status"], "alert")


if __name__ == "__main__":
    unittest.main()
