"""Render public GitHub activity and language usage as a self-contained SVG.

Run with Python 3.11+ from the repository root. Only public, non-fork repos
contribute language bytes. The calendar is the same public year GitHub shows
to a signed-out visitor, including any anonymized activity the owner shares.
"""
import json
import os
import re
import time
from collections import Counter
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

OWNER = "singhpratham586"
API = "https://api.github.com/"
OUT = Path("assets/contributions.svg")


def read(url):
    headers = {"User-Agent": "public-profile-art"}
    if url.startswith(API) and (token := os.getenv("GH_TOKEN")):
        headers["Authorization"] = f"Bearer {token}"
    for i in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=25) as response:
                return response.read().decode("utf-8")
        except OSError:
            if i == 2:
                raise
            time.sleep(2 ** i)


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells, self.counts, self.target = {}, {}, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "td" and "data-date" in a and "data-level" in a:
            self.cells[a["id"]] = date.fromisoformat(a["data-date"]), int(a["data-level"])
        elif tag == "tool-tip":
            self.target = a.get("for")

    def handle_data(self, data):
        if self.target and (m := re.search(r"(No|[0-9,]+) contributions? on ", data)):
            n = m[1].replace(",", "")
            self.counts[self.target] = 0 if n == "No" else int(n)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.target = None


def calendar(page):
    parser = Calendar()
    parser.feed(page)
    days = sorted((day, level, parser.counts[key]) for key, (day, level) in parser.cells.items())
    if not 365 <= len(days) <= 371 or (days[-1][0] - days[0][0]).days != len(days) - 1:
        raise ValueError("Incomplete public calendar")
    year = re.search(r"([0-9,]+)\s+contributions?\s+in the last year", page)
    if year and sum(d[2] for d in days) != int(year[1].replace(",", "")):
        raise ValueError("Calendar count does not match GitHub")
    return days


def languages():
    totals = Counter()
    for page in range(1, 101):
        repos = json.loads(read(f"{API}users/{OWNER}/repos?type=owner&per_page=100&page={page}"))
        for repo in repos:
            if repo["fork"] or repo["private"] or not repo["language"] or repo["name"].lower() == OWNER:
                continue
            totals.update(json.loads(read(f'{API}repos/{OWNER}/{repo["name"]}/languages')))
        if len(repos) < 100:
            break
    if not totals:
        raise ValueError("No language data")
    return totals


def snake(active):
    if len(active) < 2:
        return ""
    # Follow adjacent days on the grid. Visit the nearest active day first.
    remaining = set(active)
    start = min(remaining)
    x, y = start
    points = [(x, y)]
    remaining.remove(start)
    while remaining or (x, y) != start:
        tx, ty = min(remaining, key=lambda p: (abs(p[0]-x) + abs(p[1]-y), p)) if remaining else start
        while (x, y) != (tx, ty):
            if x != tx:
                x += 1 if x < tx else -1
            else:
                y += 1 if y < ty else -1
            points.append((x, y))
            remaining.discard((x, y))
    path = "M" + " ".join(f"{40 + x*18},{130 + y*18}" for x, y in points)
    duration = round((len(points) - 1) * 0.15, 2)
    parts = [f'<defs><path id="route" d="{path}"/></defs>']
    for j, color in enumerate(["#faf3e9", "#ffc4a6", "#fb9872", "#fb6a54", "#f13922", "#b71816", "#671717"][::-1]):
        parts.append(f'<circle r="{3.8+j*.55:.2f}" fill="{color}" stroke="#190b0c" stroke-width="1">'
                     f'<animateMotion dur="{duration}s" begin="-{j*.15:.2f}s" repeatCount="indefinite" calcMode="paced">'
                     '<mpath xlink:href="#route"/></animateMotion></circle>')
    return "".join(parts)


def render(days, usage):
    total = sum(d[2] for d in days)
    series = best = 0
    for _, _, count in days:
        series = series + 1 if count else 0
        best = max(best, series)
    first = days[0][0]
    origin = first - timedelta(days=(first.weekday()+1) % 7)
    start, end = first.strftime("%d %b %Y"), days[-1][0].strftime("%d %b %Y")
    colors = ["#261c20", "#672024", "#ab2926", "#f13922", "#fb8062"]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1024" height="352" viewBox="0 0 1024 352" role="img">',
        f'<title>{total} contributions, {start} to {end}. Longest streak in this period was {best} days.</title>',
        '<rect width="1024" height="352" fill="#0b080a"/>',
        '<g font-family="Arial,Helvetica,sans-serif" fill="#e3d9d3">'
    ]

    def label(x, y, text, size=20, color="#e3d9d3", weight=400):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{escape(str(text))}</text>')

    for x, value, title in [(32, total, "contributions"), (284, sum(bool(d[2]) for d in days), "active days"),
                            (521, best, "days in longest streak")]:
        label(x, 53, value, 36, "#faf3e9", 600)
        label(x+len(str(value))*21+10, 51, title, 20)
    label(820, 37, start, 18, "#c4b3ac")
    label(820, 60, f"to {end}", 18, "#c4b3ac")
    active = []
    for day, level, count in days:
        col, row = divmod((day-origin).days, 7)
        x, y = 33+18*col, 123+18*row
        if day.day == 1 and col <= 51:
            label(x, 107, day.strftime("%b"), 18, "#c4b3ac")
        parts.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{colors[level]}"/>')
        if count:
            active.append((col, row))
    parts.append(snake(active))
    label(32, 289, "Language share by bytes in original public repositories", 19, "#c4b3ac")
    for i, (name, amount) in enumerate(usage.most_common(4)):
        x = 34 + i*243
        parts.append(f'<circle cx="{x+6}" cy="318" r="6" fill="{["#f13922","#fb8062","#e3d9d3","#b98d88"][i]}"/>')
        label(x+22, 325, f"{name}  {100*amount/sum(usage.values()):.1f}%", 21, "#faf3e9")
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


if __name__ == "__main__":
    days = calendar(read(f"https://github.com/users/{OWNER}/contributions"))
    usage = languages()
    image = render(days, usage)
    OUT.write_text(image, encoding="utf-8", newline="\n")
    print(image.splitlines()[1], usage.most_common(4))
