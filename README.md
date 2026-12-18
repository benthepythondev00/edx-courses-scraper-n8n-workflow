# edX Course Watch with n8n, Slack and Google Sheets

An importable **n8n workflow** and matching **GitHub Action** that run the [edX Courses Scraper](https://apify.com/benthepythondev/edx-courses-scraper) Apify Actor on a schedule, parse level and duration text from each course card, skip course URLs seen in the last 30 days, and send new courses to Slack plus Google Sheets rows.

It is built for e-learning market researchers, curriculum teams, edtech analysts, career advisers and course aggregators that watch the public edX catalogue. The workflow needs one Apify API token and n8n workflow static data. It needs no database, no LLM key and no separate scraping code. edX needs no login or API key because the Actor reads public edx.org search and topic pages.

On 18 December 2026 the wrapped Actor moved from a Playwright browser to plain HTTP over the server-rendered edX HTML (build 1.0.8). The old build 1.0.7 had been failing every live run since the page markup changed: it waited for a `queryId` attribute and a `data-testid="search-results"` wrapper that are no longer in the HTML. The new build accepts the current `queryID` links, reads the visible "0 results" heading or no-course message as an explicit empty result, and returns one `no_results` marker row instead of an empty dataset.

## What is in this repository

- `workflows/edx-course-watch.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, a daily schedule, an HTTP Request node for the Actor, a Code node that normalizes rows, parses level and duration, filters locally and keeps a 30-day seen-URL state, a Slack digest, a Split Out node and a Google Sheets append.
- `action.yml` and `scripts/run_edx_courses.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, write a JSON array of new normalized course rows plus a plain-text digest, and keep state in an optional JSON file.
- `examples/real-run.json`: five real rows from the live Actor run on 18 December 2026 (build 1.0.8, run `23FvdEF0uY1fHnco1`, dataset `xhk5j3SwcONgMQjLN`).
- `examples/input-real-run.json`: the input used for that run (`searchUrls: ["https://www.edx.org/search?q=python"]`, `maxResults: 5`).
- `data/actor.json`: snapshot of the public Apify Store metadata and pricing events, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the committed real run and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
2. In n8n create a new workflow, choose **Import from File** and select `workflows/edx-course-watch.json`.
3. Open **Set watch settings** and edit the watch values. The default watches `https://www.edx.org/search?q=python` with `maxResults` 10 and leaves the Slack webhook placeholder to replace.
4. Select your Header Auth credential on **Run edX Courses Scraper**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once, then activate **Daily schedule**. The first run reports every returned course as new. Later runs report only course URLs not seen in the last `stateDays` days.

If the Actor returns only the `no_results` marker, or every returned course is already in the seen state, or the local filters remove every row, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `searchUrls` | `https://www.edx.org/search?q=python` | Comma or newline separated edx.org search or `/learn/<topic>` URLs passed to the Actor as `searchUrls`. The Actor adds `tab=course` to search URLs. |
| `maxResults` | `10` | Maximum courses returned by the Actor for each input URL, 1 to 1000. |
| `keywords` | empty | Comma-separated include terms matched case-insensitively against title, provider and card description. |
| `excludeKeywords` | empty | Comma-separated exclude terms matched against title, provider and card description. |
| `providerFilter` | empty | Case-insensitive substring kept against the provider name, such as `Harvard`. |
| `levelFilter` | empty | Exact level from the card text: `Introductory`, `Intermediate`, `Advanced` or `Beginner`. |
| `onlyNew` | `true` | Skips course URLs delivered in the last `stateDays` days using n8n workflow static data. Set to false to report every matching course on each run. |
| `stateDays` | `30` | Days a seen course URL stays in the dedupe state, 1 to 3650. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The HTTP Request node sends the Actor input fields `searchUrls` and `maxResults`, passes `memory=1024` and computes `maxTotalChargeUsd` from the URL count and `maxResults`. Every other setting is applied locally in the Code node or the Python runner after the Actor returns rows.

## How card metadata parsing works

The Actor returns the card text unchanged in `description`. Both the Code node and the Python runner read the level and duration phrases edX displays on the card so you can filter without regex work of your own:

| Actor `description` text | `level` | `duration_text` |
|---|---|---|
| `Course \| CS50's Introduction to Programming with Python \| Harvard University \| 3 months to complete \| Introductory level` | `Introductory` | `3 months to complete` |
| `Course \| Python Basics for Data Science \| IBM \| 3 weeks to complete \| Intermediate level` | `Intermediate` | `3 weeks to complete` |
| `Course \| ... \| 8 weeks to complete \| Advanced level` | `Advanced` | `8 weeks to complete` |
| Card text without a level or duration phrase | empty | empty |

Parsing is limited to text present on the card. It does not fetch the course detail page, does not invent a price, certificate status, rating or language, and keeps the raw `description` alongside the parsed fields.

## How the 30-day dedupe works

The Code node keeps a map of seen course URLs in n8n workflow static data under `edxCoursesSeen`. The runner keeps the same map under `seen` in its JSON state file. Keys are canonical course URLs (tracking query parameters removed) and values are epoch milliseconds.

- On each run, entries older than `stateDays` are removed, then each filtered course not already in the map is returned as new and stamped with the current time.
- Rows are sorted by title, then provider, then URL.
- Empty responses, `no_results` marker rows and rows removed by local filters return no items and do not create a Slack or Sheets call.
- Local filters run before dedupe, so a course hidden by an earlier filter is not marked seen until it passes the filters.

The first run reports every returned course as new. Run once to seed the state, then activate the schedule.

## Output fields

Each new course becomes one row with these fields:

| Field | Example from the live run |
|---|---|
| `course_id` | `harvard-university-cs50-s-introduction-to-programming-with-python` |
| `topic` | `python` |
| `title` | `CS50's Introduction to Programming with Python` |
| `provider` | `Harvard University` |
| `company` | `Harvard University` |
| `url` | `https://www.edx.org/learn/python/harvard-university-cs50-s-introduction-to-programming-with-python` |
| `description` | `Course \| CS50's Introduction to Programming with Python \| Harvard University \| 3 months to complete \| Introductory level` |
| `level` | `Introductory` |
| `duration_text` | `3 months to complete` |
| `query` | `python` |
| `search_url` | `https://www.edx.org/search?q=python` |
| `source_url` | `https://www.edx.org/search?q=python&tab=course` |
| `index` | `1` |
| `source` | `edx-courses-scraper` |
| `kind` | `courses` |
| `scraped_at` | `2026-12-18T03:50:00+00:00` |

The Actor returns page-level card fields only. It does not return full syllabi, prices, certificate availability, language, ratings, instructor names or enrolment counts; other edX Actors listed in the comparison below return some of those. The workflow does not invent values the Actor did not return.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: edX course digest

on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  edx-courses:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/edx-courses-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          search_urls: "https://www.edx.org/search?q=python"
          max_results: "10"
          keywords: "python"
          provider_filter: ""
          level_filter: "Introductory"
          state_file: edx-courses-state.json
          output_path: edx-courses.json
      - name: Save the course state
        run: |
          git config user.name github-actions
          git config user.email github-actions@users.noreply.github.com
          git add edx-courses-state.json
          git commit -m "chore: update edX course state" || true
          git push
```

The Action writes the JSON array to `output_path`, updates `state_file` with the delivered course URLs and exposes three outputs: `count`, `digest` and `output_path`. Use the digest in a Slack or email step.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_edx_courses.py \
  --search-urls "https://www.edx.org/search?q=python" \
  --max-results 10 \
  --keywords "python" \
  --state-file edx-courses-state.json \
  --output edx-courses.json
```

Add `--level-filter Introductory`, `--provider-filter Harvard`, `--exclude-keywords "java"`, `--include-seen` to skip state dedupe, and `--dry-run` to print the Actor input, computed charge cap and filters without making a request.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing: one start event plus one per-result event for each course the Actor saves to its dataset.

As of 18 December 2026, the Apify Store page listed the Actor from `$2.00 per 1,000 results`, and the Free plan event prices were `$0.00005` per run start and `$0.0025` per saved course (about `$2.50` per 1,000 courses plus the start event). Higher Apify plans carry lower per-result event prices: Bronze `$0.00225`, Silver `$0.002125`, Gold `$0.002`. A one-URL run at `maxResults` 10 therefore costs about `$0.025` plus the start event. The `maxResults` limit applies per input URL: two URLs at 10 can save 20 rows. The workflow and runner pass `memory=1024` and a computed `maxTotalChargeUsd` (URL count times `maxResults` times `$0.0025` plus `$0.00005`) to cap each run. Check the [Actor page](https://apify.com/benthepythondev/edx-courses-scraper) for current rates before your first paid run.

Filtering and deduplication run after the Actor returns rows, so a scheduled monitor still pays for saved rows even when local filters or the seen state skip them.

## Data source and terms

The Actor reads public edx.org search and `/learn/<topic>` pages over plain HTTP with no edX login, account or API token. The Actor's input accepts edx.org search URLs and topic pages only and never enters authenticated learning pages or downloads course content.

edX's [Terms of Service](https://www.edx.org/edx-terms-service) section 11.6 states that you may not "access, search, or otherwise use any portion of the Service through the use of any engine, software, tool, agent, device, or mechanism (including spiders, robots, crawlers, and data mining tools) other than the software or search agents provided by edX", and section 6.2 restricts reproducing or distributing the Service. `https://www.edx.org/robots.txt` allows general crawling except listed paths and asks for a `Crawl-delay: 10`. This repository wraps the already-listed Apify Actor and adds no new scraping code; review edX's terms and your own use case before scheduling runs. Preserve the returned `url` and `source_url` when you publish or share rows. This repository is an independent automation package and is not affiliated with or endorsed by edX.

## Compared with other edX tools

| Option | What it offers | How this repository differs |
|---|---|---|
| [edX Online Course Data Extractor](https://apify.com/epctex/edx-scraper) | Extracts titles, images, owners and course details with filters such as language; pay per platform usage; 165 total users, 1 monthly user; 5.0 stars from 8 ratings, no written review text. | No n8n workflow or GitHub Action, no local 30-day dedupe and no Slack or Sheets delivery. Ours ships a tested workflow, Action and runner around a lighter card-level Actor at a fixed per-result price. |
| [EdX Course Scraper](https://apify.com/shahidirfan/edx-course-scraper) | Course titles, providers, syllabi, instructors, pricing and reviews; pay per platform usage; 14 total users, 3 monthly users; 5.0 stars from 1 rating ("Absolute game changer."). | Ships the Actor only; no workflow package, dedupe state or digest delivery. Ours focuses on scheduled course monitoring with deterministic filters and Slack, Sheets and JSON output. |
| [edX Scraper \| All In One](https://apify.com/fatihtahta/edx-scraper) | Course and program data including partners, skills, level, language, pacing and enrollment signals; $2.99 per 1,000 results; 5 total users, 2 monthly users; no ratings. | Richer per-course detail, but no n8n workflow, GitHub Action, local dedupe or Slack and Google Sheets delivery. Ours covers monitoring and delivery on the public search and topic pages. |
| [edX Course Scraper](https://apify.com/solidcode/edx-course-scraper) | Courses, programs, executive education and degrees with skills, difficulty, pacing and enrollment counts; from $2.50 per 1,000 results; 3 total users, 2 monthly users; no ratings. | Parses level and duration from card text; no workflow package. Ours adds an importable n8n workflow, Action, 30-day dedupe and digest output. |
| [n8n template 18193](https://n8n.io/workflows/18193) | Manages Open edX signups and enrollments through webhooks, HubSpot, Slack and Google Sheets; free template, 21 views. | Handles Open edX platform admin events, not the public edx.org catalogue. Ours watches public edx.org search and topic pages for course changes. |

## FAQ

**How do I monitor new edX courses in n8n?** Import `workflows/edx-course-watch.json`, add an Apify token in a Header Auth credential, set your `searchUrls`, `maxResults`, `keywords`, `providerFilter` or `levelFilter` in **Set watch settings**, and activate **Daily schedule**. The workflow keeps unseen course URLs for 30 days and sends matching courses to Slack, Google Sheets or both.

**Is there an n8n workflow for the edX Courses Scraper?** Yes. This repository ships an importable n8n workflow and a GitHub Action that call the edX Courses Scraper Actor and filter results by keyword, provider and level. On 18 December 2026 the n8n template gallery returned one template mentioning edX (`18193`, an Open edX signup manager) and no edx.org course scraper workflow, and GitHub repository search for `edx n8n` returned 2 unrelated repositories (an outreach project and an Open edX event webhook plugin).

**Does the edX Courses Scraper need an edX login or API key?** No. The Actor reads public edx.org search and topic pages without an edX account, cookie or token. You need an Apify API token to run the Actor.

**What happens when my edX search returns no courses?** The Actor returns SUCCEEDED with one `{"status": "no_results", "message": "..."}` marker row, and the workflow Code node and runner drop that marker so no Slack or Sheets call is made.

**How much does the edX Courses Scraper cost per run?** The workflow and Action code are free. On 18 December 2026 the Free plan event prices were `$0.00005` per run start and `$0.0025` per saved course, and the Store page listed the Actor from `$2.00` per 1,000 results. `maxResults` applies per input URL, so cap both the URL count and the row count.

**Can I filter edX courses by provider or level?** Yes. `providerFilter` matches the provider name as a case-insensitive substring, and `levelFilter` keeps one exact level parsed from the card text (`Introductory`, `Intermediate`, `Advanced` or `Beginner`). `keywords` and `excludeKeywords` match title, provider and card description.

**Can I run the edX course monitor from GitHub Actions?** Yes. The composite Action in `action.yml` wraps the standard-library runner, takes the same URL, result cap, keyword, provider, level and state settings, writes the JSON rows, and exposes `count`, `digest` and `output_path` outputs.

**Why did my run return no rows?** The search page may have no results for the query, every returned course may already be in the last 30 days of state, or the local filters may be too narrow. Check the Actor log or run without `--state-file`, widen one filter at a time, and set `onlyNew` false or pass `--include-seen` to see all matching rows.

**Does this package return full syllabi, prices or ratings?** No. The Actor returns the course title, provider, canonical URL, card text and page URLs. Parsed `level` and `duration_text` come only from the visible card text. Full syllabi, pricing, instructors and reviews require another edX Actor or the course detail page.

## Attribution

Built by Ben ([benthepythondev on Apify](https://apify.com/benthepythondev)). Live Actor, pricing and input schema: [edX Courses Scraper on Apify](https://apify.com/benthepythondev/edx-courses-scraper).

edX course data comes from public pages at [edx.org](https://www.edx.org/). edX and course provider names are trademarks of their respective owners. This repository and the Actor are independent tools and are not affiliated with, sponsored by or endorsed by edX.

Digests written by the workflow and runner end with `Powered by https://apify.com/benthepythondev/edx-courses-scraper`.

**Keywords:** edX courses scraper, edX course watch, edX n8n workflow, edX course monitor, online course data, Apify Actor, Slack course alerts, Google Sheets course rows, GitHub Action.
