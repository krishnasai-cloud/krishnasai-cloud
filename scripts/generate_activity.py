"""Build theme-aware SVGs from real GitHub contribution data. No external packages."""
import collections
import datetime as dt
import json
import os
from pathlib import Path
import urllib.request
from xml.sax.saxutils import escape

QUERY = """
query($login:String!) {
  user(login:$login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first:100, ownerAffiliations:OWNER, privacy:PUBLIC, isFork:false) {
      totalCount
      nodes { stargazerCount primaryLanguage { name } }
    }
  }
}
"""

def fetch():
    login = os.environ["GITHUB_REPOSITORY_OWNER"]
    token = os.environ["GH_TOKEN"]
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "User-Agent": "Krishnasai-Profile-Activity"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError("GitHub did not return a contribution calendar.")
    return result["data"]["user"]

def summarize(user):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    weeks = calendar["weeks"]
    if not 1 <= len(weeks) <= 54:
        raise ValueError("Unexpected calendar length")
    counts = {}
    cells = []
    for col, week in enumerate(weeks):
        for day in week["contributionDays"]:
            date = dt.date.fromisoformat(day["date"])
            count = int(day["contributionCount"])
            if count < 0:
                raise ValueError("Invalid contribution count")
            row = (date.weekday() + 1) % 7  # Sunday first
            cells.append((col, row, date, count))
            counts[date] = count
    if not counts:
        raise ValueError("Empty calendar")
    latest = max(counts)
    end = latest if counts[latest] else latest - dt.timedelta(days=1)
    current = 0
    while counts.get(end, 0):
        current += 1
        end -= dt.timedelta(days=1)
    longest = run = 0
    day = min(counts)
    while day <= latest:
        run = run + 1 if counts.get(day, 0) else 0
        longest = max(longest, run)
        day += dt.timedelta(days=1)
    repos = user["repositories"]
    nodes = repos["nodes"]
    languages = collections.Counter(x["primaryLanguage"]["name"] for x in nodes if x["primaryLanguage"])
    stars = sum(x["stargazerCount"] for x in nodes)
    return calendar, cells, current, longest, repos["totalCount"], languages, stars

def render(user, mode):
    calendar, cells, current, longest, repos, languages, stars = summarize(user)
    dark = mode == "dark"
    bg, border, main, muted, grid, positive, snake = (
        ("#0b1426", "#334766", "#edf5ff", "#a0b2cf", "#1b2a40",
         ["#164e63", "#0e7490", "#0891b2", "#22d3ee"], "#c4b5fd") if dark else
        ("#f3f7fc", "#c6d6e7", "#17243b", "#475d7b", "#dce5f0",
         ["#a5f3fc", "#67e8f9", "#0891b2", "#155e75"], "#6d28d9"))
    width, height = 1100, 354
    size, gap, start_x, start_y = 14, 4, 98, 154
    pitch = size + gap
    fmt = lambda number: f"{number:,}"
    title = "GitHub contribution activity — actual GitHub calendar"
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img"><title>{title}</title>',
              f'<rect width="{width}" height="{height}" rx="18" fill="{bg}"/>',
              f'<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="17" fill="none" stroke="{border}"/>',
              f'<g font-family="system-ui, -apple-system, Segoe UI, Arial, sans-serif" fill="{main}">']
    def label(x, y, value, size=14, fill=muted, weight=400):
        pieces.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}">{escape(str(value))}</text>')
    label(25, 31, "GITHUB ACTIVITY", 15, main, 700)
    metrics = [(fmt(calendar["totalContributions"]), "Contributions"),
               (f"{current}d", "Current streak"),
               (f"{longest}d", "Longest streak"),
               (fmt(repos), "Public non-fork repos")]
    for i, (value, caption) in enumerate(metrics):
        x = 25 + i * 268
        pieces.append(f'<rect x="{x}" y="43" width="250" height="67" rx="9" fill="none" stroke="{border}"/>')
        label(x+13, 76, value, 25, main, 700)
        label(x+13, 96, caption, 12)
    for row, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        label(47, start_y+row*pitch+11, name, 11)
    high = max((n for _, _, _, n in cells), default=1) or 1
    last_month = None
    for col, row, date, count in cells:
        x, y = start_x+col*pitch, start_y+row*pitch
        month = (date.year, date.month)
        if month != last_month and date.day <= 7:
            label(x, start_y-10, date.strftime("%b"), 11)
            last_month = month
        fill = grid if not count else positive[min(3, (count-1)*4//high)]
        pieces.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="3" fill="{fill}"><title>{date}: {count} contributions</title></rect>')
    # Snake traverses the real contribution squares; the color of every cell remains factual.
    by_column = collections.defaultdict(list)
    for col, row, _, _ in cells:
        by_column[col].append(row)
    ordered = []
    for col in sorted(by_column):
        rows = sorted(by_column[col], reverse=bool(col%2))
        ordered.extend((start_x+col*pitch+size/2, start_y+row*pitch+size/2) for row in rows)
    motion = "M" + " L".join(f"{x:g} {y:g}" for x, y in ordered)
    # Tail and head use the same trajectory; negative begin offsets keep the segments moving together.
    for index in range(5, -1, -1):
        radius = 5.3 if index == 0 else 4.7-index*.3
        pieces.append(f'<circle r="{radius:.1f}" fill="{snake}" opacity="{1-index*.115:.3f}"><animateMotion path="{motion}" dur="70s" begin="{-.24*(5-index):.2f}s" repeatCount="indefinite" calcMode="paced"/></circle>')
    label(25, 298, "Less", 11)
    for i, color in enumerate([grid]+positive):
        pieces.append(f'<rect x="{60+i*19}" y="286" width="14" height="14" rx="3" fill="{color}"/>')
    label(161, 298, "More", 11)
    lang_text = " · ".join(f"{name}: {count}" for name, count in languages.most_common(4)) or "No primary language data"
    label(250, 298, "Primary languages: "+lang_text, 12)
    star_label = "Stars (first 100 non-fork repos)" if repos > 100 else "Stars on public non-fork repos"
    label(25, 328, f"{star_label}: {stars:,}", 12)
    label(650, 328, f"Updated {dt.datetime.now(dt.timezone.utc):%Y-%m-%d} UTC • GitHub data", 12)
    pieces.append("</g></svg>")
    return "\n".join(pieces)

def main():
    user = fetch()
    outputs = {mode: render(user, mode) for mode in ("dark", "light")}
    for mode, svg in outputs.items():
        path = Path("assets") / f"activity-{mode}.svg"
        path.write_text(svg, encoding="utf-8")

if __name__ == "__main__":
    main()
