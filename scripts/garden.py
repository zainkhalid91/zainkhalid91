"""Draws my profile banner, a bonsai garden that follows the seasons, and a small strip of stats.

Spring is a cherry in blossom with falling petals, summer a green pine by a koi pond, autumn a red maple
dropping leaves, and winter the pine under snow. December adds a string of lights and a campfire (from the 1st),
then baubles, a star and gifts (14th to 26th). The tree gets fuller with my contributions.

Writes garden.svg, garden-dark.svg, stats.svg and stats-dark.svg. It runs nightly in the Profile graphics
workflow, which publishes them to the "output" branch.

  GITHUB_TOKEN=... python scripts/garden.py <user> <out_dir>
  python scripts/garden.py <user> <out_dir> --input data.json [--date 2027-04-10]
"""
import json
import math
import os
import random
import sys
import urllib.request
from datetime import date, timedelta

W, H = 1000, 420
TREE_X = 500  # the tree is drawn around x=232 and shifted right, to leave room for the name
BASE = (232, 334)  # where the trunk leaves the soil; the tree sways around it

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes { stargazerCount }
    }
  }
}
"""


def fetch(user):
    body = json.dumps({"query": QUERY, "variables": {"login": user}}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def stats(payload):
    user = payload["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = [[(date.fromisoformat(d["date"]), d["contributionCount"]) for d in w["contributionDays"]]
             for w in cal["weeks"]]
    days = sorted(d for w in weeks for d in w)
    today = days[-1][0]
    counts = dict(days)
    # A streak survives a quiet today: it counts back from yesterday when today is still empty.
    day = today if counts.get(today, 0) else today - timedelta(days=1)
    streak = 0
    while counts.get(day, 0) > 0:
        streak += 1
        day -= timedelta(days=1)
    repos = user["repositories"]
    return {"total": cal["totalContributions"], "streak": streak, "today": today,
            "weeks": [sum(c for _, c in w) for w in weeks],
            "stars": sum(r["stargazerCount"] for r in repos["nodes"]), "repos": repos["totalCount"]}


def season(today):
    return {3: "spring", 4: "spring", 5: "spring", 6: "summer", 7: "summer", 8: "summer",
            9: "autumn", 10: "autumn", 11: "autumn"}.get(today.month, "winter")


def stage(today):
    """How decorated the scene is: 0 plain winter, 1 lights and fire, 2 Christmas, 3 the days themselves."""
    if today.month != 12:
        return 0
    if 24 <= today.day <= 26:
        return 3
    if 14 <= today.day <= 26:
        return 2
    if today.day <= 26:
        return 1
    return 0


# ---------- geometry ----------

def bezier(p0, p1, p2, p3, t):
    u = 1 - t
    return (u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1])


def limb(points, w0, w1, steps=28):
    """A tapering limb along a chain of cubic segments, as one filled outline."""
    centre = []
    segs = [points[i:i + 4] for i in range(0, len(points) - 1, 3)]
    for si, seg in enumerate(segs):
        for k in range(steps + (1 if si == len(segs) - 1 else 0)):
            centre.append(bezier(*seg, k / steps))
    left, right = [], []
    n = len(centre)
    for i, (x, y) in enumerate(centre):
        a, b = centre[max(i - 1, 0)], centre[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1
        nx, ny = -dy / length, dx / length
        half = (w0 + (w1 - w0) * (i / (n - 1))) / 2
        left.append((x + nx * half, y + ny * half))
        right.append((x - nx * half, y - ny * half))
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in left + right[::-1]) + "Z"


def sag(x0, y0, x1, y1, drop, t):
    """A point on a hanging string between two pins: a straight line with a parabolic sag."""
    return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t + drop * 4 * t * (1 - t)


def pad(rng, cx, cy, w, h, fullness):
    """A pruned pine pad: a solid core, then needle clumps building a domed, lit top."""
    blobs = [(0, cx + dx * w * 0.3, cy + h * 0.08, h * 0.38) for dx in (-0.85, -0.3, 0.25, 0.8)]
    for _ in range(int(34 + 22 * fullness)):
        top = rng.random() < 0.72
        a = rng.uniform(math.pi, math.tau) if top else rng.uniform(0, math.pi)
        r = math.sqrt(rng.random())
        x = cx + math.cos(a) * r * w / 2 * 0.94
        y = cy + math.sin(a) * r * h / 2 * (1.0 if top else 0.35)
        rad = rng.uniform(0.17, 0.29) * h * (0.95 + 0.2 * fullness)
        # The moon is up and to the right, so clumps facing it are lighter.
        light = (x - cx) / w * 0.6 + (cy - y) / h * 1.2 + rng.uniform(-0.3, 0.3)
        tone = 0 if light < -0.2 else (1 if light < 0.25 else (2 if light < 0.6 else 3))
        blobs.append((tone, x, y, rad))
    blobs.sort(key=lambda b: (b[0], -b[3]))
    return blobs


def flame(scale):
    s = scale
    return (f"M0,0 C{-11*s:.1f},{-2*s:.1f} {-12*s:.1f},{-16*s:.1f} {-4*s:.1f},{-30*s:.1f} "
            f"C{-3*s:.1f},{-22*s:.1f} {2*s:.1f},{-20*s:.1f} {3*s:.1f},{-26*s:.1f} "
            f"C{9*s:.1f},{-18*s:.1f} {12*s:.1f},{-6*s:.1f} 0,0Z")


# ---------- styles ----------

# Shared by every season, then what each season changes. Dark is the same garden at night.
LIGHT = {
    "bark": "#5a4636", "barkhi": "#86684f", "pot": "#2b5d8c", "pothi": "#4f86bb", "potlo": "#1d4266",
    "snow": "#ffffff", "flake": "#8ea7c0", "star": "transparent", "text": "#1f2328", "muted": "#4b5560",
    "line": "#d0d7de", "stone": "#8a8378", "stonedk": "#6b655c", "warm": "#ffb53d", "log": "#6b4a32",
    "logdk": "#4a3222", "water": "#a9d3e6", "waterhi": "#e4f4fa", "orb": "#ffd76a", "orbglow": "#ffe39a",
}
DARK = {
    "bark": "#4a3a2f", "barkhi": "#72594a", "pot": "#1d416a", "pothi": "#3466a0", "potlo": "#11294a",
    "snow": "#eef4fa", "flake": "#ffffff", "star": "#e3ebf7", "text": "#e6edf3", "muted": "#a3adb8",
    "line": "#30363d", "stone": "#5c574f", "stonedk": "#433f39", "warm": "#ffbf4d", "log": "#5a3d29",
    "logdk": "#3a271b", "water": "#1b3f5c", "waterhi": "#4d7fa3", "orb": "#fff2c9", "orbglow": "#ffdf8f",
}
# sky top, sky bottom, far hill, near hill, ground, four foliage tones from shade to light, accent text
SEASONS = {
    "spring": (["#dcedf8", "#fdf3f5", "#cfe3cd", "#b9d7b2", "#a3c998", "#c9628a", "#e288a8", "#f2aac2", "#fbd0dd", "#a83f6b"],
               ["#0b1124", "#241d38", "#1c2f2d", "#213a31", "#284636", "#7d3557", "#a9527a", "#cc789b", "#e9a5bd", "#f2a8c4"]),
    "summer": (["#cbe8f7", "#f6fbf1", "#b8d9b0", "#9ccb90", "#85bb78", "#1f5f35", "#2f7d45", "#4b9d57", "#79bf6d", "#22703d"],
               ["#06101c", "#10263a", "#143026", "#193c2b", "#204a32", "#134425", "#1c5e33", "#2a7a43", "#439a57", "#86d49a"]),
    "autumn": (["#f7e3cd", "#fdf6ea", "#e6cda2", "#d9b880", "#c9a263", "#97311d", "#c24a22", "#e0702b", "#f2a044", "#a63d17"],
               ["#120d1c", "#2e1d28", "#35281f", "#433022", "#523b27", "#6d2416", "#96391b", "#b95624", "#d98238", "#f5a55c"]),
    "winter": (["#e4ecf5", "#f6f9fc", "#d3deea", "#e6edf5", "#f7fafd", "#1f5236", "#2b6a45", "#3d8a58", "#5aa86f", "#2b5d8c"],
               ["#050a16", "#101a2e", "#18223a", "#223050", "#304066", "#123a24", "#1b5233", "#287046", "#3c9160", "#9cc3f0"]),
}
SEASON_KEYS = ["sky1", "sky2", "hill1", "hill2", "hill3", "leaf0", "leaf1", "leaf2", "leaf3", "accent"]


def palette(name, dark):
    colours = dict(DARK if dark else LIGHT, **dict(zip(SEASON_KEYS, SEASONS[name][dark])))
    if name == "winter" and not dark:
        colours.update(star="#b5c4d6", orb="#fff4d6")
    return "svg{" + ";".join(f"--{k}:{v}" for k, v in colours.items()) + "}"


SANS = '-apple-system,"Segoe UI",system-ui,sans-serif'
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

CSS = """
.flake{fill:var(--flake);animation:fa 12s linear infinite}
.fb{animation-name:fb}.fc{animation-name:fc}
.far{opacity:.45}.mid{opacity:.75}.near{opacity:.95;filter:url(#soft)}
@keyframes fa{from{transform:translate(0,0)}to{transform:translate(40px,450px)}}
@keyframes fb{from{transform:translate(0,0)}to{transform:translate(-30px,450px)}}
@keyframes fc{0%{transform:translate(0,0)}25%{transform:translate(14px,112px)}50%{transform:translate(-4px,225px)}75%{transform:translate(16px,338px)}100%{transform:translate(2px,450px)}}
.star{fill:var(--star);animation:tw 5s ease-in-out infinite}
@keyframes tw{0%,100%{opacity:.2}50%{opacity:1}}
.sway{transform-box:view-box;transform-origin:232px 334px;animation:sway 9s ease-in-out infinite}
@keyframes sway{0%,100%{transform:rotate(-1deg)}50%{transform:rotate(1deg)}}
.glow{animation:glow 6s ease-in-out infinite}
@keyframes glow{0%,100%{opacity:.6}50%{opacity:.9}}
.bulb{animation:blink 2.6s ease-in-out infinite}
@keyframes blink{0%,100%{opacity:.35}50%{opacity:1}}
.flicker{animation:flick 2.4s ease-in-out infinite}
@keyframes flick{0%,100%{opacity:.7}20%{opacity:1}45%{opacity:.8}70%{opacity:.95}}
.flame{transform-box:fill-box;transform-origin:50% 100%;animation:flame 1.1s ease-in-out infinite}
.flame.f2{animation-duration:.8s;animation-delay:-.3s}.flame.f3{animation-duration:.65s;animation-delay:-.5s}
@keyframes flame{0%,100%{transform:scale(1,1) skewX(0)}25%{transform:scale(.94,1.12) skewX(-5deg)}50%{transform:scale(1.04,.92) skewX(3deg)}75%{transform:scale(.97,1.08) skewX(-2deg)}}
.ember{fill:#ffc35a;opacity:0;animation:ember 2.8s ease-out infinite}
@keyframes ember{0%{opacity:0;transform:translate(0,0)}15%{opacity:1}100%{opacity:0;transform:translate(var(--dx),-95px)}}
.garland{transform-box:view-box;transform-origin:500px 0;animation:garl 7s ease-in-out infinite}
@keyframes garl{0%,100%{transform:rotate(.35deg)}50%{transform:rotate(-.35deg)}}
.bauble{transform-box:fill-box;transform-origin:50% 0;animation:swing 4s ease-in-out infinite}
@keyframes swing{0%,100%{transform:rotate(7deg)}50%{transform:rotate(-7deg)}}
.topstar{transform-box:fill-box;transform-origin:center;animation:pulse 3s ease-in-out infinite}
@keyframes pulse{0%,100%{transform:scale(1);opacity:.9}50%{transform:scale(1.08);opacity:1}}
.drop{fill:var(--snow);opacity:0;animation:drop 10s cubic-bezier(.5,0,.9,.6) infinite}
@keyframes drop{0%,64%{opacity:0;transform:translate(0,0)}66%{opacity:1;transform:translate(0,0)}92%{opacity:.9;transform:translate(6px,var(--fall))}100%{opacity:0;transform:translate(7px,var(--fall))}}
.petal{animation:petal 12s linear infinite}
.petal path{transform-box:fill-box;transform-origin:center;animation:spin 5s ease-in-out infinite}
@keyframes petal{0%{transform:translate(0,0);opacity:0}8%{opacity:1}35%{transform:translate(-40px,90px)}65%{transform:translate(-55px,190px)}92%{opacity:1}100%{transform:translate(-120px,310px);opacity:0}}
@keyframes spin{0%,100%{transform:rotate(-50deg) scaleY(.6)}50%{transform:rotate(120deg) scaleY(1)}}
.koi{animation:koi 15s ease-in-out infinite}
@keyframes koi{0%,100%{transform:translate(-26px,3px)}50%{transform:translate(26px,-3px)}}
.ripple{fill:none;stroke:var(--waterhi);transform-box:fill-box;transform-origin:center;opacity:0;animation:ripple 6s ease-out infinite}
@keyframes ripple{0%{transform:scale(.2);opacity:.9}70%,100%{transform:scale(1);opacity:0}}
.firefly{fill:#ffe98a;animation:fly 7s ease-in-out infinite}
@keyframes fly{0%,100%{opacity:0;transform:translate(0,0)}30%{opacity:1}50%{opacity:.25;transform:translate(16px,-20px)}70%{opacity:1}}
.name{font:700 58px SANS;fill:var(--text);letter-spacing:-1.5px}
.role{font:600 25px SANS;fill:var(--text)}
.label{font:400 19px SANS;fill:var(--muted)}
.tag{font:500 15px MONO;fill:var(--accent)}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}
""".replace("SANS", SANS).replace("MONO", MONO)

BULB_COLOURS = ["#ff5a5f", "#ffc94a", "#4fd18b", "#5aa9ff", "#ff8ad8"]


def leaf_shape(name):
    if name == "spring":
        return "M0,-5 C5,-4 5,3 0,5 C-5,3 -5,-4 0,-5Z"
    # A small maple leaf.
    return "M0,-7 L2,-3 L6,-4 L4,0 L6,3 L2,3 L0,7 L-2,3 L-6,3 L-4,0 L-6,-4 L-2,-3Z"


def falling(rng, name, pads):
    """Petals or leaves drifting down from the pads, and a few already on the ground."""
    shape = leaf_shape(name)
    out = []
    for i in range(20):
        cx, cy, w, h = pads[i % len(pads)]
        x, y = cx + rng.uniform(-0.45, 0.45) * w, cy + rng.uniform(0, 0.3) * h
        dur = rng.uniform(9, 15)
        out.append(f'<g class="petal" style="animation-duration:{dur:.1f}s;animation-delay:-{rng.uniform(0, dur):.1f}s">'
                   f'<g transform="translate({x:.0f} {y:.0f}) scale({rng.uniform(.6, 1):.2f})">'
                   f'<path d="{shape}" fill="var(--leaf{rng.choice([1, 2, 3])})"/></g></g>')
    ground = "".join(
        f'<path d="{shape}" fill="var(--leaf{rng.choice([1, 2, 3])})" transform="translate({rng.uniform(70, 420):.0f} '
        f'{rng.uniform(388, 410):.0f}) rotate({rng.uniform(0, 180):.0f}) scale({rng.uniform(.5, .9):.2f} .5)"/>'
        for _ in range(26))
    return "".join(out), ground


def pond(name):
    """A koi pond with stepping stones: frozen over in winter."""
    koi = ""
    if name != "winter":
        koi = "".join(
            f'<g class="koi" style="animation-delay:-{delay}s"><g transform="translate({x} {y}) scale({flip} 1)">'
            f'<path d="M-15,0 C-9,-6 6,-6 13,0 C6,6 -9,6 -15,0Z M-13,0 L-23,-5 L-20,0 L-23,5Z" fill="{body}"/>'
            f'<path d="M-6,-4 C-1,-5 3,-4 3,0 C-1,3 -5,1 -6,-4Z" fill="{patch}"/></g></g>'
            for x, y, flip, delay, body, patch in ((528, 368, 1, 0, "#fff6ec", "#f0642f"), (580, 380, -1, 6, "#f58a3c", "#fff1df")))
        koi += "".join(f'<ellipse class="ripple" cx="{x}" cy="{y}" rx="26" ry="6" style="animation-delay:-{d}s"/>'
                       for x, y, d in ((500, 376, 0), (604, 368, 2.5), (556, 384, 4.2)))
    else:
        koi = ('<path d="M496,372 l24,-5 l12,7 l30,-6 M566,384 l18,-6 l22,4" fill="none" stroke="var(--waterhi)" '
               'stroke-width="1.4" opacity=".8"/>')
    rim = "".join(f'<ellipse cx="{550 + math.cos(a) * 96:.0f}" cy="{374 + math.sin(a) * 23:.0f}" rx="{11 + i % 3 * 3}" '
                  f'ry="{6 + i % 2}" fill="var(--stone{"dk" if i % 3 == 0 else ""})"/>'
                  + (f'<ellipse cx="{550 + math.cos(a) * 96:.0f}" cy="{371 + math.sin(a) * 23:.0f}" rx="{9 + i % 3 * 3}" '
                     f'ry="3" fill="var(--snow)"/>' if name == "winter" else "")
                  for i, a in enumerate(k * math.tau / 18 for k in range(18)))
    return (f'<ellipse cx="550" cy="374" rx="96" ry="22" fill="var(--water)"/>'
            f'<ellipse cx="528" cy="367" rx="52" ry="7" fill="var(--waterhi)" opacity=".35"/>{koi}{rim}')


def draw(s, user, today, dark):
    rng = random.Random(1225)
    name = season(today)
    winter = name == "winter"
    level = stage(today)
    fullness = min(1.0, s["total"] / 500)

    trunk = [BASE, (214, 300), (262, 276), (242, 244), (224, 214), (206, 186), (228, 158),
             (246, 132), (250, 116), (244, 96)]
    branches = [
        ([(238, 250), (210, 240), (180, 238), (150, 232)], 13, 4),
        ([(226, 212), (252, 198), (290, 190), (322, 176)], 12, 4),
        ([(232, 172), (210, 164), (190, 152), (164, 140)], 9, 3),
        ([(238, 280), (268, 282), (302, 278), (334, 262)], 11, 3.5),
        ([(240, 134), (262, 128), (282, 118), (296, 108)], 7, 2.5),
    ]
    pads = [(244, 84, 98, 42), (152, 228, 118, 42), (324, 170, 122, 44), (166, 140, 98, 36),
            (338, 258, 100, 36), (294, 106, 72, 30)]

    limbs = [limb(trunk, 28, 7)] + [limb(p, w0, w1) for p, w0, w1 in branches]
    foliage = []
    for cx, cy, w, h in pads:
        foliage += pad(rng, cx, cy, w, h, fullness)
    canopy = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>' for _, x, y, r in foliage)

    def tone(t):
        return "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>' for k, x, y, r in foliage if k == t)

    # Warm fairy lights looped across the front of every pad.
    fairy = []
    for i, (cx, cy, w, h) in enumerate(pads):
        x0, x1 = cx - w * 0.42, cx + w * 0.42
        y0 = cy - h * 0.05
        n = max(5, int(w / 14))
        pts = [sag(x0, y0, x1, y0 + 3, h * 0.32, k / (n - 1)) for k in range(n)]
        fairy.append('<path d="M' + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) +
                     '" fill="none" stroke="#3a2a1a" stroke-opacity=".35" stroke-width=".8"/>')
        for k, (x, y) in enumerate(pts):
            d = rng.uniform(0, 2.6)
            fairy.append(f'<circle class="bulb" cx="{x:.1f}" cy="{y:.1f}" r="1.9" fill="#ffd27a" '
                         f'style="animation-delay:-{d:.1f}s"/>')
    fairy = "".join(fairy)

    stars = "".join(
        f'<circle class="star" cx="{rng.uniform(20, 980):.0f}" cy="{rng.uniform(56, 250):.0f}" '
        f'r="{rng.choice([0.6, 0.8, 1.0, 1.3]):.1f}" style="animation-delay:-{rng.uniform(0, 5):.1f}s"/>'
        for _ in range(55))

    # Three depths of snow: small and slow far away, big, soft and quick up close.
    flakes = []
    for i in range(140 if winter else 0):
        depth = rng.choices(["far", "mid", "near"], weights=[5, 4, 2])[0]
        size = {"far": rng.uniform(0.7, 1.2), "mid": rng.uniform(1.3, 2.0), "near": rng.uniform(2.3, 3.4)}[depth]
        dur = {"far": rng.uniform(16, 22), "mid": rng.uniform(10, 14), "near": rng.uniform(6.5, 9)}[depth]
        flakes.append(f'<circle class="flake f{"abc"[i % 3]} {depth}" cx="{rng.uniform(-30, W + 10):.0f}" cy="-10" '
                      f'r="{size:.1f}" style="animation-duration:{dur:.1f}s;animation-delay:-{rng.uniform(0, dur):.1f}s"/>')
    flakes = "".join(flakes)

    # Now and then a clump of snow slips off a pad's edge.
    drops = []
    for i, (cx, cy, w, h) in enumerate([pads[1], pads[2], pads[4], pads[3]]):
        side = -1 if cx < 232 else 1
        x, y = cx + side * w * 0.4, cy + h * 0.15
        land = 382 if abs(x - 232) > 85 else 330
        clump = "".join(f'<circle cx="{x + dx:.1f}" cy="{y + dy:.1f}" r="{r}"/>'
                        for dx, dy, r in ((0, 0, 3.2), (3.5, 1.5, 2.4), (-3, 2, 2.2), (1, -2.5, 2)))
        drops.append(f'<g class="drop" style="--fall:{land - y:.0f}px;animation-delay:-{i * 2.5}s">{clump}</g>')
    drops = "".join(drops)

    leaves = ground = fireflies = ""
    if name in ("spring", "autumn"):
        leaves, ground = falling(rng, name, pads)
    if name == "summer" and dark:
        fireflies = "".join(
            f'<circle class="firefly" cx="{rng.uniform(440, 970):.0f}" cy="{rng.uniform(210, 385):.0f}" r="{rng.uniform(1.6, 2.6):.1f}" '
            f'style="animation-delay:-{rng.uniform(0, 7):.1f}s"/>' for _ in range(22))
    if not winter:
        fairy = drops = ""

    # ----- December -----
    garland = fire = ornaments = topstar = gifts = firelight = ""
    if level >= 1:
        pins = [(-10, 6), (195, 4), (400, 8), (605, 4), (810, 8), (1010, 5)]
        wire, bulbs = [], []
        for (x0, y0), (x1, y1) in zip(pins, pins[1:]):
            pts = [sag(x0, y0, x1, y1, 22, k / 40) for k in range(41)]
            wire.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts))
            for k in range(2, 40, 5):
                x, y = sag(x0, y0, x1, y1, 22, k / 40)
                c = BULB_COLOURS[len(bulbs) % len(BULB_COLOURS)]
                d = (len(bulbs) * 0.37) % 2.6
                bulbs.append(
                    f'<g class="bulb" style="animation-delay:-{d:.2f}s">'
                    f'<circle cx="{x:.1f}" cy="{y + 6:.1f}" r="9" fill="{c}" opacity=".35" filter="url(#bloom)"/>'
                    f'<rect x="{x - 1.6:.1f}" y="{y:.1f}" width="3.2" height="3" rx="1" fill="#2b2b2b"/>'
                    f'<ellipse cx="{x:.1f}" cy="{y + 6.5:.1f}" rx="3" ry="4.2" fill="{c}"/></g>')
        garland = (f'<g class="garland"><path d="{" ".join(wire)}" fill="none" stroke="#1d2a22" stroke-width="1.4"/>'
                   f'{"".join(bulbs)}</g>')

        fx, fy = 320, 392
        embers = "".join(
            f'<circle class="ember" cx="{fx + rng.uniform(-6, 6):.1f}" cy="{fy - 30:.0f}" r="{rng.uniform(.9, 1.8):.1f}" '
            f'style="--dx:{rng.uniform(-18, 18):.0f}px;animation-delay:-{rng.uniform(0, 2.8):.1f}s;'
            f'animation-duration:{rng.uniform(2.2, 3.4):.1f}s"/>' for _ in range(16))
        stones = "".join(f'<ellipse cx="{fx + dx}" cy="{fy + 3 + abs(dx) * -0.05:.1f}" rx="8" ry="5" fill="var(--stone)"/>'
                         f'<ellipse cx="{fx + dx}" cy="{fy + 0.5 + abs(dx) * -0.05:.1f}" rx="6.5" ry="2" fill="var(--snow)"/>'
                         for dx in (-30, -17, 17, 30))
        firelight = (f'<ellipse cx="{fx}" cy="{fy - 4}" rx="150" ry="70" fill="url(#firelight)" class="flicker"/>'
                     f'<ellipse cx="{fx}" cy="{fy + 2}" rx="64" ry="13" fill="#ffb14a" opacity=".32" class="flicker"/>')
        fire = (f'<g>{stones}'
                f'<rect x="{fx - 25}" y="{fy - 7}" width="50" height="9" rx="4.5" fill="var(--log)" transform="rotate(-14 {fx} {fy})"/>'
                f'<rect x="{fx - 25}" y="{fy - 7}" width="50" height="9" rx="4.5" fill="var(--logdk)" transform="rotate(14 {fx} {fy})"/>'
                f'<g transform="translate({fx} {fy - 4})">'
                f'<path class="flame" d="{flame(1.75)}" fill="#ff6a1a"/>'
                f'<path class="flame f2" d="{flame(1.25)}" fill="#ffa726" transform="translate(-2 0)"/>'
                f'<path class="flame f3" d="{flame(0.78)}" fill="#fff0a6" transform="translate(-1 0)"/></g>'
                f'{embers}</g>')

    if level >= 2:
        orn = []
        hooks = [(118, 244), (150, 250), (188, 246), (290, 190), (330, 194), (362, 186), (140, 156),
                 (190, 154), (310, 274), (352, 276), (226, 104), (266, 104)]
        for i, (x, y) in enumerate(hooks):
            c = ["#e23b4a", "#f2b632", "#3e8ee0", "#e23b4a", "#c9cfd8", "#f2b632"][i % 6]
            L = 6 + (i % 3) * 2
            orn.append(f'<g class="bauble" style="animation-delay:-{i * 0.45:.2f}s;animation-duration:{3.5 + (i % 4) * 0.4:.1f}s">'
                       f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + L}" stroke="#d9c38a" stroke-width=".7"/>'
                       f'<circle cx="{x}" cy="{y + L + 3.6}" r="3.8" fill="{c}"/>'
                       f'<circle cx="{x - 1.2}" cy="{y + L + 2.4}" r="1.1" fill="#fff" opacity=".7"/></g>')
        ornaments = "".join(orn)
        sx, sy, R = 244, 50, 11
        pts = []
        for k in range(10):
            a = -math.pi / 2 + k * math.pi / 5
            r = R if k % 2 == 0 else R * 0.45
            pts.append(f"{sx + math.cos(a) * r:.1f},{sy + math.sin(a) * r:.1f}")
        topstar = (f'<circle cx="{sx}" cy="{sy}" r="22" fill="url(#starglow)" class="glow"/>'
                   f'<polygon class="topstar" points="{" ".join(pts)}" fill="#ffd34d" stroke="#f2a71b" stroke-width=".8"/>')
        gifts = (
            '<g transform="translate(300 352)">'
            '<rect x="0" y="6" width="22" height="18" rx="1.5" fill="#c62f3c"/><rect x="9" y="6" width="4" height="18" fill="#f3d27a"/>'
            '<rect x="-1" y="3" width="24" height="5" rx="1.5" fill="#a92633"/><path d="M11,3 C6,-4 2,1 11,3 C20,1 16,-4 11,3Z" fill="#f3d27a"/>'
            '<path d="M-1,4 C6,0 16,0 23,4 C20,5 3,5 -1,4Z" fill="var(--snow)"/>'
            '<rect x="26" y="12" width="16" height="12" rx="1.5" fill="#2d7a4f"/><rect x="32" y="12" width="3.5" height="12" fill="#f3d27a"/>'
            '<path d="M25,12.5 C31,9.5 37,9.5 43,12.5 C38,13.5 30,13.5 25,12.5Z" fill="var(--snow)"/></g>')

    total = s["total"]
    tag = "merry christmas" if level == 3 else name
    tree = {"spring": "cherry bonsai in blossom", "summer": "green pine bonsai", "autumn": "red maple bonsai",
            "winter": "pine bonsai under snow"}[name]
    top = 62 if level >= 1 else 44

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" lang="en">
<title>Hi, I'm Zain. Android engineer: Kotlin, Jetpack Compose and native Windows.</title>
<desc>A {tree} in a glazed pot beside a small pond and a stone lantern, {"at night" if dark else "by day"}{", with a string of coloured lights and a campfire" if level >= 1 else ""}{", baubles, a star and gifts" if level >= 2 else ""}. Drawn from {total} GitHub contributions on {today.isoformat()}.</desc>
<style>{palette(name, dark)}{CSS}</style>
<defs>
<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--sky1)"/><stop offset="1" stop-color="var(--sky2)"/></linearGradient>
<radialGradient id="moonglow"><stop offset="0" stop-color="var(--orbglow)" stop-opacity=".45"/><stop offset="1" stop-color="var(--orbglow)" stop-opacity="0"/></radialGradient>
<radialGradient id="lampglow"><stop offset="0" stop-color="var(--warm)" stop-opacity=".6"/><stop offset="1" stop-color="var(--warm)" stop-opacity="0"/></radialGradient>
<radialGradient id="firelight"><stop offset="0" stop-color="#ff9a3c" stop-opacity=".38"/><stop offset=".5" stop-color="#ff7a2a" stop-opacity=".12"/><stop offset="1" stop-color="#ff7a2a" stop-opacity="0"/></radialGradient>
<radialGradient id="starglow"><stop offset="0" stop-color="#ffd34d" stop-opacity=".6"/><stop offset="1" stop-color="#ffd34d" stop-opacity="0"/></radialGradient>
<radialGradient id="treeglow"><stop offset="0" stop-color="#ffcf7a" stop-opacity=".16"/><stop offset="1" stop-color="#ffcf7a" stop-opacity="0"/></radialGradient>
<linearGradient id="pot" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="var(--potlo)"/><stop offset=".38" stop-color="var(--pothi)"/><stop offset="1" stop-color="var(--potlo)"/></linearGradient>
<filter id="soft" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation=".7"/></filter>
<filter id="bloom" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation="3"/></filter>
<filter id="fairyglow" x="-.2" y="-.2" width="1.4" height="1.4"><feGaussianBlur stdDeviation="2.2"/></filter>
<mask id="crescent" maskUnits="userSpaceOnUse" x="910" y="50" width="70" height="70"><circle cx="942" cy="92" r="19" fill="#fff"/><circle cx="951" cy="85" r="16" fill="#000"/></mask>
<clipPath id="card"><rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12"/></clipPath>
<g id="canopy">{canopy}</g>
<mask id="caps" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}"><use href="#canopy" fill="#fff"/><use href="#canopy" fill="#000" transform="translate(1.5 9)"/></mask>
</defs>
<g clip-path="url(#card)">
<rect width="{W}" height="{H}" fill="url(#sky)"/>
{stars}
<circle cx="942" cy="92" r="72" fill="url(#moonglow)" class="glow"/>
{'<circle cx="942" cy="92" r="19" fill="var(--orb)" mask="url(#crescent)"/>' if dark or winter else '<circle cx="942" cy="92" r="24" fill="var(--orb)"/>'}
<path d="M0,334 C90,310 170,320 260,328 C360,336 430,298 540,306 C640,313 780,290 1000,306 V420 H0Z" fill="var(--hill1)"/>
<path d="M0,360 C120,344 200,354 300,356 C420,358 520,338 640,344 C760,350 880,338 1000,344 V420 H0Z" fill="var(--hill2)"/>
<ellipse cx="740" cy="190" rx="170" ry="150" fill="url(#treeglow)" class="glow"/>
<path d="M0,386 C80,374 160,360 300,362 C430,364 520,344 640,352 C740,358 860,350 1000,358 V420 H0Z" fill="var(--hill3)"/>
<g transform="translate(936 330)">
  <ellipse cx="0" cy="8" rx="40" ry="30" fill="url(#lampglow)" class="flicker"/>
  <rect x="-3" y="18" width="6" height="22" fill="var(--stonedk)"/>
  <rect x="-11" y="38" width="22" height="5" rx="1.5" fill="var(--stonedk)"/>
  <rect x="-9" y="2" width="18" height="15" rx="2" fill="var(--stone)"/>
  <rect x="-5" y="5" width="10" height="9" rx="1" fill="#ffcf6b" class="flicker"/>
  <path d="M-15,3 L0,-9 L15,3Z" fill="var(--stone)"/>
  {'<path d="M-16,2 C-10,-4 -4,-9 0,-11 C4,-9 10,-4 16,2 C10,0 -10,0 -16,2Z" fill="var(--snow)"/>' if winter else ""}
  <rect x="-1.5" y="-15" width="3" height="5" rx="1" fill="var(--stone)"/>
</g>
{pond(name)}
<g transform="translate({TREE_X} 0)">
<ellipse cx="232" cy="380" rx="112" ry="11" fill="#000" opacity=".16"/>
{ground}
<g class="sway">
  <g fill="var(--bark)">{"".join(f'<path d="{d}"/>' for d in limbs)}</g>
  <path d="{limb(trunk, 8, 2)}" fill="var(--barkhi)" opacity=".5" transform="translate(4 -1)"/>
  <g fill="var(--leaf0)">{tone(0)}</g>
  <g fill="var(--leaf1)">{tone(1)}</g>
  <g fill="var(--leaf2)">{tone(2)}</g>
  <g fill="var(--leaf3)">{tone(3)}</g>
  {f'<rect width="{W}" height="{H}" fill="var(--snow)" mask="url(#caps)"/>' if winter else ""}
  <g filter="url(#fairyglow)" opacity=".8">{fairy}</g>
  {fairy}
  {ornaments}
  {topstar}
</g>
<path d="M158,334 H306 L294,370 H170Z" fill="url(#pot)"/>
<rect x="150" y="328" width="164" height="10" rx="3" fill="var(--pothi)"/>
<rect x="174" y="368" width="16" height="8" rx="2" fill="var(--potlo)"/>
<rect x="274" y="368" width="16" height="8" rx="2" fill="var(--potlo)"/>
{'<path d="M150,330 C170,318 200,316 232,320 C266,316 296,318 314,330 C312,335 306,334 302,337 C300,342 296,342 294,337 C270,333 200,333 172,337 C170,344 165,345 163,338 C158,337 152,337 150,330Z" fill="var(--snow)"/>' if winter else '<path d="M156,330 C176,320 206,322 232,321 C262,320 290,322 308,330Z" fill="var(--leaf0)" opacity=".85"/>'}
{gifts}
{drops}
{leaves}
</g>
<g transform="translate(20 0)">
{firelight}
{fire}
</g>
{fireflies}
{flakes}
{garland}
<text class="tag" x="{W - 28}" y="{top - 10}" text-anchor="end">{tag} · {today.isoformat()}</text>
<text class="name" x="48" y="150">Hi, I'm Zain</text>
<text class="role" x="50" y="192">Android engineer</text>
<text class="label" x="50" y="226">Kotlin and Jetpack Compose,</text>
<text class="label" x="50" y="252">and native Windows tools in C#</text>
</g>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="none" stroke="var(--line)"/>
</svg>
"""


def strip(s, today, dark):
    """The numbers worth showing, zeros left out, and a year of weekly contributions."""
    width, height = 1000, 120
    facts = [(s["total"], "contributions, 12 months"), (s["stars"], "stars earned"), (s["repos"], "public projects")]
    if s["streak"] >= 3:
        facts.append((s["streak"], "day streak"))
    facts = [f for f in facts if f[0]]
    x, cells = 32, []
    for value, label in facts:
        cells.append(f'<text class="num" x="{x}" y="62">{value}</text><text class="cap" x="{x}" y="90">{label}</text>')
        x += max(len(label) * 8.2, len(str(value)) * 22) + 34
    left, right, base, tall = x + 6, width - 32, 74, 48
    weeks = s["weeks"][-52:]
    peak = max(weeks) or 1
    step = (right - left) / len(weeks)
    bars = "".join(
        f'<rect x="{left + i * step:.1f}" y="{base - max(2, tall * math.sqrt(c / peak)):.1f}" width="{step * .66:.1f}" '
        f'height="{max(2, tall * math.sqrt(c / peak)):.1f}" rx="1" fill="var(--leaf{2 if c else 3})" opacity="{1 if c else .35}"/>'
        for i, c in enumerate(weeks))
    background = "#0d1117" if dark else "#ffffff"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" lang="en">
<title>{", ".join(f"{v} {label}" for v, label in facts)}.</title>
<style>{palette(season(today), dark)}
.num{{font:700 36px {SANS};fill:var(--text)}}.cap{{font:400 15px {SANS};fill:var(--muted)}}</style>
<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="12" fill="{background}" stroke="var(--line)"/>
{"".join(cells)}
{bars}
<text class="cap" x="{left:.1f}" y="96">my year, week by week</text>
</svg>
"""


def main():
    user, out_dir = sys.argv[1], sys.argv[2]
    if "--input" in sys.argv:
        with open(sys.argv[sys.argv.index("--input") + 1], encoding="utf-8") as f:
            payload = json.load(f)
    else:
        payload = fetch(user)
    s = stats(payload)
    today = date.fromisoformat(sys.argv[sys.argv.index("--date") + 1]) if "--date" in sys.argv else s["today"]
    os.makedirs(out_dir, exist_ok=True)
    for suffix, dark in (("", False), ("-dark", True)):
        for file, svg in (("garden", draw(s, user, today, dark)), ("stats", strip(s, today, dark))):
            with open(os.path.join(out_dir, f"{file}{suffix}.svg"), "w", encoding="utf-8", newline="\n") as f:
                f.write(svg)


if __name__ == "__main__":
    main()
