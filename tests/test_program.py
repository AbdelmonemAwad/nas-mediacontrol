# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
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
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from library_check import __main__ as program
from library_check import output, rules, sources, words

KEY = "stand-in"
MOVIE = {"id": 7, "title": "Two <Discs>", "year": 1999, "tmdbId": 11, "hasFile": True, "runtime": 180, "originalLanguage": {"id": 1, "name": "English"},
         "inCinemas": "1999-01-01T00:00:00Z",
         "movieFile": {"id": 70, "path": "/films/Two Discs/disc1.mkv", "size": 1, "dateAdded": "2020-01-01T00:00:00Z",
                       "quality": {"quality": {"name": "DVD"}}, "mediaInfo": {"runTime": "1:28:00", "audioLanguages": "rus", "audioStreamCount": 1, "resolution": "720x480"}}}
SHOW = {"id": 3, "title": "A Show", "year": 2020, "tvdbId": 22, "originalLanguage": {"id": 1, "name": "English"}, "statistics": {"episodeFileCount": 1}}
EPISODES = [{"id": i, "seasonNumber": 1, "episodeNumber": i, "title": t, "airDateUtc": "2020-01-01T00:00:00Z", "runtime": 45, "episodeFileId": 30 + i if i < 4 else 0}
            for i, t in enumerate(("The First Door", "The Second Door", "The Third Door", "The Fourth Door"), 1)]
FILES = [{"id": 30 + i, "path": f"/tv/A Show/A Show S01E0{i} {t}.mkv", "dateAdded": "2020-02-01T00:00:00Z", "mediaInfo": {"runTime": "44:00", "audioLanguages": "eng"}}
         for i, t in enumerate(("The First Door", "The Third Door", "The Third Door"), 1)]
ANSWERS = {"/api/v3/movie": [MOVIE, {"id": 8, "title": "No file", "hasFile": False}], "/api/v3/series": [SHOW, {"id": 4, "title": "Empty", "statistics": {}}],
           "/api/v3/episode?seriesId=3": EPISODES, "/api/v3/episodefile?seriesId=3": FILES}


class StandIn(BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        self.seen.append((self.command, self.path))
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "/api/v3/movie")
            self.end_headers()
            return
        good = self.headers.get("X-Api-Key") == KEY and self.path in ANSWERS
        self.send_response(200 if good else 401)
        self.end_headers()
        self.wfile.write(json.dumps(ANSWERS.get(self.path) if good else {}).encode())

    def log_message(self, *args):
        pass


class Program(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), StandIn)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.server.server_port}/"
        cls.env = {"RADARR_URL": url, "RADARR_KEY": KEY, "SONARR_URL": url, "SONARR_KEY": KEY}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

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
            self.assertEqual(report["gaps"], [{"season": 1, "missing": [4], "of": 4, "title": "A Show"}])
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

    def test_a_mistake_in_the_ignore_file_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ignore.json")
            for wrong in ('{"film": {}}', '{"films": {"7": "short"}}', '{"films": {"7": ["Incomplete"]}}', "[]", "{"):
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
            self.assertLessEqual(set(table), set(english), language)
            for part in ("levels", "kinds"):
                self.assertLessEqual(set(table.get(part, {})), set(english[part]), language)
            self.assertLessEqual(set(table.get("languages", {})), set(rules.LANGUAGES), language)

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
