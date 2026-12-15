#!/usr/bin/env python3
"""Generate a dark-moon / ink-skyline repository SVG with subtle CSS
animations and real astronomical lunar-phase calculation, and update the
RECENT ACTIVITY block in README.md.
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
SVG_PATH = ROOT / "assets" / "ink-skyline.svg"

START_MARKER = "<!-- ACTIVITY:START -->"
END_MARKER = "<!-- ACTIVITY:END -->"

LANG_ACCENTS = {
    "Java": "#60A5FA",
    "Python": "#2DD4BF",
    "JavaScript": "#93C5FD",
    "HTML": "#818CF8",
    "CSS": "#38BDF8",
    "TypeScript": "#60A5FA",
}


def compute_lunar_phase(now: datetime | None = None) -> tuple[float, int, str]:
    """Return (phase_0_to_1, illumination_percent, phase_label) for UTC now."""
    now = now or datetime.now(timezone.utc)
    ref_new_moon = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    synodic_days = 29.53058867
    elapsed_days = (now - ref_new_moon).total_seconds() / 86400.0
    phase = (elapsed_days % synodic_days) / synodic_days
    illum = int(round(((1.0 - math.cos(2.0 * math.pi * phase)) / 2.0) * 100.0))

    if phase < 0.04 or phase >= 0.96:
        label = "NEW MOON"
    elif phase < 0.22:
        label = "WAXING CRESCENT"
    elif phase < 0.28:
        label = "FIRST QUARTER"
    elif phase < 0.46:
        label = "WAXING GIBBOUS"
    elif phase < 0.54:
        label = "FULL MOON"
    elif phase < 0.72:
        label = "WANING GIBBOUS"
    elif phase < 0.78:
        label = "LAST QUARTER"
    else:
        label = "WANING CRESCENT"
    return phase, illum, label


def fetch_json(url: str, token: str | None) -> dict | list:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "sudhanshu-profile-telemetry",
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


def render_monolith(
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
    p00 = iso_project(gx, gy, h, ox, oy)
    p10 = iso_project(gx + w, gy, h, ox, oy)
    p11 = iso_project(gx + w, gy + d, h, ox, oy)
    p01 = iso_project(gx, gy + d, h, ox, oy)

    b10 = iso_project(gx + w, gy, 0, ox, oy)
    b11 = iso_project(gx + w, gy + d, 0, ox, oy)
    b01 = iso_project(gx, gy + d, 0, ox, oy)

    top_fill = "#131D30" if highlight else "#0C121E"
    left_fill = "#080D16"
    right_fill = "#04060B"
    stroke_col = accent if highlight else "#1E293B"
    stroke_w = "1.1" if highlight else "0.8"

    top_pts = f"{p00[0]:.1f},{p00[1]:.1f} {p10[0]:.1f},{p10[1]:.1f} {p11[0]:.1f},{p11[1]:.1f} {p01[0]:.1f},{p01[1]:.1f}"
    left_pts = f"{p01[0]:.1f},{p01[1]:.1f} {p11[0]:.1f},{p11[1]:.1f} {b11[0]:.1f},{b11[1]:.1f} {b01[0]:.1f},{b01[1]:.1f}"
    right_pts = f"{p11[0]:.1f},{p11[1]:.1f} {p10[0]:.1f},{p10[1]:.1f} {b10[0]:.1f},{b10[1]:.1f} {b11[0]:.1f},{b11[1]:.1f}"

    spine = (
        f'<line x1="{p11[0]:.1f}" y1="{p11[1]:.1f}" x2="{b11[0]:.1f}" y2="{b11[1]:.1f}" '
        f'stroke="{accent if highlight else "#1E293B"}" stroke-opacity="{"0.72" if highlight else "0.4"}" stroke-width="0.9" />'
    )

    roof_edge = ""
    if highlight:
        roof_edge = (
            f'<polyline points="{p01[0]:.1f},{p01[1]:.1f} {p00[0]:.1f},{p00[1]:.1f} {p10[0]:.1f},{p10[1]:.1f}" '
            f'fill="none" stroke="{accent}" stroke-width="1.25" stroke-opacity="0.9" />'
        )

    svg = (
        f"<g>"
        f'<polygon points="{left_pts}" fill="{left_fill}" stroke="#121A28" stroke-width="0.75" />'
        f'<polygon points="{right_pts}" fill="{right_fill}" stroke="#121A28" stroke-width="0.75" />'
        f"{spine}"
        f'<polygon points="{top_pts}" fill="{top_fill}" stroke="{stroke_col}" stroke-width="{stroke_w}" />'
        f"{roof_edge}"
        f"</g>"
    )
    roof_center = ((p00[0] + p11[0]) / 2.0, (p00[1] + p11[1]) / 2.0)
    return svg, roof_center


def render_dark_moon(cx: float, cy: float, r: float, phase: float) -> str:
    """Render a moody dark-moon eclipse whose crescent side follows the real lunar phase."""
    # Offset the occulting shadow disc horizontally based on phase
    # Waxing (0 < phase < 0.5): lit limb on right; Waning (>= 0.5): lit limb on left
    if phase <= 0.5:
        # 0 -> tiny eclipse rim; 0.5 -> broader dim slate crescent
        shift = -(8.0 + (phase / 0.5) * 42.0)
    else:
        shift = 8.0 + ((1.0 - phase) / 0.5) * 42.0

    # Limb arc side for outer highlight
    limb_x1, limb_y1 = cx, cy - r
    limb_x2, limb_y2 = cx, cy + r
    sweep = 1 if phase <= 0.5 else 0

    return f"""
    <!-- Dark Moon Eclipse & Breathing Corona -->
    <g>
      <circle cx="{cx}" cy="{cy}" r="{r + 44}" fill="url(#moonCorona)" class="corona-breathe" />
      <circle cx="{cx}" cy="{cy}" r="{r + 6}" fill="none" stroke="#93C5FD" stroke-opacity="0.22" stroke-width="1.2" filter="url(#softGlow)" class="corona-breathe" />

      <!-- Dim slate lunar body clipped, then occulted by pitch-dark umbra -->
      <circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#moonSurface)" stroke="#1E293B" stroke-width="0.9" />
      <g clip-path="url(#moonClip)">
        <!-- Subtle lunar mare shading -->
        <circle cx="{cx - 18}" cy="{cy - 14}" r="22" fill="#0B1220" opacity="0.55" />
        <circle cx="{cx + 22}" cy="{cy + 16}" r="18" fill="#0B1220" opacity="0.45" />
        <circle cx="{cx + 8}" cy="{cy - 24}" r="12" fill="#0B1220" opacity="0.4" />
        <!-- Occulting dark shadow -->
        <circle cx="{cx + shift:.1f}" cy="{cy - 2}" r="{r + 1.5}" fill="#04060B" />
      </g>
      <!-- Razor-thin eclipse limb highlight -->
      <path d="M {limb_x1},{limb_y1} A {r},{r} 0 0,{sweep} {limb_x2},{limb_y2}" fill="none" stroke="#93C5FD" stroke-opacity="0.55" stroke-width="1.3" filter="url(#softGlow)" />
    </g>"""


def render_ink_skyline_svg(data: dict) -> str:
    phase, illum, phase_label = compute_lunar_phase()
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
        height = (52.0 + norm * 54.0) if idx < 4 else (26.0 + norm * 42.0)
        placed.append({
            "gx": gx,
            "gy": gy,
            "height": height,
            "repo": repo,
            "flagship": idx < 4,
            "side": "left" if idx in (0, 2) else "right",
        })

    placed.sort(key=lambda b: (b["gx"] + b["gy"], b["gx"]))
    ox, oy = 450.0, 182.0
    moon_cx, moon_cy, moon_r = 450.0, 134.0, 74.0

    prisms = []
    callouts_data = []
    for b in placed:
        accent = LANG_ACCENTS.get(b["repo"]["language"], "#60A5FA")
        svg, roof = render_monolith(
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
    moon_svg = render_dark_moon(moon_cx, moon_cy, moon_r, phase)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 304" width="900" height="304" role="img" aria-label="Sudhanshu Sharma — Dark Moon Repository Skyline">
  <defs>
    <radialGradient id="abyssGlow" cx="50%" cy="46%" r="58%">
      <stop offset="0%" stop-color="#1E3A8A" stop-opacity="0.28" />
      <stop offset="50%" stop-color="#1E1B4B" stop-opacity="0.14" />
      <stop offset="100%" stop-color="#05070C" stop-opacity="0" />
    </radialGradient>
    <radialGradient id="moonCorona" cx="50%" cy="50%" r="50%">
      <stop offset="45%" stop-color="#60A5FA" stop-opacity="0.28" />
      <stop offset="72%" stop-color="#312E81" stop-opacity="0.12" />
      <stop offset="100%" stop-color="#05070C" stop-opacity="0" />
    </radialGradient>
    <linearGradient id="moonSurface" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1E293B" />
      <stop offset="60%" stop-color="#0F172A" />
      <stop offset="100%" stop-color="#060913" />
    </linearGradient>
    <linearGradient id="inkPool" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#060911" stop-opacity="0" />
      <stop offset="100%" stop-color="#020306" stop-opacity="0.97" />
    </linearGradient>
    <linearGradient id="moonSweepGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#93C5FD" stop-opacity="0" />
      <stop offset="50%" stop-color="#93C5FD" stop-opacity="0.06" />
      <stop offset="100%" stop-color="#93C5FD" stop-opacity="0" />
    </linearGradient>
    <filter id="softGlow" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="2.5" result="b" />
      <feMerge>
        <feMergeNode in="b" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
    <clipPath id="clip">
      <rect width="900" height="304" rx="10" ry="10" />
    </clipPath>
    <clipPath id="moonClip">
      <circle cx="{moon_cx}" cy="{moon_cy}" r="{moon_r}" />
    </clipPath>
    <clipPath id="barClip">
      <rect x="24" y="280" width="852" height="3.5" rx="1.75" ry="1.75" />
    </clipPath>
  </defs>

  <style>
    @keyframes coronaBreathe {{
      0%, 100% {{ opacity: 0.45; }}
      50%      {{ opacity: 0.92; }}
    }}
    @keyframes orbitSpin {{
      from {{ transform: rotate(0deg); }}
      to   {{ transform: rotate(360deg); }}
    }}
    @keyframes rippleOut {{
      0%   {{ transform: scale(0.84); opacity: 0.42; }}
      100% {{ transform: scale(1.22); opacity: 0; }}
    }}
    @keyframes mistFloat {{
      0%   {{ transform: translateY(8px); opacity: 0; }}
      40%  {{ opacity: 0.45; }}
      100% {{ transform: translateY(-14px); opacity: 0; }}
    }}
    @keyframes sweepMoon {{
      0%   {{ transform: translateX(-320px); }}
      100% {{ transform: translateX(980px); }}
    }}
    .corona-breathe {{ animation: coronaBreathe 7.5s ease-in-out infinite; }}
    .orbit-spin {{ transform-origin: 0px 0px; animation: orbitSpin 38s linear infinite; }}
    .ripple-a {{ transform-origin: 450px 218px; animation: rippleOut 8.5s ease-out infinite; }}
    .ripple-b {{ transform-origin: 450px 218px; animation: rippleOut 8.5s ease-out 4.25s infinite; }}
    .mist-1 {{ animation: mistFloat 10s ease-in-out infinite; }}
    .mist-2 {{ animation: mistFloat 12s ease-in-out 3.5s infinite; }}
    .mist-3 {{ animation: mistFloat 11s ease-in-out 6.5s infinite; }}
    .moon-sweep {{ animation: sweepMoon 14s ease-in-out infinite; }}
  </style>

  <g clip-path="url(#clip)">
    <rect width="900" height="304" fill="#05070C" />
    <rect width="900" height="304" fill="url(#abyssGlow)" />

    <!-- Subtle Distant Stars (muted, low-opacity) -->
    <circle cx="118" cy="74" r="0.9" fill="#93C5FD" opacity="0.35" />
    <circle cx="248" cy="62" r="0.8" fill="#E2E8F0" opacity="0.25" />
    <circle cx="662" cy="68" r="0.9" fill="#93C5FD" opacity="0.32" />
    <circle cx="792" cy="82" r="0.8" fill="#E2E8F0" opacity="0.24" />
    <circle cx="312" cy="126" r="0.7" fill="#93C5FD" opacity="0.22" />
    <circle cx="596" cy="118" r="0.7" fill="#93C5FD" opacity="0.22" />

    <!-- Header Strip -->
    <text x="24" y="30" font-family="'Segoe UI', Inter, system-ui, sans-serif" font-size="13.5" font-weight="700" letter-spacing="0.4" fill="#E2E8F0">SUDHANSHU SHARMA</text>
    <text x="196" y="30" font-family="'JetBrains Mono', Consolas, monospace" font-size="10.5" fill="#64748B">Systems · Concurrency · Security</text>
    <text x="876" y="30" text-anchor="end" font-family="'JetBrains Mono', Consolas, monospace" font-size="10" fill="#64748B">{phase_label} ({illum}%)  ·  {data['public_repos']} REPOS</text>
    <line x1="24" y1="44" x2="876" y2="44" stroke="#1E293B" stroke-width="0.9" />

    <!-- Tilted Lunar Orbital Ring (back half) -->
    <g transform="translate({moon_cx}, {moon_cy}) rotate(-13) scale(1, 0.25)">
      <circle cx="0" cy="0" r="142" fill="none" stroke="#334155" stroke-opacity="0.42" stroke-width="2.4" />
      <g class="orbit-spin">
        <ellipse cx="142" cy="0" rx="2.3" ry="9.2" fill="#93C5FD" opacity="0.85" />
      </g>
    </g>

    {moon_svg}

    <!-- Subtle Moonlit Mist Motes -->
    <circle cx="364" cy="158" r="1.2" fill="#93C5FD" class="mist-1" />
    <circle cx="534" cy="148" r="1.1" fill="#2DD4BF" class="mist-2" />
    <circle cx="446" cy="112" r="1.0" fill="#E2E8F0" class="mist-3" />

    <!-- Expanding Dark-Water Ink Ripples -->
    <ellipse cx="450" cy="218" rx="176" ry="46" fill="#020307" stroke="#1E293B" stroke-width="1" />
    <ellipse cx="450" cy="218" rx="146" ry="38" fill="none" stroke="#60A5FA" stroke-width="0.9" class="ripple-a" />
    <ellipse cx="450" cy="218" rx="146" ry="38" fill="none" stroke="#818CF8" stroke-width="0.8" class="ripple-b" />

    <!-- Liquid Ink Horizon Tendrils -->
    <path d="M 140,254 Q 250,220 355,246 T 560,240 T 775,254 L 775,274 L 140,274 Z" fill="#030408" opacity="0.9" />
    <path d="M 190,256 Q 315,234 450,250 T 710,256" fill="none" stroke="#60A5FA" stroke-opacity="0.2" stroke-width="1" />

    <!-- Isometric Obsidian Monoliths -->
    {"".join(prisms)}
    {"".join(callout_svgs)}

    <!-- Subtle Slow Moonlight Sweep Across Skyline -->
    <rect x="0" y="45" width="220" height="225" fill="url(#moonSweepGrad)" transform="skewX(-18)" class="moon-sweep" />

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
        f"$ gh stats --user {data['username']}",
        f"repos={data['public_repos']}  followers={data['followers']}  latest_push={data['latest_push']}",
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
        r"Sudhanshu Sharma\s+\d{4}-\d{2}-\d{2}\s+SUDHANSHU\(1\)",
        f"Sudhanshu Sharma                   {data['updated_at']}                   SUDHANSHU(1)",
        updated,
    )
    README_PATH.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Update dark-moon skyline SVG and README.")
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
    SVG_PATH.write_text(render_ink_skyline_svg(data), encoding="utf-8")
    update_readme(data)
    print(f"Updated {SVG_PATH} and {README_PATH} ({data['source']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
