#!/usr/bin/env python3
"""Run the edX Courses Scraper Apify Actor and save new course rows plus a digest.

Standard library only. Used by the GitHub Action and usable as a CLI.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DEFAULT_ENDPOINT = (
    "https://api.apify.com/v2/acts/"
    "benthepythondev~edx-courses-scraper/run-sync-get-dataset-items"
)
ACTOR_URL = "https://apify.com/benthepythondev/edx-courses-scraper"
DEFAULT_SEARCH_URLS = ["https://www.edx.org/search?q=python"]
DEFAULT_MAX_RESULTS = 10
DEFAULT_STATE_DAYS = 30
DEFAULT_MEMORY_MB = 1024
DAY_MS = 24 * 60 * 60 * 1000
PRICE_PER_RESULT_USD = 0.0025
START_EVENT_USD = 0.00005
COURSE_PATH = re.compile(r"^/learn/[^/]+/[^/]+/?$")
LEVELS = ("introductory", "intermediate", "advanced", "beginner")
LEVEL_RE = re.compile(r"\b(introductory|intermediate|advanced|beginner)\s+level\b", re.I)
DURATION_RE = re.compile(r"\b(\d+\s+(?:weeks?|months?|years?|days?)\s+to complete)\b", re.I)


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise SystemExit(f"{name} must be an integer, got {raw!r}") from exc


def clean(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def split_list(value: object, *, label: str, limit: int = 20) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [part.strip() for part in str(value or "").split(",")]
    items: list[str] = []
    for part in parts:
        if not part:
            continue
        if part.lower() not in [item.lower() for item in items]:
            items.append(part)
    if len(items) > limit:
        raise ValueError(f"{label} accepts at most {limit} entries")
    return items


def split_urls(value: object) -> list[str]:
    if isinstance(value, (list, tuple)):
        parts = [clean(item) for item in value]
    else:
        parts = [clean(part) for part in re.split(r"[,\n]+", str(value or ""))]
    urls: list[str] = []
    for part in parts:
        if part and part not in urls:
            urls.append(part)
    return urls


def parse_bool(value: object, name: str) -> bool:
    if isinstance(value, bool):
        return value
    text = clean(value).lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return False
    raise ValueError(f"{name} must be true or false")


def validate_search_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if (parsed.scheme not in ("http", "https")
            or (parsed.hostname or "").lower() not in ("edx.org", "www.edx.org")
            or parsed.username or parsed.password or parsed.port not in (None, 80, 443)):
        raise ValueError("search_urls entries must be public edx.org search or /learn/<topic> URLs")
    path = parsed.path.rstrip("/") or "/"
    if path != "/search" and not re.fullmatch(r"/learn/[^/]+", path):
        raise ValueError("search_urls entries must be /search or /learn/<topic> pages, not individual course URLs")
    return url


def build_input(*, search_urls: object = DEFAULT_SEARCH_URLS, max_results: object = DEFAULT_MAX_RESULTS) -> dict:
    urls = split_urls(search_urls)
    if not urls:
        raise ValueError("search_urls must contain at least one edx.org search or /learn/<topic> URL")
    if len(urls) > 20:
        raise ValueError("search_urls accepts at most 20 URLs per run")
    for url in urls:
        validate_search_url(url)
    if isinstance(max_results, bool):
        raise ValueError("max_results must be an integer between 1 and 1000")
    try:
        limit = int(max_results)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_results must be an integer between 1 and 1000") from exc
    if not 1 <= limit <= 1000:
        raise ValueError("max_results must be between 1 and 1000")
    return {"searchUrls": urls, "maxResults": limit}


def normalize_level(value: object) -> str:
    text = clean(value).lower()
    if not text:
        return ""
    if text in LEVELS:
        return text.capitalize()
    raise ValueError("level_filter must be Introductory, Intermediate, Advanced or Beginner")


def build_filters(
    *,
    keywords: object = "",
    exclude_keywords: object = "",
    provider_filter: object = "",
    level_filter: object = "",
    only_new: object = True,
) -> dict:
    provider = clean(provider_filter)
    if len(provider) > 120:
        raise ValueError("provider_filter must be 120 characters or fewer")
    return {
        "keywords": split_list(keywords, label="keywords"),
        "exclude_keywords": split_list(exclude_keywords, label="exclude_keywords"),
        "provider_filter": provider,
        "level_filter": normalize_level(level_filter),
        "only_new": parse_bool(only_new, "only_new"),
    }


def parse_card_meta(description: object) -> dict:
    text = clean(description)
    level_match = LEVEL_RE.search(text)
    duration_match = DURATION_RE.search(text)
    return {
        "level": level_match.group(1).capitalize() if level_match else "",
        "duration_text": clean(duration_match.group(1)) if duration_match else "",
    }


def canonical_course_url(value: object) -> str:
    text = clean(value)
    if not text:
        return ""
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https"):
        return ""
    if (parsed.hostname or "").lower() not in ("edx.org", "www.edx.org"):
        return ""
    if not COURSE_PATH.fullmatch(parsed.path):
        return ""
    path = parsed.path.rstrip("/")
    return f"https://www.edx.org{path}"


def normalize_course(row: dict) -> dict | None:
    if not isinstance(row, dict) or row.get("status") == "no_results":
        return None
    url = canonical_course_url(row.get("url"))
    if not url:
        return None
    title = clean(row.get("title"))
    if not title:
        return None
    company = clean(row.get("company"))
    description = clean(row.get("description"))
    meta = parse_card_meta(description)
    parts = [part for part in urllib.parse.urlparse(url).path.split("/") if part]
    search_url = clean(row.get("input_url"))
    query = ""
    try:
        query = clean(urllib.parse.parse_qs(urllib.parse.urlparse(search_url).query).get("q", [""])[0])
    except ValueError:
        query = ""
    try:
        index = int(row.get("index")) if not isinstance(row.get("index"), bool) else 0
    except (TypeError, ValueError):
        index = 0
    return {
        "course_id": parts[-1] if len(parts) >= 3 else "",
        "topic": parts[1] if len(parts) >= 2 else "",
        "title": title,
        "provider": company,
        "company": company,
        "url": url,
        "description": description,
        "level": meta["level"],
        "duration_text": meta["duration_text"],
        "query": query,
        "search_url": search_url,
        "source_url": clean(row.get("source_url")),
        "index": index,
        "source": clean(row.get("source")) or "edx-courses-scraper",
        "kind": clean(row.get("kind")) or "courses",
    }


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_courses(
    response: object,
    *,
    keywords: object = "",
    exclude_keywords: object = "",
    provider_filter: object = "",
    level_filter: object = "",
    scraped_at: str | None = None,
) -> list[dict]:
    """Accept the dataset JSON array, a single item, or a wrapped data/items object."""
    rows: object = response
    if isinstance(response, dict) and isinstance(response.get("data"), list):
        rows = response["data"]
    if isinstance(response, dict) and isinstance(response.get("items"), list):
        rows = response["items"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        return []
    flat: list[object] = []
    for row in rows:
        if isinstance(row, list):
            flat.extend(row)
        else:
            flat.append(row)
    terms = [term.lower() for term in split_list(keywords, label="keywords")]
    excludes = [term.lower() for term in split_list(exclude_keywords, label="exclude_keywords")]
    provider = clean(provider_filter).lower()
    level = normalize_level(level_filter).lower()
    stamp = scraped_at or now_iso()
    seen: set[str] = set()
    out: list[dict] = []
    for row in flat:
        course = normalize_course(row) if isinstance(row, dict) else None
        if not course or course["url"] in seen:
            continue
        haystack = " ".join((course["title"], course["provider"], course["description"])).lower()
        if terms and not any(term in haystack for term in terms):
            continue
        if excludes and any(term in haystack for term in excludes):
            continue
        if provider and provider not in course["provider"].lower():
            continue
        if level and course["level"].lower() != level:
            continue
        seen.add(course["url"])
        course["scraped_at"] = stamp
        out.append(course)
    out.sort(key=lambda item: (
        item["title"].lower(),
        item["provider"].lower(),
        item["url"],
    ))
    return out


def load_state(path: object) -> dict:
    text = clean(path)
    if not text:
        return {"seen": {}}
    state_path = pathlib.Path(text)
    if not state_path.is_file():
        return {"seen": {}}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"seen": {}}
    seen = data.get("seen") if isinstance(data, dict) else None
    if not isinstance(seen, dict):
        return {"seen": {}}
    return {"seen": {str(key): value for key, value in seen.items() if isinstance(value, (int, float)) and not isinstance(value, bool)}}


def apply_seen(courses: list[dict], state: dict, *, now_ms: int | None = None, days: int = DEFAULT_STATE_DAYS) -> list[dict]:
    now = int(now_ms if now_ms is not None else datetime.now(timezone.utc).timestamp() * 1000)
    cutoff = now - int(days) * DAY_MS
    seen = {
        str(key): int(value)
        for key, value in (state.get("seen") or {}).items()
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= cutoff
    }
    fresh = []
    for course in courses:
        key = course["url"]
        if key in seen:
            continue
        seen[key] = now
        fresh.append(course)
    return fresh, {"seen": seen}


def save_state(path: object, state: dict) -> None:
    text = clean(path)
    if not text:
        return
    state_path = pathlib.Path(text)
    if state_path.parent and not state_path.parent.exists():
        state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({"seen": state["seen"]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_scope(max_results: object, filters: dict) -> str:
    parts = [f"max {max_results} per URL"]
    if filters.get("keywords"):
        parts.append("keywords: " + ", ".join(filters["keywords"]))
    if filters.get("exclude_keywords"):
        parts.append("exclude: " + ", ".join(filters["exclude_keywords"]))
    if filters.get("provider_filter"):
        parts.append("provider: " + filters["provider_filter"])
    if filters.get("level_filter"):
        parts.append("level: " + filters["level_filter"])
    return " | ".join(parts)


def format_digest(courses: list[dict], scope: str = "") -> str:
    plural = "course" if len(courses) == 1 else "courses"
    header = f"edX courses: {len(courses)} new {plural}"
    if scope:
        header += f" ({scope})"
    if not courses:
        return f"{header}\n\nPowered by {ACTOR_URL}"
    lines = []
    for index, course in enumerate(courses, start=1):
        meta = " | ".join(
            part
            for part in (
                course.get("provider") or "provider unknown",
                course.get("level") or "",
                course.get("duration_text") or "",
                course.get("url") or "",
            )
            if part
        )
        lines.append(f"{index}. {course.get('title') or 'Untitled course'}\n{meta}")
    return f"{header}\n\n" + "\n\n".join(lines) + f"\n\nPowered by {ACTOR_URL}"


def estimate_cost_usd(url_count: int, max_results: int) -> float:
    return round(int(url_count) * int(max_results) * PRICE_PER_RESULT_USD + START_EVENT_USD, 5)


def request_courses(
    endpoint: str,
    payload: dict,
    token: str,
    *,
    probe: bool = False,
    timeout: int = 300,
    max_charge_usd: float | None = None,
    memory_mb: int = DEFAULT_MEMORY_MB,
) -> object:
    cap = float(max_charge_usd) if max_charge_usd is not None else estimate_cost_usd(
        len(payload.get("searchUrls") or []), int(payload.get("maxResults") or DEFAULT_MAX_RESULTS)
    )
    separator = "&" if "?" in endpoint else "?"
    url = (
        f"{endpoint}{separator}timeout={timeout}&memory={int(memory_mb)}&format=json&clean=true"
        f"&maxTotalChargeUsd={cap:.5f}"
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": "edx-courses-scraper-n8n-workflow/1.0",
    }
    if probe:
        headers["X-IE-Probe"] = "1"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout + 30) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Apify Actor request failed with HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Apify Actor request failed: {exc.reason}") from exc
    try:
        return json.loads(body) if body.strip() else []
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Apify Actor returned non-JSON output: {body[:200]}") from exc


def write_github_output(path: str, outputs: dict[str, str]) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        for key, value in outputs.items():
            if "\n" in value:
                handle.write(f"{key}<<EDX_EOF\n{value}\nEDX_EOF\n")
            else:
                handle.write(f"{key}={value}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the edX Courses Scraper Actor and save new course rows.")
    parser.add_argument("--token", default=os.environ.get("APIFY_TOKEN") or os.environ.get("EDX_APIFY_TOKEN"))
    parser.add_argument(
        "--search-urls",
        default=os.environ.get("EDX_SEARCH_URLS", DEFAULT_SEARCH_URLS[0]),
    )
    parser.add_argument("--max-results", type=int, default=env_int("EDX_MAX_RESULTS", DEFAULT_MAX_RESULTS))
    parser.add_argument("--keywords", default=os.environ.get("EDX_KEYWORDS", ""))
    parser.add_argument("--exclude-keywords", default=os.environ.get("EDX_EXCLUDE_KEYWORDS", ""))
    parser.add_argument("--provider-filter", default=os.environ.get("EDX_PROVIDER_FILTER", ""))
    parser.add_argument("--level-filter", default=os.environ.get("EDX_LEVEL_FILTER", ""))
    parser.add_argument("--include-seen", action="store_true", help="Report courses already in the state file")
    parser.add_argument("--state-days", type=int, default=env_int("EDX_STATE_DAYS", DEFAULT_STATE_DAYS))
    parser.add_argument("--state-file", default=os.environ.get("EDX_STATE_FILE", ""))
    parser.add_argument("--output", default=os.environ.get("EDX_OUTPUT_PATH", "edx-courses.json"))
    parser.add_argument("--max-charge-usd", type=float, default=None)
    parser.add_argument("--github-output", default="")
    parser.add_argument("--endpoint", default=os.environ.get("EDX_ENDPOINT", DEFAULT_ENDPOINT))
    parser.add_argument("--probe", action="store_true", help="Add the X-IE-Probe header for live QA checks")
    parser.add_argument("--dry-run", action="store_true", help="Print the Actor input and exit without a request")
    args = parser.parse_args(argv)

    try:
        payload = build_input(search_urls=args.search_urls, max_results=args.max_results)
        only_new = not args.include_seen
        filters = build_filters(
            keywords=args.keywords,
            exclude_keywords=args.exclude_keywords,
            provider_filter=args.provider_filter,
            level_filter=args.level_filter,
            only_new=only_new,
        )
        if not 1 <= args.state_days <= 3650:
            raise ValueError("state_days must be between 1 and 3650")
        if args.max_charge_usd is not None and args.max_charge_usd <= 0:
            raise ValueError("max_charge_usd must be greater than 0")
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2

    max_charge = args.max_charge_usd or estimate_cost_usd(len(payload["searchUrls"]), payload["maxResults"])
    if args.dry_run:
        print(json.dumps({
            "endpoint": args.endpoint,
            "input": payload,
            "filters": filters,
            "state_file": args.state_file,
            "state_days": args.state_days,
            "max_charge_usd": round(max_charge, 5),
        }, indent=2))
        return 0

    if not args.token:
        print("Set APIFY_TOKEN or pass --token", file=sys.stderr)
        return 2

    try:
        response = request_courses(
            args.endpoint,
            payload,
            args.token,
            probe=args.probe,
            max_charge_usd=max_charge,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    courses = parse_courses(
        response,
        keywords=args.keywords,
        exclude_keywords=args.exclude_keywords,
        provider_filter=args.provider_filter,
        level_filter=args.level_filter,
    )
    if args.state_file and only_new:
        courses, state = apply_seen(courses, load_state(args.state_file), days=args.state_days)
        save_state(args.state_file, state)
    scope = build_scope(payload["maxResults"], filters)
    digest = format_digest(courses, scope)
    output_path = pathlib.Path(args.output)
    if output_path.parent and not output_path.parent.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(courses, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(digest)
    print(f"\nSaved {len(courses)} course rows to {output_path}")
    if args.github_output:
        write_github_output(
            args.github_output,
            {"count": str(len(courses)), "digest": digest, "output_path": str(output_path)},
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
