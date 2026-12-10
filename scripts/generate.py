#!/usr/bin/env python3
"""
Hacker-themed GitHub profile generator.

Reads config.json, pulls your live stats from the GitHub GraphQL API,
and writes animated terminal-style SVG cards into assets/ plus README.md.

  python scripts/generate.py           # live data (needs GITHUB_TOKEN)
  python scripts/generate.py --demo    # fake data, for previewing locally
"""
import datetime as dt
import json
import os
import random
import sys
import textwrap
import urllib.request
from html import escape as _esc

try:
    import pyfiglet
except ImportError:  # the ASCII banner falls back to plain text
    pyfiglet = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

# ── theme ────────────────────────────────────────────────────────────────
W = 900
FONT = ("'JetBrains Mono','Fira Code','Cascadia Code','SF Mono',Consolas,"
        "'DejaVu Sans Mono',Menlo,monospace")
CW = 0.6                       # monospace char width / font size
G, G2, DIM = "#00ff41", "#00b32c", "#1d5c33"
CY, RED, AMBER = "#00e5ff", "#ff2a6d", "#ffb000"
BG, BAR, TXT, MUTED = "#0a0e14", "#10161d", "#c9d1d9", "#5c6773"
HEAT = ["#0f1a14", "#0e4429", "#006d32", "#26a641", "#39ff6a"]


def esc(s):
    return _esc(str(s), quote=True)


_uid = [0]


def uid(prefix="c"):
    _uid[0] += 1
    return f"{prefix}{_uid[0]}"


# ── shared building blocks ───────────────────────────────────────────────
def window(h, title, body, css=""):
    """Terminal window chrome + CRT scanlines + moving scan bar."""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" font-family="{FONT}" xml:space="preserve">
<defs>
  <filter id="glow" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <pattern id="scan" width="3" height="3" patternUnits="userSpaceOnUse"><rect width="3" height="1" fill="#000" opacity=".28"/></pattern>
  <linearGradient id="sweepg" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{G}" stop-opacity="0"/><stop offset=".5" stop-color="{G}" stop-opacity=".07"/><stop offset="1" stop-color="{G}" stop-opacity="0"/></linearGradient>
  <clipPath id="win"><rect x="1" y="35" width="{W-2}" height="{h-36}" rx="10"/></clipPath>
</defs>
<style>
  text{{white-space:pre}}
  .t{{fill:{TXT};font-size:14px}} .m{{fill:{MUTED};font-size:14px}}
  .g{{fill:{G};font-size:14px}} .c{{fill:{CY};font-size:14px}}
  .r{{fill:{RED};font-size:14px}} .a{{fill:{AMBER};font-size:14px}}
  .b{{font-weight:700}}
  .fi{{opacity:0;animation:fi .35s ease forwards}}
  @keyframes fi{{to{{opacity:1}}}}
  .cur{{animation:blink 1s steps(1) infinite}}
  @keyframes blink{{50%{{opacity:0}}}}
  .sweep{{animation:sweep 7s linear infinite}}
  @keyframes sweep{{from{{transform:translateY(-140px)}}to{{transform:translateY({h}px)}}}}
  .pulse{{animation:pulse 1.6s ease-in-out infinite}}
  @keyframes pulse{{50%{{opacity:.25}}}}
  {css}
</style>
<rect x="1" y="1" width="{W-2}" height="{h-2}" rx="10" fill="{BG}" stroke="{DIM}" stroke-width="1.5"/>
<path d="M1 11a10 10 0 0 1 10-10h{W-22}a10 10 0 0 1 10 10v24H1z" fill="{BAR}"/>
<circle cx="22" cy="18" r="6" fill="#ff5f56"/><circle cx="42" cy="18" r="6" fill="#ffbd2e"/><circle cx="62" cy="18" r="6" fill="#27c93f"/>
<text x="{W/2}" y="23" text-anchor="middle" fill="{MUTED}" font-size="13">{esc(title)}</text>
<line x1="1" y1="35" x2="{W-1}" y2="35" stroke="{DIM}"/>
<g clip-path="url(#win)">
{body}
<rect x="1" y="35" width="{W-2}" height="{h-36}" fill="url(#scan)"/>
<rect class="sweep" x="1" y="0" width="{W-2}" height="140" fill="url(#sweepg)"/>
</g>
</svg>'''


def typed(x, y, text, cls="t", begin=0.0, cps=32, fs=14, cursor=True):
    """Text that types itself out once, char by char, with a cursor."""
    cid = uid("ty")
    cw = fs * CW
    n = max(len(text), 1)
    dur = max(n / cps, 0.1)
    vals = [i * cw for i in range(n)] + [W]
    v = ";".join(f"{a:.1f}" for a in vals)
    out = (f'<clipPath id="{cid}"><rect x="{x}" y="{y - fs}" height="{fs * 1.5}" width="0">'
           f'<animate attributeName="width" values="{v}" begin="{begin:.2f}s" dur="{dur:.2f}s" '
           f'calcMode="discrete" fill="freeze"/></rect></clipPath>'
           f'<text x="{x}" y="{y}" class="{cls}" clip-path="url(#{cid})">{esc(text)}</text>')
    if cursor:
        cx = ";".join(f"{x + i * cw:.1f}" for i in range(n + 1))
        out += (f'<rect y="{y - fs + 2}" width="{cw:.1f}" height="{fs}" fill="{G}" opacity="0">'
                f'<animate attributeName="x" values="{cx}" begin="{begin:.2f}s" dur="{dur:.2f}s" calcMode="discrete" fill="freeze"/>'
                f'<set attributeName="opacity" to="1" begin="{begin:.2f}s"/>'
                f'<set attributeName="opacity" to="0" begin="{begin + dur + 0.25:.2f}s"/></rect>')
    return out, dur


def fade(inner, delay):
    return f'<g class="fi" style="animation-delay:{delay:.2f}s">{inner}</g>'


def prompt(user, host="github"):
    return (f'<tspan fill="{G}" font-weight="700">{esc(user)}@{host}</tspan>'
            f'<tspan fill="{MUTED}">:</tspan><tspan fill="{CY}">~</tspan>'
            f'<tspan fill="{MUTED}">$ </tspan>')


def plen(user, host="github"):
    return len(f"{user}@{host}:~$ ")


# ── data ─────────────────────────────────────────────────────────────────
QUERY = """
query($login: String!) {
  user(login: $login) {
    login name createdAt
    followers { totalCount } following { totalCount }
    pullRequests { totalCount } issues { totalCount }
    repositories(ownerAffiliations: OWNER, isFork: false, first: 100,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      totalCount
      nodes { stargazerCount forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } } } }
    }
    contributionsCollection {
      totalCommitContributions restrictedContributionsCount
      contributionCalendar { totalContributions
        weeks { contributionDays { date contributionCount } } }
    }
  }
}"""


def fetch(username, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": username}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "hacker-profile-generator"})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    u = payload["data"]["user"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            n = e["node"]["name"]
            langs.setdefault(n, [0, e["node"]["color"] or G])[0] += e["size"]
    cc = u["contributionsCollection"]
    days = [(d["date"], d["contributionCount"])
            for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    return {
        "login": u["login"], "created": u["createdAt"][:10],
        "followers": u["followers"]["totalCount"], "following": u["following"]["totalCount"],
        "prs": u["pullRequests"]["totalCount"], "issues": u["issues"]["totalCount"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "forks": sum(r["forkCount"] for r in u["repositories"]["nodes"]),
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "total": cc["contributionCalendar"]["totalContributions"],
        "days": days,
        "langs": sorted(([k, v[0], v[1]] for k, v in langs.items()), key=lambda x: -x[1]),
    }


def demo(username):
    rnd = random.Random(42)
    today = dt.date.today()
    start = today - dt.timedelta(days=today.weekday() + 1 + 52 * 7)
    days = []
    d = start
    while d <= today:
        burst = 1 + 2.5 * (d.month in (3, 4, 9, 10))
        c = 0 if rnd.random() < 0.45 else int(rnd.expovariate(1 / (2.2 * burst)))
        days.append((d.isoformat(), c))
        d += dt.timedelta(days=1)
    return {
        "login": username, "created": "2022-08-14", "followers": 168, "following": 42,
        "prs": 37, "issues": 21, "repos": 24, "stars": 124, "forks": 19, "commits": 577,
        "total": sum(c for _, c in days), "days": days,
        "langs": [["Python", 52, "#3572A5"], ["Java", 21, "#b07219"], ["JavaScript", 14, "#f1e05a"],
                  ["TypeScript", 7, "#3178c6"], ["Shell", 4, "#89e051"], ["Dockerfile", 2, "#384d54"]],
    }


def streaks(days):
    counts = [c for _, c in days]
    if counts and counts[-1] == 0:          # today not done yet: don't break the streak
        counts = counts[:-1]
    cur = 0
    for c in reversed(counts):
        if c == 0:
            break
        cur += 1
    best = run = 0
    for c in counts:
        run = run + 1 if c else 0
        best = max(best, run)
    return cur, best


# ── cards ────────────────────────────────────────────────────────────────
def matrix_rain(h, cols=58, seed=7):
    rnd = random.Random(seed)
    chars = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎ0123456789<>/{}[]$#*+="
    out = []
    for c in range(cols):
        x = 10 + c * (W - 20) / cols
        n = rnd.randint(6, 20)
        spans = []
        for i in range(n):
            fill = ' fill="#d4ffe0"' if i == n - 1 else ""
            spans.append(f'<tspan x="{x:.1f}" dy="13"{fill}>{esc(rnd.choice(chars))}</tspan>')
        dur = rnd.uniform(6, 15)
        out.append(f'<text class="rain" font-size="12" fill="{G}" opacity="{rnd.uniform(.25, 1):.2f}" '
                   f'style="animation-duration:{dur:.1f}s;animation-delay:-{rnd.uniform(0, dur):.1f}s">'
                   f'{"".join(spans)}</text>')
    css = (f".rain{{animation:rain linear infinite}}"
           f"@keyframes rain{{from{{transform:translateY(-300px)}}to{{transform:translateY({h + 20}px)}}}}")
    return f'<g opacity=".16">{"".join(out)}</g>', css


def card_header(cfg, d):
    user = d["login"]
    label = (cfg.get("ascii_name") or cfg["name"]).upper()
    if pyfiglet:
        art = pyfiglet.figlet_format(label, font="ansi_shadow", width=400).rstrip("\n").split("\n")
    else:
        art = [label]
    art = [l.rstrip() for l in art if l.strip()]
    longest = max(len(l) for l in art)
    afs = min(15.0, (W - 80) / (longest * CW))
    x0, y = 30, 66

    body = []
    rain, rain_css = matrix_rain(1000)
    body.append(rain)

    # 1. command
    body.append(f'<text x="{x0}" y="{y}" class="t">{prompt(user)}</text>')
    t, dur = typed(x0 + plen(user) * 14 * CW, y, f"./init_profile.sh --target {user}", "t", 0.4)
    body.append(t)
    clock = 0.4 + dur + 0.3

    # 2. boot log
    mods = " · ".join(cfg.get("modules", [])[:8])
    boot = [
        ("OK", "Mounting /dev/brain", "done"),
        ("OK", f"Loading modules: {mods}", ""),
        ("OK", "Bypassing mainframe firewall", "ACCESS GRANTED"),
    ]
    for tag, msg, tail in boot:
        y += 22
        dots = "." * max(2, 46 - len(msg)) if tail else ""
        tail_cls = "r b" if "ACCESS" in tail else "m"
        line = (f'<text x="{x0}" y="{y}" class="t"><tspan fill="{MUTED}">[ </tspan>'
                f'<tspan fill="{G}" font-weight="700">{tag}</tspan><tspan fill="{MUTED}"> ] </tspan>'
                f'{esc(msg)} <tspan fill="{MUTED}">{dots}</tspan> <tspan class="{tail_cls}">{esc(tail)}</tspan></text>')
        body.append(fade(line, clock))
        clock += 0.35

    # 3. glitching ASCII banner
    y += 22
    lh = afs * 1.08
    def art_text(cls):
        spans = "".join(f'<tspan x="{x0}" dy="{lh:.2f}">{esc(l)}</tspan>' for l in art)
        return f'<text x="{x0}" y="{y}" font-size="{afs:.2f}" class="{cls}">{spans}</text>'
    banner = (f'<g class="gA">{art_text("ga")}</g><g class="gB">{art_text("gb")}</g>'
              f'<g class="gM" filter="url(#glow)">{art_text("gm")}</g>')
    body.append(fade(banner, clock))
    clock += 0.5
    y += lh * len(art) + 30

    # 4. role + rotating taglines
    body.append(fade(f'<text x="{x0}" y="{y}" class="c b" font-size="15">// {esc(cfg["role"])}</text>', clock))
    y += 26
    body.append(fade(f'<text x="{x0}" y="{y}" class="a b">&gt;</text>', clock))
    body.append(rotating(x0 + 2 * 14 * CW, y, cfg.get("taglines") or ["hello, world"], clock + 0.3))
    y += 32

    # 5. status bar
    years = max(0, (dt.date.today() - dt.date.fromisoformat(d["created"])).days) / 365.25
    stat = (f'<rect x="20" y="{y - 17}" width="{W - 40}" height="26" rx="4" fill="#0d1a12" stroke="{DIM}"/>'
            f'<circle class="pulse" cx="38" cy="{y - 4}" r="5" fill="{G}"/>'
            f'<text x="52" y="{y}" class="t" font-size="13"><tspan fill="{G}" font-weight="700">ONLINE</tspan>'
            f'<tspan fill="{MUTED}">  │  </tspan>uptime: {years:.1f}y'
            f'<tspan fill="{MUTED}">  │  </tspan>loc: {esc(cfg.get("location", "earth"))}'
            f'<tspan fill="{MUTED}">  │  </tspan>repos: {d["repos"]}'
            f'<tspan fill="{MUTED}">  │  </tspan>threat level: <tspan fill="{RED}" font-weight="700">HARMLESS</tspan></text>')
    body.append(fade(stat, clock + 0.4))
    h = int(y + 26)

    css = rain_css + f"""
    .gm{{fill:{G}}} .ga{{fill:{RED}}} .gb{{fill:{CY}}}
    .gA,.gB{{opacity:0}}
    .gA{{animation:gA 3.2s infinite}} .gB{{animation:gB 3.2s infinite}} .gM{{animation:gM 3.2s infinite}}
    @keyframes gA{{0%,84%,100%{{opacity:0;transform:none}}85%{{opacity:.85;transform:translate(-5px,1px)}}88%{{opacity:.85;transform:translate(4px,-1px)}}91%{{opacity:.6;transform:translate(-2px,0)}}93%{{opacity:0}}}}
    @keyframes gB{{0%,84%,100%{{opacity:0;transform:none}}86%{{opacity:.85;transform:translate(5px,-1px)}}89%{{opacity:.85;transform:translate(-3px,1px)}}92%{{opacity:.5;transform:translate(2px,0)}}94%{{opacity:0}}}}
    @keyframes gM{{0%,84%,100%{{transform:none}}86%{{transform:translateX(3px) skewX(-6deg)}}89%{{transform:translateX(-3px)}}92%{{transform:none}}}}
    """
    return window(h, f"root@{user}: ~/profile — zsh", "\n".join(body), css)


def rotating(x, y, lines, begin, slot=4.2, fs=14):
    """Types a line, holds it, deletes it, moves to the next. Loops forever."""
    cw = fs * CW
    T = slot * len(lines)
    cur_t, cur_v = [], []
    out = []
    for i, line in enumerate(lines):
        n = len(line)
        s = i * slot
        typ = min(1.8, n * 0.055)
        dele = min(0.6, n * 0.02)
        hold_end = s + slot - dele - 0.25
        ts, vs = [0.0], [0.0]
        for k in range(1, n + 1):
            ts.append(s + typ * k / n + 0.001); vs.append(k * cw)
        for k in range(n - 1, -1, -1):
            ts.append(hold_end + dele * (n - k) / n); vs.append(k * cw)
        ts = [t / T for t in ts]
        # clip for this line (opens wider than the line at full length to forgive font metrics)
        clipv = [v if v < n * cw else W for v in vs]
        cid = uid("rot")
        out.append(f'<clipPath id="{cid}"><rect x="{x}" y="{y - fs}" height="{fs * 1.5}" width="0">'
                   f'<animate attributeName="width" values="{";".join(f"{v:.1f}" for v in clipv)}" '
                   f'keyTimes="{";".join(f"{t:.5f}" for t in ts)}" dur="{T}s" begin="{begin:.2f}s" '
                   f'calcMode="discrete" repeatCount="indefinite"/></rect></clipPath>'
                   f'<text x="{x}" y="{y}" class="t" clip-path="url(#{cid})">{esc(line)}</text>')
        cur_t += ts[1:]; cur_v += vs[1:]
    pts = sorted(zip(cur_t, cur_v))
    kt = "0;" + ";".join(f"{t:.5f}" for t, _ in pts)
    kv = f"{x:.1f};" + ";".join(f"{x + v:.1f}" for _, v in pts)
    out.append(f'<rect class="cur" x="{x}" y="{y - fs + 2}" width="{cw:.1f}" height="{fs}" fill="{G}">'
               f'<animate attributeName="x" values="{kv}" keyTimes="{kt}" dur="{T}s" begin="{begin:.2f}s" '
               f'calcMode="discrete" repeatCount="indefinite"/></rect>')
    return "".join(out)


def card_about(cfg, d):
    user = d["login"]
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt("visitor", "internet")}</text>']
    t, dur = typed(x0 + plen("visitor", "internet") * 14 * CW, y, f"ssh guest@{user}.dev", "t", 0.4)
    body.append(t)
    clock = 0.4 + dur + 0.4
    for cls, msg in [("m", f"Connecting to {user}.dev:22 ..."),
                     ("g", "Connection ESTABLISHED · channel encrypted (AES-256)"),
                     ("m", "Authenticated as guest · clearance: VISITOR · type 'help' for nothing")]:
        y += 22
        body.append(fade(f'<text x="{x0}" y="{y}" class="{cls}">{esc(msg)}</text>', clock))
        clock += 0.35
    y += 12
    wrap = int((W - 60 - (len(user) + 5) * 14 * CW) / (14 * CW))
    for qa in cfg.get("chat", []):
        y += 30
        body.append(fade(f'<text x="{x0}" y="{y}" class="c b">[guest] &gt;</text>', clock))
        t, dur = typed(x0 + 11 * 14 * CW, y, qa["q"], "c", clock, cps=24)
        body.append(t)
        clock += dur + 0.45
        lines = textwrap.wrap(qa["a"], wrap) or [""]
        for j, ln in enumerate(lines):
            y += 22 if j else 24
            tag = f'<tspan fill="{G}" font-weight="700">[{esc(user)}] &gt; </tspan>' if j == 0 else \
                  " " * (len(user) + 5)
            body.append(fade(f'<text x="{x0}" y="{y}" class="t">{tag}{esc(ln)}</text>', clock))
            clock += 0.12
        clock += 0.35
    y += 34
    body.append(fade(f'<text x="{x0}" y="{y}" class="t">{prompt("visitor", "internet")}'
                     f'</text><rect class="cur" x="{x0 + plen("visitor", "internet") * 14 * CW:.1f}" '
                     f'y="{y - 12}" width="8.4" height="14" fill="{G}"/>', clock))
    return window(int(y + 26), f"ssh guest@{user}.dev — secure shell", "\n".join(body))


SKULL = r"""
      ▄▄████████▄▄
    ▄██████████████▄
   ████████████████████
  ██████▀▀▀████▀▀▀██████
  █████  ◉  ██  ◉  █████
  ██████▄▄▄█▀▀█▄▄▄██████
   ▀████████▄▄████████▀
     ███ ▀██████▀ ███
     ██ █ █ ██ █ █ ██
      ▀▀▄▄▄▄▄▄▄▄▄▄▀▀
""".strip("\n").split("\n")


def card_stats(cfg, d):
    user = d["login"]
    cur, best = streaks(d["days"])
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt(user)}</text>']
    t, dur = typed(x0 + plen(user) * 14 * CW, y, "neofetch --github", "t", 0.3)
    body.append(t)
    clock = 0.3 + dur + 0.3

    sy = y + 30
    skull = "".join(f'<tspan x="{x0 + 6}" dy="15">{esc(l)}</tspan>' for l in SKULL)
    body.append(fade(f'<text x="{x0}" y="{sy - 4}" font-size="13" fill="{G}" filter="url(#glow)">{skull}</text>', clock))
    body.append(fade(f'<text x="{x0 + 20}" y="{sy + 15 * len(SKULL) + 22}" class="m" font-size="12">'
                     f'[ root access: denied ]</text>', clock + 0.4))

    rx = 345
    ry = sy
    rows = [
        (None, f"{user}@github"),
        (None, "─" * (len(user) + 7)),
        ("Name", cfg["name"]),
        ("Role", cfg["role"]),
        ("Repos", f"{d['repos']}  (★ {d['stars']} stars · ⑂ {d['forks']} forks)"),
        ("Followers", f"{d['followers']}  ·  following {d['following']}"),
        ("Commits", f"{d['commits']}  (this year)"),
        ("PRs / Issues", f"{d['prs']} / {d['issues']}"),
        ("Contribs", f"{d['total']}  (last 365 days)"),
        ("Streak", f"{cur} day{'s' if cur != 1 else ''} current  ·  {best} longest"),
        ("Shell", "zsh 5.9 + caffeine"),
    ]
    for i, (k, v) in enumerate(rows):
        if k is None:
            cls = "g b" if i == 0 else "m"
            line = f'<text x="{rx}" y="{ry}" class="{cls}">{esc(v)}</text>'
        else:
            line = (f'<text x="{rx}" y="{ry}" class="t"><tspan fill="{G}" font-weight="700">{esc(k)}</tspan>'
                    f'<tspan fill="{MUTED}">: </tspan>{esc(v)}</text>')
        body.append(fade(line, clock + i * 0.07))
        ry += 21
    clock += len(rows) * 0.07 + 0.2

    # language bars
    ry += 12
    body.append(fade(f'<text x="{rx}" y="{ry}" class="g b">Top languages</text>', clock))
    langs = d["langs"][:6]
    tot = sum(l[1] for l in d["langs"]) or 1
    cells = 22
    for i, (name, size, color) in enumerate(langs):
        ry += 22
        pct = 100 * size / tot
        filled = max(1, round(pct / 100 * cells))
        row = [f'<circle cx="{rx + 5}" cy="{ry - 5}" r="5" fill="{color}"/>',
               f'<text x="{rx + 18}" y="{ry}" class="t" font-size="13">{esc(name[:12])}</text>']
        for c in range(cells):
            on = c < filled
            row.append(f'<rect x="{rx + 130 + c * 11}" y="{ry - 11}" width="9" height="12" rx="1.5" '
                       f'fill="{G if on else "#16241b"}"'
                       + (f' class="fi" style="animation-delay:{clock + 0.2 + i * 0.1 + c * 0.03:.2f}s"' if on else "")
                       + "/>")
        row.append(f'<text x="{rx + 130 + cells * 11 + 10}" y="{ry}" class="m" font-size="13">{pct:5.1f}%</text>')
        body.append(fade("".join(row), clock + i * 0.1))
    clock += 0.9
    ry += 30
    pal = [RED, AMBER, "#f1fa8c", G, CY, "#3b82f6", "#bd93f9", TXT]
    blocks = "".join(f'<rect x="{rx + i * 30}" y="{ry - 14}" width="26" height="16" fill="{c}"/>' for i, c in enumerate(pal))
    body.append(fade(blocks, clock))
    h = int(max(ry, sy + 15 * len(SKULL) + 30) + 26)
    return window(h, f"{user}@github: ~ — neofetch", "\n".join(body))


def card_activity(d):
    user = d["login"]
    days = d["days"][-371:]
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt(user)}</text>']
    t, dur = typed(x0 + plen(user) * 14 * CW, y, 'git log --since="1 year ago" | ./analyze --live', "t", 0.3)
    body.append(t)
    clock = 0.3 + dur + 0.2

    # weekly traffic graph
    weeks = [sum(c for _, c in days[i:i + 7]) for i in range(0, len(days), 7)]
    gx, gy, gw, gh = 50, y + 46, W - 90, 120
    mx = max(weeks + [1])
    grid = []
    for k in range(5):
        yy = gy + gh * k / 4
        grid.append(f'<line x1="{gx}" y1="{yy:.1f}" x2="{gx + gw}" y2="{yy:.1f}" stroke="#14301f" stroke-dasharray="3 4"/>')
        grid.append(f'<text x="{gx - 8}" y="{yy + 4:.1f}" text-anchor="end" class="m" font-size="10">{round(mx * (4 - k) / 4)}</text>')
    pts = [(gx + gw * i / max(len(weeks) - 1, 1), gy + gh - gh * w / mx) for i, w in enumerate(weeks)]
    poly = " ".join(f"{a:.1f},{b:.1f}" for a, b in pts)
    area = f"{gx},{gy + gh} {poly} {gx + gw},{gy + gh}"
    plen_ = sum(((pts[i + 1][0] - pts[i][0]) ** 2 + (pts[i + 1][1] - pts[i][1]) ** 2) ** .5 for i in range(len(pts) - 1))
    pk = max(range(len(weeks)), key=lambda i: weeks[i])
    graph = ("".join(grid)
             + f'<defs><linearGradient id="ar" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="{G}" stop-opacity=".35"/>'
               f'<stop offset="1" stop-color="{G}" stop-opacity="0"/></linearGradient></defs>'
             + fade(f'<polygon points="{area}" fill="url(#ar)"/>', clock + 1.4)
             + f'<polyline points="{poly}" fill="none" stroke="{G}" stroke-width="2" filter="url(#glow)" '
               f'stroke-dasharray="{plen_:.0f}" stroke-dashoffset="{plen_:.0f}" class="draw" style="animation-delay:{clock:.2f}s"/>'
             + fade(f'<circle cx="{pts[pk][0]:.1f}" cy="{pts[pk][1]:.1f}" r="4" fill="{RED}" class="pulse"/>'
                    f'<text x="{min(pts[pk][0] + 8, W - 150):.1f}" y="{max(pts[pk][1] - 8, gy + 10):.1f}" class="r" font-size="11">peak: {weeks[pk]}/wk</text>', clock + 1.6)
             + f'<text x="{gx - 20}" y="{gy - 20}" class="m" font-size="11">weekly commit traffic</text>')
    body.append(graph)

    # heatmap
    hy = gy + gh + 34
    body.append(f'<text x="{gx}" y="{hy - 8}" class="m" font-size="11">contribution matrix</text>')
    nz = sorted(c for _, c in days if c)
    q = [nz[int(len(nz) * f)] if nz else 1 for f in (.25, .5, .75)]
    first = dt.date.fromisoformat(days[0][0])
    offset = (first.weekday() + 1) % 7
    size, gap = 12, 3
    for i, (ds, c) in enumerate(days):
        idx = i + offset
        col, row = idx // 7, idx % 7
        lvl = 0 if c == 0 else 1 + sum(c > v for v in q)
        delay = clock + 0.6 + col * 0.025
        body.append(f'<rect x="{gx + col * (size + gap)}" y="{hy + row * (size + gap)}" width="{size}" height="{size}" '
                    f'rx="2" fill="{HEAT[lvl]}" class="fi" style="animation-delay:{delay:.2f}s"><title>{ds}: {c}</title></rect>')
    ey = hy + 7 * (size + gap) + 26
    active = sum(1 for _, c in days if c)
    bd = max(days, key=lambda x: x[1])
    cur, best = streaks(d["days"])
    summary = (f'<text x="{gx}" y="{ey}" class="t" font-size="13">'
               f'<tspan fill="{G}" font-weight="700">total</tspan> {sum(c for _, c in days)}'
               f'<tspan fill="{MUTED}">  │  </tspan><tspan fill="{G}" font-weight="700">active days</tspan> {active}'
               f'<tspan fill="{MUTED}">  │  </tspan><tspan fill="{G}" font-weight="700">best day</tspan> {bd[1]} ({bd[0]})'
               f'<tspan fill="{MUTED}">  │  </tspan><tspan fill="{AMBER}" font-weight="700">streak</tspan> {cur}d / max {best}d</text>')
    legend = "".join(f'<rect x="{W - 150 + i * 16}" y="{ey + 12}" width="12" height="12" rx="2" fill="{c}"/>' for i, c in enumerate(HEAT))
    body.append(fade(summary + f'<text x="{W - 195}" y="{ey + 22}" class="m" font-size="11">less</text>{legend}'
                     f'<text x="{W - 66}" y="{ey + 22}" class="m" font-size="11">more</text>', clock + 1.6))
    css = ".draw{animation:draw 2.2s ease forwards}@keyframes draw{to{stroke-dashoffset:0}}"
    return window(int(ey + 44), f"{user}@github: ~ — activity monitor", "\n".join(body), css)


ACH = [  # name, icon, metric, tiers
    ("COMMIT_MACHINE", "⌨", "total", [100, 300, 700, 1500]),
    ("STARGAZER", "★", "stars", [5, 25, 100, 500]),
    ("POLYGLOT", "{ }", "nlangs", [3, 5, 8, 12]),
    ("ARCHITECT", "▣", "repos", [5, 15, 30, 60]),
    ("INFLUENCER", "◉", "followers", [10, 50, 150, 500]),
    ("MERGE_MASTER", "⑂", "prs", [1, 10, 50, 150]),
    ("STREAK_DAEMON", "⚡", "best", [7, 30, 100, 365]),
    ("BUG_HUNTER", "✖", "issues", [1, 10, 40, 100]),
]
RANKS = ["C", "B", "A", "S"]


def card_achievements(d):
    user = d["login"]
    m = dict(d)
    m["nlangs"] = len(d["langs"])
    m["best"] = streaks(d["days"])[1]
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt(user)}</text>']
    t, dur = typed(x0 + plen(user) * 14 * CW, y, "./achievements --list --unlocked", "t", 0.3)
    body.append(t)
    clock = 0.3 + dur + 0.3
    bw, bh, gap = 200, 118, 13
    unlocked = 0
    for i, (name, icon, key, tiers) in enumerate(ACH):
        v = m[key]
        tier = sum(v >= t for t in tiers)
        unlocked += tier > 0
        bx = x0 + (i % 4) * (bw + gap)
        by = y + 24 + (i // 4) * (bh + gap)
        on = tier > 0
        col = G if on else "#3a4450"
        nxt = tiers[tier] if tier < 4 else tiers[-1]
        prev = tiers[tier - 1] if tier else 0
        prog = 1.0 if tier == 4 else max(0, min(1, (v - prev) / max(nxt - prev, 1)))
        rank = RANKS[tier - 1] if on else "--"
        rank_col = {"S": RED, "A": AMBER, "B": CY, "C": G}.get(rank, "#3a4450")
        glow = ' filter="url(#glow)"' if on else ""
        unit = {"total": "contribs", "nlangs": "langs", "best": "day streak"}.get(key, key)
        progress_txt = "MAXED OUT" if tier == 4 else f"{v} / {nxt} {unit}"
        g = [f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="{"#0c1a11" if on else "#0d1117"}" stroke="{col}" stroke-opacity="{.9 if on else .5}"/>',
             f'<text x="{bx + 14}" y="{by + 34}" font-size="24" fill="{col}"{glow}>{esc(icon)}</text>',
             f'<text x="{bx + bw - 16}" y="{by + 38}" text-anchor="end" font-size="30" font-weight="800" fill="{rank_col}"{glow}>{rank}</text>',
             f'<text x="{bx + 14}" y="{by + 62}" font-size="13" font-weight="700" fill="{col}">{name}</text>',
             f'<text x="{bx + 14}" y="{by + 81}" font-size="11" fill="{MUTED}">'
             f'{progress_txt}</text>',
             f'<rect x="{bx + 14}" y="{by + 92}" width="{bw - 28}" height="8" rx="2" fill="#16241b"/>',
             f'<rect x="{bx + 14}" y="{by + 92}" width="{(bw - 28) * prog:.1f}" height="8" rx="2" fill="{col}" class="grow" '
             f'style="animation-delay:{clock + i * 0.12:.2f}s"/>']
        if not on:
            g.append(f'<text x="{bx + bw - 16}" y="{by + 62}" text-anchor="end" font-size="10" fill="{RED}" opacity=".8">[LOCKED]</text>')
        body.append(fade("".join(g), clock + i * 0.12))
    ey = y + 24 + 2 * (bh + gap) + 14
    body.append(fade(f'<text x="{x0}" y="{ey}" class="t" font-size="13"><tspan fill="{G}" font-weight="700">{unlocked}/{len(ACH)}</tspan>'
                     f' achievements unlocked<tspan fill="{MUTED}">  ·  ranks: C → B → A → S  ·  auto-updated daily</tspan></text>',
                     clock + 1.2))
    css = (".grow{transform-box:fill-box;transform-origin:left;transform:scaleX(0);animation:grow 1s ease forwards}"
           "@keyframes grow{to{transform:scaleX(1)}}")
    return window(int(ey + 24), f"{user}@github: ~ — achievements", "\n".join(body), css)


def card_projects(cfg, d):
    user = d["login"]
    projects = cfg.get("projects", [])
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt(user)}</text>']
    t, dur = typed(x0 + plen(user) * 14 * CW, y, "ls -la ~/projects/ --featured", "t", 0.3)
    body.append(t)
    clock = 0.3 + dur + 0.3
    y += 24
    body.append(fade(f'<text x="{x0}" y="{y}" class="m" font-size="13">total {len(projects)}</text>', clock))
    namew = max([len(p["name"]) for p in projects] + [8]) + 2
    for i, p in enumerate(projects):
        y += 28
        tag = p.get("tag", "")
        line = (f'<text x="{x0}" y="{y}" class="t" font-size="13"><tspan fill="{MUTED}">drwxr-xr-x  {esc(user)}  </tspan>'
                f'<tspan fill="{CY}" font-weight="700">{esc((p["name"] + "/").ljust(namew))}</tspan>'
                f'<tspan fill="{AMBER}">{esc(tag)}</tspan></text>')
        pad = " " * (12 + len(user) + 2)
        for ln in textwrap.wrap(p.get("desc", ""), int((W - 60) / (13 * 0.66)) - len(pad) - 2)[:2]:
            y += 18
            line += f'<text x="{x0}" y="{y}" class="m" font-size="13">{pad}# {esc(ln)}</text>'
        y += 4
        body.append(fade(line, clock + 0.2 + i * 0.18))
    y += 34
    body.append(fade(f'<text x="{x0}" y="{y}" class="g" font-size="13">// click the links below the window to open each repo</text>',
                     clock + 0.4 + len(projects) * 0.18))
    return window(int(y + 24), f"{user}@github: ~/projects", "\n".join(body))


def card_footer(d):
    user = d["login"]
    x0, y = 30, 66
    body = [f'<text x="{x0}" y="{y}" class="t">{prompt("visitor", "internet")}</text>']
    t, dur = typed(x0 + plen("visitor", "internet") * 14 * CW, y, "exit", "t", 0.5, cps=8)
    body.append(t)
    c = 0.5 + dur + 0.4
    body.append(fade(f'<text x="{x0}" y="{y + 24}" class="m">logout · Connection to {esc(user)}.dev closed.</text>', c))
    bye = "// thanks for visiting — drop a ★ on something you like "
    body.append(fade(f'<text x="{x0}" y="{y + 50}" class="g b">{esc(bye)}</text>'
                     f'<rect class="cur" x="{x0 + len(bye) * 14 * CW:.1f}" y="{y + 38}" width="8.4" height="14" fill="{G}"/>', c + 0.4))
    return window(y + 74, "session terminated", "\n".join(body))


# ── README ───────────────────────────────────────────────────────────────
def readme(cfg, user):
    L = cfg.get("links", {})
    badge = lambda label, logo, url: (f'<a href="{esc(url)}"><img src="https://img.shields.io/badge/{label}-0a0e14?style=for-the-badge'
                                      f'&logo={logo}&logoColor=00ff41&labelColor=0a0e14&color=0a0e14" alt="{label}"/></a>')
    links = [badge("GitHub", "github", f"https://github.com/{user}")]
    if L.get("linkedin"): links.append(badge("LinkedIn", "linkedin", L["linkedin"]))
    if L.get("email"): links.append(badge("Email", "gmail", f"mailto:{L['email']}"))
    if L.get("portfolio"): links.append(badge("Portfolio", "googlechrome", L["portfolio"]))
    if L.get("twitter"): links.append(badge("X", "x", L["twitter"]))
    if L.get("leetcode"): links.append(badge("LeetCode", "leetcode", L["leetcode"]))
    if L.get("tryhackme"): links.append(badge("TryHackMe", "tryhackme", L["tryhackme"]))
    projs = " &nbsp;·&nbsp; ".join(f'<a href="{esc(p["url"])}"><b>{esc(p["name"])}</b></a>' for p in cfg.get("projects", []))
    proj_block = (f'<img src="assets/projects.svg" width="100%" alt="featured projects"/>\n\n<sub>📂 {projs}</sub>\n\n'
                  if cfg.get("projects") else "")
    return f"""<!-- ⚠ AUTO-GENERATED by scripts/generate.py — edit config.json instead, then run the workflow. -->
<div align="center">

<img src="assets/header.svg" width="100%" alt="terminal boot sequence"/>

<img src="assets/about.svg" width="100%" alt="about me"/>

<img src="assets/stats.svg" width="100%" alt="neofetch stats"/>

{proj_block}<img src="assets/activity.svg" width="100%" alt="activity monitor"/>

<img src="assets/achievements.svg" width="100%" alt="achievements"/>

<img src="assets/snake.svg" width="100%" alt="snake eating my contribution graph"/>

{" ".join(links)}

<img src="https://komarev.com/ghpvc/?username={esc(user)}&label=INTRUDERS+DETECTED&color=00ff41&style=for-the-badge&labelColor=0a0e14" alt="visitor counter"/>

<img src="assets/footer.svg" width="100%" alt="exit"/>

</div>
"""


def main():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    user = os.environ.get("GITHUB_REPOSITORY_OWNER") or cfg["username"]
    token = os.environ.get("GITHUB_TOKEN")
    if "--demo" in sys.argv or not token:
        print("[*] demo data (no GITHUB_TOKEN or --demo)")
        data = demo(user)
    else:
        print(f"[*] fetching live stats for {user}")
        data = fetch(user, token)
    os.makedirs(ASSETS, exist_ok=True)
    cards = {
        "header.svg": card_header(cfg, data),
        "about.svg": card_about(cfg, data),
        "stats.svg": card_stats(cfg, data),
        "projects.svg": card_projects(cfg, data),
        "activity.svg": card_activity(data),
        "achievements.svg": card_achievements(data),
        "footer.svg": card_footer(data),
    }
    for name, svg in cards.items():
        with open(os.path.join(ASSETS, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"[+] assets/{name}")
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as f:
        f.write(readme(cfg, user))
    print("[+] README.md\n[✓] done")


if __name__ == "__main__":
    main()
