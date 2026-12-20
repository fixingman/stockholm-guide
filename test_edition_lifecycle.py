import contextlib
import io
from unittest.mock import patch
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from edition_lifecycle import prepare, observe, window, scope_snapshot, classify_rejections, main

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

    def test_scope_snapshot_no_guessing_and_no_idle_churn(self):
        # Prior issue 007 covers 14 days, but release cadence remains weekly.
        d=json.loads(self.draft.read_text())
        d.update(issue_number="007",window_start="2026-12-06",window_end="2026-12-19")
        self.draft.write_text(json.dumps(d))
        self.current.write_text(json.dumps(dict(d,release_mode="production")))
        now=datetime.fromisoformat("2026-12-07T21:00:00+01:00")
        result=prepare(self.root,now)
        scope=scope_snapshot(self.root,result,now)
        self.assertEqual(scope["target_issue"],"008")
        self.assertEqual(scope["window_start"],"2026-12-13")
        self.assertEqual(scope["window_end"],"2026-12-26")
        self.assertEqual(scope["preparation_opens_at"],"2026-12-10T09:00:00+01:00")
        self.assertEqual(scope["action"],"OUTSIDE_WINDOW")
        self.assertEqual(scope["queue_path"],"research/editorial-work-queue.json")
        raw=self.draft.read_bytes()
        self.assertEqual(scope["draft_blob_sha"],hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest())
        self.assertEqual(scope,scope_snapshot(self.root,prepare(self.root,now+timedelta(hours=1)),now+timedelta(hours=1)))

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

    def test_dec10_recovery_cli_initializes_and_repeat_preserves_progress(self):
        # A late trigger runs the real CLI; no hand-written Issue 008 payload.
        old = json.loads(self.old_bytes)
        old.update(issue_number="007", window_start="2026-12-06",
                   window_end="2026-12-19", release_mode="production")
        self.draft.write_text(json.dumps(old))
        self.current.write_text(json.dumps(old))
        current_bytes = self.current.read_bytes()
        old_bytes = self.draft.read_bytes()
        def execute(clock):
            with patch("sys.argv", ["edition_lifecycle.py", "--root", str(self.root), "--now", clock]):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), 0)
        execute("2026-12-10T12:15:00+01:00")
        draft = json.loads(self.draft.read_text())
        self.assertEqual(draft["issue_number"], "008")
        self.assertEqual(draft["research_coverage"]["source_scans"], [])
        self.assertEqual(draft["top3"], [])
        archive = self.root / "issues/archive/issue-007-2026-12-06-to-2026-12-19.json"
        self.assertEqual(archive.read_bytes(), old_bytes)
        for path in ("editorial-scope.json", "editorial-work-queue.json", "editorial-dispatch.json"):
            record = json.loads((self.root / "research" / path).read_text())
            self.assertEqual(record["window_start"], "2026-12-13")
            self.assertEqual(record["window_end"], "2026-12-26")
            self.assertEqual(record["action"], "INITIALIZED")
        # An independent retry must resume without wiping new same-week work.
        draft["review_progress"]["index_checks"]["test"] = {"finding": "saved partial evidence"}
        self.draft.write_text(json.dumps(draft))
        saved = self.draft.read_bytes()
        execute("2026-12-10T12:16:00+01:00")
        self.assertEqual(self.draft.read_bytes(), saved)
        self.assertEqual(archive.read_bytes(), old_bytes)
        self.assertEqual(self.current.read_bytes(), current_bytes)
        dispatch = json.loads((self.root / "research/editorial-dispatch.json").read_text())
        self.assertEqual(dispatch["issue_number"], "008")
        self.assertEqual(dispatch["action"], "RESUME")
        self.assertEqual(dispatch["draft_blob_sha"], hashlib.sha1(b"blob " + str(len(saved)).encode() + b"\x00" + saved).hexdigest())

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

    def test_delivered_owner_window_does_not_block_thursday_preparation(self):
        d=json.loads(self.draft.read_text())
        d.update(issue_number="007",window_start="2026-12-06",window_end="2026-12-19")
        self.draft.write_text(json.dumps(d))
        original=self.draft.read_bytes()
        next_thursday=self.now+timedelta(days=7)
        self.assertEqual(prepare(self.root,next_thursday)["action"],"PROTECTED_OWNER_DRAFT")
        (self.root/"issues/owner-rehearsal-history.json").write_text(json.dumps({"records":[{
            "issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
            "delivery_verified":True,"source_commit_sha":"a"*40,"html_sha256":"b"*64}]}))
        result=prepare(self.root,next_thursday)
        self.assertEqual(result["action"],"INITIALIZED")
        self.assertEqual(result["queue"]["issue_number"],"008")
        self.assertEqual((self.root/result["archive"]).read_bytes(),original)
        self.assertEqual(self.current.read_bytes(),self.current_bytes)

    def test_already_published(self):
        c=json.loads(self.current.read_text())
        c.update(window_start="2026-12-06",window_end="2026-12-19",issue_number="007")
        self.current.write_text(json.dumps(c))
        self.assertEqual(prepare(self.root,self.now)["action"],"ALREADY_PUBLISHED")
        self.assertEqual(self.draft.read_bytes(),self.old_bytes)

    def test_rejection_reports_new_bad_evidence_once_and_keeps_it_visible(self):
        scope={"window_start":"2026-12-13","window_end":"2026-12-26"}
        invalid={"path":"bad.json","sha256":"a"*64,"error":"wrong window"}
        inbox={"accepted":[],"rejected":[invalid]}
        first=classify_rejections(inbox,{},scope)
        self.assertEqual(first["new_rejected"],[invalid])
        prior=dict(scope,checkpoint_inbox=first)
        second=classify_rejections(inbox,prior,scope)
        self.assertEqual(second["new_rejected"],[])
        self.assertEqual(second["rejected"],[invalid])
        changed=dict(invalid,sha256="b"*64)
        self.assertEqual(classify_rejections({"accepted":[],"rejected":[changed]},prior,scope)["new_rejected"],[changed])
        self.assertEqual(classify_rejections(inbox,prior,dict(scope,window_start="2026-12-20"))["new_rejected"],[invalid])

    def test_stall_and_reset(self):
        r=prepare(self.root,self.now)
        self.assertFalse(observe(self.root,r,self.now))
        self.assertFalse(observe(self.root,r,self.now+timedelta(hours=2)))
        self.assertTrue(observe(self.root,r,self.now+timedelta(hours=3)))
        d=json.loads(self.draft.read_text())
        d["review_progress"]["index_checks"]["test"]="partial page reviewed"
        self.draft.write_text(json.dumps(d))
        self.assertFalse(observe(self.root,r,self.now+timedelta(hours=4)))

    def test_partial_changes_do_not_reset_closure_watchdog(self):
        r=prepare(self.root,self.now)
        observe(self.root,r,self.now)
        d=json.loads(self.draft.read_text())
        d["review_progress"]["index_checks"]["test"]={"finding":"New partial only"}
        self.draft.write_text(json.dumps(d))
        later=prepare(self.root,self.now+timedelta(hours=3))
        self.assertFalse(observe(self.root,later,self.now+timedelta(hours=3)))
        self.assertTrue(later["closure_stalled"])
        self.assertEqual(later["queue"]["reviewed_count"],0)

    def test_release_priority_does_not_raise_closure_stall(self):
        now = datetime.fromisoformat("2026-12-05T18:00:00+01:00")
        r = prepare(self.root, self.now)
        r["queue"]["publication_minimum_met"] = True
        observe(self.root, r, now)
        self.assertFalse(observe(self.root, r, now+timedelta(hours=3)))
        self.assertFalse(r["closure_stalled"])
        r["queue"]["publication_minimum_met"] = False
        observe(self.root, r, now+timedelta(hours=3))
        self.assertTrue(r["closure_stalled"])

    def test_late_unpublished_production_resumes_without_rollover(self):
        old = json.loads(self.old_bytes)
        old.update(issue_number="008", window_start="2026-12-13",
                   window_end="2026-12-26", release_mode="production")
        self.current.write_text(json.dumps(old))
        draft = dict(old, issue_number="009", window_start="2026-12-20",
                     window_end="2027-01-02", rehearsal=False, visual_test=False)
        self.draft.write_text(json.dumps(draft))
        saved = self.draft.read_bytes()
        for stamp in ("2026-12-21T00:01:00+01:00", "2026-12-24T10:00:00+01:00"):
            now = datetime.fromisoformat(stamp)
            result = prepare(self.root, now)
            self.assertEqual(result["action"], "RESUME")
            self.assertTrue(result["late_recovery"])
            scope = scope_snapshot(self.root, result, now)
            self.assertEqual(scope["target_issue"], "009")
            self.assertEqual(scope["active_until"], "2027-01-03T00:00:00+01:00")
            self.assertEqual(self.draft.read_bytes(), saved)
        self.current.write_text(json.dumps(draft))
        result = prepare(self.root, datetime.fromisoformat("2026-12-24T10:00:00+01:00"))
        self.assertEqual(result["action"], "INITIALIZED")
        self.assertEqual(result["queue"]["issue_number"], "010")

    def test_dst(self):
        # Spring forward: 09 Sunday CEST is exactly 72h after 08 Thursday CET.
        self.assertFalse(window(datetime.fromisoformat("2027-03-25T07:59:59+01:00"))[3])
        self.assertTrue(window(datetime.fromisoformat("2027-03-25T08:00:00+01:00"))[3])

if __name__=="__main__":
    unittest.main()
