# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The program from end to end: the answers of a stand-in Radarr and Sonarr in, the page and the collections out."""
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from library_check import __main__ as program
from library_check import output, rules, sources, words
from tests import standin
from tests.standin import KEY, MOVIE, StandIn


class Program(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, url = standin.start()
        cls.pause, sources.PAUSE = sources.PAUSE, 0
        cls.env = {"RADARR_URL": url, "RADARR_KEY": KEY, "SONARR_URL": url, "SONARR_KEY": KEY}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        sources.PAUSE = cls.pause

    def run_on(self, folder, films, series, *more):
        sources.save(os.path.join(folder, "copy"), films, series)
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = program.main(["--load", os.path.join(folder, "copy"), "--out", folder, "--kometa", folder, *more])
        return code, said.getvalue()

    def read(self, folder, name):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return f.read()

    def test_from_the_servers_to_the_page(self):
        films, series = sources.fetch(self.env)
        self.assertEqual([f["title"] for f in films], ["Two <Discs>"])
        self.assertEqual({m for m, _ in StandIn.seen}, {"GET"})
        with tempfile.TemporaryDirectory() as folder:
            code, said = self.run_on(folder, films, series)
            self.assertEqual(code, 0, said)
            report = json.loads(self.read(folder, "report.json"))
            self.assertEqual({(r["title"], r["where"], f["code"]) for r in report["rows"] for f in r["findings"]},
                             {("Two <Discs>", "", "short"), ("Two <Discs>", "", "dub_only"), ("A Show", "S01E02", "other_episode")})
            self.assertEqual(report["gaps"], [{"season": 1, "missing": [4], "of": 4, "title": "A Show", "id": 3, "slug": "a-show"}])
            page = self.read(folder, "report.html")
            self.assertIn("Two &lt;Discs&gt;", page)
            self.assertNotIn("{{", page)
            self.assertIn("- 11\n", self.read(folder, "library_check_films.yml"))
            self.assertIn("- 22\n", self.read(folder, "library_check_shows.yml"))
            self.assertNotIn(KEY, "".join(self.read(folder, n) for n in os.listdir(folder) if n != "copy"))

    def test_the_earlier_of_two_releases_counts(self):
        film = sources._film({**MOVIE, "inCinemas": None, "digitalRelease": "2026-04-14T00:00:00Z", "physicalRelease": "2026-03-03T00:00:00Z"})
        self.assertEqual(film["release"], "2026-03-03T00:00:00Z")

    def test_what_was_looked_at_stays_silent(self):
        films, _ = sources.fetch(self.env)
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "ignore.json"), "w", encoding="utf-8") as f:
                json.dump({"films": {"7": ["short", "dub_only"]}}, f)
            self.run_on(folder, films, [], "--ignore", os.path.join(folder, "ignore.json"))
            self.assertEqual(json.loads(self.read(folder, "report.json"))["rows"], [])
            empty = self.read(folder, "library_check_films.yml")
            self.assertIn('  "Needs a look":\n    schedule: never\n    delete_not_scheduled: true\n', empty)
            self.assertNotIn("tmdb_movie", empty)

    def test_what_was_looked_at_makes_nothing_else_certain(self):
        late = {"id": 9, "season": 1, "episode": 1, "title": "One", "aired": "2026-06-01T00:00:00Z", "runtime": 45, "file_id": 90}
        show = {"id": 3, "title": "A Show", "original_language": "English", "episodes": [late],
                "files": [{"id": 90, "path": "/tv/a.mkv", "added": "2026-04-01T00:00:00Z", "length": "33:00", "audio": "eng"}]}

        def levels(ignore):
            return [(f.code, f.level) for r in rules.check_series(show, ignore) for f in r["findings"]]
        self.assertEqual(sorted(levels({})), [("before_release", "high"), ("short", "medium")])
        self.assertEqual(levels({"90": ["short"]}), [("before_release", "medium")])
        self.assertEqual(levels({"90": ["short", "before_release"]}), [])

    def ignoring(self, folder, table):
        path = os.path.join(folder, "ignore.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(table, f)
        return path

    def test_a_replaced_film_is_judged_again(self):
        films, _ = sources.fetch(self.env)
        with tempfile.TemporaryDirectory() as folder:
            known = self.ignoring(folder, {"film_files": {"70": ["short", "dub_only"]}})
            self.run_on(folder, films, [], "--ignore", known)
            self.assertEqual(json.loads(self.read(folder, "report.json"))["rows"], [])
            self.run_on(folder, [{**films[0], "file_id": 71}], [], "--ignore", known)
            self.assertEqual(len(json.loads(self.read(folder, "report.json"))["rows"]), 1)

    def test_a_known_gap_is_silent_until_another_opens(self):
        _, series = sources.fetch(self.env)
        with tempfile.TemporaryDirectory() as folder:
            for entry, left in (([4], []), (["4 5"], []), ([5], [[4]])):
                self.run_on(folder, [], series, "--ignore", self.ignoring(folder, {"gaps": {"3:1": entry}}))
                self.assertEqual([g["missing"] for g in json.loads(self.read(folder, "report.json"))["gaps"]], left)

    def test_the_result_says_the_same_in_every_language(self):
        films, series = sources.fetch(self.env)
        with tempfile.TemporaryDirectory() as folder:
            self.run_on(folder, films, series, "--result", os.path.join(folder, "result.json"))
            result, report = json.loads(self.read(folder, "result.json")), json.loads(self.read(folder, "report.json"))
            self.assertEqual({(r["group"], r["id"], n["code"]) for r in result["rows"] for n in r["notes"]},
                             {("film_files", "70", "short"), ("film_files", "70", "dub_only"), ("files", "32", "other_episode"), ("gaps", "3:1", "4")})
            self.assertEqual(len(result["rows"]), len(report["rows"]) + len(report["gaps"]))
            self.assertEqual({r["link"]["path"] for r in result["rows"]}, {"/movie/11", "/series/a-show"})
            self.assertEqual([f["value"] for f in result["facts"]], [1, 3])
            for row in result["rows"]:
                for note in row["notes"]:
                    self.assertEqual({*note["name"], *note["text"]}, set(words.available()))

    def test_the_collections_can_keep_their_language(self):
        films, _ = sources.fetch(self.env)
        with tempfile.TemporaryDirectory() as folder:
            self.run_on(folder, films, [], "--lang", "ar", "--kometa-lang", "en")
            self.assertIn('"Needs a look"', self.read(folder, "library_check_films.yml"))
            self.assertIn('lang="ar"', self.read(folder, "report.html"))

    def test_a_program_may_leave_codes_that_are_gone(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.ignoring(folder, {"unknown_codes": "skip", "films": {"7": ["dropped"]}})
            self.assertEqual(program.ignored(path)["films"], {"7": ["dropped"]})

    def test_a_mistake_in_the_ignore_file_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ignore.json")
            for wrong in ('{"film": {}}', '{"films": {"7": "short"}}', '{"films": {"7": ["Incomplete"]}}', "[]", "{", '{"gaps": {"3:1": ["short"]}}', '{"gaps": {"3:1": 4}}'):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(wrong)
                with self.assertRaises(SystemExit, msg=wrong):
                    program.ignored(path)

    def test_titles_with_odd_characters_stay_readable_yaml(self):
        text = output._quoted("Don\x92t \ufffe \u0641")
        self.assertEqual(text, '"Don\\u0092t \\ufffe \u0641"')
        self.assertEqual(json.loads(text), "Don\x92t \ufffe \u0641")

    def test_nothing_read_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.run_on(folder, [], [])[0], 1)
            self.assertFalse(os.path.exists(os.path.join(folder, "report.json")))

    def test_a_refused_key_is_an_error(self):
        with self.assertRaisesRegex(SystemExit, "refused"):
            sources.fetch({**self.env, "RADARR_KEY": "wrong"})
        with self.assertRaisesRegex(SystemExit, "no key"):
            sources.fetch({"RADARR_URL": self.env["RADARR_URL"]})

    def test_a_server_without_files_is_an_error(self):
        film, show = standin.ANSWERS["/api/v3/movie"], standin.ANSWERS["/api/v3/series"]
        try:
            for path, named in (("/api/v3/movie", "RADARR"), ("/api/v3/series", "SONARR")):
                standin.ANSWERS[path] = []
                with self.assertRaisesRegex(SystemExit, named):
                    sources.fetch(self.env)
                standin.ANSWERS["/api/v3/movie"], standin.ANSWERS["/api/v3/series"] = film, show
        finally:
            standin.ANSWERS["/api/v3/movie"], standin.ANSWERS["/api/v3/series"] = film, show

    def test_an_answer_that_breaks_off_is_asked_for_once_more(self):
        asked = len(StandIn.seen)
        with self.assertRaisesRegex(SystemExit, "no usable answer"):
            sources.fetch({"RADARR_URL": self.env["RADARR_URL"] + "cut", "RADARR_KEY": KEY})
        self.assertEqual(len(StandIn.seen), asked + 2)

    def test_what_was_read_is_told_on_the_way(self):
        said = []
        sources.fetch(self.env, say=said.append)
        self.assertEqual(said, ["films read: 1", "series read: 1 of 1"])

    def test_a_broken_key_is_never_printed(self):
        with self.assertRaises(SystemExit) as stopped:
            sources.fetch({**self.env, "RADARR_KEY": "first-line\r\nsecond-line"})
        self.assertNotIn("first-line", str(stopped.exception))
        self.assertEqual(len(sources.fetch({"RADARR_URL": self.env["RADARR_URL"], "RADARR_KEY": KEY + "\r"})[0]), 1)

    def test_the_key_does_not_follow_a_redirect(self):
        asked = len(StandIn.seen)
        with self.assertRaisesRegex(SystemExit, "redirects"):
            sources.fetch({"RADARR_URL": self.env["RADARR_URL"] + "moved", "RADARR_KEY": KEY})
        self.assertEqual(len(StandIn.seen), asked + 1)

    def test_another_key_that_comes_while_it_is_read(self):
        """With another address there comes another key, and the old one is still being asked."""
        with tempfile.TemporaryDirectory() as folder:
            path, given = os.path.join(folder, "key"), []
            with open(path, "w", encoding="utf-8") as f:
                f.write(KEY)

            def answer(request):
                given.append(request.get_header("X-api-key"))
                with open(path, "w", encoding="utf-8") as f:
                    f.write("the-key-of-another-server")
                return [{"id": 1, "hasFile": True, "title": "A", "statistics": {"episodeFileCount": 1}, "movieFile": {}}] if "Id=" not in request.full_url else []
            with mock.patch.object(sources, "_answer", answer), mock.patch.object(sources, "_film", dict), mock.patch.object(sources, "_show", lambda env, show: sources.get(env, "SONARR", "episode?seriesId=1")):
                sources.fetch({"RADARR_URL": "http://a", "RADARR_KEY_FILE": path, "SONARR_URL": "http://b", "SONARR_KEY_FILE": path})
            self.assertEqual(given, [KEY] * 3)

    def test_a_value_that_is_no_number(self):
        self.assertEqual(sources.read(b'{"a": NaN, "b": 1e999, "c": -Infinity, "d": 1.5, "e": 7}'), {"a": None, "b": None, "c": None, "d": 1.5, "e": 7})

    def test_a_key_from_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "key")
            with open(path, "w", encoding="utf-8") as f:
                f.write(KEY + "\n")
            films, series = sources.fetch({"RADARR_URL": self.env["RADARR_URL"], "RADARR_KEY_FILE": path})
            self.assertEqual((len(films), series), (1, []))


class Languages(unittest.TestCase):
    def test_no_language_has_a_word_english_lacks(self):
        english = words.Words("en").table
        for language in words.available():
            with open(os.path.join(words.HERE, language + ".json"), encoding="utf-8") as f:
                table = json.load(f)
            self.assertEqual(set(table), set(english), language)
            for part in ("levels", "kinds"):
                self.assertEqual(set(table[part]), set(english[part]), language)
            self.assertEqual(set(table["languages"]), set(rules.LANGUAGES) if language != "en" else set(english["languages"]), language)
            holes = lambda text: sorted(re.findall(r"\{\w+\}", text))
            for theirs, ours in ((table, english), (table["kinds"], english["kinds"]), (table["levels"], english["levels"])):
                for key, text in ours.items():
                    if isinstance(text, str):
                        self.assertEqual(holes(theirs[key]), holes(text), f"{language} {key}")

    def test_a_language_is_never_a_way_to_another_file(self):
        for name in ("../../tests/x", "..\\i18n\\en", "xx", "", "en.json"):
            with self.assertRaises(ValueError, msg=name):
                words.Words(name)

    def test_every_finding_can_be_said(self):
        detail = {"minutes": 1, "expected": 2, "usual": 3, "original": "English", "audio": ["rus"], "added": "a", "released": "b", "season": 1, "episode": 2, "title": "t"}
        for language in words.available():
            text = words.Words(language)
            for code in text.table["kinds"]:
                self.assertTrue(text.explain({"code": code, "detail": detail}))
                self.assertTrue(text.kind(code))
            self.assertEqual(set(text.table["levels"]), set(rules.RANK))


if __name__ == "__main__":
    unittest.main()
