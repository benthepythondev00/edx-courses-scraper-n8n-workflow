# Launch week: edX Course Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-18

## Day 1

- After the ship slot and merged PR, squash-merge, then promote Actor build 1.0.8 from beta to latest and confirm the live listing returns course rows with the new README links block and review status line.
- Run `python3 _marketing/ecosystem/edx-courses-scraper-n8n/publish.py --publish` to create `benthepythondev00/edx-courses-scraper-n8n-workflow`, push the verified bundle, set topics and create the `v1.0.0` release for the GitHub Action.
- Read back the repository page, release page and raw README, workflow JSON, `action.yml`, runner, examples, listing research and `llms.txt`, then record the asset in `ecosystem_dist` and the route in `organic.record_route`.

## Day 2-3

- Read GitHub repository traffic (views, clones), stars, forks and release downloads for `edx-courses-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community, r/edX or e-learning data thread where someone asks about monitoring edX courses or exporting the edX catalogue, disclosing authorship and linking the repository. No unsolicited posts and no n8n template submission, since n8n template submissions are skipped per Ben 2026-10-06.
- Watch Apify Actor runs for `edx-courses-scraper` and refresh the real-run example and README run date after later successful runs.

## Day 4-7

- Compare the Apify Actor run count for `edx-courses-scraper` with the day 1 baseline (149 total runs, 2 total users, 1 monthly user, 0 reviews, 29 public runs in 30 days with 26 succeeded in the month before the fix) to check for referral runs.
- Refresh `data/actor.json` if Apify pricing or metadata drifts.
- Answer any GitHub issue with setup problems and fix the workflow JSON, runner or parser if a real import or extraction error is reported.

## Measure

- GitHub repository views: at least 50 by day 7
- GitHub clones and release downloads: at least 10 by day 7
- New Apify runs for `edx-courses-scraper`: at least 3 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
