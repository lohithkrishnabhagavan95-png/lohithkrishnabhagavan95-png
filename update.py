"""Runs this profile: moves the drone, checks the live sites, redraws the art, rewrites README sections.

Run: GITHUB_TOKEN=... python update.py
"""
import json, os, re, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from xml.etree import ElementTree

USER = "lohithkrishnabhagavan95-png"
# Landing pads in marker-ID order: slug -> label. Each ID is a real ArUco DICT_4X4_50 marker.
PADS = {"policypal": "PolicyPal", "albatross": "Albatross", "orbit": "LKB Orbit", "qr-ordering": "QR Ordering", "dermai": "DermAI"}
MARKERS = [0xB532, 0x0F9A, 0x332D, 0x9946, 0x549E]
SITES = {"AKCCEL": "https://akccel.com", "Box of Biryani": "https://boxofbiryani.in", "AccelUAV": "https://acceluav.in",
         "Rakhi Wheels": "https://rakhi-wheels.vercel.app", "Portfolio": "https://portfolio-beta-orpin-99.vercel.app"}
KEEP_CHECKS = 28  # one week at four runs a day
IST = timezone(timedelta(hours=5, minutes=30))
PALETTE = ["#ffe45c", "#9fb2ff", "#5ad1a5", "#ff9b71", "#d59bf6", "#7f8bb8"]
SHADES = {"NONE": "#1b2a5c", "FIRST_QUARTILE": "#5c6048", "SECOND_QUARTILE": "#94894e",
          "THIRD_QUARTILE": "#cab755", "FOURTH_QUARTILE": "#ffe45c"}
# ponytail: newest 100 repos and 100 commits per repo; paginate if either is outgrown
QUERY = """query($u:String!,$id:ID){user(login:$u){followers{totalCount}
contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{contributionCount contributionLevel weekday date}}}}
repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,orderBy:{field:PUSHED_AT,direction:DESC}){totalCount nodes{name stargazerCount
languages(first:10){edges{size node{name}}}
defaultBranchRef{target{... on Commit{history(first:100,author:{id:$id}){nodes{authoredDate}}}}}}}}}"""


def api(path, body=None):
    req = urllib.request.Request("https://api.github.com/" + path, data=body and json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if isinstance(data, dict) and data.get("errors"):
        raise SystemExit(data["errors"])
    return data


def period(hour):
    return "Morning" if 6 <= hour < 12 else "Daytime" if 12 <= hour < 18 else "Evening" if 18 <= hour < 24 else "Night"


def activity(events, limit=5):
    lines, seen = [], set()
    for e in events:
        repo, p, kind = e["repo"]["name"], e["payload"], e["type"]
        url = f"https://github.com/{repo}"
        if repo == f"{USER}/{USER}":
            continue  # this repo's own updates are noise
        if kind == "PullRequestEvent":
            n = p["number"]
            key, text = (kind, repo, n), f"{p['action'].capitalize()} PR [#{n}]({url}/pull/{n}) in"
        elif kind == "IssuesEvent":
            n = p["issue"]["number"]
            key, text = (kind, repo, n), f"{p['action'].capitalize()} issue [#{n}]({url}/issues/{n}) in"
        elif kind == "ReleaseEvent":
            key, text = (kind, repo, p["release"]["id"]), f"Released [{p['release']['tag_name']}]({p['release']['html_url']}) of"
        elif kind == "PushEvent":
            key, text = (kind, repo), "Pushed to"
        elif kind == "CreateEvent" and p["ref_type"] == "repository":
            key, text = (kind, repo), "Created"
        else:
            continue
        if key not in seen:  # events are newest first, so keep only the latest state
            seen.add(key)
            lines.append(f"{len(lines) + 1}. {text} [{repo.split('/')[1]}]({url})")
    return "\n".join(lines[:limit])


def text(x, y, s, size=14, fill="#c3cdf2", extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(s))}</text>'


def render(u):
    cal, repos = u["contributionsCollection"]["contributionCalendar"], u["repositories"]
    langs, times = Counter(), Counter()
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] += e["size"]
        for c in ((r["defaultBranchRef"] or {}).get("target") or {}).get("history", {}).get("nodes", []):
            times[period(datetime.fromisoformat(c["authoredDate"].replace("Z", "+00:00")).astimezone(IST).hour)] += 1
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 440" font-family="Segoe UI,Helvetica,Arial,sans-serif">',
         '<rect width="840" height="440" rx="14" fill="#0d1a42"/>']
    stats = [(cal["totalContributions"], "contributions in the last year"), (repos["totalCount"], "public repositories"),
             (sum(r["stargazerCount"] for r in repos["nodes"]), "stars"), (u["followers"]["totalCount"], "followers")]
    for x, (n, label) in zip((36, 286, 476, 646), [s for s in stats if s[0]]):
        o += [text(x, 60, n, 32, "#fff", 'font-weight="700"'), text(x, 82, label)]
    for i, w in enumerate(cal["weeks"]):
        for d in w["contributionDays"]:
            o.append(f'<rect x="{36 + i * 14.5:.1f}" y="{110 + d["weekday"] * 14.5}" width="11.5" height="11.5" rx="2.5" '
                     f'fill="{SHADES[d["contributionLevel"]]}"><title>{d["date"]}: {d["contributionCount"]}</title></rect>')
    o.append(text(36, 260, "Most used languages", 17, "#fff", 'font-weight="600"'))
    top = langs.most_common(5)
    total = sum(langs.values()) or 1
    if len(langs) > 5:
        top.append(("Other", total - sum(n for _, n in top)))
    x = 36
    for i, (name, n) in enumerate(top):
        w = 350 * n / total
        o.append(f'<rect x="{x:.1f}" y="278" width="{w:.1f}" height="12" fill="{PALETTE[i]}"/>')
        x += w
        cx, cy = 42 + i % 2 * 180, 322 + i // 2 * 30
        o += [f'<circle cx="{cx}" cy="{cy - 5}" r="5" fill="{PALETTE[i]}"/>', text(cx + 14, cy, f"{name} {100 * n / total:.1f}%")]
    commits = sum(times.values())
    if commits:
        best = times.most_common(1)[0][0]
        title = "I commit most " + ("at night" if best == "Night" else f"in the {best.lower()}")
        o.append(text(450, 260, title, 17, "#fff", 'font-weight="600"'))
        for i, (name, hours) in enumerate([("Morning", "6–12"), ("Daytime", "12–18"), ("Evening", "18–24"), ("Night", "0–6")]):
            y, share = 292 + i * 30, times[name] / commits
            o += [text(450, y, f"{name} {hours}"), f'<rect x="570" y="{y - 10}" width="170" height="10" rx="5" fill="#1b2a5c"/>',
                  f'<rect x="570" y="{y - 10}" width="{170 * share:.1f}" height="10" rx="5" fill="#ffe45c"/>', text(804, y, f"{100 * share:.0f}%", 14, "#fff", 'text-anchor="end"')]
    o.append(text(36, 418, "Languages and commit times come from my public repositories. Times are IST.", 12, "#9aa7d6"))
    return "\n".join(o) + "\n</svg>\n"


def requested_pad(title):
    """Issue titles come from strangers: only an exact pad name gets through."""
    m = re.fullmatch(r"fly:\s*([a-z-]+)", title.strip().lower())
    return m[1] if m and m[1] in PADS else None


def fly(state, issues):
    """Apply flight requests, oldest first. Returns [(issue number, reply)]."""
    replies = []
    for i in issues:
        if "pull_request" in i or not i["title"].lower().startswith("fly:"):
            continue
        pad = requested_pad(i["title"])
        if pad:
            state.update(pad=pad, pilot=i["user"]["login"], flights=state["flights"] + 1)
            replies.append((i["number"], f"Landed on {PADS[pad]}. Flight {state['flights']} is yours. The picture on the profile can take about five minutes to refresh."))
        else:
            replies.append((i["number"], "No pad with that name. Pads: " + ", ".join(PADS)))
    return replies


def check(url):
    """[up, milliseconds]. A 4xx still means the server answered, since some hosts refuse bots."""
    for _ in range(2):
        start = time.monotonic()
        try:
            with urllib.request.urlopen(url, timeout=12):
                pass
        except urllib.error.HTTPError as e:
            if e.code >= 500:
                continue
        except OSError:
            continue
        return [1, round((time.monotonic() - start) * 1000)]
    return [0, None]


def ground(x, z):
    """Project a point on the ground (x across, z away) onto the hero image."""
    return 420 + 420 * x / z, 205 + 330 / z


def quad(x, z, w, d, fill):
    pts = " ".join("%.1f,%.1f" % ground(*p) for p in ((x, z + d), (x + w, z + d), (x + w, z), (x, z)))
    return f'<polygon points="{pts}" fill="{fill}" stroke="{fill}" stroke-width=".5"/>'


def marker(bits, x, z, size=.46):
    """White card, black border, then the 4x4 code. Row 0 is farthest away."""
    c = size / 8
    out = [quad(x, z, size, size, "#f2f5ff"), quad(x + c, z + c, 6 * c, 6 * c, "#0a1230")]
    for n in range(16):
        if bits >> (15 - n) & 1:
            out.append(quad(x + (2 + n % 4) * c, z + (5 - n // 4) * c, c, c, "#f2f5ff"))
    return out


def hero(state):
    target, size, z = list(PADS).index(state["pad"]), .46, 1.9
    xs = [-1.68 + i * .725 for i in range(5)]
    px, py = ground(xs[target] + size / 2, z + size / 2)
    near, far = [(xs[target], z), (xs[target] + size, z)], [(xs[target], z + size), (xs[target] + size, z + size)]
    outline = near + far[1:] if target < 2 else far[:1] + near if target > 2 else near
    beam = " ".join("%.0f,%.0f" % ground(*p) for p in outline)
    o = [f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 430" font-family="Segoe UI,Helvetica,Arial,sans-serif">
<style>
.d{{animation:fly 11s cubic-bezier(.45,0,.2,1) infinite}}
.p{{transform-box:fill-box;transform-origin:center;animation:spin .18s linear infinite alternate}}
.b{{opacity:0;animation:beam 11s ease infinite}}
@keyframes fly{{0%{{transform:translate(-90px,212px)}}22%{{transform:translate({px + 16:.0f}px,232px)}}30%,42%{{transform:translate({px:.0f}px,238px)}}52%{{transform:translate({px - 4:.0f}px,{(238 + py) / 2:.0f}px)}}62%,86%{{transform:translate({px:.0f}px,{py:.0f}px)}}100%{{transform:translate(930px,190px)}}}}
@keyframes spin{{from{{transform:scaleX(1)}}to{{transform:scaleX(.25)}}}}
@keyframes beam{{0%,28%{{opacity:0}}32%,44%{{opacity:.35}}50%,100%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.d,.p,.b{{animation:none}}.d{{transform:translate({px:.0f}px,{py:.0f}px)}}}}
</style>
<clipPath id="c"><rect width="840" height="430" rx="14"/></clipPath><g clip-path="url(#c)"><rect width="840" height="430" fill="#0d1a42"/><rect y="205" width="840" height="225" fill="#101f4f"/>"""]
    grid = [(ground(x, 1.4), ground(x, 14)) for x in range(-14, 15)] + [((0, ground(0, d)[1]), (840, ground(0, d)[1])) for d in (1.6, 1.9, 2.36, 3, 4, 6, 14)]
    o.append('<path stroke="#2b3d7d" d="' + "".join("M%.1f %.1fL%.1f %.1f" % (*a, *b) for a, b in grid) + '"/>')
    o += [text(36, 68, "Lohith Krishna Bhagavan", 42, "#fff", 'font-weight="700"'),
          text(36, 106, "Software engineer, agentic AI and DevOps", 23, "#ffe45c")]
    for i, (label, x) in enumerate(zip(PADS.values(), xs)):
        o += marker(MARKERS[i], x, z, size)
        lx = ground(x + size / 2, z + size / 2)[0]
        o.append(text(f"{lx:.0f}", 408, label, 17, "#ffe45c" if i == target else "#c3cdf2", 'text-anchor="middle"' + (' font-weight="700"' if i == target else "")))
    o += [f'<polygon class="b" points="{px:.0f},225 {beam}" fill="#ffe45c"/>',
          """<g class="d"><g transform="scale(.66) translate(-360 -103)">
<path d="M298 66H422M344 88L334 102M376 88L386 102M326 102H342M378 102H394M298 66V54M422 66V54" stroke="#f2f5ff" stroke-width="5" stroke-linecap="round"/>
<rect x="332" y="58" width="56" height="32" rx="11" fill="#ffe45c"/><circle cx="360" cy="78" r="6" fill="#0d1a42"/>
<rect class="p" x="266" y="49" width="64" height="5" rx="2.5" fill="#9fb2ff"/><rect class="p" x="390" y="49" width="64" height="5" rx="2.5" fill="#9fb2ff"/></g></g></g></svg>
"""]
    return "\n".join(o)


def service_table(checks):
    rows = ["| Site | Now | Response | Last 7 days |", "|---|---|---|---|"]
    for name, url in SITES.items():
        up, ms = checks[name][-1]
        n = len(checks[name])
        rows.append(f"| [{name}]({url}) | {'🟢 up' if up else '🔴 down'} | {f'{ms} ms' if up else 'none'} | {sum(c[0] for c in checks[name])} of {n} checks passed |")
    return "\n".join(rows)


def section(readme, name, body):
    start, end = f"<!--START_SECTION:{name}-->", f"<!--END_SECTION:{name}-->"
    new, n = re.subn(f"{start}.*?{end}", lambda _: f"{start}\n{body}\n{end}", readme, flags=re.S)
    assert n == 1, f"{name} markers missing from README.md"
    return new


def write(path, body):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)


def main():
    with open("state.json", encoding="utf-8") as f:
        state = json.load(f)
    uid = api("users/" + USER)["node_id"]
    user = api("graphql", {"query": QUERY, "variables": {"u": USER, "id": uid}})["data"]["user"]
    events = activity(api(f"users/{USER}/events/public?per_page=100"))
    # ponytail: 100 requests per run; the rest wait for the next one
    replies = fly(state, api(f"repos/{USER}/{USER}/issues?state=open&sort=created&direction=asc&per_page=100"))
    with ThreadPoolExecutor() as pool:
        for name, result in zip(SITES, pool.map(check, SITES.values())):
            state["checks"][name] = (state["checks"].get(name, []) + [result])[-KEEP_CHECKS:]

    art = {"assets/hero.svg": hero(state), "assets/stats.svg": render(user)}
    for svg in art.values():
        ElementTree.fromstring(svg)  # a broken image must fail the run, not reach the page
    up = sum(state["checks"][n][-1][0] for n in SITES)
    pad, pilot = PADS[state["pad"]], state["pilot"]
    log = "\n".join(["```text", f"run      {datetime.now(IST):%d %b %Y, %H:%M} IST",
                     f"observe  {user['repositories']['totalCount']} public repos, {len(SITES)} live sites, {len(replies)} flight requests",
                     f"plan     {'fly to ' + pad if replies else 'no new requests, hold on ' + pad}",
                     "act      redraw the field and stats, rewrite this page",
                     f"verify   images are valid, {up} of {len(SITES)} sites answered", "```"])
    flight = (f"Flight {state['flights']}: the drone is on **{pad}**, sent by [{pilot}](https://github.com/{pilot})." if pilot
              else f"The drone is on **{pad}**. Nobody has flown it yet, so flight 1 is open.")
    with open("README.md", encoding="utf-8") as f:
        readme = f.read()
    for name, body in {"flight": flight, "services": service_table(state["checks"]), "log": log, "activity": events}.items():
        if body:  # GitHub drops old events; keep the last list rather than blanking it
            readme = section(readme, name, body)
    for path, svg in art.items():
        write(path, svg)
    write("README.md", readme)
    write("state.json", json.dumps(state, indent=1) + "\n")
    write("replies.tsv", "".join(f"{n}\t{msg}\n" for n, msg in replies))


def test():
    assert [period(h) for h in (0, 5, 6, 12, 18, 23)] == ["Night", "Night", "Morning", "Daytime", "Evening", "Evening"]
    pr = lambda a, n: {"type": "PullRequestEvent", "repo": {"name": "a/b"}, "payload": {"action": a, "number": n}}
    assert activity([pr("merged", 2), pr("opened", 2)]) == "1. Merged PR [#2](https://github.com/a/b/pull/2) in [b](https://github.com/a/b)"
    assert requested_pad("Fly: orbit ") == "orbit"
    assert not any(map(requested_pad, ["fly: mars", "fly: orbit; rm -rf /", "fly: $(id)", "orbit", "fly:"]))
    state = {"pad": "policypal", "pilot": None, "flights": 0}
    issue = lambda n, t: {"number": n, "title": t, "user": {"login": "ada"}}
    replies = fly(state, [issue(1, "fly: orbit"), issue(2, "a real bug"), issue(3, "fly: mars"), {**issue(4, "fly: dermai"), "pull_request": {}}])
    assert state == {"pad": "orbit", "pilot": "ada", "flights": 1} and [n for n, _ in replies] == [1, 3]
    for pad in PADS:
        ElementTree.fromstring(hero({"pad": pad}))


if __name__ == "__main__":
    test()
    main()
