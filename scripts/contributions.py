"""Write contributions.svg (weekly chart) and stats.json (README badge values)."""
import json
import os
import sys
import urllib.request
from datetime import date

QUERY = """query($login: String!, $prs: String!, $issues: String!) {
  user(login: $login) { contributionsCollection { contributionCalendar {
    totalContributions weeks { contributionDays { date contributionCount } }
  } } }
  prs: search(query: $prs, type: ISSUE) { issueCount }
  issues: search(query: $issues, type: ISSUE) { issueCount }
}"""


def fetch(login, token):
    # Only work in other people's public repositories counts as upstream.
    upstream = f"author:{login} -user:{login} is:public"
    variables = {
        "login": login,
        "prs": f"{upstream} is:pr is:merged",
        "issues": f"{upstream} is:issue",
    }
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-chart"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        sys.exit(f"GraphQL error: {body['errors']}")
    return body


def calendar(body):
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def stats(body):
    cal = calendar(body)
    counts = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]]
    runs, run = [], 0
    for n in counts:
        run = run + 1 if n else 0
        runs.append(run)
    # A quiet today does not end the streak until the day is over.
    current = runs[-1] or (runs[-2] if len(runs) > 1 else 0)
    return {
        "contributions": f"{cal['totalContributions']:,}",
        "active_days": sum(n > 0 for n in counts),
        "current_streak": f"{current} days",
        "longest_streak": f"{max(runs)} days",
        "merged_prs": body["data"]["prs"]["issueCount"],
        "issues": body["data"]["issues"]["issueCount"],
    }


def render(body):
    cal = calendar(body)
    weeks = [w["contributionDays"] for w in cal["weeks"]]
    totals = [sum(d["contributionCount"] for d in w) for w in weeks]
    active = sum(d["contributionCount"] > 0 for w in weeks for d in w)
    peak = max(totals) or 1

    width, base, height, left = 840, 170, 110, 20
    step = (width - 2 * left) / len(weeks)
    bars, labels, month = [], [], None
    for i, (week, n) in enumerate(zip(weeks, totals)):
        x = left + i * step
        h = max(2, n / peak * height)
        first = date.fromisoformat(week[0]["date"])
        bars.append(
            f'<rect class="{"bar" if n else "zero"}" x="{x:.1f}" y="{base - h:.1f}" '
            f'width="{step - 3:.1f}" height="{h:.1f}" rx="1.5"/>'
        )
        # Skip a label with no room before the next month or the right edge.
        if first.month != month and first.day <= 7 and i < len(weeks) - 1:
            labels.append(f'<text class="muted" x="{x:.1f}" y="{base + 18}">{first:%b}</text>')
        month = first.month

    total = cal["totalContributions"]
    title = f"{total:,} contributions in the last 12 months"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 200" role="img" aria-label="{title}">
<style>
text {{ font: 12px -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; fill: #1f2328 }}
.title {{ font-size: 15px; font-weight: 600 }} .muted {{ fill: #59636e }}
.bar {{ fill: #0969da }} .zero {{ fill: #d1d9e0 }}
@media (prefers-color-scheme: dark) {{
text {{ fill: #f0f6fc }} .muted {{ fill: #9198a1 }} .bar {{ fill: #4493f8 }} .zero {{ fill: #3d444d }}
}}
</style>
<text class="title" x="{left}" y="24">{title}</text>
<text class="muted" x="{width - left}" y="24" text-anchor="end">{active} active days, busiest week {peak}</text>
{chr(10).join(bars + labels)}
</svg>
"""


if __name__ == "__main__":
    out = sys.argv[1]
    body = fetch(os.environ["LOGIN"], os.environ["GITHUB_TOKEN"])
    svg, numbers = render(body), stats(body)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "contributions.svg"), "w") as f:
        f.write(svg)
    with open(os.path.join(out, "stats.json"), "w") as f:
        json.dump(numbers, f, indent=2)
