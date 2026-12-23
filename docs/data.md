# Where the disc data comes from

The chart is built from web pages, taking each kind of data from the best
source there is for it:

- **which discs to chart** from retailers: they list what's actually for
  sale. We started from one retailer's flight guide; more are to come.
- **flight numbers** from the manufacturer, where it publishes a clean,
  current list. Not all do (Discraft doesn't), so elsewhere they come from
  retailers, which copy them from manufacturers and sometimes get them wrong.
- **specs** from the PDGA.

Three scripts turn those pages into the JSON the site loads:

    fetch.py        the web    -> sources/            downloads, the only step that uses the network
    build_db.py     sources/   -> discs.db            parses and merges
    build_json.py   discs.db   -> static/data/*.json  what the site serves

`mise run update` runs all three; `mise run build` rebuilds from the pages
already in `sources/`. Commit what changes, pages included: `git diff
sources/` is the record of what changed upstream, and a rebuild from a
checkout gives the same database every time.

## Sources

| name     | page                                               | provides |
|----------|----------------------------------------------------|----------|
| marshall | https://www.marshallstreetdiscgolf.com/flightguide | the list of discs, and numbers no better source has yet |
| innova   | https://www.innovadiscs.com/disc-golf-discs/disc-comparison/ | Innova's flight numbers |
| rpm      | https://www.rpmdiscs.com/disc-golf-discs/          | RPM's flight numbers |
| pdga     | https://www.pdga.com/technical-standards/equipment-certification/discs/export | every PDGA approved disc, and its specs |

`sources/fetched.json` records the URL, time and sha256 of each page's last
fetch. `build_db.py` copies it into the `sources` table of `discs.db`.

**Marshall Street** is where we started, not an authority. It was a
convenient way to get a few hundred mold names and numbers at once. Today
every disc in `discs.db` is still one of theirs, with their id, stability
grade (A–Q) and category, but that's a limit of the build as it stands, not
a rule. Its numbers stand only where no manufacturer publishes better ones,
and once we read a second retailer, the discs where the two disagree are the
ones to check by hand: retailers that agree may only have copied each other.

**Manufacturers** override the four flight numbers of the discs they list,
and nothing else. A retailer copies its numbers from manufacturers, and can
copy them wrong or miss a revision: in October 2026 Marshall Street had RPM's
Piwakawaka as 4 / 5 / 0 / 0, where RPM says 6 / 6 / -3 / 0. Marshall
Street's stability grade is their own judgement of a disc, not derived from
its numbers, so it stays theirs. The chart positions discs by turn + fade,
so corrected numbers move a disc on it.

**The PDGA** publishes every disc it has approved, from every manufacturer,
as one CSV, loaded as published into the `pdga_discs` table. It has specs,
a certification number and an approval date, but no flight numbers. Each
disc is linked to its approval (see below) and takes its specs from it.
Things to know about it:

- Manufacturer names are often legal or distributor names: "Innova
  Champion Discs", "RPM Discs/Disc Golf Aotearoa".
- Model names carry aliases and codes in parentheses: "Kahu (DGD2)",
  "Piwakawaka (MR1, originally Arcturus)".
- A retooled mold is approved again, as a row of its own, marked in
  several ways: "Kiwi (DGD1, retooled)", "Alien (new)", "Assassin
  (retool 2)", "Voodoo (revised)", "DD2 (2025)", "New M1", "(New) F3".
- Manufacturer and model together are unique; the certification number
  isn't quite (23-46 is both Compound's Barb and Discmania's MD5).
- "Last Year Production" is empty for every disc.

## Brands

`brands.toml` lists every brand we chart. A brand is what a disc is
marketed as: DGA's discs are DGA's, though some are approved under
Discraft. For each brand it gives:

- the PDGA manufacturer names its discs are approved under, often legal or
  distributor names ("Innova Champion Discs", "Innova Factory Store")
- its colors on the chart, if Marshall Street doesn't have them
- its website, once we read a source from it
- **lineage**: what we know of who makes its discs, or who it's related
  to, each fact with where it came from. Facts from memory are marked
  unverified. Nothing shows lineage yet; it's kept for later.

Its `[reassign]` section moves discs Marshall Street files under the wrong
brand. They put 21 discs from brands they don't carry under "Other", and
file Arsenal, Reptilian and Black Zombie discs under Gateway. Each was
matched to its PDGA approval by name, specs and approval date.
It also renames discs, such as the second of the two DD2s Marshall
Street lists. Where two discs share a name, `brands.toml` and `molds.toml`
can pick one out by Marshall Street's id: `"Discmania | DD2 #292"`.

The build fails on a brand `brands.toml` doesn't list, on a reassignment
that matches no disc, and on a PDGA manufacturer name the PDGA's list
doesn't have, which is how a renamed manufacturer shows up. So a new brand
is always a decision someone made, recorded in `brands.toml`.

## Linking discs to the PDGA

Each disc is linked to one approval of its brand's PDGA manufacturers
(`discs.pdga_manufacturer` and `discs.pdga_model`), and takes its specs and
approval date from it. Discs not linked keep Marshall Street's. Several
discs can share an approval: the Aviar Classic, KC Pro Aviar and Yeti Pro
Aviar are all the Aviar. The build tries, in order:

1. Marshall Street's name for the disc's approval, which they copied from
   the PDGA.
2. The disc's name against each approval's names, including the aliases
   in its parentheses: "Rook (renamed from P Model US)" is the P Model US.
3. Identical specs and approval date. Marshall Street copies specs from
   the PDGA, so this finds discs sold under another name: RPM's Kahu XG is
   the Kahu.

When more than one approval matches, it prefers one named exactly as the
disc is, then the one Marshall Street's approval date points at, then,
when they're all one mold approved again after retooling (DD2, DD2 (new),
DD2 (2025)), the latest.

Marshall Street usually names a mold's first approval, so the build then
follows each disc to its mold's newest retool: the Alien to Alien (new),
the M1 to New M1. A retool is an approval named as the disc's is, before
any parentheses, with a retool marker (see above); "Chief OS" and "D2 V2
(retooled D2)" are molds of their own. A disc isn't followed when another
disc is linked to a newer approval of its mold: Marshall Street then sells
both, as the Andro C and Andro C (Retooled), and this one is the old mold.
Nor when two retools share the newest date, or when `molds.toml` links it.
The build lists every disc it follows. In December 2026 it moved 30 discs
to a retool approved since the one they were linked to.

`molds.toml` covers the rest: links the build can't find, like Yikun's
discs, approved under English names that Marshall Street doesn't use, or
discs approved under another company; and, in its `[approval]` table,
discs checked by hand and found not to be approved, so that the build's
report of unlinked discs shows only new ones.

Each disc's `discs.approval` says which it is:

| status         | meaning                                              | set by       |
|----------------|------------------------------------------------------|--------------|
| `approved`     | linked to a PDGA approval                            | the build    |
| `prototype`    | on sale ahead of an approval that's expected         | `molds.toml` |
| `refused`      | submitted and turned down                            | `molds.toml` |
| `not approved` | not approved, and not expected to be: never submitted, or can't be | `molds.toml` |
| null           | not linked, and not checked                          |              |

Each `[approval]` entry has a note of what we know and where it comes
from. The PDGA approves prototypes for play, so a disc approved as
"(Prototype)" is approved. The build still tries to link the discs in
`[approval]`, and fails if one links: that's how a prototype's approval
gets noticed, and how a disc listed by mistake is caught.

In October 2026 linking corrected Marshall Street's specs for three discs
they'd taken from another company's disc of the same name (Yikun's Crossbow
and Hammer, and Stokely's CHING Juju), and filled in specs for 52 discs
they had none for.

## Checking a build

`build_db.py` prints, for each manufacturer, the discs whose numbers it
changed, and where the two listings don't line up:

    rpm: 13 discs listed, 12 matched, 3 with different numbers
      Piwakawaka: 4 / 5 / 0 / 0 -> 6 / 6 / -3 / 0
      Tui: 3 / 4 / -1 / 0 -> 3 / 4 / -1 / 0.5
      Ruru: 3 / 3 / 0 / 1 -> 2 / 3 / 0 / 1
      not in Marshall Street's guide: Kahu 2026
      only in Marshall Street's guide: Kahu OS, Kahu XG

A manufacturer's disc that isn't in Marshall Street's guide isn't added yet:
the build has no way to give it an id, image, category or stability grade.
That's the next limit to lift. Here "Kahu 2026" is a
new run of the Kahu. A disc only in Marshall Street's guide keeps their
numbers; RPM no longer lists the Kahu OS and Kahu XG.

Everything each source said is kept in `source_numbers`, which also holds the
numbers that lost. For example, every disc where Marshall Street disagrees
with a manufacturer:

```sql
select m.brand, m.model,
       m.speed, m.glide, m.turn, m.fade,  -- Marshall Street's
       s.source, s.speed, s.glide, s.turn, s.fade
from source_numbers m join source_numbers s using (disc_id)
where m.source = 'marshall' and s.source != 'marshall'
  and (m.speed, m.glide, m.turn, m.fade) is not (s.speed, s.glide, s.turn, s.fade);
```

`discs.numbers_source` names the source of each disc's numbers.

## Adding a manufacturer

1. Add the page to `SOURCES` in `fetch.py` and run `python fetch.py <name>`.
2. Write a parser in `build_db.py` that returns one row per stock mold
   (brand, model, speed, glide, turn, fade, url), and add it to
   `MANUFACTURERS`.
   Leave out special editions that give a mold's numbers a name of its own,
   like RPM's signature discs and Atua series, so they aren't reported as
   unmatched. Have the parser fail if it can't read a disc's numbers, so a
   change to the page fails the build instead of quietly dropping discs.
3. Add its brand to `brands.toml` if it's new, and set its `website`.
4. Run `mise run build` and read the report. Discs match on brand and model
   name, ignoring case, accents and punctuation (RPM's Tākapu is Marshall
   Street's Takapu), though not `+`: Innova's Roc+ isn't its Roc. A name
   that fails to match shows up in the report as on one side only. Where
   the two name one disc differently, have the parser rename it to
   Marshall Street's name, as `INNOVA_NAMES` does for Innova's Aviars, and
   fail if a rename stops matching. The build fails if two of a
   manufacturer's discs match one of Marshall Street's.

## Cross-checking against Try Discs

[Try Discs](https://trydiscs.com) keeps a hand-maintained catalog of about
2,200 discs, with manufacturers' flight numbers and PDGA specs, and has given
us an API key. Their terms let us cache their data but not republish it, so
it is never a source: nothing of theirs is committed, and the build doesn't
read it.

`mise run check-trydiscs` (`check_trydiscs.py`) compares `discs.db` against
their catalog and prints, by brand, the discs whose flight numbers or specs
differ from theirs, our discs they don't list, and their current molds we
don't chart, then a table of brands by how much a better source would fix.
It caches the catalog in `cache/`, gitignored, for a week; `--fetch`
refetches. It needs `TRY_DISCS_KEY`, from `mise.local.toml`.

What it prints is a list of things to check. Fix each from a source we can
commit (a manufacturer's page, the PDGA, `molds.toml`), never by copying
their numbers.

## Popular molds and brands

The default view labels only the molds in `popular_molds.txt` and draws the
rest as ghosts; the brand filter lists the brands in `popular_brands.txt`
first and folds the rest away. `build_json.py` reads both, and fails on a
line that matches no disc.

Most of `popular_molds.txt` is edited by hand. The section between its
`BEGIN most searched` and `END most searched` lines is written by
`mise run popular` (`update_popular.py`), from the ten most searched molds of
each type on [Try Discs](https://trydiscs.com/best-disc-golf-discs?view=most-searched)
over the last 30 days. Only the mold names are kept, not the page. It prints
the molds we don't chart, which are discs to look into adding.
