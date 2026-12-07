# Isolated editorial execution benchmark

Fixed inputs: immutable repository commit 799bdd1b8bf9717363fb151f8b7b710c19543166; review window December 13–26, 2026 inclusive. No newsletter work or publication. Use actual connected GitHub and web tools. Record evidence only on branch diagnostics/editorial-benchmark-20261207, under diagnostics/editorial-benchmark/. Never write main, canonical drafts, checkpoint inbox, production state, mail, calendar, recipients, or automation configuration. No paid services.

Read discovery_sources.json and skills/stockholm-guide-worker/SKILL.md at pinned ref. Independently review these four sources in order:
1. reimersholme-hotel — https://reimersholmehotel.se/evenemang/ (include configured alternate English calendar and ticket calendar).
2. fylkingen — https://www.fylkingen.se/en/events
3. fotografiska — https://stockholm.fotografiska.com/en/events
4. weld — https://www.weld.se/

Use actual public page retrieval. Check full-window listing, pagination/alternatives and individually relevant exact organizer detail pages. Preserve real URLs, observation timestamps, event titles, timing, booking and price where actually established. Never infer availability from a listing. Distinguish genuine full-window completion from partial or blocked; no invented closure or evidence. No arbitrary page cap. Save an isolated JSON receipt immediately after each genuine source review or partial/blocker, then proceed to the next distinct source. Use source_scan semantics from the pinned worker skill and source_coverage.py, but do not claim a canonical accepted checkpoint; benchmark records are never ingested. Each receipt must include source_id, exact review dates, actual checked URLs and observations, unresolved URLs, page/retrieval errors, completion status/reason, event detail evidence, and measured start/end if actually available. Read the created file back at returned commit and report blob SHA. Record useful partial work even if unable to close. Never copy another configuration's receipts as evidence.

For each configuration use a distinct prefix under diagnostics/editorial-benchmark/results/<configuration>/ and create one immutable file per source. Avoid overwriting. Record exact tool errors if unable to save. Continue after a source failure. At end report actual source closures out of four, partial/blocked count, genuine listing/detail retrievals, durable read-back receipts, elapsed time when measurable, tool errors, and model/environment only if independently exposed. Do not equate reported completion with acceptance by the real editorial pipeline.

Configurations: scheduled-default; high-reasoning; work-cloud. Only use a label if that configuration is actually selected; otherwise identify as unverified. Comparing configurations requires the same inputs and separate outputs. Do not present an untested configuration as completed. Since live pages change, record actual observation times.
