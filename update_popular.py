#!/usr/bin/env python3
"""Refresh the Try Discs section of popular_molds.txt from their most searched
discs.

Try Discs ranks the ten most searched molds of each type over the last 30 days
at https://trydiscs.com/best-disc-golf-discs?view=most-searched. This reads
those rankings from the page's schema.org data, finds each mold in discs.db,
and rewrites the lines between the BEGIN and END markers in popular_molds.txt.
The page isn't saved: Try Discs' terms don't let us republish it, so all that's
kept is the list of mold names, which goes through review like any other edit.

Molds we don't chart are printed rather than written, since build_json.py
fails on a line that matches no disc. Each is a disc to look into adding.

Usage: update_popular.py [db]
"""

import json
import re
import sqlite3
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

URL = "https://trydiscs.com/best-disc-golf-discs?view=most-searched"
USER_AGENT = "hyzer.cloud data fetcher (+https://hyzer.cloud)"
BEGIN = "# BEGIN most searched, written by update_popular.py"
END = "# END most searched"

# the page's lists by type; it also has an overall list, which repeats them
TYPES = ("distance drivers", "fairway drivers", "midrange discs", "putters and approach discs")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def fetch():
    cmd = ["curl", "--fail", "--silent", "--show-error", "--location", "--compressed",
           "--max-time", "60", "--user-agent", USER_AGENT, URL]  # fmt: skip
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def rankings(html):
    """Return {type: [name, ...]} from the page's schema.org ItemLists, in rank order."""
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    if not m:
        sys.exit(f"{URL}: no schema.org data; has the page changed?")
    lists = {}
    for item_list in json.loads(m.group(1)).get("mainEntity", []):
        kind = item_list["name"].removeprefix("Most searched ").lower()
        items = sorted(item_list["itemListElement"], key=lambda i: i["position"])
        lists[kind] = [i["name"] for i in items]
    if missing := [t for t in TYPES if t not in lists]:
        sys.exit(f"{URL}: no list of most searched {', '.join(missing)}; has the page changed?")
    return lists


def main():
    here = Path(__file__).parent
    db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else here / "discs.db"
    path = here / "popular_molds.txt"

    # Try Discs names discs "Brand Model", with their own name for some brands
    brands = tomllib.loads((here / "brands.toml").read_text())["brands"]
    ours = {}
    for brand, model in sqlite3.connect(db_path).execute("SELECT DISTINCT brand, model FROM discs"):
        theirs = brands.get(brand, {}).get("trydiscs", brand)
        ours[norm(f"{theirs} {model}")] = f"{brand} | {model}"

    lists = rankings(fetch())
    lines = [BEGIN, f"# Try Discs' most searched molds of each type, {date.today():%B %Y}"]
    unmatched = []
    for kind in TYPES:
        lines.append(f"# {kind}")
        for name in lists[kind]:
            if mold := ours.get(norm(name)):
                lines.append(mold)
            else:
                unmatched.append(f"  {name} ({kind})")
    lines.append(END)

    text = path.read_text()
    start, end = text.find(BEGIN), text.find(END)
    if start < 0 or end < 0:
        sys.exit(f"{path}: needs a {BEGIN!r} line and a {END!r} line to write between")
    path.write_text(text[:start] + "\n".join(lines) + text[end + len(END) :])

    print(f"wrote {len(lines) - len(TYPES) - 3} molds to {path}")
    if unmatched:
        print(f"{len(unmatched)} we don't chart:", *unmatched, sep="\n")


if __name__ == "__main__":
    main()
