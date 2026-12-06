#!/usr/bin/env python3
"""Create a durable next-issue research handoff from the complete public probe.

This is a research PACKET, not a reviewed issue or a delivery authorization.
The official organizer pages still require genuine editorial inspection.
"""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

STOCKHOLM = ZoneInfo("Europe/Stockholm")


def target_sunday(moment):
    local = moment.astimezone(STOCKHOLM).date()
    return local + timedelta(days=(6 - local.weekday()) % 7)


def build_handoff(registry, probe, checklist, current_issue, *, now=None):
    moment = now or datetime.now(timezone.utc)
    raw_time = datetime.fromisoformat(probe["created_at"].replace("Z", "+00:00"))
    if raw_time.utcoffset() is None:
        raise ValueError("Source probe must have a timezone-aware creation time")
    if not timedelta(0) <= moment - raw_time <= timedelta(hours=96):
        raise ValueError("Source probe is stale or future-dated; cannot hand off")
    sources = registry.get("sources", [])
    expected = {s["id"] for s in sources}
    probed = {s["source_id"]: s for s in probe["sources"]}
    reviewed = {s["source_id"]: s for s in checklist["rows"]}
    if not expected or len(expected) != len(sources) or set(probed) != expected or set(reviewed) != expected:
        raise ValueError("The probe, checklist and live registry must match one-to-one")
    if probe["registered_count"] != probe["attempted_count"] or probe["attempted_count"] != len(expected):
        raise ValueError("The sweep missed at least one official source")
    if any(s.get("status") != "NOT_REVIEWED" for s in reviewed.values()):
        raise ValueError("The public probe checklist must never claim completed reviews")
    published_links = {
        e.get("url") for section in ("top3", "new_discoveries", "worth_reconsidering", "calendar_only_events")
        for e in current_issue.get(section, [])
    }
    sunday = target_sunday(raw_time)
    try:
        next_issue = f"{int(current_issue['issue_number']) + 1:03}"
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError("Current issue number is missing/invalid") from error
    batches = []
    for i in range(0, len(sources), 7):
        rows = []
        for src in sources[i:i + 7]:
            observed = probed[src["id"]]
            choices = []
            for link in observed.get("candidate_links", []):
                url = link.get("url") if isinstance(link, dict) else None
                if isinstance(url, str) and url.startswith("https://"):
                    choices.append({"url": url,
                                    "index_label": str(link.get("label") or "")[:180],
                                    "listed_in_previous_issue": url in published_links,
                                    "verification": "NOT_REVIEWED"})
            rows.append({
                "source_id": src["id"], "source_name": src["name"],
                "official_calendar_url": src["official_calendar_url"],
                "additional_discovery_urls": src.get("additional_discovery_urls", []),
                "probe_status": observed.get("probe_status"),
                "browser_attempts": observed.get("browser_attempts", []),
                "index_followup_required": bool(observed.get("index_followup_required")),
                "checked_urls_required": reviewed[src["id"]].get("required_urls", []),
                "unverified_candidates": choices,
                "review_status": "NOT_REVIEWED",
            })
        batches.append({"batch": len(batches) + 1, "sources": rows})
    return {
        "schema_version": 1,
        "state": "UNVERIFIED_RESEARCH_HANDOFF",
        "generated_at": moment.isoformat(),
        "probe_created_at": raw_time.isoformat(),
        "target_issue_number": next_issue,
        "window_start": sunday.isoformat(),
        "window_end": (sunday + timedelta(days=13)).isoformat(),
        "registry_count": len(sources),
        "sources_accounted_for": sum(len(b["sources"]) for b in batches),
        "completed_editorial_reviews": 0,
        "candidate_links": sum(len(b["unverified_candidates"])
                               for batch in batches for b in batch["sources"]),
        "batches": batches,
        "required_next_steps": [
            "Use the live editorial queue to target active sources by tier and issue window; publication minimum 18 genuine full-window reviews. Raw probe includes historical IDs for compatibility. Report excluded, blocked and remaining IDs honestly; index HTTP 200 is not a review.",
            "Record genuine source-scans and a complete verified eligible event pool in issues/next-draft.json.",
            "Select new Top 3 with identity-verified artwork; put remaining verified eligible events in calendar_only_events.",
            "Run strict source and editorial pool audits before changing issues/current.json or sending.",
            "Never fabricate dates, prices, availability, image identity or source review status."
        ],
        "note": "Source sweep refreshes this packet; editorial progress belongs in next-draft.json or a separate dated review artifact, not this generated NOT_REVIEWED checklist.",
    }


def summarize(packet):
    lines = [
        f"# Stockholm Guide — next-issue research handoff",
        f"**Issue {packet['target_issue_number']}: {packet['window_start']}–{packet['window_end']}**",
        f"Public source probe: {packet['probe_created_at']}",
        f"**{packet['sources_accounted_for']}/{packet['registry_count']} sources in {len(packet['batches'])} batches; {packet['candidate_links']} UNVERIFIED links; 0 editorial reviews.**",
        "",
        "Do not release or describe these links as verified. Work from original organizer pages; save progress incrementally to issues/next-draft.json.",
        "",
    ]
    for batch in packet["batches"]:
        lines.append(f"## Batch {batch['batch']}")
        for src in batch["sources"]:
            fresh = sum(not x["listed_in_previous_issue"] for x in src["unverified_candidates"])
            lines.append(f"- {src['source_id']} — {len(src['unverified_candidates'])} links ({fresh} not in last issue); {src['probe_status']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def empty_draft_scaffold(packet):
    """Safe starting point, NEVER an approved issue or completed review."""
    start = date.fromisoformat(packet["window_start"])
    end = date.fromisoformat(packet["window_end"])
    year_end = f" {end.year}" if end.year == start.year else f" {start.year}–{end.year}"
    return {
        "schema_version": 1,
        "draft_status": "editorial_research_required",
        "issue_number": packet["target_issue_number"],
        "date_range": f"{start.day} {start.strftime('%B')}–{end.day} {end.strftime('%B')}{year_end}",
        "window_start": packet["window_start"],
        "window_end": packet["window_end"],
        "source_packet_created_at": packet["generated_at"],
        "intro": "",
        "disclaimer": "Incomplete editorial draft; NOT a verified event or delivery authorization.",
        "top3": [], "new_discoveries": [], "worth_reconsidering": [],
        "calendar_only_events": [], "unavailable": [],
        "research_coverage": {
            "source_scans": [],
            "eligible_verified_events": [],
            "registry_count": packet["registry_count"],
        },
    }



def write_source_packets(packet, directory):
    """Independent source-sized inputs avoid a giant agent context payload."""
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    manifest = []
    for batch in packet["batches"]:
        for row in batch["sources"]:
            key = row["source_id"]
            if not re.fullmatch(r"[\w-]+", key):
                raise ValueError("Unsafe source ID for packet filename")
            name = key + ".json"
            data = {
                "target_issue_number": packet["target_issue_number"],
                "window_start": packet["window_start"],
                "window_end": packet["window_end"],
                "generated_at": packet["generated_at"],
                **row,
            }
            (root / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            manifest.append({"source_id": key, "file": name,
                             "unverified_links": len(row["unverified_candidates"]),
                             "review_status": "NOT_REVIEWED",
                             "index_followup_required": row.get("index_followup_required", False)})
    assert len(manifest) == packet["registry_count"]
    (root / "manifest.json").write_text(json.dumps({
        "target_issue_number": packet["target_issue_number"],
        "window_start": packet["window_start"], "window_end": packet["window_end"],
        "generated_at": packet["generated_at"], "sources": manifest,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")



def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--registry", default="discovery_sources.json")
    p.add_argument("--probe", required=True)
    p.add_argument("--checklist", required=True)
    p.add_argument("--current-issue", default="issues/current.json")
    p.add_argument("--output", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--scaffold", required=True)
    p.add_argument("--per-source-dir", help="Write independent complete source packets and manifest")
    args = p.parse_args()
    data = build_handoff(
        json.loads(Path(args.registry).read_text()),
        json.loads(Path(args.probe).read_text()),
        json.loads(Path(args.checklist).read_text()),
        json.loads(Path(args.current_issue).read_text()),
    )
    for path, content in (
        (args.output, json.dumps(data, ensure_ascii=False, indent=2) + "\n"),
        (args.summary, summarize(data)),
        (args.scaffold, json.dumps(empty_draft_scaffold(data), ensure_ascii=False, indent=2) + "\n"),
    ):
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    if args.per_source_dir:
        write_source_packets(data, args.per_source_dir)
    print(f"Issue {data['target_issue_number']} handoff: {data['registry_count']} sources, "
          f"{data['candidate_links']} UNVERIFIED links, zero editorial reviews")


if __name__ == "__main__":
    main()
