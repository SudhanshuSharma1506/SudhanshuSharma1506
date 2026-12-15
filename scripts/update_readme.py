#!/usr/bin/env python3
"""Update the RECENT ACTIVITY man-page block in README.md from the GitHub API."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request

USERNAME = os.environ.get("GITHUB_USERNAME", "SudhanshuSharma1506")
ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"

START_MARKER = "<!-- ACTIVITY:START -->"
END_MARKER = "<!-- ACTIVITY:END -->"


def fetch_json(url: str, token: str | None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "manpage-activity-bot",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code >= 500 and attempt == 0:
                continue
            raise


def collect_activity(username: str, token: str | None) -> dict:
    user = fetch_json(f"https://api.github.com/users/{username}", token)
    repos = fetch_json(
        f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=pushed",
        token,
    )
    own_repos = [r for r in repos if not r.get("fork") and r.get("name") != username]

    lang_bytes: Counter[str] = Counter()
    repo_langs: Counter[str] = Counter()
    used_linguist = False
    for r in own_repos:
        lang = r.get("language")
        if lang:
            repo_langs[lang] += 1
        lang_url = r.get("languages_url")
        if lang_url:
            try:
                per_repo_langs = fetch_json(lang_url, token)
                if isinstance(per_repo_langs, dict) and per_repo_langs:
                    used_linguist = True
                    for l_name, count in per_repo_langs.items():
                        lang_bytes[l_name] += int(count)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
                pass

    if used_linguist:
        total_bytes = sum(lang_bytes.values()) or 1
        top_langs = [
            f"{lang.lower()}={(count / total_bytes) * 100:.1f}%"
            for lang, count in lang_bytes.most_common(4)
        ]
    else:
        top_langs = [
            f"{lang.lower()}={count} repos"
            for lang, count in repo_langs.most_common(4)
        ]

    latest_push = "—"
    if own_repos:
        pushed = max((r.get("pushed_at") or "" for r in own_repos), default="")
        if len(pushed) >= 10:
            latest_push = pushed[:10]

    recent_lines: list[str] = []
    try:
        events = fetch_json(f"https://api.github.com/users/{username}/events/public?per_page=30", token)
        if isinstance(events, list):
            for ev in events:
                ev_type = ev.get("type", "")
                repo_name = (ev.get("repo", {}).get("name") or "").split("/")[-1]
                date = (ev.get("created_at") or "")[:10]
                if not date or not repo_name:
                    continue
                if ev_type == "PushEvent":
                    commits = ev.get("payload", {}).get("commits") or []
                    msg = (commits[-1].get("message") or "").splitlines()[0] if commits else "pushed commits"
                    recent_lines.append(f"{date}  push    {repo_name:<22} {msg[:44]}")
                elif ev_type == "CreateEvent":
                    ref_type = ev.get("payload", {}).get("ref_type") or "repo"
                    recent_lines.append(f"{date}  create  {repo_name:<22} {ref_type}")
                elif ev_type == "PullRequestEvent":
                    action = ev.get("payload", {}).get("action") or "updated"
                    recent_lines.append(f"{date}  pr      {repo_name:<22} {action}")
                if len(recent_lines) >= 5:
                    break
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        pass

    if not recent_lines:
        for r in sorted(own_repos, key=lambda x: x.get("pushed_at", ""), reverse=True)[:4]:
            date = (r.get("pushed_at") or "")[:10] or "—"
            r_name = r.get("name", "")
            r_lang = r.get("language") or "Code"
            recent_lines.append(f"{date}  repo    {r_name:<22} {r_lang}")

    return {
        "username": username,
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "followers": int(user.get("followers", 0)),
        "latest_push": latest_push,
        "top_langs": "  ".join(top_langs),
        "recent_lines": recent_lines,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


def format_block(data: dict) -> str:
    lines = [
        f"$ gh stats --user {data['username']}",
        f"repos={data['public_repos']}  followers={data['followers']}  latest_push={data['latest_push']}",
        f"stack: {data['top_langs']}",
        "",
        *data["recent_lines"],
    ]
    return "\n".join(lines)


def update_readme(data: dict) -> None:
    content = README_PATH.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    replacement = f"{START_MARKER}\n```text\n{format_block(data)}\n```\n{END_MARKER}"
    updated, count = pattern.subn(replacement, content, count=1)
    if count != 1:
        raise RuntimeError("Could not find ACTIVITY markers in README.md")

    # Keep footer date aligned with latest sync
    updated = re.sub(
        r"Sudhanshu Sharma\s+\d{4}-\d{2}-\d{2}\s+SUDHANSHU\(1\)",
        f"Sudhanshu Sharma                   {data['updated_at']}                   SUDHANSHU(1)",
        updated,
    )
    README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Update man-page README activity block.")
    parser.add_argument("--username", default=USERNAME)
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        data = collect_activity(args.username, token)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"Failed to fetch GitHub activity for {args.username}: {exc}", file=sys.stderr)
        return 1

    update_readme(data)
    print(f"Updated {README_PATH} for @{args.username}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
