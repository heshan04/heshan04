"""Render dynamic GitHub profile SVGs (activity, insights, languages).

Python 3.10+, zero external dependencies.
Usage:
    python3 .github/profile.py              # Fetch live data via GitHub GraphQL API
    python3 .github/profile.py --placeholder # Render waiting-state SVGs locally
"""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

QUERY = """
query Profile($name: String!) {
  user(login: $name) {
    followers { totalCount }
    repositories(privacy: PUBLIC, ownerAffiliations: [OWNER], first: 100, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalPullRequestContributions
      totalIssueContributions
      totalCommitContributions
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

FONT_SANS = 'Arial, Helvetica, sans-serif'
FONT_MONO = "Consolas, 'Liberation Mono', monospace"

CARD_BG = '#0c0c11'
PANEL_BG = '#12121a'
BORDER = '#252531'
TEXT_MAIN = '#fafafa'
TEXT_MUTED = '#b0b0c0'
TEXT_DIM = '#7a7a8e'
CRIMSON = '#ff5060'
CRIMSON_DARK = '#d0060d'

HEATMAP_PALETTE = ['#1b1b24', '#5c1423', '#9e1326', '#df243d', '#ff7580']
WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
DEFAULT_LANG_COLORS = [
    '#ff5060', '#ff8577', '#e02d44', '#c9c9d6', '#8f8fa3', '#5f5f73'
]


def fetch() -> dict:
    body = {'query': QUERY, 'variables': {'name': os.environ['PROFILE_USER']}}
    request = Request(
        'https://api.github.com/graphql',
        json.dumps(body).encode('utf-8'),
        {
            'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
            'User-Agent': 'uziok-profile',
            'Content-Type': 'application/json',
        },
    )
    with urlopen(request, timeout=30) as result:
        data = json.load(result)
    if data.get('errors') or not data.get('data', {}).get('user'):
        raise RuntimeError(data.get('errors') or 'GitHub user not found')

    user = data['data']['user']
    cc = user['contributionsCollection']
    weeks = cc['contributionCalendar']['weeks']
    counts = {
        date.fromisoformat(d['date']): d['contributionCount']
        for week in weeks
        for d in week['contributionDays']
    }
    today = datetime.now(timezone.utc).date()
    if not counts or max(counts) < today - timedelta(days=1):
        raise ValueError('Missing or outdated contribution calendar')

    repo_nodes = user['repositories']['nodes'] or []
    stars = sum(repo.get('stargazerCount', 0) for repo in repo_nodes)

    lang_totals: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    for repo in repo_nodes:
        edges = (repo.get('languages') or {}).get('edges') or []
        for edge in edges:
            size = edge.get('size', 0)
            node = edge.get('node') or {}
            name = node.get('name')
            if name and size > 0:
                lang_totals[name] += size
                if node.get('color'):
                    lang_colors[name] = node['color']

    return {
        'counts': counts,
        'repos': user['repositories']['totalCount'],
        'followers': user['followers']['totalCount'],
        'stars': stars,
        'prs': cc['totalPullRequestContributions'],
        'issues': cc['totalIssueContributions'],
        'commits': cc['totalCommitContributions'],
        'lang_totals': dict(lang_totals),
        'lang_colors': lang_colors,
        'end': min(today, max(counts)),
    }


def streaks(days: list[int]) -> tuple[int, int]:
    """Allow the current day to be unfinished. Cap both streaks at 364 days."""
    current = best = 0
    for value in days[:-1]:
        current = current + 1 if value else 0
        best = max(best, current)
    if days and days[-1]:
        current += 1
    return current, max(current, best)


def render_activity(data: dict | None = None) -> str:
    ready = data is not None
    if ready:
        counts = data['counts']
        end: date = data['end']
        start = end - timedelta(days=363)
        dates = [start + timedelta(days=i) for i in range(364)]
        days = [counts.get(d, 0) for d in dates]
        current, best = streaks(days)
        active_days = sum(1 for v in days if v > 0)
        peak_day = max(days)
        metrics = (sum(days), data['repos'], current, best)
        caption = f"52 weeks ending {end.strftime('%d %b %Y')} UTC"
    else:
        dates = []
        days = [0] * 364
        active_days = 0
        peak_day = 0
        metrics = ('—', '—', '—', '—')
        caption = 'Waiting for the first GitHub Actions run'

    labels = ('Contributions', 'Public repos', 'Current streak', 'Best streak')
    desc = ', '.join(f'{k} {v}' for k, v in zip(labels, metrics))

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="936" height="354" viewBox="0 0 936 354" role="img" aria-label="GitHub activity heatmap">',
        f'<title>{escape(desc)}. {escape(caption)}</title>',
        '<defs>',
        '  <linearGradient id="accentLine" x1="0" y1="0" x2="1" y2="0">',
        '    <stop offset="0%" stop-color="#d0060d" stop-opacity="0"/>',
        '    <stop offset="50%" stop-color="#ff5060" stop-opacity="0.9"/>',
        '    <stop offset="100%" stop-color="#d0060d" stop-opacity="0"/>',
        '  </linearGradient>',
        '  <style>',
        '    .pulse { transform-origin: 36px 26px; }',
        '    @media (prefers-reduced-motion: no-preference) {',
        '      .pulse { animation: ping 2.4s ease-in-out infinite; }',
        '      @keyframes ping { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }',
        '    }',
        '    @media (prefers-reduced-motion: reduce) { .snake { display: none; } }',
        '  </style>',
        '</defs>',
        f'<rect x="0.5" y="0.5" width="935" height="353" rx="20" fill="{CARD_BG}" stroke="{BORDER}"/>',
        '<rect x="180" y="0.5" width="576" height="2" fill="url(#accentLine)"/>',
        # Header bar
        f'<circle class="pulse" cx="36" cy="26" r="4" fill="{CRIMSON}"/>',
        f'<text x="50" y="30" font-family="{FONT_MONO}" font-size="11.5" font-weight="bold" letter-spacing="1.8" fill="{TEXT_MUTED}">ACTIVITY OVERVIEW</text>',
        f'<text x="908" y="30" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{TEXT_DIM}">{escape(caption)}</text>',
        f'<path d="M28 44 H908" stroke="{BORDER}" stroke-width="1"/>',
    ]

    # Top KPI row
    for i, (val, label) in enumerate(zip(metrics, labels)):
        x = 117 + 234 * i
        if ready:
            text_val = f'{val:,}' + ('d' if i >= 2 else '')
        else:
            text_val = str(val)
        color = CRIMSON if i == 2 else TEXT_MAIN
        out.append(
            f'<text x="{x}" y="94" font-family="{FONT_SANS}" font-size="38" font-weight="bold" '
            f'text-anchor="middle" fill="{color}">{text_val}</text>'
        )
        out.append(
            f'<text x="{x}" y="119" font-family="{FONT_SANS}" font-size="14" '
            f'text-anchor="middle" fill="{TEXT_MUTED}">{label}</text>'
        )
        if i:
            out.append(f'<path d="M{x - 117} 62 v58" stroke="{BORDER}" stroke-width="1"/>')

    # Heatmap area
    grid_x = 50
    grid_y = 166
    step = 16.5

    # Weekday labels on the left
    for row_idx, day_name in ((0, 'M'), (2, 'W'), (4, 'F')):
        y_pos = grid_y + row_idx * step + 4
        out.append(
            f'<text x="34" y="{y_pos:.1f}" font-family="{FONT_MONO}" font-size="10.5" '
            f'text-anchor="middle" fill="{TEXT_DIM}">{day_name}</text>'
        )

    # Month labels above columns
    if ready:
        last_month = -1
        for col in range(52):
            col_date = dates[col * 7]
            if col_date.month != last_month:
                if col > 0 or col_date.day <= 7:
                    x_pos = grid_x + col * step
                    out.append(
                        f'<text x="{x_pos:.1f}" y="{grid_y - 16}" font-family="{FONT_MONO}" '
                        f'font-size="10.5" fill="{TEXT_DIM}">{col_date.strftime("%b")}</text>'
                    )
                last_month = col_date.month

    peak = max(max(days), 1)
    points: list[tuple[float, float]] = []
    for col in range(52):
        rows = range(7) if col % 2 == 0 else reversed(range(7))
        for row in rows:
            n = days[col * 7 + row]
            level = min(4, 1 + (4 * n - 1) // peak) if n else 0
            x = grid_x + col * step
            y = grid_y + row * step
            points.append((x, y))
            out.append(
                f'<rect x="{x - 6.2:.1f}" y="{y - 6.2:.1f}" width="12.4" height="12.4" '
                f'rx="3.2" fill="{HEATMAP_PALETTE[level]}"/>'
            )

    # Footer metadata + legend
    out.append(f'<path d="M28 298 H908" stroke="{BORDER}" stroke-width="1"/>')
    if ready:
        meta = f'Active days: {active_days} / 364   ·   Peak day: {peak_day} contribution{"s" if peak_day != 1 else ""}'
    else:
        meta = 'Auto-updated twice daily via GitHub Actions'
    out.append(
        f'<text x="30" y="328" font-family="{FONT_MONO}" font-size="12" fill="{TEXT_MUTED}">{escape(meta)}</text>'
    )
    out.append(
        f'<text x="752" y="328" font-family="{FONT_MONO}" font-size="11.5" fill="{TEXT_DIM}" text-anchor="end">Less</text>'
    )
    for i, color in enumerate(HEATMAP_PALETTE):
        out.append(
            f'<rect x="{764 + i * 19}" y="316" width="13" height="13" rx="3.2" fill="{color}"/>'
        )
    out.append(
        f'<text x="868" y="328" font-family="{FONT_MONO}" font-size="11.5" fill="{TEXT_DIM}">More</text>'
    )

    # Animated contribution snake
    path = 'M' + ' '.join(f'{x - grid_x:.1f},{y - grid_y:.1f}' for x, y in points) + ' V-22 H0 Z'
    out.append(f'<g class="snake" transform="translate({grid_x},{grid_y})">')
    for i in range(8, -1, -1):
        color = '#fff6ed' if not i else ('#ff7f88' if i < 3 else '#fa1c38')
        r = 7.4 - i * 0.44
        out.append(f'<g><circle r="{r:.2f}" fill="{color}"/>')
        if not i:
            out.append('<circle cx="2.7" cy="-2.7" r="1.3"/><circle cx="2.7" cy="2.7" r="1.3"/>')
        out.append(
            f'<animateMotion path="{path}" dur="32s" begin="-{(9 - i) * 0.055:.3f}s" '
            f'rotate="auto" repeatCount="indefinite"/></g>'
        )
    out.append('</g></svg>')
    return '\n'.join(out)


def render_insights(data: dict | None = None) -> str:
    ready = data is not None
    if ready:
        kpis = [
            ('Total stars', f"{data['stars']:,}"),
            ('Followers', f"{data['followers']:,}"),
            ('Pull requests', f"{data['prs']:,}"),
            ('Issues opened', f"{data['issues']:,}"),
        ]
        weekday_totals = [0] * 7
        for d, count in data['counts'].items():
            weekday_totals[d.weekday()] += count
        peak_day_idx = max(range(7), key=lambda i: weekday_totals[i])
        rhythm_note = f'Most active on {WEEKDAYS[peak_day_idx]}s'
    else:
        kpis = [
            ('Total stars', '—'),
            ('Followers', '—'),
            ('Pull requests', '—'),
            ('Issues opened', '—'),
        ]
        weekday_totals = [0] * 7
        peak_day_idx = -1
        rhythm_note = '52-week weekday distribution'

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="936" height="218" viewBox="0 0 936 218" role="img" aria-label="GitHub insights and weekly coding rhythm">',
        f'<title>GitHub insights — {escape(rhythm_note)}</title>',
        '<defs>',
        '  <linearGradient id="barPeak" x1="0" y1="0" x2="0" y2="1">',
        '    <stop offset="0%" stop-color="#ff7580"/>',
        '    <stop offset="100%" stop-color="#d0060d"/>',
        '  </linearGradient>',
        '  <linearGradient id="barNorm" x1="0" y1="0" x2="0" y2="1">',
        '    <stop offset="0%" stop-color="#4e1824"/>',
        '    <stop offset="100%" stop-color="#231218"/>',
        '  </linearGradient>',
        '</defs>',
        f'<rect x="0.5" y="0.5" width="935" height="217" rx="20" fill="{CARD_BG}" stroke="{BORDER}"/>',
        # Left header
        f'<text x="30" y="32" font-family="{FONT_MONO}" font-size="11.5" font-weight="bold" letter-spacing="1.8" fill="{TEXT_MUTED}">GITHUB METRICS</text>',
        # Vertical divider
        f'<path d="M468 22 V196" stroke="{BORDER}" stroke-width="1"/>',
        # Right header
        f'<text x="498" y="32" font-family="{FONT_MONO}" font-size="11.5" font-weight="bold" letter-spacing="1.8" fill="{TEXT_MUTED}">WEEKLY RHYTHM</text>',
        f'<text x="906" y="32" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{TEXT_DIM}">{escape(rhythm_note)}</text>',
    ]

    # 2x2 KPI tiles on the left
    tile_w, tile_h = 198, 66
    for idx, (label, val) in enumerate(kpis):
        col = idx % 2
        row = idx // 2
        tx = 30 + col * (tile_w + 14)
        ty = 52 + row * (tile_h + 14)
        out.append(
            f'<rect x="{tx}" y="{ty}" width="{tile_w}" height="{tile_h}" rx="12" fill="{PANEL_BG}" stroke="{BORDER}"/>'
        )
        out.append(
            f'<rect x="{tx}" y="{ty + 18}" width="3" height="30" rx="1.5" fill="{CRIMSON if idx == 0 else "#4a4a5e"}"/>'
        )
        out.append(
            f'<text x="{tx + 18}" y="{ty + 33}" font-family="{FONT_SANS}" font-size="23" font-weight="bold" fill="{TEXT_MAIN}">{escape(val)}</text>'
        )
        out.append(
            f'<text x="{tx + 18}" y="{ty + 52}" font-family="{FONT_MONO}" font-size="11" fill="{TEXT_DIM}">{escape(label)}</text>'
        )

    # Weekly bar chart on the right
    max_total = max(weekday_totals) if any(weekday_totals) else 1
    chart_base_y = 168
    chart_max_h = 92
    bar_w = 40
    gap = 18
    start_x = 508

    out.append(f'<path d="M498 {chart_base_y} H906" stroke="{BORDER}" stroke-width="1"/>')
    for i, day in enumerate(WEEKDAYS):
        bx = start_x + i * (bar_w + gap)
        val = weekday_totals[i]
        bh = max(6, round((val / max_total) * chart_max_h)) if ready and val > 0 else 10
        by = chart_base_y - bh
        is_peak = ready and i == peak_day_idx and val > 0
        fill = 'url(#barPeak)' if is_peak else ('url(#barNorm)' if ready else '#1a1a24')
        out.append(f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="6" fill="{fill}"/>')
        if ready:
            out.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 6}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="10.5" fill="{TEXT_MAIN if is_peak else TEXT_DIM}">{val}</text>'
            )
        out.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{chart_base_y + 20}" text-anchor="middle" '
            f'font-family="{FONT_MONO}" font-size="11.5" font-weight="{"bold" if is_peak else "normal"}" '
            f'fill="{CRIMSON if is_peak else TEXT_MUTED}">{day}</text>'
        )

    out.append('</svg>')
    return '\n'.join(out)


def render_languages(data: dict | None = None) -> str:
    ready = data is not None and bool(data.get('lang_totals'))
    if ready:
        totals = data['lang_totals']
        colors = data['lang_colors']
        sorted_langs = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:6]
        total_bytes = sum(v for _, v in sorted_langs) or 1
        items = [
            (
                name,
                (val / total_bytes) * 100.0,
                colors.get(name) or DEFAULT_LANG_COLORS[idx % len(DEFAULT_LANG_COLORS)],
            )
            for idx, (name, val) in enumerate(sorted_langs)
        ]
        note = f"Across {data['repos']} public repo{'s' if data['repos'] != 1 else ''}"
    else:
        items = []
        note = 'Waiting for the first GitHub Actions run'

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="936" height="168" viewBox="0 0 936 168" role="img" aria-label="Top programming languages">',
        f'<title>Language breakdown — {escape(note)}</title>',
        '<defs>',
        '  <clipPath id="langBar"><rect x="30" y="54" width="876" height="14" rx="7"/></clipPath>',
        '</defs>',
        f'<rect x="0.5" y="0.5" width="935" height="167" rx="20" fill="{CARD_BG}" stroke="{BORDER}"/>',
        f'<text x="30" y="32" font-family="{FONT_MONO}" font-size="11.5" font-weight="bold" letter-spacing="1.8" fill="{TEXT_MUTED}">TOP LANGUAGES</text>',
        f'<text x="906" y="32" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{TEXT_DIM}">{escape(note)}</text>',
        f'<rect x="30" y="54" width="876" height="14" rx="7" fill="#1a1a24"/>',
    ]

    if ready:
        out.append('<g clip-path="url(#langBar)">')
        cursor = 30.0
        for idx, (_, pct, color) in enumerate(items):
            w = 876.0 * (pct / 100.0)
            if idx == len(items) - 1:
                w = max(w, 906.0 - cursor)
            out.append(f'<rect x="{cursor:.2f}" y="54" width="{w + 0.5:.2f}" height="14" fill="{color}"/>')
            cursor += w
        out.append('</g>')

        # 3-column grid (up to 6 languages -> 2 rows)
        col_w = 292
        for idx, (name, pct, color) in enumerate(items):
            col = idx % 3
            row = idx // 3
            lx = 30 + col * col_w
            ly = 104 + row * 34
            out.append(f'<circle cx="{lx + 6}" cy="{ly - 4}" r="5" fill="{color}"/>')
            out.append(
                f'<text x="{lx + 20}" y="{ly}" font-family="{FONT_SANS}" font-size="14" font-weight="bold" fill="{TEXT_MAIN}">{escape(name)}</text>'
            )
            out.append(
                f'<text x="{lx + col_w - 28}" y="{ly}" text-anchor="end" font-family="{FONT_MONO}" font-size="13" fill="{TEXT_MUTED}">{pct:.1f}%</text>'
            )
    else:
        out.append(
            f'<text x="468" y="114" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" fill="{TEXT_DIM}">'
            'Language distribution populates automatically on the first GitHub Actions run.</text>'
        )

    out.append('</svg>')
    return '\n'.join(out)


def render_trend(data: dict | None = None) -> str:
    ready = data is not None
    if ready:
        end: date = data['end']
        counts = data['counts']
        # Build exact trailing 12 calendar months ending with end's month
        months: list[tuple[int, int]] = []
        y, m = end.year, end.month
        for _ in range(12):
            months.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        months.reverse()
        monthly_totals = [0] * 12
        month_index = {ym: idx for idx, ym in enumerate(months)}
        for d, count in counts.items():
            idx = month_index.get((d.year, d.month))
            if idx is not None:
                monthly_totals[idx] += count
        month_labels = [date(yr, mo, 1).strftime('%b') for yr, mo in months]
        peak_val = max(monthly_totals) if any(monthly_totals) else 1
        peak_idx = max(range(12), key=lambda i: monthly_totals[i])
        avg_val = sum(monthly_totals) / 12.0
        note = f'Peak: {month_labels[peak_idx]} ({monthly_totals[peak_idx]})  ·  Avg: {avg_val:.1f}/mo'
    else:
        monthly_totals = [0] * 12
        month_labels = [''] * 12
        peak_val = 1
        peak_idx = -1
        note = 'Waiting for the first GitHub Actions run'

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="936" height="206" viewBox="0 0 936 206" role="img" aria-label="12-month contribution trend">',
        f'<title>Monthly contribution trend — {escape(note)}</title>',
        '<defs>',
        '  <linearGradient id="trendArea" x1="0" y1="0" x2="0" y2="1">',
        '    <stop offset="0%" stop-color="#ff5060" stop-opacity="0.34"/>',
        '    <stop offset="100%" stop-color="#d0060d" stop-opacity="0.02"/>',
        '  </linearGradient>',
        '  <linearGradient id="trendLine" x1="0" y1="0" x2="1" y2="0">',
        '    <stop offset="0%" stop-color="#9e1326"/>',
        '    <stop offset="50%" stop-color="#ff5060"/>',
        '    <stop offset="100%" stop-color="#ff8577"/>',
        '  </linearGradient>',
        '</defs>',
        f'<rect x="0.5" y="0.5" width="935" height="205" rx="20" fill="{CARD_BG}" stroke="{BORDER}"/>',
        f'<text x="30" y="32" font-family="{FONT_MONO}" font-size="11.5" font-weight="bold" letter-spacing="1.8" fill="{TEXT_MUTED}">MONTHLY TREND</text>',
        f'<text x="906" y="32" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{TEXT_DIM}">{escape(note)}</text>',
        f'<path d="M28 46 H908" stroke="{BORDER}" stroke-width="1"/>',
    ]

    x_left, x_right = 52.0, 884.0
    y_top, y_base = 76.0, 158.0
    chart_h = y_base - y_top
    step_x = (x_right - x_left) / 11.0

    # Subtle horizontal gridlines
    for frac in (0.0, 0.5, 1.0):
        gy = y_base - frac * chart_h
        out.append(f'<path d="M{x_left:.0f} {gy:.1f} H{x_right:.0f}" stroke="#1c1c28" stroke-width="1"/>')

    if ready:
        pts = [
            (
                x_left + i * step_x,
                y_base - (val / peak_val) * chart_h if peak_val > 0 else y_base,
            )
            for i, val in enumerate(monthly_totals)
        ]
        # Smooth cubic path between points
        line_d = f'M{pts[0][0]:.2f},{pts[0][1]:.2f}'
        for i in range(1, len(pts)):
            cx = (pts[i - 1][0] + pts[i][0]) / 2.0
            line_d += f' C{cx:.2f},{pts[i - 1][1]:.2f} {cx:.2f},{pts[i][1]:.2f} {pts[i][0]:.2f},{pts[i][1]:.2f}'
        area_d = f'{line_d} L{pts[-1][0]:.2f},{y_base:.2f} L{pts[0][0]:.2f},{y_base:.2f} Z'

        out.append(f'<path d="{area_d}" fill="url(#trendArea)"/>')
        out.append(f'<path d="{line_d}" fill="none" stroke="url(#trendLine)" stroke-width="2.6" stroke-linecap="round"/>')

        for i, ((px, py), val, lbl) in enumerate(zip(pts, monthly_totals, month_labels)):
            is_peak = i == peak_idx and val > 0
            r = 5.2 if is_peak else 3.4
            fill = '#fafafa' if is_peak else '#ff5060'
            if is_peak:
                out.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="9" fill="#ff5060" opacity="0.22"/>')
            out.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{r}" fill="{fill}" stroke="{CARD_BG}" stroke-width="1.5"/>')
            out.append(
                f'<text x="{px:.2f}" y="{py - 10:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="10.2" fill="{TEXT_MAIN if is_peak else TEXT_DIM}">{val}</text>'
            )
            out.append(
                f'<text x="{px:.2f}" y="{y_base + 24:.1f}" text-anchor="middle" '
                f'font-family="{FONT_MONO}" font-size="11" font-weight="{"bold" if is_peak else "normal"}" '
                f'fill="{CRIMSON if is_peak else TEXT_MUTED}">{lbl}</text>'
            )
    else:
        out.append(
            f'<text x="468" y="122" text-anchor="middle" font-family="{FONT_MONO}" font-size="13" fill="{TEXT_DIM}">'
            '12-month contribution sparkline populates automatically on the first GitHub Actions run.</text>'
        )

    out.append('</svg>')
    return '\n'.join(out)


def write_svg(path: Path, svg: str) -> None:
    ElementTree.fromstring(svg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg + '\n', encoding='utf-8')


def main() -> None:
    data = None if '--placeholder' in sys.argv else fetch()
    assets = Path('assets')
    write_svg(assets / 'activity.svg', render_activity(data))
    write_svg(assets / 'insights.svg', render_insights(data))
    write_svg(assets / 'trend.svg', render_trend(data))
    write_svg(assets / 'languages.svg', render_languages(data))


if __name__ == '__main__':
    main()
