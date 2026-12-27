import copy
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
        partial,_=self.apply(dict(self.p,source_scan=scan))
        self.assertEqual(partial["research_coverage"]["source_scans"], [])
        self.assertIn("unresolved leads", partial["research_coverage"]["checkpoint_receipts"]["test"]["closure_error"])
        event = {"source_id":"a","url":self.url,"title":"Fixture event","dates":"7 Dec","venue":"Fixture venue",
                 "price":"Unknown","description":"Fixture description","booking":"Unknown",
                 "final_review":{"organizer_source_url":self.url,"event_status":"scheduled","booking_status":"unknown","checked_at":self.now.isoformat()}}
        d,_=self.apply(dict(self.p,unresolved_relevant_leads=[],resolved_urls=[self.url],source_scan=scan,events=[event]))
        self.assertEqual(d["research_coverage"]["source_scans"],[scan])
        self.assertEqual(d["calendar_only_events"],[event])
        self.assertEqual(d["research_coverage"]["eligible_verified_events"][0]["url"],self.url)
        partial,_=self.apply(dict(self.p,unresolved_relevant_leads=[],resolved_urls=[self.url],
                                  source_scan=dict(scan,review_method="probe")))
        self.assertEqual(partial["research_coverage"]["source_scans"], [])
        self.assertIn("closure_error",partial["research_coverage"]["checkpoint_receipts"]["test"])
        self.assertFalse(partial["research_coverage"]["checkpoint_receipts"]["test"]["full_review_accepted"])

    def valid_scan(self):
        return {"source_id":"a","status":"reviewed_leads","checked_at":self.now.isoformat(),
                "checked_urls":["https://a.example/events",self.url],"candidate_urls":[self.url],
                "finding":"Fixture: event and calendar window individually verified.",
                "reviewer":"Test fixture","review_method":"public_original_pages",
                "window_review":{"window_start":"2026-12-06","window_end":"2026-12-19",
                 "listing_pages":["https://a.example/events"],"pagination_status":"window_exhausted",
                 "unresolved_relevant_leads":[],"completion_evidence":"Fixture: all dates and page boundaries examined."}}

    def test_benchmark_aliases_normalized_without_changing_raw_packet(self):
        for method in ("Direct listing and detail retrieval plus targeted discovery searches",
                       "Direct official homepage, seasonal programme, booking calendar and detail pages"):
            scan=self.valid_scan()
            scan["review_method"]=method
            scan["window_review"]["pagination_status"]="exhausted"
            packet=dict(self.p,source_scan=scan,unresolved_relevant_leads=[],resolved_urls=[self.url])
            original=copy.deepcopy(packet)
            d,applied=self.apply(packet)
            self.assertTrue(applied)
            self.assertEqual(packet,original)
            self.assertEqual(d["research_coverage"]["source_scans"],[self.valid_scan()])
            receipt=d["research_coverage"]["checkpoint_receipts"]["test"]
            self.assertEqual(receipt["sha256"],"digest")
            self.assertTrue(receipt["full_review_accepted"])
            self.assertEqual(len(receipt["normalizations"]),2)

    def test_no_alias_or_metadata_can_invent_closure(self):
        for mutation in ("missing_method","unknown_method","unknown_pagination","missing_completion","missing_listing"):
            scan=self.valid_scan()
            if mutation=="missing_method": scan.pop("review_method")
            if mutation=="unknown_method": scan["review_method"]="probe"
            if mutation=="unknown_pagination": scan["window_review"]["pagination_status"]="maybe done"
            if mutation=="missing_completion": scan["window_review"].pop("completion_evidence")
            if mutation=="missing_listing": scan["checked_urls"]=[self.url]
            packet=dict(self.p,source_scan=scan,unresolved_relevant_leads=[],resolved_urls=[self.url])
            d,_=self.apply(packet)
            self.assertEqual(d["research_coverage"]["source_scans"],[],mutation)
            self.assertEqual(len(d["research_coverage"]["partial_reviews"]),1)
            receipt=d["research_coverage"]["checkpoint_receipts"]["test"]
            self.assertFalse(receipt["full_review_accepted"])
            self.assertIn("closure_error",receipt)
            self.assertIn("Source closure deferred",d["review_progress"]["attempts"]["a"]["last_obstacle"])

    def test_missing_configured_index_names_exact_url_and_preserves_partial(self):
        missing="https://a.example/organizer-ticket-index"
        self.registry["sources"][0]["organizer_ticket_calendar_url"]=missing
        scan=self.valid_scan()
        packet=dict(self.p,source_scan=scan,unresolved_relevant_leads=[],resolved_urls=[self.url])
        d,_=self.apply(packet)
        receipt=d["research_coverage"]["checkpoint_receipts"]["test"]
        self.assertEqual(receipt["closure_error"],"configured discovery index missing: "+missing)
        self.assertFalse(receipt["full_review_accepted"])
        self.assertEqual(d["research_coverage"]["source_scans"],[])
        self.assertEqual(len(d["research_coverage"]["partial_reviews"]),1)
        scan["checked_urls"].append(missing)
        scan["window_review"]["listing_pages"].append(missing)
        d,_=self.apply(dict(packet,listing_pages=[missing],source_scan=scan),d,rid="repair",digest="new")
        self.assertTrue(d["research_coverage"]["checkpoint_receipts"]["repair"]["full_review_accepted"])
        self.assertEqual(len(d["research_coverage"]["source_scans"]),1)

    def test_wrong_scan_scope_still_rejected(self):
        scan=self.valid_scan()
        scan["window_review"]["window_start"]="2026-11-29"
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,source_scan=scan))
        with self.assertRaises(ValueError):
            self.apply(dict(self.p,source_scan=dict(self.valid_scan(),source_id="b")))

    def test_deferred_closure_can_be_corrected_without_duplicate_review(self):
        scan=self.valid_scan()
        scan["review_method"]="unknown"
        d,_=self.apply(dict(self.p,source_scan=scan,unresolved_relevant_leads=[],resolved_urls=[self.url]))
        d,_=self.apply(dict(self.p,source_scan=self.valid_scan(),unresolved_relevant_leads=[],resolved_urls=[self.url]),
                       d,rid="repair",digest="new")
        self.assertEqual(len(d["research_coverage"]["source_scans"]),1)
        self.assertTrue(d["research_coverage"]["checkpoint_receipts"]["repair"]["full_review_accepted"])
        self.assertEqual(d["review_progress"]["attempts"]["a"]["last_obstacle"],"")
        self.assertIn("closure_error",d["research_coverage"]["checkpoint_receipts"]["test"])

    def test_inbox_reports_deferred_closure_and_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"issues").mkdir()
            (root/"issues/next-draft.json").write_text(json.dumps(self.draft))
            (root/"discovery_sources.json").write_text(json.dumps(self.registry))
            folder=root/"research/checkpoints/007-2026-12-06-to-2026-12-19/a"
            folder.mkdir(parents=True)
            scan=self.valid_scan()
            scan["review_method"]="unknown"
            (folder/"01-partial.json").write_text(json.dumps(dict(self.p,source_scan=scan)))
            fix=self.valid_scan()
            fix["window_review"]["pagination_status"]="exhausted"
            (folder/"02-corrected.json").write_text(json.dumps(dict(self.p,source_scan=fix,
                         unresolved_relevant_leads=[],resolved_urls=[self.url])))
            result=apply_inbox(root,self.now)
            self.assertEqual(len(result["accepted"]),2)
            self.assertEqual(result["rejected"],[])
            self.assertEqual(len(result["closure_deferred"]),1)
            self.assertEqual(len(result["normalized"]),1)
            d=json.loads((root/"issues/next-draft.json").read_text())
            self.assertEqual(len(d["research_coverage"]["source_scans"]),1)
            again=apply_inbox(root,self.now)
            self.assertEqual(again["accepted"],[])
            self.assertEqual(again["closure_deferred"],[])
            self.assertEqual(again["normalized"],[])
    def test_mixed_inbox_preserves_threshold_and_recovers_after_restart(self):
        from source_coverage import audit
        # Synthetic independent sources; exercises real inbox and strict gate,
        # not benchmark event promotion or real-world review claims.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"issues").mkdir()
            draft=copy.deepcopy(self.draft)
            draft["issue_number"]="008"
            draft["window_start"]="2026-12-13"
            draft["window_end"]="2026-12-26"
            ids=[f"fixture-{i:02}" for i in range(20)]
            registry={"sources":[{"id":sid,"official_calendar_url":f"https://{sid}.example/events"} for sid in ids]}
            (root/"issues/next-draft.json").write_text(json.dumps(draft))
            (root/"discovery_sources.json").write_text(json.dumps(registry))
            now=datetime.fromisoformat("2026-12-10T12:00:00+01:00")
            window={k:draft[k] for k in ("window_start","window_end")}
            scope=dict(window,issue_number="008")
            def packet(sid,method="public_original_pages",pagination="window_exhausted"):
                primary=f"https://{sid}.example/events"
                at=now.isoformat()
                finding=f"Synthetic {sid} fixture: whole calendar examined with no relevant events."
                scan={"source_id":sid,"status":"reviewed_no_fit","checked_at":at,
                      "checked_urls":[primary],"candidate_urls":[],"finding":finding,
                      "reviewer":"Synthetic test fixture","review_method":method,
                      "window_review":dict(window,listing_pages=[primary],
                         pagination_status=pagination,unresolved_relevant_leads=[],
                         completion_evidence="Synthetic listing crosses both date boundaries; no leads remain.")}
                return dict(scope,source_id=sid,checked_at=at,finding=finding,listing_pages=[primary],
                    leads=[],unresolved_relevant_leads=[],source_scan=scan)
            def save(sid,name,p):
                folder=root/"research/checkpoints/008-2026-12-13-to-2026-12-26"/sid
                folder.mkdir(parents=True,exist_ok=True)
                (folder/name).write_text(json.dumps(p))
            for sid in ids[:16]:
                save(sid,"first.json",packet(sid))
            save(ids[16],"first.json",packet(ids[16],"Direct listing and detail retrieval plus targeted discovery searches","exhausted"))
            save(ids[17],"first.json",packet(ids[17],"unrecognized method","exhausted"))
            save(ids[18],"first.json",dict(packet(ids[18]),issue_number="007"))
            save(ids[19],"first.json",dict(packet(ids[19]),source_scan=None))
            result=apply_inbox(root,now)
            self.assertEqual(len(result["accepted"]),19)
            self.assertEqual(len(result["rejected"]),1)
            self.assertEqual(len(result["closure_deferred"]),1)
            self.assertEqual(len(result["normalized"]),2)
            def coverage():
                data=json.loads((root/"issues/next-draft.json").read_text())
                return audit(dict(data,published_at=now.isoformat()),registry,strict=True,as_of=now)
            self.assertEqual(coverage()["reviewed_count"],17)
            self.assertFalse(coverage()["ready_for_source_coverage"])
            # Restart, then repair only a known missing schema field.
            repeated=apply_inbox(root,now)
            self.assertEqual(repeated["accepted"],[])
            self.assertEqual(len(repeated["rejected"]),1)
            save(ids[17],"repair.json",packet(ids[17]))
            repaired=apply_inbox(root,now)
            self.assertEqual(len(repaired["accepted"]),1)
            self.assertEqual(coverage()["reviewed_count"],18)
            self.assertTrue(coverage()["ready_for_source_coverage"])
            self.assertEqual(apply_inbox(root,now)["accepted"],[])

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
