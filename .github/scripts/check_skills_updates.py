#!/usr/bin/env python3
"""Check upstream per-path commits for skills in knowledge/skills-catalog.json."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def build_headers(token=None):
    """Build HTTP headers for GitHub API requests."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "baremetal-crew-update-skills",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(url, token=None, timeout=20):
    """Fetch and decode JSON from url, returning None on HTTP/network error."""
    req = urllib.request.Request(url, headers=build_headers(token), method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
        print(f"Warning: failed to fetch {url}: {exc}", file=sys.stderr)
        return None


def check_url_exists(url, token=None, timeout=20):
    """Return True if url responds with HTTP 200 (HEAD with GET fallback on 405)."""
    headers = {"User-Agent": "baremetal-crew-update-skills"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as exc:
            if exc.code == 405 and method == "HEAD":
                continue
            return False
        except (urllib.error.URLError, OSError):
            return False
    return False


def check_catalog_updates(
    catalog,
    token=None,
    fetch_json_fn=fetch_json,
    check_url_fn=check_url_exists,
):
    """Check each skill's upstream path commits and update SHAs only when ahead."""
    if catalog.get("version") != 2:
        raise ValueError("Expected v2 skills-catalog.json")

    changed = False
    summary_lines = []

    for entry in catalog.get("skills", []):
        repo = entry["repo"]
        name = entry["name"]
        old_sha = entry["commit"]
        skill_path = entry["path"]

        if skill_path == ".":
            commits_url = f"https://api.github.com/repos/{repo}/commits?per_page=1"
        else:
            quoted_path = urllib.parse.quote(skill_path, safe="/")
            commits_url = f"https://api.github.com/repos/{repo}/commits?path={quoted_path}&per_page=1"

        commits = fetch_json_fn(commits_url, token=token)
        if not isinstance(commits, list) or not commits:
            print(f"Skipping {name}: unable to read commits for {repo}:{skill_path}", file=sys.stderr)
            continue

        latest_sha = str(commits[0].get("sha", "")).strip()
        commit_msg = str(commits[0].get("commit", {}).get("message", "")).splitlines()[0] if commits[0].get("commit") else ""
        if not latest_sha or latest_sha == old_sha:
            continue

        compare_url = f"https://api.github.com/repos/{repo}/compare/{old_sha}...{latest_sha}"
        cmp_data = fetch_json_fn(compare_url, token=token)
        if not isinstance(cmp_data, dict):
            print(f"Skipping {name}: unable to compare {old_sha[:7]}...{latest_sha[:7]}", file=sys.stderr)
            continue

        status = cmp_data.get("status")
        if status in ("behind", "identical"):
            print(f"Up-to-date {name}: no commits touched {skill_path} since {old_sha[:7]}")
            continue
        if status != "ahead":
            print(f"Warning: skipping {name}: compare status is '{status}' ({old_sha[:7]}...{latest_sha[:7]})", file=sys.stderr)
            continue

        rel_skill = "SKILL.md" if skill_path == "." else f"{skill_path}/SKILL.md"
        raw_url = f"https://raw.githubusercontent.com/{repo}/{latest_sha}/{rel_skill}"
        if not check_url_fn(raw_url, token=None):
            print(f"Skipping {name}: SKILL.md missing at {latest_sha[:7]}", file=sys.stderr)
            continue

        print(f"Update verified: {name} {old_sha[:7]} -> {latest_sha[:7]}")
        entry["commit"] = latest_sha
        changed = True
        summary_lines.append(
            f"- **{name}** (`{repo}` / `{skill_path}`): `{old_sha[:7]}` -> `{latest_sha[:7]}` — {commit_msg} "
            f"([diff](https://github.com/{repo}/compare/{old_sha[:7]}...{latest_sha[:7]}))"
        )

    return changed, summary_lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check upstream per-path skill updates.")
    parser.add_argument("--catalog", default="knowledge/skills-catalog.json", help="Path to skills-catalog.json")
    parser.add_argument("--summary-out", default=None, help="Optional path to write markdown summary")
    parser.add_argument("--dry-run", action="store_true", help="Do not modify catalog file")
    args = parser.parse_args(argv)

    with open(args.catalog, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or None
    changed, summary_lines = check_catalog_updates(catalog, token=token)

    if changed and not args.dry_run:
        with open(args.catalog, "w", encoding="utf-8") as f:
            json.dump(catalog, f, indent=2)
            f.write("\n")

    if args.summary_out:
        with open(args.summary_out, "w", encoding="utf-8") as f:
            if summary_lines:
                f.write("\n".join(summary_lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
