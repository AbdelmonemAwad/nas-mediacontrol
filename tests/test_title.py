# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The page with everything about one film or one series: what its server tells at that moment, what the desk knows besides,
and what is told when somebody does not answer."""
import json
import threading
import time
from unittest import mock

from mediacontrol import origins, store, threats, title
from tests import apps, library, test_control, test_copies
from tests.apps import copied, titled
from tests.histories import History, hashed
from tests.library import GB, episode, file_of
from tests.transmission import KEY, PRIVATE


class Page(test_control.Control):
    def setUp(self):
        super().setUp()
        past = self.past = History("radarr")
        past.grabbed(1, "The.Dubbed.One.2004.720p-OLD")
        past.came(1, 9, "The.Dubbed.One.2004.720p-OLD")
        past.left("The.Dubbed.One.2004.720p-OLD")
        past.grabbed(2, "The.Dubbed.One.2004.1080p-GRP", site="site.example")
        past.came(2, 10, "The.Dubbed.One.2004.1080p-GRP")
        past.failed(3, "The.Dubbed.One.2004.2160p-GRP")
        past.other("The.Dubbed.One.2004.1080p-GRP")
        self.house.history = past
        self.house.films[1]["movieFile"]["mediaInfo"].update(audioLanguages="rus/eng", audioStreamCount=3, audioCodec="DTS", audioChannels=5.1, videoCodec="x264", videoDynamicRangeType="HDR10", resolution="1920x800", subtitles="eng/ara")
        with mock.patch.object(origins, "PAUSE", 0):
            origins.read_on(self.desk.surroundings(("radarr",)), self.desk.data, "radarr", say=lambda line: None)

    def page(self, status=200, **given):
        return self.get("title?" + "&".join(f"{k}={v}" for k, v in {"server": "radarr", "n": 1, **given}.items()), status)

    def test_a_film(self):
        answer = self.page()
        self.assertEqual({k: answer[k] for k in ("server", "section", "n", "art", "title", "year", "language", "min", "genres", "cert", "wanted", "live", "silent", "copies", "threats", "findings", "downloads")},
                         {"server": "radarr", "section": "films", "n": 1, "art": "r1", "title": "The Dubbed One", "year": 2004, "language": "English", "min": 110, "genres": ["Drama", "Crime"], "cert": "PG", "wanted": True, "live": True, "silent": [], "copies": [], "threats": [], "findings": [], "downloads": []})
        self.assertEqual(answer["unread"], [])
        self.assertIn("/movie/1001", answer["link"])
        file, = answer["files"]
        self.assertEqual({k: v for k, v in file.items() if k not in ("source", "path")}, {"file": 10, "name": "film.mkv", "size": 8 * GB, "sharp": "1080p", "quality": "Bluray-1080p", "picture": "1920x800", "hdr": "HDR10", "video": "x264", "data": 10.4, "whole": True, "sound": {"codec": "DTS", "channels": 5.1, "tracks": 3}, "spoken": ["Russian", "English"], "unnamed": 1,
                                                                                         "original": True, "subtitles": ["English", "Arabic"], "minutes": 110.0, "expected": 110, "length": "fits", "added": 1767607200})
        self.assertEqual((file["source"]["site"], file["source"]["group"], file["source"]["download"], file["source"]["why"]), ("site.example", "GRP", hashed(2), ""))
        self.assertNotIn("slug", answer)
        self.assertEqual([c for c in self.house.asked], [])
        for rate, data in ((9_200_000, (9.2, False)), (0, (10.4, True)), (90_000_000, (10.4, True)), ("x", (10.4, True))):   # of the picture alone when Radarr tells it, and it cannot have more than all of it
            self.house.films[1]["movieFile"]["mediaInfo"]["videoBitrate"] = rate
            file, = self.page()["files"]
            self.assertEqual((file["data"], file["whole"]), data)

    def test_another_file_in_its_place(self):
        """Radarr notices when somebody puts another file there, and keeps its number."""
        past = self.house.history = History("radarr")
        past.grabbed(2, "The.Dubbed.One.2004.1080p-GRP", site="site.example")
        past.came(2, 10, "The.Dubbed.One.2004.1080p-GRP", size=8 * GB)
        store.write_json(f"{self.desk.data}/origins.json", {})
        with mock.patch.object(origins, "PAUSE", 0):
            origins.read_on(self.desk.surroundings(("radarr",)), self.desk.data, "radarr", say=lambda line: None)
        for size, why, site in ((8 * GB, "", "site.example"), (7 * GB, "other_file", "")):
            self.house.films[1]["movieFile"].update(size=size)
            source = self.page()["files"][0]["source"]
            self.assertEqual((source["why"], source["site"]), (why, site))

    def test_its_history(self):
        answer = self.page()
        self.assertEqual([(h["what"], h["name"], h["source"]["site"], h["source"]["group"]) for h in answer["history"]], [("came", "The.Dubbed.One.2004.1080p-GRP", "site.example", "GRP"), ("replaced", "The.Dubbed.One.2004.720p-OLD.mkv", "", ""), ("came", "The.Dubbed.One.2004.720p-OLD", "example.org", "OLD")])
        self.assertEqual((answer["history_count"], answer["history"][0]["pieces"], answer["history"][0]["at"] > answer["history"][1]["at"] > answer["history"][2]["at"]), (3, [], True))
        self.assertNotIn(KEY, json.dumps(answer))   # it stands in every entry of the history
        for why, what in (("Manual", "deleted"), ("MissingFromDisk", "missing"), ("Upgrade", "replaced"), ("NoOneKnows", "gone")):
            self.past.left(f"{what}.mkv", why=why, at=self.past.at + 7200)
            self.assertEqual(self.page()["history"][0]["what"], what)
        self.past.came(0, 10, "Put.There.By.Hand", at=self.past.at + 60)
        self.assertEqual(self.page()["history"][0]["source"]["why"], "by_hand")
        with mock.patch.object(title, "TOLD", 2):
            answer = self.page()
        self.assertEqual((len(answer["history"]), answer["history_count"]), (2, 8))

    def test_what_loads_for_it(self):
        self.came(2, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file", share={"private": True, "host": PRIVATE})
        self.came(4, "Night.Fear.2015.1080p-GRP", 5, "Not an upgrade for existing movie file")
        self.client.torrents[2]["hashString"] = hashed(2).lower()
        self.house.queue[0]["downloadId"] = hashed(2)
        self.fresh()
        answer = self.page()
        self.assertEqual([(d["n"], d["release"], d["state"], d["cause"], d["source"]["guarded"]) for d in answer["downloads"]], [(2, "The.Dubbed.One.2004.1080p-GRP", "stuck", "better", True)])
        self.assertEqual([(t["id"], t["name"], t["guarded"], t["state"]) for t in answer["torrents"]], [(2, "The.Dubbed.One.2004.1080p-GRP", True, "sharing")])
        self.house.queue.clear()
        self.fresh()
        self.assertEqual([t["id"] for t in self.page()["torrents"]], [2])   # the history says that the file came with it
        self.client.torrents[2]["labels"] = ["secret"]
        self.desk.settings["veil"] = ["secret"]
        self.fresh()
        answer = self.page()
        self.assertEqual((answer["torrents"], answer["files"][0]["source"]["why"], answer["history"][0]["name"], answer["history"][0]["source"]["why"]), ([], "veiled", "", "veiled"))

    def test_the_downloads_page_says_the_same(self):
        """The cause, and what stands on neither of the two."""
        self.came(2, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file")   # the film here is only dubbed, so it would help
        self.came(3, "Night.Fear.2015.480p-GRP", 5, "Not an upgrade for existing movie file", size=GB)
        self.came(4, "The.Dubbed.One.2004.sample-GRP", 1, "Not an upgrade for existing movie file")
        self.came(5, "The.Dubbed.One.2004.REPACK-GRP", 1, "Not an upgrade for existing movie file")
        self.came(6, "The.Dubbed.One.2004.PROPER-GRP", 1, "")
        self.fresh()
        downloads = self.get("downloads?section=films")
        causes = {r["n"]: g["cause"] for g in downloads["stuck"] for r in g["rows"]}
        self.assertEqual({d["n"]: d["cause"] for n in (1, 5) for d in self.page(n=n)["downloads"]}, {**causes, **{r["n"]: "" for r in downloads["active"]}})
        self.assertLessEqual({"better", "worse", "sample"}, set(causes.values()))
        aside = next(r["key"] for g in downloads["stuck"] for r in g["rows"] if r["n"] == 5)
        self.shelf.decide("hidden", aside, "x", time.time())
        self.assertNotIn(5, [d["n"] for d in self.page()["downloads"]])

    def test_a_file_that_left_with_a_torrent_that_is_left_out(self):
        """The entry of a file that was replaced names no download, and its name is the name of that torrent."""
        self.came(1, "The.Dubbed.One.2004.720p-OLD", 1, "")
        self.client.torrents[1].update(hashString=hashed(1).lower(), labels=["secret"])
        self.desk.settings["veil"] = ["secret"]
        self.house.queue.clear()
        self.fresh()
        answer = self.page()
        self.assertEqual([(h["what"], h["name"], h["source"]["why"]) for h in answer["history"]], [("came", "The.Dubbed.One.2004.1080p-GRP", ""), ("replaced", "", "veiled"), ("came", "", "veiled")])
        self.assertEqual(answer["files"][0]["source"]["before"], None)
        self.assertNotIn("720p-OLD", json.dumps(answer))
        self.past.left("The.Dubbed.One.2004.720p-OLD", at=self.past.at + 60)   # also where the history has it in another order
        self.assertNotIn("720p-OLD", json.dumps(self.page()))

    def test_what_was_found(self):
        row = {"group": "film_files", "id": "10", "level": "medium", "title": "The Dubbed One", "where": "", "file": "", "link": {"server": "radarr", "path": "/movie/1001"}, "notes": [{"code": "dub_only", "name": "Name", "text": "Text"}]}
        other = {**row, "id": "50", "title": "Night Fear", "link": {"server": "radarr", "path": "/movie/1005"}}
        self.desk._take("library-check", json.dumps({"result": 1, "rows": [row, other], "facts": []}).encode(), time.time())
        self.assertEqual([(f["title"], f["tool"], f["level"], f["notes"][0]["code"]) for f in self.page()["findings"]], [("The Dubbed One", "library-check", "medium", "dub_only")])
        table = store.read_json(self.shelf.path, {})
        table["names"] = {"count": 2, "found": [{"server": "radarr", "title": name, "file": f"{name}.mkv.exe", "size": 9, "sign": "program", "levels": {"media": "danger", "open": "odd"}, "group": "", "id": n, "added": 5} for name, n in (("The Dubbed One", 10), ("Night Fear", 50))]}
        store.write_json(self.shelf.path, table)
        self.desk.threats.began = time.time() - threats.CALM - 1
        self.desk.threats.round()
        self.assertEqual([(t["file"], t["place"], t["level"]) for t in self.page()["threats"]], [("The Dubbed One.mkv.exe", "library", "danger")])
        self.assertEqual({t["file"]: t["title"] for t in self.get("threats")["rows"]}, {"The Dubbed One.mkv.exe": {"server": "radarr", "n": 1}, "Night Fear.mkv.exe": {"server": "radarr", "n": 5}})   # the way from a finding to this page

    def test_its_copies(self):
        self.rest = apps.House()
        server, door = apps.start(self.rest)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.rest.movies, self.rest.machine = [titled(7, "The Dubbed One", 2004, copied(1, "/d/The Dubbed One/film.mkv"), copied(2, "/d/The Dubbed One/The.Dubbed.One.2004.720p.mkv", GB, width=1280), tmdb=1001)], "0123456789abcdef0123"
        self.desk.set_server("plex", f"{door}/plex", apps.KEYS["plex"], films=["1"])
        self.lines = []
        test_copies.Plexed.seek(self)
        copy, = self.page()["copies"]
        self.assertEqual({k: v for k, v in copy.items() if k != "key"}, {"season": None, "episode": None, "verdict": "one", "decided": ""})
        self.assertEqual(self.get(f"copies/{copy['key']}")["copy"]["of"], 1)
        self.assertIn("metadata%2F7", self.page()["plex"])
        self.assertEqual(self.page(n=5)["copies"], [])

    def test_a_film_without_a_file(self):
        answer = self.page(n=4)
        self.assertEqual((answer["title"], answer["files"], answer["wanted"], answer["history"]), ("Great Voyage II", [], False, []))

    def test_the_length(self):
        for took, length in (("0:50:00", "short"), ("2:40:00", "long"), ("1:45:00", "fits"), ("", "")):
            self.house.films[1]["movieFile"]["mediaInfo"]["runTime"] = took
            self.assertEqual(self.page()["files"][0]["length"], length, took)

    def test_nobody_answers(self):
        """What was read last is told, and who was silent is named."""
        self.house.quiet = ("movie", "history")
        answer = self.page()
        self.assertEqual((answer["live"], answer["title"], answer["files"][0]["sharp"], answer["files"][0]["spoken"], answer["files"][0]["minutes"], answer["history"], {s["code"] for s in answer["silent"]}), (False, "The Dubbed One", "1080p", ["Russian"], 110, [], {"server_said"}))
        self.house.quiet = ("history",)
        answer = self.page()
        self.assertEqual((answer["live"], len(answer["files"]), answer["history"], len(answer["silent"]), answer["unread"]), (True, 1, [], 1, ["history"]))   # not that there is none
        self.house.quiet = ("movie",)
        self.assertEqual(self.page(409, n=99)["error"], "gone")
        self.desk.set_server("radarr", "http://127.0.0.1:1", library.KEY)
        answer = self.page()
        self.assertEqual((answer["live"], answer["title"], [s["code"] for s in answer["silent"]]), (False, "The Dubbed One", ["server_silent"]))
        self.assertEqual(self.page(502, n=99)["error"], "server_silent")

    def test_a_slow_answer(self):
        """Only the history is held back, and until all the others are here nobody has lost patience."""
        gate, answer = threading.Event(), self.house.answer
        self.addCleanup(gate.set)

        def slow(method, path, query, body):
            if "history/movie" in path:
                gate.wait(30)
            return answer(method, path, query, body)
        class Patience:
            """As much as it takes for the film, and none for its history, which is asked for after it."""
            left = iter((30, 0))

            def __radd__(self, now):
                return self

            def __sub__(self, now):
                return next(self.left)
        with mock.patch.object(self.house, "answer", slow), mock.patch.object(title, "PATIENCE", Patience()):
            told = self.page()
        self.assertEqual((told["live"], len(told["files"]), told["history"], told["silent"]), (True, 1, [], [{"code": "server_slow", "detail": "Radarr"}]))

    def test_what_is_no_title(self):
        for given, status, code in (({"n": "x"}, 400, "not_json"), ({"n": ""}, 400, "not_json"), ({"season": "x"}, 400, "not_json"), ({"server": "lidarr"}, 409, "no_page"), ({"server": "plex"}, 409, "no_page"), ({"n": 99}, 409, "gone")):
            self.assertEqual(self.page(status, **given)["error"], code, given)
        self.desk.settings["sections"]["films"] = False
        self.assertEqual(self.page(409)["error"], "section_off")
        self.desk.set_server("sonarr", "", "")
        self.assertEqual(self.page(409, server="sonarr", n=3)["error"], "setup")


class Series(test_control.Control):
    def setUp(self):
        super().setUp()
        self.house.pieces["episode"] = [episode(31, 77, airDate="2020-01-01", monitored=True), episode(32, 78), episode(33, 78), episode(34), *(episode(40 + n, 0, 2, episodeNumber=n) for n in range(1, 71)), episode(200, 79, 0, episodeNumber=1)]
        self.house.files["episodefile"] = {77: file_of(77, path="/series/A Show/Season 1/one.mkv"), 78: file_of(78, took="1:40:00", size=6 * GB), 79: file_of(79, took="20:00", size=GB)}
        past = self.house.history = History("sonarr")
        for n in (31, 32, 33):
            past.came(5, {31: 77}.get(n, 78), "A.Show.S01.1080p-GRP", of=3, piece=n)
        past.left("A.Show.S01E01.720p-OLD", of=3, piece=31, at=past.at)

    def page(self, status=200, **given):
        return self.get("title?" + "&".join(f"{k}={v}" for k, v in {"server": "sonarr", "n": 3, **given}.items()), status)

    def test_a_series(self):
        answer = self.page()
        self.assertEqual((answer["title"], answer["section"], answer["live"], answer["silent"], "files" in answer, "slug" in answer), ("A Show", "series", True, [], False, False))
        self.assertEqual(answer["seasons"], [{"season": 1, "episodes": 4, "have": 3, "files": 2, "size": 9 * GB}, {"season": 2, "episodes": 70, "have": 0, "files": 0, "size": 0}, {"season": 0, "episodes": 1, "have": 1, "files": 1, "size": GB}])
        self.assertEqual((answer["season"], answer["count"], [(e["episode"], e["name"], e["file"] and e["file"]["file"]) for e in answer["episodes"]]), (1, 4, [(1, "Part 1", 77), (2, "Part 2", 78), (3, "Part 3", 78), (4, "Part 4", None)]))
        first, second = answer["episodes"][:2]
        self.assertEqual((first["aired"], first["wanted"], first["file"]["length"], first["file"]["expected"], first["file"]["source"]["why"]), ("2020-01-01", True, "fits", 50, "unread"))
        self.assertEqual((second["file"]["expected"], second["file"]["length"]), (100, "fits"))   # two episodes of 50 minutes in one file
        self.assertIn("/series/a-show", answer["link"])

    def test_sixty_at_a_time(self):
        answer = self.page(season=2)
        self.assertEqual((answer["season"], answer["count"], answer["start"], len(answer["episodes"]), answer["episodes"][0]["episode"]), (2, 70, 0, 60, 1))
        answer = self.page(season=2, start=60)
        self.assertEqual((answer["start"], [e["episode"] for e in answer["episodes"]]), (60, list(range(61, 71))))
        self.assertEqual((self.page(season=2, start=900)["start"], self.page(season=0)["episodes"][0]["file"]["length"], self.page(season=99)["season"]), (0, "short", 1))

    def test_a_season_that_came_at_once(self):
        """It is one line with its episodes, and what left at the same time another one."""
        answer = self.page()
        self.assertEqual([(h["what"], h["pieces"]) for h in sorted(answer["history"], key=lambda h: h["what"])], [("came", ["S01E01", "S01E02", "S01E03"]), ("replaced", ["S01E01"])])

    def test_nobody_answers(self):
        self.house.quiet = ("series", "episode", "episodefile", "history")
        answer = self.page()
        self.assertEqual((answer["live"], answer["title"], answer["seasons"], answer["season"], answer["episodes"], len(answer["silent"]) > 0), (False, "A Show", [], None, [], True))
        self.house.quiet = ("episodefile",)
        answer = self.page()
        self.assertEqual((answer["live"], [e["file"] for e in answer["episodes"]], len(answer["silent"]), answer["unread"]), (True, [None] * 4, 1, ["files"]))   # nobody knows whether they are missing

    def test_one_without_a_file(self):
        self.house.pieces["episode"], self.house.files["episodefile"] = [], {}
        answer = self.page(n=4)
        self.assertEqual((answer["title"], answer["seasons"], answer["history"]), ("Awaited", [], []))


if __name__ == "__main__":
    import unittest
    unittest.main()
