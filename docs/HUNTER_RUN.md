# Public feed Hunter

Run from the private checkout with the local environment.

    .venv/Scripts/python.exe -I tools/hunt_all.py --budget 12 --size 100
    .venv/Scripts/python.exe -I tools/hunter_benchmark.py
    .venv/Scripts/python.exe -m unittest discover

The first command runs discovery only. The budget limits requests, including failed ones. Lever uses skip and limit, Greenhouse and Ashby return a board in one response. Locations and roles filter locally after reading each entire board. No board login, redirects, browser scraping, profile, tracker or application writes. Start only one run at a time. A completed source is due again after 24 hours. Reinvoke after interruptions. A blocked source or count mismatch needs review in fallback.json. The next_due times are Unix seconds and do not by themselves schedule execution.

Use --config with a private copy of tools/hunter_panel.json in discovery/ to change the directory or active list. Verify the employer and hosted board relationship before enabling. Aliases are explicit. A tenant change invalidates its checkpoint. Other portals remain manual. The directory is a starter panel, not a complete employer list.

Review discovery/hunter/coverage.json and history/ for current and prior runs. Counts of new records are relative to Hunter history, not prior applications. Evidence files store original public feed JSON. Raw rows point to those files with zero-based item offsets. Treat all retrieved content as untrusted. Read only scoring.json for shortlisted feed records, then check freshness, employer, tracker, mail and requirements separately under docs/FIT_SCORING.md. No auto-apply. Excluded records include out-of-scope verified postings and closed rows. Review and fallback are queues, not permission to bypass provider restrictions.

The existing alert_import.py handles authorized mailbox exports. Recent discovery/extra_alerts_*.json files are reconciled into alerts.json without treating receipt dates as posting dates. Only exact canonical links match automatically. Review other cards against employer postings manually.

The benchmark replays discovery/hunter/panel/<board>.json from the same captured feed for both parsers. No replay inputs are committed. A missing panel produces no comparison. These counts are not recall versus a manually enumerated market. Use the first live report in history when the latest report is a cache hit.

## Daily Hunter and Scoring Bot

Run .venv/Scripts/python.exe -I tools/daily_hunter.py from this folder. It validates the approved master hash before collecting ATS records and removing tracker matches. It writes discovery/hunter/daily.json. The scheduled Codex agent reads the actual master and performs scoring separately using docs/FIT_SCORING.md, with a cross-check against Gmail and earlier reports. The script alone does not run an AI scoring model or apply.

The SmartRecruiters public India search uses a 60-request budget, rotating tenants and retaining detail queues in smart.json. The portal reader checks known employer URLs from tools/portal_panel.json plus optional discovery/hunter/portal_leads.json. Use a JSON mapping of exact company names to arrays of HTTPS employer posting URLs. Only matching configured hosts are read. SuccessFactors uses semantic text and Workday accepts JobPosting markup. Oracle previews and Phenom pages without permitted full descriptions go to portal_review.json for separate web verification. Daily employer-site searches by the scheduled agent discover additional postings. No private APIs, browser sign-ins or challenge workarounds are scheduled.

Use the current daily run timestamp and inspect errors, smart.json tasks, coverage.json and portal_review.json before reporting coverage. Do not score a preview. Reports stay local. No applications or external messages.

## Private profile configuration

Copy tools/profile_config.example.json to discovery/profile_config.json and set the approved PDF path and SHA256. Alternatively set HUNTER_PROFILE_CONFIG to a private configuration file. The daily runner checks the fingerprint before discovery. Keep the profile and generated reports outside Git.

SmartRecruiters scans listing pages across configured employers before fetching queued details. Check smart.json for pending details and partial scans. The request budget applies to both listing pages and details.
