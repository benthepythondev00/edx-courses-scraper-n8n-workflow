# Listing research: edX Course Watch with n8n, Slack and Google Sheets (github)

Date: 2026-12-18
Store: github

## Search terms

- `edx`: our Actor `benthepythondev/edx-courses-scraper` rank before: #10 of 14 (Apify Store API search, 2026-12-18)
- `edx course`: our Actor rank before: #74 of 100 (Apify Store API search, 2026-12-18)
- `online course`: our Actor rank before: #18 of 100 (Apify Store API search, 2026-12-18)
- `edx scraper`: rank before: not found of 100 (Apify Store API search, 2026-12-18)
- `edx n8n`: rank before: not found of 2 (GitHub repository search `edx n8n` returned 2 unrelated repositories: an outreach project and Abstract-Tech/openedx-events-2-n8n, an Open edX event webhook plugin; n8n template search `edx` returned `totalWorkflows: 1`, template 18193 about Open edX signups)
- `edx course scraper`: rank before: not found of 7 (GitHub repository search `edx course scraper` returned 7 repositories, none an n8n workflow)

## Rivals

- [edX Online Course Data Extractor](https://apify.com/epctex/edx-scraper): "Effortlessly scrape thousands of online courses from edX. Extract titles, images, details, owners, and all other course details. Customize your search with filters like language and more for precise results."; pay per platform usage; 165 total users, 1 monthly user, 5.0 stars from 8 ratings with no written review text; leads with course details, images, owners and language filters.
- [EdX Course Scraper](https://apify.com/shahidirfan/edx-course-scraper): "Power your edtech insights with this ultimate EdX Course Scraper. Instantly extract detailed online course data, including syllabi, instructors, pricing, and reviews."; pay per platform usage; 14 total users, 3 monthly users, 5.0 stars from 1 rating ("Absolute game changer."); leads with syllabi, instructors, pricing and reviews.
- [edX Scraper | All In One](https://apify.com/fatihtahta/edx-scraper): "Scrape edX into clean, structured course and program data. Capture titles, partners, descriptions, skills, level, language, pacing, duration, availability and enrollment signals."; $2.99 per 1,000 results; 5 total users, 2 monthly users, no ratings; leads with skills, level, language, pacing and enrollment signals.
- [edX Course Scraper](https://apify.com/solidcode/edx-course-scraper): "Extract edX courses, programs, executive education, and online degrees ... titles, partner schools, skills, difficulty level, pacing, duration, language, and enrollment counts. Search by keyword or paste edX URLs."; from $2.50 per 1,000 results; 3 total users, 2 monthly users, no ratings; leads with degrees, executive education, difficulty, pacing and enrollment counts.
- [n8n template 18193](https://n8n.io/workflows/18193): "Manage Open edX signups and enrollments with HubSpot, Slack and Google Sheets"; free template, 21 views; leads with Open edX webhook sync to HubSpot, Slack and Google Sheets.

## Applied

- Title: `edX Course Watch with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/edx-courses-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/edx-courses-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the edX Courses Scraper Apify Actor, parse level and duration text from course cards, keep a 30-day seen-URL state, and send new edX courses to Slack with optional Google Sheets rows.
- Description: Leads with the concrete output (`course_id`, `topic`, `title`, `provider`, `company`, `url`, `description`, `level`, `duration_text`, `query`, `search_url`, `source_url`, `index`, `source`, `kind`, `scraped_at`), both delivery paths (n8n and GitHub Action), 30-day URL dedupe in static data or a state file, local keyword, exclude, provider and level filters, card metadata parsing and dated Apify cost facts. FAQ answers price, edX login, empty runs, filtering, GitHub Actions, missing fields and empty results.
- Why: No n8n workflow or GitHub Action exists for `edx-courses-scraper`. GitHub repository search for `edx n8n` returned 2 unrelated repositories and the n8n template search returned one Open edX signup manager template. The four closest edX Actors return more course details (syllabi, instructors, skills, enrollment) but none ships a schedule-ready workflow with local filters, 30-day dedupe, Slack digest and Sheets rows. The wrapped Actor was also failing every live run on the current markup, so this change replaces the Playwright parser with plain HTTP HTML parsing of the current edX search and topic pages and adds the agent-ready `no_results` marker.

## Feature baseline

- Public edX search or URL targeting: baseline (4 of 5 rivals support search keywords, topics or pasted URLs); ours: yes, tested by `test_input_schema_and_contract`, `test_http_node_maps_inputs_to_actor` and `test_runner_build_input`
- Result cap per run: baseline (5 of 5 actors cap results); ours: yes, tested by `test_runner_build_input` and the workflow Code node harness
- Course fields (title, provider, URL, card description): baseline (5 of 5 actors); ours: yes, tested by `test_committed_real_run_and_snapshot` and `test_runner_parse_courses`
- Structured level and duration from card text: baseline (2 of 5 rivals: fatihtahta and solidcode parse level and pacing); ours: yes for text returned by our Actor, parsed locally into `level` and `duration_text`, tested by `test_runner_parse_courses` and `test_code_node_harness`
- Local filters (keyword, exclude, provider, level): baseline (2 of 5 rivals offer server-side keyword/subject filters); ours: yes, applied locally before dedupe, tested by `test_runner_filters` and `test_code_node_harness`
- Cross-run dedupe in the workflow layer: differentiator (0 of 5 rivals ship state in an n8n workflow or GitHub Action); ours: yes, 30-day seen course URLs in n8n static data or a JSON state file, tested by `test_runner_apply_seen_and_state` and `test_code_node_harness`
- Importable n8n workflow JSON: differentiator (0 of 5 rivals); ours: yes, tested by `test_workflow_shape` and `test_code_node_harness`
- GitHub Action with state file and release in the same package: differentiator (0 of 5 rivals); ours: yes, tested by `test_cli_against_mock_apify_endpoint` and published as tag `v1.0.0`
- Slack digest plus Google Sheets rows: differentiator (0 of 5 rivals ship delivery nodes); ours: yes, configured in the workflow and digest tested by `test_runner_format_digest_and_cost` and `test_code_node_harness`
- Full syllabi, instructor names, prices, reviews or enrollment counts: baseline (2 of 5 rivals: shahidirfan and epctex; solidcode and fatihtahta also cover skills and degrees); ours: missing (the Actor returns card-level fields only; README states this plainly)

## AI search (GEO/AEO)

- "How do I monitor new edX courses in n8n?": answered by the README "Quick start in n8n" steps and the workflow sticky note.
- "Is there an n8n workflow for the edX Courses Scraper?": answered by the README title, intro and FAQ "Is there an n8n workflow for the edX Courses Scraper?".
- "Does the edX Courses Scraper need an edX login or API key?": answered by the README FAQ "Does the edX Courses Scraper need an edX login or API key?".
- "How much does the edX Courses Scraper cost per run?": answered by the README "Cost" section with dated Free plan event prices and the Actor page link.
- "What happens when my edX search returns no courses?": answered by the README FAQ "What happens when my edX search returns no courses?" and the Actor's `no_results` row.
- "Can I run the edX course monitor from GitHub Actions?": answered by the README "GitHub Action" section and `action.yml`.
- "Can I filter edX courses by provider or level?": answered by the README "Watch settings" table and FAQ "Can I filter edX courses by provider or level?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
