"""Read one public cinema listing and test date/title-to-booking-URL association.

No booking navigation, account, submission, source_scan, canonical write or email.
This is a diagnostic of DOM linkage, not an eligibility or stock check.
"""
import asyncio
import collections
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import evidence_selection_pilot as sel

URL="https://biofagelbla.se/program/"
OUT=Path("cinema-dom-results")
START,END=sel.START,sel.END

# Capture each link's actual visible row and containing date group. A positional
# pairing of an unrelated flat list of links and titles is not accepted.
DOM=r"""() => {
 const valid = a => {
   try {
     const u=new URL(a.href);
     return u.protocol==='https:' && u.hostname==='biofagelbla.se' &&
            u.pathname.startsWith('/movie/') && /^\d+$/.test(u.searchParams.get('showtime')||'');
   } catch { return false; }
 };
 const visible = a => a.getClientRects().length>0 && getComputedStyle(a).visibility!=='hidden';
 const unique = el => [...new Set([...el.querySelectorAll('a[href]')].filter(a=>valid(a)&&visible(a)).map(a=>a.href))];
 const day=/^(Måndag|Tisdag|Onsdag|Torsdag|Fredag|Lördag|Söndag), \d{1,2}(st|nd|rd|th) [A-Za-zÅÄÖåäö]+$/;
 const title=/\S\s\d{1,2}:\d{2}$/;
 const anchors=[...document.querySelectorAll('a[href]')].filter(a=>valid(a)&&visible(a));
 return anchors.map(a=>{
   let node=a.parentElement, row=null, group=null;
   for(let depth=1;node&&depth<=14;depth++,node=node.parentElement){
     if(node===document.body || node===document.documentElement) break;
     const text=(node.innerText||'').trim();
     const lines=text.split(/\n/).map(x=>x.trim()).filter(Boolean);
     const links=unique(node);
     const titles=lines.filter(x=>title.test(x));
     const days=lines.filter(x=>day.test(x));
     if(!row && links.length===1 && links[0]===a.href && titles.length===1 &&
          lines.includes('Biljetter') && text.length<=1800 && days.length===0){
       row={title_time:titles[0],text,depth,tag:node.tagName};
     }
     if(!group && days.length===1 && links.includes(a.href) && text.length<=12000){
       group={heading:days[0],depth,tag:node.tagName,links};
     }
     if(row && group) break;
   }
   return {url:a.href,label:(a.innerText||'').trim(),row,group};
 });
}"""

def require(ok,msg):
    if not ok: raise ValueError(msg)

def listing_rows(text):
    first=next(sel.DAY_HEADING.finditer(text),None)
    require(first and "Alla datum\n" in text and "\nBIO FÅGEL BLÅ\nSkeppargatan" in text,"unrecognized complete listing layout")
    available=[dt.date.fromisoformat(x) for x in re.findall(r"^\d{4}-\d{2}-\d{2}$",text[:first.start()],re.M)]
    programme=text[first.start():].split("\nBIO FÅGEL BLÅ\nSkeppargatan",1)[0]
    groups=list(sel.DAY_HEADING.finditer(programme))
    require(len(available)==len(set(available))==len(groups),"day filter options differ from heading count")
    result={}
    for i,m in enumerate(groups):
        options=[d for d in available if d.day==int(m[2]) and d.month==sel.SWEDISH_MONTHS.get(m[3].casefold()) and sel.SWEDISH_DAYS[d.weekday()]==m[1]]
        require(len(options)==1 and m[0] not in result,"date heading unresolved")
        block=programme[m.start():groups[i+1].start() if i+1<len(groups) else len(programme)].strip()
        titles=[x.strip() for x in block.splitlines() if re.search(r"\s\d{1,2}:\d{2}$",x.strip())]
        require(titles and len(titles)==sum(x.strip()=="Biljetter" for x in block.splitlines()),"session counts disagree")
        result[m[0]]={"date":options[0].isoformat(),"titles":titles}
    return result

async def read():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser=await p.chromium.launch(headless=True)
        try:
            page=await browser.new_page(viewport={"width":1200,"height":850})
            async def restrict(route):
                request=route.request
                if request.is_navigation_request() and request.frame==page.main_frame and (urlsplit(request.url).scheme!="https" or urlsplit(request.url).hostname!="biofagelbla.se"):
                    await route.abort()
                else: await route.continue_()
            await page.route("**/*",restrict)
            response=await page.goto(URL,wait_until="domcontentloaded",timeout=12000)
            require(response and response.status<400 and page.url==URL,"original public listing unavailable")
            await page.wait_for_timeout(900)
            text=await page.locator("body").inner_text(timeout=5000)
            require(0<len(text)<=24000,"listing exceeds existing capture bound")
            anchors=await page.evaluate(DOM)
            controls=await page.locator("a, button").evaluate_all("""nodes=>nodes.filter(n=>/^(load more|show more|visa fler|ladda fler|nästa sida|next page)$/i.test((n.innerText||n.getAttribute('aria-label')||'').trim())).map(n=>({label:n.innerText,href:n.href||null}))""")
            return {"source_id":"bio-fagel-bla","url":page.url,"observed_at":dt.datetime.now(dt.timezone.utc).isoformat(),"status":response.status,"visible_text":text,"anchors":anchors,"pagination_controls":controls}
        finally: await browser.close()

def validate(raw):
    require(not raw["pagination_controls"],"pagination unresolved")
    days=listing_rows(raw["visible_text"])
    wanted=collections.Counter((v["date"],t) for v in days.values() for t in v["titles"])
    mapped={}; errors=[]
    for a in raw["anchors"]:
        u=urlsplit(a["url"]); q=parse_qs(u.query)
        if not (u.scheme=="https" and u.hostname=="biofagelbla.se" and u.path.startswith("/movie/") and len(q.get("showtime",[]))==1 and q["showtime"][0].isdigit()):
            errors.append({"url":a["url"],"reason":"not an original screening URL"}); continue
        row=a.get("row"); g=a.get("group")
        if not row or not g or g["heading"] not in days or a["url"] not in g["links"]:
            errors.append({"url":a["url"],"reason":"unique DOM row/date group not established"}); continue
        day=days[g["heading"]]["date"]
        title=row["title_time"]
        if title not in days[g["heading"]]["titles"] or row["text"] not in raw["visible_text"]:
            errors.append({"url":a["url"],"reason":"row text inconsistent with original listing"}); continue
        value={"url":a["url"],"date":day,"title_time":title,"heading":g["heading"],"row":row,"group_depth":g["depth"]}
        if a["url"] in mapped and mapped[a["url"]]!=value:
            errors.append({"url":a["url"],"reason":"conflicting duplicate URL context"})
        else: mapped[a["url"]]=value
    actual=collections.Counter((x["date"],x["title_time"]) for x in mapped.values())
    if actual!=wanted:
        errors.append({"reason":"DOM mappings do not exhaust exact date/title multiset",
                       "missing":[[k[0],k[1],v] for k,v in (wanted-actual).items()],
                       "extra":[[k[0],k[1],v] for k,v in (actual-wanted).items()]})
    kept=[x for x in mapped.values() if START<=dt.date.fromisoformat(x["date"])<=END]
    return {"classification":"PUBLIC_DOM_ASSOCIATION_DIAGNOSTIC_ONLY","listing_dates":len(days),"listing_sessions":sum(wanted.values()),
            "visible_anchors":len(raw["anchors"]),"mapped_unique_urls":len(mapped),"in_window_mapped":len(kept),
            "association_gate_passed":not errors,"errors":errors,"mappings":list(mapped.values()),
            "canonical_reviews_added":0,"emails_sent":0}

def main():
    OUT.mkdir(exist_ok=True)
    try:
        raw=asyncio.run(read())
        raw_bytes=json.dumps(raw,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        digest=hashlib.sha256(raw_bytes).hexdigest()
        (OUT/"raw-observation.json").write_bytes(raw_bytes)
        report=validate(raw)
        report.update(observed_at=raw["observed_at"],raw_sha256=digest)
    except Exception as exc:
        report={"classification":"PUBLIC_DOM_ASSOCIATION_DIAGNOSTIC_ONLY","association_gate_passed":False,"error":repr(exc),"canonical_reviews_added":0,"emails_sent":0}
    (OUT/"association-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print("CINEMA_ASSOCIATION",json.dumps({k:v for k,v in report.items() if k not in ("mappings","errors")},ensure_ascii=False),flush=True)
    if report.get("errors"): print("UNRESOLVED_EXAMPLES",json.dumps(report["errors"][:3],ensure_ascii=False))

if __name__=="__main__": main()
