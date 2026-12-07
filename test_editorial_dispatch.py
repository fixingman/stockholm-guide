import json
import unittest
from datetime import datetime
from editorial_dispatch import make_dispatch
from editorial_queue import plan

class DispatchTests(unittest.TestCase):
    def test_known_unresolved_lead_does_not_hide_unexamined_official_alternative(self):
        now=datetime.fromisoformat("2026-12-04T12:00:00+01:00")
        primary="https://a.example/events"
        alternate="https://a.example/calendar"
        stuck="https://a.example/conflicting-event"
        registry={"sources":[{"id":"a","official_calendar_url":primary,
                              "alternate_public_research_urls":[alternate],
                              "editorial_instructions":"Use the official calendar filter."}]}
        draft={"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[]},
               "review_progress":{"index_checks":{"a":{"checked_at":now.isoformat(),
                   "window_start":"2026-12-06","window_end":"2026-12-19",
                   "listing_pages":[primary],"unresolved_relevant_leads":[stuck],
                   "leads":[{"url":stuck,"finding":"Conflicting venue"}]}},
                   "attempts":{"a":{"count":2,"last_obstacle":"Conflicting venue"}}}}
        q=plan(draft,registry,now=now)
        r={"queue":q,"action":"RESUME","planned_publication":"2026-12-06T09:00:00+01:00"}
        job=make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)["jobs"][0]
        self.assertEqual(job["first_page_url"],alternate)
        self.assertEqual(job["last_obstacle"],"Conflicting venue")
        self.assertEqual(job["remaining_urls"],[stuck])
        self.assertEqual(job["editorial_instructions"],"Use the official calendar filter.")

    def test_partial_closure_is_not_starved_by_untouched_sources(self):
        now=datetime.fromisoformat("2026-12-10T12:00:00+01:00")
        registry={"sources":[{"id":k,"official_calendar_url":f"https://{k}.example/events"} for k in ("a","b","c","d")]}
        draft={"issue_number":"008","window_start":"2026-12-13","window_end":"2026-12-26",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[],
               "checkpoint_receipts":{"packet":{"source_id":"a"}}},
               "review_progress":{"index_checks":{"a":{"checked_at":now.isoformat(),
                   "window_start":"2026-12-13","window_end":"2026-12-26",
                   "listing_pages":["https://a.example/events"],
                   "unresolved_relevant_leads":["https://a.example/event"]}}}}
        def dispatch():
            q=plan(draft,registry,now=now)
            r={"queue":q,"action":"RESUME","planned_publication":"2026-12-13T09:00:00+01:00"}
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)
        d=dispatch()
        self.assertEqual(d["jobs"][0]["source_id"],"a")
        self.assertEqual(d["jobs"][0]["first_page_url"],"https://a.example/event")
        self.assertEqual(d["jobs"][0]["priority_lane"],"completion")
        self.assertEqual(len({j["source_id"] for j in d["jobs"]}),3)
        draft["research_coverage"]["checkpoint_receipts"]["packet2"]={"source_id":"a"}
        self.assertEqual(dispatch()["jobs"][0]["priority_lane"],"discovery")

    def test_compact_job_and_rotation(self):
        now=datetime.fromisoformat("2026-12-04T12:00:00+01:00")
        registry={"sources":[{"id":k,"official_calendar_url":f"https://{k}.example/events"} for k in ("a","b","c","d")]}
        draft={"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[],
               "checkpoint_receipts":{"packet":{"source_id":"a"}}},"calendar_only_events":[]}
        queue=plan(draft,registry,now=now)
        r={"queue":queue,"action":"RESUME","planned_publication":"2026-12-06T09:00:00+01:00"}
        raw=json.dumps(draft).encode()
        d=make_dispatch(r,draft,raw,{},registry,now)
        self.assertEqual([x["source_id"] for x in d["jobs"]],["b","c","d"])
        self.assertEqual(d["jobs"][0]["first_page_url"],"https://b.example/events")
        self.assertEqual(d["pending_count"],4)
        self.assertEqual(d["active_until"],"2026-12-07T00:00:00+01:00")
        self.assertEqual(d["reviewed_count"],0)
        self.assertFalse(d["pool_audit_ok"])
        self.assertEqual(len(d["draft_blob_sha"]),40)

if __name__=="__main__":
    unittest.main()
