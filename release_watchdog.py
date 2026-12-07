#!/usr/bin/env python3
"""Detect a missing or unvalidated weekly newsletter without accessing subscribers.

The CI runner cannot see Gmail; a separate owner-only Gmail monitor must confirm
actual delivery. A successful page build or source probe never proves delivery.
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

STOCKHOLM = ZoneInfo("Europe/Stockholm")


def sunday_of_week(moment):
    local = moment.astimezone(STOCKHOLM).date()
    return local - timedelta(days=(local.weekday() + 1) % 7)


def failure_target_week(moment):
    """Upcoming edition for Tue–Sun failures; Sunday just passed on Monday."""
    local = moment.astimezone(STOCKHOLM).date()
    if local.weekday() == 0:
        return local - timedelta(days=1)
    return local + timedelta(days=(6 - local.weekday()) % 7)


def parse_timestamp(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.utcoffset() is not None else None
    except (AttributeError, TypeError, ValueError):
        return None


def matching_manual_delivery(issue, target, history):
    """Recognize the explicitly recorded manual exception, not CI validation."""
    start, end = target.isoformat(), (target + timedelta(days=13)).isoformat()
    if (issue.get("window_start"), issue.get("window_end")) != (start, end):
        return False
    if issue.get("release_mode") != "production" or issue.get("rehearsal") is True:
        return False
    rows = [r for r in (history or {}).get("records", [])
            if r.get("issue_number") == issue.get("issue_number")
            and r.get("window_start") == start and r.get("window_end") == end]
    return len(rows) == 1 and all((
        rows[0].get("delivery_verified") is True,
        rows[0].get("provider_sent_label_verified") is True,
        rows[0].get("prior_recipient_set_match") is True,
        rows[0].get("delivery_method") == "manual-approved-owner-html",
        rows[0].get("validation_status") == "not_ci_sealed",
        type(rows[0].get("bcc_count")) is int and rows[0]["bcc_count"] > 0,
        rows[0].get("cc_count") == 0,
    ))


def assess(issue, manifest, *, now=None, draft=None, manual_history=None):
    now = now or datetime.now(timezone.utc)
    target = sunday_of_week(now)
    errors = []
    publication = parse_timestamp(issue.get('published_at'))
    start, end = target.isoformat(), (target+timedelta(days=13)).isoformat()
    has_window = bool(issue.get("window_start") or issue.get("window_end"))
    exact_window = (issue.get("window_start"), issue.get("window_end")) == (start, end)
    # A sealed candidate can be prepared on Saturday and an authorized late
    # edition on Monday. The coverage identity, not the creation date, is key.
    publication_matches = bool(publication and (
        (exact_window and target-timedelta(days=3) <= publication.astimezone(STOCKHOLM).date()
         <= target+timedelta(days=13)) if has_window
        else publication.astimezone(STOCKHOLM).date() == target))
    if matching_manual_delivery(issue, target, manual_history):
        return {
            "status": "manual_delivery_recorded", "issue_week": start,
            "issue_number": str(issue["issue_number"]), "published_at": issue.get("published_at"),
            "errors": [], "email_delivery": "PUBLIC_ATTESTATION_ONLY",
            "message": "Manual production delivery is recorded; no CI-sealed artifact. Verify Gmail privately, never resend for bookkeeping.",
        }
    try:
        owner_draft_is_next = int((draft or {}).get('issue_number', '')) > int(issue.get('issue_number', ''))
    except (TypeError, ValueError):
        owner_draft_is_next = False
    # An explicit owner-only draft is a held release, not a promise to email
    # subscribers. Only the exact monitored fortnight can suppress that alert.
    if (isinstance(draft, dict) and draft.get('release_mode') == 'owner_only'
            and draft.get('window_start') == target.isoformat()
            and draft.get('window_end') == (target + timedelta(days=13)).isoformat()
            and owner_draft_is_next
            and not publication_matches):
        return {
            'status': 'owner_only_hold', 'issue_week': target.isoformat(),
            'issue_number': str(draft['issue_number']),
            'published_at': issue.get('published_at'), 'errors': [],
            'subscriber_delivery_expected': False,
            'email_delivery': 'NOT_VERIFIABLE_FROM_GITHUB',
            'message': 'Matching draft is explicitly owner-only; subscriber delivery is intentionally held. Owner Inbox verification remains private.',
        }
    if not publication_matches:
        errors.append(f"No current edition published for Sunday {target.isoformat()}")
    issue_number = str(issue.get("issue_number") or "")
    # The issue's actual current release must be a new edition, not a test.
    if issue.get("rehearsal"):
        errors.append("Current issue is an owner-only rehearsal, not a subscriber release")
    if not manifest:
        errors.append("Missing production-validated release manifest")
    else:
        if manifest.get("release_channel") != "production" or not manifest.get("ready_for_delivery"):
            errors.append("Latest validated release is not production-ready")
        if str(manifest.get("issue_number", "")) != issue_number:
            errors.append("Validated production issue does not match published issue")
        if not manifest.get("source_commit_sha") or not manifest.get("html_sha256"):
            errors.append("Validated release has no immutable source SHA or HTML digest")
        # Some manifest fields may differ from the public issue due to image optimizations.
    return {
        "status": "alert" if errors else "technically_ready",
        "issue_week": target.isoformat(),
        "issue_number": issue_number,
        "published_at": issue.get("published_at"),
        "errors": errors,
        "email_delivery": "NOT_VERIFIABLE_FROM_GITHUB",
        "message": (
            "No verified issue; do NOT send stale newsletter or BCC subscribers"
            if errors else
            "GitHub validation looks ready, but Gmail Sent and owner Inbox must still be audited"
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--issue", default="issues/current.json")
    parser.add_argument("--manifest")
    parser.add_argument("--draft", help="Canonical draft used only to identify an explicit owner-only hold")
    parser.add_argument("--manual-history", help="Public manual-delivery attestations; not a production manifest")
    parser.add_argument("--output")
    args = parser.parse_args()
    issue = json.loads(Path(args.issue).read_text())
    manifest_path = Path(args.manifest) if args.manifest else None
    manifest = json.loads(manifest_path.read_text()) if manifest_path and manifest_path.exists() else None
    draft = json.loads(Path(args.draft).read_text()) if args.draft and Path(args.draft).exists() else None
    manual_path = Path(args.manual_history) if args.manual_history else None
    manual_history = json.loads(manual_path.read_text()) if manual_path and manual_path.exists() else None
    result = assess(issue, manifest, draft=draft, manual_history=manual_history)
    if args.output:
        dest = Path(args.output)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 1 if result["status"] == "alert" else 0


if __name__ == "__main__":
    raise SystemExit(main())
