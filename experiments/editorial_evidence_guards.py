"""Deterministic time conflicts and immutable excerpt references, diagnostic only.

Source-specific explicit occurrence hours, not a general natural-language parser.
Unknown and incomplete facts remain unresolved. Never emits editorial decisions,
source scans, canonical events or authorization. No inference, network or email.
"""
import datetime as dt
import hashlib
import json
import re
import sys
import unittest
from pathlib import Path
import evidence_selection_pilot as sel

MONTHS={m.casefold():i for i,m in enumerate("January February March April May June July August September October November December".split(),1)}
WEEKDAYS="Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()

def require(ok,msg):
    if not ok: raise ValueError(msg)

def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def time_minutes(s):
    m=re.fullmatch(r"(\d{1,2})(?::(\d{2}))?",s)
    if not m: raise ValueError("unrecognized clock")
    hour,minute=int(m[1]),int(m[2] or 0)
    require(0<=hour<24 and 0<=minute<60,"invalid clock")
    return hour*60+minute

def clock_range(a,b):
    a,b=time_minutes(a),time_minutes(b)
    require(b>a,"overnight or reversed range requires separate interpretation")
    return [f"{a//60:02}:{a%60:02}",f"{b//60:02}:{b%60:02}"]

def occurrence_hours(page, occurrence):
    """Only compare like-for-like explicit market visit ranges on this venue layout."""
    text=page["text"]
    if not page["url"].startswith("https://www.fallan.nu/whats-on/") or "\nMARKET\n" not in text:
        return {"status":"not_applicable","reason":"not supported market layout"}
    try:
        # Explicit header date and visit-hours label, not a date inferred from a URL.
        head=re.findall(r"^([A-Z]{3} \d{1,2}, \d{4})$",text,re.M)
        require(len(head)==1,"header occurrence date not unique")
        date=dt.datetime.strptime(head[0].title(),"%b %d, %Y").date()
        require(date==occurrence,"header does not match candidate occurrence")
        header=re.findall(r"(?m)^TIME:\n(\d{1,2}(?::\d{2})?)-(\d{1,2}(?::\d{2})?)$",text)
        require(len(header)==1,"explicit header hours missing or ambiguous")
        lines=re.findall(r"(?mi)^(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) (\d{1,2}) ([A-Za-z]+) from (\d{1,2}:\d{2}) to (\d{1,2}:\d{2})[ \t]*$",text)
        matched=[x for x in lines if int(x[1])==date.day and MONTHS.get(x[2].casefold())==date.month]
        require(len(matched)==1,"specific occurrence hours missing or ambiguous")
        weekday,day,month,a,b=matched[0]
        require(weekday.casefold()==WEEKDAYS[date.weekday()].casefold(),"weekday/date conflict")
        h=clock_range(*header[0]); d=clock_range(a,b)
        header_context=re.findall(r"(?m)^AGE:\n[^\n]+\nTIME:\n"+re.escape("-".join(header[0]))+r"$",text)
        require(len(header_context)==1,"header context missing or ambiguous")
        return {"status":"conflict" if h!=d else "consistent","date":date.isoformat(),
                "header_hours":h,"date_specific_hours":d,
                "header_evidence":header_context[0],
                "date_evidence":f"{weekday} {day} {month} from {a} to {b}",
                "exact_hours_confirmed":h==d}
    except (ValueError,TypeError) as exc:
        return {"status":"unresolved","reason":str(exc),"exact_hours_confirmed":False}

def evidence_ref(candidate_id,page,excerpt):
    """A stable excerpt identifier bound to candidate, exact raw record and offsets."""
    require(isinstance(candidate_id,str) and candidate_id,"missing candidate identity")
    require(isinstance(excerpt,str) and excerpt.strip() and len(excerpt)>=12,"missing/short excerpt")
    require(page["text"].count(excerpt)==1,"excerpt absent or ambiguous in original text")
    offset=page["text"].index(excerpt)
    provenance={k:page[k] for k in ("url","raw_path","record_sha256","observed_at")}
    record={"candidate_id":candidate_id,**provenance,"start":offset,"end":offset+len(excerpt),"text":excerpt}
    record["evidence_id"]="ev_"+digest(sel.encode(record))
    return record

def resolve(candidate_id,ids,registry,originals):
    """Materialize exact quotes from verified source records, never model-copied prose."""
    require(isinstance(ids,list) and 2<=len(ids)<=3 and all(isinstance(x,str) for x in ids),"need two or three evidence IDs")
    require(len(set(ids))==len(ids),"duplicate evidence references")
    results=[]
    for id in ids:
        require(id in registry,"unknown evidence reference")
        r=registry[id]
        require(r["candidate_id"]==candidate_id,"cross-candidate evidence reference")
        require(r["record_sha256"] in originals,"original evidence unavailable")
        original=originals[r["record_sha256"]]
        for k in ("url","raw_path","record_sha256","observed_at"):
            require(original[k]==r[k],"original provenance mismatch")
        start,end=r["start"],r["end"]
        require(type(start) is int and type(end) is int and 0<=start<end<=len(original["text"]),"invalid excerpt bounds")
        actual=original["text"][start:end]
        require(actual==r["text"],"evidence text modified")
        require(evidence_ref(candidate_id,original,actual)==r and r["evidence_id"]==id,"evidence reference digest mismatch")
        results.append({"id":id,"quote":actual,"page":r["url"],"observed_at":r["observed_at"],"record_sha256":r["record_sha256"]})
    return results

def build():
    base=sel.FALLAN+"/"
    eken=sel.capture(sel.HOLDOUT,"fallan",base+"eken-marknad---christmas-market-3")
    slakta=sel.capture(sel.HOLDOUT,"fallan",base+"slakta-comedy")
    cory=sel.capture(sel.HOLDOUT,"fallan",base+"cory-wong")
    dates=dt.date(2026,12,13)
    hours=occurrence_hours(eken,dates)
    require(hours["status"]=="conflict","expected original same-occurrence conflict absent")
    original_quotes=[
        ("eken",eken,hours["header_evidence"]),
        ("eken",eken,hours["date_evidence"]),
        ("slakta",slakta,"“We want to create a Studio 54 for stand-up, where we bring art into the rough-and-ready space,” says Branne Pavlovic."),
        ("slakta",slakta,"Inspired by both past and present, Slakta is a cultural melting pot where comedy, art and music come together under one roof."),
    ]
    rows=[evidence_ref(*x) for x in original_quotes]
    registry={r["evidence_id"]:r for r in rows}
    originals={p["record_sha256"]:p for p in (eken,slakta,cory)}
    return hours,rows,registry,originals,eken,slakta,cory

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hours,cls.rows,cls.registry,cls.originals,cls.eken,cls.slakta,cls.cory=build()
    def test_real_conflict(self):
        self.assertEqual(self.hours["header_hours"],["11:00","17:00"])
        self.assertEqual(self.hours["date_specific_hours"],["12:00","16:00"])
        self.assertFalse(self.hours["exact_hours_confirmed"])
    def test_date_binding_and_missing_fields(self):
        self.assertEqual(occurrence_hours(self.eken,dt.date(2026,12,12))["status"],"unresolved")
        for text in (self.eken["text"].replace("Sunday 13 december from 12:00 to 16:00",""),
                     self.eken["text"].replace("Sunday 13 december","Monday 13 december"),
                     self.eken["text"].replace("11-17","22-05")):
            self.assertEqual(occurrence_hours(dict(self.eken,text=text),dt.date(2026,12,13))["status"],"unresolved")
    def test_consistent_and_other_dates(self):
        body=self.eken["text"].replace("TIME:\n11-17","TIME:\n12-16")
        result=occurrence_hours(dict(self.eken,text=body),dt.date(2026,12,13))
        self.assertEqual(result["status"],"consistent")
        self.assertTrue(result["exact_hours_confirmed"])
    def test_different_semantic_times_not_compared(self):
        self.assertEqual(occurrence_hours(self.cory,dt.date(2026,12,17))["status"],"not_applicable")
        self.assertEqual(occurrence_hours(self.slakta,dt.date(2026,12,17))["status"],"not_applicable")
    def test_original_punctuation_restored(self):
        ids=[r["evidence_id"] for r in self.rows if r["candidate_id"]=="slakta"]
        actual=resolve("slakta",ids,self.registry,self.originals)
        self.assertIn("space,” says",actual[0]["quote"])
        self.assertNotIn("space.”",actual[0]["quote"])
    def test_unknown_duplicate_and_cross_candidate_ids(self):
        ids=[r["evidence_id"] for r in self.rows]
        for bad in ([ids[0],"unknown"],[ids[0],ids[0]],[ids[0],ids[2]]):
            with self.assertRaises(ValueError):
                resolve("eken",bad,self.registry,self.originals)
    def test_tampering_and_missing_original_rejected(self):
        ids=[r["evidence_id"] for r in self.rows if r["candidate_id"]=="slakta"]
        for field,value in (("text","different words"),("start",-1),("observed_at","fake")):
            bad=dict(self.registry)
            bad[ids[0]]=dict(bad[ids[0]],**{field:value})
            with self.assertRaises(ValueError):
                resolve("slakta",ids,bad,self.originals)
        with self.assertRaises(ValueError):
            resolve("slakta",ids,self.registry,{})
    def test_model_cannot_supply_rewritten_quote(self):
        with self.assertRaises(ValueError):
            evidence_ref("slakta",self.slakta,"where we bring art into the rough-and-ready space.")
        with self.assertRaises(ValueError):
            evidence_ref("eken",self.eken,"TIME:\n11-18")

def main():
    hours,rows,registry,originals,*_=build()
    materialized={key:resolve(key,[r["evidence_id"] for r in rows if r["candidate_id"]==key],registry,originals) for key in ("eken","slakta")}
    report={"classification":"DETERMINISTIC_GUARD_DIAGNOSTIC_ONLY","evidence_commit":sel.HOLDOUT,
            "time_conflict":hours,"original_evidence_refs":rows,"materialized_quotes":materialized,
            "editorial_quality_accepted":False,"inference_calls":0,"canonical_reviews_added":0,"emails_sent":0}
    out=Path("guard-results"); out.mkdir(exist_ok=True)
    (out/"guard-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("GUARD_RESULT",json.dumps({"time_conflict":hours,"materialized_count":sum(map(len,materialized.values())),
          "inference_calls":0,"canonical_reviews_added":0,"emails_sent":0},ensure_ascii=False),flush=True)

if __name__=="__main__":
    if "--test" in sys.argv: unittest.main(argv=[sys.argv[0]],verbosity=2)
    else: main()
