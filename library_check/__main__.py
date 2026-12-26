# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The command line: read, check, write."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

from . import __version__, output, rules, sources, words


def ignored(path) -> dict:
    """What a person has looked at and found right: {"films": {"<Radarr id>": ["short"]}, "files": {"<Sonarr file id>": ["short"]}}.
    A mistake in it stops the program: passed over, it would look as if the file had been read."""
    if not path:
        return {"films": {}, "files": {}}
    try:
        with open(path, encoding="utf-8-sig") as f:
            table = json.load(f)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{path}: {error}") from None
    if not isinstance(table, dict) or not set(table) <= {"films", "files"} or not all(isinstance(part, dict) for part in table.values()):
        raise SystemExit(f'{path}: expected {{"films": {{...}}, "files": {{...}}}} and nothing else')
    known = words.Words().table["kinds"]
    for part, entries in table.items():
        for number, codes in entries.items():
            if not isinstance(codes, list) or not set(map(str, codes)) <= set(known):
                raise SystemExit(f"{path}: {part}, {number}: expected a list of " + ", ".join(known))
    return {"films": {}, "files": {}, **table}


def check(films, series, ignore):
    def right(film):
        return ignore["films"].get(str(film["id"]), ())

    film_rows = [(f, found) for f in films if (found := [x.as_dict() for x in rules.check_film(f) if x.code not in right(f)])]
    show_rows = []
    for s in series:
        files = [{**r, "findings": [x.as_dict() for x in r["findings"]]} for r in rules.check_series(s, ignore["files"])]
        if files:
            show_rows.append((s, files))
    gaps = [{**g, "title": s["title"]} for s in series for g in rules.season_gaps(s)]
    totals = {"films": len(films), "episodes": sum(len(s["files"]) for s in series)}
    return output.as_rows(film_rows, show_rows), gaps, totals


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="library_check", description="Find films and episodes that are incomplete, are another episode, or have only a dub. "
                                     "Reads Radarr and Sonarr, from RADARR_URL with RADARR_KEY or RADARR_KEY_FILE, and SONARR_* the same way. Changes nothing in them.")
    parser.add_argument("--out", required=True, metavar="DIR", help="where report.html and report.json go")
    parser.add_argument("--kometa", metavar="DIR", help="also write two collection files for Kometa here: library_check_films.yml and library_check_shows.yml")
    parser.add_argument("--lang", default="en", choices=words.available(), help="the language of the page and the collections")
    parser.add_argument("--ignore", metavar="FILE", help="JSON of what was looked at and is right; see the README")
    parser.add_argument("--save", metavar="DIR", help="keep what was read, to check it again without the servers")
    parser.add_argument("--load", metavar="DIR", help="read what --save kept instead of the servers")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    ignore = ignored(args.ignore)
    films, series = sources.load(args.load) if args.load else sources.fetch()
    if not films and not series:
        print("Nothing was read, so nothing was written. Set RADARR_URL or SONARR_URL, or use --load.", file=sys.stderr)
        return 1
    if args.save:
        sources.save(args.save, films, series)
    rows, gaps, totals = check(films, series, ignore)
    text = words.Words(args.lang)
    output.write_json(os.path.join(args.out, "report.json"), rows, gaps, totals)
    output.write_html(os.path.join(args.out, "report.html"), rows, gaps, totals, text)
    if args.kometa:
        output.write_kometa(args.kometa, rows, text)
    levels = Counter(r["level"] for r in rows)
    print(f"{totals['films']} films, {totals['episodes']} episode files: {levels['high']} to replace, {levels['medium']} to look at, "
          f"{levels['info']} good to know, {len(gaps)} seasons with gaps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
