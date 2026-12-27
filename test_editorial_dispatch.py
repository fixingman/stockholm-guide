import json
import unittest
from datetime import datetime, timedelta
from editorial_dispatch import make_dispatch, evidence_hint, release_cutoff, prior_event_hints, compact_editorial_work, page_change_hint, event_fact_identity
from editorial_queue import plan

class DispatchTests(unittest.TestCase):
    def test_change_hint_is_bounded_and_prioritizes_deltas_without_closure(self):
        now=datetime.fromisoformat("2026-12-24T12:00:00+01:00")
        scope={"issue_number":"010","window_start":"2026-12-27","window_end":"2027-01-09"}
        prefix="research/page-evidence/010-2026-12-27-to-2027-01-09/a/observations/"
        def row(i,state):
            new_hash="a"*64 if state=="UNCHANGED" else "b"*64
            return dict(scope,source_id="a",classification="UNVERIFIED_PUBLIC_PAGE_EVIDENCE",
                         url=f"https://example.com/{i}",kind="detail",status="captured",
                         observed_at=now.isoformat(),raw_path=prefix+f"{i}/record.json",raw_record_sha256="c"*64,
                         content_change={"schema":"public-page-content-v1","state":state,
                             "page_identity":"d"*64,"content_sha256":new_hash,
                             "baseline":{"raw_path":"research/page-evidence/009-2026-12-20-to-2027-01-02/a/observations/old/record.json",
                                         "raw_record_sha256":"e"*64,"observed_at":(now-timedelta(days=7)).isoformat(),
                                         "issue_number":"009","content_sha256":"a"*64}})
        observations=[row(i,"UNCHANGED") for i in range(8)] + [row(8,"CHANGED"),row(9,"NEW")]
        observations.append(row(10,"UNCHANGED") | {"observed_at":(now-timedelta(days=2)).isoformat()})
        bundle=dict(scope,source_id="a",classification="UNVERIFIED_PUBLIC_PAGE_EVIDENCE",editorial_review_complete=False,
                    observations=observations,additional_discovered_links_not_prefetched=99)
        result=page_change_hint(bundle,{"source_id":"a"},scope,now)
        self.assertEqual([x["state"] for x in result["pages"][:2]],["CHANGED","NEW"])
        self.assertEqual(result["counts"]["UNCHANGED"],8)
        self.assertEqual(result["untracked_or_stale_pages"],1)
        self.assertEqual(result["omitted_pages"],4)
        self.assertFalse(bundle["editorial_review_complete"])
        self.assertIsNone(page_change_hint(bundle | {"issue_number":"011"},{"source_id":"a"},scope,now))
        bad=row(1,"UNCHANGED")
        bad["content_change"]["baseline"]["content_sha256"]="f"*64
        self.assertIsNone(page_change_hint(bundle | {"observations":[bad]},{"source_id":"a"},scope,now))

    def test_event_fact_identity_and_ranked_change_are_advisory(self):
        old={"source_id":"a","url":"https://example.com/show","title":"Concert","venue":"Hall",
             "price":"150 SEK","sessions":[{"event_start":"2026-12-27T19:00:00+01:00"},
                                          {"event_start":"2026-12-27T21:00:00+01:00"}],
             "final_review":{"event_status":"scheduled","booking_status":"unknown","checked_at":"2026-12-20T12:00:00+01:00"}}
        identity=event_fact_identity(old)
        self.assertEqual(len(identity["occurrence_ids"]),2)
        refreshed=dict(old,final_review=dict(old["final_review"],checked_at="2026-12-21T12:00:00+01:00"))
        self.assertEqual(event_fact_identity(refreshed),identity)
        moved=dict(refreshed,price="200 SEK")
        self.assertEqual(event_fact_identity(moved)["event_identity"],identity["event_identity"])
        self.assertNotEqual(event_fact_identity(moved)["event_fact_sha256"],identity["event_fact_sha256"])
        new_slot=dict(moved,sessions=[{"event_start":"2026-12-27T20:00:00+01:00"}])
        self.assertNotEqual(event_fact_identity(new_slot)["occurrence_ids"],identity["occurrence_ids"])
        draft={"calendar_only_events":[moved],"editorial_ranking":{"rows":{old["url"]:{"event_fact_sha256":identity["event_fact_sha256"]}}}}
        result=compact_editorial_work(draft,{"missing_urls":[]})
        self.assertEqual(result["changed_ranked_count"],1)
        self.assertEqual(result["ranking_batch"][0]["work_reason"],"MATERIAL_FACTS_CHANGED")
        draft["calendar_only_events"]=[refreshed]
        self.assertEqual(compact_editorial_work(draft,{"missing_urls":[]})["ranking_batch"],[])
        self.assertIsNone(event_fact_identity(dict(old,sessions=[{"event_start":"unknown"}])))

    def test_compact_batch_preserves_distinct_performance_times_and_aliases(self):
        def event(i, hour):
            return dict(url=f'https://organizer.example/{i}', title='Concert', venue='Venue',
                        event_start=f'2026-12-27T{hour:02d}:00:00+01:00', description='x'*500)
        events=[event(0,19),event(1,19),event(2,20)]+[event(i,21) for i in range(3,12)]
        draft={'calendar_only_events':events}
        missing=[x['url'] for x in events[1:]]
        result=compact_editorial_work(draft, {'missing_urls':missing})
        self.assertEqual(len(result['ranking_batch']),8)
        self.assertEqual(result['ranking_batch'][0]['url'],events[1]['url'])
        self.assertEqual(len(result['ranking_batch'][0]['description']),320)
        self.assertEqual(result['remaining_unranked'],3)
        self.assertIn([events[0]['url'],events[1]['url']],result['possible_alias_groups'])
        self.assertFalse(any(events[2]['url'] in group for group in result['possible_alias_groups']))
        self.assertEqual(len(draft['calendar_only_events']),12)

    def test_prior_event_hints_are_bounded_unverified_and_skip_expired_sessions(self):
        now=datetime.fromisoformat("2026-12-24T12:00:00+01:00")
        draft={"issue_number":"010","window_start":"2026-12-27","window_end":"2027-01-09",
               "research_coverage":{"eligible_verified_events":[],"source_scans":[]}}
        def event(name, **schedule):
            url="https://a.example/"+name
            return dict(source_id="a", url=url, title=name, **schedule,
                        final_review={"organizer_source_url":url,"event_status":"scheduled",
                                      "checked_at":"2026-12-20T12:00:00+01:00"})
        events=[event("past",event_start="2026-12-20T12:00:00+01:00"),
                event("exhibit",visit_start="2026-12-01",visit_end="2027-01-10"),
                event("recurring",sessions=[{"event_start":"2026-12-20T12:00:00+01:00"},
                                             {"event_start":"2027-01-02T12:00:00+01:00"}]),
                event("gap",sessions=[{"event_start":"2026-12-23T12:00:00+01:00"},
                                       {"event_start":"2027-01-10T12:00:00+01:00"}]),
                event("unsupported",event_start="2027-01-03T12:00:00+01:00"),
                event("third",event_start="2027-01-03T14:00:00+01:00"),
                event("fourth",event_start="2027-01-04T14:00:00+01:00")]
        current={"issue_number":"009","release_mode":"production","draft_status":"editorially_complete",
                 "published_at":"2026-12-20T12:00:00+01:00","calendar_only_events":events,
                 "research_coverage":{"eligible_verified_events":[dict(source_id=e["source_id"],url=e["url"],
                 verification_status="verified_eligible") for e in events if e["title"]!="unsupported"]}}
        hints=prior_event_hints(current,draft,now)["a"]
        self.assertEqual([x["title"] for x in hints],["exhibit","recurring","third","fourth"])
        self.assertTrue(all(x["verification"]=="HISTORICAL_HINT_RECHECK_REQUIRED" for x in hints))
        registry={"sources":[{"id":"a","official_calendar_url":"https://a.example/events"}]}
        q=plan(draft,registry,now=now)
        r={"queue":q,"action":"RESUME","planned_publication":"2026-12-27T09:00:00+01:00"}
        d=make_dispatch(r,draft,json.dumps(draft).encode(),current,registry,now)
        self.assertEqual([x["title"] for x in d["jobs"][0]["prior_event_hints"]],["exhibit","recurring","third"])
        self.assertEqual(d["jobs"][0]["first_page_url"],"https://a.example/events")
        self.assertEqual(d["reviewed_count"],0)
        self.assertEqual(d["eligible_event_urls"],[])
        current["release_mode"]="owner_only"
        self.assertEqual(prior_event_hints(current,draft,now),{})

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

    def test_deferred_closure_dispatches_saved_packet_not_listing(self):
        now=datetime.fromisoformat("2026-12-10T12:00:00+01:00")
        primary="https://a.example/events"
        path="research/checkpoints/008-2026-12-13-to-2026-12-26/a/packet.json"
        error="strict source audit failed: missing review method"
        registry={"sources":[{"id":"a","official_calendar_url":primary}]}
        draft={"issue_number":"008","window_start":"2026-12-13","window_end":"2026-12-26",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[],
                 "checkpoint_receipts":{path:{"source_id":"a","sha256":"a"*64,
                     "checked_at":now.isoformat(),"closure_error":error}}},
               "review_progress":{"index_checks":{"a":{"checked_at":now.isoformat(),
                   "window_start":"2026-12-13","window_end":"2026-12-26",
                   "listing_pages":[primary],"unresolved_relevant_leads":[]}},
                   "attempts":{"a":{"count":1,"last_obstacle":"Source closure deferred: "+error}}}}
        def job():
            q=plan(draft,registry,now=now)
            r={"queue":q,"action":"RESUME","planned_publication":"2026-12-13T09:00:00+01:00"}
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)["jobs"][0]
        self.assertEqual(job()["job_type"],"repair_saved_closure")
        self.assertEqual(job()["repair_packet"]["path"],path)
        self.assertEqual(job()["repair_packet"]["error"],error)
        self.assertIsNone(job()["first_page_url"])
        check=draft["review_progress"]["index_checks"]["a"]
        check["unresolved_relevant_leads"]=["https://a.example/event"]
        self.assertEqual(job()["job_type"],"research")
        self.assertEqual(job()["first_page_url"],"https://a.example/event")
        check["unresolved_relevant_leads"]=[]
        registry["sources"][0]["alternate_public_research_urls"]=["https://a.example/alternate"]
        self.assertEqual(job()["first_page_url"],"https://a.example/alternate")
        del registry["sources"][0]["alternate_public_research_urls"]
        check["checked_at"]=(now-timedelta(hours=73)).isoformat()
        self.assertEqual(job()["job_type"],"research")
        self.assertIsNone(job()["repair_packet"])

    def test_no_scan_partial_requests_assessment_not_repeated_listing(self):
        from editorial_checkpoint import apply_packet
        now = datetime.fromisoformat("2026-12-26T19:55:00+01:00")
        primary = "https://a.example/events"
        path = "research/checkpoints/010-2026-12-27-to-2027-01-09/a/partial.json"
        registry = {"sources":[{"id":"a","official_calendar_url":primary}]}
        draft = {"issue_number":"010","window_start":"2026-12-27","window_end":"2027-01-09",
                 "research_coverage":{"source_scans":[],"eligible_verified_events":[]},
                 "review_progress":{"index_checks":{},"attempts":{}}}
        packet = {**{k:draft[k] for k in ("issue_number","window_start","window_end")},
                  "source_id":"a","checked_at":now.isoformat(),
                  "listing_pages":[primary],"unresolved_relevant_leads":[],
                  "finding":"Complete visible calendar has no event in the issue window."}
        draft,_ = apply_packet(draft,registry,packet,path,"a"*64,now)
        def job():
            q=plan(draft,registry,now=now)
            self.assertEqual(q["reviewed_count"],0)
            r={"queue":q,"action":"RESUME","planned_publication":"2026-12-27T09:00:00+01:00"}
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)["jobs"][0]
        self.assertEqual(job()["job_type"],"repair_saved_closure")
        self.assertTrue(job()["repair_packet"]["assessment_only"])
        self.assertEqual(job()["repair_packet"]["path"],path)
        self.assertIsNone(job()["first_page_url"])
        self.assertIn("pagination exhaustion",job()["next_action"])
        check=draft["review_progress"]["index_checks"]["a"]
        check["unresolved_relevant_leads"]=["https://a.example/unresolved"]
        self.assertEqual(job()["job_type"],"research")
        check["unresolved_relevant_leads"]=None
        self.assertEqual(job()["job_type"],"research")
        check["unresolved_relevant_leads"]=[]
        registry["sources"][0]["organizer_ticket_calendar_url"]="https://a.example/tickets"
        self.assertEqual(job()["first_page_url"],"https://a.example/tickets")
        self.assertIsNone(job()["repair_packet"])

    def test_ready_evidence_slot_is_advisory_and_preserves_rotation(self):
        now=datetime.fromisoformat("2026-12-17T20:00:00+00:00")
        registry={"sources":[{"id":k,"official_calendar_url":f"https://{k}.example/events"} for k in ("a","b","c","d","e")]}
        draft={"issue_number":"009","window_start":"2026-12-20","window_end":"2027-01-02",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[],"checkpoint_receipts":{}},
               "calendar_only_events":[]}
        scope={k:draft[k] for k in ("issue_number","window_start","window_end")}
        url="https://e.example/events"
        row=dict(scope,source_id="e",url=url,kind="listing",classification="UNVERIFIED_PUBLIC_PAGE_EVIDENCE",
                 status="captured",observed_at=now.isoformat(),
                 raw_path="research/page-evidence/009-2026-12-20-to-2027-01-02/e/observations/key/record.json",raw_record_sha256="a"*64,
                 content_change={"schema":"public-page-content-v1","state":"NEW","page_identity":"b"*64,"content_sha256":"c"*64},
                 link_preview_truncated=False,snapshots=[{"visible_text":"Actual listing text fixture",
                 "text_truncated":False,"preview_truncated":False,"pagination_controls":[]}])
        bundle=dict(scope,source_id="e",classification="UNVERIFIED_PUBLIC_PAGE_EVIDENCE",
                    editorial_review_complete=False,additional_discovered_links_not_prefetched=0,
                    prefetch_finished_at=now.isoformat(),observations=[row])
        def dispatch():
            q=plan(draft,registry,now=now)
            r={"queue":q,"action":"RESUME","planned_publication":"2026-12-20T09:00:00+01:00"}
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now,
                                 evidence_bundles={"e":(bundle,1200)})
        d=dispatch()
        self.assertEqual([x["source_id"] for x in d["jobs"]],["e","a","b"])
        self.assertEqual(d["jobs"][0]["public_evidence_hint"]["bundle_bytes"],1200)
        self.assertEqual(d["jobs"][0]["page_change_hint"]["pages"][0]["state"],"NEW")
        self.assertEqual(d["reviewed_count"],0)
        self.assertEqual(d["pending_count"],5)
        draft["research_coverage"]["checkpoint_receipts"]={"one":{"source_id":"c"},"two":{"source_id":"c"}}
        self.assertEqual([x["source_id"] for x in dispatch()["jobs"]],["e","a","b"])
        # Two receipts are not two closures: below the minimum, put ready
        # evidence first even on the ordinary rotation turn. Once the
        # publication threshold is actually met, the ordinary lane can lead.
        q=plan(draft,registry,now=now)
        q["publication_minimum_met"]=True
        rotated=make_dispatch({"queue":q,"action":"RESUME","planned_publication":"2026-12-20T09:00:00+01:00"},draft,json.dumps(draft).encode(),{},registry,now,evidence_bundles={"e":(bundle,1200)})
        self.assertEqual([x["source_id"] for x in rotated["jobs"]],["a","e","b"])
        self.assertEqual(rotated["reviewed_count"],0)
        self.assertEqual(rotated["pending_count"],5)
        q=plan(draft,registry,now=now)
        entry=next(x for x in q["pending_sources"] if x["source_id"]=="e")
        for changed in (dict(bundle,window_end="2027-01-03"),dict(bundle,additional_discovered_links_not_prefetched=1),
                        dict(bundle,editorial_review_complete=True),
                        dict(bundle,prefetch_finished_at=(now-timedelta(hours=25)).isoformat()),
                        dict(bundle,observations=[dict(row,status="failed")]),
                        dict(bundle,observations=[dict(row,link_preview_truncated=True)]),
                        dict(bundle,observations=[dict(row,observed_at=(now-timedelta(hours=25)).isoformat())]),
                        dict(bundle,observations=[dict(row,snapshots=[dict(row["snapshots"][0],pagination_controls=[{"text":"Next"}])])])):
            self.assertIsNone(evidence_hint(changed,1200,entry,q,now))
        self.assertIsNone(evidence_hint(bundle,1200,dict(entry,discovery_urls=[url,"https://e.example/other"]),q,now))
        self.assertIsNone(evidence_hint(bundle,1200,dict(entry,resume_hint={"unresolved_relevant_leads":["https://e.example/missing"]}),q,now))
        # Replaying the Issue009 Kaprifol pattern: all captured URLs are
        # already examined and a fresh capture of an undated homepage
        # cannot establish that the saved obstacle is resolved.
        prior = {"listing_pages":[url], "leads":[]}
        blocked = dict(entry, last_obstacle="No independently dated current programme",
                       prior_index_check=prior,
                       resume_hint={"unresolved_relevant_leads":[]})
        self.assertIsNone(evidence_hint(bundle,1200,blocked,q,now))
        # A newly captured, previously unexamined relevant detail is still
        # eligible for priority, even for an existing partial.
        detail = "https://e.example/new-event"
        detail_row = dict(row, url=detail, kind="detail")
        self.assertIsNotNone(evidence_hint(dict(bundle,observations=[row,detail_row]),
                                           1500,blocked,q,now))
        # A skipped priority hint must not remove the pending source.
        draft["review_progress"] = {"index_checks":{"e":dict(scope,
            checked_at=now.isoformat(),listing_pages=[url],leads=[],
            unresolved_relevant_leads=[])},
            "attempts":{"e":{"count":1,"last_obstacle":"No independently dated current programme"}}}
        q=plan(draft,registry,now=now)
        self.assertIn("e",q["remaining_review_ids"])
        self.assertFalse(any(j["source_id"]=="e" and j.get("public_evidence_hint")
                             for j in dispatch()["jobs"]))
        del draft["review_progress"]
        bundle["additional_discovered_links_not_prefetched"]=1
        self.assertNotIn("e",[x["source_id"] for x in dispatch()["jobs"]])

    def test_all_aggregator_dispatch_preserves_organizer_closure_opportunity(self):
        now=datetime.fromisoformat("2026-12-19T12:00:00+00:00")
        registry={"sources":[dict(id=k, official_calendar_url=f"https://{k}.example/events",
                                  source_type="aggregator" if k.startswith("agg") else "organizer")
                             for k in ("agg1","agg2","agg3","venue","fallback")]}
        registry["sources"][-1]["research_tier"]="fallback"
        draft={"issue_number":"009","window_start":"2026-12-20","window_end":"2027-01-02",
               "research_coverage":{"source_scans":[],"eligible_verified_events":[]},
               "calendar_only_events":[]}
        q=plan(draft,registry,now=now)
        r={"queue":q,"action":"RESUME","planned_publication":"2026-12-20T09:00:00+01:00"}
        def dispatch():
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)
        d=dispatch()
        self.assertEqual([x["source_id"] for x in d["jobs"]],["venue","agg1","agg2"])
        self.assertEqual(d["reviewed_count"],0)
        self.assertEqual(d["pending_count"],5)
        self.assertEqual(set(q["remaining_review_ids"]),{"agg1","agg2","agg3","venue","fallback"})
        # The organizer slot must not be used to retry a known conflict.
        venue=next(x for x in q["pending_sources"] if x["source_id"]=="venue")
        venue["last_obstacle"]="Unresolved official facts"
        self.assertEqual([x["source_id"] for x in dispatch()["jobs"]],["agg1","agg2","agg3"])
        venue["last_obstacle"]=None
        # Above the operational milestone, ordinary rotation resumes.
        q["operational_milestone_met"]=True
        self.assertEqual([x["source_id"] for x in dispatch()["jobs"]],["agg1","agg2","agg3"])

    def test_partial_event_promotion_keeps_closure_and_discovery_without_counting_review(self):
        now=datetime.fromisoformat("2026-12-20T12:00:00+01:00")
        listing="https://e.example/events"
        url="https://e.example/exhibition"
        path="research/checkpoints/009-2026-12-20-to-2027-01-02/e/partial.json"
        registry={"sources":[dict(id=k, official_calendar_url=f"https://{k}.example/events",
                                  source_type="organizer") for k in ("a","b","c","d","e")]}
        partial={"source_id":"e","checkpoint_id":path,"checked_at":now.isoformat(),
                 "candidate_urls":[listing,url]}
        index={"window_start":"2026-12-20","window_end":"2027-01-02",
               "checked_at":now.isoformat(),"listing_pages":[listing],
               "unresolved_relevant_leads":[],
               "leads":[{"url":url,"checked_at":now.isoformat(),"finding":"Individually dated exhibition detail"}]}
        coverage={"source_scans":[],"eligible_verified_events":[],
                  "partial_reviews":[partial],
                  "checkpoint_receipts":{path:{"source_id":"e","sha256":"a"*64,"checked_at":now.isoformat()}}}
        draft={"issue_number":"009","window_start":"2026-12-20","window_end":"2027-01-02",
               "research_coverage":coverage,"review_progress":{"index_checks":{"e":index}},
               "calendar_only_events":[]}
        def dispatch():
            q=plan(draft,registry,now=now)
            r={"queue":q,"action":"RESUME","planned_publication":"2026-12-20T09:00:00+01:00"}
            return make_dispatch(r,draft,json.dumps(draft).encode(),{},registry,now)
        d=dispatch()
        promoted=[j for j in d["jobs"] if j["event_promotion_hint"]]
        self.assertEqual(len(promoted),1)
        self.assertEqual(promoted[0]["first_page_url"],url)
        self.assertEqual(promoted[0]["event_promotion_hint"]["checkpoint_path"],path)
        self.assertEqual(len({j["source_id"] for j in d["jobs"]}),3)
        self.assertEqual(d["reviewed_count"],0)
        self.assertEqual(d["ranking"]["pool_count"],0)
        self.assertEqual(d["pending_count"],5)
        index["unresolved_relevant_leads"]=[url]
        self.assertFalse(any(j["event_promotion_hint"] for j in dispatch()["jobs"]))
        index["unresolved_relevant_leads"]=[]
        coverage["eligible_verified_events"]=[{"source_id":"e","url":url,"title":"Exhibition","verification_status":"verified_eligible"}]
        self.assertFalse(any(j["event_promotion_hint"] for j in dispatch()["jobs"]))
        coverage["eligible_verified_events"]=[]
        partial["checked_at"]=(now-timedelta(hours=73)).isoformat()
        self.assertFalse(any(j["event_promotion_hint"] for j in dispatch()["jobs"]))
        partial["checked_at"]=now.isoformat()
        registry["sources"][-1]["source_type"]="aggregator"
        self.assertFalse(any(j["event_promotion_hint"] for j in dispatch()["jobs"]))

    def test_release_cutoff_uses_stockholm_time_across_dst(self):
        spring = datetime.fromisoformat("2027-03-28T09:00:00+02:00")
        fall = datetime.fromisoformat("2027-10-31T09:00:00+01:00")
        self.assertEqual(release_cutoff(spring).isoformat(), "2027-03-27T18:00:00+01:00")
        self.assertEqual(release_cutoff(fall).isoformat(), "2027-10-30T18:00:00+02:00")

    def test_release_priority_switch_preserves_pending_and_minimum(self):
        from unittest.mock import patch
        release = "2026-12-20T09:00:00+01:00"
        registry = {"sources": [{"id": "a", "official_calendar_url": "https://a.example/events"}]}
        draft = {"issue_number": "009", "window_start": "2026-12-20", "window_end": "2027-01-02",
                 "research_coverage": {"source_scans": [], "eligible_verified_events": []}}
        def dispatch(at, minimum):
            now = datetime.fromisoformat(at)
            r = {"queue": plan(draft, registry, now=now), "action": "RESUME", "planned_publication": release}
            planning = {"reviewed_count": 18 if minimum else 17, "registered_count": 43,
                        "ready_for_source_coverage": minimum}
            with patch("editorial_dispatch.source_audit", return_value=planning):
                return make_dispatch(r, draft, json.dumps(draft).encode(), {}, registry, now)
        before = dispatch("2026-12-19T17:59:59+01:00", True)
        after = dispatch("2026-12-19T18:00:00+01:00", True)
        below = dispatch("2026-12-19T18:00:00+01:00", False)
        self.assertEqual(before["execution_mode"], "RESEARCH")
        self.assertTrue(before["jobs"])
        self.assertEqual(after["execution_mode"], "RELEASE_READINESS")
        self.assertEqual(after["jobs"], [])
        self.assertEqual(after["pending_count"], before["pending_count"])
        self.assertTrue(after["publication_minimum_met"])
        self.assertEqual(below["execution_mode"], "RESEARCH")
        self.assertTrue(below["jobs"])
        self.assertFalse(below["publication_minimum_met"])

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
        self.assertEqual(d["operational_review_milestone"],4)
        self.assertEqual(d["reviews_to_milestone"],4)
        self.assertEqual(d["research_stage"],"REVIEW")
        self.assertEqual(d["target_reviewed_count"],4)
        self.assertFalse(d["publication_minimum_met"])
        self.assertFalse(d["pool_audit_ok"])
        self.assertEqual(len(d["draft_blob_sha"]),40)

if __name__=="__main__":
    unittest.main()
