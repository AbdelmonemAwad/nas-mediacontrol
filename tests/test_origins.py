# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Where the files came from: what is taken out of a history and what never is, that a reading goes on where it stopped and
counts nothing twice, that nothing is guessed, and what each site is told to have brought."""
import contextlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from library_check import sources
from mediacontrol import look, origins, rooms, store, threats, web
from mediacontrol.desk import Desk, Refused
from mediacontrol.origins import HOUR, OPEN, Memory, Sources, fact, page_of
from mediacontrol.wire import Silent
from tests import library, transmission
from tests.histories import START, History, hashed, stamp
from tests.library import GB, line, waits
from tests.transmission import KEY, PRIVATE, torrent

DAY = 86400
NOW = START + 30 * DAY


class Facts(unittest.TestCase):
    def test_what_is_taken_out_of_an_entry(self):
        h = History()
        h.grabbed(1, "Some.Film.2019-GRP")
        h.came(1, 10, "Some.Film.2019-GRP", size=8 * GB)
        h.left("Some.Film.2019-OLD", why="MissingFromDisk")
        h.failed(2, "Other.Film-GRP")
        self.assertIsNone(fact(h.other("x")))
        told = [fact(e) for e in h[:4]]
        self.assertEqual(told[0], {"id": 1, "at": START + 60, "what": "asked", "load": hashed(1), "by": "Example", "page": "https://example.org/torrents/1", "site": "example.org", "group": "GRP", "kind": "torrent"})
        self.assertEqual(told[1], {"id": 2, "at": START + 120, "what": "came", "load": hashed(1), "file": 10, "of": 1, "piece": 1, "name": "Some.Film.2019-GRP", "size": 8 * GB, "group": "GRP", "client": "Transmission"})
        self.assertEqual(told[2], {"id": 3, "at": START + 180, "what": "left", "piece": 1, "name": "Some.Film.2019-OLD.mkv", "why": "missing"})
        self.assertEqual(told[3], {"id": 4, "at": START + 240, "what": "failed", "load": hashed(2)})
        self.assertNotIn(KEY, json.dumps(told))
        h.left("x")["sourceTitle"] = f"https://example.org/dl/film.mkv?passkey={KEY}"   # an address that stands where a name should
        self.assertEqual(fact(h[-1])["name"], "…")

    def test_an_entry_of_another_shape(self):
        for entry in ({}, {"id": "x", "eventType": "grabbed"}, {"id": 1, "eventType": "grabbed"}, {"id": 1, "eventType": "grabbed", "data": [], "date": 5}, {"id": 1, "eventType": "downloadFolderImported", "data": {"fileId": "ten"}, "movieId": None}, {"id": 1, "eventType": ["grabbed"]}, {"id": 1, "eventType": "movieFileDeleted", "data": {"reason": None}}):
            told = fact(entry)
            if told:
                Memory().take(told)

    def test_a_date_that_was_never_set(self):
        self.assertEqual([origins.when(text) for text in ("0001-01-01T00:00:00Z", "1970-01-01T00:01:00Z", "x", None)], [0, 60, 0, 0])

    def test_the_page_of_a_release(self):
        """Without what stands behind it and without a login. A path that may have a key in it is no page to tell of."""
        for address, page, site in (("https://example.org/torrents/12345", "https://example.org/torrents/12345", "example.org"), (f"https://www.example.org/t/the-film-of-the-year-2019-1080p?authkey={KEY}#x", "https://www.example.org/t/the-film-of-the-year-2019-1080p", "example.org"),
                                    (f"https://user:{KEY}@example.org/t/1", "https://example.org/t/1", "example.org"), (f"https://example.org/rss/{KEY}", "", "example.org"), ("https://example.org/rss/short", "", "example.org"), ("https://example.org/t/1;key=abc", "", "example.org"),
                                    ("https://example.org/t/a1b2c3d4e5f6a7b8", "", "example.org"), ("https://example.org/t/%61%31b2c3d4e5f6a7b8", "", "example.org"), ("https://example.org/t/01234567-89ab-cdef-0123-456789abcdef", "", "example.org"), ("https://example.org/passkey/abc", "", "example.org"),
                                    ("https://example.org:8443/t/1", "https://example.org:8443/t/1", "example.org"), ("http://192.0.2.5:9696/1/download", "", ""), ("http://prowlarr:9696/x", "", ""), ("http://nas.local/x", "", ""), ("http://[2001:db8::1]/x", "", ""),
                                    ("javascript:alert(1)", "", ""), ("magnet:?xt=urn:btih:00", "", ""), ("https://example.org/a b", "", "example.org"), ("https://exa\"mple.org/", "", ""), ("https://example.org:port/", "", ""), ("", "", ""), (None, "", ""), (5, "", ""),
                                    (f"https://{'0a1b2c3d' * 4}.example.org/torrents/71?x=1", "", "example.org"), ("https://t-sfjguqnbgdmlpqrstuvwxyz.example.org/torrents/71", "", "example.org"), ("https://www.averyveryverylongnameofasite.org/t/1", "https://www.averyveryverylongnameofasite.org/t/1", "averyveryverylongnameofasite.org"),
                                    ("https://example.org/torrents/12/sfJgUNgdMl-EGO7d9GtjIqSMzE-m4BLV", "", "example.org"), ("https://example.org/t/aB3dE9_xY-", "", "example.org"),
                                    ("https://example.org/t/%2561%2531b2c3d4e5f6a7b8", "", "example.org"), ("https://example.org/t/%25252561", "", "example.org"), ("https://example.org/t/a1B2-c3D4-e5F6-g7H8", "", "example.org"), ("https://example.org/t/x9k2-7pq4-m3n8", "", "example.org"),
                                    ("https://example.org/t/Night.Fear.2019.2160p.HDR10.DV.DDP5.1.x265.10bit-GRP", "https://example.org/t/Night.Fear.2019.2160p.HDR10.DV.DDP5.1.x265.10bit-GRP", "example.org"), ("https://example.org/t/the-2nd-part-of-it-cd1-cd2-cd3", "https://example.org/t/the-2nd-part-of-it-cd1-cd2-cd3", "example.org"),
                                    ("https://example.org/t/A.Show.S01E02E03.1080p.BluRay.TrueHD7.1.HDR10Plus.x264-GRP", "https://example.org/t/A.Show.S01E02E03.1080p.BluRay.TrueHD7.1.HDR10Plus.x264-GRP", "example.org")):
            with self.subTest(address=address):
                self.assertEqual((page_of(address), origins.site_in(address)), (page, site))


def seen(site, private=True, page="", labels=(), spot="/downloads/x") -> list:
    """What a torrent says of itself, as the program is told it."""
    return [site, private, page, list(labels), spot]


class Place(unittest.TestCase):
    """A desk with a Radarr and a Sonarr that have a history each. The library has the films 1 to 4, of which the files are 10,
    20 and 30, and a series 3 with the files 77 to 79."""

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.now, self.houses, self.said = NOW, {}, []
        self.desk = Desk(place.name, clock=lambda: self.now)
        for server in ("radarr", "sonarr"):
            self.houses[server] = library.House()
            self.houses[server].history = History(server)
            self.door(server)
        self.films, self.shows = (self.houses[s].history for s in ("radarr", "sonarr"))
        self.houses["radarr"].films = {n: f for n, f in self.houses["radarr"].films.items() if n < 5}
        self.houses["sonarr"].files["episodefile"] = {n: library.file_of(n) for n in (77, 78, 79)}
        self.asked, get = [], sources.get
        for patch in (mock.patch.object(origins, "PAUSE", 0), mock.patch.object(sources, "PAUSE", 0), mock.patch.object(origins, "get", lambda env, name, path, *more: self.asked.append(path) or get(env, name, path, *more))):
            patch.start()
            self.addCleanup(patch.stop)
        self.library()

    def door(self, server):
        """An address for it, another one each time."""
        door, url = library.start(self.houses[server])
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.desk.set_server(server, url, library.KEY)

    def library(self, taken=None):
        """What the library has, read anew."""
        table = look.look(self.desk.surroundings(("radarr", "sonarr")), lambda line: None)
        self.desk.shelf.stamp = None
        store.write_json(self.desk.shelf.path, {**table, "taken": taken or self.now})

    def read(self, server="radarr", torrents=None, veiled=()):
        origins.read_on(self.desk.surroundings((server,)), self.desk.data, server, torrents, self.said.append, self.now, veiled)
        self.desk.origins.stamp = None   # two writings within a moment can look the same
        return self.desk.origins.book()

    def of(self, file, server="radarr", of=None):
        return self.desk.origins.of_file(server, file, of)

    def files(self) -> str:
        """Everything that lies in the folder of the desk but the settings with its keys."""
        out = []
        for folder, _, names in os.walk(self.desk.data):
            for name in names:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    out.append(f.read())
        return "\n".join(out)


class Reading(Place):
    def test_everything_about_one_file(self):
        self.films.grabbed(1, "Some.Film.2019.1080p-GRP")
        self.films.came(1, 10, "Some.Film.2019.1080p-GRP")
        self.read()
        self.assertEqual(self.of(10), {**line(site="example.org", kind="torrent", group="GRP", when=START + 120, page="https://example.org/torrents/1"), "release": "Some.Film.2019.1080p-GRP", "client": "Transmission", "download": hashed(1), "before": None})

    def test_what_it_replaced_and_why(self):
        self.films.grabbed(1, "Film.720p-OLD", by="Another", site="example.net")
        self.films.came(1, 9, "Film.720p-OLD")
        self.films.grabbed(2, "Film.1080p-NEW")
        self.films.left("Film.720p-OLD")
        self.films.came(2, 10, "Film.1080p-NEW")
        self.films.came(3, 18, "Second-A", of=2)
        self.films.left("Second-A", of=2, why="Manual")
        self.films.came(4, 20, "Second-B", of=2)
        book = self.read()
        self.assertEqual(self.of(10)["before"], {"name": "Film.720p-OLD.mkv", "why": "better", "site": "example.net", "when": START + 240})
        self.assertEqual((self.of(20)["before"]["name"], self.of(20)["before"]["why"], self.of(20)["before"]["site"]), ("Second-A.mkv", "hand", ""))
        rows, _ = book.tally(["radarr"])
        self.assertEqual({s: (r["all"], r["came"], r["files"], r["has"], r["replaced"], r["removed"]) for s, r in rows.items()}, {"example.net": (1, 1, 1, 0, 1, 0), "example.org": (1, 1, 1, 1, 0, 0), "": (2, 2, 2, 1, 0, 1)})

    def test_the_end_of_a_file_that_nobody_wrote_down(self):
        """There is one file for each film, so the one that came later took its place."""
        self.films.grabbed(1, "Film-A")
        self.films.came(1, 9, "Film-A")
        self.films.came(2, 10, "Film-B")
        rows, _ = self.read().tally(["radarr"])
        self.assertEqual((rows["example.org"]["replaced"], self.of(10)["before"]["name"]), (1, "Film-A"))

    def test_a_season_in_one_download(self):
        """It is one download with three files, and a file with two episodes is one file."""
        self.shows.grabbed(5, "A.Show.S01-GRP", of=3)
        for piece, file in ((31, 77), (32, 77), (33, 78), (34, 79)):
            self.shows.came(5, file, f"A.Show.S01E{piece - 30:02}-GRP", of=3, piece=piece)
        rows, _ = self.read("sonarr").tally(["sonarr"])
        self.assertEqual({k: rows["example.org"][k] for k in ("all", "came", "files", "has")}, {"all": 1, "came": 1, "files": 3, "has": 3})
        self.assertEqual((self.of(77, "sonarr")["release"], self.of(79, "sonarr", 3)["download"]), ("A.Show.S01E01-GRP", hashed(5)))
        self.shows.left("A.Show.S01E01-GRP", of=3, piece=31)
        self.shows.left("A.Show.S01E01-GRP", of=3, piece=32)
        self.shows.came(6, 80, "A.Show.S01E01.2160p-GRP", of=3, piece=31)
        del self.houses["sonarr"].files["episodefile"][77]
        self.houses["sonarr"].files["episodefile"][80] = library.file_of(80)
        self.now += DAY
        self.library()
        rows, _ = self.read("sonarr").tally(["sonarr"])
        self.assertEqual((rows["example.org"]["has"], rows["example.org"]["replaced"], self.of(80, "sonarr")["before"]["name"], self.of(77, "sonarr")["why"]), (2, 1, "A.Show.S01E01-GRP.mkv", "before"))

    def test_what_nobody_knows_is_said_to_be_so(self):
        self.assertEqual(self.of(10)["why"], "unread")
        self.films.came(None, 20, "Put.There.By.Hand-XYZ", of=2)
        self.films.came(3, 30, "Handed.Over-GRP", of=3)
        self.read()
        blank = {**line(), "release": "", "client": "", "download": "", "before": None}
        self.assertEqual(self.of(10), {**blank, "why": "before"})
        self.assertEqual(self.of(20), {**blank, "release": "Put.There.By.Hand-XYZ", "group": "XYZ", "when": START + 60, "why": "by_hand"})
        self.assertEqual(self.of(30), {**blank, "release": "Handed.Over-GRP", "group": "GRP", "when": START + 120, "client": "Transmission", "download": hashed(3), "why": "no_site"})
        self.assertEqual((self.of(30, of=3)["why"], self.of(30, of=4)), ("no_site", {**blank, "why": "before"}))   # a number that stands for the file of another film says nothing of this one

    def test_one_that_was_handed_over_is_known_by_its_torrent(self):
        self.films.came(3, 30, "Handed.Over-GRP", of=3)
        self.films.came(4, 20, "Handed.Over.Too-GRP", of=2)
        self.read(torrents={hashed(3): seen("example.org"), hashed(4): seen("example.net", False, "https://www.example.com/t/4")})
        self.assertEqual({k: self.of(30)[k] for k in ("site", "private", "guarded", "kind", "known", "page", "why")}, {"site": "example.org", "private": True, "guarded": True, "kind": "torrent", "known": True, "page": "", "why": ""})
        self.assertEqual({k: self.of(20)[k] for k in ("site", "private", "guarded", "page")}, {"site": "example.com", "private": False, "guarded": False, "page": "https://www.example.com/t/4"})
        self.now += DAY   # the torrents are gone by then, and what was learnt of them stays
        self.library()
        self.read(torrents={})
        self.assertEqual((self.of(30)["site"], self.of(30)["private"], self.of(20)["page"]), ("example.org", True, "https://www.example.com/t/4"))

    def test_one_name_for_one_site(self):
        """An indexer whose pages all lead to one site is that site, also where an entry has no page. One that passes on what it
        found at many keeps its own name, and a page at home is none."""
        self.films.grabbed(1, "A-GRP", by="Example (Prowlarr)")
        self.films.grabbed(2, "B-GRP", by="Example (Jackett)", page="")
        self.films.grabbed(3, "C-GRP", by="Many", site="example.net")
        self.films.grabbed(4, "D-GRP", by="Many", site="example.com")
        self.films.grabbed(5, "E-GRP", by="Many", page="http://192.0.2.7:9696/3/api?apikey=" + KEY)
        self.films.grabbed(6, "F-GRP", by="Private one", page="")
        self.films.grabbed(7, "G-GRP", by="Private one", page="")
        book = self.read(torrents={hashed(6): seen("example.edu")})
        self.assertEqual({s: r["all"] for s, r in book.tally(["radarr"])[0].items()}, {"example.org": 2, "example.net": 1, "example.com": 1, "Many": 1, "example.edu": 2})
        self.assertEqual(book.line("radarr", "", None, "Example (Prowlarr)", "torrent")["site"], "example.org")
        self.assertEqual({k: book.line("radarr", hashed(7))[k] for k in ("private", "guarded", "known")}, {"private": True, "guarded": True, "known": False})   # another one from there was seen to be private

    def test_an_indexer_of_which_little_was_seen(self):
        """One or two pages are no reason to doubt what a torrent says of its tracker, and one download counts once, however
        many entries a season has and however often its torrent is seen."""
        for piece in range(31, 36):
            self.shows.grabbed(1, "A.Show.S01-GRP", of=3, piece=piece, by="Many", site="example.net")
        self.shows.grabbed(2, "A.Show.S02-GRP", of=3, by="Many", page="")
        self.shows.grabbed(3, "A.Show.S03-GRP", of=3, by="Private one", page="")
        torrents = {hashed(2): seen("example.com", False), hashed(3): seen("example.edu")}
        for _ in range(4):
            book = self.read("sonarr", torrents)
        self.assertEqual([book.line("sonarr", hashed(2))["site"], book.line("sonarr", "", None, "Many")["site"], book.line("sonarr", "", {"site": "example.com", "private": False, "guarded": False}, "Many")["site"]], ["example.com", "example.net", "example.com"])
        self.assertEqual(store.read_json(self.desk.origins.path)["servers"]["sonarr"]["indexers"], {"Many": {"example.net": 1}, "Private one": {"example.edu": 1}})
        for n in (4, 5):
            self.shows.grabbed(n, f"A.Show.S0{n}-GRP", of=3, by="Many", site="example.net")
        book = self.read("sonarr", torrents)
        self.assertEqual((book.line("sonarr", hashed(2))["site"], {s: r["all"] for s, r in book.tally(["sonarr"])[0].items()}), ("example.net", {"example.net": 4, "example.edu": 1}))

    def test_one_name_of_an_indexer_in_two_servers(self):
        """What the history of one server says of an indexer is not true of that of the other, and where the other one is not
        shown the site that only it knows is not named either."""
        for n in (1, 2, 3):
            self.films.grabbed(n, f"Film.{n}-GRP", by="Many", site="films-site.example")
            self.films.grabbed(n + 3, f"Film.{n + 3}-GRP", by="Many", page="")
            self.shows.grabbed(n + 10, f"A.Show.S0{n}-GRP", of=3, by="Many", site="series-site.example")
        self.films.came(4, 10, "Film.4-GRP")
        self.read()
        self.assertEqual(self.of(10)["site"], "films-site.example")
        book = self.read("sonarr")
        self.assertEqual((self.of(10)["site"], book.line("sonarr", "", None, "Many")["site"], book.line("", hashed(5))["site"]), ("films-site.example", "series-site.example", "films-site.example"))
        self.assertEqual(book.line("", "", None, "Many")["site"], "Many")   # of nobody knows which server: the two do not agree
        self.desk.settings["sections"] = {"films": True, "series": False}
        page = rooms.origins(self.desk, self.now)
        self.assertEqual([r["site"] for r in page["rows"]], ["films-site.example"])
        self.assertNotIn("series-site", json.dumps(page))

    def test_another_file_in_the_same_place(self):
        """The number stayed and the size is another one: where that file is from nobody wrote down."""
        self.films.grabbed(1, "A-GRP")
        self.films.came(1, 10, "A-GRP", size=8 * GB)
        self.films.came(2, 20, "B-GRP", of=2)
        self.read()
        self.assertEqual([self.desk.origins.of_file("radarr", 10, size=size)["why"] for size in (0, 8 * GB, 8 * GB - 1)], ["", "", "other_file"])
        self.assertEqual(self.desk.origins.of_file("radarr", 10, size=5), {**line(why="other_file"), "release": "", "client": "", "download": "", "before": None})
        self.assertEqual(self.desk.origins.of_file("radarr", 20, size=5)["release"], "B-GRP")   # nobody knows how large it was
    def test_the_torrent_that_is_there_says_whether_it_is_guarded(self):
        self.films.grabbed(1, "A-GRP")
        book = self.read()
        row = {"site": "example.net", "private": False, "guarded": True, "added": 5}
        self.assertEqual({k: book.line("radarr", hashed(1).lower(), row)[k] for k in ("site", "private", "guarded", "known", "when")}, {"site": "example.org", "private": False, "guarded": True, "known": True, "when": START + 60})
        self.assertEqual(book.line("", "", row), line(site="example.net", guarded=True, known=True, kind="torrent", when=5))
        self.desk.settings["guard"]["more"] = ["example.org"]
        self.assertEqual([self.desk.origins.book().line("radarr", hashed(1))[k] for k in ("private", "guarded", "known")], [False, True, False])

    def test_only_what_came_since(self):
        self.films.grabbed(1, "A-GRP")
        self.films.came(1, 10, "A-GRP")
        self.read()
        self.assertEqual(self.asked, ["history?page=1&pageSize=1000&sortKey=date&sortDirection=descending", f"history/since?date={stamp(START + 120 - HOUR)}"])
        self.films.grabbed(2, "B-GRP", of=2)
        self.films.came(2, 20, "B-GRP", of=2)
        for _ in range(3):   # the hour before is asked for again each time, and counts once
            self.asked.clear()
            self.now += DAY
            self.library()
            book = self.read()
            self.assertEqual([a.partition("?")[0] for a in self.asked], ["history/since"])
            self.assertEqual({k: book.tally(["radarr"])[0]["example.org"][k] for k in ("all", "came", "files", "has")}, {"all": 2, "came": 2, "files": 2, "has": 2})

    def test_a_copy_of_the_database_that_was_put_back(self):
        """Its entries begin again with lower numbers, and the numbers of the files are others as well."""
        for n in range(1, 6):
            self.films.other("x")
        self.films.grabbed(1, "A-GRP")
        self.films.came(1, 10, "A-GRP")
        self.read()
        self.houses["radarr"].history = other = History(at=START + DAY)
        other.grabbed(2, "B-GRP", site="example.net")
        other.came(2, 10, "B-GRP")
        self.now += 2 * DAY
        self.library()
        self.read()
        self.assertEqual((self.of(10)["release"], self.of(10)["site"], list(self.desk.origins.book().tally(["radarr"])[0])), ("B-GRP", "example.net", ["example.net"]))

    def test_another_address_is_another_server(self):
        self.films.came(1, 10, "A-GRP")
        self.shows.came(2, 77, "B-GRP", of=3)
        self.read()
        self.read("sonarr")
        self.door("radarr")
        self.assertEqual((self.of(10)["why"], self.of(77, "sonarr")["release"]), ("unread", "B-GRP"))
        self.asked.clear()
        self.read()
        self.assertEqual((self.of(10)["release"], self.of(77, "sonarr")["release"], self.asked[0].partition("?")[0]), ("A-GRP", "B-GRP", "history"))

    def test_an_empty_history(self):
        self.read()
        self.assertEqual((self.of(10)["why"], self.desk.origins.state(["radarr"])[0]["since"], os.path.exists(self.desk._path("origins"))), ("before", None, False))
        self.films.came(1, 10, "A-GRP")
        self.assertEqual(self.read().of_file("radarr", 10)["release"], "A-GRP")

    def test_a_damaged_file_is_no_error(self):
        self.films.came(1, 10, "A-GRP")
        whole = self.read() and store.read_json(self.desk.origins.path)
        mine = whole["servers"]["radarr"]
        link = [[*mine["loads"][hashed(1)]]]
        link[0][2] = "javascript:alert(1)"
        tables = ["{", [], {}, {"format": 99, "servers": {}}, {"format": origins.FORMAT, "servers": []}]
        load, file = mine["loads"][hashed(1)], mine["files"]["10"]

        def but(row, columns, name, value):
            return [value if k == name else v for k, v in zip(columns, row)]
        for one in (None, {**mine, "files": {"10": [1]}}, {**mine, "loads": {"A": 5}}, {**mine, "loads": {"A": link[0]}}, {**mine, "last": ["x", 1]}, {**mine, "last": [1]}, {**mine, "first": None}, {**mine, "at": float("inf")}, {**mine, "before": {"5": ["a"]}}, {**mine, "before": {"5": None}},
                    {**mine, "counts": {"a": {"loads": "3"}}}, {**mine, "counts": {"a": {"other": 3}}}, {**mine, "indexers": {"a": ["b"]}}, {**mine, "indexers": {"a": {"b": None}}}, *({**mine, "loads": {hashed(1): but(load, origins.LOAD, k, v)}} for k, v in (("last", None), ("came", "1"), ("site", 5), ("labels", [1]), ("private", "no"))),
                    *({**mine, "files": {"10": but(file, origins.FILE, k, v)}} for k, v in (("old", ["a"]), ("pieces", ["1"]), ("at", 1e999), ("size", None)))):
            tables.append({"format": origins.FORMAT, "servers": {"radarr": one}})
        for table in tables:
            with self.subTest(table=str(table)[:90]):
                store.write(self.desk.origins.path, table if isinstance(table, str) else json.dumps(table))
                self.desk.origins.stamp = None
                store.write(self.desk.origins.path, table if isinstance(table, str) else json.dumps(table))
                self.read()   # the program finds it as it is, when the desk has not looked at it before
                self.assertEqual(self.of(10)["release"], "A-GRP")
                store.write(self.desk.origins.path, table if isinstance(table, str) else json.dumps(table))
                self.desk.origins.stamp = None
                self.assertEqual((self.of(10)["why"], self.desk.notes), ("unread", []))
                self.assertEqual(rooms.origins(self.desk, self.now)["rows"], [])
                self.read()
                self.assertEqual(self.of(10)["release"], "A-GRP")
        os.remove(self.desk.origins.path)
        os.mkdir(self.desk.origins.path)   # as good as a file that cannot be opened
        other = Desk(self.desk.data)
        self.assertEqual((other.notes, other.origins.of_file("radarr", 10)["why"], rooms.origins(self.desk, self.now)["rows"]), ([], "unread", []))


class Stops(Place):
    """A first reading that ends in between goes on where it was."""

    def setUp(self):
        super().setUp()
        size = mock.patch.object(origins, "SIZE", 10)
        size.start()
        self.addCleanup(size.stop)
        for n in range(1, 21):   # sixty entries, and each of the three films has many files one after the other
            self.films.grabbed(n, f"Film.{n}-GRP", of=n % 3 + 1, site=f"{'abc'[n % 3]}.example")
            if n > 3:
                self.films.left(f"Film.{n - 3}-GRP", of=n % 3 + 1)
            else:
                self.films.other("x")
            self.films.came(n, {19: 20, 20: 30, 18: 10}.get(n, 100 + n), f"Film.{n}-GRP", of=n % 3 + 1)

    def result(self):
        """What is known in the end, without when it was read."""
        table = store.read_json(self.desk.origins.path)["servers"]["radarr"]
        return {k: table[k] for k in ("last", "first", "loads", "files", "before", "counts", "indexers")}

    def broken(self, after):
        """The server dies after so many answers."""
        get = origins.get
        left = iter(range(after))

        def asked(*args):
            if next(left, None) is None:
                raise SystemExit("RADARR_URL answered 500")
            return get(*args)
        return mock.patch.object(origins, "get", asked)

    def test_it_ends_after_any_answer(self):
        self.read()
        whole = self.result()
        self.assertEqual((len(self.asked), len(whole["files"]), len(whole["loads"])), (7, 3, 20))
        self.assertEqual([self.of(n)["release"] for n in (10, 20, 30)], ["Film.18-GRP", "Film.19-GRP", "Film.20-GRP"])
        for after in range(7):
            os.remove(self.desk.origins.path)
            self.asked.clear()
            with self.broken(after), self.assertRaises(SystemExit):
                self.read()
            self.assertEqual(len(origins._parts_of(self.desk.data, "radarr")), min(after, 6))
            self.assertFalse(os.path.exists(self.desk.origins.path))
            self.read()
            self.assertEqual((self.result(), len(self.asked)), (whole, 7), after)   # and nothing was asked for twice
            self.assertEqual(origins._parts_of(self.desk.data, "radarr"), [])

    def test_the_program_is_killed_while_it_writes(self):
        self.read()
        whole = self.result()
        os.remove(self.desk.origins.path)
        write, calls = store.write, iter(range(4))

        def killed(path, data, *more):
            if next(calls, None) is None:
                with open(path + ".new", "w") as f:   # as far as it came
                    f.write(data[:50])
                raise KeyboardInterrupt
            return write(path, data, *more)
        with mock.patch.object(store, "write", killed), self.assertRaises(KeyboardInterrupt):
            self.read()
        self.read()
        self.assertEqual(self.result(), whole)

    def test_others_come_and_go_while_it_rests(self):
        """Newer entries push the others back, and where a film was deleted they move up. Nothing is missed and nothing counts twice."""
        for gone, new in ((0, 7), (0, 25), (3, 0), (14, 0), (12, 5), (5, 12)):
            with self.subTest(gone=gone, new=new):
                whole = [*self.films]
                with self.broken(3), self.assertRaises(SystemExit):
                    self.read()
                del self.films[len(self.films) - 5 - gone:len(self.films) - 5]   # of those that were read already
                for n in range(new):
                    self.films.failed(1000 + n, "Later-GRP")
                self.read()
                rows, _ = self.desk.origins.book().tally(["radarr"])
                self.assertEqual((sum(r["all"] for s, r in rows.items() if s), sum(r["files"] for s, r in rows.items() if s), rows.get("", {"all": 0})["all"]), (20, 20, new))
                self.films[:] = whole
                self.films.last, self.films.at = whole[-1]["id"], START + 60 * len(whole)
                os.remove(self.desk.origins.path)

    def test_a_server_that_gives_less_than_it_is_asked_for(self):
        self.read()
        whole = self.result()
        os.remove(self.desk.origins.path)
        get = origins.get
        with mock.patch.object(origins, "get", lambda env, name, path: get(env, name, path.replace("pageSize=10&", "pageSize=7&"))):
            self.read()
        self.assertEqual(self.result(), whole)

    def test_a_part_that_is_damaged(self):
        for path, what in ((0, "{"), (-1, "{"), (1, '{"format": 1}'), (-1, '{"format": 0}')):
            with self.broken(3), self.assertRaises(SystemExit):
                self.read()
            store.write(origins._parts_of(self.desk.data, "radarr")[path], what)
            for _ in range(2):   # where it is seen only at the end, the next reading begins anew
                with contextlib.suppress(SystemExit):
                    self.read()
            self.assertEqual(self.of(10)["release"], "Film.18-GRP")
            os.remove(self.desk.origins.path)


class Forgetting(Place):
    def test_what_is_no_longer_in_the_library(self):
        """The file is forgotten, what its site brought is not, and after a while only the numbers are left."""
        self.films.grabbed(1, "A-GRP")
        self.films.came(1, 10, "A-GRP")
        self.films.grabbed(2, "B-GRP", of=2)
        self.films.failed(2, "B-GRP", of=2)
        self.read()
        self.films.left("A-GRP", why="Manual")
        self.houses["radarr"].films[1].update(hasFile=False)
        self.now += DAY
        self.library()
        for later, loads in ((0, 2), (OPEN + DAY, 0), (OPEN + DAY, 0)):
            self.now += later
            self.library()
            book = self.read()
            row = book.tally(["radarr"])[0]["example.org"]
            self.assertEqual({k: row[k] for k in ("all", "came", "has", "files", "replaced", "removed", "failed", "kind", "last")}, {"all": 2, "came": 1, "has": 0, "files": 1, "replaced": 0, "removed": 1, "failed": 1, "kind": "torrent", "last": START + 240})
            self.assertEqual((len(book.loads["radarr"]), book.files["radarr"], self.of(10)["why"]), (loads, {}, "before"))

    def test_what_came_while_the_library_was_read(self):
        """It is not in the list of the files, and is there all the same. What left since stands in the list, and is not counted."""
        self.films.grabbed(1, "A-GRP", at=self.now - 600)
        self.films.came(1, 9999, "A-GRP", of=4, at=self.now - 300)
        self.films.grabbed(2, "B-GRP", at=self.now - 5000)
        self.films.came(2, 10, "B-GRP", at=self.now - 4900)
        self.films.left("B-GRP", at=self.now - 200)
        rows, _ = self.read().tally(["radarr"])
        self.assertEqual((self.of(9999)["release"], rows["example.org"]["has"], rows["example.org"]["replaced"]), ("A-GRP", 1, 0))

    def test_a_site_stays_private_when_all_of_it_is_forgotten(self):
        self.films.grabbed(1, "A-GRP")
        self.films.failed(1, "A-GRP")
        self.read(torrents={hashed(1): seen("example.org")})
        self.now += OPEN + DAY
        self.library()
        book = self.read()
        self.assertEqual((book.loads["radarr"], book.tally(["radarr"])[0]["example.org"]["private"], book.tally(["radarr"])[0]["example.org"]["guarded"], book.private), ({}, True, True, {"example.org"}))

    def test_one_torrent_with_the_mark_of_a_private_one_makes_no_private_site(self):
        """Somebody put one up again at a free site, and its mark is still in it. It is taken for a private one itself."""
        for n in range(1, 8):
            self.films.grabbed(n, f"F{n}-GRP")
        self.films.grabbed(8, "F8-GRP", site="example.net")
        self.films.grabbed(9, "F9-GRP", site="example.net")
        self.films.grabbed(10, "F10-GRP", site="example.net")
        private = {3, 8, 9}
        book = self.read(torrents={hashed(n): seen("tracker.test", n in private) for n in range(1, 11) if n not in (7,)})
        rows = book.tally(["radarr"])[0]
        self.assertEqual(({s: (r["private"], r["guarded"]) for s, r in rows.items()}, book.private), ({"example.org": (False, False), "example.net": (True, True)}, {"example.net"}))
        self.assertEqual([book.line("radarr", hashed(n))["guarded"] for n in (1, 3, 7, 8, 10)], [False, True, False, True, False])   # the seventh was never seen, and the site decides
        self.now += OPEN + DAY   # all are forgotten, and what is left of them still says which site is which
        self.library()
        book = self.read()
        rows = book.tally(["radarr"])[0]
        self.assertEqual((book.loads["radarr"], {s: (r["all"], r["private"], r["guarded"]) for s, r in rows.items()}), ({}, {"example.org": (7, False, False), "example.net": (3, True, True)}))

    def test_one_that_is_left_out_is_not_counted_instead(self):
        """A count would tell of its site once nobody knows any more whose it is."""
        for n in (1, 2):
            self.films.grabbed(n, f"{n}-GRP")
            self.films.failed(n, f"{n}-GRP")
        self.read(torrents={hashed(1): seen("example.org", labels=["secret"])})
        self.now += OPEN + DAY
        self.library()
        self.desk.settings["veil"] = ["SECRET"]
        veiled = self.desk.origins.veiled("radarr")
        book = self.read(veiled=veiled)
        self.assertEqual((veiled, set(book.loads["radarr"]), book.counts["radarr"]["example.org"]["loads"], rooms.origins(self.desk, self.now)["few"]), ({hashed(1)}, {hashed(1)}, 1, 1))
        self.assertEqual(book.tally(["radarr"], veiled)[0]["example.org"]["all"], 1)

class Keys(Place):
    """An entry has the key of an account in it. It is in no file, no answer, no line that is printed and no error."""

    def setUp(self):
        super().setUp()
        for n in range(1, 30):
            self.films.grabbed(n, f"Film.{n}-GRP", page=f"https://example.org/rss/{KEY}/{n}" if n % 2 else None)
            self.films.came(n, 10 if n == 29 else 100 + n, f"Film.{n}-GRP")
            self.films.failed(n, f"Film.{n}-GRP")

    def program(self, *args, **more):
        """The program in this process: what it prints, and how it ends."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), mock.patch.dict(os.environ, self.desk.surroundings(("radarr",))), mock.patch.object(origins.sys, "stdin", mock.Mock(buffer=io.BytesIO(json.dumps(more).encode()))):
            try:
                code = origins.main([self.desk.data, "radarr", *args])
            except SystemExit as error:
                print(error.code)
                code = 1
        return code, out.getvalue()

    def test_what_is_kept_and_told(self):
        with mock.patch.object(origins, "SIZE", 20):
            code, said = self.program()
        self.assertEqual((code, said.splitlines()[-1]), (0, "radarr: 1 of 3 files, 1 downloads"))   # the others are long ago, and only counted
        self.desk.origins.stamp = None
        told = json.dumps([self.of(10), rooms.origins(self.desk, self.now), self.desk.origins.state(["radarr"])])
        self.assertIn("example.org", told)
        for text in (self.files(), said, told):
            self.assertNotIn(KEY, text)

    def test_while_the_first_reading_is_under_way(self):
        write, seen = store.write, []
        with mock.patch.object(origins, "SIZE", 20), mock.patch.object(store, "write", lambda path, data, *more: seen.append(data) or write(path, data, *more)):
            self.program()
        self.assertEqual(len(seen), 6)
        self.assertNotIn(KEY, "".join(seen))

    def test_an_answer_that_breaks_off(self):
        """Whatever a server sends, an error says of what kind it is and nothing of what was sent."""
        entry = json.dumps({"records": self.films[:3], "totalRecords": 3})
        cut = entry.index(KEY) + len(KEY) + 9
        for body, length in ((entry[:cut], cut), (entry[:cut], cut + 50), (f'"{KEY}"', None), (f'["{KEY}"]', None), (f'{{"records": "{KEY}"}}', None), (f'{{"records": ["{KEY}"], "totalRecords": 1}}', None), (f'{{"records": [{{"id": 1, "{KEY}": 1}}], "totalRecords": "{KEY}"}}', None), (KEY, None), ("\udcff" + KEY, None)):
            with self.subTest(body=body[:40]), self.served(body.encode("utf-8", "surrogateescape"), length):
                code, said = self.program()
                self.assertEqual(code, 1)
                self.assertNotIn(KEY, said + self.files())
                self.assertTrue(said.strip())

    def test_an_error_that_answers_with_what_it_was_asked(self):
        with self.served(json.dumps({"message": f"no such indexer: https://example.org/{KEY}", "description": KEY}).encode(), None, 500):
            code, said = self.program()
        self.assertEqual((code, said.strip()), (1, "RADARR_URL answered 500"))
        self.assertNotIn(KEY, self.files())

    def test_a_fault_of_our_own(self):
        with mock.patch.object(origins, "fact", side_effect=ValueError(f"odd: {KEY}")):
            code, said = self.program()
        self.assertEqual((code, said.startswith("ValueError (origins.py:"), KEY in said), (1, True, False))

    def test_the_fault_in_the_log(self):
        process = mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(f"at radarr 1 4\nodd: https://example.org/{KEY}\n".encode()), returncode=1)
        self.desk.origins.process = process
        self.desk.origins._wait(process, "radarr")
        self.assertEqual([(f["code"], f["server"]) for f in self.desk.records.page("faults")["rows"]], [("origins", "radarr")])
        for n in range(3):   # as long as it is the same one it is told once, also when an act came in between
            self.desk.origins.ended, self.now = n == 1, self.now + 2 * origins.LATER
            self.desk.origins._wait(mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(f"odd: https://example.org/{KEY}\n".encode()), returncode=1), "radarr")
        self.assertEqual([f["times"] for f in self.desk.records.page("faults")["rows"]], [1])
        self.desk.origins._wait(mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b"another\n"), returncode=1), "radarr")
        self.assertEqual(len(self.desk.records.page("faults")["rows"]), 2)
        self.assertNotIn(KEY, json.dumps([self.desk.records.page("faults"), self.desk.origins.state(["radarr"])]) + self.files())

    @contextlib.contextmanager
    def served(self, body, length=None, status=200):
        """The server sends this and nothing else, and hangs up. `length` is what it says that it will send."""
        import http.server

        class Door(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(status)
                self.send_header("Content-Length", str(length or len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        door = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Door)
        threading.Thread(target=door.serve_forever, args=(.05,), daemon=True).start()
        before = self.desk.settings["servers"]["radarr"]
        self.desk.settings["servers"]["radarr"] = {**before, "url": f"http://127.0.0.1:{door.server_port}"}
        try:
            yield
        finally:
            self.desk.settings["servers"]["radarr"] = before
            door.shutdown()
            door.server_close()


class Large(unittest.TestCase):
    """A hundred thousand entries. What is counted here is the same on every machine."""
    FILMS, EPISODES, ENTRIES = 9000, 13000, 100_000

    def entries(self, page):
        """One page of a history that nobody has as a whole: every film has had eleven files, one after the other."""
        for n in range(self.ENTRIES - (page - 1) * origins.SIZE, self.ENTRIES - page * origins.SIZE, -1):
            turn, kind = divmod(n - 1, 3)
            of, last = turn % self.FILMS + 1, turn + self.FILMS >= self.ENTRIES // 3
            common = {"id": n, "movieId": of, "sourceTitle": f"The.Long.Name.Of.A.Film.{of}.2019.1080p.BluRay.x264-GROUP", "date": stamp(START + n * 600), "customFormats": [], "languages": [{"id": 1, "name": "English"}]}
            if kind == 0:
                yield {**common, "eventType": "grabbed", "downloadId": hashed(turn), "data": {"indexer": f"Site {turn % 40} (Prowlarr)", "nzbInfoUrl": f"https://site{turn % 40}.example/torrents/{turn}?key={KEY}", "guid": KEY * 20, "downloadUrl": KEY * 20, "protocol": "2", "releaseGroup": "GROUP"}}
            elif kind == 1:
                yield {**common, "eventType": "movieFileDeleted", "data": {"reason": "Upgrade"}}
            else:
                yield {**common, "eventType": "downloadFolderImported", "downloadId": hashed(turn), "data": {"fileId": str(of if last else 100_000 + turn), "downloadClient": "Transmission", "releaseGroup": "GROUP", "droppedPath": "/downloads/" + "x" * 200}}

    def test_a_large_library(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            now, asked, most = START + self.ENTRIES * 600 + DAY, [], []
            store.write_json(os.path.join(place, "library.json"), {"format": 1, "taken": now, "films": [{"id": n, "file": {"id": n}} for n in range(1, self.FILMS + 1)], "series": [{"id": 1, "ids": list(range(self.EPISODES))}]})

            def get(env, name, path):
                asked.append(path)
                return {"totalRecords": self.ENTRIES, "records": list(self.entries(len(asked)))} if "page=" in path else []
            take, settle = Memory.take, Memory.settle
            with mock.patch.object(origins, "get", get), mock.patch.object(origins, "PAUSE", 0), mock.patch.object(Memory, "settle", lambda self, *args: most.append(len(self.files)) or settle(self, *args)), mock.patch.object(Memory, "take", lambda self, f: take(self, f)):
                origins.read_on({"RADARR_URL": "http://192.0.2.1", "RADARR_KEY": library.KEY}, place, "radarr", None, lambda line: None, now)
            path = os.path.join(place, "origins.json")
            self.assertEqual((len(asked), asked[-1].partition("?")[0]), (self.ENTRIES // origins.SIZE + 1, "history/since"))   # each page once, and no question for a film
            size, table = os.path.getsize(path), store.read_json(path)
            self.assertLess(size, 600 * self.FILMS)
            self.assertNotIn(KEY, store.read(path).decode())
            mine = table["servers"]["radarr"]
            self.assertEqual(len(mine["files"]), self.FILMS)   # of all that ever came only what is there, by file
            open_ = OPEN // 600 // 3
            self.assertLess(len(mine["loads"]), self.FILMS + open_ + 1)   # those of these files, and those of the last months
            book = Sources(table)
            rows, lacks = book.tally(["radarr"])
            self.assertEqual((sum(r["all"] for r in rows.values()), sum(r["has"] for r in rows.values()), len(rows), dict(lacks)), (self.ENTRIES // 3 + 1, self.FILMS, 40, {}))
            self.assertEqual(sum(r["files"] for r in rows.values()), sum(r["has"] + r["replaced"] + r["removed"] for r in rows.values()))
            loads = [*book.loads["radarr"].values()]
            self.assertEqual(len({id(x[0]) for x in loads}), 40)   # the same word is in the memory once
            self.assertTrue(all(type(x) is tuple for x in (*loads, *book.files["radarr"].values())))

    def test_twice_the_length_is_twice_the_work(self):
        """Counted in steps, since a stop watch says something else on every machine."""
        def steps(many):
            memory, count = Memory(), [0]
            facts = [f for n in range(many) for f in ({"id": 3 * n, "at": n, "what": "asked", "load": str(n), "by": "a", "site": "b"}, {"id": 3 * n + 1, "at": n, "what": "left", "piece": n % 50 + 1, "name": "x", "why": "better"}, {"id": 3 * n + 2, "at": n, "what": "came", "load": str(n), "file": n + 1, "of": 1, "piece": n % 50 + 1, "name": "x"})]

            def tick(frame, event, argument):
                count[0] += 1
                return tick
            before = origins.sys.gettrace()
            origins.sys.settrace(tick)
            try:
                for f in facts:
                    memory.take(f)
                memory.settle({1, 2, 3}, many * 10, many * 10)
            finally:
                origins.sys.settrace(before)
            return count[0]
        self.assertLess(steps(800), 2.3 * steps(400))


class Rounds(Place):
    """When the histories are read: after the library, one after the other, and never while an act waits for that server."""

    def setUp(self):
        super().setUp()
        self.mine, self.started = self.desk.origins, []
        self.mine.trouble = self.said.append
        self.house = transmission.House([])
        self.began = self.now

    def child(self, command, env=None, **more):
        gate = threading.Event()
        process = mock.Mock(stdin=io.BytesIO(), returncode=0, server=command[4], env=env, gate=gate, stdout=mock.MagicMock())
        process.stdout.__iter__.side_effect = lambda: iter([f"at {command[4]} 2 9".encode()] if gate.wait(10) else [])

        def end():
            process.returncode = 15
            gate.set()
        process.terminate.side_effect = end
        self.started.append(process)
        return process

    def turn(self, seconds=5):
        self.now += seconds
        with mock.patch.object(origins.subprocess, "Popen", self.child):
            self.mine.round()
        return [p.server for p in self.started]

    def over(self):
        """The reading that runs comes to its end."""
        process = self.mine.process
        self.started[-1].gate.set()
        end = time.monotonic() + 10
        while self.mine.process is process and process and time.monotonic() < end:
            time.sleep(.01)
        self.assertIsNone(self.mine.process)

    def test_after_the_library_and_one_after_the_other(self):
        self.assertEqual((self.turn(0), self.turn(origins.CALM - 5)), ([], []))   # everything starts then
        self.desk.shelf.process = mock.Mock()
        self.assertEqual(self.turn(10), [])
        self.desk.shelf.process = None
        self.assertEqual((self.turn(), self.turn(), self.mine.state(["radarr", "sonarr"])[0]["reading"]), (["radarr"], ["radarr"], True))
        self.assertEqual(sorted(k for k in self.started[0].env if k.endswith(("_URL", "_FILE"))), ["RADARR_KEY_FILE", "RADARR_URL"])
        self.over()
        self.assertEqual(self.mine.far, {"done": 2, "all": 9})
        self.assertEqual(self.turn(), ["radarr", "sonarr"])
        self.over()
        self.read()
        self.read("sonarr")
        self.assertEqual(self.turn(HOUR), ["radarr", "sonarr"])   # nothing new, and nobody is asked
        self.library()
        self.assertEqual(self.turn(), ["radarr", "sonarr", "radarr"])
        self.over()

    def test_an_act_comes_first(self):
        self.turn(0)
        job = self.desk.shelf.job("take", "A Film", self.now, n=1)
        self.assertEqual(self.turn(CALM := origins.CALM + 5), ["sonarr"])   # the other one is free
        self.over()
        job["state"] = "done"
        self.assertEqual(self.turn(CALM), ["sonarr", "radarr"])
        self.desk.shelf.job("take", "A Show", self.now, n=2, server="sonarr")["state"] = "done"
        self.assertEqual(self.started[-1].returncode, 0)
        job = self.desk.shelf.job("bring", "A Film", self.now, n=2)
        self.assertEqual(self.started[-1].returncode, 15)   # at once: the next round waits for whatever Transmission is asked before it
        self.over()
        self.assertEqual((self.desk.records.page("faults")["rows"], self.mine.state(["radarr"])[0]["said"]), ([], ""))   # that is no fault
        self.assertEqual(self.turn(CALM)[2:], ["sonarr"])
        self.over()
        job["state"] = "failed"
        self.assertEqual(self.turn(CALM)[3:], ["radarr"])
        self.over()

    def test_one_that_fails_is_told_and_tried_later(self):
        self.turn(0)
        self.desk.set_server("sonarr", "", "")
        self.assertEqual(self.turn(origins.CALM + 5), ["radarr"])
        self.started[0].returncode = 1
        self.over()
        self.assertEqual([f["code"] for f in self.desk.records.page("faults")["rows"]], ["origins"])
        self.assertEqual((self.turn(origins.AGAIN + 5), self.turn(origins.LATER)), (["radarr"], ["radarr"] * 2))
        self.now = self.began - 400 * DAY   # somebody sets the clock back
        self.over()
        self.turn(0)
        self.assertEqual(len(self.turn(origins.CALM + origins.LATER + 5)), 3)
        self.over()

    def test_it_ends_with_the_desk_and_with_the_address(self):
        self.turn(0)
        self.turn(origins.CALM + 5)
        self.desk.set_server("radarr", self.desk.settings["servers"]["radarr"]["url"] + "/other", library.KEY)
        self.assertEqual(self.started[0].returncode, 15)
        self.over()
        self.turn(origins.AGAIN + 5)
        self.desk.close(self.now)
        self.assertEqual(self.started[1].returncode, 15)
        self.over()
        self.assertEqual(len(self.turn(HOUR)), 2)

    def test_a_library_that_does_not_name_its_files(self):
        """It was read by the version before: what is still there cannot be told, and is not guessed."""
        table = store.read_json(self.desk.shelf.path)
        table["series"] = [{k: v for k, v in s.items() if k != "ids"} for s in table["series"]]
        store.write_json(self.desk.shelf.path, table)
        self.desk.shelf.stamp = None
        self.turn(0)
        self.assertEqual(self.turn(origins.CALM + 5), ["radarr"])
        self.over()
        self.assertEqual(self.turn(HOUR), ["radarr", "radarr"])
        self.over()
        self.assertRaises(SystemExit, self.read, "sonarr")

    def test_a_comment_that_cannot_be_told_does_not_keep_the_others(self):
        """Whatever it is about one torrent that no answer comes for: the next time others are asked for first."""
        ours = {hashed(n): {"site": "example.org", "private": False, "labels": [], "folder": "/d", "name": f"T{n}"} for n in range(1, 251)}
        bad, tried = hashed(1), []

        def pages(hashes):
            tried.append(list(hashes))
            if bad in hashes:
                raise Silent("server_silent", "Transmission")
            return {h: "https://example.org/t/1" for h in hashes}
        keeper = mock.Mock(rows=ours, pages_of=pages)
        loads = {h: [None] * len(origins.LOAD) for h in ours}
        with mock.patch.object(self.desk, "torrents", keeper), mock.patch.object(self.mine, "book", return_value=mock.Mock(loads={"radarr": loads})):
            for _ in range(10):
                self.mine._torrents("radarr")
        self.assertEqual(set(loads) - self.mine.told, {bad})
        self.assertEqual(tried[-1], [bad])   # in the end it stands alone, and is asked for once each time

    def test_what_failed_before_is_asked_for_apart(self):
        """A part with one that failed again and again in it is no larger than that one may be, and the others are not in it."""
        ours = {hashed(n): {"site": "example.org", "private": False, "labels": [], "folder": "/d", "name": f"T{n}"} for n in range(1, 121)}
        keeper = mock.Mock(rows=ours, pages_of=mock.Mock(side_effect=lambda hashes: dict.fromkeys(hashes, "")))
        self.mine.mute.update({hashed(n): 3 for n in range(1, 21)})
        with mock.patch.object(self.desk, "torrents", keeper), mock.patch.object(self.mine, "book", return_value=mock.Mock(loads={"radarr": {h: [None] * len(origins.LOAD) for h in ours}})):
            self.mine._torrents("radarr")
        self.assertEqual([len(a.args[0]) for a in keeper.pages_of.call_args_list], [100, 12, 8])

    def test_it_leaves_transmission_time_for_others(self):
        """Between two questions, and it asks no further once it was ended."""
        ours = {hashed(n): {"site": "example.org", "private": False, "labels": [], "folder": "/d", "name": f"T{n}"} for n in range(1, 301)}
        slept, clock = [], [0]

        def pages(hashes):
            clock[0] += 4 if clock[0] else 60
            return dict.fromkeys(hashes, "")
        keeper = mock.Mock(rows=ours, pages_of=mock.Mock(side_effect=pages))
        with mock.patch.object(self.desk, "torrents", keeper), mock.patch.object(self.mine, "book", return_value=mock.Mock(loads={"radarr": {h: [None] * len(origins.LOAD) for h in ours}})), mock.patch.object(origins.time, "sleep", slept.append), mock.patch.object(origins.time, "monotonic", lambda: clock[0]):
            self.mine._torrents("radarr")
            self.assertEqual((keeper.pages_of.call_count, slept), (3, [origins.PATIENCE, 4 * origins.SHARE]))
            self.mine.told.clear()
            slept.clear()
            with mock.patch.object(origins.time, "sleep", lambda seconds: setattr(self.mine, "ended", True)):
                self.mine._torrents("radarr")
        self.assertEqual(keeper.pages_of.call_count, 4)
        self.mine.ended = False

    def test_the_program_itself(self):
        """Once as the desk does it, with what the torrents say. The pause after an answer is as long as it really is."""
        self.films.came(1, 10, "Handed.Over-GRP")
        self.films.grabbed(2, "B-GRP", of=2)
        self.films.came(2, 20, "B-GRP", of=2)
        self.house.torrents = {1: torrent(1, "Handed.Over-GRP", PRIVATE, private=True, hashString=hashed(1).lower(), comment=f"https://example.org/t/1 {KEY}")}
        door, url = transmission.start(self.house)
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.desk.set_server("transmission", url, transmission.PASSWORD, user=transmission.USER)
        for _ in range(2):   # of a download that the first reading found, the comment is asked for before the second
            self.now += DAY
            self.library()
            self.mine._start("radarr", self.now)
            end = time.monotonic() + 60
            while self.mine.process and time.monotonic() < end:
                time.sleep(.05)
            self.assertEqual((self.mine.process, self.mine.said, self.said), (None, {}, []))
        self.assertEqual({k: self.of(10)[k] for k in ("site", "private", "guarded", "page", "known")}, {"site": "example.org", "private": True, "guarded": True, "page": "https://example.org/t/1", "known": True})
        self.assertEqual(self.of(20)["site"], "example.org")
        self.assertEqual([a["ids"] for _, a in self.house.calls("torrent-get") if a["fields"] == ["hashString", "comment"]], [[hashed(1).lower()]])
        self.assertNotIn(KEY, self.files())
        self.desk.settings["veil"] = ["/downloads"]
        self.assertEqual(self.of(10), {**line(why="veiled"), "release": "", "client": "", "download": "", "before": None})
        self.desk.torrents.anew()   # also when its torrent is gone, or Transmission has not answered yet
        self.assertEqual(self.of(10)["why"], "veiled")


class LeftOut(Place):
    """What belongs to a torrent that somebody chose to leave out is told nowhere, whether that torrent is there or not."""

    def setUp(self):
        super().setUp()
        self.films.grabbed(1, "Secret.Release-VEIL", site="veiled-site.example")
        self.films.came(1, 9, "Secret.Release-VEIL")
        self.films.grabbed(2, "Film.1080p-NEW")
        self.films.left("Secret.Release-VEIL")
        self.films.came(2, 10, "Film.1080p-NEW")
        self.films.grabbed(3, "Other-GRP", of=2, site="example.net")
        self.films.came(3, 20, "Other-GRP", of=2)
        self.client = transmission.House([torrent(1, "Secret.Release-VEIL", hashString=hashed(1).lower(), labels=["mine-only"]), torrent(2, "Film.1080p-NEW", hashString=hashed(2).lower()), torrent(3, "Other-GRP", hashString=hashed(3).lower())])
        door, url = transmission.start(self.client)
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.desk.set_server("transmission", url, transmission.PASSWORD, user=transmission.USER)
        self.desk.torrents.all(self.now, 0)

    def told(self) -> str:
        return json.dumps([self.of(10), self.of(20), rooms.origins(self.desk, self.now)])

    def learnt(self):
        self.desk.origins.pages = {}
        self.read(torrents=self.desk.origins._torrents("radarr"))

    def test_the_file_that_was_there_before(self):
        self.learnt()
        self.assertEqual(self.of(10)["before"], {"name": "Secret.Release-VEIL.mkv", "why": "better", "site": "veiled-site.example", "when": START + 240})
        self.desk.settings["veil"] = ["mine-only"]
        self.assertEqual((self.of(10)["release"], self.of(10)["before"]), ("Film.1080p-NEW", None))
        for way in (lambda: None, lambda: self.client.torrents.pop(1) and self.desk.torrents.all(self.now, 0), self.desk.torrents.anew):   # as it is, when it was removed, and before Transmission has answered
            way()
            self.assertNotRegex(self.told(), "(?i)secret|veil(?!ed\\b)|veiled-site|mine-only")
        self.assertEqual((self.of(10)["site"], self.of(20)["site"]), ("example.org", "example.net"))

    def test_one_that_left_before_it_was_read(self):
        """Its label stood nowhere but in Transmission, and is remembered until it is in the book."""
        self.read()
        self.desk.settings["veil"] = ["mine-only"]
        self.desk.origins.round()   # which looks at the list every few seconds
        del self.client.torrents[1]
        self.desk.torrents.all(self.now + 1, 0)
        self.assertNotRegex(self.told(), "(?i)secret|veiled-site|mine-only")
        self.learnt()
        self.now += 2 * DAY   # and from then on the book knows it
        self.desk.torrents.all(self.now, 0)
        self.assertEqual((self.of(10)["release"], self.of(10)["before"]), ("Film.1080p-NEW", None))
        self.assertEqual(self.desk.origins._seen().keys(), {hashed(2), hashed(3)})

    def test_one_that_was_taken_in_without_a_number(self):
        """Nobody knows the download of it, so nobody knows whether it was left out."""
        self.films.grabbed(4, "Secret.Third-VEIL", of=3, site="veiled-site.example")
        del self.films.came(4, 29, "Secret.Third-VEIL", of=3)["data"]["fileId"]
        self.films.left("Secret.Third-VEIL", of=3)
        self.films.came(5, 30, "Film.Three-NEW", of=3)
        self.read()
        self.assertEqual(self.of(30)["before"]["name"], "Secret.Third-VEIL.mkv")
        self.desk.settings["veil"] = ["mine-only"]
        self.assertIsNone(self.of(30)["before"])

    def test_before_transmission_has_told_anything(self):
        """Nobody knows it then of one that was not seen yet. Once there is an answer, one that is not in it is told."""
        self.read()
        self.desk.torrents.anew()
        self.assertEqual(self.of(20)["release"], "Other-GRP")
        self.desk.settings["veil"] = ["mine-only"]
        self.assertEqual((self.of(10)["why"], self.of(20)["why"]), ("veiled", "veiled"))
        self.assertNotRegex(self.told(), "Secret|example")
        del self.client.torrents[3]
        self.desk.torrents.all(self.now, 0)
        self.assertEqual((self.of(10)["release"], self.of(10)["before"], self.of(20)["release"]), ("Film.1080p-NEW", None, "Other-GRP"))

    def test_a_folder(self):
        self.client.torrents[1]["downloadDir"] = "/downloads/Mine"
        self.desk.torrents.all(self.now + 1, 0)
        self.learnt()
        self.desk.torrents.anew()
        for veil, before in (("/downloads/mine", False), ("/downloads/Mine/Secret.Release-VEIL", False), ("/downloads/mi", True), ("/other", True)):
            self.desk.settings["veil"] = [veil]
            self.assertEqual(bool(self.of(10)["before"]), before, veil)

class Table(Place):
    """What each site brought, as the page asks for it."""

    def setUp(self):
        super().setUp()
        self.house = self.houses["radarr"]
        for n in range(1, 5):
            self.films.grabbed(n, f"Film.{n}-GRP", of=n)
        for n in (1, 2, 3):
            self.films.came(n, n * 10, f"Film.{n}-GRP", of=n)
        self.films.failed(4, "Film.4-GRP", of=4)
        for n in (11, 12):
            self.films.grabbed(n, f"Rare.{n}-GRP", site="example.net", by="Rare")
        for n in range(21, 24):
            self.shows.grabbed(n, f"A.Show.S0{n - 20}-GRP", of=3, site="example.com", by="Shows")
        self.shows.came(21, 77, "A.Show.S01-GRP", of=3)
        self.shows.came(22, 78, "A.Show.S02-GRP", of=3, piece=32)
        self.read()
        self.read("sonarr")
        self.house.queue = [waits(1, "Hangs.One-GRP", 4, "Not an upgrade for existing movie file", downloadId=hashed(12), indexer="Rare (Prowlarr)", protocol="torrent"), waits(2, "Hangs.Two-GRP", 4, "Found archive file, might need to be extracted", downloadId=hashed(50), indexer="Example (Prowlarr)", protocol="torrent"),
                            waits(3, "Hangs.Three-GRP", 4, "Sample", downloadId=hashed(4), indexer="Example (Prowlarr)", protocol="torrent")]
        self.desk.shelf.asked = 0

    def page(self, section=""):
        return rooms.origins(self.desk, self.now, section)

    def rows(self, section=""):
        return {r["site"]: r for r in self.page(section)["rows"]}

    def finding(self, number, name="Film.mkv.exe", server="radarr", **more):
        """A dangerous file in a download."""
        watch = self.desk.threats
        watch._learn(hashed(number), "download", [{**watch._blank(hash=hashed(number), download=hashed(number), server=server, kind="torrent", release="X", **more), **s} for s in threats.judged([(name, 5 * 2**20)])], self.now)

    def test_what_a_site_brought(self):
        self.finding(4)
        page = self.page()
        self.assertEqual([r["site"] for r in page["rows"]], ["example.org", "example.com"])
        self.assertEqual(page["rows"][0], {"site": "example.org", "kind": "torrent", "private": False, "guarded": False, "all": 5, "came": 3, "has": 3, "files": 3, "replaced": 0, "removed": 0, "failed": 1, "danger": 1, "suspect": 0, "danger_open": 1, "suspect_open": 0, "last": self.films.at - 120, "hangs": {"packed": 1, "sample": 1}})   # of the two that hang one is in the history
        self.assertEqual((page["few"], page["least"], page["nameless"], page["hidden"]), (1, 3, None, []))   # two downloads say nothing about a site
        self.assertEqual(page["files"], {"all": 6, "known": 5, "no_site": 0, "by_hand": 0, "before": 1, "unread": 0})
        self.assertEqual([(h["server"], h["read"], h["at"], h["since"], h["reading"], h["said"]) for h in page["histories"]], [("radarr", True, self.now, START + 60, False, ""), ("sonarr", True, self.now, START + 60, False, "")])
        json.dumps(page)

    def test_one_section_and_one_that_is_hidden(self):
        self.finding(21, server="sonarr")
        self.assertEqual((set(self.rows("films")), set(self.rows("series")), self.rows()["example.com"]["danger"]), ({"example.org"}, {"example.com"}, 1))
        self.assertEqual((self.page("series")["files"]["all"], self.page("series")["few"], [h["server"] for h in self.page("series")["histories"]]), (3, 0, ["sonarr"]))
        for section, site, server in (("films", "example.com", "sonarr"), ("series", "example.org", "radarr")):
            self.desk.settings["sections"] = {"films": True, "series": True, section: False}
            page = self.page()
            self.assertEqual(([r["site"] for r in page["rows"]], [h["server"] for h in page["histories"]], page["hidden"], page["files"]["all"]), ([site], [server], [section], 3))
            self.assertNotIn("example.net", json.dumps(page))
            with self.assertRaises(Refused) as said:
                self.page(section)
            self.assertEqual(said.exception.code, "section_off")
        self.desk.settings["sections"] = {"films": True, "series": True, "music": True}
        for section in ("music", "nothing"):
            with self.assertRaises(Refused) as said:
                self.page(section)
            self.assertEqual(said.exception.code, "no_page")
        self.desk.settings["sections"] = {"films": False, "series": False}
        self.assertEqual((self.page()["rows"], self.page()["files"]["all"], self.page()["few"]), ([], 0, 0))

    def test_what_has_no_site(self):
        self.films.came(60, 21, "Handed.Over-GRP", of=2)
        self.films.came(None, 31, "By.Hand-GRP", of=3)
        for n in (2, 3):
            self.house.films[n]["movieFile"]["id"] += 1
        self.now += DAY
        self.library()
        self.read()
        page = self.page("films")
        self.assertEqual((page["nameless"]["all"], page["nameless"]["has"], page["files"]), (1, 1, {"all": 3, "known": 1, "no_site": 1, "by_hand": 1, "before": 0, "unread": 0}))

    def test_before_anything_was_read(self):
        os.remove(self.desk.origins.path)
        page = self.page("films")
        self.assertEqual((page["rows"], page["files"]["unread"], page["files"]["before"], page["histories"][0]["read"], page["histories"][0]["at"]), ([], 3, 0, False, None))
        self.assertEqual(page["few"], 2)   # what hangs is known all the same, and two are not enough

    def test_guarded_and_left_out(self):
        """A site somebody guards counts as a private one. What belongs to a torrent that is left out is in no number."""
        self.assertFalse(self.rows()["example.org"]["guarded"])
        self.desk.settings["guard"]["more"] = ["example.org"]
        self.assertEqual((self.rows()["example.org"]["guarded"], self.rows()["example.org"]["private"]), (True, False))
        client = transmission.House([torrent(1, "Film.1-GRP", "tracker.example.org", hashString=hashed(1).lower(), labels=["secret"]), torrent(2, "Film.2-GRP", "tracker.example.org", hashString=hashed(2).lower())])
        door, url = transmission.start(client)
        self.addCleanup(door.server_close)
        self.addCleanup(door.shutdown)
        self.desk.set_server("transmission", url, transmission.PASSWORD, user=transmission.USER)
        self.desk.torrents.asked = 0
        self.desk.torrents.all(self.now, 0)
        before = self.rows()["example.org"]
        self.desk.settings["veil"] = ["secret"]
        after = self.rows()["example.org"]
        self.assertEqual([(r["all"], r["came"], r["has"]) for r in (before, after)], [(5, 3, 3), (4, 2, 2)])
        self.assertEqual((self.of(10)["why"], self.of(20)["site"]), ("veiled", "example.org"))

    def test_one_that_left_is_remembered_and_counts_once(self):
        self.finding(50, site="Example")   # it hangs, and is in no history
        self.assertEqual((self.rows()["example.org"]["all"], self.rows()["example.org"]["danger"]), (5, 1))
        self.house.queue = []
        self.desk.shelf.asked = 0
        self.assertEqual(self.rows()["example.org"]["danger_open"], 1)
        self.desk.threats.acted("dropped", hashed(50))
        self.assertEqual((self.rows()["example.org"]["all"], self.rows()["example.org"]["danger"], self.rows()["example.org"]["danger_open"]), (5, 1, 0))   # and its line leads to those that are gone
        self.now += OPEN + DAY   # by then it may be among those that are only counted
        self.assertEqual((self.rows()["example.org"]["all"], self.rows()["example.org"]["danger"]), (4, 1))

    def test_the_same_line_on_every_page(self):
        """A download that hangs, what was found in it and a file of the library: one site, one page, one group."""
        self.finding(12, labels=None)
        row = next(r for g in rooms.downloads(self.desk, self.now)["stuck"] for r in g["rows"] if r["n"] == 1)
        found = self.desk.threats.page()["rows"][0]
        want = {"site": "example.net", "page": "https://example.net/torrents/12", "private": False, "guarded": False, "kind": "torrent", "known": False, "why": ""}
        for told in (row["source"], found["source"]):
            self.assertEqual({k: told[k] for k in want}, want)
            self.assertEqual(set(told), set(line()))
        self.assertLess(set(line()), set(self.of(10)))
        self.assertEqual(self.desk.threats.page(site="example.net")["count"], 1)

    def test_what_was_found_in_a_section_that_is_hidden(self):
        """Also of a download that has left the queue, and that only its history knows the server of."""
        self.finding(21, server="", labels=[])
        for shown, hidden in ((True, ""), (False, "section_off")):
            self.desk.settings["sections"] = {"films": True, "series": shown}
            self.assertEqual([(f["section"], f["hidden"]) for f in self.desk.threats._sorted(self.desk.threats.book["found"].values())], [("series", hidden)])

    def test_a_file_of_the_library_that_is_dangerous(self):
        """Its source is told by its number in the library."""
        self.house.films[1]["movieFile"]["relativePath"] = "Night\u202e.mkv"
        self.now += DAY
        self.library()
        self.desk.threats.began = self.now - threats.CALM
        self.desk.threats.round()
        found = self.desk.threats.page()["rows"][0]
        self.assertEqual((found["place"], found["source"]["site"], found["source"]["release"], self.rows()["example.org"]["danger"]), ("library", "example.org", "Film.1-GRP", 1))

    def test_every_word_has_its_sentence(self):
        with open(os.path.join(web.WORDS, "en.json"), encoding="utf-8") as f:
            table = json.load(f)
        self.assertEqual(set(table["source_why"]), {"no_site", "before", "by_hand", "unread", "veiled", "stranger", "other_file"})
        self.assertEqual(set(table["source_left"]), {*origins.WHY.values(), "other"})


if __name__ == "__main__":
    unittest.main()
