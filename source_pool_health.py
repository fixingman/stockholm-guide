"""Read-only cross-source health audit of pinned public evidence and canonical state.

Does NOT collect live pages, establish event facts, approve closures, invoke a
model, send email or alter a draft. Distinguishes capture from review and raw
truncation from deliberately bounded previews.
"""
import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unittest
from urllib.parse import urlsplit

UTC=dt.timezone.utc
COUNT_RE=re.compile(r"\b(?:showing|visar)\s+(\d+)\s+(?:of|av)\s+(\d+)\b",re.I)
TICKET_LABEL=re.compile(r"^(?:tickets?|biljetter|buy tickets|köp biljetter|kop biljetter)$",re.I)
CITY_PATH=re.compile(r"/cinemateket-(?:goteborg|malmo)/",re.I)

def encode(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))

def git(ref,path):
    return subprocess.check_output(["git","show",f"{ref}:{path}"])

def load(ref,path):
    return json.loads(git(ref,path))

def stamp(s):
    d=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if d.tzinfo is None: raise ValueError("timezone missing")
    return d

def integrity(raw,preview,expected,base):
    digest=raw.get("record_sha256")
    body={k:v for k,v in raw.items() if k!="record_sha256"}
    if hashlib.sha256(encode(body).encode()).hexdigest()!=digest or digest!=preview.get("raw_record_sha256"):
        raise ValueError("record digest mismatch")
    if tuple(raw.get(k) for k in ("issue_number","window_start","window_end","source_id"))!=expected:
        raise ValueError("record scope mismatch")
    if any(raw.get(k)!=preview.get(k) for k in ("url","kind","status","observed_at")):
        raise ValueError("preview/raw identity mismatch")
    p=preview.get("raw_path","")
    if not p.startswith(base+"/observations/") or ".." in p.split("/"):
        raise ValueError("unexpected record path")
    stamp(raw["observed_at"])

def observe(raw,preview,as_of):
    age=(as_of-stamp(raw["observed_at"])).total_seconds()/3600
    flags=set()
    snapshots=raw.get("snapshots",[])
    captured=raw["status"]=="captured"
    if age<0: flags.add("future_timestamp")
    if captured and age>=6: flags.add("capture_cache_expired")
    if not captured and age>=1: flags.add("failure_retry_due")
    if captured and not snapshots: flags.add("missing_snapshots")
    if any(s.get("text_truncated") is not False for s in snapshots): flags.add("raw_text_truncated")
    if any(s.get("preview_truncated") for s in preview.get("snapshots",[])): flags.add("text_preview_clipped")
    if preview.get("support_link_preview_truncated"): flags.add("support_preview_clipped")
    if preview.get("link_preview_truncated"): flags.add("link_preview_clipped")
    if snapshots and snapshots[-1].get("pagination_controls"): flags.add("pagination_control_remains")
    counts=[]
    for s in snapshots:
        for m in COUNT_RE.finditer(s.get("visible_text","")):
            shown,total=map(int,m.groups())
            if shown<total: counts.append([shown,total])
    if counts: flags.add("explicit_count_gap")
    links=raw.get("candidate_links",[])
    support=raw.get("support_links",[])
    generic=[x for x in support if TICKET_LABEL.fullmatch(" ".join(x.get("label","").split()))]
    candidate_urls={x["url"] for x in links}
    overlap={x["url"] for x in generic if x["url"] in candidate_urls}
    mapped={x["url"] for x in raw.get("screening_association",{}).get("mappings",[])}
    misrouted=overlap & mapped
    if misrouted: flags.add("mapped_screenings_in_support_lane")
    elif len(overlap)>=5: flags.add("many_generic_ticket_candidate_overlaps")
    if len(support)>35: flags.add("large_support_link_inventory")
    off_city=[x["url"] for x in links if CITY_PATH.search(urlsplit(x["url"]).path)] if raw["source_id"]=="cinemateket-stockholm" else []
    if off_city or (raw["source_id"]=="cinemateket-stockholm" and CITY_PATH.search(urlsplit(raw["url"]).path)):
        flags.add("cinemateket_other_city_path")
    return {"url":raw["url"],"kind":raw["kind"],"status":raw["status"],"error":raw.get("error"),
            "observed_at":raw["observed_at"],"age_hours":round(age,2),
            "flags":sorted(flags),"raw_text_chars":sum(len(s.get("visible_text","")) for s in snapshots),
            "candidate_links":len(links),"support_links":len(support),"generic_ticket_overlap":len(overlap),
            "mapped_screenings_in_support_lane":len(misrouted),"explicit_count_gaps":counts,
            "associated_screenings":len(mapped),"in_window_screenings":sum(raw["window_start"]<=x["date"]<=raw["window_end"] for x in raw.get("screening_association",{}).get("mappings",[])),
            "other_city_link_examples":off_city[:3],"raw_path":preview["raw_path"],"raw_record_sha256":raw["record_sha256"]}

def audit(main,evidence,as_of):
    scope=load(main,"research/editorial-scope.json")
    draft=load(main,"issues/next-draft.json")
    dispatch=load(main,"research/editorial-dispatch.json")
    registry=load(main,"discovery_sources.json")
    draft_blob=subprocess.check_output(["git","rev-parse",f"{main}:issues/next-draft.json"],text=True).strip()
    if scope.get("draft_blob_sha")!=draft_blob or dispatch.get("draft_blob_sha")!=draft_blob:
        raise ValueError("draft/dispatch not synchronized; rerun only after lifecycle catches up")
    expected=(scope["target_issue"],scope["window_start"],scope["window_end"])
    if any(tuple(x.get(k) for k in ("issue_number","window_start","window_end"))!=expected for x in (draft,dispatch)):
        raise ValueError("canonical scope mismatch")
    deferred={x["source_id"] for x in dispatch["policy_deferred_sources"]}
    active=[x for x in registry["sources"] if x["id"] not in deferred]
    if len(active)!=dispatch["registered_count"]: raise ValueError("registry/dispatch count mismatch")
    reviewed={x["source_id"] for x in draft["research_coverage"]["source_scans"] if x["status"] in ("reviewed_leads","reviewed_no_fit")}
    if len(reviewed)!=dispatch["reviewed_count"]: raise ValueError("canonical review count mismatch")
    root=f"research/page-evidence/{expected[0]}-{expected[1]}-to-{expected[2]}"
    paths=set(subprocess.check_output(["git","ls-tree","-r","-z","--name-only",evidence,"--",root]).decode("utf-8").split("\0"))
    rows=[]
    for source in active:
        sid=source["id"]
        base=root+"/"+sid
        path=base+"/bundle.json"
        required=set([source["official_calendar_url"],*source.get("additional_discovery_urls",[])])
        row={"source_id":sid,"editorial_review_accepted":sid in reviewed,"configured_listing_urls":sorted(required)}
        if path not in paths:
            row.update(capture_state="no_bundle",flags=["no_saved_bundle"],observations=[])
            rows.append(row);continue
        try:
            b=load(evidence,path)
            if tuple(b.get(k) for k in ("issue_number","window_start","window_end","source_id"))!=(*expected,sid):
                raise ValueError("bundle scope mismatch")
            obs=[]
            for o in b["observations"]:
                raw=load(evidence,o["raw_path"])
                integrity(raw,o,(*expected,sid),base)
                obs.append(observe(raw,o,as_of))
            successes={o["url"] for o in obs if o["kind"]=="listing" and o["status"]=="captured"}
            failures=[o for o in obs if o["status"]!="captured"]
            missing=required-successes
            flags=set(f for o in obs for f in o["flags"])
            if missing:flags.add("configured_listing_not_captured")
            if failures:flags.add("capture_failure")
            omitted=b.get("additional_discovered_links_not_prefetched")
            if isinstance(omitted,int) and omitted>0:flags.add("bounded_plan_omissions")
            state="configured_captured" if not missing else "partial_configured_capture" if successes else "no_successful_listing"
            row.update(capture_state=state,flags=sorted(flags),missing_configured=sorted(missing),
                       reported_plan_omissions=omitted,observations=obs)
        except Exception as exc:
            row.update(capture_state="integrity_or_read_error",flags=["integrity_or_read_error"],error=str(exc),observations=[])
        rows.append(row)
    states=Counter(r["capture_state"] for r in rows)
    flags=Counter(f for r in rows for f in r["flags"])
    failures=Counter(o["error"] or "unspecified" for r in rows for o in r["observations"] if o["status"]!="captured")
    summary={"active_sources":len(rows),"editorial_reviews_accepted":len(reviewed),
             "capture_states":dict(states),"sources_with_each_flag":dict(flags),"capture_failure_reasons":dict(failures),
             "saved_observations":sum(len(r["observations"]) for r in rows),
             "sources_with_no_bundle_unreviewed":[r["source_id"] for r in rows if r["capture_state"]=="no_bundle" and not r["editorial_review_accepted"]],
             "sources_with_no_bundle_reviewed":[r["source_id"] for r in rows if r["capture_state"]=="no_bundle" and r["editorial_review_accepted"]]}
    return {"classification":"SOURCE_HEALTH_DIAGNOSTIC_NOT_EDITORIAL_CLOSURE","main_ref":main,"evidence_ref":evidence,
            "as_of":as_of.isoformat(),"scope":expected,"summary":summary,"sources":rows,
            "inference_calls":0,"live_page_requests":0,"canonical_writes":0,"emails_sent":0}

class Tests(unittest.TestCase):
    def row(self,text,**kw):
        raw={"status":"captured","url":"https://example.org/program","kind":"listing","source_id":"fixture",
             "window_start":"2026-12-13","window_end":"2026-12-26","observed_at":"2026-12-12T12:00:00+00:00",
             "snapshots":[{"visible_text":text,"text_truncated":False,"pagination_controls":[]}],"candidate_links":[],"support_links":[],"record_sha256":"test"}|kw
        preview={"raw_path":"test","snapshots":[{"preview_truncated":True}],"link_preview_truncated":True}
        return observe(raw,preview,stamp("2026-12-12T13:00:00+00:00"))
    def test_unicode_paths_are_not_git_quoted(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(["git","init","-q",root],check=True)
            p=Path(root)/"andētāg"
            p.mkdir()
            (p/"bundle.json").write_text("{}")
            subprocess.run(["git","-C",root,"add","."],check=True)
            tree=subprocess.check_output(["git","-C",root,"write-tree"],text=True).strip()
            names=subprocess.check_output(["git","-C",root,"ls-tree","-r","-z","--name-only",tree]).decode("utf-8").split("\0")
            self.assertIn("andētāg/bundle.json",names)
    def test_preview_not_raw(self):
        r=self.row("Complete text")
        self.assertIn("text_preview_clipped",r["flags"])
        self.assertNotIn("raw_text_truncated",r["flags"])
    def test_explicit_gap(self):
        self.assertEqual(self.row("Showing 200 of 339 gigs.")["explicit_count_gaps"],[[200,339]])
        self.assertNotIn("explicit_count_gap",self.row("Visar 12 av 12")["flags"])
    def test_pagination(self):
        self.assertIn("pagination_control_remains",self.row("",snapshots=[{"visible_text":"page","text_truncated":False,"pagination_controls":[{"text":"Next"}]}])["flags"])
    def test_mapped_ticket_overlap(self):
        u="https://example.org/movie/x?showtime=1";l=[{"url":u,"label":"Biljetter"}]
        r=self.row("Screening",candidate_links=l,support_links=l,screening_association={"mappings":[{"url":u,"date":"2026-12-13"}]})
        self.assertEqual(r["mapped_screenings_in_support_lane"],1)
        self.assertIn("mapped_screenings_in_support_lane",r["flags"])
    def test_cache_age_not_editorial_status(self):
        self.assertIn("capture_cache_expired",self.row("",observed_at="2026-12-11T12:00:00+00:00")["flags"])
    def test_failed_page_not_raw_truncation(self):
        r=self.row("",status="failed",snapshots=[],error="HTTP 403")
        self.assertNotIn("raw_text_truncated",r["flags"])
    def test_checksum_rejects_tampering(self):
        raw={"issue_number":"008","window_start":"2026-12-13","window_end":"2026-12-26","source_id":"fixture","url":"https://example.org","kind":"listing","status":"failed","observed_at":"2026-12-12T12:00:00+00:00"}
        raw["record_sha256"]=hashlib.sha256(encode(raw).encode()).hexdigest()
        preview=raw|{"raw_path":"base/observations/test.json","raw_record_sha256":raw["record_sha256"]}
        integrity(raw,preview,("008","2026-12-13","2026-12-26","fixture"),"base")
        with self.assertRaises(ValueError):integrity(raw|{"status":"captured"},preview,("008","2026-12-13","2026-12-26","fixture"),"base")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test",action="store_true")
    p.add_argument("--main")
    p.add_argument("--evidence")
    p.add_argument("--as-of")
    p.add_argument("--output",type=Path,default=Path("source-health/report.json"))
    a=p.parse_args()
    if a.test:unittest.main(argv=[__file__],verbosity=2)
    else:
        report=audit(a.main,a.evidence,stamp(a.as_of))
        a.output.parent.mkdir(exist_ok=True,parents=True)
        a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
        print("SOURCE_HEALTH",json.dumps(report["summary"],ensure_ascii=False),flush=True)
        for r in report["sources"]: print("SOURCE",json.dumps({k:v for k,v in r.items() if k not in ("observations","configured_listing_urls")},ensure_ascii=False),flush=True)
        if report["summary"]["capture_states"].get("integrity_or_read_error"):raise SystemExit(1)
