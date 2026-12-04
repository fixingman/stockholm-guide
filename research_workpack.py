"""Build compact public discovery workpacks, never editorial approvals."""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

TRACKING = {"fbclid", "gclid", "eventorigin", "ref_source"}
SECTIONS = ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")


def lookup_key(url):
    """Lookup hint only; never replace the exact provenance URL in the draft."""
    p = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path,
                       urlencode(query, doseq=True), ""))


def date_hint(url, label, start, end):
    """ISO tokens are discovery hints, not verified dates or exclusion rules."""
    found = set()
    for token in re.findall(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)", url + " " + label):
        try:
            found.add(date.fromisoformat(token))
        except ValueError:
            pass
    if not found:
        return "unknown"
    return "in_window_token" if any(start <= d <= end for d in found) else "outside_window_token"


def verified_cache(draft, now):
    pool = {e["url"]: e for e in draft.get("research_coverage", {}).get("eligible_verified_events", [])
            if e.get("verification_status") == "verified_eligible" and e.get("url")}
    scans = {s.get("source_id"): s for s in draft.get("research_coverage", {}).get("source_scans", [])
             if s.get("status") == "reviewed_leads"}
    cache = {}
    for section in SECTIONS:
        for e in draft.get(section, []):
            url = e.get("url")
            if url not in pool:
                continue
            review = e.get("final_review") or {}
            scan = scans.get(pool[url].get("source_id"), {})
            if url not in scan.get("candidate_urls", []) or review.get("organizer_source_url") != url or review.get("event_status") != "scheduled":
                continue
            try:
                checked = datetime.fromisoformat(review["checked_at"].replace("Z", "+00:00"))
                if not timedelta(0) <= now - checked <= timedelta(hours=72):
                    continue
            except (KeyError, ValueError, TypeError):
                continue
            cache.setdefault(lookup_key(url), []).append({
                "exact_url": url, "source_id": pool[url]["source_id"], "title": e.get("title"),
                "checked_at": review["checked_at"], "dates": e.get("dates"),
                "venue": e.get("venue"), "price": e.get("price"),
                "booking_status": review.get("booking_status"),
                "refresh_required": now - checked > timedelta(hours=24),
                "note": "Same-window saved evidence only; confirm identity, source-specific fit and final freshness. Never duplicate a canonical event."})
    return cache


def build(draft, registry, queue, handoff, now=None):
    now = now or datetime.now(timezone.utc)
    start, end = (date.fromisoformat(draft[k]) for k in ("window_start", "window_end"))
    packets = {}
    if handoff:
        try:
            observed = datetime.fromisoformat(handoff["probe_created_at"].replace("Z", "+00:00"))
            same = (handoff["target_issue_number"] == draft["issue_number"]
                    and handoff["window_start"] == start.isoformat()
                    and handoff["window_end"] == end.isoformat()
                    and timedelta(0) <= now-observed <= timedelta(hours=6))
            if same:
                packets = {r["source_id"]: r for b in handoff["batches"] for r in b["sources"]}
        except (KeyError, ValueError, TypeError):
            pass
    cache = verified_cache(draft, now)
    waves = []
    for i, wave in enumerate(queue["research_waves"], 1):
        rows = []
        for item in wave:
            key = item["source_id"]
            packet = packets.get(key)
            candidates = {}
            for c in (packet or {}).get("unverified_candidates", []):
                url = c.get("url")
                if not isinstance(url, str) or not url.startswith("https://"):
                    continue
                label = str(c.get("index_label") or "")
                k = lookup_key(url)
                row = candidates.setdefault(k, {"urls": [], "labels": [],
                            "date_hint": date_hint(url, label, start, end),
                            "saved_event_matches": cache.get(k, []), "verification": "NOT_REVIEWED"})
                if url not in row["urls"]:
                    row["urls"].append(url)
                if label and label not in row["labels"]:
                    row["labels"].append(label)
                hint = date_hint(url, label, start, end)
                if hint == "in_window_token" or (hint == "unknown" and row["date_hint"] == "outside_window_token"):
                    row["date_hint"] = hint
            rows.append({"source_id": key, "priority_lane": item.get("priority_lane"),
                         "discovery_urls": item.get("discovery_urls", []),
                         "packet_status": "fresh_unverified" if packet else "missing_or_stale_live_review_required",
                         "packet_observed_at": handoff.get("probe_created_at") if packet else None,
                         "browser_attempts": (packet or {}).get("browser_attempts", []),
                         "resume_hint": item.get("resume_hint"),
                         "candidates": sorted(candidates.values(), key=lambda c: {"in_window_token":0,"unknown":1,"outside_window_token":2}[c["date_hint"]])})
        waves.append({"wave": i, "sources": rows})
    return {"issue_number": draft["issue_number"], "window_start": start.isoformat(),
            "window_end": end.isoformat(), "generated_at": now.isoformat(),
            "state": "UNVERIFIED_DISCOVERY_WORKPACK", "fresh_packet_count": len(packets),
            "saved_event_lookup_count": sum(map(len, cache.values())),
            "waves": waves,
            "note": "Date tokens only prioritize; never discard unknown/outside hints. A packet or cached event cannot complete a source; inspect actual full-window listings and mandatory freshness."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draft", default="issues/next-draft.json")
    p.add_argument("--registry", default="discovery_sources.json")
    p.add_argument("--queue", default="research/editorial-work-queue.json")
    p.add_argument("--handoff", required=True)
    p.add_argument("--output-dir", default="research/workpacks")
    args = p.parse_args()
    def read(path):
        return json.loads(Path(path).read_text(encoding="utf-8"))
    wrapper = read(args.queue)
    if wrapper["action"] not in ("RESUME", "INITIALIZED"):
        return
    root = Path(args.output_dir)
    root.mkdir(parents=True, exist_ok=True)
    handoff = read(args.handoff) if Path(args.handoff).exists() else None
    data = build(read(args.draft), read(args.registry), wrapper["queue"], handoff)
    for old in root.glob("wave-*.json"):
        old.unlink()
    waves = data.pop("waves")
    def write(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":"))+"\n", encoding="utf-8")
    manifest = []
    for w in waves:
        name = f"wave-{w['wave']:02}.json"
        write(root/name, {**data, **w})
        manifest.append({"file": name, "source_ids": [s["source_id"] for s in w["sources"]]})
    write(root/"manifest.json", {**data, "draft_sha256": wrapper.get("draft_sha256"), "waves": manifest})


if __name__ == "__main__":
    main()
