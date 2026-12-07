"""Fail-closed delivery authorization; no network access or subscriber data.

Public CI validates and stages artifacts. The private mail agent is separately
responsible for isolated test-inbox delivery and read-back before subscriber send.
"""
from email.utils import parseaddr

def clean_address(address):
    name, value = parseaddr(address or "")
    return value.lower() if not name and value else ""

def verify_release(manifest, issue, *, channel):
    errors=[]
    if manifest.get("release_channel") != channel:
        errors.append("Release channel mismatch")
    if manifest.get("ready_for_delivery") is not True:
        errors.append("Preflight not ready")
    if manifest.get("issue_number") != issue.get("issue_number"):
        errors.append("Issue mismatch")
    if manifest.get("date_range") != issue.get("date_range"):
        errors.append("Date range mismatch")
    if not manifest.get("source_commit_sha") or manifest["source_commit_sha"] == "unknown":
        errors.append("Missing immutable source SHA")
    if not manifest.get("html_sha256"):
        errors.append("Missing HTML digest")
    if not manifest.get("editorial_quality",{}).get("ready_for_editorial_release"):
        errors.append("Strict editorial check not passed")
    if not manifest.get("freshness",{}).get("ready_for_send"):
        errors.append("Freshness check not passed")
    if len(manifest.get("featured_images",[])) != 3 or manifest.get("inline_fallbacks") != 0:
        errors.append("Three real photos and zero fallback tiles required")
    checks=manifest.get("image_checks",[])
    if len(checks) != 3 or not all(c.get("ok") is True for c in checks):
        errors.append("Three successful live image checks required")
    if channel == "production" and (issue.get("rehearsal") is True or issue.get("release_mode") == "owner_only"):
        errors.append("Rehearsal or explicit owner_only issue cannot be production")
    if channel == "smoke" and not (issue.get("rehearsal") is True and issue.get("visual_test") is True):
        errors.append("Only explicitly marked owner-only visual rehearsals qualify")
    return errors

def verify_test_delivery(release, *, owner, to, cc=(), bcc=(), message_id=None,
                         received_html_sha256=None, received=False, subject=""):
    errors=[]
    if not clean_address(owner) or [clean_address(x) for x in to] != [clean_address(owner)] or cc or bcc:
        errors.append("Private test MUST go only to owner, no CC/BCC")
    if not subject.startswith("[TEST]"):
        errors.append("Test subject must be labelled")
    if not message_id or not received:
        errors.append("Test inbox receipt has not been verified")
    if not received_html_sha256 or received_html_sha256 != release.get("html_sha256"):
        errors.append("Test inbox HTML mismatch")
    return errors

def production_authorization(manifest, issue, test_receipt, *, owner, duplicate_sent=False):
    errors=verify_release(manifest, issue, channel="production")
    if not isinstance(test_receipt,dict):
        errors.append("No private owner-only staging receipt")
    else:
        if test_receipt.get("source_commit_sha") != manifest.get("source_commit_sha"):
            errors.append("Staging receipt belongs to a different source commit")
        if test_receipt.get("html_sha256") != manifest.get("html_sha256"):
            errors.append("Staging receipt HTML differs from production artifact")
        errors.extend(verify_test_delivery(manifest,owner=owner,to=test_receipt.get("to",[]),
                     cc=test_receipt.get("cc",[]),bcc=test_receipt.get("bcc",[]),
                     message_id=test_receipt.get("message_id"),
                     received_html_sha256=test_receipt.get("received_html_sha256"),
                     received=test_receipt.get("received") is True,
                     subject=test_receipt.get("subject","")))
    if duplicate_sent:
        errors.append("Already sent: refuse duplicate")
    return errors


def authorize_artifacts(manifest, issue, receipt, *, owner, html, client_qa,
                        visual_qa, duplicate_sent=False):
    """Check the exact artifacts at the private delivery boundary, without sending."""
    errors = production_authorization(manifest, issue, receipt, owner=owner,
                                      duplicate_sent=duplicate_sent)
    return errors + artifact_errors(manifest, html=html, client_qa=client_qa, visual_qa=visual_qa)


def artifact_errors(manifest, *, html, client_qa, visual_qa):
    """Shared exact-HTML and full visual-evidence checks for both channels."""
    from payload_integrity import html_digest
    errors = []
    if html_digest(html) != manifest.get('html_sha256'):
        errors.append('Actual outgoing HTML differs from approved digest')
    for name, report, key, expected in (
        ('Responsive QA', client_qa, 'browser_scenarios',
         {(w, s) for w in (320, 390, 650) for s in ('light', 'dark')}),
        ('Visual QA', visual_qa, 'visual_scenarios',
         {(390, 'light'), (390, 'dark'), (650, 'light')}),
    ):
        if not isinstance(report, dict):
            errors.append(name + ' report missing')
            continue
        rows = report.get(key, [])
        if (report.get('html_sha256') != manifest.get('html_sha256')
                or report.get('ok') is not True
                or len(rows) != len(expected)
                or {(r.get('width'), r.get('scheme')) for r in rows} != expected
                or not all(r.get('ok') is True for r in rows)):
            errors.append(name + ' failed, incomplete or belongs to different HTML')
    return errors


def production_handoff(manifest, issue, *, html, client_qa, visual_qa,
                       expected_source_sha, expected_artifact_commit_sha,
                       private, now=None):
    """Combine existing private gates; no email, network calls or private output.

    The caller must supply genuine provider/consent/approval evidence. A valid
    result permits one action; it does not itself send or verify Gmail.
    """
    import re
    from datetime import datetime, timedelta, timezone
    from editorial_quality import verified_timestamp
    from final_freshness import audit_freshness
    from recipient_guard import audit as recipient_audit, canonical
    now = now or datetime.now(timezone.utc)
    errors = verify_release(manifest, issue, channel="production")
    errors += artifact_errors(manifest, html=html, client_qa=client_qa, visual_qa=visual_qa)
    if (issue.get("release_mode") != "production" or issue.get("rehearsal") is not False
            or issue.get("visual_test") is not False):
        errors.append("Explicit production candidate required")
    if (not isinstance(expected_source_sha, str)
            or not re.fullmatch(r"[a-f0-9]{40}", expected_source_sha)
            or manifest.get("source_commit_sha") != expected_source_sha
            or not isinstance(expected_artifact_commit_sha, str)
            or not re.fullmatch(r"[a-f0-9]{40}", expected_artifact_commit_sha)):
        errors.append("Exact candidate source and artifact commits required")
    owner = clean_address(private.get("owner", ""))
    approved = private.get("approved_bcc") or []
    if (not owner or not isinstance(approved, list) or not approved
            or not all(canonical(x) for x in approved)
            or len(set(canonical(x) for x in approved)) != len(approved)):
        errors.append("Verified owner and unique approved subscriber set required")
    if errors:
        return {"authorized":False, "action":"BLOCKED", "errors":errors}

    # If an actual send already exists, recover its proof; never send again.
    existing = private.get("delivery_receipt")
    if existing is not None:
        from delivery_history import project
        try:
            if existing.get("artifact_commit_sha") != expected_artifact_commit_sha:
                raise ValueError("Artifact mismatch")
            project(issue, manifest, {"owner": owner, "approved_bcc": approved,
                "receipt": existing,
                "production_authorized": private.get("prior_production_authorized") is True})
        except (ValueError, TypeError, KeyError, AttributeError):
            return {"authorized":False, "action":"BLOCKED",
                    "errors":["Existing delivery evidence incomplete; recover privately, never resend"]}
        return {"authorized":False, "action":"ALREADY_VERIFIED", "errors":[],
                "send_again":False}

    approval = private.get("release_approval") or {}
    identity = {"issue_number":issue.get("issue_number"),
                "window_start":issue.get("window_start"), "window_end":issue.get("window_end"),
                "source_commit_sha":expected_source_sha,
                "artifact_commit_sha":expected_artifact_commit_sha,
                "html_sha256":manifest.get("html_sha256")}
    if (approval.get("explicit_owner_approval") is not True
            or not all(identity.values())
            or any(approval.get(k) != val for k,val in identity.items())):
        errors.append("Exact approved candidate release authorization required")

    duplicate = private.get("duplicate_check") or {}
    checked = verified_timestamp(duplicate.get("checked_at"))
    if not checked or not timedelta(0) <= now-checked <= timedelta(minutes=10):
        errors.append("Fresh real Gmail Sent search required")
    if (duplicate.get("issue_number") != issue.get("issue_number")
            or clean_address(duplicate.get("owner", "")) != owner
            or type(duplicate.get("mailboxes_checked")) is not int
            or duplicate.get("mailboxes_checked") != 2):
        errors.append("Duplicate search must cover the exact issue and both connected mailboxes")
    count = duplicate.get("matching_production_sent_count")
    if type(count) is not int or count < 0:
        errors.append("Actual production Sent count required")
    elif count:
        errors.append("Existing production message: recover receipt, never resend")

    stage = private.get("staging_receipt")
    errors += authorize_artifacts(manifest, issue, stage, owner=owner, html=html,
                                 client_qa=client_qa, visual_qa=visual_qa,
                                 duplicate_sent=type(count) is int and count>0)
    if not isinstance(stage, dict) or stage.get("inbox_label_verified") is not True:
        errors.append("Actual owner staging Inbox label required")
    errors += audit_freshness(issue, now=now)["errors"]

    config = private.get("recipient_config") or {}
    if ([clean_address(x) for x in config.get("to", [])] != [owner]
            or config.get("cc")
            or sorted(canonical(x) for x in config.get("bcc", [])) !=
               sorted(canonical(x) for x in approved)):
        errors.append("Recipients must be exactly the approved owner To and subscriber BCC set")
    try:
        recipient = recipient_audit(to=config.get("to", []), cc=config.get("cc", []),
            bcc=config.get("bcc", []), suppressed=config.get("suppressed", []),
            consented=config.get("consented", []), mode="scheduled", require_consent=True,
            unsubscribe_mailbox=config.get("unsubscribe_mailbox"), from_address=config.get("from_address"))
        errors += recipient["errors"]
    except (ValueError, TypeError, AttributeError):
        errors.append("Private recipient/consent evidence invalid")
    return {"authorized":not errors,
            "action":"BLOCKED" if errors else "SEND_PRODUCTION_ONCE",
            "errors":list(dict.fromkeys(errors))}


def main():
    import argparse
    import json
    import sys
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Private, no-send production authorization')
    for field in ('manifest', 'issue', 'html', 'client-qa', 'visual-qa'):
        parser.add_argument('--' + field, required=True)
    parser.add_argument('--duplicate-sent', action='store_true')
    parser.add_argument('--handoff', action='store_true')
    parser.add_argument('--expected-source-sha')
    parser.add_argument('--expected-artifact-commit-sha')
    args = parser.parse_args()
    # Private receipt and owner arrive on stdin, never command arguments or public CI.
    try:
        private = json.load(sys.stdin)
        read = lambda path: json.loads(Path(path).read_text())
        manifest, issue = read(args.manifest), read(args.issue)
        html, client, visual = Path(args.html).read_text(), read(args.client_qa), read(args.visual_qa)
        if args.handoff:
            result = production_handoff(manifest, issue, html=html, client_qa=client,
                visual_qa=visual, expected_source_sha=args.expected_source_sha,
                expected_artifact_commit_sha=args.expected_artifact_commit_sha, private=private)
        elif int(issue.get('issue_number','0')) >= 8:
            result = {'authorized':False, 'action':'BLOCKED',
                      'errors':['Issue 008+ requires consolidated private production handoff']}
        else:
            errors = authorize_artifacts(manifest, issue, private.get('receipt'),
                owner=private.get('owner', ''), html=html, client_qa=client,
                visual_qa=visual, duplicate_sent=args.duplicate_sent)
            result = {'authorized':not errors, 'errors':errors}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        result = {'authorized':False, 'action':'BLOCKED',
                  'errors':['Invalid or unavailable authorization evidence']}
    print(json.dumps(result))
    return 0 if result.get('authorized') or result.get('action')=='ALREADY_VERIFIED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
