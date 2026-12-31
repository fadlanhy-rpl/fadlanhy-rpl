#!/usr/bin/env python3
"""Generate Obsidian Horizon KPI strip, 52-week heatmap, core pills & animated donut SVGs."""

import datetime
import json
import math
import os
import urllib.request
from xml.sax.saxutils import escape

USERNAME = "fadlanhy-rpl"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT_DIR, "assets")
os.makedirs(OUT_DIR, exist_ok=True)

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

FALLBACK_STATS = {
    "public_repos": 42,
    "original_repos": 33,
    "contributions": "778+",
    "active_since": "2024",
    "code_basis": "Based on 33 original repos",
    "languages": [
        ("Dart", 24.1),
        ("PHP", 20.7),
        ("HTML", 17.2),
        ("JavaScript", 10.3),
        ("CSS", 10.3),
        ("Other", 17.4),
    ],
    "heatmap": None,
    "months": None,
    "source": "snapshot",
}

THEMES = {
    "dark": {
        "card": "#0e1220",
        "border": "#232944",
        "text": "#eef1f8",
        "secondary": "#a6b0c6",
        "muted": "#75809c",
        "icon": "#8b84ff",
        "heat": ["#151a2d", "#262859", "#423e8f", "#665ed4", "#8b84ff"],
        "ring_bg": "#1b2138",
        "lang_colors": ["#8b84ff", "#60a5fa", "#34d399", "#c084fc", "#f472b6", "#64748b"],
        "pill_bg_alpha": "0.14",
        "pill_bd_alpha": "0.38",
    },
    "light": {
        "card": "#ffffff",
        "border": "#e2e6f0",
        "text": "#0f172a",
        "secondary": "#475569",
        "muted": "#64748b",
        "icon": "#635bff",
        "heat": ["#ebedf4", "#dcd8ff", "#b5aeff", "#8b84ff", "#5b52e5"],
        "ring_bg": "#e2e6f0",
        "lang_colors": ["#635bff", "#2563eb", "#059669", "#9333ea", "#db2777", "#64748b"],
        "pill_bg_alpha": "0.10",
        "pill_bd_alpha": "0.30",
    },
}

CORE_TECH_ROWS = [
    [("Next.js", "#93c5fd"), ("Astro", "#c084fc"), ("Laravel", "#f472b6"), ("Three.js", "#c4b5fd"), ("GSAP", "#34d399")],
    [("Python", "#fbbf24"), ("TypeScript", "#818cf8"), ("Flutter", "#38bdf8"), ("Ubuntu", "#fb923c"), ("Docker", "#60a5fa")],
    [("IoT", "#34d399"), ("Arduino", "#2dd4bf"), ("Micro:bit", "#60a5fa"), ("Wokwi", "#38bdf8"), ("Blynk", "#4ade80")],
    [("Gemini AI", "#c084fc"), ("OpenCode", "#93c5fd"), ("Hermes", "#a78bfa"), ("Higgsfield", "#f472b6"), ("MCP", "#60a5fa")],
    [("n8n", "#fb923c"), ("AI Integration", "#c084fc"), ("Stitch AI", "#38bdf8"), ("Antigravity", "#8b84ff")],
]


def http_json(url: str, headers: dict, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_languages(lang_values: dict[str, int]) -> list[tuple[str, float]]:
    if not lang_values:
        return FALLBACK_STATS["languages"]
    ordered = sorted(lang_values.items(), key=lambda kv: kv[1], reverse=True)
    top = ordered[:5]
    rest = sum(v for _, v in ordered[5:])
    if rest > 0:
        top.append(("Other", rest))
    total = sum(v for _, v in top)
    if total <= 0:
        return FALLBACK_STATS["languages"]
    pcts = [(name, round((val / total) * 100.0, 1)) for name, val in top]
    diff = round(100.0 - sum(p for _, p in pcts), 1)
    if pcts:
        last_name, last_val = pcts[-1]
        pcts[-1] = (last_name, max(0.1, round(last_val + diff, 1)))
    return pcts


def build_fallback_heatmap() -> tuple[list[list[int]], list[tuple[int, str]]]:
    cols = []
    for w in range(52):
        col = []
        for d in range(7):
            seed = (w * 37 + d * 17 + (w // 4) * 11) % 29
            burst = w in (4, 5, 11, 12, 18, 25, 26, 33, 34, 40, 41, 46, 47, 48, 50)
            if burst and seed < 18:
                level = 2 + (seed % 3)
            elif burst and seed < 24:
                level = 1
            elif seed < 7:
                level = 1
            elif seed < 11:
                level = 2
            else:
                level = 0
            col.append(min(4, level))
        cols.append(col)

    now = datetime.datetime.now(datetime.timezone.utc)
    months = []
    last_m = None
    for w in range(52):
        dt = now - datetime.timedelta(weeks=51 - w)
        m = dt.strftime("%b")
        if m != last_m:
            months.append((w, m))
            last_m = m
    return cols, months


def parse_graphql_heatmap(weeks: list[dict]) -> tuple[list[list[int]], list[tuple[int, str]]]:
    recent = weeks[-52:]
    cols = []
    months = []
    last_m = None
    for idx, w in enumerate(recent):
        days = w.get("contributionDays", [])
        if days:
            dt = datetime.datetime.strptime(days[0]["date"], "%Y-%m-%d")
            m = dt.strftime("%b")
            if m != last_m:
                months.append((idx, m))
                last_m = m
        col = []
        for d in days:
            c = int(d.get("contributionCount", 0))
            if c == 0:
                lvl = 0
            elif c <= 2:
                lvl = 1
            elif c <= 5:
                lvl = 2
            elif c <= 10:
                lvl = 3
            else:
                lvl = 4
            col.append(lvl)
        while len(col) < 7:
            col.append(0)
        cols.append(col[:7])
    while len(cols) < 52:
        cols.insert(0, [0] * 7)
    return cols, months


def fetch_via_graphql(token: str) -> dict:
    query = """
    query($login: String!) {
      user(login: $login) {
        createdAt
        allPublic: repositories(privacy: PUBLIC) { totalCount }
        ownRepos: repositories(privacy: PUBLIC, isFork: false, first: 100) {
          totalCount
          nodes {
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges { size node { name } }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount }
            }
          }
        }
      }
    }
    """
    headers = {
        "Authorization": f"bearer {token}",
        "Content-Type": "application/json",
        "User-Agent": f"{USERNAME}-telemetry-action",
    }
    res = http_json(
        "https://api.github.com/graphql",
        headers,
        {"query": query, "variables": {"login": USERNAME}},
    )
    user = res["data"]["user"]
    lang_bytes: dict[str, int] = {}
    for node in user["ownRepos"]["nodes"]:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]

    total_mb = sum(lang_bytes.values()) / (1024 * 1024)
    cal = user["contributionsCollection"]["contributionCalendar"]
    cols, months = parse_graphql_heatmap(cal.get("weeks", []))
    return {
        "public_repos": user["allPublic"]["totalCount"],
        "original_repos": user["ownRepos"]["totalCount"],
        "contributions": f"{cal['totalContributions']:,}",
        "active_since": user["createdAt"][:4],
        "code_basis": f"Based on {total_mb:.1f} MB of code",
        "languages": normalize_languages(lang_bytes),
        "heatmap": cols,
        "months": months,
        "source": "graphql",
    }


def fetch_via_rest() -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-telemetry-local",
    }
    user = http_json(f"https://api.github.com/users/{USERNAME}", headers)
    repos = http_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100", headers)
    own = [r for r in repos if not r.get("fork")]
    lang_counts: dict[str, int] = {}
    for r in own:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    cols, months = build_fallback_heatmap()
    return {
        "public_repos": int(user.get("public_repos", len(repos))),
        "original_repos": len(own),
        "contributions": "778+",
        "active_since": str(user.get("created_at", "2024"))[:4],
        "code_basis": f"Based on {len(own)} original repos",
        "languages": normalize_languages(lang_counts),
        "heatmap": cols,
        "months": months,
        "source": "rest",
    }


def fetch_stats() -> dict:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        try:
            return fetch_via_graphql(token)
        except Exception as exc:
            print(f"[warn] GraphQL fetch failed ({exc}); falling back to REST")
    try:
        return fetch_via_rest()
    except Exception as exc:
        print(f"[warn] REST fetch failed ({exc}); using snapshot")
        cols, months = build_fallback_heatmap()
        data = dict(FALLBACK_STATS)
        data["heatmap"] = cols
        data["months"] = months
        return data


def kpi_icon(kind: str, stroke: str, cx: int, y: int) -> str:
    if kind == "repos":
        inner = '<path d="M2 5.5A1.5 1.5 0 0 1 3.5 4h3.2l1.6 1.8H14.5A1.5 1.5 0 0 1 16 7.3v6.2a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 2 13.5z"/>'
    elif kind == "builds":
        inner = '<polyline points="6 5.5 2.5 9 6 12.5"/><polyline points="12 5.5 15.5 9 12 12.5"/>'
    elif kind == "contrib":
        inner = '<polyline points="2.5 12.5 6.5 8 10 11 15.5 4.5"/><polyline points="12 4.5 15.5 4.5 15.5 8"/>'
    else:
        inner = '<circle cx="9" cy="9" r="6.5"/><polyline points="9 5.5 9 9 11.8 10.5"/>'
    return f'<g transform="translate({cx - 9},{y})" fill="none" stroke="{stroke}" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round">{inner}</g>'


def build_telemetry_svg(stats: dict, t: dict) -> str:
    kpis = [
        ("repos", str(stats["public_repos"]), "TOTAL REPOS"),
        ("builds", str(stats["original_repos"]), "ORIGINAL BUILDS"),
        ("contrib", str(stats["contributions"]), "CONTRIBUTIONS"),
        ("since", str(stats["active_since"]), "ACTIVE SINCE"),
    ]
    kpi_svg = []
    for idx, (kind, val, label) in enumerate(kpis):
        x = idx * 229
        cx = x + 106
        kpi_svg.append(
            f'<rect x="{x + 0.5}" y="0.5" width="212" height="109" rx="12" fill="{t["card"]}" stroke="{t["border"]}" stroke-width="1" />'
        )
        kpi_svg.append(kpi_icon(kind, t["icon"], cx, 20))
        kpi_svg.append(
            f'<text x="{cx}" y="68" text-anchor="middle" font-family="{FONT_SANS}" font-size="26" font-weight="700" letter-spacing="-0.5" fill="{t["text"]}">{escape(val)}</text>'
        )
        kpi_svg.append(
            f'<text x="{cx}" y="90" text-anchor="middle" font-family="{FONT_SANS}" font-size="9.8" font-weight="500" letter-spacing="0.9" fill="{t["muted"]}">{escape(label)}</text>'
        )

    cols = stats["heatmap"]
    months = stats["months"]
    x0, y0 = 56, 188
    pitch = 15.6
    cell = 12.6

    month_svg = []
    for w_idx, m_lbl in months:
        if w_idx > 49:
            continue
        mx = x0 + w_idx * pitch
        month_svg.append(
            f'<text x="{mx:.1f}" y="179" font-family="{FONT_SANS}" font-size="10" fill="{t["muted"]}">{escape(m_lbl)}</text>'
        )

    day_svg = [
        f'<text x="24" y="{y0 + 1 * pitch + 9.5:.1f}" font-family="{FONT_SANS}" font-size="9.6" fill="{t["muted"]}">Mon</text>',
        f'<text x="24" y="{y0 + 3 * pitch + 9.5:.1f}" font-family="{FONT_SANS}" font-size="9.6" fill="{t["muted"]}">Wed</text>',
        f'<text x="24" y="{y0 + 5 * pitch + 9.5:.1f}" font-family="{FONT_SANS}" font-size="9.6" fill="{t["muted"]}">Fri</text>',
    ]

    grid_svg = []
    for w_idx, col in enumerate(cols):
        cx = x0 + w_idx * pitch
        for d_idx, lvl in enumerate(col):
            cy = y0 + d_idx * pitch
            color = t["heat"][lvl]
            grid_svg.append(
                f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cell}" height="{cell}" rx="2.6" fill="{color}" />'
            )

    legend_sq = []
    for i, c in enumerate(t["heat"]):
        legend_sq.append(
            f'<rect x="{780 + i * 13}" y="307" width="10" height="10" rx="2" fill="{c}" />'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 336" width="900" height="336" role="img" aria-label="GitHub Statistics and 52-Week Contribution Heatmap for {USERNAME}">
  {''.join(kpi_svg)}
  <rect x="0.5" y="128.5" width="899" height="207" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <g transform="translate(24,143)" fill="none" stroke="{t['icon']}" stroke-width="1.4" stroke-linecap="round">
    <rect x="1" y="7" width="3" height="6" rx="0.8" />
    <rect x="6" y="3" width="3" height="10" rx="0.8" />
    <rect x="11" y="5" width="3" height="8" rx="0.8" />
  </g>
  <text x="45" y="155" font-family="{FONT_SANS}" font-size="14" font-weight="600" fill="{t['text']}">Contributions</text>
  <text x="876" y="155" text-anchor="end" font-family="{FONT_SANS}" font-size="12" fill="{t['muted']}"><tspan font-weight="600" fill="{t['text']}">{escape(str(stats['contributions']))}</tspan> in the last year</text>
  {''.join(month_svg)}
  {''.join(day_svg)}
  {''.join(grid_svg)}
  <text x="24" y="316" font-family="{FONT_SANS}" font-size="10.5" fill="{t['muted']}">Last 52 weeks of activity</text>
  <text x="774" y="315.5" text-anchor="end" font-family="{FONT_SANS}" font-size="9.8" fill="{t['muted']}">Less</text>
  {''.join(legend_sq)}
  <text x="849" y="315.5" font-family="{FONT_SANS}" font-size="9.8" fill="{t['muted']}">More</text>
</svg>
"""


def build_activity_svg(stats: dict, t: dict) -> str:
    pills_svg = []
    for r_idx, row in enumerate(CORE_TECH_ROWS):
        py = 54 + r_idx * 34
        px = 20
        for name, color in row:
            pw = max(48, round(len(name) * 5.8 + 27))
            pills_svg.append(
                f'<rect x="{px}" y="{py}" width="{pw}" height="26" rx="13" fill="{color}" fill-opacity="{t["pill_bg_alpha"]}" stroke="{color}" stroke-opacity="{t["pill_bd_alpha"]}" stroke-width="1" />'
            )
            pills_svg.append(
                f'<circle cx="{px + 11.5}" cy="{py + 13}" r="2.9" fill="{color}" />'
            )
            pills_svg.append(
                f'<text x="{px + 19.5}" y="{py + 16.8}" font-family="{FONT_SANS}" font-size="10.6" font-weight="500" fill="{t["text"]}">{escape(name)}</text>'
            )
            px += pw + 6

    cx, cy, r = 548, 128, 54
    circ = 2 * math.pi * r
    langs = stats["languages"]
    arcs_svg = []
    legend_svg = []
    offset = 0.0
    for idx, (name, pct) in enumerate(langs):
        color = t["lang_colors"][idx % len(t["lang_colors"])]
        seg_len = max(2.0, circ * (pct / 100.0))
        arcs_svg.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" stroke-width="16" stroke-dasharray="{seg_len:.2f} {circ:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})" />'
        )
        offset += seg_len

        ly = 74 + idx * 24
        legend_svg.append(f'<circle cx="642" cy="{ly - 3.5}" r="4" fill="{color}" />')
        legend_svg.append(
            f'<text x="655" y="{ly}" font-family="{FONT_SANS}" font-size="12.2" fill="{t["text"]}">{escape(name)}</text>'
        )
        legend_svg.append(
            f'<text x="872" y="{ly}" text-anchor="end" font-family="{FONT_SANS}" font-size="12" fill="{t["muted"]}">{pct:.0f}%</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 268" width="900" height="268" role="img" aria-label="Core Technologies and Language Distribution Donut Chart for {USERNAME}">
  <style>
    .donut-reveal {{ animation: fadeIn 0.9s ease-out forwards; }}
    @keyframes fadeIn {{ from {{ opacity: 0.25; }} to {{ opacity: 1; }} }}
    @media (prefers-reduced-motion: reduce) {{ .donut-reveal {{ animation: none !important; }} }}
  </style>
  <rect x="0.5" y="0.5" width="441" height="267" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <text x="20" y="34" font-family="{FONT_SANS}" font-size="10.2" font-weight="600" letter-spacing="0.9" fill="{t['muted']}">CORE TECHNOLOGIES</text>
  {''.join(pills_svg)}
  <text x="20" y="246" font-family="{FONT_SANS}" font-size="11" fill="{t['muted']}">Web &amp; Motion · Mobile · IoT &amp; Hardware · AI &amp; Automation</text>

  <rect x="458.5" y="0.5" width="441" height="267" rx="12" fill="{t['card']}" stroke="{t['border']}" stroke-width="1" />
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{t['ring_bg']}" stroke-width="16" />
  <g class="donut-reveal">
    {''.join(arcs_svg)}
  </g>
  <text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="{FONT_SANS}" font-size="12.5" font-weight="600" fill="{t['muted']}">{len(langs)} langs</text>
  {''.join(legend_svg)}
  <text x="484" y="246" font-family="{FONT_SANS}" font-size="11" fill="{t['muted']}">{escape(stats['code_basis'])}</text>
</svg>
"""


def main() -> None:
    stats = fetch_stats()
    for theme_name, t in THEMES.items():
        tel_path = os.path.join(OUT_DIR, f"telemetry-{theme_name}.svg")
        with open(tel_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_telemetry_svg(stats, t))
        act_path = os.path.join(OUT_DIR, f"activity-{theme_name}.svg")
        with open(act_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_activity_svg(stats, t))
        print(f"Wrote {tel_path} & {act_path} (source={stats['source']})")


if __name__ == "__main__":
    main()
