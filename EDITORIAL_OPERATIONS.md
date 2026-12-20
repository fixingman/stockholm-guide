# Editorial and subscription operations — Stockholm Guide

## Source coverage and freshness (Issue 009 onward)

A genuine full-window source review completed during this edition's preparation
window remains counted for the edition; its original observation timestamp,
scope, checked pages, pagination evidence and resolved leads are preserved.
The 18-review publication minimum and soft 30-review milestone count these
valid completed reviews, not fresh or repeated attempts. Missing, invalid,
partial, blocked, probe-only, pre-preparation and future-dated reviews never
count. Issues 006–008 retain their historical audit semantics.

The source audit, queue and dispatch separately report `fresh_reviewed_count`
and `freshness_recheck_ids` (completed reviews whose last genuine observation is
older than 72 hours). These IDs are not pending full-source closures and age
alone does not block release. Prioritize a focused change check for materially
time-sensitive listings or uncertainty and fresh original organizer verification
for all selected events under the unchanged final 24-hour gate. Explicit
date-bounded holiday closures can retain their original full-window coverage;
check for a change rather than repeating the entire review. On an unchanged
official listing, optionally record `freshness_recheck` on the existing source
scan with timezone-aware `checked_at`, actual `checked_urls` including the
registered primary calendar, `outcome: "unchanged"`, and a specific factual
`finding`. Preserve the original `checked_at`; invalid recheck metadata earns
no freshness credit. If materially new or contradictory evidence emerges,
correct the canonical review and reopen unresolved work as appropriate.
New checkpoint submissions and event evidence retain their real observation
and freshness checks. All event, image, pool, approval, duplicate, privacy,
artifact and delivery safeguards remain mandatory. Never carry coverage to a
different issue/window or use stale evidence as current event verification.

The current `guide_data.json` is **a legacy sample**, not a live or approved Sunday issue. The strict checks are intended for **new** editions. CI on sample data uses baseline mode to surface missing evidence without fabricating confirmations.

## Publication minimum: 18 genuine full-window reviews; target all 49 sources

Beginning with **Issue 006**, use all IDs from the live `discovery_sources.json` (49 as of 22 November 2026, but always derive it dynamically). Neither a 12-site sample nor simply registering a source is an acceptable full discovery pass. The scheduled `source_sweep.py` GitHub Action checks every public index before the Saturday/Sunday editor, captures candidate links, and publishes `source-audit:research/source-probe.json`. This probe is **not** proof of an editorial review: pages can be JavaScript-rendered, contain stale dates, or be a generic homepage.

The Saturday editor targets public content for **every ID**, investigates promising current dated organizer events, and records source-specific findings in `issues/next-draft.json.research_coverage.source_scans`. Sunday finishes/refreshes records toward the full-registry target. Issue 006 remains owner-only: do not modify `issues/current.json` or send subscribers. Luma requires the city index and ALL configured public category pages. A review need not yield a newsletter event. For blocked sources document HTTP/access errors, at least two retries and an alternative public search; never claim a blocked site was reviewed. No account sign-in, private-event circumvention or fictitious attendance.

Each `source_scans` record for Issue 006+ uses: `source_id`, `checked_at` (ISO with offset, within 72h of `published_at` for Issues 006–008; within the issue preparation window for 009+), `status` = `reviewed_leads` / `reviewed_no_fit` / `blocked_after_retry`, `checked_urls` (registered official calendar and required Luma category URLs), `finding` (substantive source-specific observation), `reviewer` and `review_method` (for successful reviews; `public_original_pages`, `public_browser` or `public_organizer_calendar`), plus `candidate_urls` for discovered leads or `attempts` and `alternate_search` for blocked cases. No private data belongs here.

The GitHub no-email production gate executes `source_coverage.py --strict` and requires at least **18 genuine full-window reviewed sources**, with the entire live registry as the target. Partial, invalid and probe-only records never count; duplicates and unknown IDs remain errors. It reports incomplete/missing IDs, retains the documented blocked-source budget, and saves an honest source-coverage report. Previously sent Issue 005 is exempt. Sunday Recovery picks up incomplete source IDs instead of restarting research; source coverage never overrides any subscriber or image safety checks.

## 1. Verified editorial facts

For every event in the new 14-day guide, collect fresh organizer evidence separately for:
- date/time (including time zone or explicitly variable schedule)
- venue/address
- ticket booking/availability (unknown is allowed but must be declared)
- price (unknown is allowed but must be declared)

Use the item's `verification` field, e.g.:

```json
{
  "title": "Example event",
  "url": "https://organizer.example/events/example",
  "organizer_url": "https://organizer.example/events/example",
  "event_start": "2026-11-20T19:00:00+01:00",
  "verification": {
    "checked_at": "2026-11-19T08:00:00+01:00",
    "date": {"status": "confirmed", "source_url": "https://organizer.example/events/example"},
    "venue": {"status": "confirmed", "source_url": "https://organizer.example/events/example"},
    "booking": {"status": "unknown", "source_url": "https://organizer.example/events/example", "note": "Tickets listed; live availability not checked"},
    "price": {"status": "confirmed", "source_url": "https://organizer.example/events/example"}
  }
}
```

For exhibitions with variable times use `schedule_note` rather than inventing `event_start`. A source URL and status record are audit metadata, **not** proof the underlying facts are true; the editor must actually inspect official pages. Refresh checks within seven days of send. Keep source URLs and machine-readable dates. Unknown or unavailable statuses must not be presented as confirmed.

```bash
python editorial_quality.py --data FRESH_ISSUE.json --history LAST_ISSUE.json --strict --report editorial-report.json
```

Strict mode blocks missing evidence or invalid photo identity review; source concentration and repeats produce editorial warnings and should trigger human reconsideration without arbitrarily deleting relevant experiences.

## 2. Diversity and novel discovery

Target ALL registered sources during discovery, then select from several distinct organizer classes: small venues and independent promoters; participatory studios and workshops; experimental theatres; exhibition and sound-art spaces; and official institution/event calendars. Treat aggregators as leads, then navigate to official organizer event pages. Research a sufficiently broad pool before filtering; do not invent event dates or availability.

```bash
python discovery_ranker.py --candidates researched-candidates.json --history LAST_ISSUE.json --output shortlist.json --limit 24 --organizer-cap 4
```

Candidates are researcher-supplied JSON, with fields `title`, `url`, optional `organizer_url`, `evidence_url`, `novelty` (e.g. `unusual`), `participatory`, and `image_candidate_url`. The ranker penalizes repeats, deprioritizes generic aggregators, deduplicates normalized titles, and limits any one organizer to four entries by default. The cap is an editorial heuristic, not a coverage limit; the full issue must include all relevant experiences. Inspect deferred items and override the cap when necessary.

## 2a. Edition breadth and intelligent reconsideration (17 November 2026)

A fresh 14-day issue is a real editorial survey, **not a nine-row technical rehearsal**. Start with the entire live `discovery_sources.json` and cross-check official organizers, Swedish-language programmes, venue calendars and useful cross-platform indexes. Aim for a meaningful variety of interesting experiences and at least 12 source domains / five categories when accessible. If the shortlist is unusually small, explicitly revisit overlooked source classes before publishing. Never force a numeric event quota or fill the edition with generic concerts; document actual scans and unavailable pages.

**Worth reconsidering** should also surface genuine **last-chance** opportunities from prior editions. Inspect past issues and their organizer pages for multi-week or multi-month exhibitions, installations and runs of performances. When a previously recommended experience is entering roughly its final **7–14 days** (or earlier for verified advance-booking constraints), evaluate whether it merits one timely resurfacing. Verify the official final date, remaining public access, admission / booking conditions, and distinguish closing dates from advance-booking deadlines. Display **LAST CHANCE** as a quiet scanning badge above the event title (the same existing cue style as THIS WEEKEND / JUST FOUND), **never prefix it into the event title**. Keep the verified closing date in the date line (e.g. **Closes 29 Nov**), not inside the title. The LAST CHANCE cue takes precedence over JUST FOUND, including newly spotted exhibitions that happen to be ending soon; do not show both cues for one event. Require explicit `last_chance: true`, a timezone-aware `event_end`, matching official `last_chance_source_url` and `final_review.organizer_source_url`, and a scheduled, non-sold-out status. Do not show the badge without original organizer evidence. Do not repeatedly relist the same show weekly; do not call ordinary repeat concerts or uncertain closing dates “last chance.”

Optional event metadata may include `event_end` (timezone-aware timestamp), `last_chance` (boolean), `last_chance_source_url` (official closing-date evidence), and `previous_issue_number`. These fields help editorial research, but alone do not establish truth. Source pages must be rechecked and `final_review` updated; existing strict gates and photo/recipient rules still apply.

## 3. Featured photography identity and email robustness

An HTTP 200, successful JPEG decode, or matching `og:image` tag only proves technical validity. It does **not** confirm that the photo depicts the actual event. Manually review exact event artwork; for an organizer-wide festival graphic, explicitly verify that the festival graphic is an appropriate representation of the named performance, rather than treating all festival images as interchangeable.

Add to each Top 3 entry:
```json
"image_identity_review": {
  "event_match": true,
  "reviewer": "Editor",
  "source_page": "https://organizer.example/events/example",
  "checked_at": "2026-11-19T08:00:00+01:00"
}
```

The source page must match the exact event page or an explicit organizer-owned alternate in `image_source_pages`. Never set `event_match: true` simply because a crawler returned an image; this requires real review. Keep `image_alt` descriptive and accurate. Respect embedding and reuse restrictions. Don't rehost copyright-protected photos unless separately approved.

Pre-send `delivery_guard.py --network --editorial-strict` checks actual HTML, HTTPS image downloads, and the editorial review records. This **does not certify Gmail's image proxy**. Design remains useful with images disabled: alt text for real photos, neutral HTML fallback cards for missing photos, visible event text and links. Preview light/dark mode and Gmail/iOS behavior manually when the visual design changes; never promise an automated screenshot test unless one is installed.

## 4. Private subscriptions and deliverability

**Do not store subscriber addresses, consent records, opt-out lists, or Gmail credentials in the PUBLIC GitHub repository, its CI artifacts, or commit history.** Maintain a private list of subscribers and a persistent suppression list with unsubscribe timestamps. Process opt-outs *before* the next send. A visible mailto unsubscribe is currently manual; this is **not** an automated one-click unsubscribe service. Respect opt-outs immediately. Do not add a `List-Unsubscribe` header unless it points to a functioning removal handler.

A local/private sender configuration can be validated using:

```bash
python recipient_guard.py --config /private/stockholm-recipients.json --report /private/recipient-check.json
```

Expected keys: `to`, `cc`, `bcc`, `consented`, `suppressed`, `unsubscribe_mailbox`, `mode` (`scheduled` or `test`). With `mode: test`, every BCC and CC recipient is blocked; tests are only for the owner address. For scheduled sends, require exactly one owner To, no duplicate addresses, active consent, and no suppressed recipients. If consent evidence is unavailable, do not fake it: verify permission with the sender before relying on the consent gate. The owner's standing authorization to send the existing scheduled list is not evidence of individual third-party opt-in.

Check sender identity, Gmail account authentication (SPF/DKIM/DMARC as relevant), bounce notices and unsubscribe requests separately from this local script. No analytics pixels or open tracking are included. Gmail Sent MIME read-back and receipt confirmation are distinct from successful inbox placement. If mail delivery bounces, remove or investigate that address; do not retry to a suppressed address.

## Mandatory fresh-send checklist

1. Find candidate events and run diversity shortlist; verify each final event against organizer sources.
2. Review the three selected event images for **identity** and anonymous HTTPS download reliability.
3. Render the full new issue HTML and run `delivery_guard.py --data FRESH_ISSUE.json --html OUTGOING.html --manifest manifest.json --network --editorial-strict --history LAST_ISSUE.json`.
4. Run private `recipient_guard.py` on the actual authorized recipient list and current unsubscribe records. Never use BCC for tests without explicit permission.
5. Only if both gates pass, send **exactly OUTGOING.html**. Read Gmail Sent MIME and compare against the manifest; log any mismatch **without automatically resending**.

The scheduled ChatGPT automation may not have the same runtime/files as GitHub CI. If it cannot run a gate, disclose that honestly instead of reporting it as passed. No CI job in this repository sends email.

## Coverage policy update — 30 November 2026

The publication minimum is 18 genuinely full-window reviewed sources, with a target of all 49 current registry sources (derive the target from the live registry). Missing, partial, invalid, blocked and probe-only sources never count; see the Issue 009+ source freshness policy above. Report exact reviewed/target, blocked, incomplete and missing IDs without claiming full coverage. Preserve valid evidence and continue outstanding research; do not restart the draft. This policy supersedes older full-registry publication prerequisites. All event-pool reconciliation, fresh organizer verification, image identity, duplicate prevention, recipient authorization and delivery gates remain mandatory. Issue 006 stays owner-only; no subscriber send and no change to issues/current.json. Rehearse only after every other safeguard passes.

Scheduled researchers and senders must also follow `AUTOMATION_RUNBOOK.md`. The completed owner-only Issue 006 test must not be sent again or promoted to subscribers.
