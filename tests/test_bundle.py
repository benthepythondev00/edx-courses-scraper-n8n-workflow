#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "edx-course-watch.json"
ACTOR_URL = "https://apify.com/benthepythondev/edx-courses-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_edx_courses.py"


def load_runner():
    spec = importlib.util.spec_from_file_location("run_edx_courses", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()
        cls.real_rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))

    def test_workflow_shape(self):
        self.assertEqual(self.workflow["name"], "Watch new edX courses with Slack and Google Sheets")
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "edx-course-watch-v1")
        expected = {
            "Daily schedule",
            "Set watch settings",
            "Run edX Courses Scraper",
            "Filter new courses and build digest",
            "Send Slack digest",
            "Split course rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(self.workflow["connections"]["Daily schedule"]["main"][0][0]["node"], "Set watch settings")
        self.assertEqual(self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"], "Run edX Courses Scraper")
        self.assertEqual(self.workflow["connections"]["Run edX Courses Scraper"]["main"][0][0]["node"], "Filter new courses and build digest")
        targets = [row["node"] for row in self.workflow["connections"]["Filter new courses and build digest"]["main"][0]]
        self.assertEqual(targets, ["Send Slack digest", "Split course rows"])
        self.assertEqual(self.workflow["connections"]["Split course rows"]["main"][0][0]["node"], "Append to Google Sheets")

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        self.assertIn("edxCoursesSeen", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "searchUrls": "string",
            "maxResults": "number",
            "keywords": "string",
            "excludeKeywords": "string",
            "providerFilter": "string",
            "levelFilter": "string",
            "onlyNew": "boolean",
            "stateDays": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["searchUrls"]["value"], "https://www.edx.org/search?q=python")
        self.assertEqual(assignments["maxResults"]["value"], 10)
        self.assertEqual(assignments["onlyNew"]["value"], True)
        self.assertEqual(assignments["stateDays"]["value"], 30)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run edX Courses Scraper"]["parameters"]
        self.assertIn(
            "https://api.apify.com/v2/acts/benthepythondev~edx-courses-scraper/run-sync-get-dataset-items",
            params["url"],
        )
        self.assertIn("memory=1024", params["url"])
        self.assertIn("maxTotalChargeUsd=", params["url"])
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        for field in ("searchUrls", "maxResults"):
            self.assertIn(field, body)
        self.assertEqual(params["options"]["timeout"], 300000)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        self.assertEqual(
            self.runner.build_input(search_urls="https://www.edx.org/search?q=python", max_results=5),
            {"searchUrls": ["https://www.edx.org/search?q=python"], "maxResults": 5},
        )
        self.assertEqual(
            self.runner.build_input(
                search_urls="https://www.edx.org/search?q=python,https://www.edx.org/learn/data-science",
                max_results=25,
            ),
            {
                "searchUrls": ["https://www.edx.org/search?q=python", "https://www.edx.org/learn/data-science"],
                "maxResults": 25,
            },
        )
        self.assertEqual(self.runner.build_input()["maxResults"], 10)
        for bad in (
            {"search_urls": ""},
            {"search_urls": "www.edx.org/search?q=python"},
            {"search_urls": "https://www.edx.org/learn/python/harvard-university-cs50"},
            {"search_urls": "https://example.com/search?q=python"},
            {"search_urls": ",".join(f"https://www.edx.org/search?q=t{i}" for i in range(21))},
            {"max_results": 0},
            {"max_results": 1001},
            {"max_results": "abc"},
            {"max_results": True},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)

    def test_runner_filters_validation(self):
        self.assertEqual(
            self.runner.build_filters(keywords="python, data", provider_filter="Harvard", level_filter="introductory"),
            {
                "keywords": ["python", "data"],
                "exclude_keywords": [],
                "provider_filter": "Harvard",
                "level_filter": "Introductory",
                "only_new": True,
            },
        )
        for bad in (
            {"level_filter": "expert"},
            {"provider_filter": "x" * 121},
            {"only_new": "maybe"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_filters(**bad)

    def test_runner_parse_courses(self):
        stamp = "2026-12-18T03:50:00+00:00"
        courses = self.runner.parse_courses(self.real_rows, scraped_at=stamp)
        self.assertEqual(len(courses), 5)
        self.assertEqual(
            [course["title"] for course in courses],
            [
                "Computing in Python I: Fundamentals and Procedural Programming",
                "CS50's Introduction to Programming with Python",
                "Programming for Everybody (Getting Started with Python)",
                "Python Basics for Data Science",
                "Using Python for Research",
            ],
        )
        cs50 = courses[1]
        self.assertEqual(cs50["provider"], "Harvard University")
        self.assertEqual(cs50["company"], "Harvard University")
        self.assertEqual(cs50["url"], "https://www.edx.org/learn/python/harvard-university-cs50-s-introduction-to-programming-with-python")
        self.assertEqual(cs50["course_id"], "harvard-university-cs50-s-introduction-to-programming-with-python")
        self.assertEqual(cs50["topic"], "python")
        self.assertEqual(cs50["level"], "Introductory")
        self.assertEqual(cs50["duration_text"], "3 months to complete")
        self.assertEqual(cs50["query"], "python")
        self.assertEqual(cs50["search_url"], "https://www.edx.org/search?q=python")
        self.assertEqual(cs50["source_url"], "https://www.edx.org/search?q=python&tab=course")
        self.assertEqual(cs50["source"], "edx-courses-scraper")
        self.assertEqual(cs50["kind"], "courses")
        self.assertEqual(cs50["scraped_at"], stamp)
        mixed = self.runner.parse_courses([
            {"status": "no_results"},
            {"title": "", "url": ""},
            {"title": "Bad host", "url": "https://www.coursera.org/learn/x", "description": ""},
            {"title": "Topic hub", "url": "https://www.edx.org/learn/python", "description": ""},
            {"title": "Duplicate A", "url": "https://www.edx.org/learn/python/harvard-university-dup-one?queryID=1", "company": "Harvard University", "description": "Course | Duplicate A | Advanced level | 8 weeks to complete"},
            {"title": "Duplicate B", "url": "https://www.edx.org/learn/python/harvard-university-dup-one?queryID=2", "company": "Harvard University", "description": "duplicate"},
            {"title": "Filtered", "url": "https://www.edx.org/learn/data/ibm-filter", "company": "IBM", "description": "Course | Filtered | Introductory level | 2 weeks to complete"},
        ])
        self.assertEqual([c["title"] for c in mixed], ["Duplicate A", "Filtered"])
        self.assertEqual(mixed[0]["level"], "Advanced")
        self.assertEqual(mixed[0]["duration_text"], "8 weeks to complete")
        self.assertEqual(len(self.runner.parse_courses({"data": [self.real_rows[0]]})), 1)
        self.assertEqual(len(self.runner.parse_courses({"items": [self.real_rows[0]]})), 1)
        self.assertEqual(len(self.runner.parse_courses(self.real_rows[0])), 1)
        self.assertEqual(self.runner.parse_courses("bad"), [])

    def test_runner_filters(self):
        courses = self.runner.parse_courses(self.real_rows)
        self.assertEqual(
            [c["title"] for c in self.runner.parse_courses(self.real_rows, keywords="DATA SCIENCE")],
            ["Python Basics for Data Science"],
        )
        self.assertEqual(
            [c["title"] for c in self.runner.parse_courses(self.real_rows, exclude_keywords="harvard, data science")],
            [
                "Computing in Python I: Fundamentals and Procedural Programming",
                "Programming for Everybody (Getting Started with Python)",
            ],
        )
        self.assertEqual(
            [c["title"] for c in self.runner.parse_courses(self.real_rows, provider_filter="university of michigan")],
            ["Programming for Everybody (Getting Started with Python)"],
        )
        self.assertEqual(
            [c["title"] for c in self.runner.parse_courses(self.real_rows, level_filter="Intermediate")],
            ["Python Basics for Data Science", "Using Python for Research"],
        )
        self.assertEqual(len(courses), 5)

    def test_runner_apply_seen_and_state(self):
        courses = self.runner.parse_courses(self.real_rows)
        now = int(datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
        fresh, state = self.runner.apply_seen(courses, {"seen": {}}, now_ms=now, days=30)
        self.assertEqual(len(fresh), 5)
        self.assertEqual(len(state["seen"]), 5)
        self.assertEqual(state["seen"][courses[0]["url"]], now)
        again, state2 = self.runner.apply_seen(courses, state, now_ms=now + 1000, days=30)
        self.assertEqual(again, [])
        self.assertEqual(state2["seen"], state["seen"])
        stale = {"seen": {courses[0]["url"]: now - 31 * 86400000, "old": now - 90 * 86400000, "bad": "x", "flag": True}}
        fresh2, state3 = self.runner.apply_seen([courses[0]], stale, now_ms=now, days=30)
        self.assertEqual([c["url"] for c in fresh2], [courses[0]["url"]])
        self.assertEqual(set(state3["seen"]), {courses[0]["url"]})
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "nested" / "state.json"
            self.runner.save_state(path, state)
            self.assertEqual(self.runner.load_state(path), state)
            self.assertEqual(self.runner.load_state(pathlib.Path(tmp) / "missing.json"), {"seen": {}})
            bad = pathlib.Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertEqual(self.runner.load_state(bad), {"seen": {}})

    def test_runner_format_digest_and_cost(self):
        courses = self.runner.parse_courses(self.real_rows)
        scope = self.runner.build_scope(10, {
            "keywords": ["python"], "exclude_keywords": ["java"],
            "provider_filter": "Harvard", "level_filter": "Introductory",
        })
        self.assertEqual(scope, "max 10 per URL | keywords: python | exclude: java | provider: Harvard | level: Introductory")
        digest = self.runner.format_digest(courses, "max 10 per URL")
        self.assertIn("edX courses: 5 new courses (max 10 per URL)", digest)
        self.assertIn("CS50's Introduction to Programming with Python", digest)
        self.assertIn("Harvard University | Introductory | 3 months to complete | https://www.edx.org/learn/python/", digest)
        self.assertIn("Powered by https://apify.com/benthepythondev/edx-courses-scraper", digest)
        self.assertEqual(self.runner.format_digest([]), "edX courses: 0 new courses\n\nPowered by https://apify.com/benthepythondev/edx-courses-scraper")
        single = self.runner.format_digest([courses[0]], scope)
        self.assertIn("edX courses: 1 new course", single)
        self.assertEqual(self.runner.estimate_cost_usd(1, 5), 0.01255)
        self.assertEqual(self.runner.estimate_cost_usd(2, 10), 0.05005)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--search-urls", "https://www.edx.org/search?q=python,https://www.edx.org/learn/data-science",
                "--max-results", "25",
                "--keywords", "python, data",
                "--exclude-keywords", "java",
                "--provider-filter", "Harvard",
                "--level-filter", "introductory",
                "--state-days", "14",
                "--state-file", "state.json",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {
            "searchUrls": ["https://www.edx.org/search?q=python", "https://www.edx.org/learn/data-science"],
            "maxResults": 25,
        })
        self.assertEqual(data["state_file"], "state.json")
        self.assertEqual(data["state_days"], 14)
        self.assertEqual(data["filters"], {
            "keywords": ["python", "data"],
            "exclude_keywords": ["java"],
            "provider_filter": "Harvard",
            "level_filter": "Introductory",
            "only_new": True,
        })
        self.assertEqual(data["max_charge_usd"], 0.12505)
        invalid = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--search-urls", "https://example.com/x"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("Invalid input", invalid.stderr)

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint(self):
        captured = {}
        rows = self.real_rows

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = pathlib.Path(tmp)
                state_path = tmp_path / "state.json"
                out_path = tmp_path / "courses.json"
                gh_out = tmp_path / "github_output.txt"
                cmd = [
                    sys.executable, str(RUNNER_PATH),
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run",
                    "--token", "test-token",
                    "--search-urls", "https://www.edx.org/search?q=python",
                    "--max-results", "5",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--github-output", str(gh_out),
                    "--probe",
                ]
                first = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(first.returncode, 0, first.stderr)
                self.assertIn("edX courses: 5 new courses", first.stdout)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertIn("memory=1024", captured["path"])
                self.assertIn("maxTotalChargeUsd=0.01255", captured["path"])
                self.assertEqual(captured["body"], {
                    "searchUrls": ["https://www.edx.org/search?q=python"],
                    "maxResults": 5,
                })
                saved = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(saved), 5)
                self.assertEqual(saved[1]["level"], "Introductory")
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(state["seen"]), 5)
                gh_text = gh_out.read_text(encoding="utf-8")
                self.assertIn("count=5\n", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("digest<<EDX_EOF", gh_text)
                second = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=60)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertIn("edX courses: 0 new courses", second.stdout)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                third = subprocess.run(
                    cmd + ["--include-seen"],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(third.returncode, 0, third.stderr)
                self.assertIn("edX courses: 5 new courses", third.stdout)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":"boom"}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                state_path = pathlib.Path(tmp) / "state.json"
                state_path.write_text('{"seen": {"keep": 1}}', encoding="utf-8")
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run",
                        "--token", "test-token",
                        "--state-file", str(state_path),
                        "--output", str(pathlib.Path(tmp) / "courses.json"),
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
                self.assertEqual(state_path.read_text(encoding="utf-8"), '{"seen": {"keep": 1}}')
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = self.real_rows
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["title"], "CS50's Introduction to Programming with Python")
        self.assertEqual(rows[0]["company"], "Harvard University")
        self.assertEqual(rows[0]["url"], "https://www.edx.org/learn/python/harvard-university-cs50-s-introduction-to-programming-with-python")
        self.assertEqual(rows[1]["title"], "Python Basics for Data Science")
        self.assertEqual(rows[1]["company"], "IBM")
        self.assertIn("3 weeks to complete", rows[1]["description"])
        inp = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(inp, {"searchUrls": ["https://www.edx.org/search?q=python"], "maxResults": 5})
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/edx-courses-scraper")
        self.assertEqual(snapshot["actor_id"], "mAHNolvjWhm7J7rwX")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        prices = {row["event"]: row["price_usd"] for row in snapshot["pricing_events"]}
        self.assertEqual(prices, {"apify-actor-start": 5e-05, "apify-default-dataset-item": 0.0025})
        self.assertIsNone(snapshot["upcoming_pricing"])

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "edX Courses Scraper", "Import from File", "Authorization: Bearer", "GitHub Action",
            "How card metadata parsing works", "How the 30-day dedupe works", "Cost", "Data source and terms",
            "Compared with other edX tools", "FAQ", "Attribution", "Powered by https://apify.com/benthepythondev/edx-courses-scraper",
            "robots.txt", "Terms of Service",
        ):
            self.assertIn(needle, readme)
        research = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in (
            "# Listing research:", "Date: 2026-12-18", "## Search terms", "## Rivals", "## Applied",
            "## Feature baseline", "## AI search (GEO/AEO)", "## Rank after live",
        ):
            self.assertIn(needle, research)
        plan = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "Date: 2026-12-18", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(needle, plan)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for name in (
            "apify_token", "search_urls", "max_results", "keywords", "exclude_keywords", "provider_filter",
            "level_filter", "include_seen", "state_days", "state_file", "output_path", "max_charge_usd",
            "EDX_SEARCH_URLS", "EDX_LEVEL_FILTER", "github.action_path", "using: composite",
        ):
            self.assertIn(name, action)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("edX Course Watch", llms)
        self.assertIn(ACTOR_URL, llms)
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))

    def test_prohibited_links_and_dashes(self):
        prohibited = ("github.io", "stripe.com", "gumroad.com", "rapidapi.com", "paypal.com", "lemonsqueezy", "apify_api_")
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in prohibited:
                self.assertNotIn(bad, text.lower(), f"prohibited {bad!r} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
