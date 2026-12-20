# Sunday release integration, subscriber privacy and scanning cues

## Weekly delivery obligation — owner instruction 21 December 2026

The weekly owner-only test must not be quietly skipped. Sunday 09:00 Stockholm remains the deadline, not a cutoff that invalidates a still-current edition. The deterministic lifecycle may recover the immediately next unpublished production draft through the end of its genuine coverage window; late_recovery is explicit; preserve exact dates, actual evidence, strict event freshness, source minimum, images, QA, duplicate checks and all recipient protections. Monday recovery slots use the existing editor and audit, not a new worker. Prioritize a verified late test before research for the next edition; never send an obsolete edition. The owner explicitly requested one owner-only [TEST] every week, including Issue 009. This is standing authorization for one strict, sealed production-candidate staging email to the existing verified owner only (no CC/BCC). Bind the exact issue/window, source SHA, HTML digest and subject to that authorization in the private bundled handoff; require real zero-duplicate searches and actual Inbox/MIME verification. Do not send a revision without separate explicit approval. It is not approval for any subscriber send; subscriber release still requires separate exact candidate authorization and private gates. CI never sends. If the owner test is blocked by a real failure, continue repair with truthful evidence and surface the precise blocker, not a skipped-week status.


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

## Issue 008 onward — candidate first, publication after delivery

This section supersedes older instructions that promote current.json before the
owner staging message. Keep the existing Sunday cadence with a 14-day coverage
window. Within the 72-hour preparation window, finish the production-mode
next-draft and let the existing draft workflow seal its exact production candidate.
The fully-validated-production-candidate artifact contains the HTML, issue,
manifest, both QA reports, runtime and hash index. The validated-sunday-candidate
branch contains the same checked public files. Pin its exact verified commit
before staging (artifact_commit_sha); the public production delivery record must
retain that commit so later branch updates cannot replace an approved artifact.
Nothing is sent by CI.

Private staging uses the exact candidate HTML with a [TEST] subject, explicit
artifact-bound owner authorization and owner-only To, empty CC/BCC; verify the
actual Inbox receipt and decoded digest. Production requires separate explicit
authorization, matching staging receipt, fresh timestamp/recipient/suppression
and duplicate checks using the bundled release_authorization.py --handoff.
Only SEND_PRODUCTION_ONCE / authorized=true permits delivery; ALREADY_VERIFIED
means recover existing receipt only. Send the unchanged HTML
once; verify actual Sent MIME. Run delivery_history.py privately and atomically
publish the exact sealed issue.json plus matching public history. The Issue 008+
weekly gate refuses to rebuild or publish an unsealed/mismatched candidate; it
copies verified bytes, retaining the original candidate source commit.
Never reconstruct delivery history or resend when publication fails. Previous
owner-only tests are not production candidates. The production schedule remains
paused until explicitly re-enabled. Issue 007 was manually delivered; it is
not an example of a sealed production artifact and must never be resent.


## Full-window source review — minimum 18, target 49

Target every registered source, including every configured discovery URL. Publication requires a minimum of 18 genuinely full-window reviewed sources out of the current 49; incomplete coverage above that minimum is reported honestly and does not itself block publication. The discovery sweep retains all extracted candidate links and publishes individual source packets under `source-audit:research/source-packets/`. A source packet is not evidence that a source has been reviewed. Examine the complete issue date window, including relevant pagination, date selectors, additional categories and browser-rendered listings; verify suitable candidates against original organizer pages. Do not stop after finding one event or after any fixed sample size. Save partial findings and unresolved relevant leads without promoting the source to complete.

Each successful `source_scans` row includes `window_review`: `window_start`, `window_end` matching the issue; `listing_pages` actually examined (also in `checked_urls`); `pagination_status` equal to `not_applicable` or `window_exhausted` only when justified; `unresolved_relevant_leads: []` only after resolving them; and specific `completion_evidence` explaining how the complete window was covered. If the calendar is incomplete, truncated, paginated or inaccessible, continue or retry. An inaccessible source must retain the documented blocked status rather than count as a successful review. Use a source-specific approach when a public listing needs a browser or has substantial results; record actual evidence, not manufactured completion fields. The existing source audit checks this contract; it cannot independently prove the truth of a reviewer assertion. Never count missing or incomplete source evidence toward the minimum 18; all event, image, freshness, duplicate and delivery safeguards still apply.


## Critical: source review accounting is NOT a reviewed event pool

A test which uses the same newsletter events as an already delivered issue and merely attaches 49 `source_scans` rows is **NOT a full-source-to-output rehearsal**. This exact false positive occurred in the 22 Nov Issue 005 owner tests: the email body was identical despite new source leads. Never call that successful editorial integration.

For Issue 006+, after reaching the minimum genuine source coverage, maintain a structured `research_coverage.eligible_verified_events` array containing every individually reviewed suitable event in the fortnight, including items promoted to email and those that fit only the calendar. Each record must have `source_id`, `title`, original event `url`, `verification_status=verified_eligible`; provenance must be either a genuine `reviewed_leads` scan containing the exact URL or an accepted, SHA-256-verified same-issue checkpoint with the exact original event record, supporting detail lead and valid organizer review. For the latter, any unresolved event URL must be resolved by accepted evidence; the source itself remains incomplete and does not count toward the minimum 18 or target 49. A contradictory completed scan requires explicit correction. Include only genuinely organizer-verified eligible events, not raw crawl links or speculative availability. The `editorial_pool_audit.py` executable release check requires every eligible event's original URL to occur in exactly one of newsletter `top3` / `new_discoveries` / `worth_reconsidering` or `calendar_only_events`, and forbids unexplained extra selections, omissions and duplicates. Keep newsletter selective; calendar contains the larger eligible pool. Do not force events from no-fit sources.

The isolated Issue 005 owner rehearsal must additionally compare selections to the actually sent `issues/current.json`, require at least one genuinely new original event URL and at least one verified `calendar_only_events` entry, and fail if it merely re-renders the old issue. This guard is intentionally red for the old owner fixture until real new editorial findings are verified and integrated. Green 49/49 source record coverage is not proof of event breadth or new newsletter content. Do not send a repeated owner test merely because photo/render checks pass.


## Reviewed-event pool to newsletter AND calendar (Issue 006 onward)

The sweep's public `source-probe.json` is discovery evidence, NOT the event database.
The Saturday/Sunday editor targets **every** registry source and its dated original
event pages. Keep truthful per-source `research_coverage.source_scans` and
record the **complete eligible verified event pool**, not merely the 3 Top Picks
and other newsletter selections. Do not force an event from a source with no fit.

The canonical public issue `issues/current.json` has two outputs:
- `top3`, `new_discoveries`, `worth_reconsidering`: editorial newsletter
  selections that also appear on the calendar;
- `calendar_only_events`: every other suitable, individually verified
  event within the fortnight that did not fit in the email. No arbitrary cap.

Each `calendar_only_events` row requires `source_id`, original public HTTPS
`url`, `title`, `dates`, `venue`, and `final_review` with timezone-aware
`checked_at`, matching `organizer_source_url`, `event_status=scheduled`,
and a truthful booking status. When the organizer confirms exact session time,
set timezone-aware `event_start` within the issue's 14-day window. Without an
exact session time, leave `event_start` unset and label it flexible: **never
invent a pin**. The exact event must have independent provenance: a matching genuine
`reviewed_leads` candidate or an accepted same-window event checkpoint with
verified content hash and supporting original-page evidence. Partial sources
never count as completed coverage. The strict 24h final event gate remains unchanged; source freshness is separately reported from Issue 009 (see above).
Do not add sold-out, cancelled, blocked, expired, or unverified links to public
calendar-only entries. `build_calendar.py` rechecks this provenance and
freshness independently before rendering. If a verified event was excluded
for editorial relevance or duplicates, do not add it as calendar filler.

Every Sunday handoff should summarize counts: source IDs accounted for,
public candidate links, individually verified eligible events, newsletter
events, extra calendar-only events, and rejected/unverified leads. The count
of raw probe links is **not** the verified-event count. Saturday saves the
full reviewed pool in `issues/next-draft.json`; a separately authorized later subscriber release carries it into
`issues/current.json` without silently dropping non-newsletter eligible
events. The Pages job regenerates `calendar.html` from the exact current
issue; public CI never handles subscribers or sends email.

## Full-registry discovery target and minimum review gate (Issue 006 onward)

**Every source in the live `discovery_sources.json` is part of the scan** — not just 12 organizers, nor the subset ultimately selected for the newsletter. Never hard-code the count: there are 49 as of 22 Nov 2026, and new sources must be automatically included.

1. Before Saturday 15:00 and Sunday 09:00 Europe/Stockholm, the GitHub Action `Sweep every registered public source (no email)` performs anonymous, bounded public HTTP probes of every official source calendar and every Luma category URL, with read-only Chromium supplementation for JavaScript-heavy listings. It writes **both** public `research/source-probe.json` and **`research/source-review-checklist.json`** to the separate `source-audit` branch and uploads both as GitHub artifacts. The checklist contains exactly one row for every registered source, marked `NOT_REVIEWED` until the Saturday/Sunday agent actually examines it. HTTP success is never editorial verification; no private records or emails are used. If the scheduled report is absent or stale (>6 hours), editorial agents must consult the live registry and genuinely review the missing sources themselves, not waive the coverage gate.
2. Saturday Prep reads the live registry and both `source-audit:research/source-probe.json` and `source-audit:research/source-review-checklist.json`, targets public event-listing evidence for all registered source IDs, reaching at least 18 genuine full-window reviews before publication and records `research_coverage.source_scans` in `issues/next-draft.json`. An HTTP 200 / source-probe link does **not** make a source editorially reviewed. Look for actual dated original organizer pages and qualify dates, location, availability and fit. Mark a source as `reviewed_leads` with actual event URLs, `reviewed_no_fit` with a source-specific finding, or `blocked_after_retry` with at least two documented URL/outcome attempts and an alternate public search.
3. Sunday resumes incomplete Saturday source reviews toward the full target, refreshes facts by actually rechecking sources, and preserves the log in the canonical draft. Issue 006 remains owner-only; do not copy it into `issues/current.json`. Each record needs `source_id`, `checked_at`, `checked_urls` including the registered official index (and all configured Luma category URLs), `finding`, and a named `reviewer` plus `review_method` for successful reviews. For Issues 006–008 review timestamps must be within 72h before publication; from 009 use the separate coverage/freshness policy above. Only public provenance; no subscriber data.
4. The **real GitHub production job** runs `python source_coverage.py --issue issues/current.json --registry discovery_sources.json --strict --report release/source-coverage-report.json`. From Issue 006 this requires at least 18 valid full-window reviews. Missing, incomplete, invalid or probe-only records are excluded and reported; aged completed reviews follow the Issue 009+ policy above. Duplicate/unknown IDs, fabricated evidence and >20% documented blocked sources still block release. It accepts a small number of documented inaccessible sources only after retries; those are reported separately and never counted as successful reviews. The audit report is attached to the validated release artifact. A strong editorial shortlist can have zero items from an inspected source; never pad the issue merely to claim breadth.
5. On failures, Sunday Recovery resumes using the saved draft and public probe, explicitly names incomplete IDs, retries inaccessible sources, and reruns the same gate. **Do not bypass or forge the source audit.** Issue 005 is historically exempt because it was sent before this rule.

This reports source attempts and coverage gaps honestly, not that every external site is accessible or that the automated probe itself fully verified every listed event. Only actual editorial reviews count toward verified coverage. Existing live photo, event-freshness, owner-only Gmail and private release authorization safeguards are unchanged.

## Status: staged, not yet proven on unattended Sunday

GitHub CI and the ChatGPT Sunday automation run in separate environments. A successful build from the frozen `guide_data.json` sample must NOT be represented as a fresh Sunday delivery. The scheduled Nov 8 automation recorded a failed run despite a message being visible in Gmail Sent, so actual orchestration remains a risk.

**New production gate**: `.github/workflows/weekly-release-gate.yml` runs automatically when **`issues/current.json` is committed**, or can be manually dispatched. The trigger intentionally does NOT run on a workflow-file change with no fresh issue.

For a new issue:
1. Research all 14-day events and build `issues/current.json`. It must contain only public editorial event information, never subscribers or consent records. Include `issue_number`, `date_range`, `published_at`, Top 3 image metadata, full listing, event verification, and final review.
2. Revisit each event's actual organizer listing **within 24h before sending**. Record `final_review` with `checked_at`, `organizer_source_url`, `event_status` and `booking_status`. This is a factual editorial action performed by the editor/research assistant, NOT an automatic inference from a HTTP 200.
3. Commit fresh `issues/current.json`. Wait for the **Validate fresh Sunday newsletter (no sending)** GitHub run for that commit. It runs the actual Minimal Editorial renderer and `delivery_guard.py --network --editorial-strict --freshness-strict`. It rejects old sample issue #002, missing verified facts/identity reviews, stale event review, unavailable or cancelled events in available sections, broken remote images, missing links and unfit layout.
4. After SUCCESS, GitHub publishes the checked files onto dedicated branch `validated-sunday`, paths `verified/outgoing.html`, `verified/delivery-manifest.json`, `verified/issue.json`, and `verified/client-qa.json`. Fetch these exact files with the connected GitHub `fetch_file` action using `ref='validated-sunday'` — no ZIP extraction. Check `manifest.release_channel == 'production'`, `ready_for_delivery`, `source_commit_sha` equal to the fresh issue commit SHA, strict editorial/freshness checks, matching issue ID and SHA-256 HTML digest. **Only that exact checked HTML** is eligible for a regular authorized send. Do not send HTML from a previous Gmail message or a static preview. The original `verified-sunday-issue-html-and-manifest` ZIP is retained as a separate audit artifact.
5. Independently check the **private** subscriber/consent/suppression list. Confirm opt-outs/bounces from Gmail. Never upload recipients, consent notes, raw Gmail MIME or private credentials to GitHub.
6. Send the single normal Sunday mailing with the authorized subscriber list, then read back the Gmail Sent MIME and compare the HTML to the release manifest. Report actual delivery separately from orchestration status. Do not resend automatically after an audit mismatch.

**Integration evidence (2026-11-10):** The GitHub smoke workflow successfully published a separately marked TEST-only branch `validated-sunday-smoke`. The connected GitHub action successfully fetched its actual HTML and manifest, and an owner-only `[TEST]` email was sent by Gmail using precisely that HTML, with zero CC/BCC. A read-back of the decoded Sent MIME confirmed normalized HTML byte-for-byte matches the validated file (four section strips, four image elements). No subscription recipients were contacted. This proves the GitHub-branch-to-Gmail handoff can work in the current interactive environment; it does NOT prove that the scheduled November 15 automation can execute fresh research, commit, wait for the CI run, fetch the matching production branch and send unattended. That remains unverified until the actual scheduled run completes all six stages. CI never sends email.

## Enforced five-stage release protocol — 2026-11-16

This protocol supersedes earlier direct-to-BCC delivery advice. **No subscribers are involved in staging.**

1. **Research/build**: Saturday prep is a draft; Sunday performs new research and compiles an unrehearsed current issue. Original organizer verification is still required.
2. **Automated preflight**: GitHub checks organizer evidence, final 24-hour freshness, links and three authentic, identity-reviewed HTTPS photographs. Any missing photo or HTTP error is a hard failure.
3. **Automated visual release**: The **actual release HTML** is rendered in Playwright Chromium with image loading ENABLED (390px light and dark, 650px light), requiring three complete natural-size photos, zero fallbacks and no horizontal overflow. A separate images-blocked responsive QA suite remains mandatory. Screenshots and both QA reports are retained in the GitHub Actions artifact; the validated production branch contains visual-qa.json and client-qa.json. This is browser rendering, NOT a real Gmail or Apple Mail client rendering guarantee.
4. **Private staging inbox**: Only after all gates pass, the connected Gmail automation sends the **exact production-validated HTML** once with a [TEST] subject to the owner only, To=owner, CC=[], BCC=[]. Look up an existing test before sending. Confirm the message was actually found in the owner's Inbox and that received MIME decoded HTML matches the validated production digest, plus the exact To/CC/BCC headers. Store the stage receipt privately in the automation's execution context, keyed by issue, source commit and HTML hash; **never on the public repository**. A Sent-only check is insufficient.
5. **Production delivery**: Only after the private inbox receipt passes, separately check suppression/consent and existing Gmail Sent for duplicates. Then, and only then, send the SAME validated production HTML once to the authorized subscriber list. Audit outgoing MIME; do not resend automatically after uncertain delivery.

The pure `release_authorization.py` policy and `test_release_authorization.py` regression suite require: a matching immutable source SHA, approved editorial/freshness gates, 3/3 live image checks, zero fallbacks, owner-only staging proof, matching received HTML digest and no duplicate production send. The implementation is fail-closed by design.

**Caveat**: GitHub CI does not have private Gmail credentials or subscribers, and therefore cannot itself prove the inbox step. The connected Sunday/Recovery automation owns stages 4–5; staging and production still need to succeed in an actual unattended Sunday run to count as fully proven. No third-party email-client preview service is connected. If Gmail Inbox read-back cannot be completed, production must remain unsent and the user receives an actionable warning.

## Test types and release evidence (2026-11-16)

Treat these as separate proofs, not interchangeable green checks:

1. **Functional/resilience CI**: fixed historical fixture checks HTML semantics, image-blocked legibility, two live archival images plus one honest fallback, deliberately broken-image failures, and MIME digest matching. Passing this does NOT certify the visual experience of a current issue.
2. **Owner-only visual E2E**: a newly researched issue declares `rehearsal: true` and `visual_test: true`, receives independent source/identity review for each Top 3 photo, and runs the real GitHub strict release gate with **three downloadable real images and zero fallback thumbnails**. Only the matching validated smoke HTML may be sent once to the owner, with a [TEST] subject, zero CC/BCC, after checking Gmail Sent for duplicates; then compare decoded Sent HTML to the release manifest hash. A fallback-only smoke run is a transport test, NOT visual E2E.
3. **Normal subscriber production**: the same three-photo and current event/editorial/freshness gate plus recipient/suppression checks, matching production manifest and verified Gmail Sent audit. Never let an owner test use the real BCC list.

Pre-send HTTP image checking detects currently broken source links, but cannot guarantee future email-client proxy behavior; Litmus or Email on Acid can provide representative Gmail/Outlook/Apple Mail screenshot QA, while Playwright is useful for deterministic browser/mobile/dark-mode regression (not a real email-client emulator). Keep image-blocked resilience tests despite production zero-fallback requirement.

## Discovery breadth and featured-image release policy (updated 15 November 2026)

Read the live source registry at `discovery_sources.json` (49 sources as of 2026-11-30, including Luma); derive the count dynamically rather than trusting older snapshots. Both Saturday preparation and independent Sunday research should consult the full registry, target all 49 current sources with a publication minimum of 18 full-window reviews, aim for 5 cultural categories, and record which sites were actually visited and where coverage was impossible. Those are **research coverage targets**, not quotas for publishing events. Featured picks and listings are chosen by editorial fit, not artificially distributed evenly among venues. Direct organizer pages remain authoritative for details.

**Production quality safeguard**: Production releases invoke `delivery_guard.py --require-featured-photos` and reject missing / unverified Top 3 photographs. A production issue must have **three independently identity-reviewed authentic event/year images**, HTTPS links that successfully load and decode, and **zero** visual fallback tiles. First search organizer/artist event pages for a valid real photo; if the image cannot be verified, select a comparably strong event with a verified image for the Top 3, while retaining the original worthy event in the full lists. Never use unrelated stock/festival art, reuse expired verification timestamps, or fake image review. If three images cannot be found, **block subscriber delivery and report the issue**. Earlier text fallback support remains available for drafts and owner-only smoke tests, but must not become the normal BCC release. Running late on Sunday is preferable to compromising these checks; no extra resends are authorized.

## Final 24-hour freshness schema

```json
"final_review": {
  "checked_at": "2026-11-15T08:20:00+01:00",
  "organizer_source_url": "https://organizer.example/events/real-event",
  "event_status": "scheduled",
  "booking_status": "required_unverified",
  "notes": "Event still listed; remaining ticket inventory unavailable to verify"
}
```

Allowed `event_status`: `scheduled`, `rescheduled`, `cancelled`, `unknown`. Allowed `booking_status`: `available`, `sold_out`, `required_unverified`, `not_required`, `unknown`. If sold out, cancelled or rescheduled, correct the listing or move it to the unavailable section; don't silently send a stale recommendation. Timestamp alone does not prove the event was checked.

## Visual scanning cues — conservative and optional

The renderer now computes a short inbox preheader from **the real Top 3 titles**, instead of recycling the generic intro. Each event may display up to **two** quiet uppercase inline cues **above its title**, never colorful badges and never at the expense of event rows:

- `THIS WEEKEND`: requires issue `published_at` and timezone-aware `event_start` falling on the next Saturday/Sunday in Europe/Stockholm.
- `BOOK AHEAD` or `LIMITED PLACES`: requires explicit `booking_signal` (`advance_required` / `limited`) **and** confirmed booking evidence in `verification.booking.status`. Do not infer urgency from loose prose.
- `JUST FOUND`: requires `first_seen_issue` to equal the current `issue_number` and `new_discovery_verified: true`. Check historical newsletters before declaring it new.

If evidence is absent, render **no cue**, not an unverified assumption. The familiar black section strips and full-length editorial list remain unchanged. The sample issue lacks this structured metadata, so its layout remains visually stable and won't show synthetic cues.

## Privacy and consent

`.gitignore` ignores `private/`, `subscriber*.json`, `recipient*.json`, `consent*.json`, and `suppression*.json`. Pages CI fails if private subscriber files are accidentally tracked. Gitignore does not remove already committed data; use private external storage and provider access controls. `recipient_guard.py` requires explicit private consent information and opt-out exclusions. Do not fake consent or publish names/addresses. Existing mailto unsubscribe requires manual follow-through; one-click unsubscribe is not configured. Test emails: owner only, no CC or BCC.

## Screenshots

The email-client browser test stores six light/dark, 320/390/650-pixel, images-blocked screenshots as a **downloadable ZIP artifact** under GitHub Actions → run details → Artifacts. Artifacts expire after their retention period; they are not permanent files in the code repository.


## Executable private authorization boundary

Immediately before any subscriber send, execute `release_authorization.py` with
`--manifest`, `--issue`, `--html`, `--client-qa` and `--visual-qa` pointing at the
exact fetched production artifacts. Supply a JSON object on stdin with `owner`
and `receipt` (the private Inbox receipt described above). Keep these inputs
outside the public repository. Require exit 0 and `authorized: true`; inability
to execute or missing evidence blocks delivery. Never manufacture a receipt.
The command sends nothing. It recomputes outgoing HTML's digest, requires both
QA reports to be bound to that digest with all required scenarios passing, and
checks the matching owner-only Inbox receipt. Pass `--duplicate-sent` whenever
an existing production send was found; this must fail. Recipient suppression
and consent checks remain a separate mandatory private gate.

This guard is called by the private mail agent; it is not a transport-level lock
on the Gmail connector. End-to-end Inbox delivery remains unproven until an
actual authorized staged release completes. Do not equate historical-fixture CI
with that proof.

## Featured-image performance optimization (17 November 2026)

Before rendering a newly committed fresh issue, the no-email GitHub release gate now runs `optimize_issue_images.py` to create an **ephemeral** `release/optimized-issue.json`. It fetches each verified original featured photograph, tries smaller variants from the **same organizer or image-CDN host** (supported WordPress, Sanity and Next.js resize URL conventions), and compares decoded pixels to reject unrelated or cropped images. It prefers images around 1024px wide / 350 KB, and only switches when the source-hosted variant is sufficiently smaller and its identity matches. The committed source issue and original image metadata remain unmodified; successful variants retain `image_original_url` and optimization evidence. The renderer, delivery guard, browser QA, artifact issue JSON, and email must all use the **same optimized output**.

If a host cannot serve a matching smaller original, the pipeline keeps the verified original and emits the existing `large_image` warning rather than making a broken link or silently copying copyrighted imagery. A warning is **not** proof that the photo was optimized. An editor can select a different organizer-supported size where available. Separately, **explicitly authorized** hosted copies produced by `image_pipeline.prepare()` are constrained to roughly 1024×800 pixels with a JPEG compression budget; unapproved organizer photos are never rehosted automatically.

All existing three-photo identity, anonymous HTTPS image loading, zero-fallback, responsive, and images-enabled Chromium requirements remain in force. No-email regression tests cover URL host preservation, image similarity, fallback, and idempotence.

## Owner consent attestation and repeated-feature safeguard (22 November 2026)

The owner explicitly confirmed that **the existing seven previously mailed subscribers** gave consent through other channels. Treat that as the owner's current attestation for that unchanged recipient group; previous messages in Gmail are not required as supporting records. This attestation does **not** authorize adding a new subscriber or ignoring a later opt-out. Continue to reconcile the intended recipient group against the previous scheduled mailing, check suppression/opt-out and delivery-failure signals, exclude anyone who opted out, and verify there is no production duplicate before sending. Never publish recipient addresses or private consent records to this repository.

The final executable `release_authorization.py` remains separate from consent: it checks actual validated HTML, production manifest, source SHA, successful fresh editorial/image/visual gates, verified owner-only Inbox receipt, and duplicate-send status. It **must actually run and return exit 0 and authorized=true** in the private delivery environment; passing GitHub CI or reviewing the files manually does not count as its execution. Do not put a private receipt into GitHub CI or logs. If no execution environment can run this command with the matching private receipt, delivery remains blocked; give an explicit reason instead of treating it as an ambiguous failure.

The previously validated issue **005** reused all three TEST-006/TEST-008 Top Picks (and Aliquī was already in production issue 004). This was an editorial regression, not a photo-validity failure. From **issue 006 onward**, strict production CI reads `issues/featured-history.json` and fails repeated Top 3 selections using normalized title **or exact organizer event URL**. The history includes earlier owner-only highlighted emails as well as published editions. Seek authentic new images for genuinely fresh picks; move worthwhile repeats to **Worth reconsidering** instead. After each accepted release, append its Top 3 titles and exact organizer event URLs to the public **title-only (no recipients)** history. Do not retrofit or invalidate old test receipts by pretending they are a new issue.

## Coverage policy update — 30 November 2026

The publication minimum is 18 genuinely full-window reviewed sources, with a target of all 49 current registry sources (derive the target from the live registry). Missing, partial, invalid, blocked and probe-only sources never count; see the Issue 009+ source freshness policy above. Report exact reviewed/target, blocked, incomplete and missing IDs without claiming full coverage. Preserve valid evidence and continue outstanding research; do not restart the draft. This policy supersedes older full-registry publication prerequisites. All event-pool reconciliation, fresh organizer verification, image identity, duplicate prevention, recipient authorization and delivery gates remain mandatory. Issue 006 stays owner-only; no subscriber send and no change to issues/current.json. Rehearse only after every other safeguard passes.

## Issue 006 audit at d52c943 — 30 November 2026

The earlier checkpoint `74f3a24051d6915a10f22a23ae66ac9a58ba76b3` independently validates as 18 full-window source records at the current planning horizon. Current base `d52c943af7e1f93ba3cc5eb8fe69b23dc991ccb1` has 31 valid full-window records at that horizon, zero documented blocked sources and 18 missing source IDs. This meets the minimum but does not mean 49/49 coverage or fresh re-research in this policy-change run. Derive counts from `editorial_queue.py`, not historical `review_progress` bookkeeping.

The exact saved draft still fails release preflight: its `published_at` precedes 30 review timestamps by more than ten minutes (only one source qualifies against that recorded release time), draft status remains incomplete, Top 3 has zero events, and the 82-event pool has two MINT original URLs absent from matching reviewed candidate evidence. Do not repair this by inventing review times or changing evidence. Set an actual release time only when preparing the real validated issue, then recheck freshness and all other safeguards. Owner-only rehearsal was not run. All draft fields except the obsolete coverage-policy note were preserved; `release_mode=owner_only` and `issues/current.json` are unchanged.

Hosted ChatGPT editorial/recovery/release task prompts could not be inspected or updated: no local automation definitions were present, the automation tool did not expose task IDs/configuration, and the schedules page returned HTTP 403. Existing task schedules/status were not changed. Once access is available, update those existing prompts in place, preserving schedules, enabled state and other safeguards: minimum 18 genuine full-window reviewed sources, target all live sources (currently 49), honest exact coverage and remaining IDs, resume the saved draft, and no Issue 006 subscriber send or current.json change. See `research/issue006-policy-audit-2026-11-30.json` for machine audit details.

## Scheduled handoff migration — 1 December 2026

See `AUTOMATION_RUNBOOK.md` for the current scheduled execution contract. Minimum
18 genuine full-window source reviews and the full-registry target remain.
The three active hosted tasks (editorial review, combined Sunday release/recovery,
and failure email) were updated in place; the older prep and recovery tasks were
aligned while remaining paused. Their schedules and states were preserved.
Issue 006's owner-only test was successfully delivered and verified on 1 December;
recover its existing private receipt instead of repeating it. No subscriber send
or current.json promotion is authorized for this protected edition.

Code-only commits now run regressions without replaying strict production checks
against the old public issue. Actual current.json changes and explicit dispatches
with validate_current_issue=true retain every strict check. A matching owner-only
draft suppresses only the false missing-subscriber alert for that exact fortnight;
real failures and missed later editions still alert. Historical transport fixtures
cannot overwrite the live owner artifact branch. The private owner-delivery
checkpoint returns ALREADY_VERIFIED for a matching completed receipt and does not
send mail. Unattended future subscriber delivery remains unproven until an actual
scheduled run completes with its execution and private-evidence requirements met.

The private handoff runtime is now packaged independently as `owner-handoff-runtime-stdlib`; it uses Python standard library only. Keep the helper-code revision separate from the original release source SHA and never place private evidence in that public runtime artifact.


## Explicit late subscriber edition authorization — 1 December 2026

The owner explicitly authorized preparing and sending the missed Sunday mailing
once to the unchanged existing approved subscriber group on 1 December. This
narrow authorization supersedes earlier blanket no-subscriber/no-current.json
restrictions only for the separately prepared production late edition, Issue 006,
delivery_id `late-20261201-issue006`, visible dates 2–12 December. The original
`issues/next-draft.json` owner-only rehearsal, historical validation and completed
owner test remain untouched and must never be resent or silently relabelled.

The late production edition removes seven elapsed event recommendations and the
elapsed ORE session, promotes the free Váimmus Guovlu programme to Top Picks,
retains Sigur Rós as calendar-only with no seat-availability claim, and corrects
current published prices. Its 75 eligible events reconcile into 13 newsletter and
62 calendar-only entries; source coverage remains 31/49, with 18 outstanding.
This is a continuation of the original Sunday research window, not a claim that
new full-window reviews were performed. Public calendar evidence retains actual
checks within its existing 72-hour limit; newsletter organizer checks meet the
24-hour gate. No timestamp may be invented or refreshed without actual review.

Require successful strict production validation of this exact current.json commit,
matching production-channel artifacts and all photo/QA/freshness checks. Stage
that exact new production HTML once to the owner with a distinct [TEST] subject;
previous smoke receipts do not authorize a new production artifact. For production
staging, execute verify_release(channel='production') and artifact_errors, and
check actual Gmail staging duplicates. The owner_delivery_handoff smoke helper
requires owner_only and must not be used to relabel production data. After actual
Inbox and MIME verification, execute release_authorization.py with the matching
private receipt, and recipient_guard.py with real consent/suppression evidence.
Only actual authorized=true plus a fresh zero-production-duplicate search permit
one subscriber send. Resolve the existing group privately from the prior mailing,
apply the owner's existing consent attestation and later opt-outs; add nobody.
Do not put recipients or mail evidence in GitHub. Register exact HTML as a
transferable connector file before Gmail body_file; a bare local path is invalid.
Any uncertain send requires inspecting Sent, never an automatic retry.

This is a one-time late release, not a schedule or recipient-policy change.


## Late edition completed — 1 December 2026

The existing scheduled Sunday Release task was manually triggered and completed
the one-time late Issue 006 release. Strict production run 46731485900 passed for
source `c1cac8674351916cfe6062a032c302d7415508d0`; published artifact commit
`7c67c98fe72cc99521fc4fb9f700f65f1a03a691` contains the fully bound production
manifest. Validated HTML SHA-256:
`e53589be70a08d9b406e5aa243656620194d2f332ec2ba789c6d60bb5816032a`.

Actual private recipient/freshness checks passed. One new production-artifact
owner staging email was confirmed in Inbox and its decoded raw MIME matched.
The task actually executed release_authorization.py, exit 0 / authorized=true,
then sent exactly one production message to the unchanged approved group.
Gmail Sent headers and raw MIME were verified; independent payload_integrity.py
verification matched both staging and production to the validated digest. A
post-send duplicate replay returned authorized=false, Already sent. Private
recipient lists, immutable mail IDs, raw MIME and receipts remain private.
Individual subscribers' Inbox placement has not been independently verified.

This one-time late authorization is consumed permanently. Never resend this
edition, original Issue 006 smoke, or scheduled-owner-20261201-01. The original
owner-only next-draft.json and its entire research pool remain unchanged.
Today proves the subscriber path in a manually triggered scheduled task with
supervised recovery. A regular Sunday without manual intervention remains
unproven. Schedules and enabled/paused states were not changed.

Operational lessons: fetch public code with the connected GitHub file tool or
a verified portable package instead of relying on raw.githubusercontent.com DNS
in a private container. The release ZIP is uploaded before publish script adds
release_channel/source_commit_sha; prefer all five files from the exact published
validated-sunday commit. Never invent those fields. Register the exact validated
HTML as a transferable connector file for Gmail body_file.

## Active research scope — effective Issue 007 (6 December 2026)

This policy supersedes earlier instructions to allocate full editorial research to all 49 registry identities. Keep all 49 IDs for historical event provenance and the lightweight public probe/checklist contract; never delete existing source scans, accepted checkpoints or events. The live queue and strict source audit compute the active target by issue window: 46 outside October–November and 47 in season. The 18 genuine full-window review minimum, 20% blocked rule, event-pool, freshness, image and delivery gates are unchanged. No policy deferral counts as a review. All 42 core sources receive recurring full-window work; MDT, Konsthall C, Richter Holtermann and OPI Lab remain four fallback sources. For fallback sources try actual official alternatives; after a valid blocked_after_retry record (two documented attempts plus alternate search), defer further work for that issue and retry in the next edition. Stockholm Film Festival is active only when the issue overlaps October or November; special off-season events can still enter through other active organizers. Eken Marknad and Stockholm Events cross-index are retired from recurring editorial work; use Fållan/Slakthusguiden and Luma/Meetup respectively. Use only actionable pending_sources/research_waves and report policy_deferred_sources; do not reselect a deferred source from historical records or the raw probe. Preserve prior issue audit behavior for Issues 006 and earlier.

## Delivery completion and explicitly authorized owner revisions

After a real send and matching provider read-back, finish the delivery checkpoint
before reporting success. For owner tests use exact owner Inbox/MIME and
recipient proof; for production use actual Sent MIME, successful private
production authorization and exact authorized BCC reconciliation. Execute
`delivery_history.py` with the exact validated issue/manifest, current public
history files and real private receipt via stdin. The helper emits only
allowlisted public history JSON; no mail IDs, recipient lists, MIME or private
authorization data. Fetch current blobs and merge/write only changed
`issues/owner-rehearsal-history.json`, `issues/featured-history.json` and
`issues/production-delivery-history.json` as applicable. Read back the committed
history. If a history write races or fails, reload current records and recover
from the actual receipt; never resend to repair bookkeeping. Recording a
receipt is idempotent and is not permission to send. A production history
conflict requires investigation; no second production delivery is authorized.

An owner may explicitly request another test of the same issue. Keep the
canonical issue/window and distinct validated source SHA/HTML digest; label
the subject [TEST] and revision N. The private duplicate snapshot must include
all matching Sent messages across both mailboxes and a verified prior owner
receipt for every one. Pass revision_authorization to owner_delivery_handoff:
explicit_owner_approval=true only from the actual request, issue_number,
window_start/window_end, source_commit_sha, html_sha256, revision_number
(matching prior count + 1), and the exact subject (also private.subject).
Each duplicate_check.prior_verified_receipts entry contains issue_number,
source_commit_sha, html_sha256 and the real Inbox receipt fields including
message_id, to/cc/bcc, received, inbox_label_verified, received_html_sha256 and
subject. No private data in GitHub or CI. Require actual SEND_OWNER_ONCE and
authorized=true from the updated runtime. Same digest, uncertain prior delivery,
missing receipt or missing explicit approval blocks sending. Keep all normal
freshness and artifact checks. Same-window owner-only Top Picks can remain
in an explicitly requested revision, but cross-edition repetition and all
production repeat checks remain enforced. The revision path never authorizes
subscriber delivery. If already verified, only recover missing history.

Issue 007's two owner-only deliveries (original and revision 2) are verified;
both are recorded. No new test or subscriber send is authorized by this entry.

