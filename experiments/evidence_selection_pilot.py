"""Read-only, source-specific evidence-selection experiment. Never emits a source_scan.

Pinned public observations are immutable; selected facts are not fresh reviews.
Outside-window means outside the identified listed occurrence, not a general
assertion about ongoing exhibitions, repeat dates or eligibility.
"""
import collections
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ORIGINAL = "69992314bf30e5e05471782ccfd1a3157031accd"
HOLDOUT = "5af148e6056f0d02476da9878e705d85566038aa"
SCOPE = ("008", "2026-12-13", "2026-12-26")
PREFIX = "research/page-evidence/008-2026-12-13-to-2026-12-26/"
START, END = map(dt.date.fromisoformat, SCOPE[1:])
DATE_EN = re.compile(r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), [A-Za-z]+ \d{1,2}, \d{4}")
DATE_CARD = re.compile(r"[A-Z]{3} \d{1,2}, \d{4}")
DAY_HEADING = re.compile(r"^(Måndag|Tisdag|Onsdag|Torsdag|Fredag|Lördag|Söndag), (\d{1,2})(?:st|nd|rd|th) ([A-Za-zÅÄÖåäö]+)$", re.M)
SWEDISH_DAYS = "Måndag Tisdag Onsdag Torsdag Fredag Lördag Söndag".split()
SWEDISH_MONTHS = {m.casefold():i for i,m in enumerate("Januari Februari Mars April Maj Juni Juli Augusti September Oktober November December".split(),1)}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def normalized(s):
    return " ".join(s.casefold().split())

def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",",":"))

def scope_ok(row, sid):
    return (row.get("issue_number"),row.get("window_start"),row.get("window_end"),row.get("source_id")) == (*SCOPE,sid)

def git_json(ref, path):
    return json.loads(subprocess.check_output(["git","show",f"{ref}:{path}"]))

def interval(a, b, start=START, end=END):
    """Only explicit, bounded intervals can be excluded; uncertainty is retained."""
    if not isinstance(a,dt.date) or not isinstance(b,dt.date) or a>b:
        return "unresolved"
    return "outside" if b<start or a>end else "overlap"

def english_date(value, pattern="%A, %B %d, %Y"):
    try:
        d=dt.datetime.strptime(value.title(),pattern).date()
        if pattern.startswith("%A") and d.strftime("%A").casefold()!=value.split(",")[0].casefold():
            return None
        return d
    except (ValueError,TypeError):
        return None

def read_capture(raw, sid, expected_url, path, digest):
    checksum=raw.get("record_sha256")
    body={k:v for k,v in raw.items() if k!="record_sha256"}
    require(checksum==digest==hashlib.sha256(encode(body).encode()).hexdigest(),"raw checksum mismatch")
    require(scope_ok(raw,sid) and raw.get("url")==expected_url,"raw scope or URL mismatch")
    require(raw.get("status")=="captured","capture failed")
    at=dt.datetime.fromisoformat(raw["observed_at"].replace("Z","+00:00"))
    require(at.tzinfo is not None,"missing timezone")
    snapshots=raw.get("snapshots",[])
    require(snapshots and all(s.get("text_truncated") is False for s in snapshots),"raw text clipped or missing")
    return {"url":expected_url,"raw_path":path,"record_sha256":checksum,
            "observed_at":raw["observed_at"],"kind":raw["kind"],
            "text":"\n".join(s["visible_text"] for s in snapshots),
            "pagination":[p for s in snapshots for p in s.get("pagination_controls",[])],
            "links":raw.get("candidate_links",[]),"snapshot_count":len(snapshots)}

def capture(ref,sid,url):
    bundle=git_json(ref,PREFIX+sid+"/bundle.json")
    require(scope_ok(bundle,sid),"bundle scope mismatch")
    rows=[o for o in bundle["observations"] if o["url"]==url]
    require(len(rows)==1,"missing or duplicate observation")
    o=rows[0]; p=o["raw_path"]
    require(p.startswith(PREFIX+sid+"/observations/") and ".." not in p.split("/"),"unexpected raw path")
    return read_capture(git_json(ref,p),sid,url,p,o["raw_record_sha256"])

def quote(p,value):
    require(value and value in p["text"],"quote not present in raw record")
    return {k:p[k] for k in ("url","raw_path","record_sha256","observed_at")} | {"quote":value}

def complete_listing(p):
    require(p["kind"]=="listing" and p["snapshot_count"]==1 and not p["pagination"],"listing incomplete or paginated")

def result(sid,ledger,packet,**extra):
    return {"source":sid,"classification":"DIAGNOSTIC_SELECTION_ONLY",
            "canonical_reviews_added":0,"ledger":ledger,"model_packet":packet,**extra}

def lumen(listing,details):
    """Specific to the year-grouped Lumen single-session event archive."""
    complete_listing(listing)
    lines=listing["text"].splitlines()
    require(lines.count("Events")==1,"missing or duplicate event section")
    require(sum(s.startswith("100 musicians, composers and performers") for s in lines)==1,"archive footer missing")
    a=lines.index("Events")+1
    z=next(i for i,s in enumerate(lines) if s.startswith("100 musicians, composers and performers"))
    lines=[x for x in lines[a:z] if x.strip()]
    links=[x for x in listing["links"] if urlsplit(x["url"]).path.startswith("/events/") and x["url"]!=listing["url"]]
    year=None; i=0; ledger=[]; used=set(); counts=collections.Counter()
    while i<len(lines):
        if re.fullmatch(r"\d{4}",lines[i]):
            year=int(lines[i]); i+=1; continue
        require(year is not None and i+1<len(lines),"unknown archive layout")
        title=lines[i]; i+=1
        upcoming=i<len(lines) and lines[i]=="UPCOMING"
        if upcoming: i+=1
        require(i<len(lines),"missing occurrence line")
        row=lines[i]; i+=1
        require(re.search(r"\d{1,2}:\d{2}-\d{1,2}:\d{2}",row),"not a recognized single-session row")
        exact=normalized(title+(" UPCOMING " if upcoming else " ")+row)
        matches=[l for l in links if normalized(l["label"])==exact and l["url"] not in used]
        require(len(matches)==1,"listing-to-link association ambiguous")
        url=matches[0]["url"]; used.add(url); counts[year]+=1
        entry={"title":title,"url":url,"archive_year":year,
               "listing_evidence":quote(listing,row),"state":"unresolved"}
        dates=[]
        if upcoming:
            match=DATE_EN.search(row.title())
            if match: dates.append((english_date(match.group()),quote(listing,row)))
        if url in details:
            p=details[url]; m=re.findall(r"(?:^|\n)DATE\n\n([^\n]+)",p["text"])
            if len(m)==1:
                dates.append((english_date(m[0]),quote(p,m[0])))
            else:
                entry["reason"]="detail date missing or ambiguous"
                ledger.append(entry); continue
        if dates:
            d=dates[0][0]
            if d and d.year==year and all(x[0]==d for x in dates):
                entry.update(state=interval(d,d),date=d.isoformat(),date_evidence=[x[1] for x in dates])
            else: entry["reason"]="invalid or conflicting detail/listing date"
        elif not upcoming and year<START.year and dt.date(year+1,1,1)<START:
            # The particular single-session archive allows this coarse bound;
            # never generalize year headers to long-running exhibits.
            entry.update(state="outside",basis="single-session archive year entirely before window")
        else: entry["reason"]="full date not established"
        ledger.append(entry)
    require(len(used)==len(links)==len(ledger),"unaccounted listing links")
    keep=[x for x in ledger if x["state"]!="outside"]
    # The dated exclusion summary carries provenance; full outside ledger is retained
    # separately and never presented as a fresh review.
    packet={"scope":SCOPE,"source": "lumen-project","counts":dict(sorted(counts.items())),
            "listing":quote(listing,"Events"),"retained":keep,
            "dated_exclusions":[{"date":e["date"],"date_evidence":e["date_evidence"]} for e in ledger if e["state"]=="outside" and "date" in e]}
    return result("lumen-project",ledger,packet,counts=dict(sorted(counts.items())),
                  model_needed=bool(keep),unresolved=sum(e["state"]=="unresolved" for e in ledger))

def fallan(listing,details):
    complete_listing(listing)
    require("WHAT'S ON\nALL\nCONCERT\nCLUB\nFESTIVAL\nOTHER\n" in listing["text"] and "\nSTAY UPDATED\n" in listing["text"],"unknown ALL calendar layout")
    body=listing["text"].split("WHAT'S ON\nALL\nCONCERT\nCLUB\nFESTIVAL\nOTHER\n",1)[1].split("\nSTAY UPDATED\n",1)[0]
    lines=body.splitlines()
    links=[l for l in listing["links"] if urlsplit(l["url"]).path.startswith("/whats-on/")]
    used=set(); ledger=[]
    for i,line in enumerate(lines):
        if not DATE_CARD.fullmatch(line): continue
        require(i+1<len(lines),"missing card title")
        title=lines[i+1]; prefix=normalized(line+" "+title)
        matches=[l for l in links if prefix in normalized(l["label"]) and l["url"] not in used]
        require(len(matches)==1,"date/title association ambiguous")
        url=matches[0]["url"]; used.add(url)
        d=english_date(line,"%b %d, %Y"); state=interval(d,d)
        entry={"url":url,"title":title,"date":d.isoformat() if d else None,
               "state":state,"listing_evidence":quote(listing,line+"\n"+title)}
        if state!="outside":
            if url not in details:
                entry["state"]="unresolved"; entry["reason"]="original detail missing"
            else:
                p=details[url]
                entry["detail"]=quote(p,p["text"]) # preserve all relevant original description and conflicting times
        ledger.append(entry)
    require(len(used)==len(links)==len(ledger),"unaccounted listing cards or links")
    keep=[x for x in ledger if x["state"]!="outside"]
    return result("fallan",ledger,{"scope":SCOPE,"source":"fallan","retained":keep},
                  model_needed=bool(keep),unresolved=sum(e["state"]=="unresolved" for e in ledger))

def cinema(listing):
    """Date-group selection only. The raw 'Biljetter' labels do not establish link-to-row mapping."""
    complete_listing(listing)
    text=listing["text"]
    require("Alla datum\n" in text and "\nBIO FÅGEL BLÅ\nSkeppargatan" in text,"unexpected programme layout")
    first=next(DAY_HEADING.finditer(text),None)
    require(first is not None,"no day headings")
    available=[dt.date.fromisoformat(x) for x in re.findall(r"^\d{4}-\d{2}-\d{2}$",text[:first.start()],re.M)]
    programme=text[first.start():].split("\nBIO FÅGEL BLÅ\nSkeppargatan",1)[0]
    groups=list(DAY_HEADING.finditer(programme))
    require(len(available)==len(set(available))==len(groups),"day filter and headings disagree")
    ledger=[]; used=set()
    for i,m in enumerate(groups):
        options=[d for d in available if d.day==int(m[2]) and d.month==SWEDISH_MONTHS.get(m[3].casefold()) and SWEDISH_DAYS[d.weekday()]==m[1]]
        require(len(options)==1 and options[0] not in used,"heading date ambiguous")
        d=options[0]; used.add(d)
        block=programme[m.start():groups[i+1].start() if i+1<len(groups) else len(programme)].strip()
        n=sum(s=="Biljetter" for s in block.splitlines())
        titles=[s for s in block.splitlines() if re.search(r"\s\d{1,2}:\d{2}$",s)]
        require(n>0 and n==len(titles),"session title/ticket count mismatch")
        ledger.append({"date":d.isoformat(),"sessions":n,"state":interval(d,d),"evidence":quote(listing,block)})
    links=[l["url"] for l in listing["links"] if "?showtime=" in l["url"]]
    require(len(set(links))==len(links)==sum(e["sessions"] for e in ledger),"session URL count mismatch")
    keep=[x for x in ledger if x["state"]!="outside"]
    return result("bio-fagel-bla",ledger,{"scope":SCOPE,"source":"bio-fagel-bla",
                  "retained_date_groups":keep,"unresolved_url_mapping":links},
                  model_needed=True,unresolved=len(links),url_mapping_verified=False,
                  sessions=sum(x["sessions"] for x in ledger),retained_sessions=sum(x["sessions"] for x in keep))

def index_case(home,detail):
    """One named exhibition only; does not establish full source coverage."""
    span="20 November 2026–14 February 2027"
    closure="Index is closed 19 December 2026- 6 January 2027"
    regular="Thu/Fri 12:00 – 18:00\nSat/Sun 12:00 – 16:00"
    last="Index is open with normal visiting hours until Friday 18 December."
    facts=[quote(detail,span),quote(home,closure),quote(home,regular),quote(home,last)]
    a,b=(dt.datetime.strptime(s,"%d %B %Y").date() for s in span.split("–"))
    c,e=(dt.datetime.strptime(s.strip(),"%d %B %Y").date() for s in closure.removeprefix("Index is closed ").split("-"))
    dates=[START+dt.timedelta(days=i) for i in range((END-START).days+1)]
    dates=[d.isoformat() for d in dates if a<=d<=b and d.weekday() in (3,4,5,6) and not c<=d<=e]
    return result("index",[],{"scope":SCOPE,"source":"index","exhibition_end":b.isoformat(),"visit_dates":dates,
                  "admission":None,"admission_status":"not established by the supplied pages",
                  "date_evidence":facts,"exhibition_detail":quote(detail,detail["text"])},
                  model_needed=True,unresolved=0,partial_question_only=True)

def abstain(sid,page,reason,excerpt):
    return result(sid,[],{"scope":SCOPE,"source":sid,"status":"unresolved","reason":reason,
                  "evidence":[quote(page,excerpt)],"unresolved_urls":[x["url"] for x in page["links"]]},
                  model_needed=False,unresolved=1)

LUMEN="https://lumenproject.se/events/"
FALLAN="https://www.fallan.nu/whats-on"
LUMEN_DETAILS=["lumen-project-autumn-1511/","lumen-autumn/","lumen-project-spring-222/","lumen-project-winter-2112/"]
FALLAN_DETAILS=["eken-marknad---christmas-market-3","cory-wong","slakta-comedy"]
INDEX_DETAIL="https://indexfoundation.se/exhibitions/jjjjjerome-ellis-an-unfinished-calendar-that-commemorates-slaves-escaping-their-enslavers-1673-1886"
ANDETAG="https://www.andetag.museum/en/stockholm/"

def load_cases():
    l=capture(ORIGINAL,"lumen-project",LUMEN)
    ld={LUMEN+x:capture(ORIGINAL,"lumen-project",LUMEN+x) for x in LUMEN_DETAILS}
    f=capture(HOLDOUT,"fallan",FALLAN)
    fd={FALLAN+"/"+x:capture(HOLDOUT,"fallan",FALLAN+"/"+x) for x in FALLAN_DETAILS}
    bio=capture(HOLDOUT,"bio-fagel-bla","https://biofagelbla.se/program/")
    home=capture(ORIGINAL,"index","https://indexfoundation.se/")
    detail=capture(ORIGINAL,"index",INDEX_DETAIL)
    an=capture(ORIGINAL,"andētāg",ANDETAG)
    hours=capture(ORIGINAL,"andētāg",ANDETAG+"opening-hours/")
    natt=capture(HOLDOUT,"nattljud","https://nattljud.se/en")
    klub=capture(HOLDOUT,"klubb-kaprifol","https://klubb-kaprifol.se/")
    return l,ld,f,fd,bio,home,detail,an,hours,natt,klub

class Tests(unittest.TestCase):
    def test_intervals(self):
        for a,b,want in [(START,START,"overlap"),(END,END,"overlap"),
                         (dt.date(2026,11,20),dt.date(2027,2,14),"overlap"),
                         (dt.date(2026,12,12),dt.date(2026,12,13),"overlap"),
                         (dt.date(2026,12,1),dt.date(2026,12,12),"outside"),
                         (dt.date(2026,12,27),dt.date(2027,1,3),"outside"),
                         (START,None,"unresolved"),(END,START,"unresolved")]:
            self.assertEqual(interval(a,b),want)
    def test_dates(self):
        self.assertIsNone(english_date("Sunday, December 21"))
        self.assertIsNone(english_date("Monday, December 13, 2026"))
        self.assertIsNone(english_date("Sunday, February 30, 2026"))
        self.assertEqual(english_date("Sunday, December 13, 2026"),START)
    def test_incomplete_listing(self):
        for p in ({"kind":"listing","snapshot_count":1,"pagination":["next"]},{"kind":"listing","snapshot_count":2,"pagination":[]}):
            with self.assertRaises(ValueError): complete_listing(p)
    def test_missing_and_conflicting_detail(self):
        l,ld,*_=load_cases()
        key=LUMEN+"lumen-project-autumn-1511/"
        missing=lumen(l,{k:v for k,v in ld.items() if k!=key})
        self.assertEqual([x["state"] for x in missing["ledger"] if x["url"]==key],["unresolved"])
        self.assertTrue(missing["model_needed"])
        bad=dict(ld[key],text=ld[key]["text"].replace("Sunday, November 15, 2026","Sunday, December 21, 2025"))
        conflict=lumen(l,ld|{key:bad})
        self.assertEqual([x["state"] for x in conflict["ledger"] if x["url"]==key],["unresolved"])
    def test_missing_link_rejected(self):
        l,ld,*_=load_cases()
        with self.assertRaises(ValueError): lumen(dict(l,links=l["links"][:-1]),ld)
    def test_capture_integrity(self):
        row={"source_id":"lumen-project","issue_number":SCOPE[0],"window_start":SCOPE[1],"window_end":SCOPE[2],
             "url":LUMEN,"status":"captured","observed_at":"2026-12-11T08:00:00Z","kind":"listing",
             "snapshots":[{"text_truncated":True,"visible_text":"partial"}]}
        h=hashlib.sha256(encode(row).encode()).hexdigest()
        with self.assertRaisesRegex(ValueError,"clipped"): read_capture(row|{"record_sha256":h},"lumen-project",LUMEN,"test",h)
        with self.assertRaisesRegex(ValueError,"checksum"): read_capture(row|{"record_sha256":h},"lumen-project",LUMEN,"test","wrong")

def main(out):
    started=time.perf_counter()
    l,ld,f,fd,bio,home,detail,an,hours,natt,klub=load_cases()
    cases=[]
    # These are independently established expected facts, not model inputs.
    tests=[
        ("lumen-project",lambda:lumen(l,ld),lambda r:len(r["ledger"])==33 and all(x["state"]=="outside" for x in r["ledger"]) and not r["model_needed"]),
        ("fallan",lambda:fallan(f,fd),lambda r:len(r["ledger"])==52 and {x["url"] for x in r["ledger"] if x["state"]=="overlap"}==set(fd) and r["unresolved"]==0),
        ("bio-fagel-bla",lambda:cinema(bio),lambda r:len(r["ledger"])==24 and r["sessions"]==68 and r["retained_sessions"]==47 and r["unresolved"]==68 and not r["url_mapping_verified"]),
        ("index",lambda:index_case(home,detail),lambda r:r["model_packet"]["visit_dates"]==["2026-12-13","2026-12-17","2026-12-18"] and r["model_packet"]["exhibition_end"]=="2027-02-14" and r["model_packet"]["admission"] is None),
        ("andētāg",lambda:abstain("andētāg",hours,"Holiday booking calendar not supplied; regular hours do not establish actual holiday availability.","For holiday opening hours, see our booking calendar."),lambda r:r["unresolved"]==1),
        ("nattljud",lambda:abstain("nattljud",natt,"Explicit coverage cap; date-filtered pages required.","Showing 200 of 333 gigs. Pick a date to see the rest."),lambda r:r["unresolved"]==1),
        ("klubb-kaprifol",lambda:abstain("klubb-kaprifol",klub,"Year not established; no calendar exclusion.","Club Night, March 15th"),lambda r:r["unresolved"]==1),
    ]
    baseline={"lumen-project":[l,*ld.values()],"fallan":[f,*fd.values()],"bio-fagel-bla":[bio],"index":[home,detail],"andētāg":[an,hours],"nattljud":[natt],"klubb-kaprifol":[klub]}
    for sid,fn,oracle in tests:
        try:
            r=fn()
            original=[{k:p[k] for k in ("url","observed_at","record_sha256","text")} for p in baseline[sid]]
            r.update(passed=bool(oracle(r)),original_json_chars=len(encode(original)),selected_json_chars=len(encode(r["model_packet"])))
        except Exception as exc:
            r={"source":sid,"passed":False,"error":repr(exc),"classification":"UNRESOLVED_DIAGNOSTIC"}
        cases.append(r)
        print(json.dumps({k:v for k,v in r.items() if k not in ("ledger","model_packet")},ensure_ascii=False),flush=True)
    report={"classification":"READ_ONLY_SELECTION_PILOT_NOT_EDITORIAL_CLOSURE","original_ref":ORIGINAL,"heldout_ref":HOLDOUT,
            "cases":cases,"quality_gate_passed":all(r["passed"] for r in cases),
            "elapsed_seconds":round(time.perf_counter()-started,3),"inference_calls":0,"canonical_reviews_added":0,"emails_sent":0}
    out.mkdir(parents=True,exist_ok=True)
    (out/"selection-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("SELECTION_GATE",report["quality_gate_passed"],"CASES",sum(r["passed"] for r in cases),"/",len(cases),"SECONDS",report["elapsed_seconds"])
    return report["quality_gate_passed"]

if __name__=="__main__":
    if "--test" in sys.argv:
        unittest.main(argv=[sys.argv[0]],verbosity=2)
    else:
        sys.exit(0 if main(Path("selection-results")) else 1)
