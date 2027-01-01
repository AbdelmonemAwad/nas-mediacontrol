# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The bin for superfluous copies, with real files in a folder of its own: what goes there, what comes back, and above all
everything that must keep a file where it is. After each refusal every file is looked at again."""
import json
import os
import struct
import tempfile
import time
import unittest
from unittest import mock

from mediacontrol import bins, copies, store
from mediacontrol.desk import Refused
from tests import test_control, test_copies
from tests.apps import copied, titled
from tests.test_media import INFO, TRACKS, SEGMENT, CLUSTER, EBML, el, film as picture, track
from tests.transmission import torrent

KB = 1024
LARGE, LESS = 900 * KB, 200 * KB


def movie(minutes, size, empty=False) -> bytes:
    """A film of this length that fills its file, or one that a download never filled."""
    info = el(INFO, el(0x2AD7B1, (1_000_000).to_bytes(3, "big")) + el(0x4489, struct.pack(">d", minutes * 60_000.0)))
    head = EBML + el(SEGMENT, info + el(TRACKS, picture() + track(2, b"A_AC3", channels=6)) + el(CLUSTER, b"\0" * 9), size=2**56 - 1)
    return head + (b"\0" if empty else b"\xa5") * (size - len(head))


class Bin(test_copies.Plexed, test_control.Control):
    def setUp(self):
        super().setUp()
        self.lines = []
        patch = mock.patch.object(copies, "LEAST", KB)   # these films are small ones
        patch.start()
        self.addCleanup(patch.stop)
        self.best, self.extra = self.lay("films/Great Voyage (2010)/film.mkv", movie(110, LARGE)), self.lay("films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.mkv", movie(110, LESS))
        self.text, self.other = self.lay("films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.en.srt", b"words"), self.lay("films/Great Voyage (2010)/film.en.srt", b"others")
        self.plays, self.less = self.lay("series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv", movie(50, LARGE)), self.lay("series/A Show/Season 1/A.Show.S01E02.720p-GRP.mkv", movie(50, LESS))
        self.plex()
        self.rest.playing = []
        self.rest.movies = [self.voyage()]
        self.rest.episodes = [titled(301, "The Second", 2020, copied(3, self.plays, LARGE, 50, height=1080), copied(4, self.less, LESS, 50, width=1280, height=720), grandparentTitle="A Show", grandparentRatingKey="300", parentIndex=1, index=2)]
        self.house.films[3]["movieFile"].update(path=self.best, size=LARGE)
        self.house.files["episodefile"][77].update(path=self.plays, size=LARGE)
        self.client.torrents[9] = torrent(9, "Something.Else", size=50 * KB)
        self.seek()
        self.desk.copies.began = 0
        self.know()

    def voyage(self, *more):
        return titled(101, "Great Voyage", 2010, copied(1, self.best, LARGE, width=3840, height=1600), copied(2, self.extra, LESS, width=1280, height=536), *more, tmdb=1003)

    def lay(self, name, data=b""):
        path = super().lay(name, data)
        os.utime(path, (1_767_000_000, 1_767_000_000))
        return path

    def know(self):
        self.fresh()
        for _ in range(20):
            self.desk.copies.next = self.desk.torrents.rest = 0
            self.desk.copies.round()
            if not self.desk.copies.unread():
                return
        self.fail("nobody told what is in the torrents")

    def group(self, section="films"):
        return next((g for g in self.get(f"copies?section={section}")["rows"]), None)

    def move(self, status=200, section="films", path=None):
        return self.post("bin/move", {"key": self.group(section)["key"], "path": path or {"films": self.extra, "series": self.less}[section]}, status)

    def files(self) -> dict:
        """{every file below the library: what is in it}."""
        out = {}
        for folder in ("films", "series"):
            for at, _, names in os.walk(f"{self.folder}/{folder}"):
                for name in names:
                    path = os.path.join(at, name).replace("\\", "/")
                    with open(path, "rb") as f:
                        out[path[len(self.folder) + 1:]] = hash(f.read())
        return out

    def books(self):
        """The desk is started once more: what stands in the file is all that it knows."""
        self.desk.bins = bins.Bins(self.desk, Refused)
        return self.desk.bins

    # ---- there and back

    def test_it_goes_and_comes_back(self):
        before = self.files()
        self.assertEqual([(v["mark"], v["can"]) for v in self.group()["versions"]], [("best", ""), ("extra", "")])
        said = self.move()
        now = self.files()
        box = f"films/{copies.BIN}/{time.strftime('%Y-%m-%d')}-1/Great Voyage (2010)/"
        self.assertEqual({k: v for k, v in now.items() if not k.endswith(".plexignore")}, {**{k: v for k, v in before.items() if "720p" not in k or "films" not in k}, box + "Great.Voyage.2010.720p-GRP.mkv": before["films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.mkv"],
                                                                                          box + "Great.Voyage.2010.720p-GRP.en.srt": before["films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.en.srt"]})
        with open(f"{self.folder}/films/{copies.BIN}/.plexignore", encoding="ascii") as f:
            self.assertEqual(f.read().splitlines()[1:], ["*", "*/*"])
        self.assertIsNone(self.group())
        self.assertEqual([a[2:4] for a in self.rest.asked if a[1] == "SCAN"], [("/library/sections/1/refresh", {"path": f"{self.folder}/films/Great Voyage (2010)"})])   # and not the whole library
        self.assertEqual(([a for a in self.house.asked if a[0] != "GET"], self.client.changes()), ([], []))
        page = self.get("bin")
        row = page["rows"][0]
        self.assertEqual((page["count"], page["size"], row["id"], row["title"], row["art"], row["size"], row["more"], row["from"], row["stays"]["path"], row["stays"]["picture"], row["picture"], row["state"]), (1, LESS, said["id"], "Great Voyage", "r3", LESS, 1, self.extra, os.path.realpath(self.best).replace("\\", "/"), "4K", "720p", "in"))
        self.assertEqual((self.get("space")["binned"], self.get("space")["twice"]), ([1, LESS], {"series": {"count": 1, "size": LESS, "unknown": 0}}))
        self.assertEqual(self.books().page({"films"})["count"], 1)
        self.post("bin/back", {"id": said["id"]})
        self.assertEqual({k: v for k, v in self.files().items() if not k.endswith(".plexignore")}, before)
        self.assertEqual(os.listdir(f"{self.folder}/films/{copies.BIN}"), [".plexignore"])
        self.assertEqual((self.get("bin")["count"], self.group()["verdict"]), (0, "one"))
        self.assertEqual([(d["what"], d["title"], d["state"], d.get("section")) for d in self.get("log?book=deeds")["rows"][:2]], [("bin_back", "Great Voyage", "done", "films"), ("bin_move", "Great Voyage", "done", "films")])
        self.post("bin/back", {"id": said["id"]}, 409)

    def test_an_episode(self):
        self.move(section="series")
        self.assertFalse(os.path.exists(self.less))
        self.assertTrue(os.path.exists(f"{self.folder}/series/{copies.BIN}/{time.strftime('%Y-%m-%d')}-1/A Show/Season 1/{os.path.basename(self.less)}"))
        row = self.get("bin?section=series")["rows"][0]
        self.assertEqual((row["season"], row["episode"], row["art"], self.get("bin?section=films")["count"]), (1, 2, "s3", 0))
        self.assertEqual(self.get("log?book=deeds")["rows"][0]["title"], "A Show S01E02")

    def test_it_is_deleted_for_good_only_when_asked_twice(self):
        n = self.move()["id"]
        self.assertEqual(self.post("bin/delete", {"id": n, "size": LESS}, 409)["error"], "confirm")
        self.assertEqual(self.post("bin/delete", {"id": n, "size": LESS + 1, "confirm": True}, 409)["error"], "bin_changed")
        self.assertEqual(self.get("bin")["count"], 1)
        self.assertEqual(self.post("bin/delete", {"id": n, "size": LESS, "confirm": True}), {"size": LESS})
        self.assertEqual((self.get("bin")["count"], os.listdir(f"{self.folder}/films/{copies.BIN}"), os.path.exists(self.best)), (0, [".plexignore"], True))
        self.assertIsNone(self.group())   # Plex was not read since, and still tells of it
        self.books()
        self.desk.copies.looked = None
        self.assertIsNone(self.group())
        for body in ({"id": n}, {"id": 1, "size": 1, "confirm": True}, {"id": "../1", "size": 1, "confirm": True}, {}):
            self.post("bin/delete", body, 400)

    def test_the_last_one_is_never_deleted(self):
        n = self.move()["id"]
        how = {"id": n, "size": LESS, "confirm": True}
        with open(self.best, "r+b") as f:
            f.truncate(LARGE - 1)
        self.assertEqual(self.post("bin/delete", how, 409)["error"], "bin_last")
        os.remove(self.best)
        self.assertEqual(self.post("bin/delete", how, 409)["error"], "bin_last")
        self.assertEqual(self.get("bin")["count"], 1)
        self.house.films[3]["movieFile"].update(path=self.lay("films/Great Voyage (2010)/new.mkv", movie(110, LARGE, empty=True)))
        self.assertEqual(self.post("bin/delete", how, 409)["error"], "bin_last")   # its server has another one by now, and there is nothing in it
        self.lay("films/Great Voyage (2010)/new.mkv", movie(110, LARGE))
        self.post("bin/delete", how)
        self.assertEqual(self.get("bin")["count"], 0)

    def test_nothing_is_written_over(self):
        n = self.move()["id"]
        self.lay("films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.en.srt", b"new words")
        before = self.files()
        self.assertEqual(self.post("bin/back", {"id": n}, 409)["error"], "bin_taken")
        self.assertEqual((self.files(), self.get("bin")["count"]), (before, 1))
        with self.assertRaises(FileExistsError):
            bins.Bins._carry([{"from": self.best, "to": self.other, "size": LARGE, "ino": os.stat(self.best).st_ino}])
        self.assertEqual(self.files(), before)

    # ---- what keeps it where it is

    def refused(self, code, section="films", **how):
        """Nothing is done, and everything is where it was."""
        before = self.files()
        answer = self.move(409, section, **how)
        self.assertEqual((answer["error"], self.files(), self.get("bin")["count"]), (code, before, 0))

    def test_one_that_is_needed(self):
        self.refused("bin_changed", path=self.best)
        self.refused("gone", path=self.best + "x")
        self.assertEqual(self.post("bin/move", {"key": "0" * 12, "path": self.extra}, 409)["error"], "gone")
        for body in ({}, {"key": 1, "path": self.extra}, {"key": "0" * 12}):
            self.post("bin/move", body, 400)

    def test_a_torrent_lives_from_it(self):
        """One was added since everybody was asked: with its data at this place, and with the same data at another one."""
        key = self.group()["key"]
        for where in ({"folder": "/downloads/films", "size": 60 * KB}, {"folder": "/elsewhere", "files": [{"name": "Great Voyage (2010)/x.mkv", "length": LESS, "bytesCompleted": LESS}], "size": LESS + 5}):
            self.client.torrents[11] = torrent(11, "Great Voyage (2010)", **where)
            before = self.files()
            self.assertEqual((self.post("bin/move", {"key": key, "path": self.extra}, 409)["error"], self.files()), ("bin_held", before))
            del self.client.torrents[11]
        self.client.torrents[12] = torrent(12, "Nobody Knows", size=LESS * 2, files=[])
        self.assertEqual(self.post("bin/move", {"key": key, "path": self.extra}, 409)["error"], "bin_unasked")

    def test_somebody_is_silent(self):
        key = self.group()["key"]
        before = self.files()
        for name in ("radarr", "plex", "transmission"):
            whose = {"radarr": self.desk.shelf.server("radarr"), "plex": self.desk.apps._app("plex"), "transmission": self.desk.torrents}[name]
            how = {"radarr": "ask", "plex": "container", "transmission": "_torrents"}[name]
            with mock.patch.object(type(whose), how, side_effect=copies.Silent("server_silent")):
                self.post("bin/move", {"key": key, "path": self.extra}, 502)
            self.assertEqual((self.files(), self.get("bin")["count"]), (before, 0), name)

    def test_its_server_has_it(self):
        self.house.films[3]["movieFile"].update(path=self.extra, size=LESS)
        self.refused("bin_known")
        self.house.films[3]["movieFile"].update(path=self.best, size=LARGE, id=31)
        self.refused("bin_changed")
        self.house.films[3].update(hasFile=False)
        self.refused("bin_changed")
        self.house.files["episodefile"][77].update(path=self.less, size=LESS)
        self.refused("bin_known", "series")

    def test_plex_knows_more_by_now(self):
        self.rest.movies = [self.voyage(copied(7, self.lay("films/Great Voyage (2010)/third.mkv", b"x"), 1))]
        self.refused("bin_changed")
        self.rest.movies = [self.voyage()]
        self.rest.playing = [{"ratingKey": "101", "title": "Great Voyage"}]
        self.refused("bin_plays")

    def test_the_other_one_cannot_be_read(self):
        for data in (movie(110, LARGE, empty=True), movie(80, LARGE), b"<html>" * (LARGE // 6)):
            with open(self.best, "r+b") as f:
                f.write(data)
            self.refused("bin_unread")
        os.remove(self.best)
        self.refused("bin_changed")

    def test_the_file_is_another_one(self):
        os.utime(self.extra)
        self.refused("bin_changed")
        os.utime(self.extra, (1_767_000_000, 1_767_000_000))
        os.link(self.extra, f"{self.folder}/second name.mkv")
        self.refused("bin_names")
        os.remove(f"{self.folder}/second name.mkv")
        os.rename(self.extra, self.extra + ".old")
        self.lay("films/Great Voyage (2010)/Great.Voyage.2010.720p-GRP.mkv", movie(110, LESS))
        self.refused("bin_changed")

    def test_the_bin_would_empty_itself(self):
        with mock.patch.object(self.house, "answer", lambda method, path, query, body, old=self.house.answer: {"recycleBin": f"{self.folder}/films"} if path.endswith("config/mediamanagement") else old(method, path, query, body)):
            self.refused("bin_failed")

    def test_the_disk_does_not_do_it(self):
        """In the middle of it, with the film moved already: it goes back, and nothing is left of it in the bin."""
        link, done = os.link, []

        def second(old, new, **more):
            done.append(new)
            if len(done) == 2:
                raise OSError(28, "full")
            return link(old, new, **more)
        for code, error in (("bin_failed", 28), ("bin_rights", 13)):
            done.clear()
            with mock.patch.object(os, "link", second if error == 28 else mock.Mock(side_effect=OSError(13, "no"))), mock.patch.object(os, "rename", side_effect=OSError(error, "no")):
                before = {k: v for k, v in self.files().items() if not k.endswith(".plexignore")}
                self.assertEqual(self.move(409)["error"], code)
            self.assertEqual(({k: v for k, v in self.files().items() if not k.endswith(".plexignore")}, self.get("bin")["count"], os.listdir(f"{self.folder}/films/{copies.BIN}")), (before, 0, [".plexignore"]))
        with mock.patch.object(store, "write", side_effect=OSError(28, "full")):
            self.assertEqual(self.move(409)["error"], "bin_book")

    def test_what_the_page_says_before(self):
        g, v = self.desk.copies.judged()[0], {**self.desk.copies.judged()[0]["rows"][1]}
        can = self.desk.bins.can
        self.assertEqual(can(g, v), "")
        for change, code in (({"known": None}, "bin_known"), ({"known": True}, "bin_known"), ({"files": [["a", 1], ["b", 1]]}, "bin_parts"), ({"names": 2}, "bin_names"), ({"others": 1}, "bin_names"), ({"held": True}, "bin_held"), ({"held": None}, "bin_unasked"), ({"there": None}, "bin_rights"), ({"spot": ""}, "bin_rights")):
            self.assertEqual(can(g, {**v, **change}), code, change)
        with mock.patch.object(os, "access", return_value=False):
            self.assertEqual(can(g, v), "bin_rights")
            self.assertEqual([(s["path"], s["read"], s["write"]) for s in self.get("settings")["shelves"]], [(f"{self.folder}/films/Great Voyage (2010)", False, False), (f"{self.folder}/series/A Show/Season 1", False, False)])

    def test_a_section_that_is_switched_off(self):
        n = self.move()["id"]
        self.desk.settings["sections"]["films"] = False
        self.assertEqual((self.get("bin")["count"], self.get("space")["binned"], self.get("settings")["shelves"] != []), (0, [0, 0], True))
        for act, more in (("back", {}), ("delete", {"size": LESS, "confirm": True})):
            self.assertEqual(self.post(f"bin/{act}", {"id": n, **more}, 409)["error"], "gone")
        self.desk.settings["sections"]["films"] = True
        self.post("bin/back", {"id": n})

    # ---- an end in the middle

    def test_an_end_in_the_middle(self):
        """Whatever the desk was doing, afterwards each file is at one of the two places and the book says at which."""
        n = self.move()["id"]
        row = self.desk.bins.rows[n]
        film, text = row["files"]

        def put(one, where):
            """One file at its old place, in the bin, at both or at none."""
            for path in (one["from"], one["to"]):
                if os.path.exists(path):
                    os.replace(path, self.folder + "/aside")
            for path in {"old": [one["from"]], "bin": [one["to"]], "both": [one["from"], one["to"]], "none": []}[where]:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                os.link(self.folder + "/aside", path)
            os.replace(self.folder + "/aside", self.folder + "/kept" + one["to"].rpartition(".")[2])

        def get(one):
            os.makedirs(os.path.dirname(one["to"]), exist_ok=True)
            for path in (one["from"], one["to"]):
                if os.path.exists(path):
                    os.remove(path)
            os.link(self.folder + "/kept" + one["to"].rpartition(".")[2], one["to"])
        for state, places, film_at, text_at in (("begins", ("old", "old"), "old", "old"), ("begins", ("both", "old"), "old", "old"), ("begins", ("bin", "old"), "bin", "old"), ("begins", ("bin", "both"), "bin", "old"), ("begins", ("bin", "bin"), "bin", "bin"),
                                                ("back", ("bin", "bin"), "bin", "bin"), ("back", ("both", "bin"), "old", "old"), ("back", ("old", "bin"), "old", "old"), ("back", ("old", "old"), "old", "old"),
                                                ("goes", ("bin", "bin"), "bin", "bin"), ("goes", ("bin", "none"), "bin", "none"), ("goes", ("none", "none"), "none", "none")):
            with self.subTest(state, places=places):
                put(film, places[0])
                put(text, places[1])
                store.write(self.desk.bins.path, json.dumps({"format": store.FORMAT, "last": 1, "gone": {}, "rows": {n: {**row, "state": state}}}))
                rows = self.books().rows
                self.assertEqual([(os.path.exists(f["from"]), os.path.exists(f["to"])) for f in (film, text)], [{"old": (True, False), "bin": (False, True), "none": (False, False)}[at] for at in (film_at, text_at)])
                self.assertEqual([r["state"] for r in rows.values()], ["in"] if film_at == "bin" else [])
                self.assertEqual(store.read_json(self.desk.bins.path)["rows"].keys(), rows.keys())
                get(film)
                get(text)

    def test_a_disk_that_is_not_there(self):
        """Nobody can tell then, so nothing is forgotten and nothing is done."""
        n = self.move()["id"]
        row = self.desk.bins.rows[n]
        store.write(self.desk.bins.path, json.dumps({"format": store.FORMAT, "last": 1, "gone": {}, "rows": {n: {**row, "state": "back"}}}))
        os.rename(f"{self.folder}/films", f"{self.folder}/unplugged")
        self.assertEqual(self.books().rows[n]["state"], "back")
        self.assertEqual((self.get("bin")["rows"][0]["state"], self.post("bin/back", {"id": n}, 409)["error"]), ("back", "bin_away"))
        os.rename(f"{self.folder}/unplugged", f"{self.folder}/films")
        self.post("bin/back", {"id": n})
        self.assertTrue(os.path.exists(self.extra))

    def test_a_book_that_cannot_be_read(self):
        n = self.move()["id"]
        with mock.patch.object(store, "read", side_effect=PermissionError("no")):
            self.assertTrue(self.books().blind)
        self.assertTrue(self.get("bin")["blind"])
        self.assertEqual(self.post("bin/move", {"key": self.group("series")["key"], "path": self.less}, 409)["error"], "bin_book")
        self.assertEqual(self.books().page({"films"})["count"], 1)
        row = store.read_json(self.desk.bins.path)["rows"][n]
        for broken in ({**row, "state": "what"}, {**row, "files": []}, {**row, "box": self.folder}, {**row, "files": [{**row["files"][0], "to": row["box"] + "/../../film.mkv"}]}, {**row, "size": "1"}, 7):
            store.write(self.desk.bins.path, json.dumps({"format": store.FORMAT, "last": 1, "gone": {}, "rows": {n: broken}}))
            self.assertEqual((self.books().rows, self.desk.bins.strange), ({}, {n: broken}))
            self.desk.bins._save()
            self.assertEqual(store.read_json(self.desk.bins.path)["rows"], {n: broken})   # another version may understand it


class Places(unittest.TestCase):
    def test_where_the_bin_is(self):
        """On a Synology in the shared folder, whatever is below it, since nothing can be renamed from one into another."""
        with mock.patch.object(os.path, "realpath", lambda path: path):
            for path, home in (("/volume1/movies/A Film (2010)/film.mkv", "/volume1/movies"), ("/volume2/tv show download/A Show/Season 1/x.mkv", "/volume2/tv show download"), ("/volumeUSB1/usbshare/film.mkv", "/volumeUSB1/usbshare"), ("/volume1/Download/complete/A Film/film.mkv", "/volume1/Download")):
                self.assertEqual(bins.top(path), home)

    def test_what_belongs_to_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        place = folder.name.replace("\\", "/")
        for name in ("film.mkv", "film.en.srt", "film.nfo", "film-poster.jpg", "film.part2.mkv", "film.part2.srt", "filmed.srt", "poster.jpg", "film.txt", "film.exe", "other.mkv", "other.srt"):
            with open(os.path.join(place, name), "w"):
                pass
        self.assertEqual([os.path.basename(p) for p in bins.beside(f"{place}/film.mkv")], ["film-poster.jpg", "film.en.srt", "film.nfo"])


if __name__ == "__main__":
    unittest.main()
