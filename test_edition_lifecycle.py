import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from edition_lifecycle import prepare, observe, window, evidence_fingerprint

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/"issues").mkdir()
        self.draft=self.root/"issues/next-draft.json"
        self.current=self.root/"issues/current.json"
        old={"issue_number":"006","window_start":"2026-11-29","window_end":"2026-12-12","release_mode":"owner_only","research_coverage":{"source_scans":[{"historical":"evidence"}]},"review_progress":{"index_checks":{"old":"keep in archive"}}}
        self.draft.write_text(json.dumps(old))
        self.current.write_text(json.dumps(dict(old,release_mode="production")))
        self.current_bytes=self.current.read_bytes()
        self.old_bytes=self.draft.read_bytes()
        self.registry=self.root/"discovery_sources.json"
        self.registry.write_text(json.dumps({"sources":[{"id":"test","official_calendar_url":"https://example.com/events"}]}))
        self.now=datetime.fromisoformat("2026-12-03T09:00:00+01:00")

    def test_outside_window(self):
        self.assertEqual(prepare(self.root,self.now-timedelta(seconds=1))["action"],"OUTSIDE_WINDOW")
        self.assertEqual(self.draft.read_bytes(),self.old_bytes)
        self.assertFalse((self.root/"issues/archive").exists())

    def test_rollover_preservation_and_idempotence(self):
        result=prepare(self.root,self.now)
        self.assertEqual(result["action"],"INITIALIZED")
        self.assertEqual(result["queue"]["issue_number"],"007")
        self.assertEqual(result["queue"]["reviewed_count"],0)
        self.assertEqual(result["queue"]["pending_count"],1)
        self.assertEqual((self.root/result["archive"]).read_bytes(),self.old_bytes)
        self.assertEqual(self.current.read_bytes(),self.current_bytes)
        new=json.loads(self.draft.read_text())
        self.assertEqual(new["research_coverage"]["source_scans"],[])
        self.assertEqual(new["review_progress"]["index_checks"],{})
        self.assertNotIn("published_at",new)
        new["review_progress"]["index_checks"]["test"]={"partial":"real evidence"}
        self.draft.write_text(json.dumps(new))
        saved=self.draft.read_bytes()
        self.assertEqual(prepare(self.root,self.now+timedelta(hours=1))["action"],"RESUME")
        self.assertEqual(self.draft.read_bytes(),saved)
        fresh=prepare(self.root,self.now+timedelta(hours=1))
        self.assertEqual(fresh["draft_sha256"],hashlib.sha256(saved).hexdigest())
        self.assertNotEqual(fresh["draft_sha256"],result["draft_sha256"])
        self.assertEqual(fresh["registry_sha256"],hashlib.sha256(self.registry.read_bytes()).hexdigest())
        self.assertEqual(fresh["queue"]["actionable_count"],1)

    def test_archive_collision(self):
        path=self.root/"issues/archive/issue-006-2026-11-29-to-2026-12-12.json"
        path.parent.mkdir()
        path.write_text("different")
        with self.assertRaises(RuntimeError):
            prepare(self.root,self.now)
        self.assertEqual(self.draft.read_bytes(),self.old_bytes)

    def test_protected_other_owner(self):
        d=json.loads(self.draft.read_text())
        d["issue_number"]="005"
        self.draft.write_text(json.dumps(d))
        before=self.draft.read_bytes()
        self.assertEqual(prepare(self.root,self.now)["action"],"PROTECTED_OWNER_DRAFT")
        self.assertEqual(self.draft.read_bytes(),before)
        self.assertEqual(prepare(self.root,self.now+timedelta(days=3))["action"],"INITIALIZED")

    def test_already_published(self):
        c=json.loads(self.current.read_text())
        c.update(window_start="2026-12-06",window_end="2026-12-19",issue_number="007")
        self.current.write_text(json.dumps(c))
        self.assertEqual(prepare(self.root,self.now)["action"],"ALREADY_PUBLISHED")
        self.assertEqual(self.draft.read_bytes(),self.old_bytes)

    def test_stall_and_reset(self):
        r=prepare(self.root,self.now)
        self.assertFalse(observe(self.root,r,self.now))
        self.assertFalse(observe(self.root,r,self.now+timedelta(hours=2)))
        self.assertTrue(observe(self.root,r,self.now+timedelta(hours=3)))
        d=json.loads(self.draft.read_text())
        d["review_progress"]["index_checks"]["test"]={
            "listing_pages":["https://example.com/events"],
            "leads":[{"url":"https://example.com/events/one","finding":"Dated event 9 Dec"}]}
        self.draft.write_text(json.dumps(d))
        t=self.now+timedelta(hours=4)
        self.assertTrue(observe(self.root,prepare(self.root,t),t))
        state=json.loads((self.root/"research/editorial-worker-state.json").read_text())
        self.assertEqual(state["stall_reasons"],["NO_ADDITIONAL_VALID_SOURCE_REVIEW_FOR_3H_BELOW_MINIMUM"])
        # A real reviewed source, not a status note, resets the closure clock.
        d["research_coverage"]["source_scans"]=[{
            "source_id":"test","status":"reviewed_no_fit","checked_at":t.isoformat(),
            "checked_urls":["https://example.com/events"],"reviewer":"fixture",
            "review_method":"public_original_pages","finding":"Fixture shows only outside-window dates.",
            "window_review":{"window_start":"2026-12-06","window_end":"2026-12-19",
              "listing_pages":["https://example.com/events"],"pagination_status":"not_applicable",
              "unresolved_relevant_leads":[],"completion_evidence":"Fixture: entire dated programme inspected."}}]
        self.draft.write_text(json.dumps(d))
        self.assertFalse(observe(self.root,prepare(self.root,t),t))

    def test_metadata_only_does_not_reset_evidence_clock(self):
        r=prepare(self.root,self.now)
        d=json.loads(self.draft.read_text())
        d["review_progress"]["index_checks"]["test"]={
            "checked_at":self.now.isoformat(),"listing_pages":["https://example.com/events"],
            "leads":[{"url":"https://example.com/events/one","finding":"Dated event 9 Dec"}]}
        self.draft.write_text(json.dumps(d))
        self.assertFalse(observe(self.root,r,self.now))
        d["review_progress"]["index_checks"]["test"]["checked_at"]=(self.now+timedelta(hours=3)).isoformat()
        d["review_progress"]["attempts"]["test"]={"count":99,"last_obstacle":"No progress"}
        d["draft_notes"].append("Infrastructure inspection completed")
        self.draft.write_text(json.dumps(d))
        t=self.now+timedelta(hours=3)
        self.assertTrue(observe(self.root,prepare(self.root,t),t))
        state=json.loads((self.root/"research/editorial-worker-state.json").read_text())
        self.assertIn("NO_NEW_SAVED_RESEARCH_EVIDENCE_FOR_3H",state["stall_reasons"])

    def test_legacy_state_migration_preserves_stall_clock(self):
        r=prepare(self.root,self.now)
        p=self.root/"research/editorial-worker-state.json"
        p.parent.mkdir()
        p.write_text(json.dumps({"draft_sha256":r["draft_sha256"],
            "unchanged_since":self.now.isoformat(),"window_start":r["window_start"],
            "observation_date":"2026-12-03","stalled":False}))
        t=self.now+timedelta(hours=3)
        self.assertTrue(observe(self.root,prepare(self.root,t),t))
        self.assertEqual(json.loads(p.read_text())["unchanged_since"],self.now.isoformat())

    def test_stall_above_publication_minimum_if_sources_remain(self):
        r=prepare(self.root,self.now)
        r["queue"]["publication_minimum_met"]=True
        self.assertFalse(observe(self.root,r,self.now))
        self.assertTrue(observe(self.root,r,self.now+timedelta(hours=3)))
        state=json.loads((self.root/"research/editorial-worker-state.json").read_text())
        self.assertEqual(state["stall_reasons"],["NO_NEW_SAVED_RESEARCH_EVIDENCE_FOR_3H"])
        r["queue"]["pending_count"]=0
        self.assertFalse(observe(self.root,r,self.now+timedelta(hours=4)))

    def test_dst(self):
        # Spring forward: 09 Sunday CEST is exactly 72h after 08 Thursday CET.
        self.assertFalse(window(datetime.fromisoformat("2027-03-25T07:59:59+01:00"))[3])
        self.assertTrue(window(datetime.fromisoformat("2027-03-25T08:00:00+01:00"))[3])

if __name__=="__main__":
    unittest.main()
