---
name: stockholm-guide-worker
description: Execute one or more genuine, resumable editorial jobs during the live Stockholm Guide preparation window; persist evidence before further exploration. No email or publication authorization.
---

# Stockholm Guide scheduled worker

Use actual connected GitHub and web tools. Never invent retrievals, timestamps, source completion, counts, tool errors, commits or CI results. This repository-specific skill is a concise execution aid; the live Python gates, AUTOMATION_RUNBOOK.md and SUNDAY_RELEASE.md are authoritative.

## 1. Scope first

Fetch research/editorial-scope.json from main. Read actual current time (Europe/Stockholm) and compare with preparation_opens_at and active_until. Weekly publication, fourteen-day coverage. Outside the active window report NO_WORK with exact scope blob, not a guessed next issue. If expired, say the scope is expired. Within the window, group reads of issues/next-draft.json, issues/current.json and research/editorial-dispatch.json. Compare the actual Git blob to dispatch.draft_blob_sha, issue_number and dates. If they differ, read research/editorial-work-queue.json and matching lifecycle run; use the actual draft and unconsumed saved checkpoints, not stale jobs or a new editorial cycle. If initialization is still pending, report the actual run or error. Do not initialize a new edition manually or change current.json.

## 2. Research: first durable evidence

When source coverage is incomplete, start from dispatch.jobs, favoring a completion-lane job when possible and rotating distinct jobs. For job_type=repair_saved_closure, fetch repair_packet.path and verify its original receipt/hash, then correct the exact closure gap using genuine existing evidence with original observation timestamps; do not open a listing again solely to repair metadata. If evidence is insufficient or stale, retrieve the needed pages instead. For research jobs, open first_page_url and official alternatives using actual web retrieval. Reuse earlier same-window evidence; resolve outstanding URLs rather than reopen already examined listings. Do not use a search snippet or probe alone as source closure. Use specific organizer-page facts. Save a genuine small checkpoint immediately after the first page set, then continue if feasible. When a straightforward official listing and its relevant details can genuinely be exhausted in the same page set, include the full source_scan immediately instead of unnecessarily splitting closure across two runs. For complex sources, save partial evidence and continue other distinct jobs. One checkpoint is the first milestone, not the limit. Workpacks under research/workpacks/manifest.json and matching wave files are optional discovery hints (never verified evidence); use them only when exact issue/window and draft match, particularly for sources with large candidate lists.

Create a unique JSON file with GitHub create_file on main inside the selected job.packet_directory:
- issue_number, window_start, window_end: exact active scope.
- source_id: exact job source.
- checked_at: actual timezone-aware time of page read.
- listing_pages: public HTTPS listings actually examined.
- finding: specific factual finding of at least 20 characters.
- leads: list of objects with original HTTPS url, specific finding of at least 12 characters, optional actual checked_at when different.
- unresolved_relevant_leads: actual still-unresolved original URLs.
- resolved_urls: only URLs with matching specific detail evidence in leads, not also unresolved.
- last_obstacle: concrete obstacle, if any.

Optional events: complete organizer-verified eligible event objects with source_id, exact url, title, dates, venue, price, description, booking and final_review (organizer_source_url matching original url, actual checked_at, event_status=scheduled, truthful booking_status). Only use exact event_start when confirmed. An event must have its own detail lead. No filler, no guessed facts.

Optional source_scan: submit only after genuine full-window closure, all configured listing pages examined, pagination/window exhaustion justified and no unresolved relevant leads. Follow strict source_coverage.py and the checkpoint section in AUTOMATION_RUNBOOK.md: source_scan includes source_id, status (reviewed_leads or reviewed_no_fit), actual checked_at, checked_urls (all configured listing pages plus detail URLs), candidate_urls, source-specific finding, reviewer, review_method and window_review with exact dates, listing_pages, justified pagination_status, unresolved_relevant_leads=[] and specific completion_evidence. No probe-only closure. **Before writing a full source_scan, check exact machine values:** review_method is one of `public_original_pages`, `public_browser`, `public_organizer_calendar` (never prose); window_review.pagination_status is `window_exhausted` or `not_applicable` (never "exhausted"). Use the value only when the corresponding method or pagination outcome is true. Put the prose explanation in finding or completion_evidence. Include all actually examined listing/detail URLs in checked_urls, nonempty real candidate_urls for reviewed_leads, and exact scope. Keep every relevant unresolved original URL explicit; never relabel partial work to pass. When the official calendar also links to ongoing exhibitions or distinct event categories, review those within scope before closure. Use specific organizer-page evidence for eligible event objects and reconcile every candidate; a source_scan alone is not a verified event pool. If a source already has a canonical scan, do not submit a second source_scan in a new packet; actual factual/freshness correction uses a targeted canonical update with a fresh blob and preserves unrelated evidence. A partial checkpoint never counts toward minimum 18. Target every active source; skip policy-deferred entries.

Read back the committed packet at its returned commit. A saved packet is durable evidence, not an accepted canonical receipt; check matching lifecycle/queue output later. Do not resubmit identical packets. If a page is inaccessible or contradictory, try genuine official alternatives; save the specific obstacle and move to another distinct job. If every attempt fails, report exact actual errors, not invented page evidence. The inbox normalizes a finite allowlist of known equivalent enum spellings while keeping the raw file and SHA-256 unchanged. A closure-only failure retains valid partial evidence; inspect the queue's last_obstacle and checkpoint receipt closure_error, repair only the named missing field/evidence, and submit a new immutable correction. No need to reread already valid pages unless freshness requires it. A deferred closure is not a completed review. A rejected packet remains invalid; submit a corrected new packet, never edit an accepted packet.

## 3. Rank, curate, finalize

Once minimum coverage is genuinely met, rank missing or changed exact eligible URLs in editorial_ranking.rows; continue outstanding core source closures in parallel. Six integers 0–5 in order unusual, culture, timeliness, discovery, access, seasonal. Newsletter selections need reasons; excluded calendar-only entries need documented reason. Preserve existing judgments and exact-once event-pool accounting. Use live ranking and continuation reports; fix only named gaps, facts or images. Keep event/source freshness requirements and authentic photo identity evidence. Direct canonical updates use latest blob, preserve unrelated fields, read back commit. Mark editorially_complete only after actual evidence.

## 4. Validate and stop at private boundary

Check matching CI source commit and draft blob, job conclusions and artifact, never just a green run. Production-mode candidate uses fully-validated-production-candidate, not smoke; pin candidate artifact commit, source SHA and HTML digest. Follow the live runbook's private handoff instructions for separately authorized exact owner staging; no owner email without that authorization, no subscriber email in this worker, no current.json edits, no schedule or recipient changes. Never rebuild a validated artifact or resend Issue 007. No paid services.

## 5. Report

Active execution: return stage, before/after verified coverage and ranking counts if actually available, real checkpoint/commit/read-back or precise blocker/tool error, and next actionable job. Distinguish packet committed, canonical receipt accepted, full source closed, validation passed and delivery verified. No claim of progress from a completed scheduler status. If short runtime permits only one genuine packet, that is preferable to a long plan with no durable work.
