#!/usr/bin/env python3
"""Compare discs.db against the Try Discs catalog, and report where we're
probably wrong or missing something.

Try Discs (https://trydiscs.com) keeps a hand-maintained catalog of discs,
with manufacturers' flight numbers and PDGA specs. Their terms let us cache it
but not republish it, so it is never a source for the build: this script is run
by hand, its cache is gitignored, and what it prints is a list of things to
check. Fix each from a source we can commit (a manufacturer's page, the PDGA,
molds.toml), never by copying their numbers.

It reports, by brand:

  numbers   discs whose flight numbers differ from theirs, with where ours
            came from. A difference from a manufacturer's numbers is worth
            more attention than one from Marshall Street's.
  specs     linked discs whose specs differ from theirs, and which PDGA
            approval, if any, theirs match
  unmatched our discs that match none of theirs, each with any disc of
            theirs it may be: a similar name in the same brand, or the same
            name in another. Most are names to reconcile, not discs they lack.
  duplicates our discs that match more than one of theirs, which is likely
            a duplicate in their catalog
  missing   their current molds with flight numbers that we don't chart

and then a table of brands, by how much a better source would fix.

Their brand names are matched to ours by slug, or by a brand's `trydiscs`
name in brands.toml where the two differ.

Needs TRY_DISCS_KEY in the environment (mise.local.toml sets it).

Usage: check_trydiscs.py [--fetch] [--brand NAME ...] [--all-brands] [db]

  --fetch       refetch the catalog even if the cache is under a week old
  --brand NAME  report only this brand (ours or theirs); can be repeated
  --all-brands  list missing molds from brands we don't chart too
"""

import argparse
import difflib
import json
import os
import re
import sqlite3
import sys
import time
import tomllib
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from build_db import name_slug, pdga_names, slug

HERE = Path(__file__).parent
CACHE = HERE / "cache" / "trydiscs.json"
MAX_AGE = 7 * 24 * 3600
API = "https://api.trydiscs.com/v1/discs"
PAGE = 2000  # the API's largest page

FLIGHT = ("speed", "glide", "turn", "fade")
# our discs columns -> Try Discs spec fields
SPECS = {
    "diameter_cm": "diameter_cm",
    "height_cm": "height_cm",
    "rim_depth_cm": "rim_depth_cm",
    "rim_thickness_cm": "rim_thickness_cm",
}
# the PDGA and Try Discs both round to the millimetre
SPEC_TOLERANCE = 0.05


def fetch_catalog():
    key = os.environ.get("TRY_DISCS_KEY")
    if not key:
        sys.exit("TRY_DISCS_KEY isn't set; it's in mise.local.toml, so run under mise")
    discs, offset = [], 0
    while True:
        req = urllib.request.Request(
            f"{API}?limit={PAGE}&offset={offset}",
            headers={"X-API-Key": key, "User-Agent": "hyzer.cloud cross-check (+https://hyzer.cloud)"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            page = json.load(resp)
        discs += page["data"]
        offset += page["meta"]["count"]
        if not page["meta"]["count"] or offset >= page["meta"]["total"]:
            break
    if len(discs) != page["meta"]["total"]:
        sys.exit(f"trydiscs: got {len(discs)} discs of {page['meta']['total']}")
    catalog = {"dataset_version": page["meta"]["dataset_version"], "data": discs}
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(catalog))
    return catalog


def load_catalog(refetch):
    if not refetch and CACHE.exists() and time.time() - CACHE.stat().st_mtime < MAX_AGE:
        return json.loads(CACHE.read_text())
    return fetch_catalog()


def fmt_numbers(r):
    return " / ".join(f"{r[k]:g}" for k in FLIGHT)


def fmt_specs(r, keys):
    return " / ".join("-" if r.get(k) is None else f"{r[k]:g}" for k in keys)


def specs_match(a, b, keys_a, keys_b):
    return all(
        a.get(ka) is None or b.get(kb) is None or abs(a[ka] - b[kb]) <= SPEC_TOLERANCE for ka, kb in zip(keys_a, keys_b)
    )


def core_slug(name):
    """A name without its parentheses: "Osprey (AquaFlight)" is the Osprey."""
    return name_slug(re.sub(r"\(.*?\)", "", name))


def counterparts(d, theirs_by_brand, theirs_by_name):
    """Their discs that a disc of ours matching none of theirs may be: one in
    the same brand whose name contains ours or is contained by it ("Money"
    and "Money Putter") or is spelled nearly the same ("Warrant" and
    "Warant"), or one named the same in another brand (they have Arsenal's
    Air Strike under Gateway), or one whose names, counting the aliases in
    parentheses, share one with ours or with its PDGA approval's (their
    "Lynx (IT)" is our IT, and our Zodiac's approval is "Zodiac (renamed
    from ES2)")."""
    ours = core_slug(d["model"])
    same = {core_slug(t["name"]): t["name"] for t in theirs_by_brand[d["brand"]]}
    near = [n for n in same if len(ours) > 2 and len(n) > 2 and (ours in n or n in ours)]
    near += [n for n in difflib.get_close_matches(ours, list(same), n=2, cutoff=0.75) if n not in near]
    hints = [repr(same[n]) for n in near]
    hints += [f"{t['name']!r} under {t['brand']}" for t in theirs_by_name.get(ours, []) if t["our_brand"] != d["brand"]]
    names = pdga_names(d["model"]) | (pdga_names(d["pdga_model"]) if d["pdga_model"] else set())
    for t in theirs_by_brand[d["brand"]]:
        hint = repr(t["name"])
        if hint not in hints and pdga_names(t["name"]) & names:
            hints.append(hint)
    return hints


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--brand", action="append", default=[])
    ap.add_argument("--all-brands", action="store_true")
    ap.add_argument("db", nargs="?", default=HERE / "discs.db")
    args = ap.parse_args()

    catalog = load_catalog(args.fetch)
    theirs = catalog["data"]
    print(f"Try Discs dataset {catalog['dataset_version']}: {len(theirs)} discs")
    print("Disc data by Try Discs (https://trydiscs.com). Not for committing or republishing.\n")

    db = sqlite3.connect(args.db)
    db.row_factory = sqlite3.Row
    ours = [dict(r) for r in db.execute("select * from discs order by brand, model")]
    pdga_by_brand = defaultdict(list)
    for r in db.execute("select b.brand, p.* from brand_pdga b join pdga_discs p on p.manufacturer = b.manufacturer"):
        pdga_by_brand[r["brand"]].append(dict(r))

    # their brand name -> ours
    config = tomllib.loads((HERE / "brands.toml").read_text())["brands"]
    our_brands = {d["brand"] for d in ours}
    alias = {slug(b.get("trydiscs", name)): name for name, b in config.items()}
    their_brands = {d["brand"] for d in theirs}
    stale = sorted(
        b.get("trydiscs") for b in config.values() if b.get("trydiscs") and b["trydiscs"] not in their_brands
    )
    if stale:
        print(f"brands.toml: Try Discs has no brand named {', '.join(map(repr, stale))}\n")
    for d in theirs:
        d["our_brand"] = alias.get(slug(d["brand"]))

    by_key = defaultdict(list)
    for d in theirs:
        if d["our_brand"]:
            by_key[(d["our_brand"], name_slug(d["name"]))].append(d)

    theirs_by_brand = defaultdict(list)
    theirs_by_name = defaultdict(list)
    for t in theirs:
        theirs_by_brand[t["our_brand"]].append(t)
        theirs_by_name[core_slug(t["name"])].append(t)

    wanted = {slug(b) for b in args.brand}

    def shown(brand, their_brand=None):
        return not wanted or slug(brand or "") in wanted or slug(their_brand or "") in wanted

    report = defaultdict(lambda: defaultdict(list))
    counts = defaultdict(Counter)
    matched_keys = set()

    for d in ours:
        brand = d["brand"]
        counts[brand]["charted"] += 1
        found = by_key.get((brand, name_slug(d["model"])), [])
        if not found:
            counts[brand]["unmatched"] += 1
            hints = counterparts(d, theirs_by_brand, theirs_by_name)
            report[brand]["unmatched"].append(d["model"] + (f": theirs may be {'; '.join(hints)}" if hints else ""))
            continue
        matched_keys.add((brand, name_slug(d["model"])))
        # prefer the one named exactly as ours, then the first
        t = next((t for t in found if t["name"] == d["model"]), found[0])
        if len(found) > 1:
            counts[brand]["duplicates"] += 1
            report[brand]["duplicates"].append(
                f"{d['model']}: {', '.join(repr(t['name']) for t in found)}; compared with {t['name']!r}"
            )

        if t["speed"] is not None and any(float(d[k]) != float(t[k]) for k in FLIGHT):
            counts[brand]["numbers"] += 1
            report[brand]["numbers"].append(
                f"{d['model']}: {fmt_numbers(d)} ({d['numbers_source']}) vs {fmt_numbers(t)}"
            )

        ts = t.get("specs") or {}
        if d["pdga_model"] and ts and not specs_match(d, ts, SPECS, SPECS.values()):
            counts[brand]["specs"] += 1
            others = [
                r for r in pdga_by_brand[brand]
                if r["model"] != d["pdga_model"] and specs_match(r, ts, SPECS, SPECS.values())
            ]  # fmt: skip
            if others:
                verdict = "theirs match " + ", ".join(
                    f"{r['model']} ({r['certification_number']}, {r['approved_date']})" for r in others
                )
            else:
                verdict = "theirs match no approval"
            report[brand]["specs"].append(
                f"{d['model']}: ours {fmt_specs(d, SPECS)} from {d['pdga_model']} ({d['certification_number']});"
                f" theirs {fmt_specs(ts, SPECS.values())}; {verdict}"
            )

    # names of ours, by brand, to flag their missing molds that are probably a
    # variant of one we have ("Classic Aviar" and our "Aviar Classic")
    our_names = defaultdict(set)
    for d in ours:
        our_names[d["brand"]].add(name_slug(d["model"]))

    missing_elsewhere = Counter()
    for t in theirs:
        if t["discontinued"] or t["speed"] is None:
            continue
        brand = t["our_brand"]
        if brand and (brand, name_slug(t["name"])) in matched_keys:
            continue
        if brand not in our_brands:
            missing_elsewhere[t["brand"]] += 1
            if args.all_brands:
                report[t["brand"]]["missing"].append(f"{t['name']}: {fmt_numbers(t)}, {t['type']}")
            continue
        counts[brand]["missing"] += 1
        n = name_slug(t["name"])
        like = sorted(m for m in our_names[brand] if len(m) > 2 and (m in n or n in m))
        note = f" (like our {', '.join(like)}?)" if like else ""
        report[brand]["missing"].append(f"{t['name']}: {fmt_numbers(t)}, {t['type']}{note}")

    sections = [
        ("numbers", "flight numbers differ (ours (source) vs theirs)"),
        ("specs", "specs differ, as diameter / height / rim depth / rim thickness in cm"),
        ("unmatched", "ours, matching none of theirs"),
        ("duplicates", "ours, matching more than one of theirs"),
        ("missing", "their current molds that we don't chart"),
    ]
    for brand in sorted(report, key=str.lower):
        if not shown(brand):
            continue
        print(f"## {brand}")
        for key, title in sections:
            if lines := report[brand][key]:
                print(f"  {title}: {len(lines)}")
                for line in lines:
                    print(f"    {line}")
        print()

    rows = [(b, c) for b, c in counts.items() if shown(b) and (c["numbers"] or c["specs"] or c["missing"])]
    rows.sort(key=lambda r: (-(r[1]["numbers"] + r[1]["missing"]), r[0].lower()))
    print(f"{'brand':28}{'charted':>8}{'numbers':>9}{'specs':>7}{'missing':>9}{'unmatched':>11}")
    for b, c in rows:
        print(f"{b:28}{c['charted']:>8}{c['numbers']:>9}{c['specs']:>7}{c['missing']:>9}{c['unmatched']:>11}")
    total = Counter()
    for c in counts.values():
        total.update(c)
    print(
        f"{'all brands':28}{total['charted']:>8}{total['numbers']:>9}{total['specs']:>7}{total['missing']:>9}{total['unmatched']:>11}"
    )
    print(
        f"\n{len(missing_elsewhere)} brands we don't chart have {sum(missing_elsewhere.values())} current molds"
        " with numbers" + ("" if args.all_brands else "; --all-brands lists them")
    )
    if unmapped := sorted(b for b in our_brands if b not in set(filter(None, (t["our_brand"] for t in theirs)))):
        print(f"our brands Try Discs doesn't have, or names differently: {', '.join(unmapped)}")


if __name__ == "__main__":
    main()
