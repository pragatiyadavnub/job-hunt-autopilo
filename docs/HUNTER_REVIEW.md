# Hunter review and coverage

Run the private workspace's approved-master discovery with:

```powershell
.\.venv\Scripts\python.exe -X utf8 -I tools\daily_hunter.py
```

The run writes `discovery/hunter/daily.json` and `health.json`. Health counts
candidate records and recent checks by source, lists portal review reasons,
and shows feed and SmartRecruiters task state. A successful process exit can
still contain blocked portals or cached records. Check the per-source details.
The run also writes `triage.json`, which orders records for review and flags
location exclusions and potential specialist or experience requirements. Its
priority labels are heuristics and every record remains available for review.

To inspect health independently:

```powershell
.\.venv\Scripts\python.exe -X utf8 -I tools\hunter_health.py
```

The scorer uses the rubric in `FIT_SCORING.md`. Read the complete employer
description and compare it with the approved master. Record component scores,
evidence, and any blockers or unconfirmed mandatory requirements in a JSON
array. See the private `discovery/hunter/review_scores_2026-12-23.json` example.
Then render the review:

```powershell
.\.venv\Scripts\python.exe -X utf8 -I tools\score_review.py discovery\hunter\review_scores_2026-12-23.json --output reports\scored_review_2026-12-23.md
```

The tool validates and totals reviewer judgments. It caps a blocked or
unconfirmed mandatory requirement at 45. It does not infer skills, verify
availability, or submit applications.

## Additional discovery with Firecrawl

Use the Codex Firecrawl `jobs_search` connector for targeted India searches
and direct URL checks. Search role titles separately and request employer-board
results where possible. Check provider errors and credits. A search result can
contain a shortened description even when marked open. Verify the complete
employer description, current status, location and requirements before scoring.
Check the tracker and prior reports for duplicates.

Save connector JSON containing a `results` array, then import it as review-only:

```powershell
.\.venv\Scripts\python.exe -X utf8 -I tools\import_firecrawl_review.py search.json --queue discovery\hunter\firecrawl_review_queue.json
```

The connector runs in Codex. The local scheduler cannot call it automatically
without a separately authorized integration. Imported rows stay in the review
queue and never become verified applications automatically. Respect site access
rules, rate limits and source restrictions.
