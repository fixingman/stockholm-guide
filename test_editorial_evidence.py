import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from editorial_evidence import (ROOT, load_scope, scope_dir, targets, selected_candidates,
    persist, read_record, records_for, reusable, choose_jobs, host, component, read_json,
    MAX_TEXT_PREVIEW, allowed, category_targets, editorial_date_hint,
    discover_support_links, support_targets, support_capture_ready, content_fingerprint, annotate_change, digest, encode)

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
    def comparable(self, at=AT, **kwargs):
        row=self.record(at=at)
        row["snapshots"]=[{"url":row["url"], "visible_text":"Concert 19 Dec 19:00; 150 SEK",
                           "text_truncated":False,"pagination_controls":[],"captured_at":at.isoformat()}]
        row.update(kwargs)
        return row

    def test_change_detection_ignores_fetch_timestamp_but_not_event_facts(self):
        old=self.comparable()
        latest={}
        path=persist(self.root,self.folder,SCOPE,"fixture",latest,old,push=False)
        new=self.comparable(AT+timedelta(hours=7))
        changed=annotate_change(self.root,self.folder,SCOPE,"fixture",new,latest)["content_change"]
        self.assertEqual(changed["state"],"UNCHANGED")
        self.assertEqual(changed["baseline"]["raw_path"],str(path.relative_to(self.root)))
        self.assertEqual(changed["baseline"]["raw_record_sha256"],digest(encode(old)))
        self.assertEqual(content_fingerprint(old),content_fingerprint(new))
        for fact in ("Concert 19 Dec 20:00; 150 SEK","Concert 19 Dec 19:00; 200 SEK",
                     "Concert 19 Dec 19:00; sold out", "Cancelled", "Concert 19 Dec 19:00; 150 SEK\nConcert 19 Dec 21:00; 150 SEK"):
            new["snapshots"][0]["visible_text"]=fact
            result=annotate_change(self.root,self.folder,SCOPE,"fixture",new,latest)["content_change"]
            self.assertEqual(result["state"],"CHANGED")
        self.assertFalse(new["coverage_complete"])

    def test_change_detection_tracks_link_delta_preserving_session_links(self):
        old=self.comparable()
        latest={}
        persist(self.root,self.folder,SCOPE,"fixture",latest,old,push=False)
        new=self.comparable(AT+timedelta(hours=7),candidate_links=[
            {"url":"https://example.com/event/session-2","label":"second performance"}])
        result=annotate_change(self.root,self.folder,SCOPE,"fixture",new,latest)["content_change"]
        self.assertEqual(result["state"],"CHANGED")
        self.assertEqual(result["added_leads"],["https://example.com/event/session-2"])
        self.assertEqual(result["missing_leads"],[old["candidate_links"][0]["url"]])
        self.assertEqual(len(new["candidate_links"]),1)

    def test_change_detection_fails_closed_for_partial_failed_or_unknown(self):
        latest={}
        old=self.comparable()
        persist(self.root,self.folder,SCOPE,"fixture",latest,old,push=False)
        for key,value in (("text_truncated",True),("pagination_error","timeout"),
                          ("pagination_controls",[{"text":"Next page"}])):
            new=self.comparable(AT+timedelta(hours=7))
            new["snapshots"][0][key]=value
            self.assertEqual(annotate_change(self.root,self.folder,SCOPE,"fixture",new,latest)["content_change"]["state"],"INCOMPARABLE")
        new=self.comparable(AT+timedelta(hours=7),status="failed")
        self.assertEqual(annotate_change(self.root,self.folder,SCOPE,"fixture",new,latest)["content_change"]["state"],"FETCH_FAILED")
        self.assertFalse(new["coverage_complete"])

    def test_change_detection_reuses_baseline_across_editions_without_new_scope_credit(self):
        old=self.comparable()
        persist(self.root,self.folder,SCOPE,"fixture",{},old,push=False)
        scope=dict(SCOPE,target_issue="009",window_start="2026-12-20",window_end="2027-01-02")
        folder=self.root/scope_dir(scope)/"fixture"
        new=self.comparable(AT+timedelta(days=7),issue_number="009",window_start=scope["window_start"],window_end=scope["window_end"])
        annotated=annotate_change(self.root,folder,scope,"fixture",new,{})
        self.assertEqual(annotated["content_change"]["state"],"UNCHANGED")
        self.assertEqual(annotated["content_change"]["baseline"]["issue_number"],"008")
        self.assertEqual(annotated["observed_at"],new["observed_at"])
        self.assertEqual(annotated["issue_number"],"009")
        self.assertFalse(annotated["coverage_complete"])
        self.assertEqual(new["snapshots"],annotated["snapshots"])
        new["url"]="https://example.com/different"
        self.assertEqual(annotate_change(self.root,folder,scope,"fixture",new,{})["content_change"]["state"],"NEW")

    def test_change_detection_rejects_future_stale_and_corrupt_baseline(self):
        old=self.comparable()
        path=persist(self.root,self.folder,SCOPE,"fixture",{},old,push=False)
        scope=dict(SCOPE,target_issue="009",window_start="2026-12-20",window_end="2027-01-02")
        folder=self.root/scope_dir(scope)/"fixture"
        for at in (AT-timedelta(hours=1),AT+timedelta(days=22)):
            new=self.comparable(at,issue_number="009",window_start=scope["window_start"],window_end=scope["window_end"])
            self.assertEqual(annotate_change(self.root,folder,scope,"fixture",new,{})["content_change"]["state"],"NEW")
        path.write_text(path.read_text().replace("150 SEK","999 SEK"))
        new=self.comparable(AT+timedelta(days=7),issue_number="009",window_start=scope["window_start"],window_end=scope["window_end"])
        self.assertEqual(annotate_change(self.root,folder,scope,"fixture",new,{})["content_change"]["state"],"NEW")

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
    def test_historical_event_hints_use_existing_host_guard(self):
        job=dict(JOB, prior_event_hints=[
            {"url":"https://example.com/old-event","verification":"HISTORICAL_HINT_RECHECK_REQUIRED"},
            {"url":"https://evil.example/old-event","verification":"HISTORICAL_HINT_RECHECK_REQUIRED"},
            {"url":"https://example.com/unsupported","verification":"unknown"}])
        rows,hosts=targets(job)
        self.assertIn(("https://example.com/old-event","detail"),rows)
        self.assertNotIn(("https://evil.example/old-event","detail"),rows)
        self.assertNotIn(("https://example.com/unsupported","detail"),rows)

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

    def test_lumen_actual_complete_year_groups_preserve_advance_leads(self):
        # Actual immutable 11 Dec listing c9441e892ad75e32ceee26305aeb66e371d759a5ac5f0589ef30c4e9a2c08963.
        from editorial_evidence import lumen_listing_selection
        listing = self.record(url="https://lumenproject.se/events/") | json.loads("{\"url\":\"https://lumenproject.se/events/\",\"source_id\":\"lumen-project\",\"status\":\"captured\",\"kind\":\"listing\",\"snapshots\":[{\"url\":\"https://lumenproject.se/events/\",\"visible_text\":\"SKIP TO CONTENT\\nLUMEN PROJECT\\nEVENTS\\nINTERVIEWS\\nGALLERY\\nABOUT\\nEvents\\n2027\\nLUMEN PROJECT / SPRING 28.2\\nUPCOMING\\nSUNDAY, FEBRUARY 28, 2027 · 15:00-21:00 · Eric Ericsonhallen · Stockholm\\n2026\\nLUMEN PROJECT X NORDISKA MUSEET\\n19:00-21:00 · Nordiska museet · Stockholm\\nLUMEN PROJECT / AUTUMN 18.9\\n18:30-21:00 · Markuskyrkan · Stockholm\\nLUMEN PROJECT / SPRING 22.2\\n15:00-21:00 · Eric Ericsonhallen · Stockholm\\n2025\\nLUMEN PROJECT / WINTER 21.12\\n18:00-20:30 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT × HOSOI\\n17:00-20:00 · Hosoi · Stockholm\\nLUMEN PROJECT / SPRING 6.4\\n15:00-21:30 · Eric Ericsonhallen · Stockholm\\n2024\\nLUMEN PROJECT / WINTER 15.12\\n18:00-19:30 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT X FYLKINGEN\\n19:30-20:30 · Hägerstensåsens Medborgarhus · Stockholm\\nLUMEN PROJECT / SPRING 3.3\\n15:00-21:00 · Eric Ericsonhallen · Stockholm\\n2023\\nLUMEN SUNDAY / SHIDA SHAHABI / RYAN PACKARD\\n18:00-20:00 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT / SPRING 12.3\\n15:00-21:00 · Eric Ericsonhallen · Stockholm\\n2022\\nLUMEN SUNDAY / ISAK SUNDSTRÖM / VICTORIA VERSEAU\\n18:30-20:00 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT X ALMA LÖV\\n20:00-22:00 · Alma Löv\\nLUMEN PROJECT / SPRING 24.4\\n15:00-21:00 · Eric Ericsonhallen · Stockholm\\n2021\\nLUMEN / WINTER 6.12\\n18:30-19:45 · Eric Ericsonhallen · Stockholm\\nLUMEN MONDAY / SOFIE BIRCH / CARA TOLMIE\\n18:30-19:45 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT / BEIRUT MOON\\n17:00-22:00\\n2020\\nLUMEN SUNDAY V / SOFIE BIRCH - POSTPONED\\n16:00-20:00 · Eric Ericsonhallen · Stockholm\\nLUMEN SUNDAY IV / SUBCHAMBER ENSEMBLE\\n16:00-20:00 · Eric Ericsonhallen · Stockholm\\nLUMEN SUNDAY III / SHIDA SHAHABI\\n16:00-20:00 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT / TRANSMISSION\\n14:00-23:00 · Eric Ericsonhallen · Stockholm\\nLUMEN PROJECT / STOCKHOLM - CANCELLED\\n15:00-23:59 · Eric Ericsonhallen · Stockholm\\nLUMEN SUNDAY II / EMANATE - CANCELLED\\n19:00-21:00 · Eric Ericsonhallen · Stockholm\\nLUMEN SUNDAY I\\n18:00-20:00 · Eric Ericsonhallen · Stockholm\\n2019\\nHATHA YOGA, DEEP LISTENING, AND GLO\\n07:30-21:00 · Eric Ericsonhallen · Stockholm\\nARCTIC DRONE ICELAND\\n10:00-10:00 · Húsavík\\nBEIRUT DRONE '19\\n12:00-00:00 · Zoukak Studio\\nOCCAM'S RAZOR BY C / P / S KUNGL. KONSTHÖGSKOLAN\\n18:00-22:00 · Eric Ericsonhallen · Stockholm\\n24 HOUR DRONE\\n12:00-12:00\\nLUMEN PROJECT STOCKHOLM\\n10:00-22:00 · Basilica Hudson\\nMARTA FORSBERG: LIGHT COLOURS FOR JYDERUP\\n10:00-22:00 · Jyderup\\nCHRICHAN LARSON: BACH SUITES FOR SOLO CELLO NO. 2 AND 4\\n18:30-19:30\\n\\n100 musicians, composers and performers have shaped LUMEN PROJECT since 2017.\\n\\nAbdullah Miniawy\\nAghili\\nAna Roxanne\\nAndreas Tilliander\\nAndriana-Yaroslava Saienko\\nAnthony Sahyoun\\nAntonina Nowacka\\nArt of Union\\nBITOI\\nBonecrusher\\nBorgar Magnason\\nC. Lavender\\nCanberk Ulaş\\nCara Tolmie\\nChrister Bothén\\nClaire Rousay\\nClarissa Connelly\\nDatasal\\nDavid Licona\\nEbo Krdum\\nEl Perro Del Mar\\nEnsemble Sága\\nErik Enocksson\\nEve Matin\\nFanta Yayo\\nFélicia Atkinson\\nFelicia Sjögren\\nFoudre!\\nFrancesca Heart\\nFUJI||||||||||TA\\nGoran Kajfeš\\nGoran Kajfes Tropiques\\nHaga Vokalensemble\\nHampus Norén\\nHatis Noit\\nHeinali\\nHimalaya Nightclub\\nHüma Utku\\nIsak Sundström\\nJad Atoui\\nJessica Ekomane\\nJessica Moss\\nJohan Arrias\\nJolanda Moletta\\nJonna Löfgren\\nJulia Adzuki\\nJulianna Barwick\\nJäverling Von Euler\\nKajsa Lindgren\\nKali Malone\\nKelly Jayne Jones\\nKinlaw\\nKiri Ra!\\nKlara Lewis\\nLamine Cissokho\\nLau Nau\\nLeo Svensson\\nLinnea Olsson\\nLinnéa Talp\\nLisa Nordström\\nLisa Stenberg\\nLubomyr Melnyk\\nMaria W Horn\\nMariam the Believer\\nMariam Wallentin\\nMartin Hederos\\nMats Erlandsson\\nMicrotub\\nMidori Hirano\\nMme Chandelier\\nMohammad Reza Mortazavi\\nMoor Mother\\nNadine Byrne\\nNailah Hunter\\nNoveller\\nNsdos\\nObay Alsharani\\nÓskar Freyr Guðnason\\nPark Jiha\\nPuce Mary\\nRenovare Vokalensemble\\nSara Parkman\\nSara Persico\\nSarah Kinlaw\\nSarah Van Buren\\nShida Shahabi\\nSiri Karlsson\\nSofia Jernberg\\nSonja Tofik\\nStina Hellberg Agback\\nStora Ord\\nSubchamber Ensmble\\nTomoko Sauvage\\nTouch Me Not\\nTrio Ramberget\\nVictoria Verseau\\nVida Vojić\\nXTC in the XIV\\nYoann Durant\\nYoumna Saba\",\"text_truncated\":false,\"pagination_controls\":[]}],\"candidate_links\":[{\"url\":\"https://lumenproject.se/events/\",\"label\":\"SKIP TO CONTENT\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-282/\",\"label\":\"LUMEN PROJECT / SPRING 28.2 UPCOMING SUNDAY, FEBRUARY 28, 2027 · 15:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-autumn-1511/\",\"label\":\"LUMEN PROJECT X NORDISKA MUSEET 19:00-21:00 · Nordiska museet · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-autumn/\",\"label\":\"LUMEN PROJECT / AUTUMN 18.9 18:30-21:00 · Markuskyrkan · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-222/\",\"label\":\"LUMEN PROJECT / SPRING 22.2 15:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-winter-2112/\",\"label\":\"LUMEN PROJECT / WINTER 21.12 18:00-20:30 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-hosoi/\",\"label\":\"LUMEN PROJECT × HOSOI 17:00-20:00 · Hosoi · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-64/\",\"label\":\"LUMEN PROJECT / SPRING 6.4 15:00-21:30 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-winter-1512/\",\"label\":\"LUMEN PROJECT / WINTER 15.12 18:00-19:30 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/fujita-lisa-stenberg/\",\"label\":\"LUMEN PROJECT X FYLKINGEN 19:30-20:30 · Hägerstensåsens Medborgarhus · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-332024-6h-festival/\",\"label\":\"LUMEN PROJECT / SPRING 3.3 15:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-shida-shahabi-ryan-packard/\",\"label\":\"LUMEN SUNDAY / SHIDA SHAHABI / RYAN PACKARD 18:00-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-123-6h-festival/\",\"label\":\"LUMEN PROJECT / SPRING 12.3 15:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/isak-sundstrom-victoria-verseau/\",\"label\":\"LUMEN SUNDAY / ISAK SUNDSTRÖM / VICTORIA VERSEAU 18:30-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/alma-lov/\",\"label\":\"LUMEN PROJECT X ALMA LÖV 20:00-22:00 · Alma Löv\"},{\"url\":\"https://lumenproject.se/events/lumen-project-spring-244-6h-festival/\",\"label\":\"LUMEN PROJECT / SPRING 24.4 15:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/foerster-kramer-josefin-runsteen-andreaz-heden/\",\"label\":\"LUMEN / WINTER 6.12 18:30-19:45 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/sofie-birch-cara-tolmie/\",\"label\":\"LUMEN MONDAY / SOFIE BIRCH / CARA TOLMIE 18:30-19:45 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-beirut-moon/\",\"label\":\"LUMEN PROJECT / BEIRUT MOON 17:00-22:00\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-v-sofie-birch-postponed/\",\"label\":\"LUMEN SUNDAY V / SOFIE BIRCH - POSTPONED 16:00-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-iv-subchamber-ensmble/\",\"label\":\"LUMEN SUNDAY IV / SUBCHAMBER ENSEMBLE 16:00-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-iii-shida-shahabi/\",\"label\":\"LUMEN SUNDAY III / SHIDA SHAHABI 16:00-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/transmission/\",\"label\":\"LUMEN PROJECT / TRANSMISSION 14:00-23:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-project-stockholm-2020-cancelled/\",\"label\":\"LUMEN PROJECT / STOCKHOLM - CANCELLED 15:00-23:59 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-ii-emanate-cancelled/\",\"label\":\"LUMEN SUNDAY II / EMANATE - CANCELLED 19:00-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/lumen-sunday-i/\",\"label\":\"LUMEN SUNDAY I 18:00-20:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/hatha-yoga-deep-listening-and-glo/\",\"label\":\"HATHA YOGA, DEEP LISTENING, AND GLO 07:30-21:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/arctic-drone-iceland/\",\"label\":\"ARCTIC DRONE ICELAND 10:00-10:00 · Húsavík\"},{\"url\":\"https://lumenproject.se/events/beirut-drone-19/\",\"label\":\"BEIRUT DRONE '19 12:00-00:00 · Zoukak Studio\"},{\"url\":\"https://lumenproject.se/events/occams-razor-by-c-p-s-kungl-konsthogskolan/\",\"label\":\"OCCAM'S RAZOR BY C / P / S KUNGL. KONSTHÖGSKOLAN 18:00-22:00 · Eric Ericsonhallen · Stockholm\"},{\"url\":\"https://lumenproject.se/events/24-hour-drone/\",\"label\":\"24 HOUR DRONE 12:00-12:00\"},{\"url\":\"https://lumenproject.se/events/lumen-project-stockholm/\",\"label\":\"LUMEN PROJECT STOCKHOLM 10:00-22:00 · Basilica Hudson\"},{\"url\":\"https://lumenproject.se/events/marta-forsberg-light-colours-for-jyderup/\",\"label\":\"MARTA FORSBERG: LIGHT COLOURS FOR JYDERUP 10:00-22:00 · Jyderup\"},{\"url\":\"https://lumenproject.se/events/chrichan-larson-bach-suites-for-solo-cello-no-2-and-4/\",\"label\":\"CHRICHAN LARSON: BACH SUITES FOR SOLO CELLO NO. 2 AND 4 18:30-19:30\"}]}")
        start, end = date(2026,12,20),date(2027,1,2)
        selection = lumen_listing_selection(listing,start)
        self.assertIsNotNone(selection)
        self.assertEqual(selection["matched_event_count"],33)
        self.assertEqual(len(selection["archive_deferred_urls"]),29)
        self.assertEqual(len(selection["retained_urls"]),4)
        future = "https://lumenproject.se/events/lumen-project-spring-282/"
        self.assertEqual(selection["upcoming_urls"],[future])
        base = [(listing["url"],"listing")]
        hosts = {"lumenproject.se"}
        selected, omitted = selected_candidates([listing],base,hosts,start,end,6)
        self.assertEqual(len(selected),4)
        self.assertEqual(selected[0],(future,"detail"))
        self.assertEqual(omitted,0)
        self.assertEqual({u for u,_ in selected},set(selection["retained_urls"]))
        self.assertEqual(len(listing["candidate_links"]),34) # 33 cards plus base navigation
        self.assertEqual(targets({"source_id":"lumen-project","discovery_urls":[listing["url"]],
            "remaining_urls":[selection["archive_deferred_urls"][0]]})[0][1][1],"detail")
        path = persist(self.root,self.folder,SCOPE,"lumen-project",{},listing,push=False)
        row = read_json(self.folder/"bundle.json")["observations"][0]
        self.assertEqual(row["lumen_listing_selection"]["archive_deferred_count"],29)
        self.assertFalse(read_record(path)["coverage_complete"])
        self.assertEqual(len(read_record(path)["candidate_links"]),34)
        for modification in ({"text_truncated":True},{"pagination_controls":[{"text":"Show more"}]},
                             {"visible_text":listing["snapshots"][0]["visible_text"].replace("2026\n","2024\n",1)}):
            bad = listing | {"snapshots":[listing["snapshots"][0] | modification]}
            self.assertIsNone(lumen_listing_selection(bad,start))
            self.assertEqual(len(selected_candidates([bad],base,hosts,start,end,50)[0]),33)
        missing = listing | {"candidate_links":listing["candidate_links"][:-1]}
        self.assertIsNone(lumen_listing_selection(missing,start))
        self.assertEqual(len(selected_candidates([missing],base,hosts,start,end,50)[0]),32)
        # New-year boundary retains the immediately preceding year.
        jan = lumen_listing_selection(listing,date(2027,1,3))
        self.assertEqual(len(jan["retained_urls"]),4)

    def test_scoped_aggregator_routes_keep_exact_fortnight_and_raw_counts(self):
        from editorial_evidence import scoped_listing_urls, nattljud_listing_counts
        scope = SCOPE | {"window_start":"2026-12-20","window_end":"2027-01-02"}
        natt = {"source_id":"nattljud","discovery_urls":["https://nattljud.se/en"]}
        urls = scoped_listing_urls(natt,scope)
        self.assertEqual(urls,[
            "https://nattljud.se/en?from=2026-12-20&to=2026-12-26",
            "https://nattljud.se/en?from=2026-12-27&to=2027-01-02"])
        self.assertEqual(targets(natt,scope)[0],[(u,"listing") for u in [natt["discovery_urls"][0],*urls]])
        even = {"source_id":"evenemangstockholm","discovery_urls":["https://www.evenemangstockholm.se/karta"]}
        self.assertEqual(targets(even,scope)[0][-1],("https://www.evenemangstockholm.se/kalender?period=30-dagar","listing"))
        self.assertEqual(scoped_listing_urls(JOB,scope),[])
        # Exact footer in saved 13 Dec record a3aeaf0e1086d3b32f36d5dbdaacf35da6d0d659a391a02cbd0b68ae658f69cc.
        listing = self.record(url=natt["discovery_urls"][0]) | {"source_id":"nattljud",
            "snapshots":[{"visible_text":"Showing 200 of 280 gigs. Pick a date to see the rest."}],
            "candidate_links":[{"url":"https://nattljud.se/en?days=alla","label":"Show the full programme"}]}
        self.assertEqual(nattljud_listing_counts(listing)["site_count_gap"],80)
        self.assertEqual(selected_candidates([listing],targets(natt,scope)[0],{"nattljud.se"},
            date(2026,12,20),date(2027,1,2),6),([],0))
        self.assertEqual(len(listing["candidate_links"]),1)

    def test_tickster_resumes_observed_contiguous_pagination(self):
        from editorial_evidence import tickster_frontier, tickster_offset
        # Exact three saved snapshots, 13 Dec observation bcdb6e03dd3f82f3e589e00d86cff315807306355ce8213ee47020ed0a4b9bf8.
        listing = self.record() | json.loads("{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm\",\"source_id\":\"tickster-stockholm\",\"status\":\"captured\",\"kind\":\"listing\",\"snapshots\":[{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm\",\"visible_text\":\"Hoppa till innehåll\\nVisa meny\\nUpptäck evenemang\\nKommande evenemang\\nMyTickster\\nArrangör? Sälj med oss!\\nVi hittade 756 evenemang i Stockholm\\nVill du utöka din sökning till Evenemang nära Stockholm?\\nDatum\\nRelevans\\nDune: Part Two\\n13 dec 2026, Bio Skandia, Stockholm\\nKöp\\nJosh Thomas - Jiggle Jiggle Tour\\n13 dec 2026, Södra Teaterns Stora Scen, Stockholm\\nKöp\\nNicolai Dunger sjunger Edith Södergran\\n13 dec 2026, Mötesplats Mariatorget, Stockholm\\nKöp\\nSwedish Moose Mob Brass Band\\n13 dec 2026, Reimersholme Hotel, Stockholm\\nKöp\\nNAZARETH - \\\"Right, Left, Centre Tour 2026\\\"\\n13 dec 2026, Kägelbanan Södra Teatern, Stockholm\\nKöp\\nSnögubben - skolföreställning\\n14 dec 2026, Orionteatern., Stockholm\\nKöp\\nSnögubben - skolföreställning\\n14 dec 2026, Orionteatern., Stockholm\\nKöp\\nEntrébiljetter/Tickets\\n14 dec 2026, Armémuseum, Stockholm\\nKöp\\nFilm och samtal: STREJKARNA (2026)\\n14 dec 2026, ABF-huset, Sveavägen 41, Stockholm\\nKöp\\nCanasta med Hin Håle 1 1/2\\n14 dec 2026, Teater Brunnsgatan Fyra, Stockholm\\nKöp\\nLiving Room Live med Tove Gustavsson\\n14 dec 2026, Clarion Hotel Stockholm\\nKöp\\nWest of Eden – Celtic Christmas – Stockholm\\n14 dec 2026, Rival, Stockholm\\nKöp\\nEntrébiljetter/Tickets\\n15 dec 2026, Armémuseum, Stockholm\\nKöp\\nYou Can See Everything\\n15 dec 2026, Bio Skandia, Stockholm\\nKöp\\nJazzklubb Hjorthagen - JULAVSLUTNING\\n15 dec 2026, Teatern i Hjorthagens Kulturhus, Stockholm\\nKöp\\nKris, kaos & katastrof\\n15 dec 2026, Unga Klara, Kulturhuset Stadsteatern, Stockholm\\nKöp\\nNästa sida\\nVill du söka efter något annat?\\nAnge sökord\\nSelect Country\\nAlla länder\\nSverige\\nNorge\\nDanmark\\nSupport\\nLadda ner biljett\\nSupport\\nKöp- och leveransvillkor\\nIntegritetspolicy\\nOm cookies på Tickster\\nArrangör?\\nSälj med oss!\\nLogga in i Manager\\nSystem Support\\nTickster\\nJobba på Tickster\\nLogotyper & media\\nLinkedIn\\nFacebook\\nInstagram\\n\\nArvika\\nMagasinsgatan 8\\nBox 334\\nSE-671 27 Arvika\\n\\nGöteborg\\nGötgatan 16\\nSE-411 05 Göteborg\",\"text_truncated\":false,\"pagination_controls\":[{\"text\":\"Nästa sida\",\"href\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=16&take=16&sort=eventstart\"}]},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=16&take=16&sort=eventstart\",\"visible_text\":\"Hoppa till innehåll\\nVisa meny\\nUpptäck evenemang\\nKommande evenemang\\nMyTickster\\nArrangör? Sälj med oss!\\nVi hittade 756 evenemang i Stockholm\\nVill du utöka din sökning till Evenemang nära Stockholm?\\nDatum\\nRelevans\\nCanasta med Hin Håle 1 1/2\\n15 dec 2026, Teater Brunnsgatan Fyra, Stockholm\\nKöp\\n15/12 HUBRIS. | DEBASER NOVA\\n15 dec 2026, DEBASER NOVA, Stockholm\\nKöp\\nDune: Part Three - exklusiv förhandsvisning\\n15 dec 2026, Bio Skandia, Stockholm\\nKöp\\nVisning av Konstakademiens hus\\n16 dec 2026, Konstakademien, Stockholm\\nKöp\\nEntrébiljetter/Tickets\\n16 dec 2026, Armémuseum, Stockholm\\nKöp\\nVisning av Konstakademiens hus\\n16 dec 2026, Konstakademien, Stockholm\\nKöp\\nJulbord - eftermiddag (afternoon) 14:00\\n16 dec 2026, Ångfartyget Blidösund, Stockholm\\nKöp\\nOrigami julpyssel\\n16 dec 2026, Etnografiska museet, Stockholm\\nKöp\\nJulbord i Vinterträdgården 2026\\n16 dec 2026, Vinterträdgården, Stockholm\\nKöp\\nMed doft av vanilj\\n16 dec 2026, Medelhavsmuseet, Stockholm\\nKöp\\nJulbord - kväll (evening) 18:00\\n16 dec 2026, Ångfartyget Blidösund, Stockholm\\nKöp\\nOnsdagsNöjet\\n16 dec 2026, Solvalla, Stockholm\\nKöp\\nJulkonsert\\n16 dec 2026, Prins Eugens Waldemarsudde, Stockholm\\nKöp\\nSödermalms Svenska Standup Komedi- Onsdag\\n16 dec 2026, Mariatorget Pitchers-Casino, Stockholm\\nKöp\\nEn afton i advent\\n16 dec 2026, Oscarskyrkan, Stockholm\\nKöp\\nVintersongs\\n16 dec 2026, Stallet - Världens Musik, Stockholm\\nKöp\\nFöregående sida\\nNästa sida\\nVill du söka efter något annat?\\nAnge sökord\\nSelect Country\\nAlla länder\\nSverige\\nNorge\\nDanmark\\nSupport\\nLadda ner biljett\\nSupport\\nKöp- och leveransvillkor\\nIntegritetspolicy\\nOm cookies på Tickster\\nArrangör?\\nSälj med oss!\\nLogga in i Manager\\nSystem Support\\nTickster\\nJobba på Tickster\\nLogotyper & media\\nLinkedIn\\nFacebook\\nInstagram\\n\\nArvika\\nMagasinsgatan 8\\nBox 334\\nSE-671 27 Arvika\\n\\nGöteborg\\nGötgatan 16\\nSE-411 05 Göteborg\",\"text_truncated\":false,\"pagination_controls\":[{\"text\":\"Nästa sida\",\"href\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=32&take=16&sort=eventstart\"}]},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=32&take=16&sort=eventstart\",\"visible_text\":\"Hoppa till innehåll\\nVisa meny\\nUpptäck evenemang\\nKommande evenemang\\nMyTickster\\nArrangör? Sälj med oss!\\nVi hittade 756 evenemang i Stockholm\\nVill du utöka din sökning till Evenemang nära Stockholm?\\nDatum\\nRelevans\\nKris, kaos & katastrof\\n16 dec 2026, Unga Klara, Kulturhuset Stadsteatern, Stockholm\\nKöp\\nDubbelMusik - Schubertfest!\\n16 dec 2026, Mötesplats Mariatorget, Stockholm\\nKöp\\nSlutspel\\n16 dec 2026, Orionteatern, Stockholm\\nKöp\\nSLEEPWALKER RELEASEFEST MED DECIBEL BLONDE\\n16 dec 2026, Reimersholme Hotel, Stockholm\\nKöp\\nYou Can See Everything\\n16 dec 2026, Bio Skandia, Stockholm\\nKöp\\nStockholm Sound Gospel Choir\\n16 dec 2026, Nalen Klubb, Stockholm\\nKöp\\nSnögubben - skolföreställning\\n17 dec 2026, Orionteatern., Stockholm\\nKöp\\nSnögubben - skolföreställning\\n17 dec 2026, Orionteatern., Stockholm\\nKöp\\nEntrébiljetter/Tickets\\n17 dec 2026, Armémuseum, Stockholm\\nKöp\\nTemavisning: Stygn efter stygn\\n17 dec 2026, Östasiastiska museet, Stockholm\\nKöp\\nJulbord - eftermiddag (afternoon) 14:00\\n17 dec 2026, Ångfartyget Blidösund, Stockholm\\nKöp\\n30 minuter om... Artemis\\n17 dec 2026, Medelhavsmuseet, Stockholm\\nKöp\\nSnögubben\\n17 dec 2026, Orionteatern., Stockholm\\nKöp\\nOstron, vin & champagne\\n17 dec 2026, Le Bistrot de Wasahof, Stockholm\\nKöp\\nJulbord i Vinterträdgården 2026\\n17 dec 2026, Vinterträdgården, Stockholm\\nKöp\\nJulbord - kväll (evening) 18:00\\n17 dec 2026, Ångfartyget Blidösund, Stockholm\\nKöp\\nFöregående sida\\nNästa sida\\nVill du söka efter något annat?\\nAnge sökord\\nSelect Country\\nAlla länder\\nSverige\\nNorge\\nDanmark\\nSupport\\nLadda ner biljett\\nSupport\\nKöp- och leveransvillkor\\nIntegritetspolicy\\nOm cookies på Tickster\\nArrangör?\\nSälj med oss!\\nLogga in i Manager\\nSystem Support\\nTickster\\nJobba på Tickster\\nLogotyper & media\\nLinkedIn\\nFacebook\\nInstagram\\n\\nArvika\\nMagasinsgatan 8\\nBox 334\\nSE-671 27 Arvika\\n\\nGöteborg\\nGötgatan 16\\nSE-411 05 Göteborg\",\"text_truncated\":false,\"pagination_controls\":[{\"text\":\"Nästa sida\",\"href\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=48&take=16&sort=eventstart\"}]}],\"candidate_links\":[{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm\",\"label\":\"Hoppa till innehåll\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/en/events/in/stockholm\",\"label\":\"English\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/nb/events/in/stockholm\",\"label\":\"Norsk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/da/events/in/stockholm\",\"label\":\"Dansk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?sort=eventstart\",\"label\":\"Datum\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?sort=relevance\",\"label\":\"Relevans\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=16&take=16&sort=eventstart\",\"label\":\"Nästa sida\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/en/events/in/stockholm?skip=16&take=16&sort=eventstart\",\"label\":\"English\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/nb/events/in/stockholm?skip=16&take=16&sort=eventstart\",\"label\":\"Norsk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/da/events/in/stockholm?skip=16&take=16&sort=eventstart\",\"label\":\"Dansk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=16&take=16&sort=relevance\",\"label\":\"Relevans\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=32&take=16&sort=eventstart\",\"label\":\"Nästa sida\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/en/events/in/stockholm?skip=32&take=16&sort=eventstart\",\"label\":\"English\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/nb/events/in/stockholm?skip=32&take=16&sort=eventstart\",\"label\":\"Norsk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/da/events/in/stockholm?skip=32&take=16&sort=eventstart\",\"label\":\"Dansk\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=32&take=16&sort=relevance\",\"label\":\"Relevans\",\"unverified\":true},{\"url\":\"https://www.tickster.com/se/sv/events/in/stockholm?skip=48&take=16&sort=eventstart\",\"label\":\"Nästa sida\",\"unverified\":true}]}")
        hosts = {"tickster.com"}
        next_url = "https://www.tickster.com/se/sv/events/in/stockholm?skip=48&take=16&sort=eventstart"
        self.assertEqual(tickster_frontier([listing],hosts,date(2026,12,26)),next_url)
        self.assertIsNone(tickster_frontier([listing],hosts,date(2026,12,12)))
        self.assertIsNone(tickster_offset(next_url.replace("eventstart","relevance")))
        bad = listing | {"snapshots":[listing["snapshots"][0],listing["snapshots"][2]]}
        self.assertEqual(tickster_frontier([bad],hosts,date(2026,12,26)),listing["snapshots"][1]["url"])
        failed = listing | {"url":next_url,"status":"failed","snapshots":[]}
        self.assertIsNone(tickster_frontier([listing,failed],hosts,date(2026,12,26)))
        broken = listing | {"snapshots":[listing["snapshots"][0] | {
            "pagination_controls":[{"text":"Nästa sida","href":next_url}]}]}
        self.assertIsNone(tickster_frontier([broken],hosts,date(2026,12,26)))
        self.assertEqual(selected_candidates([listing],[(listing["url"],"listing")],hosts,
            date(2026,12,13),date(2026,12,26),10),([],0))

    def test_bonniers_explicit_403_cooldown_does_not_change_other_failures(self):
        r = self.record(status="failed") | {"source_id":"bonniers-konsthall","error":"HTTP 403"}
        self.assertTrue(reusable(r,AT+timedelta(hours=23)))
        self.assertFalse(reusable(r,AT+timedelta(hours=24)))
        self.assertFalse(reusable(r | {"source_id":"other"},AT+timedelta(hours=2)))
        self.assertFalse(reusable(r | {"error":"HTTP 404"},AT+timedelta(hours=2)))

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

    def test_release_readiness_skips_all_optional_source_prefetch(self):
        dispatch = {"execution_mode":"RELEASE_READINESS", "jobs":[]}
        queue = {"next_sources":[JOB], "reviewed_ids":[]}
        self.assertEqual(choose_jobs(dispatch, queue, self.root/scope_dir(SCOPE), AT, 6), [])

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


    def test_complete_bundle_skips_replanning_only_within_original_observation_ttl(self):
        from editorial_evidence import write_bundle
        latest={}
        for url,kind in targets(JOB,SCOPE)[0]:
            r=self.comparable(url=url,kind=kind)
            persist(self.root,self.folder,SCOPE,"fixture",latest,r,push=False)
        queue={"reviewed_ids":[],"next_sources":[JOB]}
        dispatch={"jobs":[JOB]}
        def planned(hours):
            return choose_jobs(dispatch,queue,self.root/scope_dir(SCOPE),AT+timedelta(hours=hours),1,scope=SCOPE)
        write_bundle(self.root,self.folder,SCOPE,"fixture",latest,AT.isoformat(),0)
        self.assertEqual(planned(5),[])
        self.assertEqual(planned(6),[JOB])
        write_bundle(self.root,self.folder,SCOPE,"fixture",latest,AT.isoformat(),1)
        self.assertEqual(planned(5),[JOB])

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
