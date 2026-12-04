import json
import unittest
from datetime import datetime
from editorial_dispatch import make_dispatch
from editorial_queue import plan

class DispatchTests(unittest.TestCase):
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
