# -*- coding: utf-8 -*-
"""Mission Control HUD generator.

Runs locally (preview) and on GitHub Actions (live data).
Writes hud.svg next to this script.
"""
import io
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
USER = "sripaadvaliveru"

# ------------------------------------------------------------------ theme ----
BG = "#06090f"
PANEL = "#0a1017"
EDGE = "#1b2836"
CYAN = "#4dd0e1"
BRIGHT = "#a5f3fc"
DIM = "#3a5064"
AMBER = "#f59e0b"
OK = "#34d399"
ALERT = "#ef4444"
FONT = "ui-monospace, 'Cascadia Mono', Consolas, 'Courier New', monospace"

W, H = 1200, 640
SPLIT_A, SPLIT_B = 360, 800          # column dividers
HEAD_B, FOOT_T = 64, 580             # header bottom / footer top

IST = timezone(timedelta(hours=5, minutes=30))


# ------------------------------------------------------------------ util -----
def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def txt(x, y, s, size=13, fill=CYAN, anchor="start", ls=0, weight="normal", op=1):
    a = ' text-anchor="%s"' % anchor if anchor != "start" else ""
    l = ' letter-spacing="%s"' % ls if ls else ""
    w = ' font-weight="%s"' % weight if weight != "normal" else ""
    o = ' opacity="%s"' % op if op != 1 else ""
    return ('<text x="%s" y="%s" fill="%s" font-size="%s" font-family="%s"%s%s%s%s>%s</text>'
            % (x, y, fill, size, FONT, a, l, w, o, esc(s)))


def rect(x, y, w, h, fill="none", stroke=EDGE, rx=4, sw=1, op=1):
    o = ' opacity="%s"' % op if op != 1 else ""
    return ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" '
            'stroke-width="%s"%s/>' % (x, y, w, h, rx, fill, stroke, sw, o))


def line(x1, y1, x2, y2, stroke=EDGE, sw=1, op=1, dash=None):
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    o = ' opacity="%s"' % op if op != 1 else ""
    return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"%s%s/>'
            % (x1, y1, x2, y2, stroke, sw, d, o))


def label(x, y, s):
    """Small dim panel caption."""
    return txt(x, y, s, 11, DIM, ls=3, weight="bold")


def blink(node, dur="1.5s", begin="0s", peak="1"):
    """Wrap an element in a pulsing <g>."""
    return ('<g><animate attributeName="opacity" values="1;%s;1" dur="%s" begin="%s" '
            'repeatCount="indefinite"/>%s</g>' % (peak, dur, begin, node))


# ------------------------------------------------------------ data fetch -----
def _get(url, token=None):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "mission-control-hud",
        **({"Authorization": "Bearer " + token} if token else {}),
    })
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8"))


def _rel(dt):
    s = int((datetime.now(timezone.utc) - dt).total_seconds())
    if s < 60:
        return "%ds ago" % s
    if s < 3600:
        return "%dm ago" % (s // 60)
    if s < 86400:
        return "%dh ago" % (s // 3600)
    return "%dd ago" % (s // 86400)


def fetch(token=None):
    d = {"repos": 0, "stars": 0, "followers": 0, "last_push": "—",
         "age": 0, "commit": "standing by", "commit_repo": "—", "commit_time": "--:--"}
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    try:
        u = _get("https://api.github.com/users/%s" % USER, token)
        d["repos"] = u.get("public_repos", 0)
        d["followers"] = u.get("followers", 0)
        created = datetime.strptime(u["created_at"], fmt).replace(tzinfo=timezone.utc)
        d["age"] = max(0, (datetime.now(timezone.utc) - created).days)

        rs = _get("https://api.github.com/users/%s/repos?per_page=100" % USER, token)
        d["stars"] = sum(r.get("stargazers_count", 0) for r in rs)

        ev = _get("https://api.github.com/users/%s/events?per_page=100" % USER, token)
        pushes = [e for e in ev if e.get("type") == "PushEvent"]
        if pushes:
            latest = pushes[0]
            lt = datetime.strptime(latest["created_at"], fmt).replace(tzinfo=timezone.utc)
            d["last_push"] = _rel(lt)
            d["commit_time"] = (lt + timedelta(hours=5, minutes=30)).strftime("%H:%M")
            repo = (latest.get("repo") or {}).get("name", "—")
            d["commit_repo"] = repo
            # the public events API strips `commits` from the payload, so fall
            # back to resolving the head SHA directly
            cs = (latest.get("payload") or {}).get("commits") or []
            if cs:
                msg = cs[-1].get("message", "")
            else:
                sha = (latest.get("payload") or {}).get("head", "")
                msg = ""
                if repo != "—" and sha:
                    c = _get("https://api.github.com/repos/%s/commits/%s" % (repo, sha),
                             token)
                    msg = (c.get("commit") or {}).get("message", "")
            d["commit"] = msg.split("\n")[0] or "—"
    except Exception as exc:                       # keep generating on any failure
        sys.stderr.write("fetch failed: %r\n" % (exc,))
    return d


# ------------------------------------------------------------- geometry -----
def polar(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def arc(cx, cy, r, a0, a1):
    x0, y0 = polar(cx, cy, r, a0)
    x1, y1 = polar(cx, cy, r, a1)
    large = 1 if abs(a1 - a0) > 180 else 0
    return "M%.2f,%.2f A%.2f,%.2f 0 %d,1 %.2f,%.2f" % (x0, y0, r, r, large, x1, y1)


def waveform_points(x0, y0, w, h, step=4):
    """Seamless 2x-wide signal path so the scroll loop is invisible."""
    cy = y0 + h / 2.0
    pts = []
    total = w * 2
    for i in range(0, total + 1, step):
        x = i
        v = (math.sin(x * 0.045) * 0.55
             + math.sin(x * 0.017 + 1.1) * 0.30
             + math.sin(x * 0.11) * 0.15)
        # periodic spike, like a heartbeat
        phase = (x % 160)
        if 70 < phase < 90:
            v += math.sin((phase - 70) / 20.0 * math.pi) * 1.6
        pts.append("%.1f,%.1f" % (x0 + x, cy - v * (h * 0.36)))
    return "M" + " L".join(pts)


# ---------------------------------------------------------------- modules ----
def radar(d):
    cx, cy, r = 184, 322, 122
    o = [label(28, 92, "PERIMETER SCAN")]
    o.append(rect(24, 106, 312, 460, fill=PANEL))

    for rr in (r, r * 0.74, r * 0.48, r * 0.24):
        o.append('<circle cx="%d" cy="%d" r="%.1f" fill="none" stroke="%s"/>'
                 % (cx, cy, rr, EDGE))
    o.append(line(cx - r, cy, cx + r, cy, EDGE))
    o.append(line(cx, cy - r, cx, cy + r, EDGE))
    for a in (45, 135, 225, 315):
        x1, y1 = polar(cx, cy, r, a)
        o.append(line(cx, cy, "%.1f" % x1, "%.1f" % y1, EDGE, op=0.6))

    # rotating sweep wedge + leading edge
    a1 = 68
    ex, ey = polar(cx, cy, r, a1)
    sweep = ('<path d="M%d,%d L%d,%d A%d,%d 0 0,1 %.1f,%.1f Z" fill="%s" opacity="0.16"/>'
             '<line x1="%d" y1="%d" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2" '
             'opacity="0.9"/>'
             % (cx, cy, cx + r, cy, r, r, ex, ey, CYAN, cx, cy, ex, ey, CYAN))
    o.append('<g><animateTransform attributeName="transform" type="rotate" '
             'from="0 %d %d" to="360 %d %d" dur="5s" repeatCount="indefinite"/>%s</g>'
             % (cx, cy, cx, cy, sweep))

    # contacts
    for i, (bx, by, br, col, dl) in enumerate((
            (246, 258, 4, OK, "0s"), (128, 372, 5, AMBER, "1.4s"),
            (214, 396, 3, CYAN, "2.6s"), (146, 236, 3, OK, "3.4s"))):
        o.append(blink('<circle cx="%d" cy="%d" r="%d" fill="%s"/>'
                       % (bx, by, br, col), dur="4s", begin=dl, peak="0.15"))

    o.append(txt(40, 452, "CONTACTS", 10, DIM, ls=2))
    o.append(txt(40, 486, "%d" % d["repos"], 30, BRIGHT, weight="bold"))
    o.append(txt(140, 452, "SECTOR", 10, DIM, ls=2))
    o.append(txt(140, 486, "GITHUB", 20, CYAN, weight="bold"))
    o.append(txt(40, 524, "MODE", 10, DIM, ls=2))
    o.append(txt(40, 552, "ACTIVE", 18, OK, weight="bold"))
    o.append(txt(140, 524, "RANGE", 10, DIM, ls=2))
    o.append(txt(140, 552, "PUBLIC", 18, CYAN, weight="bold"))
    return "".join(o)


def wave_panel():
    x, y, w, h = 380, 108, 400, 112
    o = [label(380, 92, "SYSTEM WAVEFORM"), rect(x, y, w, h, fill=PANEL)]
    for i in range(1, 4):
        o.append(line(x, y + h * i / 4.0, x + w, y + h * i / 4.0, EDGE, op=0.5))
    for i in range(1, 8):
        o.append(line(x + w * i / 8.0, y, x + w * i / 8.0, y + h, EDGE, op=0.5))
    d = waveform_points(x, y, w, h)
    # clip so the scrolling 2x-wide trace can never spill outside the panel
    o.append('<defs><clipPath id="wfclip"><rect x="%s" y="%s" width="%s" height="%s" '
             'rx="4"/></clipPath></defs>' % (x, y, w, h))
    o.append('<g clip-path="url(#wfclip)">'
             '<g><animateTransform attributeName="transform" type="translate" '
             'from="0 0" to="%d 0" dur="4s" repeatCount="indefinite"/>'
             '<path d="%s" fill="none" stroke="%s" stroke-width="2" '
             'stroke-linejoin="round"/></g></g>' % (-w, d, CYAN))
    o.append(txt(x + 8, y + h - 8, "SIG  98.4%", 10, OK, ls=1))
    return "".join(o)


def gauge(cx, cy, r, name, a_from):
    o = ['<path d="%s" fill="none" stroke="%s" stroke-width="6" stroke-linecap="round"/>'
         % (arc(cx, cy, r, 140, 400), EDGE)]
    for t in range(0, 6):
        ang = 140 + (260 * t / 5.0)
        p0 = polar(cx, cy, r - 12, ang)
        p1 = polar(cx, cy, r - 2, ang)
        o.append(line("%.1f" % p0[0], "%.1f" % p0[1], "%.1f" % p1[0], "%.1f" % p1[1],
                      DIM, 2))
    # active arc
    o.append('<path d="%s" fill="none" stroke="%s" stroke-width="6" stroke-linecap="round" '
             'opacity="0.9"/>' % (arc(cx, cy, r, 140, 140 + 260 * 0.68), CYAN))
    needle = ('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="3" '
              'stroke-linecap="round"/><circle cx="%d" cy="%d" r="6" fill="%s"/>'
              % (cx, cy, cx, cy - r + 16, AMBER, cx, cy, AMBER))
    # rotate() keyframes must carry the pivot: "angle cx cy"
    vals = ";".join("%s %d %d" % (v, cx, cy) for v in a_from.split(";"))
    o.append('<g><animateTransform attributeName="transform" type="rotate" '
             'values="%s" dur="7s" repeatCount="indefinite"/>%s</g>' % (vals, needle))
    o.append(txt(cx, cy + r + 26, name, 11, DIM, anchor="middle", ls=3, weight="bold"))
    return "".join(o)


def status_block():
    o = [label(380, 250, "PROPULSION")]
    o.append(gauge(480, 366, 66, "LOAD", "-104;22;-72;14;-104"))
    o.append(gauge(680, 366, 66, "THERMAL", "-88;40;-56;30;-88"))

    o.append(label(380, 500, "SUBSYSTEMS"))
    for i, (name, col, dl) in enumerate((("CORE", OK, "0s"), ("BUILD", AMBER, ".5s"),
                                         ("DEPLOY", CYAN, "1s"), ("SYNC", OK, "1.5s"))):
        x = 380 + i * 102
        o.append(blink('<circle cx="%d" cy="524" r="5" fill="%s"/>' % (x + 5, col),
                       dur="2.4s", begin=dl, peak="0.25"))
        o.append(txt(x + 18, 528, name, 11, DIM, ls=1, weight="bold"))
    return "".join(o)


def telemetry(d):
    o = [label(820, 92, "TELEMETRY")]
    cells = [("REPOSITORIES", "%d" % d["repos"]), ("STARS", "%d" % d["stars"]),
             ("FOLLOWERS", "%d" % d["followers"]), ("LAST PUSH", d["last_push"]),
             ("UPTIME", "%dd" % d["age"]), ("LAST SYNC", d["sync"])]
    for i, (k, v) in enumerate(cells):
        cx = 820 + (i % 2) * 190
        cy = 132 + (i // 2) * 104
        o.append(rect(cx - 8, cy - 22, 174, 84, fill=PANEL))
        o.append(txt(cx, cy, k, 10, DIM, ls=2, weight="bold"))
        size = 30 if len(v) <= 5 else 24
        o.append(txt(cx, cy + 44, v, size, BRIGHT, weight="bold"))

    o.append(label(820, 448, "LAST COMMIT"))
    o.append(rect(812, 458, 368, 96, fill=PANEL))
    msg = d["commit"] or "standing by"
    if len(msg) > 44:
        msg = msg[:43] + "…"
    repo = d["commit_repo"] or "—"
    if len(repo) > 34:
        repo = "…" + repo[-33:]
    o.append(txt(826, 486, d["commit_time"] + " IST", 12, OK, ls=1, weight="bold"))
    o.append(txt(826, 512, msg, 13, BRIGHT))
    o.append(txt(826, 536, repo, 11, DIM))
    return "".join(o)


# ----------------------------------------------------------------- build -----
def build(d):
    o = []
    o.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" '
             'height="%d" role="img" aria-label="Live mission control panel for %s">'
             % (W, H, W, H, USER))
    o.append(rect(0, 0, W, H, fill=BG, stroke="none", rx=0))
    o.append(rect(8, 8, W - 16, H - 16, stroke=EDGE, rx=8))

    # header
    o.append(txt(28, 44, "◈ MISSION CONTROL", 20, CYAN, ls=4, weight="bold"))
    o.append(txt(310, 44, "/// REAL-WORLD PROBLEM SOLVER", 12, DIM, ls=2))
    o.append(blink('<circle cx="860" cy="38" r="6" fill="%s"/>' % OK, dur="1.6s"))
    o.append(txt(874, 44, "LIVE", 14, OK, ls=3, weight="bold"))
    o.append(txt(1172, 44, "%s IST  ·  @%s" % (d["sync"], USER), 13, CYAN,
                 anchor="end"))
    o.append(line(8, HEAD_B, W - 8, HEAD_B, EDGE))

    # column splits
    o.append(line(SPLIT_A, HEAD_B, SPLIT_A, FOOT_T, EDGE))
    o.append(line(SPLIT_B, HEAD_B, SPLIT_B, FOOT_T, EDGE))

    o.append(radar(d))
    o.append(wave_panel())
    o.append(status_block())
    o.append(telemetry(d))

    # footer / mission log
    o.append(line(8, FOOT_T, W - 8, FOOT_T, EDGE))
    o.append(label(28, 602, "MISSION LOG"))
    log = "[%s] all systems nominal — awaiting next commit" % d["sync"]
    o.append(txt(28, 626, log, 13, CYAN))
    o.append(blink('<rect x="%d" y="614" width="10" height="16" fill="%s"/>'
                   % (28 + len(log) * 7.8 + 6, OK), dur="1.1s", peak="0.1"))
    o.append(txt(1172, 626, "AUTO-REFRESH 30M", 11, DIM, anchor="end", ls=2))

    o.append("</svg>")
    return "\n".join(o)


def main():
    offline = "--offline" in sys.argv
    d = {"repos": 17, "stars": 1, "followers": 1, "last_push": "2d ago", "age": 655,
         "commit": "Merge pull request #1 from sripaadvaliveru/project-feat",
         "commit_repo": "sripaadvaliveru/sripaadvaliveru", "commit_time": "14:32"}
    if not offline:
        d.update(fetch(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")))
    d["sync"] = datetime.now(IST).strftime("%H:%M")

    out = os.path.join(HERE, "hud.svg")
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(build(d))
    print("wrote", out, os.path.getsize(out), "bytes",
          "(offline)" if offline else "(live)")


if __name__ == "__main__":
    main()
