#!/usr/bin/env python3
"""Generate authentic GitHub emerald-green 3D isometric metrics SVG (stdlib only)."""

import datetime
import json
import os
import urllib.request
from xml.sax.saxutils import escape

USERNAME = "fadlanhy-rpl"
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_DIR = os.path.join(ROOT_DIR, "assets")
os.makedirs(OUT_DIR, exist_ok=True)

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "divider": "#21262d",
        "text": "#e6edf3",
        "secondary": "#8b949e",
        "muted": "#7d8590",
        "link": "#58a6ff",
        "bar_bg": "#21262d",
        "emerald": "#3fb950",
        # (top, left, right) faces for levels 0..4
        "iso": [
            ("#1c2128", "#161b22", "#13171d"),
            ("#0e4429", "#0a331f", "#072517"),
            ("#006d32", "#005426", "#003d1c"),
            ("#26a641", "#1d8233", "#156326"),
            ("#39d353", "#2ab141", "#1e8f32"),
        ],
        "lang_colors": ["#2ea043", "#58a6ff", "#d29922", "#e36209", "#6e7681", "#8b949e"],
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "divider": "#e5e7eb",
        "text": "#1f2328",
        "secondary": "#59636e",
        "muted": "#656d76",
        "link": "#0969da",
        "bar_bg": "#eaeef2",
        "emerald": "#1a7f37",
        "iso": [
            ("#ebedf0", "#dfe3e8", "#d4d9df"),
            ("#9be9a8", "#7bd38b", "#64be75"),
            ("#40c463", "#32a852", "#268f43"),
            ("#30a14e", "#24873e", "#1b6e31"),
            ("#216e39", "#19562c", "#124221"),
        ],
        "lang_colors": ["#1a7f37", "#0969da", "#9a6700", "#bc4c00", "#59636e", "#8b949e"],
    },
}

FALLBACK_STATS = {
    "public_repos": 42,
    "original_repos": 33,
    "contributions": "778+",
    "joined": "Jan 2024",
    "code_basis": "Repo count preview (daily GraphQL sync on Actions)",
    "languages": [
        ("Dart", 24.1),
        ("PHP", 20.7),
        ("HTML", 17.2),
        ("JavaScript", 10.3),
        ("CSS", 10.3),
        ("Other", 17.4),
    ],
    "weekday": [("Sun", 18), ("Mon", 46), ("Tue", 62), ("Wed", 54), ("Thu", 70), ("Fri", 48), ("Sat", 28)],
    "calendar_note": "Repo activity preview (daily GraphQL sync on Actions)",
    "grid": None,
    "source": "snapshot",
}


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


def build_preview_grid() -> list[list[int]]:
    """24 weeks x 7 days preview grid for local rendering before live GraphQL sync."""
    cols = []
    for w in range(24):
        col = []
        for d in range(7):
            v = (w * 29 + d * 13 + (w // 3) * 7) % 23
            active = w in (1, 2, 5, 6, 9, 10, 13, 16, 17, 20, 21, 22, 23)
            if active and v < 13:
                lvl = 2 + (v % 3)
            elif active and v < 18:
                lvl = 1
            elif v < 5:
                lvl = 1
            else:
                lvl = 0
            col.append(min(4, lvl))
        cols.append(col)
    return cols


def parse_graphql_calendar(weeks: list[dict]) -> tuple[list[list[int]], list[tuple[str, int]]]:
    recent = weeks[-24:]
    cols = []
    day_totals = [0] * 7
    for w in weeks:
        for d in w.get("contributionDays", []):
            dt = datetime.datetime.strptime(d["date"], "%Y-%m-%d")
            # Python weekday: Mon=0..Sun=6 -> shift to Sun=0..Sat=6
            idx = (dt.weekday() + 1) % 7
            day_totals[idx] += int(d.get("contributionCount", 0))

    for w in recent:
        col = []
        for d in w.get("contributionDays", []):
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
    while len(cols) < 24:
        cols.insert(0, [0] * 7)

    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    return cols, list(zip(names, day_totals))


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
        "User-Agent": f"{USERNAME}-metrics-action",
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
    grid, weekday = parse_graphql_calendar(cal.get("weeks", []))
    created = datetime.datetime.strptime(user["createdAt"][:10], "%Y-%m-%d").strftime("%b %Y")
    return {
        "public_repos": user["allPublic"]["totalCount"],
        "original_repos": user["ownRepos"]["totalCount"],
        "contributions": f"{cal['totalContributions']:,}",
        "joined": created,
        "code_basis": f"Based on {total_mb:.1f} MB of code",
        "languages": normalize_languages(lang_bytes),
        "weekday": weekday,
        "calendar_note": f"Last 24 weeks · Live GraphQL ({datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')})",
        "grid": grid,
        "source": "graphql",
    }


def fetch_via_rest() -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-metrics-local",
    }
    user = http_json(f"https://api.github.com/users/{USERNAME}", headers)
    repos = http_json(f"https://api.github.com/users/{USERNAME}/repos?per_page=100", headers)
    own = [r for r in repos if not r.get("fork")]
    lang_counts: dict[str, int] = {}
    for r in own:
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1
    created = datetime.datetime.strptime(user["created_at"][:10], "%Y-%m-%d").strftime("%b %Y")
    return {
        "public_repos": int(user.get("public_repos", len(repos))),
        "original_repos": len(own),
        "contributions": "778+",
        "joined": created,
        "code_basis": "Repo count preview (live sync on Actions)",
        "languages": normalize_languages(lang_counts),
        "weekday": FALLBACK_STATS["weekday"],
        "calendar_note": "Activity preview (daily GraphQL sync on Actions)",
        "grid": build_preview_grid(),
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
        d = dict(FALLBACK_STATS)
        d["grid"] = build_preview_grid()
        return d


def info_icon(kind: str, stroke: str, x: int, y: int) -> str:
    if kind == "cal":
        inner = '<rect x="2" y="3" width="11" height="10" rx="1.8"/><line x1="2" y1="6.5" x2="13" y2="6.5"/>'
    elif kind == "repo":
        inner = '<path d="M3 2.5h8.5v10H3z"/><line x1="3" y1="10" x2="11.5" y2="10"/>'
    elif kind == "pulse":
        inner = '<polyline points="1.5 9 4.5 9 6.5 4 9.5 11.5 11 7.5 13.5 7.5"/>'
    else:
        inner = '<polyline points="5 4 2 7.5 5 11"/><polyline points="10 4 13 7.5 10 11"/>'
    return f'<g transform="translate({x},{y})" fill="none" stroke="{stroke}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">{inner}</g>'


def build_isometric_blocks(grid: list[list[int]], palette: list[tuple[str, str, str]]) -> str:
    """Render 24x7 isometric 3D extruded emerald blocks cleanly inside right panel."""
    # Tile vectors: guaranteed clearance inside y=[47..193], x=[515..770]
    dx_x, dx_y = 8.8, 4.1    # step along week axis (+x right, +y down)
    dy_x, dy_y = -8.8, 4.1   # step along weekday axis (-x left, +y down)
    origin_x = 568.0
    origin_y = 74.0
    heights = [2.0, 6.0, 11.0, 16.5, 22.0]

    blocks = []
    # Painter's algorithm: draw back-to-front (sum of indices increasing)
    for w in range(len(grid)):
        for d in range(7):
            lvl = grid[w][d]
            h = heights[lvl]
            top_c, left_c, right_c = palette[lvl]

            bx = origin_x + w * dx_x + d * dy_x
            by = origin_y + w * dx_y + d * dy_y

            # Diamond bottom vertices (center shifted by height)
            p_n = (bx, by - h)
            p_e = (bx + dx_x, by + dx_y - h)
            p_s = (bx + dx_x + dy_x, by + dx_y + dy_y - h)
            p_w = (bx + dy_x, by + dy_y - h)

            b_e = (bx + dx_x, by + dx_y)
            b_s = (bx + dx_x + dy_x, by + dx_y + dy_y)
            b_w = (bx + dy_x, by + dy_y)

            delay = (w * 0.14) + (d * 0.08)
            cls = "iso-block" if lvl > 0 else "iso-flat"
            top_pts = f"{p_n[0]:.1f},{p_n[1]:.1f} {p_e[0]:.1f},{p_e[1]:.1f} {p_s[0]:.1f},{p_s[1]:.1f} {p_w[0]:.1f},{p_w[1]:.1f}"
            left_pts = f"{p_w[0]:.1f},{p_w[1]:.1f} {p_s[0]:.1f},{p_s[1]:.1f} {b_s[0]:.1f},{b_s[1]:.1f} {b_w[0]:.1f},{b_w[1]:.1f}"
            right_pts = f"{p_s[0]:.1f},{p_s[1]:.1f} {p_e[0]:.1f},{p_e[1]:.1f} {b_e[0]:.1f},{b_e[1]:.1f} {b_s[0]:.1f},{b_s[1]:.1f}"

            style_attr = f' style="animation-delay:{delay:.2f}s"' if lvl > 0 else ""
            blocks.append(
                f'<g class="{cls}"{style_attr}>'
                f'<polygon points="{left_pts}" fill="{left_c}" />'
                f'<polygon points="{right_pts}" fill="{right_c}" />'
                f'<polygon points="{top_pts}" fill="{top_c}" />'
                f'</g>'
            )
    return "".join(blocks)


def build_metrics_svg(stats: dict, theme_name: str, t: dict) -> str:
    rows = [
        ("cal", f"Joined GitHub in {stats['joined']}"),
        ("repo", f"{stats['public_repos']} Public Repositories ({stats['original_repos']} original)"),
        ("pulse", f"{stats['contributions']} Contributions across active sprints"),
        ("code", "Focus: Web, Mobile, IoT & AI Systems"),
    ]
    rows_svg = []
    for i, (kind, text) in enumerate(rows):
        ry = 76 + i * 28
        rows_svg.append(info_icon(kind, t["muted"], 30, ry - 11))
        rows_svg.append(
            f'<text x="53" y="{ry}" font-family="{FONT_SANS}" font-size="12.2" fill="{t["text"]}">{escape(text)}</text>'
        )

    iso_svg = build_isometric_blocks(stats["grid"], t["iso"])

    # Bottom-Left: Weekday Emerald Vertical Bar Chart
    weekday = stats["weekday"]
    max_wd = max(1, max(v for _, v in weekday))
    bar_svg = []
    for i, (day, val) in enumerate(weekday):
        bx = 44 + i * 54
        bh = max(6, round((val / max_wd) * 62))
        by = 296 - bh
        delay = i * 0.08
        bar_svg.append(
            f'<text x="{bx + 12}" y="{by - 6}" text-anchor="middle" font-family="{FONT_SANS}" font-size="10" fill="{t["muted"]}">{val}</text>'
        )
        bar_svg.append(
            f'<rect class="wd-bar" x="{bx}" y="{by}" width="24" height="{bh}" rx="4" fill="{t["emerald"]}" style="animation-delay:{delay:.2f}s" />'
        )
        bar_svg.append(
            f'<text x="{bx + 12}" y="312" text-anchor="middle" font-family="{FONT_SANS}" font-size="10.2" fill="{t["muted"]}">{day}</text>'
        )

    # Bottom-Right: Most Used Languages Stacked Bar + 2-col Legend
    lx0, ly0, lw, lh = 468, 236, 402, 10
    clip_id = f"lang-v2-{theme_name}"
    langs = stats["languages"]
    segs = []
    leg = []
    cx = lx0
    for idx, (name, pct) in enumerate(langs):
        col = t["lang_colors"][idx % len(t["lang_colors"])]
        sw = max(2.0, (lx0 + lw - cx) if idx == len(langs) - 1 else lw * (pct / 100.0))
        segs.append(f'<rect x="{cx:.1f}" y="{ly0}" width="{sw:.1f}" height="{lh}" fill="{col}" />')
        cx += sw

        row = idx // 2
        c = idx % 2
        px = 468 + c * 206
        py = 268 + row * 21
        leg.append(f'<circle cx="{px + 4}" cy="{py - 3.5}" r="3.6" fill="{col}" />')
        leg.append(f'<text x="{px + 14}" y="{py}" font-family="{FONT_SANS}" font-size="11.4" fill="{t["text"]}">{escape(name)}</text>')
        leg.append(f'<text x="{px + 190}" y="{py}" text-anchor="end" font-family="{FONT_SANS}" font-size="11" fill="{t["muted"]}">{pct:.1f}%</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 342" width="900" height="342" role="img" aria-label="GitHub Activity, 3D Emerald Contributions Calendar, Weekday Bars and Languages for {USERNAME}">
  <defs>
    <clipPath id="{clip_id}">
      <rect x="{lx0}" y="{ly0}" width="{lw}" height="{lh}" rx="5" />
    </clipPath>
    <clipPath id="iso-clip-{theme_name}">
      <rect x="460" y="46" width="420" height="156" rx="6" />
    </clipPath>
  </defs>
  <style>
    .iso-block {{
      animation: isoWave 3.2s ease-in-out infinite;
    }}
    .wd-bar {{
      transform-origin: center 296px;
      animation: growBar 0.8s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}
    @keyframes isoWave {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-5px); }}
    }}
    @keyframes growBar {{
      from {{ transform: scaleY(0.1); opacity: 0.2; }}
      to {{ transform: scaleY(1); opacity: 1; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .iso-block, .wd-bar {{ animation: none !important; opacity: 1 !important; transform: none !important; }}
    }}
  </style>

  <!-- Outer Container -->
  <rect x="0.5" y="0.5" width="899" height="341" rx="12" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1" />

  <!-- Top Left: GitHub Activity Summary -->
  <text x="30" y="34" font-family="{FONT_SANS}" font-size="14" font-weight="600" fill="{t['text']}">GitHub Activity</text>
  {''.join(rows_svg)}

  <!-- Top Right: 3D Isometric Emerald Contributions Calendar -->
  <text x="468" y="34" font-family="{FONT_SANS}" font-size="14" font-weight="600" fill="{t['text']}">Contributions Calendar</text>
  <text x="870" y="34" text-anchor="end" font-family="{FONT_SANS}" font-size="9.8" fill="{t['muted']}">{escape(stats['calendar_note'])}</text>
  <g clip-path="url(#iso-clip-{theme_name})">
    {iso_svg}
  </g>

  <!-- Horizontal Divider -->
  <line x1="30" y1="206" x2="870" y2="206" stroke="{t['divider']}" stroke-width="1" />

  <!-- Vertical Lower Divider -->
  <line x1="444" y1="220" x2="444" y2="322" stroke="{t['divider']}" stroke-width="1" />

  <!-- Bottom Left: Activity by Day (Emerald Bars) -->
  <text x="30" y="228" font-family="{FONT_SANS}" font-size="13" font-weight="600" fill="{t['text']}">Activity by Day</text>
  {''.join(bar_svg)}

  <!-- Bottom Right: Most Used Languages -->
  <text x="468" y="228" font-family="{FONT_SANS}" font-size="13" font-weight="600" fill="{t['text']}">Most Used Languages</text>
  <rect x="{lx0}" y="{ly0}" width="{lw}" height="{lh}" rx="5" fill="{t['bar_bg']}" />
  <g clip-path="url(#{clip_id})">{''.join(segs)}</g>
  {''.join(leg)}
  <text x="870" y="328" text-anchor="end" font-family="{FONT_SANS}" font-size="9.6" fill="{t['muted']}">{escape(stats['code_basis'])}</text>
</svg>
"""


def main() -> None:
    stats = fetch_stats()
    for theme_name, t in THEMES.items():
        out_path = os.path.join(OUT_DIR, f"metrics-{theme_name}.svg")
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(build_metrics_svg(stats, theme_name, t))
        print(f"Wrote {out_path} (source={stats['source']})")


if __name__ == "__main__":
    main()
