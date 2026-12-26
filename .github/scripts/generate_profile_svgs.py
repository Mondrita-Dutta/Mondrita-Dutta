#!/usr/bin/env python3
"""Generate dark-gradient 3D contribution city + stats and empty-day-eating fish SVGs."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

USERNAME = os.environ.get("GITHUB_USERNAME", "Mondrita-Dutta")
REPO_ROOT = Path(__file__).resolve().parents[2]
ASSETS_DIR = REPO_ROOT / "assets"

LANG_COLORS = {
    "JavaScript": "#f7df1e",
    "TypeScript": "#3178c6",
    "Python": "#38bdf8",
    "C++": "#f472b6",
    "C": "#60a5fa",
    "Jupyter Notebook": "#fb923c",
    "HTML": "#f97316",
    "CSS": "#38bdf8",
    "Solidity": "#a78bfa",
    "Rust": "#fb7185",
}
IGNORED_LANGS = {"Makefile", "DTrace", "Shell", "Dockerfile"}


def http_get(url: str, accept: str = "text/html,application/json") -> str:
    headers = {
        "User-Agent": "Mondrita-Dutta-Profile-Generator",
        "Accept": accept,
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8")


def fetch_contributions(username: str) -> Tuple[List[List[dict]], int]:
    """Fetch and parse GitHub's contribution calendar grid (cols x 7 rows)."""
    html = http_get(f"https://github.com/users/{username}/contributions")

    # Parse tooltip text mapped by component id
    tooltip_counts: Dict[str, int] = {}
    for for_id, text in re.findall(
        r'<tool-tip[^>]*for="([^"]+)"[^>]*>(.*?)</tool-tip>', html, re.S
    ):
        m = re.match(r"\s*(\d+|No)\s+contribution", text.strip())
        if m:
            tooltip_counts[for_id] = 0 if m.group(1) == "No" else int(m.group(1))

    # Parse all day cells
    cells: Dict[Tuple[int, int], dict] = {}
    max_col = 0
    for tag in re.findall(r'<td[^>]*ContributionCalendar-day[^>]*>', html):
        id_m = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', tag)
        date_m = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        level_m = re.search(r'data-level="(\d)"', tag)
        if not (id_m and date_m and level_m):
            continue
        row = int(id_m.group(1))
        col = int(id_m.group(2))
        comp_id = f"contribution-day-component-{row}-{col}"
        count = tooltip_counts.get(comp_id, 0)
        level = int(level_m.group(1))
        if level > 0 and count == 0:
            count = level
        max_col = max(max_col, col)
        cells[(col, row)] = {
            "date": date_m.group(1),
            "level": level,
            "count": count,
            "col": col,
            "row": row,
        }

    total_m = re.search(r"<h2[^>]*>(.*?)</h2>", html, re.S)
    total_contribs = sum(c["count"] for c in cells.values())
    if total_m:
        num_m = re.search(r"([\d,]+)\s+contribution", re.sub(r"<[^>]+>", "", total_m.group(1)))
        if num_m:
            total_contribs = int(num_m.group(1).replace(",", ""))

    grid: List[List[dict]] = []
    for col in range(max_col + 1):
        col_days: List[dict] = []
        for row in range(7):
            if (col, row) in cells:
                col_days.append(cells[(col, row)])
            else:
                col_days.append(
                    {"date": "", "level": -1, "count": 0, "col": col, "row": row}
                )
        grid.append(col_days)
    return grid, total_contribs


def fetch_profile_stats(username: str) -> dict:
    """Fetch public profile & repository metrics from GitHub REST API."""
    user = json.loads(http_get(f"https://api.github.com/users/{username}", "application/vnd.github+json"))
    repos = json.loads(
        http_get(f"https://api.github.com/users/{username}/repos?per_page=100", "application/vnd.github+json")
    )

    own_repos = [r for r in repos if not r.get("fork")]
    stars = sum(r.get("stargazers_count", 0) for r in repos)
    lang_bytes: Dict[str, int] = {}
    for r in own_repos:
        lang_url = r.get("languages_url")
        if not lang_url:
            continue
        try:
            langs = json.loads(http_get(lang_url, "application/vnd.github+json"))
            for k, v in langs.items():
                if k not in IGNORED_LANGS:
                    lang_bytes[k] = lang_bytes.get(k, 0) + v
        except Exception:
            pass

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
    top_langs_pct = [(k, round(v * 100 / total_bytes, 1)) for k, v in top_langs]

    return {
        "name": user.get("name") or username,
        "public_repos": user.get("public_repos", len(repos)),
        "own_repos": len(own_repos),
        "followers": user.get("followers", 0),
        "stars": stars,
        "top_langs": top_langs_pct,
    }


def compute_calendar_metrics(grid: List[List[dict]]) -> dict:
    all_days = [d for col in grid for d in col if d["level"] >= 0]
    all_days.sort(key=lambda d: d["date"])

    active_days = sum(1 for d in all_days if d["level"] > 0)
    empty_days = sum(1 for d in all_days if d["level"] == 0)

    longest_streak = 0
    curr = 0
    prev_dt = None
    for d in all_days:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        if d["level"] > 0:
            if prev_dt and (dt - prev_dt) == timedelta(days=1):
                curr += 1
            else:
                curr = 1
            longest_streak = max(longest_streak, curr)
        else:
            curr = 0
        prev_dt = dt

    # Current streak up to latest day (allow today to be 0 if yesterday was active)
    current_streak = 0
    for idx in range(len(all_days) - 1, -1, -1):
        if all_days[idx]["level"] > 0:
            current_streak += 1
        elif idx == len(all_days) - 1:
            continue
        else:
            break

    peak_day = max(all_days, key=lambda d: d["count"], default={"count": 0, "date": ""})
    return {
        "active_days": active_days,
        "empty_days": empty_days,
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "peak_count": peak_day["count"],
        "peak_date": peak_day["date"],
    }


def iso_project(col: float, row: float, height: float, ox: float, oy: float) -> Tuple[float, float]:
    """Project (col, row, height) into 2D isometric coordinates."""
    dx_c, dy_c = 7.6, 3.8
    dx_r, dy_r = -13.0, 6.5
    x = ox + col * dx_c + row * dx_r
    y = oy + col * dy_c + row * dy_r - height
    return round(x, 2), round(y, 2)


def tower_palette(level: int) -> Tuple[str, str, str]:
    """Return (top, left, right) face colors for an isometric skyscraper."""
    palettes = {
        0: ("#172033", "#111827", "#0c1220"),
        1: ("#38bdf8", "#0284c7", "#0369a1"),
        2: ("#60a5fa", "#2563eb", "#1d4ed8"),
        3: ("#a78bfa", "#7c3aed", "#5b21b6"),
        4: ("#f472b6", "#c026d3", "#86198f"),
    }
    return palettes.get(level, palettes[0])


def generate_city_svg(grid: List[List[dict]], total_contribs: int, cal: dict, stats: dict) -> str:
    cols = len(grid)
    ox, oy = 428.0, 148.0
    max_count = max((d["count"] for col in grid for d in col), default=1) or 1

    # Subtle twinkling stars in the upper night sky
    stars = [
        (360, 38, 1.3, "0s"), (430, 24, 1.0, "1.1s"), (510, 46, 1.6, "0.4s"),
        (600, 28, 1.1, "1.8s"), (695, 44, 1.5, "0.7s"), (775, 25, 1.2, "2.2s"),
        (845, 52, 1.4, "0.9s"), (865, 92, 1.0, "1.5s"), (385, 84, 1.1, "2.5s"),
        (650, 74, 1.2, "1.3s"), (740, 88, 1.0, "0.2s"),
    ]
    star_elems = "\n".join(
        f'  <circle cx="{sx}" cy="{sy}" r="{sr}" fill="#cbd5e1" class="star" style="animation-delay:{sd};" />'
        for sx, sy, sr, sd in stars
    )

    # Build isometric base platform & city blocks back-to-front
    city_parts: List[str] = []
    # Base shadow diamond
    b0 = iso_project(-0.4, -0.4, -4, ox, oy)
    b1 = iso_project(cols - 0.3, -0.4, -4, ox, oy)
    b2 = iso_project(cols - 0.3, 6.6, -4, ox, oy)
    b3 = iso_project(-0.4, 6.6, -4, ox, oy)
    city_parts.append(
        f'  <polygon points="{b0[0]},{b0[1]} {b1[0]},{b1[1]} {b2[0]},{b2[1]} {b3[0]},{b3[1]}" '
        f'fill="#090e1c" stroke="#312e81" stroke-width="1.2" opacity="0.95" />'
    )

    w_c = 0.78
    w_r = 0.78
    for col in range(cols):
        for row in range(7):
            day = grid[col][row]
            if day["level"] < 0:
                continue
            level = day["level"]
            count = day["count"]

            if level == 0:
                h = 2.5
            else:
                # Non-linear scaling so mid-level buildings form a rich skyline while peak towers soar
                norm = (count / max_count) ** 0.68
                h = 10.0 + norm * 96.0

            top_col, left_col, right_col = tower_palette(level)

            # 4 corners at top (z = h) and bottom (z = 0)
            p_n = iso_project(col, row, h, ox, oy)
            p_e = iso_project(col + w_c, row, h, ox, oy)
            p_s = iso_project(col + w_c, row + w_r, h, ox, oy)
            p_w = iso_project(col, row + w_r, h, ox, oy)

            b_e = iso_project(col + w_c, row, 0, ox, oy)
            b_s = iso_project(col + w_c, row + w_r, 0, ox, oy)
            b_w = iso_project(col, row + w_r, 0, ox, oy)

            # Left visible face (west-south) & Right visible face (south-east)
            city_parts.append(
                f'  <polygon points="{p_w[0]},{p_w[1]} {p_s[0]},{p_s[1]} {b_s[0]},{b_s[1]} {b_w[0]},{b_w[1]}" fill="{left_col}" />'
            )
            city_parts.append(
                f'  <polygon points="{p_s[0]},{p_s[1]} {p_e[0]},{p_e[1]} {b_e[0]},{b_e[1]} {b_s[0]},{b_s[1]}" fill="{right_col}" />'
            )
            city_parts.append(
                f'  <polygon points="{p_n[0]},{p_n[1]} {p_e[0]},{p_e[1]} {p_s[0]},{p_s[1]} {p_w[0]},{p_w[1]}" fill="{top_col}" />'
            )

            # Add lit skyscraper window specks on tall towers
            if h >= 32:
                floors = min(5, int(h // 16))
                for fl in range(1, floors + 1):
                    wz = h - fl * 13.0
                    if wz < 4:
                        continue
                    wl = iso_project(col + 0.35, row + w_r, wz, ox, oy)
                    wr = iso_project(col + w_c, row + 0.35, wz, ox, oy)
                    city_parts.append(
                        f'  <circle cx="{wl[0]}" cy="{wl[1]}" r="0.9" fill="#fef08a" opacity="0.85" />'
                    )
                    city_parts.append(
                        f'  <circle cx="{wr[0]}" cy="{wr[1]}" r="0.9" fill="#e0f2fe" opacity="0.75" />'
                    )

            # Glowing spire beacon on peak skyscrapers (top 5% days)
            if count >= max(15, int(max_count * 0.55)):
                cx_t = round((p_n[0] + p_s[0]) / 2, 2)
                cy_t = round((p_n[1] + p_s[1]) / 2, 2)
                city_parts.append(
                    f'  <line x1="{cx_t}" y1="{cy_t}" x2="{cx_t}" y2="{cy_t - 9}" stroke="#f9a8d4" stroke-width="1" />'
                )
                city_parts.append(
                    f'  <circle cx="{cx_t}" cy="{cy_t - 10}" r="1.8" fill="#f472b6" class="beacon" />'
                )

    city_svg = "\n".join(city_parts)

    # Language bar inside the Stats HUD
    bar_x, bar_y, bar_w = 46, 336, 250
    cursor = bar_x
    lang_rects: List[str] = []
    lang_labels: List[str] = []
    for idx, (lang, pct) in enumerate(stats["top_langs"]):
        seg_w = max(4.0, bar_w * (pct / 100.0))
        color = LANG_COLORS.get(lang, "#94a3b8")
        lang_rects.append(
            f'  <rect x="{round(cursor, 2)}" y="{bar_y}" width="{round(seg_w, 2)}" height="8" fill="{color}" />'
        )
        cursor += seg_w
        lx = 46 + (idx % 2) * 130
        ly = 360 + (idx // 2) * 18
        short_lang = "Jupyter" if lang == "Jupyter Notebook" else lang
        lang_labels.append(
            f'  <circle cx="{lx + 4}" cy="{ly - 4}" r="3.5" fill="{color}" />'
            f'<text x="{lx + 12}" y="{ly}" fill="#cbd5e1" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">{short_lang} {pct}%</text>'
        )

    peak_label = f'{cal["peak_count"]} on {cal["peak_date"][5:]}' if cal["peak_date"] else str(cal["peak_count"])

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="440" viewBox="0 0 900 440" role="img" aria-label="3D Contribution City and Stats for {USERNAME}">
  <defs>
    <linearGradient id="skyGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050814" />
      <stop offset="50%" stop-color="#0f172a" />
      <stop offset="100%" stop-color="#1e1b4b" />
    </linearGradient>
    <linearGradient id="panelGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b1120" stop-opacity="0.92" />
      <stop offset="100%" stop-color="#17153b" stop-opacity="0.88" />
    </linearGradient>
    <radialGradient id="cityGlow" cx="68%" cy="52%" r="42%">
      <stop offset="0%" stop-color="#6366f1" stop-opacity="0.28" />
      <stop offset="55%" stop-color="#0ea5e9" stop-opacity="0.10" />
      <stop offset="100%" stop-color="#050814" stop-opacity="0" />
    </radialGradient>
    <clipPath id="langBarClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="8" rx="4" />
    </clipPath>
  </defs>
  <style>
    @keyframes twinkle {{
      0%, 100% {{ opacity: 0.25; }}
      50% {{ opacity: 0.95; }}
    }}
    @keyframes pulseBeacon {{
      0%, 100% {{ opacity: 0.45; r: 1.5; }}
      50% {{ opacity: 1; r: 2.6; }}
    }}
    .star {{ animation: twinkle 3.6s ease-in-out infinite; }}
    .beacon {{ animation: pulseBeacon 2s ease-in-out infinite; }}
  </style>

  <!-- Outer Dark Gradient Container -->
  <rect x="1" y="1" width="898" height="438" rx="16" fill="url(#skyGrad)" stroke="#312e81" stroke-width="1.5" />
  <rect x="1" y="1" width="898" height="438" rx="16" fill="url(#cityGlow)" />

  <!-- Night Sky Stars -->
{star_elems}

  <!-- Subtle Horizon Label -->
  <text x="872" y="34" text-anchor="end" fill="#64748b" font-size="11" font-family="Segoe UI, Ubuntu, sans-serif" letter-spacing="1.5">ISOMETRIC CONTRIBUTION SKYLINE · LAST 52 WEEKS</text>

  <!-- 3D Isometric Contribution City -->
{city_svg}

  <!-- Left Dark Gradient Stats HUD Panel -->
  <rect x="26" y="26" width="290" height="388" rx="14" fill="url(#panelGrad)" stroke="#334155" stroke-width="1.2" />
  <text x="46" y="58" fill="#70a5fd" font-size="17" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif" letter-spacing="0.6">3D CONTRIBUTION CITY</text>
  <text x="46" y="78" fill="#94a3b8" font-size="12" font-family="Segoe UI, Ubuntu, sans-serif">@{USERNAME} · {stats["name"]}</text>
  <rect x="46" y="92" width="250" height="1" fill="#312e81" />

  <!-- 2x2 Stat Cards -->
  <rect x="46" y="108" width="118" height="62" rx="10" fill="#0f172a" stroke="#1e293b" />
  <text x="58" y="136" fill="#38bdf8" font-size="22" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">{total_contribs}</text>
  <text x="58" y="156" fill="#94a3b8" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">12-Mo Contribs</text>

  <rect x="178" y="108" width="118" height="62" rx="10" fill="#0f172a" stroke="#1e293b" />
  <text x="190" y="136" fill="#a78bfa" font-size="22" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">{cal["active_days"]}</text>
  <text x="190" y="156" fill="#94a3b8" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Active Days</text>

  <rect x="46" y="182" width="118" height="62" rx="10" fill="#0f172a" stroke="#1e293b" />
  <text x="58" y="210" fill="#f472b6" font-size="22" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">{cal["longest_streak"]}d</text>
  <text x="58" y="230" fill="#94a3b8" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Longest Streak</text>

  <rect x="178" y="182" width="118" height="62" rx="10" fill="#0f172a" stroke="#1e293b" />
  <text x="190" y="210" fill="#34d399" font-size="22" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">{stats["own_repos"]}</text>
  <text x="190" y="230" fill="#94a3b8" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Original Repos</text>

  <!-- Peak Tower Callout -->
  <rect x="46" y="258" width="250" height="44" rx="10" fill="#0f172a" stroke="#312e81" />
  <text x="58" y="277" fill="#cbd5e1" font-size="11" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">Tallest Tower (Peak Day)</text>
  <text x="58" y="293" fill="#f472b6" font-size="12" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">{peak_label} commits</text>

  <!-- Language Footprint -->
  <text x="46" y="326" fill="#94a3b8" font-size="11" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">CODE FOOTPRINT</text>
  <g clip-path="url(#langBarClip)">
{chr(10).join(lang_rects)}
  </g>
{chr(10).join(lang_labels)}
</svg>
'''


def generate_fish_svg(grid: List[List[dict]], cal: dict) -> str:
    cols = len(grid)
    cell = 11.2
    gap = 3.4
    pitch = cell + gap
    grid_w = (cols - 1) * pitch + cell
    grid_x = round((900 - grid_w) / 2, 2)
    grid_y = 74.0

    # Animation timing: 7 rows * 3.1s = 21.7s, loop reset at 24.0s
    total_dur = 24.0
    row_sweep = 3.0
    row_step = 3.1

    active_colors = {
        1: ("#5c267d", "#a855f7"),
        2: ("#b45309", "#f59e0b"),
        3: ("#d97706", "#fbbf24"),
        4: ("#f59e0b", "#eef2f7"),
    }

    cell_elems: List[str] = []
    for col in range(cols):
        for row in range(7):
            day = grid[col][row]
            if day["level"] < 0:
                continue
            x = round(grid_x + col * pitch, 2)
            y = round(grid_y + row * pitch, 2)

            if day["level"] > 0:
                fill, glow = active_colors.get(day["level"], ("#0284c7", "#38bdf8"))
                cell_elems.append(
                    f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.6" fill="{fill}" stroke="{glow}" stroke-width="0.6" />'
                )
            else:
                # Empty day (level == 0): eaten at exact moment fish passes (col, row)
                progress = (col / max(1, cols - 1)) if (row % 2 == 0) else ((cols - 1 - col) / max(1, cols - 1))
                t_eat = row * row_step + progress * row_sweep
                k_pre = max(0.001, round((t_eat - 0.08) / total_dur, 4))
                k_gone = min(0.92, round((t_eat + 0.05) / total_dur, 4))
                if k_gone <= k_pre:
                    k_gone = round(k_pre + 0.002, 4)
                cell_elems.append(
                    f'  <rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.6" fill="#221233" stroke="#3b1d54" stroke-width="0.5">'
                    f'<animate attributeName="opacity" values="1;1;0;0;1;1" keyTimes="0;{k_pre};{k_gone};0.955;0.992;1" dur="{total_dur}s" repeatCount="indefinite" />'
                    f'</rect>'
                )

    # Build serpentine fish trajectory coordinates & exact arc-length keyPoints
    left_x = round(grid_x + cell / 2, 2)
    right_x = round(grid_x + grid_w - cell / 2, 2)

    raw_points: List[Tuple[float, float]] = []
    key_times: List[str] = []
    flip_values: List[str] = []
    flip_times: List[str] = []

    for r in range(7):
        ry = round(grid_y + r * pitch + cell / 2, 2)
        t_start = r * row_step
        t_end = t_start + row_sweep
        if r % 2 == 0:
            sx, ex = left_x, right_x
            scale_val = "1 1"
        else:
            sx, ex = right_x, left_x
            scale_val = "-1 1"

        raw_points.append((sx, ry))
        key_times.append(str(round(t_start / total_dur, 4)))
        raw_points.append((ex, ry))
        key_times.append(str(round(t_end / total_dur, 4)))

        flip_values.append(scale_val)
        flip_times.append(str(round(t_start / total_dur, 4)))

    # Return loop to row 0 start during reset window (21.7s -> 24.0s)
    r0_y = round(grid_y + cell / 2, 2)
    raw_points.append((left_x, r0_y))
    key_times.append("1")
    flip_values.append("1 1")
    flip_times.append("0.91")

    # Compute exact normalized cumulative path lengths for keyPoints
    cum_lens = [0.0]
    for i in range(1, len(raw_points)):
        dx = raw_points[i][0] - raw_points[i - 1][0]
        dy = raw_points[i][1] - raw_points[i - 1][1]
        cum_lens.append(cum_lens[-1] + (dx * dx + dy * dy) ** 0.5)
    total_len = cum_lens[-1] or 1.0
    kp_str = ";".join(str(round(d / total_len, 5)) for d in cum_lens)

    poly_path = "M " + " L ".join(f"{x},{y}" for x, y in raw_points)
    kt_str = ";".join(key_times)
    flip_vals_str = ";".join(flip_values)
    flip_times_str = ";".join(flip_times)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="248" viewBox="0 0 900 248" role="img" aria-label="Animated fish eating only empty days on {USERNAME} contribution graph">
  <defs>
    <linearGradient id="oceanGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0e0714" />
      <stop offset="55%" stop-color="#1c0c2b" />
      <stop offset="100%" stop-color="#2e1240" />
    </linearGradient>
    <linearGradient id="fishBody" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#e2e8f0" />
      <stop offset="45%" stop-color="#fcd34d" />
      <stop offset="100%" stop-color="#f59e0b" />
    </linearGradient>
  </defs>
  <style>
    @keyframes bubbleFloat {{
      0% {{ transform: translateY(0px); opacity: 0.7; }}
      100% {{ transform: translateY(-28px); opacity: 0; }}
    }}
    .bubble {{ animation: bubbleFloat 3.4s ease-in infinite; }}
  </style>

  <!-- Dark Gradient Aubergine Panel -->
  <rect x="1" y="1" width="898" height="246" rx="16" fill="url(#oceanGrad)" stroke="#4a1d66" stroke-width="1.5" />

  <!-- Header HUD -->
  <text x="28" y="36" fill="#fbbf24" font-size="16" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif" letter-spacing="0.6">EMPTY-DAY HUNTER</text>
  <text x="28" y="54" fill="#cbd5e1" font-size="11.5" font-family="Segoe UI, Ubuntu, sans-serif">Swims across the calendar &amp; eats only 0-commit days — active contribution days stay untouched</text>

  <!-- Counters -->
  <rect x="598" y="20" width="134" height="28" rx="8" fill="#160a22" stroke="#f59e0b" stroke-width="1" />
  <text x="665" y="38" text-anchor="middle" fill="#fcd34d" font-size="11" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">Active Preserved: {cal["active_days"]}</text>

  <rect x="742" y="20" width="130" height="28" rx="8" fill="#160a22" stroke="#cbd5e1" stroke-width="1" />
  <text x="807" y="38" text-anchor="middle" fill="#eef2f7" font-size="11" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">Empty Eaten: {cal["empty_days"]}</text>

  <!-- Subtle Ambient Bubbles -->
  <circle cx="110" cy="215" r="2.2" fill="#e2e8f0" class="bubble" />
  <circle cx="320" cy="220" r="1.8" fill="#fbbf24" class="bubble" style="animation-delay:1.1s;" />
  <circle cx="560" cy="218" r="2.4" fill="#cbd5e1" class="bubble" style="animation-delay:2.0s;" />
  <circle cx="790" cy="214" r="1.9" fill="#f59e0b" class="bubble" style="animation-delay:0.6s;" />

  <!-- Contribution Grid -->
{chr(10).join(cell_elems)}

  <!-- Animated Marigold & Ice-Silver Fish -->
  <g>
    <animateMotion path="{poly_path}" keyPoints="{kp_str}" keyTimes="{kt_str}" calcMode="linear" dur="{total_dur}s" repeatCount="indefinite" />
    <g>
      <animateTransform attributeName="transform" type="scale" values="{flip_vals_str}" keyTimes="{flip_times_str}" calcMode="discrete" dur="{total_dur}s" repeatCount="indefinite" />
      <!-- Tail Fin (wags) -->
      <polygon points="-10,0 -18,-6 -16,0 -18,6" fill="#d97706">
        <animateTransform attributeName="transform" type="rotate" values="-14 -10 0; 14 -10 0; -14 -10 0" dur="0.45s" repeatCount="indefinite" />
      </polygon>
      <!-- Dorsal Fin -->
      <polygon points="-4,-5 2,-10 5,-4" fill="#cbd5e1" />
      <!-- Main Body -->
      <ellipse cx="0" cy="0" rx="10.5" ry="6.8" fill="url(#fishBody)" />
      <!-- Chomping Mouth Wedge -->
      <polygon points="10.5,0 4,-3.5 4,3.5" fill="#160a22">
        <animate attributeName="points" values="10.5,0 4,-3.8 4,3.8; 10.5,0 5,-0.6 5,0.6; 10.5,0 4,-3.8 4,3.8" dur="0.4s" repeatCount="indefinite" />
      </polygon>
      <!-- Glowing Eye -->
      <circle cx="4.5" cy="-2.4" r="1.6" fill="#eef2f7" />
      <circle cx="5.0" cy="-2.4" r="0.8" fill="#0e0714" />
    </g>
  </g>

  <!-- Bottom Legend -->
  <rect x="28" y="206" width="10" height="10" rx="2.2" fill="#221233" stroke="#3b1d54" stroke-width="0.6" />
  <text x="44" y="215" fill="#cbd5e1" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Empty Day (eaten)</text>

  <rect x="165" y="206" width="10" height="10" rx="2.2" fill="#5c267d" />
  <rect x="179" y="206" width="10" height="10" rx="2.2" fill="#b45309" />
  <rect x="193" y="206" width="10" height="10" rx="2.2" fill="#d97706" />
  <rect x="207" y="206" width="10" height="10" rx="2.2" fill="#f59e0b" />
  <text x="224" y="215" fill="#eef2f7" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Active Contributions (untouched)</text>

  <text x="872" y="215" text-anchor="end" fill="#94a3b8" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">Auto-synced daily via GitHub Actions</text>
</svg>
'''


def generate_activity_graph_svg(grid: List[List[dict]]) -> str:
    """Generate a smooth Marigold spline Contribution Graph over the last 31 days."""
    all_days = sorted((d for col in grid for d in col if d["level"] >= 0), key=lambda d: d["date"])
    recent = all_days[-31:] if len(all_days) >= 31 else all_days
    if not recent:
        recent = [{"date": "2026-12-26", "count": 0, "level": 0}]

    w, h = 900, 310
    pad_l, pad_r, pad_t, pad_b = 76, 36, 68, 56
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    y_zero = pad_t + plot_h

    max_val = max(d["count"] for d in recent)
    y_max = max(5, ((max_val + 1) // 2) * 2 if max_val > 5 else 6)
    n = len(recent)
    step_x = plot_w / max(1, n - 1)

    pts: List[Tuple[float, float, dict]] = []
    for i, d in enumerate(recent):
        px = round(pad_l + i * step_x, 2)
        py = round(y_zero - (d["count"] / y_max) * plot_h, 2)
        pts.append((px, py, d))

    # Horizontal gridlines & Y ticks
    ticks = 5 if y_max <= 10 else 5
    grid_lines: List[str] = []
    for t in range(ticks + 1):
        val = round((y_max / ticks) * t)
        gy = round(y_zero - (val / y_max) * plot_h, 2)
        grid_lines.append(
            f'  <line x1="{pad_l}" y1="{gy}" x2="{w - pad_r}" y2="{gy}" stroke="#3b1854" stroke-width="0.9" opacity="0.65" />'
        )
        grid_lines.append(
            f'  <text x="{pad_l - 12}" y="{gy + 4}" text-anchor="end" fill="#cbd5e1" font-size="11" font-family="Segoe UI, Ubuntu, sans-serif">{val}</text>'
        )

    # Vertical gridlines & Day labels
    for i, (px, _, d) in enumerate(pts):
        grid_lines.append(
            f'  <line x1="{px}" y1="{pad_t}" x2="{px}" y2="{y_zero}" stroke="#3b1854" stroke-width="0.8" opacity="0.45" />'
        )
        day_num = d["date"][-2:].lstrip("0") or "0"
        grid_lines.append(
            f'  <text x="{px}" y="{y_zero + 20}" text-anchor="middle" fill="#cbd5e1" font-size="10.5" font-family="Segoe UI, Ubuntu, sans-serif">{day_num}</text>'
        )

    # Smooth Catmull-Rom -> Cubic Bezier spline clamped to [pad_t, y_zero]
    coords = [(px, py) for px, py, _ in pts]
    if len(coords) == 1:
        line_d = f"M {coords[0][0]},{coords[0][1]}"
    else:
        segs = [f"M {coords[0][0]},{coords[0][1]}"]
        for i in range(len(coords) - 1):
            p0 = coords[i - 1] if i > 0 else coords[i]
            p1 = coords[i]
            p2 = coords[i + 1]
            p3 = coords[i + 2] if i + 2 < len(coords) else coords[i + 1]

            c1x = round(p1[0] + (p2[0] - p0[0]) / 6.0, 2)
            c1y = round(max(pad_t, min(y_zero, p1[1] + (p2[1] - p0[1]) / 6.0)), 2)
            c2x = round(p2[0] - (p3[0] - p1[0]) / 6.0, 2)
            c2y = round(max(pad_t, min(y_zero, p2[1] - (p3[1] - p1[1]) / 6.0)), 2)
            segs.append(f"C {c1x},{c1y} {c2x},{c2y} {p2[0]},{p2[1]}")
        line_d = " ".join(segs)

    area_d = f"{line_d} L {coords[-1][0]},{y_zero} L {coords[0][0]},{y_zero} Z"

    # Data point dots
    dots: List[str] = []
    peak_idx = max(range(len(pts)), key=lambda i: pts[i][2]["count"])
    for i, (px, py, d) in enumerate(pts):
        if i == peak_idx and d["count"] > 0:
            dots.append(
                f'  <circle cx="{px}" cy="{py}" r="5" fill="#fde68a" stroke="#f59e0b" stroke-width="2" class="peakDot" />'
            )
        else:
            r_dot = "3.4" if d["count"] > 0 else "2.5"
            fill_dot = "#fde68a" if d["count"] > 0 else "#f59e0b"
            dots.append(
                f'  <circle cx="{px}" cy="{py}" r="{r_dot}" fill="{fill_dot}" stroke="#b45309" stroke-width="1" />'
            )

    total_31 = sum(d["count"] for d in recent)

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="310" viewBox="0 0 900 310" role="img" aria-label="{USERNAME} Contribution Activity Graph in Marigold">
  <defs>
    <linearGradient id="agBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0e0714" />
      <stop offset="55%" stop-color="#1c0c2b" />
      <stop offset="100%" stop-color="#2e1240" />
    </linearGradient>
    <linearGradient id="agArea" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#fbbf24" stop-opacity="0.42" />
      <stop offset="65%" stop-color="#f59e0b" stop-opacity="0.12" />
      <stop offset="100%" stop-color="#0e0714" stop-opacity="0" />
    </linearGradient>
    <linearGradient id="agStroke" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#d97706" />
      <stop offset="50%" stop-color="#fbbf24" />
      <stop offset="100%" stop-color="#fde68a" />
    </linearGradient>
    <filter id="marigoldGlow" x="-10%" y="-20%" width="120%" height="140%">
      <feGaussianBlur stdDeviation="3.2" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  </defs>
  <style>
    @keyframes drawLine {{
      from {{ stroke-dashoffset: 1600; }}
      to {{ stroke-dashoffset: 0; }}
    }}
    @keyframes peakPulse {{
      0%, 100% {{ r: 4.5; opacity: 0.9; }}
      50% {{ r: 6.5; opacity: 1; }}
    }}
    .agLine {{
      stroke-dasharray: 1600;
      animation: drawLine 2.4s ease-out forwards;
    }}
    .peakDot {{ animation: peakPulse 2.4s ease-in-out infinite; }}
  </style>

  <!-- Dark Aubergine Gradient Frame -->
  <rect x="1" y="1" width="898" height="308" rx="16" fill="url(#agBg)" stroke="#4a1d66" stroke-width="1.5" />

  <!-- Title & Pill -->
  <text x="450" y="34" text-anchor="middle" fill="#fbbf24" font-size="18" font-weight="700" font-family="Segoe UI, Ubuntu, sans-serif">Mondrita&apos;s Contribution Graph</text>
  <text x="450" y="52" text-anchor="middle" fill="#cbd5e1" font-size="11.5" font-family="Segoe UI, Ubuntu, sans-serif">Last {n} Days · {total_31} Contributions</text>

  <!-- Grid & Axis Ticks -->
{chr(10).join(grid_lines)}

  <!-- Axis Labels -->
  <text x="24" y="{pad_t + plot_h / 2}" text-anchor="middle" transform="rotate(-90 24 {pad_t + plot_h / 2})" fill="#fbbf24" font-size="11.5" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">Contributions</text>
  <text x="{pad_l + plot_w / 2}" y="{h - 14}" text-anchor="middle" fill="#fbbf24" font-size="11.5" font-weight="600" font-family="Segoe UI, Ubuntu, sans-serif">Days</text>

  <!-- Area & Glowing Marigold Spline -->
  <path d="{area_d}" fill="url(#agArea)" />
  <path d="{line_d}" fill="none" stroke="#f59e0b" stroke-width="5.5" stroke-linecap="round" opacity="0.28" filter="url(#marigoldGlow)" />
  <path d="{line_d}" fill="none" stroke="url(#agStroke)" stroke-width="2.8" stroke-linecap="round" class="agLine" />

  <!-- Data Points -->
{chr(10).join(dots)}
</svg>
'''


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    grid, total_contribs = fetch_contributions(USERNAME)
    cal = compute_calendar_metrics(grid)

    fish_svg = generate_fish_svg(grid, cal)
    activity_svg = generate_activity_graph_svg(grid)
    (ASSETS_DIR / "fish-empty-days.svg").write_text(fish_svg, encoding="utf-8")
    (ASSETS_DIR / "contrib-activity-graph.svg").write_text(activity_svg, encoding="utf-8")
    print(
        f"Generated SVGs for {USERNAME}: "
        f"contribs={total_contribs}, active={cal['active_days']}, empty={cal['empty_days']}"
    )


if __name__ == "__main__":
    main()
