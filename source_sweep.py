#!/usr/bin/env python3
"""Public no-login discovery preflight for EVERY registered Stockholm source.

This is an index-page discovery PROBE, not a human/AI editorial verification.
It never marks any source as reviewed, verifies no event date or booking stock,
does not read subscriber data, and does not send email. A private/blocked source
remains blocked, not silently counted as scanned. The editorial source-coverage
audit is a separate mandatory Sunday release gate (from Issue 006).
"""
import argparse
import hashlib
import json
import re
import ssl
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

USER_AGENT = "StockholmGuideDiscovery/1.0 (+public event discovery; no login)"
LINK_PATTERN = re.compile(
    r"event|events|evenemang|kalender|calendar|whats.on|what.s.on|program|"
    r"konsert|utst[aä]ll|exhibit|performance|show|ticket|biljett|"
    r"workshop|ritkurs|croquis|session|samtal|talk|festival|"
    r"\b20\d{2}\b|\b(?:january|januari|february|februari|march|mars|april|may|maj|june|juni|july|juli|august|augusti|september|october|oktober|november|december)\b|\b(?:jan|feb|mar|apr|jun|jul|aug|sep|oct|okt|nov|dec)\b", re.I
)
SKIP_PATH = re.compile(
    r"login|signin|signup|register|account|privacy|cookie|"
    r"gdpr|contact|about|support|terms|mailto:", re.I
)
MAX_READ = 4_000_000
# Network reads are bounded, but discovered links are never silently clipped.


MAX_JSONLD_CHARS = 256_000
MAX_JSONLD_NODES = 5000


def structured_event_links(raw):
    """Public Schema.org JSON-LD pointers, discovery only, never verified facts.

    Handle arrays and @graph without trusting price/status or synthesizing a URL.
    Bounded parsing supplements ordinary anchors; it never proves completeness.
    """
    if not isinstance(raw, str) or len(raw) > MAX_JSONLD_CHARS:
        return []
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        return []
    stack, links, visited = [value], [], 0
    while stack and visited < MAX_JSONLD_NODES:
        node = stack.pop()
        visited += 1
        if isinstance(node, list):
            stack.extend(reversed(node[:MAX_JSONLD_NODES]))
        elif isinstance(node, dict):
            types = node.get("@type", [])
            types = types if isinstance(types, list) else [types]
            event = any(isinstance(t, str) and (
                t == "Event" or t.endswith("Event") and ":" not in t and "/" not in t
                or t.startswith(("https://schema.org/", "http://schema.org/")) and t.endswith("Event")
            ) for t in types)
            url = node.get("url")
            if event and isinstance(url, str) and url.strip():
                title = node.get("name") if isinstance(node.get("name"), str) else ""
                start = node.get("startDate") if isinstance(node.get("startDate"), str) else ""
                links.append((url, ("Event " + start[:35] + " " + title)[:140]))
            # Follow nested ItemList, graph, subEvent, and other JSON objects.
            stack.extend(reversed(list(node.values())[:MAX_JSONLD_NODES]))
    return links


class LinkExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None
        self.title_parts = []
        self.in_title = False
        self.jsonld = None
        self.jsonld_chars = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and (a.get("type") or "").lower().strip() == "application/ld+json":
            self.jsonld = []
            self.jsonld_chars = 0
        if tag == "a":
            self.current = [a.get("href", ""), []]
        if tag == "title":
            self.in_title = True
        if tag == "meta" and a.get("property") == "og:title" and a.get("content"):
            self.title_parts.append(a["content"])

    def handle_data(self, data):
        if self.jsonld is not None:
            self.jsonld_chars += len(data)
            if self.jsonld_chars <= MAX_JSONLD_CHARS:
                self.jsonld.append(data)
        if self.current is not None:
            self.current[1].append(data)
        if self.in_title:
            self.title_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.jsonld is not None:
            if self.jsonld_chars <= MAX_JSONLD_CHARS:
                self.links.extend(structured_event_links("".join(self.jsonld)))
            self.jsonld = None
        if tag == "a" and self.current is not None:
            self.links.append((self.current[0], " ".join(self.current[1]).strip()))
            self.current = None
        if tag == "title":
            self.in_title = False


def safe_https(url):
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


HTTP_CACHE_SCHEMA = "public-index-links-v1"
HTTP_CACHE_TTL = timedelta(hours=96)

def strong_etag(value):
    # A weak validator, wildcard, or malformed header is not a cache key.
    return isinstance(value, str) and len(value) <= 256 and bool(re.fullmatch(r'"[!#-~]*"', value))

def cache_digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()

def usable_cache(entry,url,at):
    if not isinstance(entry,dict) or entry.get("schema")!=HTTP_CACHE_SCHEMA or entry.get("url")!=url:
        return False
    if not strong_etag(entry.get("etag")) or not safe_https(url):
        return False
    if entry.get("sha256") != cache_digest({k:v for k,v in entry.items() if k!="sha256"}):
        return False
    try:
        observed=datetime.fromisoformat(entry["body_observed_at"].replace("Z","+00:00"))
        age=at-observed
        leads=entry["candidate_links"]
        return (timedelta(0)<=age<=HTTP_CACHE_TTL and isinstance(leads,list)
                and isinstance(entry.get("page_title"),str)
                and all(isinstance(row,dict) and safe_https(row.get("url",""))
                        and isinstance(row.get("label"),str) and row.get("unverified") is True
                        for row in leads))
    except (ValueError,TypeError,KeyError,AttributeError):
        return False

def cache_allowed(headers):
    # Only anonymous stable, public representations with a strong validator.
    control=(headers.get("Cache-Control") or "").lower()
    vary={v.strip().lower() for v in (headers.get("Vary") or "").split(",") if v.strip()}
    return (not re.search(r"(?:^|[, ])(?:private|no-store)(?:$|[, =])", control)
            and not headers.get("Set-Cookie")
            and vary <= {"accept","accept-encoding","user-agent"}
            and strong_etag(headers.get("ETag")))

def fetch(url, timeout=12, cache=None, at=None):
    """Bounded anonymous index probe, optionally revalidate its cached link extraction.

    A 304 validates the prior HTTP representation, not the live rendered DOM,
    individual event details or an editorial source review.
    """
    started = time.monotonic()
    at = at or datetime.now(timezone.utc)
    cached=cache if usable_cache(cache,url,at) else None
    headers={"User-Agent": USER_AGENT,"Accept":"text/html,application/xhtml+xml;q=0.9,*/*;q=0.7"}
    req = Request(url, headers=headers)
    if cached:
        # Never forward a source-specific validator along a redirect.
        req.add_unredirected_header("If-None-Match",cached["etag"])
    requests=1
    try:
        try:
            response=urlopen(req, timeout=timeout, context=ssl.create_default_context())
        except HTTPError as exc:
            if exc.code!=304:
                raise
            # Reuse only the exact anonymous URL/strong validator. Do not
            # update the time at which the body itself was actually observed.
            if (cached and exc.geturl()==url and exc.headers.get("ETag")==cached["etag"]
                    and cache_allowed(exc.headers)):
                exc.close()
                return {"url":url,"final_url":url,"http_code":304,"status":"reachable",
                        "page_title":cached["page_title"],"html_bytes_seen":0,"truncated":False,
                        "links":[(r["url"],r["label"]) for r in cached["candidate_links"]],
                        "body_observed_at":cached["body_observed_at"],"revalidated_at":at.isoformat(),
                        "cache_revalidated":True,"cache_entry":cached,"network_requests":requests,
                        "seconds":round(time.monotonic()-started,2)}
            exc.close()
            # Mismatched/unsolicited 304: one full fetch, never stale-as-fresh.
            requests+=1
            response=urlopen(Request(url,headers=headers),
                             timeout=timeout,context=ssl.create_default_context())
        with response:
            final = response.geturl()
            if not safe_https(final):
                return {"url": url, "status": "blocked", "error": "Redirected outside HTTPS", "seconds": round(time.monotonic()-started, 2),"network_requests":requests}
            code = response.status
            body = response.read(MAX_READ + 1)
            typ = response.headers.get("Content-Type", "")
            truncated = len(body) > MAX_READ
            if truncated:
                body = body[:MAX_READ]
            if "text/html" not in typ and "application/xhtml" not in typ:
                return {"url":url,"final_url":final,"http_code":code,"status":"non_html","error":typ[:120],"seconds":round(time.monotonic()-started,2),"network_requests":requests}
            charset=response.headers.get_content_charset() or "utf-8"
            try:
                html=body.decode(charset,errors="replace")
            except LookupError:
                html=body.decode("utf-8",errors="replace")
            parser=LinkExtractor()
            parser.feed(html)
            result={"url":url,"final_url":final,"http_code":code,"status":"reachable",
                    "page_title":" ".join(parser.title_parts).strip()[:160],
                    "html_bytes_seen":len(body),"truncated":truncated,"links":parser.links,
                    "body_observed_at":at.isoformat(),"cache_revalidated":False,"network_requests":requests,
                    "seconds":round(time.monotonic()-started,2)}
            if code==200 and final==url and not truncated and "\ufffd" not in html and cache_allowed(response.headers):
                entry={"schema":HTTP_CACHE_SCHEMA,"url":url,"etag":response.headers["ETag"],
                       "body_observed_at":at.isoformat(),"page_title":result["page_title"],
                       "candidate_links":discover_links(final,parser.links)}
                result["cache_entry"]=entry | {"sha256":cache_digest(entry)}
            return result
    except HTTPError as exc:
        return {"url":url,"http_code":exc.code,"status":"blocked" if exc.code in (401,403,429) else "http_error",
                "error":f"HTTP {exc.code}","seconds":round(time.monotonic()-started,2),"network_requests":requests}
    except (URLError,TimeoutError,OSError,ValueError) as exc:
        return {"url":url,"status":"connection_error","error":str(exc)[:170],
                "seconds":round(time.monotonic()-started,2),"network_requests":requests}


def discover_links(base, links):
    found = {}
    for href, label in links:
        try:
            link = urljoin(base, href)
        except ValueError:
            continue
        if not safe_https(link):
            continue
        parsed = urlparse(link)
        cleaned = parsed._replace(fragment="").geturl()
        text = re.sub(r"\s+", " ", label).strip()[:140]
        if not LINK_PATTERN.search(text + " " + parsed.path):
            continue
        if SKIP_PATH.search(parsed.path):
            continue
        if cleaned not in found:
            found[cleaned] = {"url": cleaned, "label": text, "unverified": True}
    # Identified opportunities are only research leads: never assert date,
    # ticket availability or event location from an index-page link.
    return list(found.values())


def inspect(source, timeout=12, retries=2, prior_cache=None):
    urls = [source["official_calendar_url"]] + [source[k] for k in ("official_calendar_en_url", "organizer_ticket_calendar_url") if source.get(k)] + source.get("additional_discovery_urls", [])
    if not all(safe_https(x) for x in urls):
        raise ValueError("Invalid configured public discovery URL")
    urls = list(dict.fromkeys(urls))
    attempts = []
    candidates = {}
    page_titles = []
    cache_entries = {}
    prior_cache = prior_cache if isinstance(prior_cache,dict) else {}
    for url in urls:
        outcome = None
        for attempt in range(retries):
            cache=prior_cache.get(url) if attempt==0 else None
            result = fetch(url, timeout=timeout, cache=cache) if cache else fetch(url, timeout=timeout)
            leads=discover_links(result.get("final_url",url),result.get("links",[])) if result["status"]=="reachable" else []
            attempts.append({k:v for k,v in result.items() if k not in ("links","cache_entry")} |
                            {"attempt":attempt+1,"event_candidate_count":len(leads)})
            if result.get("cache_entry"):
                cache_entries[url]=result["cache_entry"]
            outcome = result
            if result["status"] in ("reachable", "non_html"):
                break
            if attempt + 1 < retries:
                time.sleep(0.5 + attempt)
        if outcome and outcome["status"] == "reachable":
            page_titles.append(outcome.get("page_title",""))
            for lead in discover_links(outcome.get("final_url", url), outcome.get("links", [])):
                candidates.setdefault(lead["url"], lead)
    reachable = sum(a["status"] == "reachable" for a in attempts)
    return {
        "source_id": source["id"],
        "source_name": source["name"],
        "source_type": source.get("source_type", "organizer"),
        "discovery_priority": source.get("discovery_priority"),
        "attempted_urls": urls,
        "attempts": attempts,
        "http_cache":cache_entries,
        "probe_status": "index_reachable" if reachable else "index_unavailable",
        "page_titles": page_titles,
        "candidate_links": list(candidates.values()),
        "index_followup_required": (any(a.get("truncated") for a in attempts) or not reachable
                                    or any(not any(a["url"]==url and a["status"]=="reachable" and not a.get("truncated")
                                                   for a in attempts) for url in urls)),
        "editorial_review_status": "NOT_REVIEWED", 
        "note": "Index reachability and links are NOT a reviewed event search; editor must inspect actual dated original event pages.",
    }


def sweep(registry, max_workers=7, timeout=12, retries=2, now=None, prior_probe=None):
    sources = registry["sources"]
    if len(sources) != len({s["id"] for s in sources}):
        raise ValueError("Duplicate source IDs in registry")
    for source in sources:
        if not safe_https(source["official_calendar_url"]):
            raise ValueError("Invalid HTTPS source: " + source["id"])
    scanned = {}
    prior_sources=(prior_probe or {}).get("sources",[])
    prior_sources=prior_sources if isinstance(prior_sources,list) else []
    prior = {row["source_id"]:row.get("http_cache",{}) for row in prior_sources
             if isinstance(row,dict) and isinstance(row.get("source_id"),str)}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(inspect, s, timeout, retries, prior.get(s["id"])): s for s in sources}
        for future in as_completed(futures):
            source = futures[future]
            try:
                scanned[source["id"]] = future.result()
            except Exception as exc:
                # A crash is an explicit failed attempt, never a false 'checked'.
                scanned[source["id"]] = {
                    "source_id": source["id"], "source_name": source["name"],
                    "probe_status": "probe_error", "error": str(exc)[:180],
                    "attempted_urls": [source["official_calendar_url"]],
                    "attempts": [], "candidate_links": [],
                    "editorial_review_status": "NOT_REVIEWED",
                }
    items = [scanned[s["id"]] for s in sources]
    count = sum(x["probe_status"] == "index_reachable" for x in items)
    blob = json.dumps(registry, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {
        "schema_version": 1,
        "created_at": (now or datetime.now(timezone.utc)).isoformat(),
        "registry_sha256": hashlib.sha256(blob.encode("utf-8")).hexdigest(),
        "registered_count": len(sources),
        "attempted_count": len(items),
        "index_reachable_count": count,
        "index_unavailable_count": len(items) - count,
        "editorially_reviewed_count": 0,
        "http_revalidated_pages":sum(a.get("cache_revalidated") is True for r in items for a in r.get("attempts",[])),
        "http_network_requests":sum(a.get("network_requests",1) for r in items for a in r.get("attempts",[])),
        "http_body_bytes_seen":sum(a.get("html_bytes_seen",0) for r in items for a in r.get("attempts",[])),
        "total_discovered_links": sum(len(x.get("candidate_links", [])) for x in items),
        "sources": items,
        "limitations": [
            "HTML fetch without accounts: JavaScript-rendered lists may need a browser; byte-limit truncation is flagged for follow-up.",
            "No per-source candidate count cap. All discovered qualifying links retained; pagination and date range still require editorial examination.",
            "HTTP 200 and discovered links do not count as an editorial review.",
            "No individual candidate dates, city, prices, stock or images verified.",
            "Blocked or unreachable URLs are explicitly recorded and need manual/alternate public review."
        ]
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry", default="discovery_sources.json")
    p.add_argument("--output", default="research/source-probe.json")
    p.add_argument("--prior-probe", default=None, help="Previous source-audit probe; conditional index hints only")
    p.add_argument("--timeout", type=int, default=12)
    p.add_argument("--workers", type=int, default=7)
    p.add_argument("--retries", type=int, default=2)
    args = p.parse_args()
    prior=None
    if args.prior_probe:
        try:
            prior=json.loads(Path(args.prior_probe).read_text(encoding="utf-8"))
            if not isinstance(prior,dict):
                prior=None
        except (OSError,ValueError):
            pass
    result = sweep(json.loads(Path(args.registry).read_text(encoding="utf-8")),
                   max_workers=args.workers, timeout=args.timeout, retries=args.retries, prior_probe=prior)
    dest = Path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "registry_count": result["registered_count"],
        "attempted_count": result["attempted_count"],
        "reachable": result["index_reachable_count"],
        "unavailable": result["index_unavailable_count"],
        "candidate_links": result["total_discovered_links"],
        "editorially_reviewed": 0,
        "http_revalidated_pages":result["http_revalidated_pages"],
        "http_network_requests":result["http_network_requests"],
        "http_body_bytes_seen":result["http_body_bytes_seen"],
        "output": str(dest)
    }))
    if result["attempted_count"] != result["registered_count"]:
        raise RuntimeError("Source probe missed registered sources")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
