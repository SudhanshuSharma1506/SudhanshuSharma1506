#!/usr/bin/env python3
"""Generate a self-hosted Spider-Verse Cyber HUD GitHub telemetry SVG.

Fetches live user, repository, and GitHub Linguist language byte counts from
the GitHub REST API (using GITHUB_TOKEN when present) and renders
assets/spiderman-telemetry.svg.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "SudhanshuSharma1506")
ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = ROOT / "assets" / "spiderman-telemetry.svg"

LANG_COLORS = {
    "Java": "#ff1e56",
    "Python": "#00f0ff",
    "JavaScript": "#ffbe0b",
    "HTML": "#c77dff",
    "CSS": "#4ade80",
    "Shell": "#38bdf8",
    "PowerShell": "#60a5fa",
    "TypeScript": "#3b82f6",
}
DEFAULT_LANG_COLORS = ["#00f0ff", "#ff1e56", "#ffbe0b", "#c77dff", "#4ade80"]


def fetch_json(url: str, token: str | None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "spiderverse-telemetry-bot",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def collect_live_stats(username: str, token: str | None) -> dict:
    user = fetch_json(f"https://api.github.com/users/{username}", token)
    repos = fetch_json(
        f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&sort=pushed",
        token,
    )
    own_repos = [r for r in repos if not r.get("fork") and r.get("name") != username]

    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in own_repos)
    lang_bytes: Counter[str] = Counter()

    for r in own_repos:
        lang_url = r.get("languages_url")
        if lang_url:
            try:
                per_repo_langs = fetch_json(lang_url, token)
                if isinstance(per_repo_langs, dict):
                    for lang, count in per_repo_langs.items():
                        lang_bytes[lang] += int(count)
                    continue
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
                pass
        lang = r.get("language")
        if lang:
            lang_bytes[lang] += max(1, int(r.get("size", 1)))

    top_repos = sorted(
        own_repos,
        key=lambda r: (int(r.get("stargazers_count", 0)), r.get("pushed_at", "")),
        reverse=True,
    )[:4]

    latest_push = "—"
    if own_repos:
        pushed = max((r.get("pushed_at") or "" for r in own_repos), default="")
        if len(pushed) >= 10:
            latest_push = pushed[:10]

    return {
        "username": username,
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "followers": int(user.get("followers", 0)),
        "total_stars": total_stars,
        "total_forks": total_forks,
        "latest_push": latest_push,
        "languages": lang_bytes,
        "top_repos": [
            {
                "name": r.get("name", ""),
                "language": r.get("language") or "Code",
                "stars": int(r.get("stargazers_count", 0)),
            }
            for r in top_repos
        ],
        "source": "LIVE GITHUB API",
    }


def fallback_stats(username: str) -> dict:
    return {
        "username": username,
        "public_repos": 8,
        "followers": 0,
        "total_stars": 0,
        "total_forks": 0,
        "latest_push": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "languages": Counter({"Java": 62000, "Python": 28000, "JavaScript": 9000, "CSS": 5000, "HTML": 4000}),
        "top_repos": [
            {"name": "chronogit", "language": "Python", "stars": 0},
            {"name": "mini-kv-store", "language": "Java", "stars": 0},
            {"name": "java-rate-limiter", "language": "Java", "stars": 0},
            {"name": "log-sentinel", "language": "Java", "stars": 0},
        ],
        "source": "WORKSPACE SEEDED",
    }


def render_svg(stats: dict) -> str:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lang_weights: Counter[str] = stats["languages"]
    total_weight = sum(lang_weights.values()) or 1
    top_langs = lang_weights.most_common(5)
    primary_lang = top_langs[0][0].upper() if top_langs else "JAVA"

    bar_x = 28.0
    bar_width = 844.0
    bar_segments = []
    legend_items = []
    cur_x = bar_x
    for idx, (lang, weight) in enumerate(top_langs):
        pct = (weight / total_weight) * 100.0
        seg_w = (weight / total_weight) * bar_width
        if idx == len(top_langs) - 1:
            seg_w = (bar_x + bar_width) - cur_x
        color = LANG_COLORS.get(lang, DEFAULT_LANG_COLORS[idx % len(DEFAULT_LANG_COLORS)])
        bar_segments.append(
            f'<rect x="{cur_x:.2f}" y="156" width="{max(seg_w, 2.0):.2f}" height="10" fill="{color}" />'
        )
        cur_x += seg_w

        lx = 28 + idx * 168
        legend_items.append(
            f'<g transform="translate({lx}, 182)">'
            f'<circle cx="5" cy="-3.5" r="4" fill="{color}" />'
            f'<text x="15" y="0" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="10.5" fill="#e2e8f0">'
            f'{escape(lang)} <tspan fill="#94a3b8">{pct:.1f}%</tspan></text>'
            f"</g>"
        )

    repo_pills = []
    for idx, repo in enumerate(stats["top_repos"][:4]):
        px = 28 + idx * 214
        r_name = repo["name"]
        if len(r_name) > 17:
            r_name = r_name[:16] + "…"
        r_lang = repo["language"]
        r_color = LANG_COLORS.get(r_lang, "#00f0ff")
        repo_pills.append(
            f'<g transform="translate({px}, 202)">'
            f'<rect width="202" height="30" rx="6" fill="#0a0e21" stroke="#1e293b" stroke-width="1" />'
            f'<circle cx="13" cy="15" r="3.5" fill="{r_color}" />'
            f'<text x="23" y="18.5" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="10" font-weight="700" fill="#f8fafc">{escape(r_name)}</text>'
            f'<text x="192" y="18.5" text-anchor="end" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="9.5" fill="#ffbe0b">★ {repo["stars"]}</text>'
            f"</g>"
        )

    third_kpi = ("TOTAL STARS", str(stats["total_stars"]), "#ffbe0b")
    if stats["total_stars"] == 0:
        third_kpi = ("LATEST PUSH", stats["latest_push"], "#ffbe0b")

    kpis = [
        ("PUBLIC REPOS", str(stats["public_repos"]), "#00f0ff"),
        ("PRIMARY STACK", primary_lang, "#ff1e56"),
        third_kpi,
        ("FOLLOWERS", str(stats["followers"]), "#4ade80"),
    ]
    kpi_cards = []
    for idx, (label, val, accent) in enumerate(kpis):
        kx = 28 + idx * 214
        font_sz = "20" if len(val) > 6 else "25"
        kpi_cards.append(
            f'<g transform="translate({kx}, 62)">'
            f'<rect width="202" height="68" rx="8" fill="#0a0e21" stroke="#1e293b" stroke-width="1.1" />'
            f'<path d="M 0,14 L 0,8 Q 0,0 8,0 L 22,0" fill="none" stroke="{accent}" stroke-width="2" />'
            f'<text x="14" y="24" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="9.5" font-weight="700" fill="#94a3b8" letter-spacing="1">{label}</text>'
            f'<text x="14" y="52" font-family="\'Segoe UI\', system-ui, sans-serif" font-size="{font_sz}" font-weight="800" fill="{accent}">{escape(val)}</text>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 250" width="900" height="250" role="img" aria-label="GitHub Live Telemetry HUD">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050611" />
      <stop offset="55%" stop-color="#0e0920" />
      <stop offset="100%" stop-color="#17071a" />
    </linearGradient>
    <pattern id="halftone" width="16" height="16" patternUnits="userSpaceOnUse">
      <circle cx="4" cy="4" r="1.1" fill="#ff1e56" fill-opacity="0.1" />
      <circle cx="12" cy="12" r="0.9" fill="#00f0ff" fill-opacity="0.09" />
    </pattern>
    <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">
      <path d="M 28 0 L 0 0 0 28" fill="none" stroke="#00f0ff" stroke-width="0.5" stroke-opacity="0.06" />
    </pattern>
    <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="2" result="b" />
      <feMerge>
        <feMergeNode in="b" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
    <clipPath id="frameClip">
      <rect x="0" y="0" width="900" height="250" rx="14" ry="14" />
    </clipPath>
    <clipPath id="barClip">
      <rect x="28" y="156" width="844" height="10" rx="5" ry="5" />
    </clipPath>
  </defs>

  <style>
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 0.45; }}
      50%      {{ opacity: 1; }}
    }}
    .live-dot {{ animation: pulseDot 2s ease-in-out infinite; }}
  </style>

  <g clip-path="url(#frameClip)">
    <rect width="900" height="250" fill="url(#bg)" />
    <rect width="900" height="250" fill="url(#grid)" />
    <rect width="900" height="250" fill="url(#halftone)" />

    <circle cx="34" cy="30" r="4" fill="#4ade80" class="live-dot" filter="url(#glow)" />
    <text x="48" y="34" font-family="'JetBrains Mono', Consolas, monospace" font-size="11.5" font-weight="700" fill="#00f0ff" letter-spacing="1.4">GITHUB TELEMETRY // @{escape(stats["username"].upper())}</text>
    <text x="872" y="34" text-anchor="end" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" fill="#94a3b8">{escape(stats["source"])} • {escape(now_str)}</text>
    <line x1="28" y1="46" x2="872" y2="46" stroke="#ffffff" stroke-opacity="0.1" stroke-width="1" />

    {"".join(kpi_cards)}

    <text x="28" y="148" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" font-weight="700" fill="#94a3b8" letter-spacing="1.1">CODEBASE LANGUAGE TELEMETRY (BY BYTES)</text>
    <rect x="28" y="156" width="844" height="10" rx="5" ry="5" fill="#0a0e21" />
    <g clip-path="url(#barClip)">
      {"".join(bar_segments)}
    </g>

    {"".join(legend_items)}
    {"".join(repo_pills)}

    <rect x="1" y="1" width="898" height="248" rx="14" ry="14" fill="none" stroke="#ffffff" stroke-opacity="0.12" stroke-width="1.2" />
  </g>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Spider-Verse GitHub telemetry SVG.")
    parser.add_argument("--username", default=USERNAME)
    parser.add_argument("--allow-fallback", action="store_true", help="Fallback to seeded data if GitHub API is unreachable.")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        stats = collect_live_stats(args.username, token)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        if not args.allow_fallback:
            print(f"Failed to fetch GitHub telemetry for {args.username}: {exc}", file=sys.stderr)
            return 1
        print(f"GitHub API unavailable ({exc}); generating seeded telemetry preview.", file=sys.stderr)
        stats = fallback_stats(args.username)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_svg(stats), encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} ({stats['source']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
