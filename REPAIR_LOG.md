# Stockholm Guide — operational repair book

**Opened:** 2026-12-04. **Owner objective:** dependable unattended research and Sunday release, not passing unit tests or manually rescued issues. Append observations and repair outcomes here; keep AUTOMATION_RUNBOOK.md and SUNDAY_RELEASE.md as the operational contracts. This book is an audit/decision ledger, not authorization to send or change a schedule.

## Rules for repairs

1. Record the observed failure, hypothesis, smallest discriminating experiment, scope, exact commit/run, expected result and observed result before calling it fixed. Keep failed attempts and superseded hypotheses. Do not equate green CI, HTTP reachability, a saved partial, a scheduled task's “Completed” label, or manual recovery with unattended success.
2. Change one causal variable at a time where feasible. Freeze the current research implementation during the runtime experiment unless a genuine safety/data integrity fault requires correction. Do not build another queue/scraper/validator to explain short invocations without evidence that it is causal.
3. Preserve 49-source target, 18 genuine full-window minimum, original evidence timestamps, complete event pool, 72h source/24h final event checks, editorial/image and existing private delivery authorization. No publishing/email experiments on the subscriber path. Do not invent inventory or count incomplete sources.
4. Save exact independent evidence (GitHub commits, canonical receipts, audits, task run IDs/times). Separate observation from hypothesis; never invent runtime limits or usage. Record planned versus observed durations, modes (interactive, run-now, truly scheduled), page sets, tool failures, actual new full reviews, partials and writes. Record usage only when an actual account/usage report is available.
5. The exit criterion is an unattended edition that researches the full live registry or documents honest outstanding obstacles, meets the minimum and passes the existing release gates without rescue. For the worker-runtime repair, require repeated scheduled runs with actual durable checkpoints and genuine source closure, not just a single probe. Retain the delivery watchdog.

## Reconstructed repair history (operational fixes, grouped)

This is the initial reconstruction from the repository commit history, runbook, and previous conversations. It is not a claim that every historical commit or run was independently re-audited. Full commit history remains the lower-level record.

| Date / ID | Observed problem | Repair and representative evidence | Outcome / scope |
|---|---|---|---|
| Nov 10–16 / R01 | Release HTML, images, delivery freshness and handoff could diverge. | Bind validated artifact and HTML digest; isolated branch, real Top 3 photo checks, browser QA, private staging/authorization. Commits `85076d7b4ef5`, `3cbf354eb81b`, `08d561bbec95`. | Delivery/visual safeguards implemented; not proof of scheduled research. |
| Nov 22 / R02 | Sources missed, repeated Top Picks, weak source coverage and calendar integration. | Expand to 49-source registry; full-source gate, source sweep, history gate, calendar pipeline. `6d2d1649e4f3`, `9a0a14092e2a`, `9d0ef284b679`, `483511863f1e`. | Validation/deployment tests passed in prior work; unattended research not established. |
| Nov 22–23 / R03 | Broken source URLs, false completeness from probes, workflow runtime warnings. | Fix three URLs; distinguish probes from reviews, reconcile pool, Node 24. `85a00e8f5b6e`, `d5dcf3c62bca`, `9079bf10ffa0`. | Correctness fixes; no causal evidence about short AI runtime. |
| Nov 23–24 / R04 | Calendar/UI, personal event import and subscription fidelity. | Subscribe + per-event imports; stable exact feed, verified end intervals, clearer UI. `8e9b7d31359d`, `fac92a8a4322`, `5299dd40bfd0`. | Separate downstream functionality; not AI runtime repair. |
| Nov 29 / R05 | Missed Sunday delivery; source handoff not progressing; initial scans not genuine reviews. | Persistent queue and independent failure-email monitor, stricter full-window evidence and uncapped pool, completion-triggered validation. `352e1eb963ee`, `cf3a1c6c44fd`, `033414e49561`. | Prior reports: scheduled runs 6–24s and no completed reviews despite 21 passing tests. Queue works; unattended worker still unproven. |
| Nov 30 / R06 | Full coverage impractical for immediate publication. | Explicit user-approved minimum 18 genuine full-window reviews, retain 49 target. `38c1cd4fa1d2`. | Policy change, not research throughput repair. Never lower further without user. |
| Dec 1 / R07 | Owner-only test/release handoff and private runtime failures. | Portable private runtime, owner-only boundary, exact one-time owner rehearsal, validated late Issue 006 release. `e1845caa2a47`, `866e8d8531f1`, `dc9acdefa9b5`, `a5cf48f5be1e`. | Actual owner transport and one-time manually triggered subscriber delivery verified in runbook. Do not repeat. Unattended end-to-end remains unproven. |
| Dec 2 / R08 | Live calendar/feed not reliably refreshed. | Restore Pages deployment and verify exact feed, `579e1a4073e3`. | Independent downstream repair; not research runtime. |
| Dec 3 / R09 | Wrong-window/reset risks and recurrent scheduling ambiguity. | Deterministic lifecycle, immutable archives, exact queue generation (#27), `f5a6e6f7863f`. | Existing Python/GitHub tests passed; not evidence of scheduled AI throughput. |
| Dec 4 / R10 | Worker repeatedly stops at first obstacle or wave. | Resumable fallback (#28), continuous waves (#29), compact bulk workpacks/Chromium (#30). `b7728be66aca`, `352e08bcbe6c`, `e70aa5c80ffc`; shell corrections `9f147285c032c`, `873d4cb53a53`. | Manual research did substantial work; scheduled execution still stopped without durable evidence. Treat as infrastructure improvements, not solved runtime. |
| Dec 4 / R11 | Research finds evidence but fails to commit; byte-level watchdog misses lack of full review closures. | Small append-only checkpoint inbox, deterministic merge, independent closure-stall watchdog. `06c2d46263a1`; manual Fotografiska checkpoint `e4106f7dc28c`; real Accelerator inbox `b1d3e6dc2715`. | Interactive writes and ingestion demonstrated. Three real Accelerator events merged; no proof of unattended writer. |
| Dec 4 / R12 | Scheduled invocations ~16–42s despite large workpack. | Compact dispatch and independent merged-draft audit, `4fe5b8de8b50`, compatibility correction `04b437c38fce`. | 52 regression tests reported passing; live dispatch exists. This reduces context/orchestration work, does not increase scheduler budget. Not yet tested by next unattended run. |
| Dec 4 / R13 | Repeatedly repairing surrounding infrastructure instead of the scheduled AI execution. | Freeze infrastructure, establish controlled runtime/usage comparison (E01 below), log result before choosing next change. | INVESTIGATING; do not mark resolved. |

## Current incident: scheduled worker completes prematurely

Recovered prior conversation observations, not a reconstruction of hidden token accounting:

- 29 Nov: scheduled invocations reportedly 6–24 seconds, zero completed reviews even with 21 unit tests passing.
- 4 Dec, earlier comparison: interactive run ~11 minutes, 34 distinct sources investigated, 8 completed reviews, 35 commits; scheduled run ~18 seconds, 0 sources/0 full reviews/0 commits. Prior assistant reported task configuration request 404, no accessible token trace.
- 4 Dec: another scheduled run ~42s produced research findings but no commit (historical report).
- Directly re-read task metadata 4 Dec: scheduled run `a0bea48d-8b50-8322-9ede-3e011ccffd33` scheduled for 20:00 UTC, started 19:55:02.897231Z and completed 19:55:18.738992Z (15.842s). Recorded state completed; result explicitly reports no write attempted. No rejected GitHub write or timeout was recorded.
- Current canonical Issue 007, 6–19 Dec: 12/49 strict planning-reviewed, 37 outstanding, 18 minimum not met. The live dispatch explicitly reports pool audit incomplete due to events of incomplete sources. No publication authorization.
- Last observed saved task had no exposed model or reasoning-effort value. Task update interface exposes no runtime or token budget control. No actual user usage/credit report or backend trace available. Cannot infer zero tokens from absence of a visible bill.

## Budget hypothesis (H1) — leading hypothesis, not a confirmed cause

External GitHub/Python processing offloads computation, not necessarily the scheduled model's reasoning/context/tool-call allowance. A long prompt, tool payloads and multiple decisions may consume the scheduled model's available work budget even when GitHub work itself is cheap. Account allowance exhaustion and a smaller per-invocation budget are different hypotheses. Other possibilities: different model selection, normal early stopping behavior, tool/context availability or scheduling-mode differences. No explicit usage-limit/timeout error in the recorded run.

Official docs checked 2026-12-04:
- https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt — task model availability and usage depend on task/plan/settings; completed scheduled tasks can use plan allowance/credits even without an update.
- https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-usage-limits — token-based allowance transition and Settings > Usage; availability may vary.
- https://help.openai.com/en/articles/20001478-reviewing-work-and-codex-usage-and-using-personal-analytics-in-chatgpt-desktop — where available, model/effort/usage detail; background records may be incomplete.
None documents a fixed per-scheduled-run token or wall-clock cap. Do not purchase credits, upgrade plans, provision API credentials or alter unrelated tasks based on this evidence alone.

## E01 — controlled two-page research and checkpoint comparison

**Goal:** test whether the truly scheduled worker can carry out the same minimal read/read/write workload as interactive execution, with genuine event evidence and no publication. Use the existing Editorial Review task's next natural occurrence on Dec 5 (nominal 09:00 Stockholm, flexible timing). No schedule or enabled-state changes; no separate task slot needed (five existing active tasks). Compare an actual scheduled run, not “Run now” masquerading as scheduled.

**Pinned work:** Issue 007, source fotografiska. After active-window/current-draft checks, open these two public pages in one grouped read:
1. https://stockholm.fotografiska.com/en/events/live-podcast-with-till-sangs
2. https://tickets-stockholm.fotografiska.com/events/?lang=en

Extract actual date/time, venue, price and booking-status evidence; distinguish a buy link from live inventory. Save a small genuine partial checkpoint (existing inbox schema, no source_scan) at:
`research/checkpoints/007-2026-12-06-to-2026-12-19/fotografiska/runtime-probe-20261205.json`.
Record the exact tool result/commit and readback. The scheduled run writes on main only if same active draft and no duplicate event or packet. Interactive baseline uses isolated diagnostics branch at identical path to avoid making scheduled work redundant. Do not copy baseline as a substitute for opening pages. If the event/page changes, record actual result rather than force a pass.

**Interactive baseline (completed 4 Dec):** both original pages actually opened; detail: 6 Dec, 14–15, Annie ground floor, 250 SEK regular, 195 student/youth, 165 member; ticket index agrees on 250 SEK and has a buy link but also buy links on sold-out entries. GitHub create_file and independent readback succeeded. Branch `diagnostics/scheduled-runtime-20261205`, commit `af6a9ef866d8e9e8be011cd2cc954d55dcd4e4b1`. Baseline duration was not instrumented separately from this investigation; do not invent it. No main research mutation for baseline.

**Scheduled result:** PENDING. Verify task's actual run ID/timestamps and recorded state, exact packet existence/commit on main, new canonical checkpoint receipt, and actual full review delta. If no packet, distinguish read not performed, attempted read failed, or write not attempted/rejected, using returned evidence only. If available, compare Settings > Usage / desktop activity and model/effort; lack of visibility stays unknown. If packet passes, this is proof of bounded scheduled tool execution, NOT full source or edition completion. Continue real research afterward, do not stop at the experiment.

## Decision strategy

| Stage | Question | Decision |
|---|---|---|
| E01 | Can the actual scheduler perform a minimal genuine page-set + write? | If yes, measure closure throughput with current dispatch; if no, isolate whether reads, writes or normal termination fail. |
| E02 (conditional) | Can scheduled execution complete one full source rather than just a partial? | Same source, same evidence/acceptance rules in interactive and scheduled modes; record completion counts and elapsed time. Do not add a new infrastructure feature first. |
| E03 (conditional) | Are the differences due to account allowance, task/model config, per-invocation budget, or early-stop policy? | Inspect actual usage/reset/model settings where available. Run a small controlled variant only when it distinguishes competing hypotheses. If no settings/trace, document the limit of observability. |
| E04 (conditional) | Is scheduled ChatGPT a suitable critical execution engine? | If repeated genuine scheduled runs cannot meet the measured throughput despite compact inputs, move research to a controlled job runner with explicit model/API budget, retries, logs and time controls. Pilot one source with user-approved credentials and a cost cap before migration; no paid services provisioned now. |
| Acceptance | Does an unattended edition actually succeed? | Require consecutive independently verified real scheduled checkpoints, source closures at a pace sufficient for the edition, actual pool and release audits; then unattended full edition/release. Never count fixture tests or manual send as proof. |

For every future repair append: date, incident/hypothesis ID, reason for change, exact change/commit, predeclared acceptance criterion, actual observed result, costs/usage if known, next decision. Keep unrelated production changes separate.

## 2026-12-05 01:17 Stockholm — follow-up on failed CI notifications (R14 observation)

Investigated actual GitHub failures, not just status badges. No research/production/schedule code change warranted from these findings.

- Run 47427934854, main 4fe5b8de8b50d4bc6a932052fb456ab104d51963: 52 tests, one failure in test_workpack_generation_is_executable_not_a_comment. The new dispatch file was inserted into an exact git-add line expected by the regression test. Corrected by 04b437c38fce4b07288f6586416484104a2080c4: preserve original executable git-add line and stage dispatch separately. Independently verified run 47428006892, regression job 145373493041: 52 tests, OK; prepare job success. Current workflow retains both staging lines. This is a fixed compatibility regression, not evidence that the worker runtime improved.
- Development-branch run 47342642260 (ea1044ccb54cc2280e5e14e57f505009069ed15e): test_research_workpack import/load error; run 47374678849 (a923236c8a4e42f1ba238b6a318d40c8f96010d8): test_stall_and_reset assertion True is not false. Both superseded by successful main regression suite. Earlier 47197997789 (b61da2b5687ada60a37bafa03de264882ca07cef): zero jobs returned; exact cause not established, do not infer YAML error. All are historical development notifications, not a new failing main test.
- Actual scheduled lifecycle run 47411252602 on 915b7bd0e927d8198c9ee2c170c646f23bd4c0a6: regression success, prepare failed at 19:43:46 UTC with explicit error: Editorial draft unchanged for three hours; publication minimum not met. Inspect canonical queue and worker. This is the intended operational watchdog signal, not a unit-test regression. Do not disable or weaken it. Source sweep run 47358611170 succeeded but is discovery only.
- Latest repair-book commit 59fc78826dd4120ace88a70f62e4cfd08faec15c: Pages preview run 47429253597 succeeded. Checked recent main commits and targeted GitHub failure notifications; no newer failing run located. Scope: accessible recent commits and matching notifications, not exhaustive account-wide run history.
- E01 remains pending; actual task configuration re-read: enabled, controlled probe present, next natural occurrence 2026-12-05 09:00 Europe/Stockholm. Last recorded run remains a0bea48d-8b50-8322-9ede-3e011ccffd33 (15.842 seconds, no write). No new evidence of the scheduled AI budget or throughput. Preserve experiment and freeze unrelated fixes.
