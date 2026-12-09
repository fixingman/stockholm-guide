# Stockholm Guide

A weekly Stockholm cultural-events newsletter covering a rolling fourteen-day window, plus a broader public calendar. GitHub stores public editorial evidence and deterministic validation/rendering; scheduled ChatGPT performs editorial research. Private delivery and recipient authorization remain separate.

- [Live event calendar](https://fixingman.github.io/stockholm-guide/calendar.html) · [Subscribe to calendar (ICS)](https://fixingman.github.io/stockholm-guide/calendar.ics)
- [Live editorial scope](research/editorial-scope.json) · [Worker skill](skills/stockholm-guide-worker/SKILL.md) · [Reliability register](ISSUE_008_RELIABILITY.md)

## Start here

| Task | Authoritative entry point |
| --- | --- |
| Understand current edition and preparation dates | `research/editorial-scope.json`; weekly Sunday publication, rolling 14-day coverage |
| Resume editorial research | `skills/stockholm-guide-worker/SKILL.md`, `research/editorial-dispatch.json`, `research/editorial-work-queue.json` |
| Editorial rules and checkpoint contract | [AUTOMATION_RUNBOOK.md](AUTOMATION_RUNBOOK.md), [EDITORIAL_OPERATIONS.md](EDITORIAL_OPERATIONS.md), executable validators |
| Release and private delivery policy | [SUNDAY_RELEASE.md](SUNDAY_RELEASE.md), [DELIVERY_GUARD.md](DELIVERY_GUARD.md) |
| Track reliability and historical decisions | [ISSUE_008_RELIABILITY.md](ISSUE_008_RELIABILITY.md), [REPAIR_LOG.md](REPAIR_LOG.md) |
| Alternate assistant evaluation only | [CLAUDE.md](CLAUDE.md); isolated, not a production cutover |

### Repository map

- `issues/next-draft.json`: canonical editorial draft. `issues/current.json`: published edition. `issues/calendar-current.json`: explicit approved calendar snapshot; `calendar_source.py` selects the newer window, favoring published production for the same window.
- `discovery_sources.json`: complete historical source registry, including policy-deferred sources. `research/checkpoints/`: immutable per-source research evidence; `editorial_checkpoint.py` accepts valid packets, normalizes known equivalent schema values and retains valid partial work. `research/workpacks/` and dispatch/queue are generated planning aids, not editorial approval.
- `edition_lifecycle.py`, `editorial_queue.py`, `editorial_dispatch.py`: scope and continuation. `source_coverage.py`, `editorial_pool_audit.py`, `editorial_ranking.py`, `final_freshness.py`: strict evidence gates.
- `render_minimal.py`, `release_stage.py`, `release_authorization.py`, `owner_delivery_handoff.py`, `verify_published_candidate.py`: validated artifact and guarded release handoff. CI never authorizes or sends subscriber mail.
- `build_calendar.py`, `calendar_ical.py`, `calendar.js`, `calendar.css`: public calendar and iCalendar feeds. `test_*.py` and `tests/fixtures/`: regression coverage; retain fixtures.
- `.github/workflows/`: orchestration, validation and public publishing. Historical one-time rehearsal workflows are manual-only. Preserve their paths and referenced fixtures.

### Maintenance boundaries

`main` is the canonical code and public editorial state. `source-audit` holds generated discovery handoff; `validated-sunday`, `validated-sunday-smoke`, and the prospective `validated-sunday-candidate` are release artifact channels. Do not delete, merge or repurpose these branches as housekeeping. Diagnostic, design and historical branches may contain unmerged evidence or referenced commits; inspect PRs, ancestry, workflow/script references and release receipts before considering deletion. Keep immutable checkpoints, archives and public delivery records. Do not manually edit generated queue/dispatch/workpacks or remove generated preview files without checking their consumers.

Prefer documentation-only cleanup ahead of an active release window. Defer file moves, workflow consolidation, dependency upgrades, branch deletions and generated-file removal until after a successful release and targeted regression tests. No private subscriber records or mail payloads belong in the repository.

## Historical renderer and design reference

The following sections describe the original renderer and sample edition, retained for design and regression context. They are not current release instructions. Use the entry points above for active operations.

A reusable HTML email renderer based on the supplied **The Stockholm Guide: Top Picks & Discoveries** milestone image. The original reference is now included as `milestone-reference.png`; its visual composition is recorded in `layout-spec.json`.

The layout uses the black masthead and brush, a single continuous photographic hero with live text, two supporting cards, compact discovery rows with thumbnail / text / date / venue columns, separate image-free reconsideration rows, rules beside the section headings, and the skyline footer. Mobile and stylesheet-free views stack the row columns. All 3 picks, 7 discoveries, 17 reconsiderations and 6 unavailable sample entries remain; the real edition is consequently taller than the illustrative reference.

The mockup is a design reference, not event evidence: its saxophone photograph, venues, descriptions, dates and issue #142 are not copied as facts. The sample retains issue #001 and verified event information, full prices/booking qualifications and all 33 event links.

## Public calendar — maintained FullCalendar integration

The public [event calendar](https://fixingman.github.io/stockholm-guide/calendar.html) is an **additional view**, not another event database. The GitHub Pages workflow uses `calendar_source.py` to select the approved public issue or newer approved calendar snapshot and builds `calendar.html` via `build_calendar.py`. Its UI uses **FullCalendar Standard 6.1.22**, pinned by CDN (MIT license), with built-in month/list navigation. `calendar.js` is only an editorial adapter for section filters, source links and flexible-date details; do not reintroduce a custom month-grid implementation.

Only official organizer HTTPS links and publicly reviewed event information are exported. An event gets a dated calendar pin only when `event_start` is timezone-aware, or a `last_chance` closing date has an official organizer review. Long-running exhibitions without verified individual session times appear under **Ongoing & flexible dates** rather than misleading fake daily times. Sold-out/unavailable entries are excluded from the bookable calendar. All local times use **Europe/Stockholm**. Calendar content is the latest website issue, so historical newsletter readers may see newer editions; the email CTA says **View the latest event calendar**. The calendar requires no subscription account, attendee database or extra subscriber tracking.

**Product principle: The website is for discovery; the subscribed calendar is for planning.** Keep one coherent browsing experience: date and editorial filters update the same cards, Browse is the default, Calendar is an optional date overview, and subscription setup is secondary while the page-level Subscribe action stays prominent in the masthead, separate from search. Use a restrained editorial component system, concise non-repeated event metadata, and accessible control states. Observe reader behavior across editions before splitting the feed.

**Discovery vs planning:** the website retains the entire reviewed experience pool, ongoing ranges and flexible visits. The existing single subscription URL exports 15-minute transparent markers only for scheduled Top 3 and New Discoveries, one first upcoming verified session per experience (not an editorial ranking of sessions), with actual end/duration in the description when known and alternative sessions on the website. Worth Reconsidering and calendar-only entries do not generate timed subscription markers. All verified one-day transparent closing and last-open reminders are retained regardless of section. Verified exhibition closing dates persist across issues, including dates beyond the current fortnight; never export multi-day all-day blocks. The marker is not the event duration. Individual downloads remain unchanged. Review timed-session, all-day reminder and website-only timed and flexible counts in each edition's calendar build log before considering separate feeds; do not split feeds until reader experience supports it.

Test locally with `python -m unittest test_calendar test_minimal && python build_calendar.py --data issues/current.json --output calendar.html && node --check calendar.js`. The no-email E2E job additionally opens the actual calendar in Chromium, checks month/list/filter navigation and checks mobile overflow. GitHub Pages publish failure does not authorize a bad subscriber email; subscriber release retains its independent gate. The calendar is not a booking service. The current implementation also provides a public subscription feed and individual event iCalendar downloads (see the live calendar above).

## One-command build

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python build.py --data guide_data.json --output-dir build
```

Use `CHROME_PATH=/path/to/browser` to select an installed Chromium browser. The build:

1. Clears any prior success marker and records hashes of the data, template and reference.
2. Renders a local preview, absolute-HTTPS email HTML and plain text.
3. Checks desktop 1100px, mobile 390px/320px, and stylesheet-free 390px/320px views.
4. Verifies actual production image URLs over HTTP, image decoding, and the checked photo hashes.
5. Writes `build/build-report.json` with `ready_for_delivery: true` only when every step succeeds. Any missing/changed image, layout failure or missing reference leaves a nonzero exit and a false result.

The command has **no sending step** and contains no recipient list. This command is a local renderer/design test; the live scheduled release uses the current candidate-first workflow documented above. A scheduled runner must execute this build successfully and use its generated `email.html` as the HTML body, rather than reconstructing the email from a prompt. This repository alone does not establish that the weekly automation is configured correctly.

## Files

- `template.html.j2`: fixed layout; weekly discovery supplies structured JSON, not new HTML.
- `guide_data.json`: November 1–14 sample, source/credit records and checked image hashes.
- `render.py`: requires complete title/date/description/price/booking/venue/link fields; escapes all text; rejects unverified or changed cached photos.
- `preview.html` / `index.html`: matching preview and existing Pages entrypoint.
- `email.html`: same edition with absolute HTTPS branding paths.
- `preview.txt`: full plain-text content.
- `qa.py`: checks actual images and backgrounds, content, link counts, overflow, masthead boundaries, a single-cell hero, and desktop column alignment/mobile stacking. It never substitutes a working image for a failed URL.
- `preflight.py`: independent live image/content readiness report.
- `IMAGE_AUDIT.md`: per-image provenance, credit, source limitations and publication evidence where available.
- `VALIDATION.md`: comparison findings and validation boundaries.

## Images

Every visible photo slot now has identified official event/artist/organizer imagery. The clown course uses an explicitly labeled **organizer workshop archive (Caen)**; it is not represented as a photograph of the November Stockholm session. The seven other unique event images and Adam Pultz portrait are matched to their official production/event/ticket sources.

`image_verified` records official-source provenance and visual identity; it is not a claim of a separate redistribution license. The two previously verified press images are hosted as checked copies; other newly identified images remain linked to their exact official URLs. Original URLs, source pages, credits, check dates and SHA-256 checks are retained. Do not normalize, reorder or regenerate signed image query strings: the exact Fight Symphony URL works while the earlier reordered URL returned 403.

When a future event has no identified image, retain a clearly neutral fallback in the preview and let delivery preflight report the edition incomplete. Never invent event imagery or silently substitute another production's photograph. Reconsiderations remain image-free.

## Individual commands

```sh
python render.py --output preview.html
cp preview.html index.html
python render.py --output email.html --asset-base-url https://fixingman.github.io/stockholm-guide/assets
python -m unittest test_render test_preflight test_build
python qa.py --output-dir qa-output
python preflight.py --html email.html --report delivery-report.json
```

These are browser composition and live-network checks, **not a Gmail delivery certification**. No new test email has been sent. The template uses tables, inline styles, background attributes and width media queries supported in [Google's Gmail CSS reference](https://developers.google.com/workspace/gmail/design/css); client-specific sanitization, dark mode, proxies and Outlook's Word renderer can still vary.


## Delivery compatibility fix

The white brushstroke is now a literal `<img>` inside the black masthead rather than CSS-only background art. The top hero image also uses an ordinary `<img>` in a table cell beside its text, so clients that discard CSS background images can still render the photograph. This preserves the existing event title, metadata, official links and image provenance. Supporting photos and thumbnails are unchanged in size and color.

Browser previews now use a short **preview-only** error handler: if an external event image fails to load, its slot shows a neutral abstract graphic instead of a broken-photo icon. This does **not** fabricate an event image, nor does it make the broken remote URL reliable for Gmail. Actual outgoing email HTML is script-free. Verified press snapshots with documented editorial-use permission remain hosted locally; official images lacking permission to redistribute remain linked to their source servers. Do not silently copy those images into the public repository. The independent `preflight.py` remains the delivery gate: it can fail if an official remote host rejects requests, in which case investigate licensing/hosting or use a neutral fallback rather than claiming all photos are deliverable.


## Parallel minimal-layout preview

The alternative minimal editorial layout is maintained in the `experiment/minimal-editorial` branch and published separately at [the minimal experiment preview](https://fixingman.github.io/stockholm-guide/minimal-experiment/). Its unavailable/sold-out rows intentionally show only a linked title and one date/time + booking-status line; the price remains in the underlying event data but is hidden in that section. The primary newsletter and weekly automation are unchanged.
