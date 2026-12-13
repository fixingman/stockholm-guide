import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from editorial_evidence import (ROOT, load_scope, scope_dir, targets, selected_candidates,
    persist, read_record, records_for, reusable, choose_jobs, host, component, read_json,
    MAX_TEXT_PREVIEW, allowed, category_targets, editorial_date_hint,
    discover_support_links, support_targets, support_capture_ready)

AT=datetime(2026,12,10,20,0,tzinfo=timezone.utc)
SCOPE={"action":"RESUME","target_issue":"008","draft_issue":"008","window_start":"2026-12-13",
       "window_end":"2026-12-26","preparation_opens_at":"2026-12-10T09:00:00+01:00",
       "active_until":"2026-12-14T00:00:00+01:00","draft_blob_sha":"fixture-blob"}
ROW={"issue_number":"008","window_start":"2026-12-13","window_end":"2026-12-26"}
JOB={"source_id":"fixture","official_url":"https://example.com/events","discovery_urls":["https://example.com/events"],
     "remaining_urls":["https://example.com/event/one","https://other.example.org/unapproved"]}
class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.folder=self.root/scope_dir(SCOPE)/"fixture"
    def put(self,path,value):
        dest=self.root/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps(value))
    def record(self,url=None,status="captured",at=AT):
        return dict(ROW,source_id="fixture",url=url or "https://example.com/events",kind="listing",
                    observed_at=at.isoformat(),status=status,coverage_complete=False,
                    classification="UNVERIFIED_PUBLIC_PAGE_EVIDENCE",
                    snapshots=[{"visible_text":"a"*(MAX_TEXT_PREVIEW+1),"text_truncated":False,"url":"https://example.com/events"}],
                    candidate_links=[{"url":"https://example.com/event/2026-12-19","label":"19 Dec"}],
                    support_links=[])
    def test_scope_and_blob_mismatch(self):
        self.put("research/editorial-scope.json",SCOPE)
        self.put("research/editorial-dispatch.json",dict(ROW,draft_blob_sha="fixture-blob",jobs=[JOB]))
        self.put("research/editorial-work-queue.json",{"queue":dict(ROW,reviewed_ids=[])})
        self.put("issues/next-draft.json",ROW)
        self.assertIsNotNone(load_scope(self.root,AT,"fixture-blob"))
        self.assertIsNone(load_scope(self.root,AT-timedelta(days=1),"fixture-blob"))
        with self.assertRaises(ValueError):
            load_scope(self.root,AT,"wrong-blob")
        self.put("research/editorial-dispatch.json",dict(ROW,window_end="2026-12-25",draft_blob_sha="fixture-blob"))
        with self.assertRaises(ValueError):
            load_scope(self.root,AT,"fixture-blob")
    def test_targets_and_url_safety(self):
        rows,hosts=targets(JOB)
        self.assertEqual(rows,[("https://example.com/events","listing"),("https://example.com/event/one","detail")])
        self.assertEqual(hosts,{"example.com"})
        self.assertEqual(host("https://www.example.com/a"),"example.com")
        for url in ["http://example.com/","https://127.0.0.1/","https://example.com:8443/","https://x.local/","https://u:p@example.com/"]:
            self.assertIsNone(host(url),url)
        with self.assertRaises(ValueError):
            component("../escape")
    def test_immutable_resume_and_preview(self):
        latest={}
        record=self.record()
        path=persist(self.root,self.folder,SCOPE,"fixture",latest,record,push=False)
        self.assertEqual(read_record(path),record)
        self.assertEqual(records_for(self.folder)[record["url"]][1],record)
        self.assertTrue(reusable(record,AT+timedelta(hours=5)))
        self.assertFalse(reusable(record,AT+timedelta(hours=6)))
        self.assertFalse(reusable(record,AT-timedelta(seconds=1)))
        bundle=read_json(self.folder/"bundle.json")
        self.assertFalse(bundle["editorial_review_complete"])
        self.assertTrue(bundle["observations"][0]["snapshots"][0]["preview_truncated"])
        self.assertEqual(len(bundle["observations"][0]["snapshots"][0]["visible_text"]),MAX_TEXT_PREVIEW)
        self.assertFalse(read_record(path)["snapshots"][0]["text_truncated"])
        with self.assertRaises(FileExistsError):
            persist(self.root,self.folder,SCOPE,"fixture",latest,record,push=False)
        path.write_text(path.read_text().replace("captured","edited"))
        with self.assertRaises(ValueError):
            read_record(path)
    def test_failed_attempt_does_not_count_and_retries(self):
        record=self.record(status="failed")
        self.assertTrue(reusable(record,AT+timedelta(minutes=30)))
        self.assertFalse(reusable(record,AT+timedelta(hours=1)))
        path=persist(self.root,self.folder,SCOPE,"fixture",{},record,push=False)
        self.assertFalse(read_record(path)["coverage_complete"])
    def test_dynamic_candidates_only_official_and_bounded(self):
        record=self.record()
        record["candidate_links"] += [{"url":"https://example.com/event/2027-01-19","label":"later"},
                                      {"url":"https://other.example.org/event/2026-12-19","label":"outside host"},
                                      {"url":"https://example.com/events","label":"listing"}]
        base,hosts=targets(JOB)
        candidates,omitted=selected_candidates([record],base,hosts,date(2026,12,13),date(2026,12,26),1)
        self.assertEqual(candidates,[("https://example.com/event/2026-12-19","detail")])
        self.assertEqual(omitted,1)
    def test_resume_nattljud_actual_saved_candidate_order(self):
        # Minimal exact slice of immutable observation
        # d03116a0142dc86037f8beb9607e8318667f79588405761c79fb02ea08db3394
        # evidence commit 7d626c8d46ed1308010bfa5fc3a2cd7ea503bbde,
        # 12 December 2026 16:02 UTC. First six were all captured.
        rows = [
            ("https://nattljud.se/en/event/eken-marknad-christmas-market-f-rbindelsehallen-2026-12-13", "Eken Marknad - Christmas Market FÖRBINDELSEHALLEN · SLAKTHUSOMRÅDET"),
            ("https://nattljud.se/en/event/lucia-concert-with-vocalhouse-kungstr-dg-rden-2026-12-13", "KU Lucia Concert with VocalHouse KUNGSTRÄDGÅRDEN"),
            ("https://nattljud.se/en/event/lucia-concert-feat-vocalhouse-kungstr-dg-rden-2026-12-13", "KU Lucia Concert feat. VocalHouse KUNGSTRÄDGÅRDEN"),
            ("https://nattljud.se/en/event/folk-music-and-dance-skeppsholmens-folkh-gskola-f-reningen-folkmusikhuset-2026-12-13", "SF Folk Music and Dance SKEPPSHOLMENS FOLKHÖGSKOLA/FÖRENINGEN FOLKMUSIKHUSET"),
            ("https://nattljud.se/en/event/the-organ-hangout-live-at-stampen-free-entry-doors-17-00-show-19-00-stampen-2026-12-13", "The Organ Hangout — Live at Stampen · Free Entry Doors 17:00 · Show 19:00 STAMPEN · GAMLA STAN fr. 0 kr"),
            ("https://nattljud.se/en/event/lucia-berns-2026-12-13", "07:00 Lucia BERNS · NORRMALM"),
            ("https://nattljud.se/en/event/advent-i-viken-vintervikens-tr-dg-rd-2026-12-13", "09:00 VT ADVENT i Viken VINTERVIKENS TRÄDGÅRD · ASPUDDEN"),
            ("https://nattljud.se/en/event/a-christmas-carol-folkoperan-2026-12-13", "12:00 FO A Christmas Carol FOLKOPERAN · SÖDERMALM"),
            ("https://nattljud.se/en/event/familjekonsert-jul-sing-along-konserthuset-2026-12-13", "14:00 CLASSICAL Familjekonsert – Jul-sing-along KONSERTHUSET · NORRMALM"),
            ("https://nattljud.se/en/event/ritsch-ratsch-p-vasan-vasateatern-2026-12-13", "15:00 VA RITSCH RATSCH på Vasan VASATEATERN · NORRMALM"),
            ("https://nattljud.se/en/event/luciakonsert-storkyrkans-kammark-r-storkyrkan-2026-12-13", "15:00 Luciakonsert (Storkyrkans Kammarkör) STORKYRKAN · GAMLA STAN"),
            ("https://nattljud.se/en/event/luciakonsert-s-t-matteus-kyrka-2026-12-13", "15:30 SM Luciakonsert S:T MATTEUS KYRKA · VASASTAN"),
        ]
        listing = self.record(url="https://nattljud.se/en")
        listing["source_id"] = "nattljud"
        listing["candidate_links"] = [{"url":u, "label":label} for u,label in rows]
        base = [(listing["url"], "listing")]
        hosts = {"nattljud.se"}
        start, end = date(2026,12,13), date(2026,12,26)
        first, omitted = selected_candidates([listing], base, hosts, start, end, 6)
        self.assertEqual(first, [(u, "detail") for u,_ in rows[:6]])
        self.assertEqual(omitted, 6)
        prior = [self.record(url=u) | {"kind":"detail", "source_id":"nattljud"} for u,_ in rows[:6]]
        second, omitted = selected_candidates([listing, *prior], base, hosts, start, end, 6)
        self.assertEqual(second, [(u, "detail") for u,_ in rows[6:]])
        self.assertEqual(omitted, 0)
        self.assertEqual(len(listing["candidate_links"]), 12)
        self.assertTrue(all(not r["coverage_complete"] for r in prior))

    def test_resume_detail_cache_and_retry_cooldown(self):
        listing = self.record()
        urls = [f"https://example.com/event/2026-12-{day}" for day in (13,14,15,16,17)]
        listing["candidate_links"] = [{"url":u,"label":"Event"} for u in urls]
        rows = [listing,
                self.record(url=urls[0], at=AT-timedelta(hours=2)) | {"kind":"detail"},
                self.record(url=urls[1], status="failed", at=AT-timedelta(minutes=30)) | {"kind":"detail"},
                self.record(url=urls[2], at=AT-timedelta(hours=6)) | {"kind":"detail"},
                self.record(url=urls[3], status="failed", at=AT-timedelta(hours=1)) | {"kind":"detail"}]
        fresh = [r for r in rows if reusable(r, AT)]
        base, hosts = targets(JOB)
        selected, omitted = selected_candidates(fresh, base, hosts, date(2026,12,13),date(2026,12,26),2)
        self.assertEqual(selected, [(urls[2],"detail"),(urls[3],"detail")])
        self.assertEqual(omitted,1)
        selected, omitted = selected_candidates(fresh, base, hosts,date(2026,12,13),date(2026,12,26),3)
        self.assertEqual(selected, [(u,"detail") for u in urls[2:]])
        self.assertEqual(omitted,0)
        self.assertEqual(rows[2]["status"],"failed")

    def test_exclude_private_navigation_and_expand_programme_categories(self):
        record=self.record()
        record["candidate_links"]=[
            {"url":"https://example.com/mina-favourite-events","label":"Favorite events"},
            {"url":"https://example.com/kalender/","label":"Calendar"},
            {"url":"https://example.com/kalender","label":"Calendar duplicate"},
            {"url":"https://example.com/exhibitions","label":"Exhibitions"},
            {"url":"https://example.com/event/one","label":"Detail"},
        ]
        base,hosts=targets(JOB)
        self.assertFalse(allowed("https://example.com/mina-favourite-events",hosts))
        self.assertFalse(allowed("https://example.com/my-bookings",hosts))
        self.assertTrue(allowed("https://example.com/events/one",hosts))
        categories,omitted=category_targets([record],base,hosts,1)
        self.assertEqual(categories,[("https://example.com/kalender/","listing")])
        self.assertEqual(omitted,1)
        selected,_=selected_candidates([record],base+categories,hosts,date(2026,12,13),date(2026,12,26),10)
        self.assertNotIn(("https://example.com/mina-favourite-events","detail"),selected)
        self.assertNotIn(("https://example.com/kalender","detail"),selected)

    def test_cinemateket_stockholm_saved_navigation_does_not_consume_budgets(self):
        # Actual candidate links in raw observation 209518740ab9416c7193fc384deb071b0c112196dff04977c75ddb4f73673229
        # (13 December 2026 18:40 UTC); exact minimal subset in original order.
        root = "https://www.filminstitutet.se"
        path = "/sv/se-och-samtala-om-film/"
        programme = root + path + "cinemateket-stockholm/program/"
        other_cities = [root + path + "Cinemateket-Goteborg/program/",
                        root + path + "Cinemateket-Malmo/program/"]
        funding = root + "/sv/sok-stod/produktionsstod/ovriga-stod/publikrelaterat-stod-prs22/"
        archive = root + "/sv/fa-kunskap-om-film/ta-del-av-filmsamlingarna/utstallningar/"
        library = root + "/sv/fa-kunskap-om-film/biblioteket/besok-oss/"
        film = root + path + "cinemateket-stockholm/filmer/?filmId=5741&cityId=1"
        theme = root + path + "cinemateket-stockholm/cinemateket-ht-2026-stadens-ljus/"
        tickets = root + path + "cinemateket-stockholm/biljetter-och-formanskort/"
        unknown = root + path + "filmrummet/"
        rows = [(funding, "Stöd till filmprojekt baserat på bruttobiljettintäkter - PRS"),
                (archive, "Utställningar"), (tickets, "Biljetter och förmånskort"),
                (theme, "Cinemateket HT 2026: Stadens ljus"),
                (other_cities[0], "Program: Tema Stadens ljus"),
                (other_cities[1], "Program: Hösten 2026"),
                (unknown, "Filmrummet"),
                (film, "Vallfarten till Kevlaar, Ivan Hedqvist tis 26/1 kl. 18:00 Filmhuset - Bio Victor …")]
        listing = self.record(url=programme) | {"source_id": "cinemateket-stockholm",
            "candidate_links": [{"url":u, "label":label} for u,label in rows],
            "support_links": [{"url":library, "label":"Besök biblioteket"}]}
        hosts = {"filminstitutet.se"}
        base = [(programme,"listing")]
        self.assertEqual(category_targets([listing],base,hosts), ([],0))
        self.assertEqual(support_targets([listing],base,hosts), ([],0))
        details, omitted = selected_candidates([listing],base,hosts,date(2026,12,13),date(2026,12,26),1)
        self.assertEqual(details,[(film,"detail")])
        self.assertEqual(omitted,3)
        details, omitted = selected_candidates([listing],base,hosts,date(2026,12,13),date(2026,12,26),6)
        self.assertEqual({u for u,_ in details},{film,theme,tickets,unknown})
        self.assertEqual(omitted,0)
        # Raw observations remain untouched; an explicit worker-requested page
        # remains fetchable, and unrelated navigation for another source is unchanged.
        self.assertEqual(len(listing["candidate_links"]),len(rows))
        self.assertEqual(targets({"source_id":"cinemateket-stockholm",
            "discovery_urls":[programme], "remaining_urls":[funding]})[0],
            [(programme,"listing"),(funding,"detail")])
        generic = listing | {"source_id":"different-source"}
        self.assertEqual(len(category_targets([generic],base,hosts)[0]),3)
        self.assertEqual(support_targets([generic],base,hosts)[0],[(library,"detail")])

    def test_month_name_dates_prioritize_not_exclude(self):
        start,end=date(2026,12,13),date(2026,12,26)
        self.assertEqual(editorial_date_hint("https://example.com/event/a","9 DEC - 13 DEC",start,end),"in_window_token")
        self.assertEqual(editorial_date_hint("https://example.com/event/b","10 dec",start,end),"outside_window_token")
        self.assertEqual(editorial_date_hint("https://example.com/event/c","December 19",start,end),"in_window_token")
        self.assertEqual(editorial_date_hint("https://example.com/event/d","Unknown dates",start,end),"unknown")
        record=self.record()
        record["candidate_links"]=[
            {"url":"https://example.com/event/a","label":"10 DEC"},
            {"url":"https://example.com/event/b","label":"9 DEC - 13 DEC"},
        ]
        base,hosts=targets(JOB)
        selected,omitted=selected_candidates([record],base,hosts,start,end,1)
        self.assertEqual(selected,[("https://example.com/event/b","detail")])
        self.assertEqual(omitted,1)

    def test_visitor_pages_have_independent_budget_and_stay_public(self):
        record = self.record()
        base, hosts = targets(JOB)
        anchors = [
            ("/visit", "Visit"),
            ("/special/index-is-closed-19-december-2026-6-january-2027", "Index is closed 19 December"),
            ("/opening-hours", "Opening hours"),
            ("/visit#access", "Visit"),
            ("/event/2026-12-19", "19 Dec"),
            ("/images/2026-event.jpg", "2026 exhibition"),
            ("https://other.example.org/visit", "Visit"),
            ("/account/tickets", "Tickets"),
        ]
        record["support_links"] = discover_support_links(
            "https://example.com/events", anchors, hosts)
        support, omitted = support_targets([record], base, hosts, cap=2)
        self.assertEqual(support, [
            ("https://example.com/special/index-is-closed-19-december-2026-6-january-2027", "detail"),
            ("https://example.com/visit", "detail")])
        self.assertEqual(omitted, 1)
        self.assertEqual(len(record["support_links"]), 3)
        record["candidate_links"].append({"url": "https://example.com/images/2026-event.jpg", "label": "19 Dec"})
        selected, omitted = selected_candidates(
            [record], base+support, hosts, date(2026,12,13), date(2026,12,26), cap=1)
        self.assertEqual(selected, [("https://example.com/event/2026-12-19","detail")])
        self.assertEqual(omitted, 0)
        self.assertFalse(allowed("https://example.com/images/2026-event.jpg",hosts))

    def test_old_listing_metadata_refresh_is_bounded_and_failures_reused(self):
        from editorial_evidence import write_bundle
        latest = {}
        for url, kind in targets(JOB)[0]:
            r = self.record(url=url)
            r["kind"] = kind
            r.pop("support_links")
            persist(self.root, self.folder, SCOPE, "fixture", latest, r, push=False)
        write_bundle(self.root, self.folder, SCOPE, "fixture", latest, AT.isoformat(), 0)
        self.assertTrue(support_capture_ready(self.record(), "listing"))
        legacy = self.record()
        legacy.pop("support_links")
        self.assertFalse(support_capture_ready(legacy, "listing"))
        self.assertTrue(support_capture_ready(legacy, "detail"))
        self.assertTrue(support_capture_ready(legacy | {"status":"failed"}, "listing"))
        queue = {"reviewed_ids":[], "next_sources":[JOB]}
        chosen = choose_jobs({"jobs":[JOB]},queue,self.root/scope_dir(SCOPE),AT,1)
        self.assertEqual([x["source_id"] for x in chosen],["fixture"])

    def test_rotates_completed_and_fresh_sources(self):
        from editorial_evidence import write_bundle
        latest={}
        for url,kind in targets(JOB)[0]:
            r=self.record(url=url)
            r["kind"]=kind
            persist(self.root,self.folder,SCOPE,"fixture",latest,r,push=False)
        write_bundle(self.root,self.folder,SCOPE,"fixture",latest,AT.isoformat(),0)
        second={"source_id":"second","discovery_urls":["https://second.example.org/"]}
        third={"source_id":"third","discovery_urls":["https://third.example.org/"]}
        repair=dict(third,job_type="repair_saved_closure")
        dispatch={"jobs":[JOB,repair]}
        queue={"reviewed_ids":["second"],"next_sources":[JOB,second,third,{"source_id":"fourth","discovery_urls":["https://fourth.example.org/"]}]}
        jobs=choose_jobs(dispatch,queue,self.root/scope_dir(SCOPE),AT,6)
        self.assertEqual([x["source_id"] for x in jobs],["fourth"])
        self.assertEqual(choose_jobs(dispatch,queue,self.root/scope_dir(SCOPE),AT+timedelta(hours=5),1)[0]["source_id"],"fixture")
        missing=dict(JOB,remaining_urls=["https://example.com/event/new"])
        self.assertEqual(choose_jobs({"jobs":[missing]},queue,self.root/scope_dir(SCOPE),AT,1)[0]["source_id"],"fixture")


    def test_cinema_association_prioritizes_dated_screenings_without_exclusion(self):
        from cinema_screening_evidence import URL
        old="https://biofagelbla.se/movie/old/?showtime=1"
        current="https://biofagelbla.se/movie/current/?showtime=2"
        other="https://biofagelbla.se/movie/unknown/?showtime=3"
        record=self.record(url=URL)
        record["source_id"]="bio-fagel-bla"
        record["candidate_links"]=[{"url":u,"label":"Biljetter"} for u in (old,other,current)]
        self.assertFalse(support_capture_ready(record,"listing"))
        record["screening_association"]={"status":"associated","mappings":[
            {"url":old,"date":"2026-12-12","title_time":"Old 10:00","heading":"Lördag, 12th December"},
            {"url":current,"date":"2026-12-13","title_time":"Current 10:00","heading":"Söndag, 13th December"}]}
        self.assertTrue(support_capture_ready(record,"listing"))
        selected, omitted=selected_candidates([record],[(URL,"listing")],{"biofagelbla.se"},date(2026,12,13),date(2026,12,26),1)
        self.assertEqual(selected,[(current,"detail")])
        self.assertEqual(omitted,2)
        selected, omitted=selected_candidates([record],[(URL,"listing")],{"biofagelbla.se"},date(2026,12,13),date(2026,12,26),3)
        self.assertEqual({u for u,_ in selected},{old,current,other})
        self.assertEqual(omitted,0)
        record["screening_association"]["status"]="unresolved"
        self.assertEqual(len(selected_candidates([record],[(URL,"listing")],{"biofagelbla.se"},date(2026,12,13),date(2026,12,26),3)[0]),3)
        record["screening_association"]["status"]="associated"
        persist(self.root,self.folder,SCOPE,"bio-fagel-bla",{},record,push=False)
        summary=read_json(self.folder/"bundle.json")["observations"][0]["screening_association"]
        self.assertEqual(summary["in_window_count"],1)
        self.assertEqual(summary["in_window_preview"][0]["url"],current)
        self.assertNotIn("mappings",summary)
        self.assertFalse(read_json(self.folder/"bundle.json")["editorial_review_complete"])

    def test_cinema_dom_reconciliation_and_ambiguity(self):
        from cinema_screening_evidence import validate
        url="https://biofagelbla.se/movie/current/?showtime=2"
        heading="Söndag, 13th December"
        row="CURRENT 10:00\nBiljetter"
        text="Alla datum\n2026-12-13\n"+heading+"\n"+row+"\nBIO FÅGEL BLÅ\nSkeppargatan"
        raw={"visible_text":text,"pagination_controls":[],"anchors":[{"url":url,"row":{"title_time":"CURRENT 10:00","text":row},"group":{"heading":heading,"links":[url],"depth":3}}]}
        result=validate(raw)
        self.assertEqual(result["status"],"associated")
        self.assertEqual(result["mappings"][0]["date"],"2026-12-13")
        result=validate(raw | {"anchors":[]})
        self.assertEqual(result["status"],"unresolved")
        self.assertEqual(result["mappings"],[])
        with self.assertRaises(ValueError):
            validate(raw | {"pagination_controls":["next"]})
        with self.assertRaises(ValueError):
            validate(raw | {"visible_text":text.replace("2026-12-13","2027-12-13")})


    def test_associated_screenings_do_not_consume_support_budget(self):
        from cinema_screening_evidence import URL
        old="https://biofagelbla.se/movie/old/?showtime=1"
        current="https://biofagelbla.se/movie/current/?showtime=2"
        tickets="https://biofagelbla.se/tickets"
        record=self.record(url=URL)
        record["source_id"]="bio-fagel-bla"
        record["candidate_links"]=[{"url":u,"label":"Biljetter"} for u in (old,current)]
        record["support_links"]=[{"url":u,"label":"Biljetter"} for u in (old,current,tickets)]
        record["screening_association"]={"status":"associated","mappings":[
            {"url":old,"date":"2026-12-12","title_time":"Old 10:00","heading":"Lördag, 12th December"},
            {"url":current,"date":"2026-12-13","title_time":"Current 10:00","heading":"Söndag, 13th December"}]}
        hosts={"biofagelbla.se"}
        base=[(URL,"listing")]
        self.assertEqual(support_targets([record],base,hosts,1), ([(tickets,"detail")],0))
        selected,omitted=selected_candidates([record],base+[(tickets,"detail")],hosts,date(2026,12,13),date(2026,12,26),1)
        self.assertEqual(selected,[(current,"detail")])
        self.assertEqual(omitted,1)
        record["screening_association"]["status"]="unresolved"
        self.assertEqual(support_targets([record],base,hosts,3)[0],[(old,"detail"),(current,"detail"),(tickets,"detail")])
        self.assertEqual(len(record["candidate_links"]),2)
        record["source_id"]="fixture"
        record["screening_association"]["status"]="associated"
        self.assertEqual(len(support_targets([record],base,hosts,3)[0]),3)

    def test_support_preview_bounded_without_editing_raw_observation(self):
        record=self.record()
        record["support_links"]=[{"url":f"https://example.com/visit/{i}","label":"Visit"} for i in range(68)]
        path=persist(self.root,self.folder,SCOPE,"fixture",{},record,push=False)
        row=read_json(self.folder/"bundle.json")["observations"][0]
        self.assertEqual(len(row["support_links"]),35)
        self.assertTrue(row["support_link_preview_truncated"])
        self.assertEqual(len(read_record(path)["support_links"]),68)
        self.assertTrue(support_capture_ready(row,"listing"))

if __name__=="__main__":
    unittest.main()
