# Automatic lifecycle recovery (no email)

The GitHub hourly lifecycle remains the primary path. The existing scheduled editorial worker and reliability audit provide an independent wake-up through a GitHub file commit; neither builds a draft or performs additional research for recovery. No new schedule, paid service or mail sender is needed.

## Detect before requesting

Read actual main scope, draft, current, queue and dispatch with their returned blob SHAs. Compare actual timezone-aware Stockholm time with scope.preparation_opens_at and scope.active_until. Do nothing outside that window or when current already matches its exact dates. An OUTSIDE_WINDOW label saved before opening is stale metadata, not permission to skip recovery during the actual active window.

Recovery is needed when the active target differs from the actual draft, or queue/dispatch dates or dispatch.draft_blob_sha do not match that draft. Do not interpret low review counts or a research stall as failed initialization. Do not reset valid same-window work.

## Wake the existing lifecycle

1. Read recent actual Actions runs, filtering workflow_id 440108711; inspect the matching run/jobs. If a main lifecycle is queued or in progress, await that run instead of creating a second request. Do not cancel it.
2. Use GitHub create_file on main for `research/lifecycle-recovery/<target_issue>-<window_start>-attempt-1.json`. Include schema_version=1, target_issue, window_start, window_end, actual requested_at, reason, and observed scope/draft/queue/dispatch blob SHAs. The file is a public wake-up receipt only, not source evidence or authorization. Include no private data. Never modify a draft or manufacture checkpoint evidence to trigger initialization.
3. This path is an explicit push trigger for editorial-lifecycle.yml. The request payload is not executed or trusted as a date override. The same tested edition_lifecycle.py derives the window from the current clock, archives the old draft byte-for-byte, and initializes or resumes; the existing serialized prepare job rebuilds from latest main and retries non-forced pushes.
4. If that path already exists, read its actual commit and matching workflow via fetch_commit_workflow_runs (event=push). Reuse it; do not overwrite or repeatedly create requests. A create conflict means another worker won; reread. At most two automatic requests per target window: attempt-2 is permitted only after attempt-1's lifecycle has finished unsuccessfully, or no lifecycle run was recorded at least 15 minutes after its commit. Inspect actual errors first. Never send another request while either run is pending. After two failed requests, report concrete failure; do not loop or silently claim recovery.

## Verify before research

Read back the request at the returned commit. Observe the actual matching lifecycle run and both regression/prepare jobs. Then refetch main and require the target issue and exact dates in draft/scope/queue/dispatch, scope/dispatch draft_blob_sha equal to the returned actual draft blob, and an INITIALIZED or RESUME queue. Record the actual lifecycle publication commit and run URL. A request commit, a green regression job alone, or a scheduler completion label is not initialization proof. If initialization succeeds, the existing worker resumes its normal jobs; the reliability audit does no editorial research. Report inability to verify or a genuine failed recovery with the exact error. Notify only for failed recovery or another actionable defect.

## Boundaries and limitations

Never change current.json, schedules, recipients, subscriber authorization or send mail. Never resend Issue 007. Preserve source evidence and all release safeguards. GitHub may delay/drop scheduled triggers; absence of a run does not establish a runner or Python failure. This fallback uses the independent existing ChatGPT scheduler but still requires working GitHub connector writes, Actions push triggers and runners. The temporary Issue 008 reliability audit ends under its unchanged schedule; the existing recurring editorial worker retains this recovery procedure for later editions.
