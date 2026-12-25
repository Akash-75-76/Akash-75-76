"""Draws the GitHub stats card in the README.

Reads public numbers from the GitHub API and writes two pictures:
out/stats.svg (computer) and out/stats-phone.svg (phone).
Runs once a day from .github/workflows/stats.yml. Needs only Python.
"""
import json
import os
import urllib.request
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

USER = "Akash-75-76"
HERE = Path(__file__).parent
LETTERS = json.loads((HERE / "letters.json").read_text())
SKIP = {"HTML", "CSS", "SCSS", "EJS", "Jupyter Notebook", "MDX", "Dockerfile", "Shell", "Batchfile", "PowerShell"}
COLORS = ["#7cc7ff", "#ffc93c", "#3ddc97", "#ff7ac6", "#8f82ff", "#ff6b6b"]


def ask(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    answer = json.load(urllib.request.urlopen(request, timeout=30))
    if answer.get("errors"):
        raise SystemExit(answer["errors"])
    return answer["data"]["user"]


CALENDAR = "contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } }"


def read():
    user = ask(
        "query($u:String!){ user(login:$u){ contributionsCollection { contributionYears " + CALENDAR + " }"
        " repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC) {"
        " nodes { languages(first:10) { edges { size node { name } } } } } } }",
        u=USER,
    )
    recent = user["contributionsCollection"]
    days = {}
    for year in recent["contributionYears"]:
        part = ask(
            "query($u:String!,$a:DateTime!,$b:DateTime!){ user(login:$u){ contributionsCollection(from:$a,to:$b) { " + CALENDAR + " } } }",
            u=USER, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z",
        )
        for week in part["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                if day["date"] <= date.today().isoformat():
                    days[day["date"]] = day["contributionCount"]
    sizes = Counter()
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            if edge["node"]["name"] not in SKIP:
                sizes[edge["node"]["name"]] += edge["size"]
    calendar = recent["contributionCalendar"]
    weeks = [(w["contributionDays"][0]["date"], sum(d["contributionCount"] for d in w["contributionDays"])) for w in calendar["weeks"]]
    active = sum(d["contributionCount"] > 0 for w in calendar["weeks"] for d in w["contributionDays"])
    return {"year": calendar["totalContributions"], "active": active, "days": days, "weeks": weeks, "languages": sizes}


def longest_streak(days):
    best = run = 0
    before = None
    for day in sorted(d for d, count in days.items() if count):
        today = date.fromisoformat(day)
        run = run + 1 if before == today - timedelta(days=1) else 1
        best, before = max(best, run), today
    return best


def width(words, size, font):
    return sum(LETTERS[font][c][0] for c in words) * size / 1000


def write(words, x, y, size, font, color):
    parts, at = [], 0
    for c in words:
        advance, shape = LETTERS[font][c]
        if shape:
            parts.append(f'<path transform="translate({at})" d="{shape}"/>')
        at += advance
    return f'<g fill="{color}" transform="translate({x:.1f} {y:.1f}) scale({size / 1000})">{"".join(parts)}</g>'


def draw(data, W, edge, columns, big, small, bars):
    first = min(d for d, count in data["days"].items() if count)
    since = date.fromisoformat(first).strftime("%B %Y")
    numbers = [
        (f'{data["year"]:,}', "in the last 12 months"),
        (f'{sum(data["days"].values()):,}', f"since {since}"),
        (f'{data["active"]}', "active days in the year"),
        (f'{longest_streak(data["days"])}', "days in a row, my best"),
    ]
    inside, body = W - 2 * edge, []
    y = edge * 0.6 + big
    for i, (number, label) in enumerate(numbers):
        x = edge + (i % columns) * inside / columns
        top = y + (i // columns) * (big + small * 2.6)
        body.append(write(number, x - 2, top, big, "big", "#ffffff"))
        body.append(write(label, x, top + small * 1.5, small, "text", "#cfcaf0"))
    y += ((len(numbers) - 1) // columns) * (big + small * 2.6) + small * 1.5 + small * 1.8

    # One bar for each week of the last year.
    top_week, step = max(count for _, count in data["weeks"]) or 1, inside / len(data["weeks"])
    month, free = None, 0
    for i, (day, count) in enumerate(data["weeks"]):
        # The square root keeps quiet weeks visible next to very busy ones.
        h = max(3, bars * (count / top_week) ** 0.5)
        x = edge + i * step
        body.append(f'<rect class="b" style="animation-delay:{i * 0.015:.2f}s" x="{x:.1f}" y="{y + bars - h:.1f}" width="{step * 0.68:.1f}" height="{h:.1f}" rx="2" fill="{"#3ddc97" if count else "#3a3570"}"/>')
        name = date.fromisoformat(day).strftime("%b")
        if name != month and x >= free and x + width(name, small * 0.85, "text") < W - edge:
            if month is not None or date.fromisoformat(day).day <= 7:
                body.append(write(name, x, y + bars + small * 1.4, small * 0.85, "text", "#a9a3d9"))
                free = x + width(name, small * 0.85, "text") + small * 0.8
            month = name
    y += bars + small * 3

    # Share of each language in the public repositories.
    every = sum(data["languages"].values())
    top = [(name, size) for name, size in data["languages"].most_common(5) if size >= every * 0.01]
    total, x = sum(size for _, size in top) or 1, edge
    body.append(f'<clipPath id="r"><rect x="{edge}" y="{y}" width="{inside}" height="14" rx="7"/></clipPath><g clip-path="url(#r)">')
    for (_, size), color in zip(top, COLORS):
        part = inside * size / total
        body.append(f'<rect x="{x:.1f}" y="{y}" width="{part + 0.5:.1f}" height="14" fill="{color}"/>')
        x += part
    body.append("</g>")
    x, y = edge, y + 14 + small * 1.7
    for (name, size), color in zip(top, COLORS):
        share = f"{100 * size / total:.0f}%"
        after_name = 30 + width(name, small, "bold")
        long = after_name + width(share, small, "text")
        if x + long > W - edge:
            x, y = edge, y + small * 1.7
        body.append(f'<circle cx="{x + 7:.1f}" cy="{y - small * 0.34:.1f}" r="7" fill="{color}"/>')
        body.append(write(name, x + 22, y, small, "bold", "#ffffff"))
        body.append(write(share, x + after_name, y, small, "text", "#cfcaf0"))
        x += long + small * 1.6
    H = round(y + edge * 0.75)

    about = "GitHub contributions: " + ", ".join(f"{n} {l}" for n, l in numbers) + ". Languages: " + ", ".join(n for n, _ in top)
    style = (".b{transform-box:fill-box;transform-origin:bottom;animation:up .6s ease-out backwards}"
             "@keyframes up{from{transform:scaleY(0)}}@media(prefers-reduced-motion:reduce){.b{animation:none}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{about}"><style>{style}</style>'
            f'<rect width="{W}" height="{H}" rx="20" fill="#1d1a3d"/>{"".join(body)}</svg>\n')


if __name__ == "__main__":
    data = read()
    out = Path("out")
    out.mkdir(exist_ok=True)
    (out / "stats.svg").write_text(draw(data, 1200, 64, 4, 60, 23, 110))
    (out / "stats-phone.svg").write_text(draw(data, 600, 34, 2, 58, 24, 100))
    print(data["year"], sum(data["days"].values()), data["active"], longest_streak(data["days"]), data["languages"].most_common(8))
