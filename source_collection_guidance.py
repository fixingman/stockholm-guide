"""Conservative, reusable collection hints. Not event verification or source closure."""
import re
import json
from datetime import date
from urllib.parse import urlsplit, unquote

COUNT_RE=re.compile(r"\b(?:showing|visar)\s+(\d+)\s+(?:of|av)\s+(\d+)\b",re.I)
NEXT_LABELS={"nästa sida","next page","visa fler","ladda fler","load more","show more",
             "more events","visa fler evenemang","visa fler filmer","show more films"}

def count_gaps(text):
    return [{"shown":int(m[1]),"total":int(m[2]),"quote":m[0]}
            for m in COUNT_RE.finditer(text) if int(m[1])<int(m[2])]

def other_city_navigation(source_id,url):
    """Known explicit alternate-city programme paths only, never infer from title."""
    try: path=unquote(urlsplit(url).path).lower()
    except (ValueError,TypeError):return False
    if source_id=="cinemateket-stockholm":
        return bool(re.search(r"/cinemateket-(?:goteborg|göteborg|malmo|malmö)(?:/|$)",path))
    if source_id=="moderna-museet-stockholm":
        return bool(re.match(r"^/(?:en|sv)/(?:malmo|malmö)(?:/|$)",path))
    return False

def listing_guidance(snapshots):
    """Record observable reasons to continue, including gaps hidden by text caps."""
    out=[]
    for s in snapshots:
        gaps=count_gaps(s.get("visible_text",""))
        # A newer collector may count the whole visible DOM before clipping.
        for gap in s.get("full_text_count_gaps",[]):
            if gap not in gaps: gaps.append(gap)
        out.append({"url":s.get("url"),"count_gaps":gaps,
                    "raw_text_truncated":s.get("text_truncated") is not False,
                    "pagination_controls":s.get("pagination_controls",[]),
                    "pagination_error":s.get("pagination_error"),
                    "structured_event_count":len(s.get("structured_events",[])),
                    "structured_extraction_incomplete":bool(s.get("structured_extraction_incomplete"))})
    return out

def next_public_listing_urls(records,allowed):
    """Exact observed forward links, not synthesized offsets, dates or query URLs.

    Only the final snapshot of a capture offers a continuation. A URL already
    read in any snapshot or observation is not a new continuation. Button-only
    controls are unresolved; we never invent a URL for a button.
    """
    listings=[r for r in records if r.get("kind")=="listing" and r.get("status")=="captured"]
    seen={r["url"] for r in records}
    seen.update(s.get("url") for r in listings for s in r.get("snapshots",[]))
    found={}
    for r in listings:
        snapshots=r.get("snapshots",[])
        if not snapshots:continue
        s=snapshots[-1]
        try: origin=urlsplit(s.get("url") or r["url"])
        except ValueError:continue
        for control in s.get("pagination_controls",[]):
            if not isinstance(control,dict):continue
            u=control.get("href")
            if not isinstance(u,str) or u in seen or not allowed(u):continue
            try: target=urlsplit(u)
            except ValueError:continue
            if (target.netloc.lower()!=origin.netloc.lower() or target.fragment or
                " ".join(control.get("text","").lower().split()) not in NEXT_LABELS or
                other_city_navigation(r["source_id"],u)):continue
            found.setdefault(u,"listing")
    return list(found.items())


# Only explicit machine-readable schema.org event nodes. The original captured
# fields are evidence leads, not verified dates, stock or source completeness.
EVENT_TYPES={"Event","MusicEvent","DanceEvent","TheaterEvent","ScreeningEvent",
             "ExhibitionEvent","LiteraryEvent","VisualArtsEvent","Festival",
             "EducationEvent","SocialEvent","ComedyEvent","BusinessEvent",
             "ChildrensEvent","FoodEvent","SportsEvent","PublicationEvent"}
MAX_STRUCTURED_EVENTS=300
MAX_STRUCTURED_SCRIPT_CHARS=120000
MAX_STRUCTURED_SCRIPTS=20

def structured_events(scripts, *, incomplete=False):
    rows=[]; seen=set(); errors=0
    def visit(value,depth=0):
        nonlocal incomplete
        if depth>20:
            incomplete=True;return
        if isinstance(value,list):
            for x in value:visit(x,depth+1)
        elif isinstance(value,dict):
            types=value.get("@type",[])
            if isinstance(types,str): types=[types]
            if not isinstance(types,list):types=[]
            kinds={t.rsplit("/",1)[-1] for t in types if isinstance(t,str)}
            if kinds & EVENT_TYPES:
                fields={}
                for k in ("@type","@id","name","url","startDate","endDate","eventStatus","location","offers","eventSchedule"):
                    if k not in value:continue
                    v=value[k]
                    if len(json.dumps(v,ensure_ascii=False))>8000:
                        incomplete=True;continue
                    fields[k]=v
                key=json.dumps(fields,ensure_ascii=False,sort_keys=True)
                if key not in seen:
                    if len(rows)>=MAX_STRUCTURED_EVENTS:incomplete=True;return
                    seen.add(key);rows.append(fields)
            for k in ("@graph","mainEntity","itemListElement","item","subEvent","event"):
                if k in value:visit(value[k],depth+1)
    if len(scripts)>MAX_STRUCTURED_SCRIPTS:incomplete=True
    for raw in scripts[:MAX_STRUCTURED_SCRIPTS]:
        if not isinstance(raw,str) or len(raw)>MAX_STRUCTURED_SCRIPT_CHARS:
            incomplete=True;continue
        try:visit(json.loads(raw))
        except (ValueError,TypeError,RecursionError):errors+=1;incomplete=True
    return {"structured_events":rows,"structured_extraction_incomplete":incomplete,
            "structured_parse_errors":errors,"structured_script_count":len(scripts)}

def tickster_page_dates(snapshot):
    """Recognize the actual date line immediately before each Köp link.
    Missing/ambiguous rows prevent a date-window inference.
    """
    lines=[x.strip() for x in snapshot.get("visible_text","").splitlines() if x.strip()]
    months={m:i for i,m in enumerate("jan feb mar apr maj jun jul aug sep okt nov dec".split(),1)}
    dates=[]
    for i,line in enumerate(lines):
        if line!="Köp":continue
        if not i:return []
        m=re.fullmatch(r"(\d{1,2}) ([a-zåäö]{3}) (\d{4}), .+",lines[i-1],re.I)
        if not m or m[2].lower() not in months:return []
        try:dates.append(date(int(m[3]),months[m[2].lower()],int(m[1])))
        except ValueError:return []
    return dates

def continuation_window_hint(record,snapshot,end):
    """Conservative scheduling hint only; never certifies window exhaustion."""
    if record.get("source_id")!="tickster-stockholm" or snapshot.get("text_truncated") is not False:
        return "unknown"
    dates=tickster_page_dates(snapshot)
    if not dates or dates!=sorted(dates):return "unknown"
    if min(dates)>end:return "later_page_hint"
    return "potential_window_page"
