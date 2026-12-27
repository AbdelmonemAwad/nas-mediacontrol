# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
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
import re
import sys
from collections import Counter

from . import __version__, output, rules, sources, words


GROUPS = ("films", "film_files", "files", "gaps")


def ignored(path) -> dict:
    """What a person has looked at and found right, in up to four groups:

        films       {"<Radarr's number of the film>": ["short"]}, whatever file it has
        film_files  {"<Radarr's number of the file>": ["short"]}, so that another file is judged again
        files       {"<Sonarr's number of the file>": ["short"]}
        gaps        {"<Sonarr's number of the series>:<season>": [4, 5]}, the episodes known to be missing

    A mistake in it stops the program: passed over, it would look as if the file had been read. A program that
    writes the file itself can add "unknown_codes": "skip", so that a finding dropped in a later version does not."""
    if not path:
        return {group: {} for group in GROUPS}
    try:
        with open(path, encoding="utf-8-sig") as f:
            table = json.load(f)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{path}: {error}") from None
    skip = isinstance(table, dict) and table.pop("unknown_codes", None) == "skip"
    if not isinstance(table, dict) or not set(table) <= set(GROUPS) or not all(isinstance(part, dict) for part in table.values()):
        raise SystemExit(f"{path}: expected an object with {', '.join(GROUPS)} and nothing else")
    known = words.Words().table["kinds"]
    for part, entries in table.items():
        for number, codes in entries.items():
            if part == "gaps":
                if not isinstance(codes, list) or not all(re.fullmatch(r"\d+( \d+)*", str(c)) for c in codes):
                    raise SystemExit(f"{path}: gaps, {number}: expected a list of episode numbers")
            elif not isinstance(codes, list) or not (skip or set(map(str, codes)) <= set(known)):
                raise SystemExit(f"{path}: {part}, {number}: expected a list of " + ", ".join(known))
    return {**{group: {} for group in GROUPS}, **table}


def check(films, series, ignore):
    def right(film):
        return [*ignore["films"].get(str(film["id"]), ()), *ignore["film_files"].get(str(film.get("file_id")), ())]

    def open_gaps(s):
        for gap in rules.season_gaps(s):
            known = {int(n) for entry in ignore["gaps"].get(f"{s['id']}:{gap['season']}", ()) for n in str(entry).split()}
            missing = [n for n in gap["missing"] if n not in known]
            if missing:
                yield {**gap, "missing": missing, "title": s["title"], "id": s["id"], "slug": s.get("slug")}

    film_rows = [(f, found) for f in films if (found := [x.as_dict() for x in rules.check_film(f) if x.code not in right(f)])]
    show_rows = []
    for s in series:
        files = [{**r, "findings": [x.as_dict() for x in r["findings"]]} for r in rules.check_series(s, ignore["files"])]
        if files:
            show_rows.append((s, files))
    gaps = [gap for s in series for gap in open_gaps(s)]
    totals = {"films": len(films), "episodes": sum(len(s["files"]) for s in series)}
    return output.as_rows(film_rows, show_rows), gaps, totals


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="library_check", description="Find films and episodes that are incomplete, are another episode, or have only a dub. "
                                     "Reads Radarr and Sonarr, from RADARR_URL with RADARR_KEY or RADARR_KEY_FILE, and SONARR_* the same way. Changes nothing in them.")
    parser.add_argument("--out", required=True, metavar="DIR", help="where report.html and report.json go")
    parser.add_argument("--kometa", metavar="DIR", help="also write two collection files for Kometa here: library_check_films.yml and library_check_shows.yml")
    parser.add_argument("--result", metavar="FILE", help="also write the findings here in every language, for a program that shows them")
    parser.add_argument("--lang", default="en", choices=words.available(), help="the language of the page and the collections")
    parser.add_argument("--kometa-lang", choices=words.available(), help="the language of the collections when it differs; their name is in it, and another name is another collection in Plex")
    parser.add_argument("--ignore", metavar="FILE", help="JSON of what was looked at and is right; see docs/library-check.md")
    parser.add_argument("--save", metavar="DIR", help="keep what was read, to check it again without the servers")
    parser.add_argument("--load", metavar="DIR", help="read what --save kept instead of the servers")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    ignore = ignored(args.ignore)
    films, series = sources.load(args.load) if args.load else sources.fetch(say=lambda line: print(line, file=sys.stderr, flush=True))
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
        output.write_kometa(args.kometa, rows, words.Words(args.kometa_lang or args.lang))
    if args.result:
        output.write_result(args.result, rows, gaps, totals, [words.Words(language) for language in words.available()])
    levels = Counter(r["level"] for r in rows)
    print(f"{totals['films']} films, {totals['episodes']} episode files: {levels['high']} to replace, {levels['medium']} to look at, "
          f"{levels['info']} good to know, {len(gaps)} seasons with gaps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
