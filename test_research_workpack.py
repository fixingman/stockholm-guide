import unittest
from pathlib import Path
from datetime import datetime, timezone
from research_workpack import build, lookup_key, verified_cache
from editorial_queue import plan
from source_browser_sweep import public_next_url


class WorkpackTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
        self.draft = {"issue_number":"007","window_start":"2026-12-06","window_end":"2026-12-19"}
        self.registry = {"sources":[{"id":s,"official_calendar_url":f"https://{s}.example/events"} for s in ("a","b","c","d","e","f","g")]}
        self.url = "https://a.example/show/2026-12-10?eventId=1"
        self.handoff = {"probe_created_at":self.now.isoformat(),"target_issue_number":"007",
                        "window_start":"2026-12-06","window_end":"2026-12-19",
                        "batches":[{"sources":[{"source_id":"a","unverified_candidates":[
                            {"url":self.url},{"url":self.url+"&utm_source=x"},
                            {"url":"https://a.example/show/2026-11-30"},{"url":"https://a.example/unknown"}]}]}]}

    def workpack(self):
        return build(self.draft,self.registry,plan(self.draft,self.registry,now=self.now),self.handoff,now=self.now)

    def test_bulk_keeps_all_candidates_and_waves_without_approval(self):
        p = self.workpack()
        self.assertEqual(len(p["waves"]),2)
        self.assertEqual(sum(len(w["sources"]) for w in p["waves"]),7)
        a = p["waves"][0]["sources"][0]
        self.assertEqual(len(a["candidates"]),3)
        self.assertEqual(sum(len(c["urls"]) for c in a["candidates"]),4)
        self.assertEqual(a["candidates"][0]["date_hint"],"in_window_token")
        self.assertEqual(a["candidates"][-1]["date_hint"],"outside_window_token")
        self.assertTrue(all(c["verification"]=="NOT_REVIEWED" for c in a["candidates"]))

    def test_stale_and_wrong_window_not_reused(self):
        self.handoff["window_end"]="2026-12-20"
        self.assertEqual(self.workpack()["fresh_packet_count"],0)
        self.handoff["window_end"]="2026-12-19"
        self.handoff["probe_created_at"]="2026-12-03T00:00:00+00:00"
        self.assertEqual(self.workpack()["fresh_packet_count"],0)

    def test_cache_exact_provenance_and_ticket_ids(self):
        self.assertNotEqual(lookup_key(self.url),lookup_key(self.url.replace("eventId=1","eventId=2")))
        self.assertEqual(lookup_key(self.url),lookup_key(self.url+"&utm_source=x#top"))
        self.draft["research_coverage"]={"eligible_verified_events":[{"url":self.url,"source_id":"a","verification_status":"verified_eligible"}],
            "source_scans":[{"source_id":"a","status":"reviewed_leads","candidate_urls":[self.url]}]}
        self.draft["calendar_only_events"]=[{"url":self.url,"title":"Fixture","final_review":{
            "organizer_source_url":self.url,"event_status":"scheduled","checked_at":"2026-12-03T10:00:00+00:00"}}]
        cache=verified_cache(self.draft,self.now)
        self.assertEqual(cache[lookup_key(self.url)][0]["exact_url"],self.url)
        self.assertTrue(cache[lookup_key(self.url)][0]["refresh_required"])
        self.draft["calendar_only_events"][0]["final_review"]["checked_at"]="2026-11-30T00:00:00+00:00"
        self.assertEqual(verified_cache(self.draft,self.now),{})

    def test_completion_lane_keeps_discovery_slots(self):
        self.draft["review_progress"]={"index_checks":{},"attempts":{}}
        for s,n in [("a",1),("b",5),("c",3),("d",2)]:
            self.draft["review_progress"]["index_checks"][s]={
                "checked_at":self.now.isoformat(),"window_start":"2026-12-06","window_end":"2026-12-19",
                "listing_pages":["https://"+s+".example/events"],"leads":[{"url":f"https://{s}.example/{i}"} for i in range(n)]}
            self.draft["review_progress"]["attempts"][s]={"count":1}
        q=plan(self.draft,self.registry,now=self.now)
        self.assertEqual([x["source_id"] for x in q["research_batch"]],["b","c","d","e","f","g"])
        self.assertEqual(q["reviewed_count"],0)
        self.assertEqual(q["pending_count"],7)

    def test_browser_pagination_only_same_public_origin(self):
        self.assertTrue(public_next_url("https://a.example/events","https://a.example/events?page=2"))
        self.assertFalse(public_next_url("https://a.example/events","https://b.example/events"))
        self.assertFalse(public_next_url("https://a.example/events","http://a.example/events"))
        self.assertFalse(public_next_url("https://a.example/events","https://a.example/events"))

    def test_workpack_generation_is_executable_not_a_comment(self):
        workflow = (Path(__file__).parent / ".github/workflows/editorial-lifecycle.yml").read_text()
        lines = [line.strip() for line in workflow.splitlines()]
        self.assertIn("python3 research_workpack.py --handoff /tmp/editorial-handoff.json", lines)
        self.assertIn("git add -- issues/next-draft.json research/editorial-work-queue.json research/editorial-worker-state.json research/workpacks", lines)
        self.assertIn("if git fetch origin source-audit; then", lines)

if __name__=="__main__":
    unittest.main()
