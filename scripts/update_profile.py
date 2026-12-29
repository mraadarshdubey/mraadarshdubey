#!/usr/bin/env python3
"""
Live profile builder for github.com/mraadarshdubey
--------------------------------------------------
Runs on a schedule (GitHub Actions) and regenerates:

  * assets/metrics.svg  -> hand-drawn GitHub stats card (real numbers, GitHub API)
                           Self-hosted on purpose: third-party stat widgets
                           (github-readme-stats / trophy) rate-limit and break.
  * assets/footer.svg   -> Mumbai skyline reacting to LIVE weather
  * README.md           -> the small "live" status line (time + weather)

Pure standard library. GITHUB_TOKEN is used when present (higher rate limits);
every step degrades gracefully instead of writing a broken file.
"""

import json
import math
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "assets", "footer.template.svg")
FOOTER = os.path.join(ROOT, "assets", "footer.svg")
METRICS = os.path.join(ROOT, "assets", "metrics.svg")
README = os.path.join(ROOT, "README.md")

IST = timezone(timedelta(hours=5, minutes=30))
MUMBAI = {"lat": 19.0760, "lon": 72.8777}
LOGIN = os.environ.get("GH_LOGIN", "mraadarshdubey")

# palette (kept in sync with assets/hero.svg)
INK_BG = "#07070C"
INK_BG2 = "#0B0B14"
TEXT = "#E7E9F5"
MUTED = "#8E95B5"
FAINT = "#5B6183"
BLUE = "#6E8BFF"
VIOLET = "#B689FF"
GOLD = "#E9C46A"


# --------------------------------------------------------------------------- #
#  Weather (footer)
# --------------------------------------------------------------------------- #
def fetch_weather():
    """Return ((category, temp_c, description), is_day) using Open-Meteo."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={MUMBAI['lat']}&longitude={MUMBAI['lon']}"
        "&current=temperature_2m,weather_code,is_day&timezone=Asia%2FKolkata"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "profile-bot"})
        with urllib.request.urlopen(req, timeout=20) as r:
            cur = json.load(r)["current"]
        code = int(cur["weather_code"])
        temp = round(float(cur["temperature_2m"]))
        is_day = int(cur["is_day"]) == 1
    except Exception as e:  # network hiccup -> graceful default
        print(f"[weather] fallback ({e})")
        hour = datetime.now(IST).hour
        return ("clear", 29, "clear skies"), (6 <= hour < 19)

    if code in (95, 96, 99):
        cat, desc = "thunder", "thunderstorm"
    elif code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        cat, desc = "rain", "rain over Mumbai"
    elif code in (45, 48):
        cat, desc = "fog", "misty haze"
    elif code in (1, 2, 3):
        cat, desc = "clouds", "cloudy skies"
    else:
        cat, desc = "clear", "clear skies"
    return (cat, temp, desc), is_day


def weather_emoji(cat, is_day):
    return {
        "thunder": "⛈️",
        "rain": "🌧️",
        "fog": "🌫️",
        "clouds": "☁️",
        "clear": "☀️" if is_day else "🌙",
    }[cat]


def build_weather_svg(cat, is_day):
    """Return (sky_layer, foreground_layer) SVG snippets for the footer."""
    sky, fg = "", ""

    if cat == "clear" and is_day:
        sky += '<circle cx="800" cy="55" r="120" fill="url(#sunGlow)"/>'
        sky += '<circle cx="800" cy="55" r="16" fill="#FFD25A"/>'
        sky += ('<g stroke="#FFD25A" stroke-width="2" stroke-opacity="0.6" stroke-linecap="round">'
                '<animateTransform attributeName="transform" type="rotate" from="0 800 55" '
                'to="360 800 55" dur="40s" repeatCount="indefinite"/>')
        for ang in range(0, 360, 45):
            x1 = 800 + 22 * math.cos(math.radians(ang))
            y1 = 55 + 22 * math.sin(math.radians(ang))
            x2 = 800 + 32 * math.cos(math.radians(ang))
            y2 = 55 + 32 * math.sin(math.radians(ang))
            sky += f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>'
        sky += "</g>"
    elif not is_day and cat in ("clear", "clouds", "fog"):
        sky += ('<circle cx="800" cy="52" r="15" fill="#EDEFF7"/>'
                '<circle cx="795" cy="48" r="15" fill="#0D0D1A"/>')
        for cx, cy, dur in [(150, 44, 3.1), (260, 34, 3.9), (480, 40, 2.7),
                            (610, 30, 4.2), (700, 60, 3.4), (380, 66, 3.6)]:
            sky += (f'<circle cx="{cx}" cy="{cy}" r="1.2" fill="#F5F5F0">'
                    f'<animate attributeName="opacity" values="0.2;1;0.2" dur="{dur}s" '
                    'repeatCount="indefinite"/></circle>')

    if cat in ("clouds", "rain", "thunder", "fog"):
        def cloud(x, y, s, op, dur, begin=0):
            return (f'<g fill="#C9CEE0" fill-opacity="{op}" transform="translate({x},{y}) scale({s})">'
                    '<ellipse cx="0" cy="0" rx="26" ry="12"/><ellipse cx="20" cy="4" rx="20" ry="10"/>'
                    '<ellipse cx="-20" cy="4" rx="18" ry="9"/>'
                    f'<animateTransform attributeName="transform" additive="sum" type="translate" '
                    f'from="0 0" to="60 0" dur="{dur}s" begin="{begin}s" repeatCount="indefinite"/></g>')
        sky += cloud(180, 46, 1.0, 0.16, 26)
        sky += cloud(520, 34, 0.8, 0.13, 34, 4)
        sky += cloud(680, 58, 1.1, 0.18, 30, 2)

    if cat in ("rain", "thunder"):
        drops = ""
        for i in range(46):
            x = (i * 79 + 17) % 900
            dur = 0.55 + (i % 5) * 0.08
            begin = (i % 7) * 0.09
            drops += (
                f'<line x1="{x}" y1="-12" x2="{x-8}" y2="6" stroke="#9FC1FF" '
                f'stroke-width="1.1" stroke-opacity="0.55" stroke-linecap="round">'
                f'<animate attributeName="transform" attributeType="XML" type="translate" '
                f'from="0 0" to="-40 244" dur="{dur:.2f}s" begin="{begin:.2f}s" '
                'repeatCount="indefinite" additive="sum"/></line>'
            )
        fg += f'<g>{drops}</g>'

    if cat == "thunder":
        fg += ('<rect width="900" height="230" rx="16" fill="#EAF2FF" opacity="0">'
               '<animate attributeName="opacity" values="0;0;0.5;0;0.3;0" '
               'keyTimes="0;0.82;0.85;0.9;0.93;1" dur="6s" repeatCount="indefinite"/></rect>')

    if cat == "fog":
        fg += ('<rect x="0" y="140" width="900" height="90" fill="#AEB6C8" opacity="0.12">'
               '<animate attributeName="opacity" values="0.08;0.2;0.08" dur="7s" '
               'repeatCount="indefinite"/></rect>')

    return sky, fg


# --------------------------------------------------------------------------- #
#  GitHub metrics
# --------------------------------------------------------------------------- #
GQL = """
query($login:String!, $cursor:String) {
  user(login:$login) {
    followers { totalCount }
    pullRequests { totalCount }
    issues { totalCount }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar { totalContributions }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100, after: $cursor,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        isPrivate
        stargazerCount
        languages(first: 12, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""


def _gql(token, cursor=None):
    body = json.dumps({"query": GQL,
                       "variables": {"login": LOGIN, "cursor": cursor}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=40) as r:
        payload = json.load(r)
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def fetch_metrics():
    # METRICS_TOKEN (a PAT) sees private activity too; GITHUB_TOKEN is the public fallback.
    token = (os.environ.get("METRICS_TOKEN") or os.environ.get("GITHUB_TOKEN")
             or os.environ.get("GH_TOKEN"))
    if not token:
        print("[metrics] no token -> skipping metrics.svg")
        return None

    try:
        u = _gql(token)
        repos = list(u["repositories"]["nodes"])
        page = u["repositories"]["pageInfo"]
        guard = 0
        while page["hasNextPage"] and guard < 10:          # walk every repo, not just page 1
            guard += 1
            nxt = _gql(token, page["endCursor"])
            repos += nxt["repositories"]["nodes"]
            page = nxt["repositories"]["pageInfo"]
    except Exception as e:
        print(f"[metrics] request failed ({e})")
        return None

    stars = sum(r["stargazerCount"] for r in repos)
    public_repos = sum(1 for r in repos if not r["isPrivate"])

    langs = {}
    colors = {}
    for r in repos:
        for e in r["languages"]["edges"]:
            name = e["node"]["name"]
            langs[name] = langs.get(name, 0) + e["size"]
            colors[name] = e["node"]["color"] or BLUE

    cc = u["contributionsCollection"]
    contributions = cc["contributionCalendar"]["totalContributions"]
    commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]

    return {
        "contributions": contributions,
        "commits": commits,
        "repos_total": u["repositories"]["totalCount"],
        "public_repos": public_repos,
        "stars": stars,
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "followers": u["followers"]["totalCount"],
        "languages": sorted(langs.items(), key=lambda kv: kv[1], reverse=True),
        "colors": colors,
    }


def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def build_metrics_svg(m, now):
    """Hand-drawn stats card — no third-party service, never rate-limited."""
    W, H = 1200, 360
    tiles = [
        ("CONTRIBUTIONS", f"{m['contributions']:,}", "last 12 months", BLUE),
        ("COMMITS", f"{m['commits']:,}", "public + private", VIOLET),
        ("REPOSITORIES", f"{m['repos_total']:,}", f"{m['public_repos']} public", BLUE),
        ("STARS EARNED", f"{m['stars']:,}", "across projects", GOLD),
        ("LANGUAGES", f"{len(m['languages'])}", "shipped in production", VIOLET),
    ]

    p = []
    p.append(f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" '
             'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub metrics">')
    p.append(f'''<defs>
  <linearGradient id="mbg" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="{INK_BG}"/><stop offset="0.55" stop-color="{INK_BG2}"/><stop offset="1" stop-color="{INK_BG}"/>
  </linearGradient>
  <radialGradient id="mglow" cx="0.5" cy="0.5" r="0.5">
    <stop offset="0" stop-color="{BLUE}" stop-opacity="0.16"/><stop offset="1" stop-color="{BLUE}" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="mrule" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{BLUE}" stop-opacity="0.9"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/>
  </linearGradient>
  <clipPath id="barclip"><rect x="54" y="258" width="1092" height="12" rx="6"/></clipPath>
</defs>''')
    p.append(f'<rect width="{W}" height="{H}" rx="18" fill="url(#mbg)"/>')
    p.append('<circle cx="980" cy="20" r="220" fill="url(#mglow)"/>')
    p.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="18" fill="none" stroke="#FFFFFF" stroke-opacity="0.07"/>')

    f = "'Helvetica Neue',Helvetica,Arial,sans-serif"
    p.append(f'<g font-family="{f}">')

    # header
    p.append(f'<rect x="54" y="47" width="20" height="1" fill="{BLUE}"/>')
    p.append(f'<text x="84" y="51" font-size="12" letter-spacing="4" fill="{MUTED}">GITHUB &#183; SIGNALS</text>')
    p.append(f'<text x="{W-54}" y="51" font-size="11.5" letter-spacing="1.6" fill="{FAINT}" text-anchor="end">'
             f'SYNCED {now.strftime("%d %b %Y, %H:%M")} IST</text>')
    p.append(f'<rect x="54" y="72" width="1092" height="1" fill="url(#mrule)"/>')

    # stat tiles
    x = 54
    tile_w = 206
    gap = 15
    for label, value, sub, accent in tiles:
        p.append(f'<g transform="translate({x},100)">')
        p.append(f'<rect width="{tile_w}" height="120" rx="12" fill="#FFFFFF" fill-opacity="0.025" '
                 'stroke="#FFFFFF" stroke-opacity="0.06"/>')
        p.append(f'<rect x="16" y="22" width="18" height="2" rx="1" fill="{accent}" fill-opacity="0.9"/>')
        p.append(f'<text x="16" y="45" font-size="10.5" letter-spacing="2.4" fill="{MUTED}">{label}</text>')
        p.append(f'<text x="16" y="88" font-size="38" font-weight="700" fill="{TEXT}">{value}</text>')
        p.append(f'<text x="16" y="106" font-size="11.5" fill="{FAINT}">{sub}</text>')
        p.append('</g>')
        x += tile_w + gap

    # language bar
    langs = m["languages"][:6]
    total_all = sum(v for _, v in m["languages"]) or 1
    p.append(f'<text x="54" y="247" font-size="11" letter-spacing="3" fill="{MUTED}">LANGUAGE FOOTPRINT</text>')
    p.append(f'<text x="{W-54}" y="247" font-size="11" letter-spacing="1.4" fill="{FAINT}" text-anchor="end">'
             f'{len(m["languages"])} languages across {m["repos_total"]} repositories</text>')
    p.append('<g clip-path="url(#barclip)">')
    p.append('<rect x="54" y="258" width="1092" height="12" fill="#FFFFFF" fill-opacity="0.05"/>')
    bx = 54.0
    shown = 0
    for name, size in langs:
        w = 1092 * size / total_all
        col = m["colors"].get(name, BLUE)
        p.append(f'<rect x="{bx:.1f}" y="258" width="{w:.1f}" height="12" fill="{col}" fill-opacity="0.92"/>')
        bx += w
        shown += size
    rest = 1092 - (bx - 54)
    if rest > 0.5:
        p.append(f'<rect x="{bx:.1f}" y="258" width="{rest:.1f}" height="12" fill="#FFFFFF" fill-opacity="0.08"/>')
    p.append('</g>')

    # legend
    lx = 54
    for name, size in langs:
        pct = 100.0 * size / total_all
        col = m["colors"].get(name, BLUE)
        name_w = 7.4 * len(name)
        p.append(f'<g transform="translate({lx},296)">')
        p.append(f'<circle cx="5" cy="6" r="4.5" fill="{col}"/>')
        p.append(f'<text x="18" y="10" font-size="12.5" fill="{TEXT}">{esc(name)}</text>')
        p.append(f'<text x="{26 + name_w:.0f}" y="10" font-size="12" fill="{FAINT}">{pct:.1f}%</text>')
        p.append('</g>')
        lx += int(108 + name_w)

    # footer line
    p.append(f'<text x="54" y="333" font-size="11" letter-spacing="1.2" fill="{FAINT}">'
             f'Generated from the GitHub API by a scheduled workflow inside this repository '
             f'&#183; {m["followers"]:,} followers &#183; building in public since 2023</text>')
    p.append('</g></svg>')
    return "\n".join(p)


# --------------------------------------------------------------------------- #
#  README writers
# --------------------------------------------------------------------------- #
def greeting(now):
    h = now.hour
    if 5 <= h < 12:
        return "Good morning from Mumbai", "☀️"
    if 12 <= h < 17:
        return "Good afternoon from Mumbai", "🌤️"
    if 17 <= h < 21:
        return "Good evening from Mumbai", "🌆"
    return "Working late in Mumbai", "🌙"


def replace_block(text, name, content):
    pat = re.compile(f"(<!-- START:{name} -->).*?(<!-- END:{name} -->)", re.S)
    return pat.sub(lambda m: f"{m.group(1)}\n{content}\n{m.group(2)}", text)


def main():
    now = datetime.now(IST)
    (cat, temp, desc), is_day = fetch_weather()
    emoji = weather_emoji(cat, is_day)

    # ---- footer.svg ----
    sky, fg = build_weather_svg(cat, is_day)
    label = f"MUMBAI  ·  {emoji} {temp}°C  ·  {desc.upper()}  ·  LIVE"
    with open(TEMPLATE, encoding="utf-8") as f:
        svg = f.read()
    svg = (svg.replace("{{WEATHER_SKY}}", sky)
              .replace("{{WEATHER_FG}}", fg)
              .replace("{{WEATHER_LABEL}}", label))
    with open(FOOTER, "w", encoding="utf-8") as f:
        f.write(svg)

    # ---- metrics.svg ----
    m = fetch_metrics()
    if m:
        with open(METRICS, "w", encoding="utf-8") as f:
            f.write(build_metrics_svg(m, now))
        print(f"[metrics] {m['contributions']} contributions · {m['stars']} stars · "
              f"{m['repos_total']} repos · top lang {m['languages'][0][0] if m['languages'] else '-'}")

    # ---- README.md ----
    with open(README, encoding="utf-8") as f:
        md = f.read()

    g_text, g_emoji = greeting(now)
    live = (f"`{g_emoji} {g_text}` &nbsp; `{emoji} {temp}°C · {desc}` "
            f"&nbsp; `🕐 {now.strftime('%I:%M %p')} IST` &nbsp; `🟢 open to work`")
    md = replace_block(md, "LIVE", live)

    with open(README, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"[ok] {now:%Y-%m-%d %H:%M IST} | {cat} {temp}°C day={is_day}")


if __name__ == "__main__":
    main()
