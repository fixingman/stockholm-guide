import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from payload_integrity import html_digest
from release_stage import early_images, readiness, seal_bundle, RUNTIME

class ReleaseStageTests(unittest.TestCase):
    def test_late_production_scope_only_for_immediately_next_issue(self):
        from release_stage import scope_status
        from datetime import datetime
        current = {"issue_number":"008","window_start":"2026-12-13","window_end":"2026-12-26"}
        draft = {"issue_number":"009","window_start":"2026-12-20","window_end":"2027-01-02",
                 "release_mode":"production","rehearsal":False,"visual_test":False}
        monday = datetime.fromisoformat("2026-12-21T01:00:00+01:00")
        self.assertEqual(scope_status(draft,current,now=monday),"ACTIVE")
        self.assertEqual(scope_status(draft,draft,now=monday),"OUTSIDE_WINDOW")
        self.assertEqual(scope_status(dict(draft,issue_number="010"),current,now=monday),"OUTSIDE_WINDOW")
        self.assertNotEqual(scope_status(draft,current,now=datetime.fromisoformat("2027-01-03T00:00:00+01:00")),"ACTIVE")

    def test_ranking_only_new_or_missing_pool_records_need_work(self):
        from editorial_ranking import audit, score
        a, b = "https://example.org/a", "https://example.org/b"
        issue = {"top3":[{"url":a}], "calendar_only_events":[{"url":b}],
                 "editorial_ranking":{"rows":{a:{"scores":[5,5,5,5,5,0],"reason":"Distinctive"}}}}
        self.assertEqual(score([5,5,5,5,5,0]),80)
        self.assertEqual(score([5,5,5,5,5,5]),100)
        self.assertEqual(audit(issue)["missing_urls"],[b])
        issue["editorial_ranking"]["rows"][b] = {"scores":[2,2,2,2,2,0]}
        self.assertTrue(audit(issue)["ok"])
        issue["editorial_ranking"]["rows"][a]["scores"] = [5,5,5,5,5,True]
        self.assertFalse(audit(issue)["ok"])

    def test_scope_guard_skips_old_draft_but_allows_active_candidate(self):
        from datetime import datetime, timezone
        from release_stage import scope_status
        old={"window_start":"2026-12-06","window_end":"2026-12-19"}
        draft={"window_start":"2026-12-13","window_end":"2026-12-26"}
        monday=datetime(2026,12,7,10,tzinfo=timezone.utc)
        thursday=datetime(2026,12,10,9,tzinfo=timezone.utc)
        self.assertEqual(scope_status(old,old,now=monday),"OUTSIDE_WINDOW")
        self.assertEqual(scope_status(old,old,now=thursday),"AWAIT_MATCHING_DRAFT")
        self.assertEqual(scope_status(draft,old,now=thursday),"ACTIVE")
        self.assertEqual(scope_status(draft,draft,now=thursday),"ALREADY_PUBLISHED")

    def test_issue008_calendar_metadata_contract(self):
        from release_stage import calendar_schedule_errors
        top = {"url":"https://example.org/pick", "dates":"18 & 19 Dec · 19:00"}
        extra = {"url":"https://example.org/exhibition", "dates":"Ongoing"}
        issue = {"issue_number":"008","top3":[top],"calendar_only_events":[extra]}
        self.assertEqual(len(calendar_schedule_errors(issue)),2)
        top["event_start"] = "2026-12-18T19:00:00+01:00"
        self.assertTrue(any("Multiple dates" in e for e in calendar_schedule_errors(issue)))
        top["sessions"] = [
            {"event_start":"2026-12-18T19:00:00+01:00"},
            {"event_start":"2026-12-19T19:00:00+01:00"}]
        extra.update(visit_start="2026-12-13",visit_end="2026-12-26")
        self.assertEqual(calendar_schedule_errors(issue),[])
        extra.pop("visit_start"); extra.pop("visit_end")
        extra.update(calendar_mode="flexible",calendar_note="Organizer confirms ongoing, no exact end date.")
        self.assertEqual(calendar_schedule_errors(issue),[])
        top["sessions"][1]["event_start"] = "2026-12-19T19:00:00"
        self.assertTrue(calendar_schedule_errors(issue))

    def test_bad_image_stops_before_render(self):
        issue = {"top3": [{"title": str(i), "image_url": f"https://example.org/{i}.jpg",
                          "image_verified": True} for i in range(3)]}
        def check(url):
            return {"url": url, "ok": not url.endswith("1.jpg"), "reason": "HTTP 415"}
        result = early_images(issue, checker=check)
        self.assertFalse(result["ok"])
        self.assertEqual(result["next_action_on_failure"], "REPAIR_FEATURED_IMAGE")
        self.assertFalse(result["private_send_authorized"])
        self.assertEqual(len(result["images"]), 3)

    def test_duplicate_photo_rejected(self):
        issue = {"top3": [{"image_url":"https://example.org/same.jpg", "image_verified":True}]*3}
        self.assertFalse(early_images(issue, checker=lambda u: {"url":u,"ok":True})["ok"])

    @patch("release_stage.editorial_audit", return_value={"errors":[]})
    @patch("release_stage.audit_freshness", return_value={"errors":["Stale event"]})
    def test_ready_pool_does_not_repeat_research_to_fix_stale_editorial(self, _fresh, _edit):
        draft = {"draft_status":"editorially_complete", "top3":[{"image_verified":True,
                 "image_url":"https://example.org/i.jpg", "image_identity_review":{"event_match":True}}]*3}
        queue = {"publication_minimum_met":True,"reviewed_count":33,"registry_count":44,
                 "pending_sources":[{"source_id":"pending"}]}
        report = readiness(draft,queue,{"event_pool":{"ok":True},"errors":[]},[])
        self.assertEqual(report["next_action"],"FINISH_EDITORIAL")
        self.assertFalse(report["ready_for_validation"])
        self.assertTrue(report["image_candidates_ready"])
        self.assertEqual(report["remaining_source_ids"],["pending"])
        self.assertIn("Stale event",report["repair_errors"])

    def test_seal_exact_bundle_and_refuse_changed_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); html="<html>exact</html>"; digest=html_digest(html)
            issue={"issue_number":"007","date_range":"6–19 Dec","window_start":"2026-12-06",
                   "window_end":"2026-12-19","release_mode":"owner_only","rehearsal":True,"visual_test":True}
            manifest={"ready_for_delivery":True,"issue_number":"007","date_range":issue["date_range"],
                      "html_sha256":digest,"editorial_quality":{"ready_for_editorial_release":True},
                      "freshness":{"ready_for_send":True},"featured_images":["a","b","c"],
                      "inline_fallbacks":0,"image_checks":[{"ok":True}]*3}
            def report(key, scenarios):
                return {"ok":True,"html_sha256":digest,key:[{"width":w,"scheme":s,"ok":True} for w,s in scenarios]}
            for name,obj in (("issue.json",issue),("delivery-manifest.json",manifest),
                 ("client-qa.json",report("browser_scenarios",[(w,s) for w in (320,390,650) for s in ("light","dark")])),
                 ("visual-qa.json",report("visual_scenarios",[(390,"light"),(390,"dark"),(650,"light")]))):
                (d/name).write_text(json.dumps(obj))
            (d/"outgoing.html").write_text(html)
            out=seal_bundle(d,"a"*40)
            self.assertEqual(out["next_action"],"PRIVATE_DELIVERY_CHECK")
            self.assertFalse(out["private_send_authorized"])
            self.assertEqual(json.loads((d/"delivery-manifest.json").read_text())["source_commit_sha"],"a"*40)
            with zipfile.ZipFile(d/"owner-handoff-runtime.zip") as z:
                self.assertEqual(set(z.namelist()),set(RUNTIME)|{"runtime-manifest.json"})
            # The same bytes can be sealed for production, without owner-only labels.
            with self.assertRaises(ValueError):
                seal_bundle(d,"a"*40,channel="production")
            issue.update(release_mode="production", rehearsal=False, visual_test=False)
            (d/"issue.json").write_text(json.dumps(issue))
            candidate=seal_bundle(d,"a"*40,channel="production")
            self.assertEqual(candidate["html_sha256"],digest)
            self.assertEqual(candidate["next_action"],"PRIVATE_PRODUCTION_STAGING")
            self.assertFalse(candidate["private_send_authorized"])
            sealed=json.loads((d/"delivery-manifest.json").read_text())
            self.assertEqual(sealed["release_channel"],"production")
            self.assertNotIn("smoke_test_only",sealed)
            with self.assertRaises(ValueError):
                seal_bundle(d,"a"*40)
            (d/"outgoing.html").write_text(html+"changed")
            with self.assertRaises(ValueError):
                seal_bundle(d,"a"*40,channel="production")

if __name__ == "__main__":
    unittest.main()
