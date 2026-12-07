import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from editorial_checkpoint import apply_inbox, apply_packet

class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat("2026-12-04T12:00:00+01:00")
        self.registry = {"sources":[{"id":"a","official_calendar_url":"https://a.example/events"}]}
        self.draft = {"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
                      "research_coverage":{"source_scans":[],"partial_reviews":[],"eligible_verified_events":[]},
                      "review_progress":{"attempts":{},"index_checks":{}},
                      "calendar_only_events":[]}
        self.url = "https://a.example/event"
        self.p = {"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
                  "source_id":"a","checked_at":self.now.isoformat(),"finding":"Fixture: actual listing has one unresolved candidate.",
                  "listing_pages":["https://a.example/events"],
                  "leads":[{"url":self.url,"finding":"Fixture: event date remains unconfirmed."}],
                  "unresolved_relevant_leads":[self.url]}
    def apply(self, p, d=None, rid="test", digest="digest"):
        return apply_packet(d or self.draft,self.registry,p,rid,digest,self.now)
    def test_partial_idempotency_and_original_not_mutated(self):
        d, applied = self.apply(self.p)
        self.assertTrue(applied)
        self.assertEqual(self.draft["research_coverage"]["partial_reviews"], [])
        self.assertEqual(d["research_coverage"]["source_scans"], [])
        self.assertEqual(d["review_progress"]["index_checks"]["a"]["unresolved_relevant_leads"],[self.url])
        again, applied = self.apply(self.p,d)
        self.assertFalse(applied)
        self.assertEqual(again,d)
        with self.assertRaises(ValueError):
            self.apply(self.p,d,digest="changed")
    def test_wrong_window_and_unsubstantiated_resolution(self):
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,window_start="2026-11-29"))
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,resolved_urls=["https://a.example/unknown"]))
    def test_promote_requires_resolved_leads_and_strict_audit(self):
        scan = {"source_id":"a","status":"reviewed_leads","checked_at":self.now.isoformat(),
                "checked_urls":["https://a.example/events",self.url],"candidate_urls":[self.url],
                "finding":"Fixture: event and calendar window individually verified.",
                "reviewer":"Test fixture","review_method":"public_original_pages",
                "window_review":{"window_start":"2026-12-06","window_end":"2026-12-19",
                 "listing_pages":["https://a.example/events"],"pagination_status":"window_exhausted",
                 "unresolved_relevant_leads":[],"completion_evidence":"Fixture: all dates and page boundaries examined."}}
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,source_scan=scan))
        event = {"source_id":"a","url":self.url,"title":"Fixture event","dates":"7 Dec","venue":"Fixture venue",
                 "price":"Unknown","description":"Fixture description","booking":"Unknown",
                 "final_review":{"organizer_source_url":self.url,"event_status":"scheduled","booking_status":"unknown","checked_at":self.now.isoformat()}}
        d,_=self.apply(dict(self.p,unresolved_relevant_leads=[],resolved_urls=[self.url],source_scan=scan,events=[event]))
        self.assertEqual(d["research_coverage"]["source_scans"],[scan])
        self.assertEqual(d["calendar_only_events"],[event])
        self.assertEqual(d["research_coverage"]["eligible_verified_events"][0]["url"],self.url)
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,unresolved_relevant_leads=[],resolved_urls=[self.url],
                            source_scan=dict(scan,review_method="probe")))
    def test_batch_packets_use_observation_order_not_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"issues").mkdir()
            (root/"issues/next-draft.json").write_text(json.dumps(self.draft))
            (root/"discovery_sources.json").write_text(json.dumps(self.registry))
            folder=root/"research/checkpoints/007-2026-12-06-to-2026-12-19/a"
            folder.mkdir(parents=True)
            older=dict(self.p,checked_at=(self.now-timedelta(minutes=20)).isoformat())
            newer=dict(self.p,unresolved_relevant_leads=[],resolved_urls=[self.url],
                       finding="Fixture: original event detail resolves the earlier lead.",
                       leads=[{"url":self.url,"finding":"Fixture: event date now confirmed."}])
            (folder/"z-first-observation.json").write_text(json.dumps(older))
            (folder/"a-later-resolution.json").write_text(json.dumps(newer))
            result=apply_inbox(root,self.now)
            self.assertEqual(len(result["accepted"]),2)
            self.assertEqual(result["rejected"],[])
            d=json.loads((root/"issues/next-draft.json").read_text())
            self.assertEqual(d["review_progress"]["index_checks"]["a"]["unresolved_relevant_leads"],[])

    def test_inbox_rejects_bad_packet_and_preserves_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"issues").mkdir()
            (root/"issues/next-draft.json").write_text(json.dumps(self.draft))
            (root/"discovery_sources.json").write_text(json.dumps(self.registry))
            folder=root/"research/checkpoints/007-2026-12-06-to-2026-12-19/a"
            folder.mkdir(parents=True)
            (folder/"01-invalid.json").write_text("{}")
            (folder/"02-good.json").write_text(json.dumps(self.p))
            result=apply_inbox(root,self.now)
            self.assertEqual(len(result["accepted"]),1)
            self.assertEqual(len(result["rejected"]),1)
            result=apply_inbox(root,self.now)
            self.assertEqual(result["accepted"],[])
            self.assertEqual(len(result["rejected"]),1)

if __name__=="__main__":
    unittest.main()
