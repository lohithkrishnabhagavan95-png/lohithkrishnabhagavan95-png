"""Refresh assets/stats.svg and the activity list in README.md from public GitHub data.

Run: GITHUB_TOKEN=... python update.py
"""
import json, os, re, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape

USER = "lohithkrishnabhagavan95-png"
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


def main():
    uid = api("users/" + USER)["node_id"]
    user = api("graphql", {"query": QUERY, "variables": {"u": USER, "id": uid}})["data"]["user"]
    lines = activity(api(f"users/{USER}/events/public?per_page=100"))
    with open("assets/stats.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write(render(user))
    if lines:  # GitHub drops old events; keep the last list rather than blanking it
        with open("README.md", encoding="utf-8") as f:
            readme = f.read()
        start, end = "<!--START_SECTION:activity-->", "<!--END_SECTION:activity-->"
        new, n = re.subn(f"{start}.*?{end}", lambda _: f"{start}\n{lines}\n{end}", readme, flags=re.S)
        assert n == 1, "activity markers missing from README.md"
        with open("README.md", "w", encoding="utf-8", newline="\n") as f:
            f.write(new)


if __name__ == "__main__":
    assert [period(h) for h in (0, 5, 6, 12, 18, 23)] == ["Night", "Night", "Morning", "Daytime", "Evening", "Evening"]
    pr = lambda a, n: {"type": "PullRequestEvent", "repo": {"name": "a/b"}, "payload": {"action": a, "number": n}}
    assert activity([pr("merged", 2), pr("opened", 2)]) == "1. Merged PR [#2](https://github.com/a/b/pull/2) in [b](https://github.com/a/b)"
    main()
