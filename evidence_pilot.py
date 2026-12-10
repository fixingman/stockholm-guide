#!/usr/bin/env python3
"""Five-source no-email pilot. Raw public observations, NEVER editorial closure."""
import argparse
import asyncio
import hashlib
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from source_sweep import safe_https, discover_links
from source_browser_sweep import capture_page

IDS = ("reimersholme-hotel", "fylkingen", "fotografiska", "bonniers-konsthall", "bio-fagel-bla")
ROOT = Path("research/evidence-pilot/008-2026-12-13-to-2026-12-26")
BRANCH = "experiment/008-durable-evidence-pilot"

def now():
    return datetime.now(timezone.utc)

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def urls_for(source):
    return list(dict.fromkeys([source["official_calendar_url"]] +
        [source[k] for k in ("official_calendar_en_url", "organizer_ticket_calendar_url") if source.get(k)] +
        source.get("additional_discovery_urls", [])))

def read_record(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    body = data.pop("record_sha256")
    if body != digest(json.dumps(data, sort_keys=True, ensure_ascii=False)):
        raise ValueError(f"Evidence checksum mismatch: {path}")
    return data

def reusable(paths, url, at):
    for path in sorted(paths, reverse=True):
        record = read_record(path)
        stamp = datetime.fromisoformat(record["observed_at"])
        if (record["url"] == url and record["status"] == "captured"
                and timedelta(0) <= at - stamp <= timedelta(hours=6)):
            return path
    return None

def git(*args):
    subprocess.run(["git", *args], check=True)

def persist(record, root=ROOT, push=True):
    folder = root / record["source_id"] / digest(record["url"])[:16]
    folder.mkdir(parents=True, exist_ok=True)
    name = record["observed_at"].replace(":", "-") + ".json"
    path = folder / name
    record = dict(record)
    record["record_sha256"] = digest(json.dumps(record, sort_keys=True, ensure_ascii=False))
    with path.open("x", encoding="utf-8") as out:
        json.dump(record, out, ensure_ascii=False, indent=2)
        out.write("\n")
    read_record(path)
    if push:
        git("add", "--", str(path))
        git("commit", "-m", "Persist pilot observation: " + record["source_id"])
        git("push", "origin", "HEAD:refs/heads/" + BRANCH)
    return path

async def observe(browser, source_id, url):
    record = dict(issue_number="008", window_start="2026-12-13", window_end="2026-12-26",
                  source_id=source_id, url=url, classification="UNVERIFIED_PUBLIC_OBSERVATION")
    page = None
    try:
        if not safe_https(url):
            raise ValueError("Non-public HTTPS URL")
        page = await browser.new_page(viewport={"width":1200,"height":850})
        response = await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        if not response or response.status >= 400:
            raise RuntimeError("HTTP " + str(response.status if response else "no response"))
        if not safe_https(page.url):
            raise ValueError("Redirected outside HTTPS")
        await page.wait_for_timeout(1000)
        snapshots, anchors = await capture_page(page, max_pages=3)
        record.update(status="captured", http_status=response.status,
                      snapshots=snapshots, candidate_links=discover_links(page.url, anchors),
                      coverage_complete=False)
    except Exception as exc:
        record.update(status="failed", error=str(exc)[:300], coverage_complete=False)
    finally:
        record["observed_at"] = now().isoformat()
        if page:
            await page.close()
    return record


# Exact public links observed in the immutable pilot listings; selected for
# editorial follow-up, not a claim that the source inventory is exhaustive.
# Swedish language alternatives are explicit, not guessed automated redirects.
DETAIL_URLS = {
    "reimersholme-hotel": [
        "https://reimersholmehotel.se/event/swedish-moose-mob-brass-band/",
        "https://reimersholmehotel.se/event/sleepwalker-releasefest-med-decibel-blonde/",
        "https://reimersholmehotel.se/event/julkonsert-pa-reimers/",
        "https://reimersholmehotel.se/event/stand-up-yours-8/",
        "https://reimersholmehotel.se/event/%e2%9c%a8mkt-jul-2026%e2%9c%a8/",
        "https://www.tickster.com/se/sv/events/kr9txzdfnp6xuv7/2026-12-13/swedish-moose-mob-brass-band",
    ],
    "fylkingen": [
        "https://www.fylkingen.se/en/events/microcosmmacrocosm-sensing-beyond-the-human-present",
        "https://www.fylkingen.se/en/events/vems-juleljud-Rq8",
        "https://www.fylkingen.se/en/events/den-provisionella-ansambeln-firar-dpa-balchunas-kiknadze",
        "https://www.fylkingen.se/en/events/simpleton",
        "https://www.fylkingen.se/sv/events/simpleton",
    ],
    "fotografiska": [
        "https://stockholm.fotografiska.com/en/events/filmscreening-the-holdovers",
        "https://stockholm.fotografiska.com/en/events/art-of-drag-admira-christmas-edition-2",
        "https://stockholm.fotografiska.com/en/events/youth-guided-tour-are-men-ok",
        "https://stockholm.fotografiska.com/en/events/december-at-fotografiska-2026",
        "https://stockholm.fotografiska.com/en/events/guided-tours",
        "https://stockholm.fotografiska.com/en/events/stroller-tour",
        "https://stockholm.fotografiska.com/en/events/my-fotografiska-life",
        "https://stockholm.fotografiska.com/en/exhibition",
        "https://stockholm.fotografiska.com/en/live",
        "https://stockholm.fotografiska.com/en/in-focus",
        "https://stockholm.fotografiska.com/en/academy",
    ],
    "bio-fagel-bla": [
        "https://biofagelbla.se/movie/fanny-och-alexander/?showtime=60390",
        "https://biofagelbla.se/movie/mannen-fran-mallorca/?showtime=60555",
        "https://biofagelbla.se/movie/eyes-wide-shut/?showtime=60554",
    ],
}

def capture_targets(source, details=False):
    listing = urls_for(source)
    if not details:
        return listing
    return list(dict.fromkeys(listing + DETAIL_URLS.get(source["id"], [])))


async def collect(limit, details=False):
    from playwright.async_api import async_playwright
    scope = json.loads(Path("research/editorial-scope.json").read_text())
    if (scope["target_issue"],scope["window_start"],scope["window_end"],scope["draft_issue"]) != ("008","2026-12-13","2026-12-26","008"):
        raise ValueError("Pilot only applies to initialized Issue 008")
    if not datetime.fromisoformat(scope["preparation_opens_at"]) <= now() <= datetime.fromisoformat(scope["active_until"]):
        raise ValueError("Outside pilot preparation window")
    registry = json.loads(Path("discovery_sources.json").read_text())["sources"]
    sources = {s["id"]:s for s in registry}
    saved = skipped = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            for source_id in IDS:
                for url in capture_targets(sources[source_id], details):
                    folder = ROOT / source_id / digest(url)[:16]
                    old = reusable(folder.glob("*.json"), url, now())
                    if old:
                        skipped += 1
                        print("REUSED", old, flush=True)
                        continue
                    record = await observe(browser, source_id, url)
                    path = persist(record)
                    saved += 1
                    print("COMMITTED", record["status"], path, flush=True)
                    if limit and saved >= limit:
                        print("INTENTIONAL_STOP", saved, "reused", skipped, flush=True)
                        return
        finally:
            await browser.close()
    print("FINISHED", saved, "reused", skipped, flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--details", action="store_true", help="Collect selected original event pages as well as listings")
    args = parser.parse_args()
    asyncio.run(collect(args.limit, args.details))
