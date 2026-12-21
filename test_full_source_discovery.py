"""Regression for no silent sample cap or hidden lost source category."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from email.message import Message
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch
from source_sweep import discover_links, inspect, LinkExtractor, structured_event_links, fetch, cache_digest
from source_browser_sweep import browser_targets
from source_review_checklist import build
from editorial_handoff import build_handoff, write_source_packets

class CompleteDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.url = "https://example.org/calendar/"
        self.src = {"id":"test-source","name":"Test Source",
                    "official_calendar_url":self.url,
                    "additional_discovery_urls":[self.url+str(n) for n in range(8)]}
        self.links = [(f"/events/event-{n}",f"Event {n}") for n in range(70)]

    def test_all_configured_pages_and_candidates_survive_every_stage(self):
        def fake_fetch(url, timeout=12):
            return {"url":url,"final_url":url,"status":"reachable","http_code":200,
                    "links":self.links,"truncated":False}
        self.assertEqual(len(discover_links(self.url,self.links)),70)
        with patch("source_sweep.fetch",side_effect=fake_fetch) as fetched:
            observed=inspect(self.src)
        self.assertEqual(fetched.call_count,9)
        self.assertEqual(len(observed["attempted_urls"]),9)
        self.assertEqual(len(observed["candidate_links"]),70)
        now=datetime.now(timezone.utc)
        probe={"created_at":now.isoformat(),"sources":[observed],
               "registered_count":1,"attempted_count":1}
        registry={"sources":[self.src]}
        checklist=build(registry,probe)
        self.assertEqual(len(checklist["rows"][0]["unverified_candidate_leads"]),70)
        packet=build_handoff(registry,probe,checklist,{"issue_number":"005"},now=now)
        self.assertEqual(packet["candidate_links"],70)
        self.assertEqual(packet["completed_editorial_reviews"],0)
        with tempfile.TemporaryDirectory() as tmp:
            write_source_packets(packet,tmp)
            one=json.loads((Path(tmp)/"test-source.json").read_text())
            self.assertEqual(len(one["unverified_candidates"]),70)
            self.assertEqual(one["review_status"],"NOT_REVIEWED")

    def test_structured_event_discovery_and_year_round_labels(self):
        parser = LinkExtractor()
        parser.feed('<a href="/jazz">14 februari</a><a href="/future">2031</a>'
                    '<a href="/show">Utställning</a>'
                    '<script type="application/ld+json">' + json.dumps({
                        "@graph": [
                            {"@type": "MusicEvent", "url": "/concert-123", "name": "Jazz",
                             "startDate": "2027-02-14", "eventStatus": "EventCancelled"},
                            {"@type": "Organization", "url": "/about", "name": "Organizer"},
                            {"@type": "Event", "name": "Missing URL"}]}) + '</script>')
        links = discover_links(self.url, parser.links)
        self.assertEqual(len(links), 4)
        self.assertTrue(all(x["unverified"] is True for x in links))
        self.assertTrue(any("2027-02-14" in x["label"] for x in links))
        self.assertFalse(any("about" in x["url"] for x in links))
        self.assertEqual(structured_event_links("{broken"), [])
        self.assertEqual(structured_event_links("x" * 256001), [])

    def test_exact_strong_etag_revalidates_only_public_leads(self):
        at=datetime(2026,12,20,tzinfo=timezone.utc)
        def response(etag='"v1"', body=b'<a href="/events/one">Event one</a>', url=None, **extra):
            r=BytesIO(body)
            r.status=200
            r.geturl=lambda: url or self.url
            r.headers=Message()
            r.headers["Content-Type"]="text/html"
            r.headers["ETag"]=etag
            for key,value in extra.items(): r.headers[key.replace("_","-")]=value
            return r
        def not_modified(etag):
            headers=Message()
            headers["ETag"]=etag
            return HTTPError(self.url,304,"Not Modified",headers,BytesIO())
        with patch("source_sweep.urlopen",return_value=response()):
            initial=fetch(self.url,at=at)
        cache=initial["cache_entry"]
        with patch("source_sweep.urlopen",side_effect=not_modified('"v1"')) as opened:
            same=fetch(self.url,cache=cache,at=at+timedelta(days=1))
        self.assertEqual(opened.call_args.args[0].get_header("If-none-match"),'"v1"')
        self.assertTrue(same["cache_revalidated"])
        self.assertEqual(same["html_bytes_seen"],0)
        self.assertEqual(same["body_observed_at"],initial["body_observed_at"])
        self.assertEqual(discover_links(self.url,same["links"]),cache["candidate_links"])
        with patch("source_sweep.urlopen",side_effect=[not_modified('"wrong"'),response('"v2"',b'<a href="/events/two">Event two</a>')]) as opened:
            changed=fetch(self.url,cache=cache,at=at+timedelta(days=1))
        self.assertEqual(opened.call_count,2)
        self.assertIsNone(opened.call_args.args[0].get_header("If-none-match"))
        self.assertFalse(changed["cache_revalidated"])
        self.assertNotEqual(changed["cache_entry"]["candidate_links"],cache["candidate_links"])
        for bad,when in [(cache,at+timedelta(days=5)),(cache | {"sha256":"bad"},at),(cache | {"etag":'W/"v1"'},at)]:
            with patch("source_sweep.urlopen",return_value=response()) as opened:
                fetch(self.url,cache=bad,at=when)
                self.assertIsNone(opened.call_args.args[0].get_header("If-none-match"))
        for r in (response('W/"v1"'),response(Cache_Control="no-store"),response(Set_Cookie="x=y"),response(Vary="Cookie"),response(url=self.url+"redirect")):
            with patch("source_sweep.urlopen",return_value=r):
                self.assertNotIn("cache_entry",fetch(self.url,at=at))

    def test_browser_fallback_preserves_dynamic_and_deficient_pages(self):
        url2=self.url+"extra"
        good={"url":self.url,"status":"reachable","event_candidate_count":8,"truncated":False,"cache_revalidated":True}
        failed={"url":url2,"status":"blocked","event_candidate_count":0}
        item={"source_id":"fixture","source_type":"organizer","probe_status":"index_reachable",
              "attempted_urls":[self.url,url2],"index_followup_required":True,
              "candidate_links":list(range(8)),"attempts":[good,failed]}
        self.assertEqual(browser_targets(item),[url2])
        self.assertEqual(browser_targets(item | {"source_id":"luma-stockholm"}),[self.url,url2])
        self.assertEqual(browser_targets(item | {"source_type":"aggregator"}),[self.url,url2])
        self.assertEqual(browser_targets(item | {"attempts":[]}),[self.url,url2])
        self.assertEqual(browser_targets(item | {"index_followup_required":False}),[])

    def test_truncated_network_read_remains_followup(self):
        with patch("source_sweep.fetch",return_value={
            "url":self.url,"final_url":self.url,"status":"reachable",
            "links":self.links,"truncated":True}):
            observed=inspect(self.src)
        self.assertTrue(observed["index_followup_required"])
        self.assertEqual(observed["editorial_review_status"],"NOT_REVIEWED")
        
if __name__=="__main__":
    unittest.main()
