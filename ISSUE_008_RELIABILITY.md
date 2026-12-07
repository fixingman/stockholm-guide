# Issue 008 reliability register

Opened 2026-12-07. Target release under the existing weekly Sunday cadence: 2026-12-13 (window 13–26 Dec; preparation opens 10 Dec 09:00 Stockholm). Earlier 20 Dec estimate was incorrect; cadence not changed. No paid services. No additional Issue 007 delivery.

Baseline: 218 failed workflow runs, 269 cancellations, 4 startup failures in available history; 120 preparation failures, 196 Pages cancellations. Last 25 scheduled task runs: 24 completed, 1 failed, roughly 4–42 seconds; completion does not prove progress.

| ID | Evidence / root cause | Change | Acceptance / status |
|---|---|---|---|
| R01 | Issue 007 manually sent, verified Gmail Sent and seven matching prior BCC recipients; featured history lacked production entry | Public manual receipt + actual production Top Picks history, distinct from CI-sealed delivery | Read-back verified at 7ba29a0a; no fabricated sealed digest |
| R02 | 196 Pages cancellations; broad negative path filters | Positive path allowlist and matching workflow contract test | Commit proposed; CI/deployment proof pending |
| R03 | Repeated lifecycle exit 2 for progress stall and checkpoint rejection | Keep invalid evidence red; report progress stalls as BLOCKED warning and retain queue | Commit proposed; CI proof pending |
| R04 | Production CI 47900086700 rejected same-window owner Top Picks; correction run 47900674325 startup_failure, no jobs | Approved late promotion already committed d1fb4747; validate corrected path using no-send fixture; no redesign | Open; exact sealed production path not proven |
| R05 | Pages startup failures 47900792297, 47900994560 exposed no jobs | Identify runner/startup cause and verify actual deployed 007 calendar | Open; calendar_source already prefers same-window production (150 extras) over owner snapshot (160 extras) |
| R06 | Source test 46 vs 44, unavailable section fixture, missing test_calendar_source | Current files already corrected; preserve regression coverage | Existing fixes need full regression proof |
| R07 | 21 workflows, overlapping legacy diagnostics | isolate historical suites and consolidate deterministic regression | Open |
| R08 | Scheduled task stale dispatch, unproven tool calls/progress, short runs | bounded resumable tasks, machine-readable progress, actual commit evidence, concise prompt | Open; scheduled execution needs proof |
| R09 | Owner approval caused second validation and rebuild | seal production candidate before owner test; approval bound to same bytes; retain private recipient/duplicate checks and freshness | Open; full no-send rehearsal including interruption |
| R10 | Release history and calendar handoff | verified public delivery record; atomic canonical publication and post-send history | Open; no resend; verify public calendar |
| R11 | Watchdog intentional failures mixed with real bugs | deduplicate actionable alerts, preserve owner failure notification | Open |

Do not mark verified merely from a commit or a completed GPT response. Record CI run IDs, actual tool receipts and acceptance evidence. Preserve cadence, private recipients and no-send rehearsal constraints. All acceptance tests must pass before declaring Issue 008 ready.

## 2026-12-07 — production candidate and historical CI isolation

Committed design: production-mode next-draft stays production through existing draft preflight, strict ranking/coverage/pool checks, live image checks and browser QA. Separate fully-validated-production-candidate artifact and validated-sunday-candidate branch; owner-only smoke stays separate. Exact private staging authorization, owner-only recipient isolation, fresh duplicate search and digest checks are required; no subscriber send is authorized by CI or by the owner handoff. Historical Issue 005 full-source and one-time December 1 rehearsal workflows become manual-only. No current issue mutation. Tests added for both channels and mismatched approval; CI proof pending. Remaining: private production staging receipt -> actual separately authorized subscriber delivery -> exact sealed public publication without rebuilding; test and document before unattended enablement.

## Candidate publication and cadence correction

Existing weekly Sunday lifecycle, not alternating Sundays; Issue 008 preparation opens Dec 10 at 09:00 Stockholm, release Dec 13, subject to readiness and separately authorized delivery. Candidate-first path now seals production before owner staging; public current after verified Sent receipt must match exact sealed issue and delivery record. Added verify_published_candidate.py and tests, removed duplicate offline regression invocation from production job, reduced historical E2E triggers, included recipient_guard in sealed runtime. Current issue and existing schedules unchanged. CI/local full test execution not yet proven. Startup diagnostics inaccessible via connector; local git clone failed DNS. Prior repair commit 7ba29a0a: Node 24 run 47904007983 passed; other jobs pending at review. No email sent. 

## Immutable candidate and active-window repair

Production receipt and publication now bind the exact candidate artifact commit as well as source and HTML digest; a moving candidate branch cannot cause a rebuild or substitute another edition. Draft validation reports OUTSIDE_WINDOW, ALREADY_PUBLISHED or AWAIT_MATCHING_DRAFT rather than re-running photos on old drafts. Added focused regression tests. First repair 7ba29a0a: 5/5 CI success (Pages 47904008226, lifecycle 47904007936, source sweep 47904008010, historical E2E 47904008270, Node 24 47904007983). Candidate repair f8daa9f7: 5/5 CI success (release regression 47904617935, draft progress 47904617971, handoff runtime 47904618212, historical transport 47904617814, Node24 47904617908). Actual deployed website acceptance 47904694965 passed at c84b821a; watchdog 47904854482 passed. These are not a live Issue 008 candidate, Gmail send or full rehearsal. New immutable-candidate and scope tests await CI.

## Consolidated private handoff and synthetic recovery rehearsal

Issue 008+ production uses one deterministic no-send authorization helper in the existing release_authorization.py runtime (artifact identity, exact approval, owner staging Inbox, real duplicate search, freshness timestamps, consent/suppression, owner To and exact BCC). No extra editorial research or email side effects. An existing verified receipt returns ALREADY_VERIFIED, never SEND again. Added test_production_handoff.py, a synthetic offline rehearsal through seal, owner staging decision, production decision, lost receipt/duplicate recovery, public history and pinned publication. Fake fixture values are not real delivery evidence. CI verification pending; no actual issue data or send changed.

## Verified checkpoint — 7 December 2026

- CI run 47905923000, job 146930293421: actual log shows 153 tests run, OK, including test_production_handoff, test_release_stage, test_verify_published_candidate, test_delivery_history and workflow contracts. Strict live issue release job was intentionally skipped (no new current issue).
- Pinned candidate and active-window repair: 9812b268; consolidated handoff and synthetic rehearsal: 60a56d9f. Earlier implementation: f8daa9f7 and c84b821a. The synthetic rehearsal covers exact seal, owner-only stage, authorized production decision, duplicate/lost receipt block, verified receipt recovery, and immutable publication. It does not claim an actual Issue 008 newsletter or Gmail delivery.
- GitHub repair-run snapshot: 31 successful, 0 failed, 0 in progress, 0 queued (latest 50 main runs, filtered to the five repair commits). Pages deploy 47904008226 and live acceptance 47904694965 passed. Earlier startup-failure diagnostics remain inaccessible; later jobs started normally.
- Existing editorial automation prompt updated and read back; 2645 characters, cadence unchanged, enabled. It now distinguishes production candidate from smoke, pins the exact artifact and requires verifiable progress. Actual scheduled active-window execution still needs evidence. No competing task, no new owner/subscriber mail, no change to production authorization, current issue or recipient list.
- Remaining acceptance: actual Issue 008 active-window scheduled progress (Dec 10 onward), real organizer/image QA and sealed candidate, private owner staging/authorized delivery and verified public history/calendar. Production authorization remains separate. Do not mark the entire unattended cycle proven from synthetic CI.

## Scheduled worker scope regression — 7 December

The 21:00 scheduled result reported next publication Dec 20 and a work-queue 404. Direct connector read confirmed research/editorial-work-queue.json exists (blob 7594ea81); lifecycle window() targets Dec 13, not Dec 20. The reported 404 may be a wrong path or transient error; actual scheduled tool trace unavailable. Added deterministic scope projection published even for idle lifecycle runs (no draft mutation), fixed exact paths, no timestamp churn, and regression tests for the actual December 7/13/26 example. Existing cadence retained. New CI and scheduled read-back pending. No new mail or source evidence.

## Completion throughput and repeated checkpoint failures

Compact dispatch previously sorted untouched sources ahead of completion-lane partials, so short runs could visit dozens of sources before closing one. Balanced completion/discovery slots prioritize core work, rotate the first lane after receipts and keep distinct source jobs. Ranking counts are included in compact dispatch. Rejected checkpoint bytes retain actual SHA-256 and errors. A new or modified rejected packet fails CI; an unchanged already-reported rejection remains visible, never counts as accepted evidence and does not create an identical red run every time. Added regression tests. Scope repair bf064097 passed lifecycle 47906603611 and Node24 47906603769. New throughput/rejection changes await CI; no real source review or email.

## Worker skill and next actual execution

Added repository-local skills/stockholm-guide-worker/SKILL.md, a concise scope/research/checkpoint/ranking/validation execution aid based on existing gates. It is explicitly fetched by the scheduled worker, not a claim of installing a platform skill. The full runbook and release policy stay authoritative. Completion-throughput/rejection regression passed in lifecycle run 47907045246 (regression job 146934232735, prepare job 146934309532); Node24 47907045304 passed. No source evidence created outside active window; scheduled throughput still requires genuine active-window proof.

## 7 December — orchestration and watchdog reliability

Verified live editorial scope 008 (13–26 Dec; opens 10 Dec 09:00). The latest saved scheduled result still used the old prompt (Dec 20/claimed 404); next scheduled execution must read the real scope. Aligned the existing worker schedule at :45 after lifecycle :17 (seven runs/day retained, first 09:45 Stockholm; no publication cadence or 72h window change), read-back confirmed. Replaced stale Issue 006 details in Sunday failure-email task with live exact-window/Gmail evidence checks; Sunday 19:00 unchanged. Watchdog now distinguishes same-window recorded manual delivery from sealed validation, supports pre-Sunday preparation and late publication timestamps, skips non-failure/superseded statuses, and deduplicates identical actionable alerts while retaining owner notification for new failures. Inbox applies unaccepted checkpoint batches in actual observation order, not arbitrary filenames. Skill explicitly encourages genuine full closure in one page set and targeted canonical freshness updates, with workpacks only as discovery hints. Added watchdog and checkpoint regressions. CI proof pending. No new email, editorial evidence or public issue mutation; subscriber authorization remains separate.
