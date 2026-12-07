# Issue 008 reliability register

Opened 2026-12-07. Target release: 2026-12-20. No paid services. No additional Issue 007 delivery.

Baseline: 218 failed workflow runs, 269 cancellations, 4 startup failures in available history; 120 preparation failures, 196 Pages cancellations. Last 25 scheduled task runs: 24 completed, 1 failed, roughly 4–42 seconds; completion does not prove progress.

| ID | Evidence / root cause | Change | Acceptance / status |
|---|---|---|---|
| R01 | Issue 007 manually sent, verified Gmail Sent and seven matching prior BCC recipients; featured history lacked production entry | Public manual receipt + actual production Top Picks history, distinct from CI-sealed delivery | Read-back pending; no fabricated sealed digest |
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
