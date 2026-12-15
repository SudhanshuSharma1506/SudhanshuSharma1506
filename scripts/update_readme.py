#!/usr/bin/env python3
"""Generate a Megumi Fushiguro (Chimera Shadow Garden) isometric repository
skyline SVG and update the RECENT ACTIVITY block in README.md.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "SudhanshuSharma1506")
ROOT = Path(__file__).resolve().parent.parent
README_PATH = ROOT / "README.md"
SVG_PATH = ROOT / "assets" / "shadow-garden.svg"

START_MARKER = "<!-- ACTIVITY:START -->"
END_MARKER = "<!-- ACTIVITY:END -->"

# Cold moonlit shadow palette (Megumi / Ten Shadows)
LANG_ACCENTS = {
    "Java": "#60A5FA",
    "Python": "#2DD4BF",
    "JavaScript": "#93C5FD",
    "HTML": "#818CF8",
    "CSS": "#38BDF8",
    "TypeScript": "#60A5FA",
}


def fetch_json(url: str, token: str | None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ten-shadows-telemetry-bot",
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


def collect_data(username: str, token: str | None) -> dict:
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
        lang_dist = [
            (lang, (count / total_bytes) * 100.0)
            for lang, count in lang_bytes.most_common(4)
        ]
        stack_str = "  ".join(f"{l.lower()}={p:.1f}%" for l, p in lang_dist)
    else:
        total_r = sum(repo_langs.values()) or 1
        lang_dist = [
            (lang, (count / total_r) * 100.0)
            for lang, count in repo_langs.most_common(4)
        ]
        stack_str = "  ".join(f"{l.lower()}={repo_langs[l]} repos" for l, _ in lang_dist)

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
                if len(recent_lines) >= 5:
                    break
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError):
        pass

    if not recent_lines:
        for r in sorted(own_repos, key=lambda x: x.get("pushed_at", ""), reverse=True)[:4]:
            date = (r.get("pushed_at") or "")[:10] or "—"
            recent_lines.append(f"{date}  repo    {r.get('name', ''):<22} {r.get('language') or 'Code'}")

    flagship_names = {"chronogit", "mini-kv-store", "java-rate-limiter", "log-sentinel"}
    ranked = sorted(
        own_repos,
        key=lambda r: (
            1 if r.get("name") in flagship_names else 0,
            int(r.get("stargazers_count", 0)),
            r.get("pushed_at", ""),
            int(r.get("size", 10)),
        ),
        reverse=True,
    )[:9]

    skyline_repos = [
        {
            "name": r.get("name", ""),
            "language": r.get("language") or "Code",
            "size": max(20, int(r.get("size", 50))),
            "stars": int(r.get("stargazers_count", 0)),
        }
        for r in ranked
    ]

    return {
        "username": username,
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "followers": int(user.get("followers", 0)),
        "latest_push": latest_push,
        "lang_dist": lang_dist,
        "stack_str": stack_str,
        "recent_lines": recent_lines,
        "skyline_repos": skyline_repos,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "source": "LIVE GITHUB API",
    }


def fallback_data(username: str) -> dict:
    return {
        "username": username,
        "public_repos": 21,
        "followers": 3,
        "latest_push": "2026-12-15",
        "lang_dist": [("Java", 34.7), ("Python", 26.5), ("HTML", 20.5), ("CSS", 9.2)],
        "stack_str": "java=34.7%  python=26.5%  html=20.5%  css=9.2%",
        "recent_lines": [
            "2026-12-15  repo    mini-kv-store          Java",
            "2026-12-15  repo    log-sentinel           Java",
            "2026-12-15  repo    java-rate-limiter      Java",
            "2026-12-15  repo    chronogit              Python",
        ],
        "skyline_repos": [
            {"name": "mini-kv-store", "language": "Java", "size": 360, "stars": 0},
            {"name": "log-sentinel", "language": "Java", "size": 320, "stars": 0},
            {"name": "java-rate-limiter", "language": "Java", "size": 290, "stars": 0},
            {"name": "chronogit", "language": "Python", "size": 420, "stars": 0},
            {"name": "Intelligent-Intrusion-Detection-System", "language": "Python", "size": 240, "stars": 0},
            {"name": "Dsa-visualizer", "language": "HTML", "size": 190, "stars": 0},
            {"name": "leetcode-java", "language": "Java", "size": 160, "stars": 0},
            {"name": "grade-tracker", "language": "Java", "size": 120, "stars": 0},
            {"name": "portfolio", "language": "CSS", "size": 95, "stars": 0},
        ],
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "source": "LIVE SNAPSHOT",
    }


def iso_project(gx: float, gy: float, gz: float, ox: float, oy: float, scale: float = 28.0) -> tuple[float, float]:
    sx = ox + (gx - gy) * scale * 0.866
    sy = oy + (gx + gy) * scale * 0.5 - gz
    return sx, sy


def render_shadow_monolith(
    gx: float,
    gy: float,
    w: float,
    d: float,
    h: float,
    accent: str,
    highlight: bool,
    ox: float,
    oy: float,
) -> tuple[str, tuple[float, float]]:
    """Render an obsidian-ink isometric monolith emerging from liquid shadow."""
    p00 = iso_project(gx, gy, h, ox, oy)
    p10 = iso_project(gx + w, gy, h, ox, oy)
    p11 = iso_project(gx + w, gy + d, h, ox, oy)
    p01 = iso_project(gx, gy + d, h, ox, oy)

    b10 = iso_project(gx + w, gy, 0, ox, oy)
    b11 = iso_project(gx + w, gy + d, 0, ox, oy)
    b01 = iso_project(gx, gy + d, 0, ox, oy)

    top_fill = "#162032" if highlight else "#0F1521"
    left_fill = "#0A0F1A"
    right_fill = "#05080F"
    stroke_col = accent if highlight else "#1E293B"
    stroke_w = "1.1" if highlight else "0.8"

    top_pts = f"{p00[0]:.1f},{p00[1]:.1f} {p10[0]:.1f},{p10[1]:.1f} {p11[0]:.1f},{p11[1]:.1f} {p01[0]:.1f},{p01[1]:.1f}"
    left_pts = f"{p01[0]:.1f},{p01[1]:.1f} {p11[0]:.1f},{p11[1]:.1f} {b11[0]:.1f},{b11[1]:.1f} {b01[0]:.1f},{b01[1]:.1f}"
    right_pts = f"{p11[0]:.1f},{p11[1]:.1f} {p10[0]:.1f},{p10[1]:.1f} {b10[0]:.1f},{b10[1]:.1f} {b11[0]:.1f},{b11[1]:.1f}"

    # Faint cursed-ink vertical spine line along the front corner
    spine = (
        f'<line x1="{p11[0]:.1f}" y1="{p11[1]:.1f}" x2="{b11[0]:.1f}" y2="{b11[1]:.1f}" '
        f'stroke="{accent if highlight else "#1E293B"}" stroke-opacity="{"0.65" if highlight else "0.4"}" stroke-width="0.9" />'
    )

    roof_edge = ""
    if highlight:
        roof_edge = (
            f'<polyline points="{p01[0]:.1f},{p01[1]:.1f} {p00[0]:.1f},{p00[1]:.1f} {p10[0]:.1f},{p10[1]:.1f}" '
            f'fill="none" stroke="{accent}" stroke-width="1.25" stroke-opacity="0.85" />'
        )

    svg = (
        f"<g>"
        f'<polygon points="{left_pts}" fill="{left_fill}" stroke="#141C2B" stroke-width="0.75" />'
        f'<polygon points="{right_pts}" fill="{right_fill}" stroke="#141C2B" stroke-width="0.75" />'
        f"{spine}"
        f'<polygon points="{top_pts}" fill="{top_fill}" stroke="{stroke_col}" stroke-width="{stroke_w}" />'
        f"{roof_edge}"
        f"</g>"
    )
    roof_center = ((p00[0] + p11[0]) / 2.0, (p00[1] + p11[1]) / 2.0)
    return svg, roof_center


def render_shadow_garden_svg(data: dict) -> str:
    repos = data["skyline_repos"][:9]
    grid_slots = [
        (0.0, 0.0), (1.3, 0.0), (2.6, 0.0),
        (0.0, 1.3), (1.3, 1.3), (2.6, 1.3),
        (0.0, 2.6), (1.3, 2.6), (2.6, 2.6),
    ]
    slot_order = [3, 1, 7, 5, 4, 0, 2, 6, 8]
    placed = []
    max_size = max((r["size"] for r in repos), default=100)
    for idx, repo in enumerate(repos):
        slot_idx = slot_order[idx]
        gx, gy = grid_slots[slot_idx]
        norm = math.log1p(repo["size"]) / math.log1p(max_size)
        height = (56.0 + norm * 58.0) if idx < 4 else (28.0 + norm * 46.0)
        placed.append({
            "gx": gx,
            "gy": gy,
            "height": height,
            "repo": repo,
            "flagship": idx < 4,
            "side": "left" if idx in (0, 2) else "right",
        })

    placed.sort(key=lambda b: (b["gx"] + b["gy"], b["gx"]))
    ox, oy = 450.0, 174.0

    # Ten Shadows sacred-geometry seal etched behind the monoliths (8-fold compass)
    seal_spokes = []
    cx, cy = 450.0, 168.0
    for i in range(8):
        angle = (math.pi / 4.0) * i
        x2 = cx + math.cos(angle) * 116.0
        y2 = cy + math.sin(angle) * 58.0
        seal_spokes.append(
            f'<line x1="{cx}" y1="{cy}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#1E293B" stroke-width="0.8" stroke-opacity="0.55" />'
        )

    prisms = []
    callouts_data = []
    for b in placed:
        accent = LANG_ACCENTS.get(b["repo"]["language"], "#60A5FA")
        svg, roof = render_shadow_monolith(
            b["gx"], b["gy"], 0.9, 0.9, b["height"],
            accent, b["flagship"], ox, oy
        )
        prisms.append(svg)
        if b["flagship"]:
            callouts_data.append((b["repo"]["name"], b["repo"]["language"], accent, roof, b["side"]))

    left_callouts = sorted([c for c in callouts_data if c[4] == "left"], key=lambda c: c[3][1])
    right_callouts = sorted([c for c in callouts_data if c[4] == "right"], key=lambda c: c[3][1])
    callout_svgs = []
    for idx, (name, lang, accent, (rx, ry), _) in enumerate(left_callouts[:2]):
        ty = 98 if idx == 0 else 158
        display_name = name if len(name) <= 18 else name[:17] + "…"
        callout_svgs.append(
            f'<polyline points="{rx:.1f},{ry:.1f} {rx - 26:.1f},{ty} 194,{ty}" fill="none" stroke="#1E293B" stroke-width="1" />'
            f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="2.3" fill="{accent}" />'
            f'<text x="186" y="{ty - 2}" text-anchor="end" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="11" font-weight="700" fill="#E2E8F0">{escape(display_name)}</text>'
            f'<text x="186" y="{ty + 12}" text-anchor="end" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="9.5" fill="#64748B">{escape(lang)}</text>'
        )
    for idx, (name, lang, accent, (rx, ry), _) in enumerate(right_callouts[:2]):
        ty = 98 if idx == 0 else 158
        display_name = name if len(name) <= 18 else name[:17] + "…"
        callout_svgs.append(
            f'<polyline points="{rx:.1f},{ry:.1f} {rx + 26:.1f},{ty} 706,{ty}" fill="none" stroke="#1E293B" stroke-width="1" />'
            f'<circle cx="{rx:.1f}" cy="{ry:.1f}" r="2.3" fill="{accent}" />'
            f'<text x="714" y="{ty - 2}" text-anchor="start" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="11" font-weight="700" fill="#E2E8F0">{escape(display_name)}</text>'
            f'<text x="714" y="{ty + 12}" text-anchor="start" font-family="\'JetBrains Mono\', Consolas, monospace" font-size="9.5" fill="#64748B">{escape(lang)}</text>'
        )

    bar_x, bar_w = 24.0, 852.0
    cur_x = bar_x
    lang_segs = []
    lang_labels = []
    total_pct = sum(p for _, p in data["lang_dist"]) or 100.0
    for idx, (lang, pct) in enumerate(data["lang_dist"]):
        seg_w = (pct / total_pct) * bar_w
        if idx == len(data["lang_dist"]) - 1:
            seg_w = (bar_x + bar_w) - cur_x
        col = LANG_ACCENTS.get(lang, "#64748B")
        lang_segs.append(f'<rect x="{cur_x:.1f}" y="280" width="{max(seg_w, 2.0):.1f}" height="3.5" fill="{col}" />')
        cur_x += seg_w
        lang_labels.append(f"{lang} {pct:.1f}%")

    lang_summary = "  ·  ".join(lang_labels)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 304" width="900" height="304" role="img" aria-label="Ten Shadows — Chimera Shadow Garden Repository Skyline">
  <defs>
    <radialGradient id="abyssGlow" cx="50%" cy="56%" r="54%">
      <stop offset="0%" stop-color="#1E3A8A" stop-opacity="0.22" />
      <stop offset="55%" stop-color="#0F172A" stop-opacity="0.12" />
      <stop offset="100%" stop-color="#05070B" stop-opacity="0" />
    </radialGradient>
    <linearGradient id="inkPool" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#080C14" stop-opacity="0" />
      <stop offset="100%" stop-color="#020305" stop-opacity="0.96" />
    </linearGradient>
    <clipPath id="clip">
      <rect width="900" height="304" rx="10" ry="10" />
    </clipPath>
    <clipPath id="barClip">
      <rect x="24" y="280" width="852" height="3.5" rx="1.75" ry="1.75" />
    </clipPath>
  </defs>

  <style>
    @keyframes ripple {{
      0%, 100% {{ opacity: 0.28; }}
      50%      {{ opacity: 0.62; }}
    }}
    .ink-ripple {{ animation: ripple 5.5s ease-in-out infinite; }}
  </style>

  <g clip-path="url(#clip)">
    <rect width="900" height="304" fill="#06080E" />
    <rect width="900" height="304" fill="url(#abyssGlow)" />

    <!-- Header Strip -->
    <text x="24" y="30" font-family="'Segoe UI', Inter, system-ui, sans-serif" font-size="13.5" font-weight="700" letter-spacing="0.4" fill="#E2E8F0">SUDHANSHU SHARMA</text>
    <text x="196" y="30" font-family="'JetBrains Mono', Consolas, monospace" font-size="10.5" fill="#64748B">領域展開 · 嵌合暗翳庭</text>
    <text x="876" y="30" text-anchor="end" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" fill="#64748B">TEN SHADOWS  ·  {data['public_repos']} SYSTEMS  ·  {escape(data['updated_at'])}</text>
    <line x1="24" y1="44" x2="876" y2="44" stroke="#1E293B" stroke-width="0.9" />

    <!-- Sacred Shadow Seal & Ink Ripple Rings -->
    <ellipse cx="450" cy="212" rx="164" ry="44" fill="#030509" stroke="#1E293B" stroke-width="1" />
    <ellipse cx="450" cy="212" rx="126" ry="34" fill="none" stroke="#38BDF8" stroke-opacity="0.22" stroke-width="0.9" class="ink-ripple" />
    <ellipse cx="450" cy="168" rx="116" ry="58" fill="none" stroke="#1E293B" stroke-width="0.8" stroke-dasharray="4 6" />
    {"".join(seal_spokes)}

    <!-- Liquid Shadow Waves -->
    <path d="M 160,248 Q 280,224 380,244 T 580,240 T 760,248 L 760,270 L 160,270 Z" fill="#04060B" opacity="0.85" />
    <path d="M 210,252 Q 330,236 450,250 T 690,252" fill="none" stroke="#38BDF8" stroke-opacity="0.18" stroke-width="1" />

    <!-- Isometric Obsidian Monoliths -->
    {"".join(prisms)}
    {"".join(callout_svgs)}

    <!-- Bottom Ink Gradient & Telemetry -->
    <rect x="0" y="242" width="900" height="62" fill="url(#inkPool)" />
    <text x="24" y="270" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" fill="#94A3B8">{escape(lang_summary)}</text>
    <text x="876" y="270" text-anchor="end" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" fill="#475569">@{escape(data['username'])} · latest push {escape(data['latest_push'])}</text>
    <rect x="24" y="280" width="852" height="3.5" rx="1.75" ry="1.75" fill="#111827" />
    <g clip-path="url(#barClip)">
      {"".join(lang_segs)}
    </g>

    <rect x="0.5" y="0.5" width="899" height="303" rx="10" ry="10" fill="none" stroke="#1E293B" stroke-width="1" />
  </g>
</svg>
"""


def format_activity_block(data: dict) -> str:
    lines = [
        f"$ summon --telemetry {data['username']}",
        f"systems={data['public_repos']}  followers={data['followers']}  latest_push={data['latest_push']}",
        f"stack: {data['stack_str']}",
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
    replacement = f"{START_MARKER}\n```text\n{format_activity_block(data)}\n```\n{END_MARKER}"
    updated, count = pattern.subn(replacement, content, count=1)
    if count != 1:
        raise RuntimeError("Could not find ACTIVITY markers in README.md")

    updated = re.sub(
        r"Sudhanshu Sharma\s+\d{4}-\d{2}-\d{2}\s+TEN SHADOWS",
        f"Sudhanshu Sharma                   {data['updated_at']}                   TEN SHADOWS",
        updated,
    )
    README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Update Chimera Shadow Garden SVG and README.")
    parser.add_argument("--username", default=USERNAME)
    parser.add_argument("--allow-fallback", action="store_true")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        data = collect_data(args.username, token)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
        if not args.allow_fallback:
            print(f"Failed to fetch GitHub data for {args.username}: {exc}", file=sys.stderr)
            return 1
        print(f"GitHub API unavailable ({exc}); using seeded snapshot.", file=sys.stderr)
        data = fallback_data(args.username)

    SVG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SVG_PATH.write_text(render_shadow_garden_svg(data), encoding="utf-8")
    update_readme(data)
    print(f"Updated {SVG_PATH} and {README_PATH} ({data['source']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
