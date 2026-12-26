# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The checks, on made-up films and seasons."""
import unittest

from library_check import rules


def codes(found):
    return [(f.code, f.level) for f in found]


def film(**kw):
    return {"id": 1, "title": "X", "year": 2020, "runtime": 120, "length": "2:00:00", "original_language": "English", "audio": "eng", **kw}


def show(lengths, titles=None, **last):
    """A season of 55-minute episodes that aired weekly; `last` changes the last file."""
    episodes = [{"id": 100 + i, "season": 2, "episode": i + 1, "title": (titles or {}).get(i + 1, f"Name number {chr(97 + i) * 3}"), "aired": f"2026-09-{1 + i:02d}T04:00:00Z",
                 "runtime": 55, "file_id": 200 + i} for i in range(len(lengths))]
    files = [{"id": 200 + i, "path": f"/tv/X/X.S02E{i + 1:02d}.mkv", "added": "2026-10-20T00:00:00Z", "length": n, "audio": "eng"} for i, n in enumerate(lengths)]
    files[-1].update(last)
    return {"id": 9, "title": "X", "original_language": "English", "episodes": episodes, "files": files}


class Films(unittest.TestCase):
    def test_good_film_is_silent(self):
        self.assertEqual(rules.check_film(film()), [])

    def test_pal_speed_and_other_cuts_are_silent(self):
        self.assertEqual(rules.check_film(film(length="1:55:12")), [])
        self.assertEqual(rules.check_film(film(length="1:46:00")), [])
        self.assertEqual(rules.check_film(film(length="2:40:00")), [])

    def test_one_disc_of_two(self):
        self.assertEqual(codes(rules.check_film(film(length="1:01:00"))), [("short", "high")])

    def test_short_programme_is_not_judged(self):
        self.assertEqual(rules.check_film(film(runtime=22, length="11:00")), [])

    def test_no_length(self):
        self.assertEqual(codes(rules.check_film(film(length=None))), [("unreadable", "medium")])
        self.assertEqual(codes(rules.check_film(film(length="0:00"))), [("unreadable", "medium")])

    def test_dubs(self):
        self.assertEqual(codes(rules.check_film(film(audio="rus/ukr"))), [("dub_only", "high")])
        self.assertEqual(codes(rules.check_film(film(audio="rus/eng"))), [("dub_first", "info")])
        self.assertEqual(rules.check_film(film(audio="rus/und")), [])
        self.assertEqual(rules.check_film(film(audio="")), [])
        self.assertEqual(rules.check_film(film(original_language="French", audio="fra")), [])
        self.assertEqual(rules.check_film(film(original_language="Klingon", audio="eng")), [])

    def test_language_tags_in_other_forms(self):
        for tag in ("en", "en-GB", "eng-GB", "English", "English (UK)", "ENG"):
            self.assertEqual(rules.check_film(film(audio=tag)), [], tag)
        self.assertEqual(codes(rules.check_film(film(audio="it/ru-RU"))), [("dub_only", "high")])
        self.assertEqual(rules.check_film(film(audio="rus/xyz")), [])

    def test_a_track_without_a_name_may_be_the_original(self):
        self.assertEqual(rules.check_film(film(audio="rus", tracks=2)), [])
        self.assertEqual(codes(rules.check_film(film(audio="rus/rus", tracks=2))), [("dub_only", "high")])

    def test_before_release_ignores_reissues(self):
        early = dict(added="2026-01-01T00:00:00Z", release="2026-03-01T00:00:00Z")
        self.assertEqual(codes(rules.check_film(film(year=2026, **early))), [("before_release", "medium")])
        self.assertEqual(rules.check_film(film(year=2007, **early)), [])


class Series(unittest.TestCase):
    def test_good_season_is_silent(self):
        self.assertEqual(rules.check_series(show(["55:00", "54:10", "58:00", "51:00", "56:00"])), [])

    def test_early_and_short_is_certain(self):
        row, = rules.check_series(show(["55:00", "57:00", "58:00", "61:00", "43:00"], added="2026-09-01T00:00:00Z"))
        self.assertEqual(sorted(codes(row["findings"])), [("before_release", "high"), ("short", "medium")])

    def test_early_alone_is_only_a_hint(self):
        row, = rules.check_series(show(["55:00", "57:00", "58:00", "61:00", "54:00"], added="2026-09-01T00:00:00Z"))
        self.assertEqual(codes(row["findings"]), [("before_release", "medium")])

    def test_listing_with_wrong_length_is_silent(self):
        self.assertEqual(rules.check_series(show(["22:00", "23:00", "22:30", "21:50", "22:10"])), [])

    def test_a_whole_season_longer_than_listed_may_be_another_series(self):
        rows = rules.check_series(show(["1:09:00", "1:10:00", "1:08:30", "1:09:20", "1:11:00"]))
        self.assertEqual([codes(r["findings"]) for r in rows], [[("other_series", "medium")]] * 5)
        self.assertEqual(rules.check_series(show(["1:09:00", "1:10:00", "1:08:30", "1:09:20", "56:00"])), [])
        self.assertEqual(rules.check_series(show(["1:09:00"] * 4)), [])

    def test_a_small_season_is_held_against_the_whole_series(self):
        season = show(["42:00", "42:00", "42:00"])
        self.assertEqual({c for r in rules.check_series(season) for c in codes(r["findings"])}, {("short", "medium")})
        for number, length in enumerate(("43:00", "41:00", "42:00"), 90):
            season["files"].append({**season["files"][0], "id": number, "length": length, "path": f"/tv/X/{number}.mkv"})
            season["episodes"].append({**season["episodes"][0], "id": number, "season": 1, "episode": number, "file_id": number})
        self.assertEqual(rules.check_series(season), [])

    def test_never_certain_with_one_measure(self):
        self.assertEqual({c for r in rules.check_series(show(["22:00"] * 3)) for c in codes(r["findings"])}, {("short", "medium")})

    def test_dubbed_and_early_is_certain(self):
        season = show(["55:00", "57:00", "58:00", "61:00", "54:00"], added="2026-09-01T00:00:00Z")
        season["files"][-1]["audio"] = "rus"
        row, = rules.check_series(season)
        self.assertEqual(sorted(codes(row["findings"])), [("before_release", "high"), ("dub_only", "high")])

    def test_numbered_titles_and_the_series_own_name_prove_nothing(self):
        numbered = {1: "Capitulo 1", 2: "La Boda"}
        self.assertEqual(rules.check_series(show(["55:00", "55:00"], numbered, path="/tv/X/X S02E02 Capitulo 10.mkv")), [])
        named = show(["55:00", "55:00"], {1: "The Quiet Harbour", 2: "Glory"}, path="/tv/X/The.Quiet.Harbour.S02E02.mkv")
        named["title"] = "The Quiet Harbour (2021)"
        self.assertEqual(rules.check_series(named), [])

    def test_other_episode_in_the_name(self):
        titles = {1: "The Lamp's Long Shadow", 2: "A Quiet Harbour"}
        row, = rules.check_series(show(["55:00", "55:00"], titles, path="/tv/X/X S02E02 The Lamps Long Shadow 1080p.mkv"))
        self.assertEqual(codes(row["findings"]), [("other_episode", "high")])
        self.assertEqual(row["findings"][0].detail["episode"], 1)

    def test_two_files_with_each_others_title_are_only_swapped(self):
        season = show(["55:00", "55:00", "55:00"], {1: "The Lamp's Long Shadow", 2: "A Quiet Harbour", 3: "Rain at Noon"})
        season["files"][0]["path"], season["files"][1]["path"] = "/tv/X/X S02E01 A Quiet Harbour.mkv", "/tv/X/X S02E02 The Lamps Long Shadow.mkv"
        self.assertEqual([codes(r["findings"]) for r in rules.check_series(season)], [[("swapped", "medium")]] * 2)
        season["files"][0]["path"] = "/tv/X/X S02E01.mkv"
        row, = rules.check_series(season)
        self.assertEqual(codes(row["findings"]), [("other_episode", "high")])

    def test_own_title_wins(self):
        titles = {1: "The Long Way", 2: "The Long Way Home"}
        self.assertEqual(rules.check_series(show(["55:00", "55:00"], titles, path="/tv/X/X S02E02 The Long Way Home.mkv")), [])

    def test_gaps(self):
        season = show(["55:00"] * 6)
        season["episodes"][5]["file_id"] = 0
        self.assertEqual(rules.season_gaps(season), [{"season": 2, "missing": [6], "of": 6}])
        for e in season["episodes"][1:]:
            e["file_id"] = 0
        self.assertEqual(rules.season_gaps(season), [])
        double = show(["55:00", "56:00", "54:00", "55:00", "1:50:00", "55:00"])
        double["episodes"][5]["file_id"] = 0
        self.assertEqual(rules.season_gaps(double), [])
        small = show(["55:00"] * 3)
        small["episodes"][1]["file_id"] = small["episodes"][2]["file_id"] = 0
        self.assertEqual(rules.season_gaps(small), [])


if __name__ == "__main__":
    unittest.main()
