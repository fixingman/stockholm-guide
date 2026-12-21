"""Regression for no silent sample cap or hidden lost source category."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch
from source_sweep import discover_links, inspect, LinkExtractor, structured_event_links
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

    def test_truncated_network_read_remains_followup(self):
        with patch("source_sweep.fetch",return_value={
            "url":self.url,"final_url":self.url,"status":"reachable",
            "links":self.links,"truncated":True}):
            observed=inspect(self.src)
        self.assertTrue(observed["index_followup_required"])
        self.assertEqual(observed["editorial_review_status"],"NOT_REVIEWED")
        
if __name__=="__main__":
    unittest.main()
