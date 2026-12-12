"""Optional source-specific screening URL context from the actual public DOM.

This is discovery evidence only, not stock, editorial eligibility, or coverage.
If layout/counts/URL association fail, retain all ordinary discovery links.
No fixed issue dates, no login, no clicks, no writes.
"""
import collections
import datetime as dt
import re
from urllib.parse import urlsplit, parse_qs

URL="https://biofagelbla.se/program/"
DAY_HEADING = re.compile(r"^(Måndag|Tisdag|Onsdag|Torsdag|Fredag|Lördag|Söndag), (\d{1,2})(?:st|nd|rd|th) ([A-Za-zÅÄÖåäö]+)$", re.M)
SWEDISH_DAYS = "Måndag Tisdag Onsdag Torsdag Fredag Lördag Söndag".split()
SWEDISH_MONTHS = {m.casefold():i for i,m in enumerate("Januari Februari Mars April Maj Juni Juli Augusti September Oktober November December".split(),1)}
MAX_ASSOCIATIONS=300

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
    first=next(DAY_HEADING.finditer(text),None)
    require(first and "Alla datum\n" in text and "\nBIO FÅGEL BLÅ\nSkeppargatan" in text,"unrecognized complete listing layout")
    available=[dt.date.fromisoformat(x) for x in re.findall(r"^\d{4}-\d{2}-\d{2}$",text[:first.start()],re.M)]
    programme=text[first.start():].split("\nBIO FÅGEL BLÅ\nSkeppargatan",1)[0]
    groups=list(DAY_HEADING.finditer(programme))
    require(len(available)==len(set(available))==len(groups),"day filter options differ from heading count")
    result={}
    for i,m in enumerate(groups):
        options=[d for d in available if d.day==int(m[2]) and d.month==SWEDISH_MONTHS.get(m[3].casefold()) and SWEDISH_DAYS[d.weekday()]==m[1]]
        require(len(options)==1 and m[0] not in result,"date heading unresolved")
        block=programme[m.start():groups[i+1].start() if i+1<len(groups) else len(programme)].strip()
        titles=[x.strip() for x in block.splitlines() if re.search(r"\s\d{1,2}:\d{2}$",x.strip())]
        require(titles and len(titles)==sum(x.strip()=="Biljetter" for x in block.splitlines()),"session counts disagree")
        result[m[0]]={"date":options[0].isoformat(),"titles":titles}
    return result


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
    return {"status":"associated" if not errors else "unresolved",
            "listing_dates":len(days),"listing_sessions":sum(wanted.values()),
            "visible_anchors":len(raw["anchors"]),"mapped_unique_urls":len(mapped),
            "mappings":list(mapped.values()) if not errors else [],"errors":errors[:5]}

async def associate(page,snapshots):
    """An optional bounded metadata enhancement; never turn a valid capture into a failure."""
    try:
        require(page.url==URL and len(snapshots)==1,"unexpected programme URL or pagination")
        s=snapshots[0]
        require(s.get("url")==URL and s.get("text_truncated") is False and not s.get("pagination_controls"),"incomplete programme capture")
        anchors=await page.evaluate(DOM)
        require(isinstance(anchors,list) and 0<len(anchors)<=MAX_ASSOCIATIONS,"association count outside bound")
        return validate({"visible_text":s["visible_text"],"anchors":anchors,"pagination_controls":s.get("pagination_controls",[])})
    except Exception as exc:
        return {"status":"unresolved","reason":str(exc)[:240],"mappings":[]}
