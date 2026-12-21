#!/usr/bin/env python3
"""Optional read-only Chromium supplement for JS-heavy Stockholm sources.

Reads the COMPLETE no-login HTTP probe and attempts browser DOM extraction for
aggregators, Luma, inaccessible and low-yield pages. Never logs in, books,
registers, verifies ticket stock or claims editorial review. Browser failures
are reported honestly and do not erase successful HTTP findings.
"""
import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit, urljoin
from datetime import datetime, timezone

from source_sweep import discover_links, safe_https, structured_event_links, MAX_JSONLD_CHARS



PAGINATION_LABELS = r"^(load more|show more|visa fler|ladda fler|nästa sida|next page)$"
MAX_DOM_CHARS = 24000


def public_next_url(current, candidate):
    return bool(candidate and safe_https(candidate) and
                urlsplit(current).netloc.lower() == urlsplit(candidate).netloc.lower() and
                candidate != current)


async def capture_page(page, max_pages=3):
    """Bounded public listing snapshots; not proof of exhaustive window coverage."""
    snapshots, anchors, seen = [], [], set()
    for _ in range(max_pages):
        text = await page.locator("body").inner_text(timeout=5000)
        links = await page.locator("a[href]").evaluate_all(
            "(nodes) => nodes.map(n => [n.href, (n.innerText||n.getAttribute('aria-label')||'').trim().slice(0,140)])")
        # Optional bounded structured pointers supplement the actual DOM anchors.
        # Never use JSON-LD alone as complete source or final event evidence.
        try:
            scripts = await page.locator('script[type="application/ld+json"]').evaluate_all(
                "(nodes, limit) => nodes.slice(0,32).map(n => n.textContent || '').filter(t => t.length <= limit)",
                MAX_JSONLD_CHARS)
            for raw in scripts:
                links.extend((urljoin(page.url, url), label) for url, label in structured_event_links(raw))
        except Exception:
            pass  # The visible DOM remains the authoritative capture.
        controls = await page.locator("a, button").evaluate_all(
            """nodes => nodes.filter(n => /^(load more|show more|visa fler|ladda fler|nästa sida|next page)$/i.test((n.innerText || n.getAttribute('aria-label') || '').trim())).map(n => ({text:(n.innerText||n.getAttribute('aria-label')||'').trim(),href:n.href||null}))""")
        snapshots.append({"url": page.url, "visible_text": text[:MAX_DOM_CHARS],
                          "text_truncated": len(text)>MAX_DOM_CHARS,
                          "pagination_controls": controls,
                          "captured_at": datetime.now(timezone.utc).isoformat()})
        anchors.extend(links)
        marker = (page.url, text)
        if marker in seen:
            break
        seen.add(marker)
        if not controls or len(snapshots) == max_pages:
            break
        target = next((x["href"] for x in controls if public_next_url(page.url, x.get("href"))), None)
        try:
            if target:
                response = await page.goto(target, wait_until="domcontentloaded", timeout=11000)
                if not response or response.status >= 400:
                    snapshots[-1]["pagination_error"] = f"HTTP {response.status if response else 'unknown'}"
                    break
            else:
                import re
                button = page.get_by_role("button", name=re.compile(PAGINATION_LABELS, re.I))
                if await button.count() != 1 or not await button.is_visible():
                    snapshots[-1]["pagination_error"] = "No unique visible listing-expansion button"
                    break
                # Only exact read-only listing expansion controls; never ticket,
                # RSVP, login, payment, form submission or arbitrary link clicks.
                await button.click(timeout=3000)
            await page.wait_for_timeout(900)
        except Exception as exc:
            snapshots[-1]["pagination_error"] = str(exc)[:180]
            break
    return snapshots, anchors


JS_FALLBACK_IDS = {"mdt", "konstrhall-c", "kulturhuset", "stockholm-filmfestival",
                   "richter-holtermann", "opi-lab", "eken-marknad", "resident-advisor",
                   "meetup-stockholm", "nattoga", "visit-stockholm", "nattljud", "luma-stockholm"}

def browser_targets(item):
    """For static discovery fallback, visit only deficient configured URLs.

    Dynamic/aggregator sources continue to render every configured URL, even
    after a 304. HTML links never replace later source/editorial verification.
    """
    urls=list(dict.fromkeys(u for u in item.get("attempted_urls",[]) if safe_https(u)))
    dynamic=item.get("source_type")=="aggregator" or item.get("source_id") in JS_FALLBACK_IDS
    if dynamic:
        return urls
    needs=(item.get("probe_status")!="index_reachable" or item.get("index_followup_required")
           or len(item.get("candidate_links",[]))<4)
    if not needs:
        return []
    last={a.get("url"):a for a in item.get("attempts",[]) if isinstance(a,dict)}
    deficient=[]
    for url in urls:
        row=last.get(url,{})
        count=row.get("event_candidate_count")
        if (row.get("status")!="reachable" or row.get("truncated")
                or type(count) is not int or count<4):
            deficient.append(url)
    return deficient or urls  # unknown/contradictory status must not suppress fallback

async def enrich(report, concurrency=4, timeout=11000):
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise RuntimeError("Install Playwright Chromium to run browser sweep") from exc
    sem = asyncio.Semaphore(concurrency)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            async def check(item):
                urls=browser_targets(item)
                item["browser_target_count"]=len(urls)
                if not urls:
                    item["browser_status"]="not_needed_html_leads_available"
                    return
                attempts = []
                leads = {}
                # Browser cannot read private pages; never click RSVP buttons
                # or pursue credential gated routes.
                for url in urls:
                    async with sem:
                        page = None
                        try:
                            page = await browser.new_page(viewport={"width":1200,"height":850})
                            response = await page.goto(url,wait_until="domcontentloaded",timeout=timeout)
                            status = response.status if response else None
                            if status is None or status >= 400:
                                # Chromium can successfully render an HTTP 403/404
                                # error page. Never call that a reachable event calendar.
                                attempts.append({"url":url,"final_url":page.url,
                                                 "http_code":status,
                                                 "status":"browser_http_error",
                                                 "all_visible_anchor_count":0,
                                                 "event_candidate_count":0})
                            else:
                                await page.wait_for_timeout(1500)
                                snapshots, fetched = await capture_page(page)
                                more=snapshots[0].get("pagination_controls",[]) if snapshots else []
                                links = discover_links(page.url, fetched)
                                for lead in links:
                                    leads.setdefault(lead["url"],lead)
                                attempts.append({"url": url, "final_url":page.url,
                                                 "http_code":status, "status":"dom_read",
                                                 "all_visible_anchor_count":len(fetched),
                                                 "event_candidate_count":len(links),
                                                 "pagination_controls":more,
                                                 "snapshots":snapshots,
                                                 "snapshot_followup_required": True})
                        except Exception as exc:
                            attempts.append({"url":url,"status":"browser_error","error":str(exc)[:180]})
                        finally:
                            if page is not None:
                                await page.close()
                item["browser_attempts"] = attempts
                item["browser_status"] = ("dom_read" if any(x["status"]=="dom_read" for x in attempts)
                    else "unavailable")
                item["browser_candidate_links"] = list(leads.values())
                # Keep unique leads from either channel. A browser success is
                # NOT a human or AI editorial review of live event details.
                merged = {}
                for x in list(leads.values()) + item.get("candidate_links", []):
                    merged.setdefault(x["url"],x)
                item["candidate_links"] = list(merged.values())
                item["index_followup_required"] = bool(item.get("index_followup_required") or any(a.get("pagination_controls") or a.get("status") != "dom_read" for a in attempts))
                item["editorial_review_status"] = "NOT_REVIEWED"
            await asyncio.gather(*(check(item) for item in report["sources"]))
        finally:
            await browser.close()
    report["total_discovered_links"] = sum(len(s.get("candidate_links",[])) for s in report["sources"])
    report["browser_target_count"]=sum(s.get("browser_target_count",0) for s in report["sources"])
    report["browser_enriched_count"] = sum(s.get("browser_status")=="dom_read" for s in report["sources"])
    report["browser_unavailable_count"] = sum(s.get("browser_status")=="unavailable" for s in report["sources"])
    report.setdefault("limitations",[]).append(
        "Chromium loaded public DOM for low-yield/JS sources only. Event identity and dates still require original-page editorial checks."
    )
    return report


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--probe",default="research/source-probe.json")
    a.add_argument("--output",default=None)
    args=a.parse_args()
    input_path=Path(args.probe)
    report=json.loads(input_path.read_text(encoding="utf-8"))
    report=asyncio.run(enrich(report))
    output=Path(args.output or args.probe)
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({
        "sources_attempted":report["attempted_count"],
        "browser_dom_loaded_sources":report["browser_enriched_count"],
        "browser_target_count":report["browser_target_count"],
        "browser_unavailable_sources":report["browser_unavailable_count"],
        "total_unverified_leads":report["total_discovered_links"],
        "editorial_review_count":report["editorially_reviewed_count"]
    }))


if __name__=="__main__":
    main()
