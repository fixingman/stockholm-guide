"""Conservative, reusable collection hints. Not event verification or source closure."""
import re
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
