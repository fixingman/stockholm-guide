#!/usr/bin/env python3
"""Private, no-send checkpoint for a scheduled owner-only delivery.

Read actual Gmail duplicate-check/Inbox evidence on stdin; never put it in CI.
The caller still owns Gmail I/O. Exit zero may mean ALREADY_VERIFIED: always
read authorized/action, and never turn a retry into an automatic resend.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from editorial_quality import verified_timestamp
from final_freshness import audit_freshness
from release_authorization import (artifact_errors, clean_address, verify_release,
                                   verify_test_delivery)


def assess(manifest, issue, *, html, client_qa, visual_qa,
           expected_source_sha, private, now=None):
    now = now or datetime.now(timezone.utc)
    errors = verify_release(manifest, issue, channel='smoke')
    errors += artifact_errors(manifest, html=html, client_qa=client_qa, visual_qa=visual_qa)
    if not expected_source_sha or manifest.get('source_commit_sha') != expected_source_sha:
        errors.append('Validated artifacts do not match the requested immutable source commit')
    if issue.get('release_mode') != 'owner_only':
        errors.append('Owner handoff requires an explicitly owner_only issue')
    owner = clean_address(private.get('owner', ''))
    if not owner:
        errors.append('Missing verified owner mailbox')
    if errors:
        return {'authorized': False, 'action': 'BLOCKED', 'errors': errors}

    receipt = private.get('receipt')
    if receipt is not None:
        if receipt.get('source_commit_sha') != expected_source_sha or receipt.get('html_sha256') != manifest.get('html_sha256'):
            errors.append('Existing receipt belongs to different source or HTML; verify Gmail before proceeding')
        errors += verify_test_delivery(manifest, owner=owner, to=receipt.get('to', []),
                                      cc=receipt.get('cc', []), bcc=receipt.get('bcc', []),
                                      message_id=receipt.get('message_id'),
                                      received_html_sha256=receipt.get('received_html_sha256'),
                                      received=receipt.get('received') is True,
                                      subject=receipt.get('subject', ''))
        if receipt.get('inbox_label_verified') is not True:
            errors.append('Private receipt must confirm the actual Inbox label')
        return {'authorized': False, 'action': 'BLOCKED' if errors else 'ALREADY_VERIFIED',
                'errors': errors, 'send_again': False}

    duplicate = private.get('duplicate_check') or {}
    checked = verified_timestamp(duplicate.get('checked_at'))
    if not checked or not timedelta(0) <= now - checked <= timedelta(minutes=10):
        errors.append('Missing fresh real Gmail duplicate search (within 10 minutes)')
    if duplicate.get('issue_number') != issue.get('issue_number') or clean_address(duplicate.get('owner', '')) != owner:
        errors.append('Duplicate search must cover this exact issue and owner mailbox')
    count = duplicate.get('matching_issue_sent_count')
    if type(count) is not int or count < 0:
        errors.append('Duplicate search must report the actual matching Sent count')
    elif count:
        errors.append('A matching owner test already exists; verify its Inbox copy, never resend automatically')
    if [clean_address(x) for x in private.get('to', [])] != [owner] or private.get('cc') or private.get('bcc'):
        errors.append('Test must have exactly the owner in To and no CC/BCC')
    errors += audit_freshness(issue, now=now)['errors']
    return {'authorized': not errors, 'action': 'BLOCKED' if errors else 'SEND_OWNER_ONCE',
            'errors': errors, 'subscriber_delivery_authorized': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ('manifest', 'issue', 'html', 'client-qa', 'visual-qa', 'expected-source-sha'):
        p.add_argument('--' + arg, required=True)
    a = p.parse_args()
    try:
        load = lambda path: json.loads(Path(path).read_text())
        result = assess(load(a.manifest), load(a.issue), html=Path(a.html).read_text(),
                        client_qa=load(a.client_qa), visual_qa=load(a.visual_qa),
                        expected_source_sha=a.expected_source_sha, private=json.load(sys.stdin))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        result = {'authorized': False, 'action': 'BLOCKED',
                  'errors': ['Invalid or unavailable private owner-handoff evidence']}
    print(json.dumps(result, indent=2))
    return 0 if result['action'] in ('SEND_OWNER_ONCE', 'ALREADY_VERIFIED') else 1


if __name__ == '__main__':
    raise SystemExit(main())
