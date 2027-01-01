# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Downloads that came and did not enter the library: above all that nothing of a private tracker is ever deleted, and that no
file of the library makes room without its number."""
import json
import os
import random
import tempfile
import threading
import time
import zipfile
from unittest import mock

from mediacontrol import arr, crates, rooms, sections, store, stuck
from mediacontrol.arr import Silent
from mediacontrol.desk import Refused
from mediacontrol.torrents import Keeper
from tests import library, test_crates, test_library, transmission
from tests.library import GB, episode, file_of, part, track, waits
from tests.transmission import KEY, OPEN, PRIVATE, torrent

NOW = test_library.NOW
FILM = b"\x1a\x45\xdf\xa3" + bytes(5000)   # begins like a film, and says nothing else of itself


def hashed(number) -> str:
    return f"{number:02x}".upper() * 20


def facts(width=1920, minutes=110.0, sound=("eng",), real=True, hdr=""):
    return {"kind": "mkv", "real": real, "minutes": minutes, "width": width, "height": width * 9 // 16, "video": "hevc", "hdr": hdr, "sound": [{"language": s, "codec": "dts", "channels": 6, "name": ""} for s in sound], "texts": []}


class Place(test_library.Place):
    """The desk of the library tests, with Transmission and Lidarr, and with a folder in which the downloads lie."""
    table = None

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder, self.client = folder.name.replace("\\", "/"), transmission.House([])
        server, url = transmission.start(self.client)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.desk.set_server("lidarr", self.url, library.KEY)
        self.desk.set_server("transmission", url, transmission.PASSWORD, user=transmission.USER)
        self.desk.settings["folders"] = [["/downloads", self.folder]]
        self.desk.settings["sections"] = dict.fromkeys(sections.NAMES, True)   # what is left out while one is off is looked at in test_sections
        self.desk.torrents, self.house.client, self.house.queue = Keeper(self.desk, Refused), self.client, []

    def read(self):
        """The library is the same for all of these, so it is read once."""
        if Place.table:
            store.write_json(self.shelf.path, Place.table)
        else:
            super().read()
            Place.table = store.read_json(self.shelf.path, {})

    def came(self, number, release, *given, server="radarr", protocol="torrent", files=(), at="", **more):
        """A download in the queue, with its files in the folder and its torrent in Transmission."""
        share = more.pop("share", {})
        row = {"downloadId": hashed(number), "protocol": protocol, "outputPath": at or f"/downloads/{release}"}
        rows = {"radarr": self.house.queue, "sonarr": self.house.shows, "lidarr": self.house.albums}[server]
        rows.append(waits(number, release, *given, **{**row, **more}) if server == "radarr" else part(number, release, *given, server=server, **{**row, **more}))
        if protocol == "torrent" and share is not None:
            self.client.torrents[number] = torrent(number, release, **share)
        for name in files:
            self.lay(f"{release}/{name}")

    def lay(self, name, data=FILM):
        path = f"{self.folder}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as file:
            file.write(data)
        return path

    def pack(self, name, files, how=zipfile.ZIP_STORED):
        path = f"{self.folder}/{name}"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with zipfile.ZipFile(path, "w", how) as archive:
            for inside, data in files:
                archive.writestr(inside, data)

    def anew(self):
        """The queue and the torrents as they are now."""
        self.shelf.asked = self.desk.torrents.asked = self.desk.torrents.rest = 0
        self.shelf.queue(NOW)
        self.shelf.torrents(NOW)

    def drop(self, *numbers, server="radarr", block=False, again=False, **more):
        self.anew()
        done = stuck.drop(self.desk, [{"server": server, "n": n} for n in numbers], block, again, NOW, **more)
        return self.ended(done["work"]), {k["n"]: k["why"] for k in done["kept"]}

    def deleted(self):
        return [(name, query) for method, name, query in self.house.asked if method == "DELETE"]

    def refused(self, code, act, *args, **more):
        with self.assertRaises((Refused, Silent)) as said:
            act(*args, **more)
        self.assertEqual(said.exception.code, code)

    def look(self, number, server="radarr", media=None, **more):
        self.anew()
        with mock.patch.object(stuck.media, "facts", lambda path: media) if media else mock.MagicMock():
            return stuck.examine(self.desk, server, number, NOW, **more)


class Deleting(Place):
    def test_a_download_goes_with_its_files_and_the_library_stays(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file")
        before = json.dumps(self.house.films)
        work, kept = self.drop(1)
        self.assertEqual(([w["state"] for w in work], [w["title"] for w in work], kept), (["done"], ["The Dubbed One"], {}))
        self.assertEqual(self.deleted(), [("queue/1", {"removeFromClient": "true", "blocklist": "false", "skipRedownload": "true"})])
        self.assertEqual((self.client.torrents, json.dumps(self.house.films), self.house.commands), ({}, before, {}))

    def test_nothing_of_a_private_tracker_goes(self):
        self.came(1, "Kept.2010.1080p-GRP", None, share={"private": True, "host": PRIVATE})
        self.came(2, "Same.2010.1080p-GRP", None, at="/downloads/Same.2010.1080p-GRP")
        self.client.torrents[9] = torrent(9, "Same.2010.1080p-GRP", PRIVATE, private=True)   # another one that shares the same files
        self.came(3, "Inside.2010.1080p-GRP", None, share={"folder": "/downloads/Pack"})
        self.client.torrents[10] = torrent(10, "Pack", PRIVATE, private=True)
        self.came(4, "Free.2010.1080p-GRP", None)
        work, kept = self.drop(1, 2, 3, 4)
        self.assertEqual((kept, len(work)), ({1: "guarded", 2: "shared_guarded", 3: "shared_guarded"}, 1))
        self.assertEqual(([name for name, _ in self.deleted()], sorted(self.client.torrents)), (["queue/4"], [1, 2, 3, 9, 10]))

    def test_a_site_that_somebody_guards_is_like_a_private_one(self):
        self.came(1, "Any.2010.1080p-GRP", None)
        self.desk.settings["guard"]["more"] = ["example.com"]
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "guarded"}), []))

    def test_two_with_the_same_files_go_together_or_not_at_all(self):
        self.came(1, "Twin.2014.1080p-GRP", None)
        self.came(2, "Twin.2014.1080p-GRP", None)
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "shared"}), []))
        work, kept = self.drop(1, 2)
        self.assertEqual(([w["state"] for w in work], kept, self.client.torrents), (["done", "done"], {}, {}))

    def test_what_nobody_knows_the_source_of_stays(self):
        self.came(1, "Lost.2010.1080p-GRP", None, share=None)
        self.came(2, "There.2010.1080p-GRP", None)
        self.came(3, "News.2010.1080p-GRP", None, protocol="usenet")
        self.came(4, "Nowhere.2010.1080p-GRP", None, protocol="unknown", share=None)
        self.client.mute = True
        self.assertEqual(self.drop(1, 2, 4)[1], {1: "source_unknown", 2: "source_unknown", 4: "source_unknown"})
        self.client.mute = False
        self.assertEqual(self.drop(1, 4)[1], {1: "source_unknown", 4: "source_unknown"})
        self.desk.set_server("transmission", "", "")
        self.assertEqual(self.drop(1, 2)[1], {1: "source_unknown", 2: "source_unknown"})
        self.assertEqual(self.deleted(), [])
        self.assertEqual(self.drop(3)[0][0]["state"], "done")   # nobody waits for what came by Usenet
        self.assertEqual([name for name, _ in self.deleted()], ["queue/3"])

    def test_a_torrent_that_is_called_something_else(self):
        self.came(1, "News.2010.1080p-GRP", None, protocol="usenet")
        self.client.torrents[1] = torrent(1, "News.2010.1080p-GRP", PRIVATE, private=True)
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "guarded"}), []))

    def test_what_came_by_usenet_goes_with_its_folder_and_so_would_a_torrent_in_it(self):
        self.came(1, "News.2010.1080p-GRP", None, protocol="usenet", at="/downloads/complete/News.2010.1080p-GRP")
        self.came(2, "All.2010.1080p-GRP", None, protocol="usenet", at="/downloads/complete")
        self.client.torrents = {8: torrent(8, "News.2010.1080p-GRP", PRIVATE, private=True, folder="/downloads/complete"), 9: torrent(9, "Else", folder="/downloads")}
        self.assertEqual((self.drop(1, 2), self.deleted()), (([], {1: "shared_guarded", 2: "shared_guarded"}), []))
        self.client.torrents[8]["isPrivate"], self.desk.torrents.asked = False, 0
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "shared"}), []))
        self.client.torrents.pop(8)
        self.assertEqual(self.drop(1)[0][0]["state"], "done")

    def test_it_is_looked_at_once_more_right_before(self):
        """Between the button and the deed anything may change."""
        def private():
            self.client.torrents[1].update(isPrivate=True)

        def joined():
            self.client.torrents[8] = torrent(8, "Changing.2010.1080p-GRP", PRIVATE, private=True)

        def silent():
            self.client.mute = True

        def begun_anew():   # Transmission has given the number to another one
            self.client.torrents = {1: torrent(7, "Other", PRIVATE, private=True) | {"id": 1}}

        def moved():   # the server keeps a film where it was downloaded
            self.house.roots = ["/films", "/downloads"]
            self.house.films[77] = library.film(77, "Changing", 2010) | {"path": "/downloads/Changing.2010.1080p-GRP"}
            self.shelf.roots.clear()

        def left():
            self.shelf.rows = []
        for change, code in ((private, "guarded"), (joined, "shared_guarded"), (silent, "source_unknown"), (begun_anew, "source_unknown"), (moved, "in_library"), (left, "gone")):
            with self.subTest(change.__name__):
                self.house.queue, self.client.torrents, self.client.mute, self.house.roots = [], {}, False, ["/films"]
                self.shelf.roots.clear()
                self.shelf.homes.clear()
                self.house.films.pop(77, None)
                self.came(1, "Changing.2010.1080p-GRP", None)
                self.anew()
                go, held = self.shelf.go, []
                with mock.patch.object(self.shelf, "go", held.append):
                    done = stuck.drop(self.desk, [{"server": "radarr", "n": 1}], False, False, NOW)
                self.assertEqual(done["kept"], [])
                change()
                go(held[0])
                work = self.ended(done["work"])[0]
                self.assertEqual((work["state"], work["code"], self.deleted()), ("failed", code, []))

    def test_whatever_lies_where_nothing_guarded_loses_its_files(self):
        """Made-up heaps of torrents that share folders in every way; the server deletes whatever it is told to."""
        chance = random.Random(4)
        for _ in range(12):
            self.house.queue, self.client.torrents, self.house.asked, self.shelf.work = [], {}, [], {}
            for number in range(1, 13):
                place = "/".join(chance.choices("ab", k=chance.randint(1, 3)))
                folder, _, name = f"/downloads/{place}".rpartition("/")
                private = chance.random() < .3
                self.came(number, name, None, at=f"{folder}/{name}", share={"folder": folder, "private": private, "host": PRIVATE if private else OPEN})
            every = dict(self.client.torrents)
            self.drop(*chance.sample(range(1, 13), 8))
            def lies(t):
                return f"{t['downloadDir']}/{t['name']}/"
            gone = [t for n, t in every.items() if n not in self.client.torrents]
            self.assertFalse([1 for t in gone for g in every.values() if g["isPrivate"] and (lies(t).startswith(lies(g)) or lies(g).startswith(lies(t)))])
            self.assertFalse([1 for t in gone for g in self.client.torrents.values() if lies(t).startswith(lies(g)) or lies(g).startswith(lies(t))])

    def test_what_the_library_lives_from_stays(self):
        """Films, series and artists that live where a download lies, above it and below it, in a folder of the library or not."""
        self.house.roots = ["/films", "/downloads"]
        self.house.films[77] = library.film(77, "Kept", 2010) | {"path": "/downloads/Kept.2010-GRP/"}
        self.house.films[78] = library.film(78, "Deep", 2011) | {"path": "/downloads/Pack.2011-GRP/Deep"}
        self.house.artists.append({"id": 10, "artistName": "A Singer", "path": "/downloads/Singer"})
        for number, release, at in ((1, "Kept.2010-GRP", ""), (2, "Pack.2011-GRP", ""), (3, "A.Film-GRP", "/downloads/Kept.2010-GRP/A.Film-GRP"), (4, "Song-GRP", "/downloads/Singer/Song-GRP"), (5, "Free.2012-GRP", ""), (6, "Kept.2010-GRP.2", "")):
            self.came(number, release, None, at=at, share={"folder": (at or f"/downloads/{release}").rpartition("/")[0]})
        answer, lists = self.house.answer, []
        with mock.patch.object(self.house, "answer", lambda method, path, *rest: lists.append(path.rsplit("/", 1)[-1]) or answer(method, path, *rest)):
            work, kept = self.drop(1, 2, 3, 4, 5, 6)
        self.assertEqual(([w["code"] for w in work], kept), (["in_library"] * 4 + [""] * 2, {}))   # that the others lie in a folder of the library does no harm
        self.assertEqual([name for name, _ in self.deleted()], ["queue/5", "queue/6"])
        self.assertEqual((lists.count("movie"), lists.count("artist")), (1, 1), "a long list is asked for once for all of them")

    def test_a_title_that_lives_outside_of_every_folder_of_the_library(self):
        """After one was taken out of the server, or a path was typed by hand; and under another name of the same folder."""
        self.desk.settings["folders"] = [["/downloads", self.folder], ["/data", self.folder]]
        self.came(1, "Kept.2010-GRP", None)
        self.came(2, "A.Show-GRP", None)
        self.came(3, "Tv", None)
        self.house.films[77] = library.film(77, "Kept", 2010) | {"path": "/downloads/Kept.2010-GRP"}
        self.house.roots = ["/films", "/data/Tv"]
        with mock.patch.dict(library.SERIES[0], path="/data/A.Show-GRP"):
            work, kept = self.drop(1, 2, 3)
        self.assertEqual(([w["code"] for w in work], kept, self.deleted()), (["in_library", "in_library"], {3: "in_library"}, []))

    def test_the_torrents_page_keeps_it_too(self):
        self.house.roots, act = ["/films", "/downloads"], self.desk.torrents.act
        self.client.torrents = {20: torrent(20, "Box"), 21: torrent(21, "X", folder="/downloads/Box"), 22: torrent(22, "One"), 23: torrent(23, "Two")}
        self.house.films[77] = library.film(77, "Y", 2010) | {"path": "/downloads/Box/Y"}
        self.assertEqual({k["id"]: k["why"] for k in act("remove", [20, 21, 22], {"files": True}, True)["kept"]}, {20: "in_library", 21: "shared"})
        self.house.films[78] = library.film(78, "Two", 2010) | {"path": "/downloads/Two"}   # it came to live there a moment ago
        self.assertEqual({k["id"]: k["why"] for k in act("move", [23], {"folder": "/b", "data": True})["kept"]}, {23: "in_library"})
        self.house.quiet = ("movie",)
        self.refused("server_said", act, "remove", [23], {"files": True}, True)
        self.assertEqual((act("remove", [23], {"files": False})["done"], sorted(self.client.torrents)), (1, [20, 21]))

    def test_what_came_by_usenet_while_transmission_cannot_be_asked(self):
        self.came(1, "News.2010-GRP", None, protocol="usenet")
        self.anew()
        self.client.torrents = {8: torrent(8, "News.2010-GRP", PRIVATE, private=True)}   # it came after the last reading
        held = stuck.drop(self.desk, [{"server": "radarr", "n": 1}], False, False, NOW)["kept"]
        self.assertEqual([k["why"] for k in held], ["shared_guarded"])
        self.client.mute = 500
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "source_unknown"}), []))
        self.client.mute, self.desk.settings["folders"] = 0, [["/downloads", self.folder], ["/data", self.folder]]
        self.house.queue[0]["outputPath"] = "/data/News.2010-GRP"
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "shared_guarded"}), []))

    def test_a_folder_of_the_library_never_goes(self):
        self.came(1, "films", None, at="/films", share={"folder": "/"})
        self.came(2, "Above", None, at="/", share={"folder": "/"})
        self.assertEqual((self.drop(1, 2), self.deleted()), (([], {1: "in_library", 2: "in_library"}), []))
        self.assertEqual(self.look(1)["can"]["drop"], "in_library")

    def test_where_the_library_is_has_to_be_known(self):
        self.house.quiet = ("rootfolder",)
        self.came(2, "Else.2010.1080p-GRP", None)
        self.assertEqual((self.drop(2), self.deleted()), (([], {2: "server_said"}), []))
        self.house.quiet, self.house.roots = ("movie",), ["/downloads"]
        self.shelf.roots.clear()
        self.assertEqual(([w["code"] for w in self.drop(2)[0]], self.deleted()), (["server_said"], []))

    def test_a_film_that_came_to_live_there_meanwhile(self):
        self.house.roots = ["/downloads"]
        self.came(1, "One.2010-GRP", None)
        self.came(2, "Two.2010-GRP", None)
        self.assertEqual(self.drop(1)[0][0]["state"], "done")
        self.house.films[77] = library.film(77, "Two", 2010) | {"path": "/downloads/Two.2010-GRP"}
        clock = self.desk.clock
        with mock.patch.object(self.desk, "clock", lambda: clock() + stuck.HOMES + 1):
            self.assertEqual(self.drop(2)[0][0]["code"], "in_library")

    def test_not_again_and_another_one(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1)
        self.came(2, "A.Show.S01E02-GRP", 3, 32, server="sonarr")
        self.came(3, "A.Band-An.Album-GRP", 8, 8, server="lidarr")
        self.came(4, "Nobody.2001.1080p-GRP", None)
        self.house.pieces = {"episode": [episode(32, 77)], "track": [track(61, 5)]}
        for server, number, name, search in (("radarr", 1, "MoviesSearch", {"movieIds": [1]}), ("sonarr", 2, "EpisodeSearch", {"episodeIds": [32]}), ("lidarr", 3, "AlbumSearch", {"albumIds": [8]})):
            self.house.asked = []
            work, _ = self.drop(number, server=server, block=True, again=True)
            self.assertEqual((work[0]["state"], self.deleted()[0][1]["blocklist"], self.house.asked[1]), ("done", "true", ("POST", "command", {"name": name, **search})))
        work, _ = self.drop(4, block=True, again=True)
        self.assertEqual((work[0]["state"], work[0]["code"]), ("odd", "not_searched"))   # nobody knows what to look for
        self.refused("again_alone", stuck.drop, self.desk, [{"server": "radarr", "n": 1}], False, True, NOW)
        self.refused("out_of_range", stuck.drop, self.desk, [], False, False, NOW)
        self.refused("out_of_range", stuck.drop, self.desk, [{"server": "radarr", "n": 1}] * 201, False, False, NOW)

    def test_it_is_gone_from_the_page_at_once(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Movie title mismatch")
        self.came(2, "Nobody.2001.1080p-GRP", None, "Unknown Movie")
        self.shelf.queue(NOW)
        with mock.patch.object(library.House, "delete", lambda *a: {}):   # the server has not noticed it yet
            self.drop(1)
        self.assertEqual([r["n"] for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"]], [2])

    def test_one_thing_at_a_time(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1)
        self.shelf.queue(NOW)
        self.shelf.job("unpack", "x", NOW, n=1)
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "busy"}), []))
        self.refused("busy", stuck.unpack, self.desk, "radarr", 1, NOW)
        self.refused("busy", stuck._begin, self.desk, "drop", self.shelf.item("radarr", 1), NOW)   # two buttons at the same moment
        self.assertEqual(set(self.look(1)["can"].values()), {"busy"})
        self.assertEqual(self.ended(self.shelf.bring([(1, 1, None, 10)], NOW))[0]["code"], "already")


class Only(Place):
    """The only copy of a film, an episode or an album is not deleted before somebody was asked for just that one."""
    II, PACK = "Great.Voyage.II.2013.1080p-GRP", "A.Show.S01.1080p-GRP"   # a film without a file, and a download with two episodes

    def held(self, act, change):
        """What comes of a deletion when something changes between the button and the deed."""
        go, threads = self.shelf.go, []
        with mock.patch.object(self.shelf, "go", threads.append):
            done = act()
        self.assertEqual((done["kept"], len(threads)), ([], 1))
        change()
        go(threads[0])
        return [w["code"] for w in self.ended(done["work"])]

    def season(self, *files):
        """A download with the first episodes, and the file each of them has in the library."""
        self.house.shows, self.house.pieces["episode"] = [], [episode(31 + n, file) for n, file in enumerate(files) if file is not None]
        for n in range(len(files)):
            self.came(11 + n, self.PACK, 3, 31 + n, server="sonarr", downloadId=hashed(11), files=(f"e{n + 1}.mkv",), share={} if not n else None)

    def test_a_film_without_a_file(self):
        self.came(1, self.II, 4, files=("film.mkv",))
        self.anew()
        self.assertEqual(stuck.drop(self.desk, [{"server": "radarr", "n": 1}], True, False, NOW), {"work": [], "kept": [{"server": "radarr", "n": 1, "title": "Great Voyage II", "why": "only_copy", "detail": ""}]})
        self.assertEqual(self.drop(1, only=1), ([], {1: "only_copy"}), "a yes is nothing but a yes")
        self.assertEqual((self.deleted(), sorted(self.client.torrents)), ([], [1]))
        work, kept = self.drop(1, only=True)
        self.assertEqual((work[0]["state"], kept, [name for name, _ in self.deleted()], self.client.torrents), ("done", {}, ["queue/1"], {}))

    def test_the_server_is_asked_and_not_the_last_reading(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
        self.came(2, self.II, 4, files=("film.mkv",))
        self.house.films[1]["hasFile"], self.house.films[4]["hasFile"] = False, True
        self.assertEqual(self.drop(1), ([], {1: "only_copy"}))
        self.assertEqual(self.drop(2)[0][0]["state"], "done")

    def test_a_film_by_its_name(self):
        """The server did not recognise it, or took it for another one that it has."""
        self.came(1, self.II, None, files=("film.mkv",))
        self.came(2, "Great.Voyage.II.2013.720p-GRP", 1, files=("film.mkv",))
        self.assertEqual((self.drop(1), self.drop(2), self.drop(1, 2), self.deleted()), (([], {1: "only_copy"}), ([], {2: "only_copy"}), ([], {1: "only_copy", 2: "only_copy"}), []))

    def test_of_an_unknown_title_nothing_is_known(self):
        self.came(1, "Nobody.2001.1080p-GRP", None, files=("film.mkv",))
        self.came(2, "Nobody.S01E01.1080p-GRP", None, server="sonarr", files=("e1.mkv",))
        self.came(3, "Gone.2012.1080p-GRP", 99, files=("film.mkv",))   # it was taken out of the server, and the queue still has its number
        self.assertEqual([self.drop(1)[0][0]["state"], self.drop(2, server="sonarr")[0][0]["state"], self.drop(3)[0][0]["state"]], ["done"] * 3)

    def test_every_episode_of_it_counts(self):
        self.season(77, 78)
        self.assertEqual(self.drop(11, server="sonarr")[0][0]["state"], "done")
        for files, lacks in (((77, 0), "S01E02"), ((0, 0), "S01E01 \u00b7 S01E02"), ((77, None), "")):   # the last one the server says nothing of
            with self.subTest(files):
                self.season(*files)
                self.anew()
                done = stuck.drop(self.desk, [{"server": "sonarr", "n": 11}], False, False, NOW)
                self.assertEqual((done["work"], [(k["why"], k["detail"]) for k in done["kept"]]), ([], [("only_copy", lacks)]))
        self.assertEqual(self.drop(11, server="sonarr", only=True)[0][0]["state"], "done")

    def test_an_album_by_its_songs(self):
        self.came(1, "A.Band-An.Album-GRP", 8, 8, server="lidarr", files=("01.flac",))
        for songs, detail in (([track(61, 5), track(62)], "1 / 2"), ([track(61), track(62)], "2 / 2"), ([], "0 / 0")):
            self.house.pieces["track"] = songs + [{**track(63), "albumId": 9}]   # of another album
            self.anew()
            kept = stuck.drop(self.desk, [{"server": "lidarr", "n": 1}], False, False, NOW)["kept"]
            self.assertEqual([(k["why"], k["detail"]) for k in kept], [("only_copy", detail)])
        self.house.pieces["track"] = [track(61, 5), track(62, 5)]
        self.assertEqual(self.drop(1, server="lidarr")[0][0]["state"], "done")

    def test_of_many_the_only_copies_stay(self):
        """Whatever was said of `only`, and with as few questions as it can be."""
        for n in range(20, 32):
            self.house.films[n] = library.film(n, f"Extra {n}", 2012, size=n % 2 * GB)
            self.came(n, f"Extra.{n}.2012.1080p-GRP", n, files=("film.mkv",))
        answer, asked = self.house.answer, []
        with mock.patch.object(self.house, "answer", lambda method, path, *rest: asked.append(path.split("/v3/")[-1]) or answer(method, path, *rest)):
            work, kept = self.drop(*range(20, 32), only=True)
        self.assertEqual(([w["state"] for w in work], kept), (["done"] * 6, dict.fromkeys(range(20, 32, 2), "only_copy")))
        self.assertEqual((asked.count("movie"), [path for path in asked if path.startswith("movie/")]), (1, []), "one list instead of many questions")
        self.assertEqual(sorted(self.client.torrents), list(range(20, 32, 2)))

    def test_what_is_no_copy_can_go(self):
        volumes = test_crates.rar(5, [("film.mkv", FILM)], 1000)
        gap = {test_crates.new(n): data for n, data in enumerate(volumes) if n != 2}
        locked = {"film.rar": test_crates.rar(4, [("film.mkv", FILM)], flags=4)[0]}
        for what, files, media, more in (("a sample", {"sample.mkv": FILM}, None, {}), ("one in its folder", {"Sample/a.mkv": FILM}, None, {}), ("a fake", {"film.mkv": b"MZ" + bytes(5000)}, None, {}), ("an empty file", {"film.mkv": b""}, None, {}), ("a program", {"film.exe": b"MZ" + bytes(900), "read.txt": b"x"}, None, {}),
                                         ("a half", {"film.mkv": FILM}, facts(minutes=40), {}), ("only papers", {"film.nfo": b"x"}, None, {}), ("a disc too small for a film", {"film.iso": bytes(5000)}, None, {}), ("a damaged archive", {"film.zip": b"PK\3\4" + bytes(500)}, None, {}), ("a piece is missing", gap, None, {}),
                                         ("a password", locked, None, {}), ("an archive with a program", "film.exe", None, {}), ("half of it came", {"film.mkv": FILM}, None, {"left": GB}), ("an archive that is called a film", {"film.avi": b"PK\3\4" + bytes(5000)}, None, {}), ("another one", {"film.mp4": b"Rar!\x1a\7" + bytes(5000)}, None, {}),
                                         ("a text that is called a film", {"film.mkv": b"<html>Get the film here</html>" * 200}, None, {}), ("nothing but zeros", {"film.mp4": bytes(50_000)}, None, {}), ("a program of Linux", {"film.mkv": b"\x7fELF" + bytes(5000)}, None, {}), ("a small image", {"film.img": bytes(5000), "film.bin": bytes(5000)}, None, {}), ("music beside nothing", {"theme.mp3": b"ID3" + bytes(5000)}, None, {})):
            with self.subTest(what):
                self.house.queue, self.house.asked, release = [], [], f"{self.II}.{what.replace(' ', '.')}"
                self.came(1, release, 4, share={k: v for k, v in more.items()})
                if isinstance(files, str):
                    self.pack(f"{release}/film.zip", [(files, b"MZ" + bytes(900))])
                else:
                    for name, data in files.items():
                        self.lay(f"{release}/{name}", data)
                with mock.patch.object(stuck.media, "facts", lambda path: media) if media else mock.MagicMock():
                    work, kept = self.drop(1)
                self.assertEqual(([w["state"] for w in work], kept, len(self.deleted())), (["done"], {}, 1))

    def test_what_is_a_copy_stays(self):
        volumes = {test_crates.new(n): data for n, data in enumerate(test_crates.rar(5, [("film.mkv", FILM)], 1000))}
        for what, files, media in (("a disc", {"BDMV/STREAM/00001.m2ts": b"x", "BDMV/index.bdmv": b"x"}, None), ("an old disc", {"VIDEO_TS/VTS_01_1.VOB": b"x"}, None), ("a disc in one file", {"film.iso": bytes(5000)}, None), ("with a program beside it", {"film.mkv": FILM, "codec.exe": b"MZ" + bytes(900)}, None),
                                   ("an archive", volumes, None), ("one nobody here can read", {"film.7z": b"7z"}, None), ("in two halves", {"film.cd1.mkv": FILM, "film.cd2.mkv": FILM}, facts(minutes=45)), ("without its length", {"film.mkv": FILM}, facts(minutes=None)), ("a little shorter", {"film.mkv": FILM}, facts(minutes=80)),
                                   ("a large sample beside it", {"film.mkv": FILM, "sample.mkv": FILM * 3}, None), ("a fake beside it", {"a.mkv": b"MZ" + bytes(9000), "film.mkv": FILM}, None), ("an image", {"film.img": bytes(5000)}, None), ("one with its table", {"film.bin": bytes(5000), "film.cue": b"x"}, None), ("another image", {"film.mdf": bytes(5000), "film.mds": b"x"}, None), ("and another", {"film.nrg": bytes(5000)}, None),
                                   ("a film in pieces", {"film.mp4": b"\0\0\0\x18stypmsdh" + bytes(5000)}, None), ("one with a label", {"film.avi": b"ID3\3\0" + bytes(5000)}, None), ("a tape", {"film.dv": b"\x1f\7\0" + bytes(5000)}, None), ("of a camera", {"film.mxf": b"\6\x0e+4" + bytes(5000)}, None), ("a rare one", {"film.nut": b"nut/multimedia" + b"\0\1" * 2500}, None),
                                   ("an archive in an archive", {"film.zip": None}, None)):
            with self.subTest(what), mock.patch.object(stuck.threats, "IMAGE", 1000):
                self.house.queue, release = [], f"{self.II}.{what.replace(' ', '.')}"
                self.came(1, release, 4)
                for name, data in files.items():
                    if data is None:
                        self.pack(f"{release}/{name}", [*volumes.items()])
                    else:
                        self.lay(f"{release}/{name}", data)
                with mock.patch.object(stuck.media, "facts", lambda path: media) if media else mock.MagicMock():
                    self.assertEqual((self.drop(1), self.deleted()), (([], {1: "only_copy"}), []))

    def test_what_is_music(self):
        """Albums come in more kinds than films, and a concert is one as well."""
        self.house.pieces["track"] = [track(61), track(62)]
        for n, (what, files, stays) in enumerate((("songs", ["01.flac"], True), ("a disc", ["album.iso"], True), ("a disc with sound", ["AUDIO_TS/ATS_01_1.AOB", "AUDIO_TS/ATS_01_0.IFO"], True), ("its pieces", ["ATS_01_1.AOB"], True), ("a concert", ["concert.mkv"], True), ("a concert on a disc", ["BDMV/STREAM/00001.m2ts"], True), ("an old concert", ["VIDEO_TS/VTS_01_1.VOB"], True),
                                                  ("a book", ["book.m4b"], True), ("rare kinds", ["01.tta"], True), ("rarer", ["01.mpc"], True), ("old", ["01.mp2"], True), ("another", ["01.tak"], True), ("older", ["01.shn"], True), ("an image", ["album.nrg"], True), ("with its table", ["album.bin", "album.cue"], True), ("of an unknown kind", ["album.sacd"], True),
                                                  ("papers", ["album.cue", "album.log", "cover.jpg", "read.txt", "Site.url"], False), ("a program", ["Album.exe"], False), ("nothing", [], False)), 1):
            for seen in (True, False):
                with self.subTest(what, seen=seen), mock.patch.object(stuck, "SONG", 4000):
                    self.house.albums, self.client.torrents, release = [], {}, f"A.Band-An.Album.{n}.{seen}-GRP"
                    self.came(1, release, 8, 8, server="lidarr")
                    for name in files:
                        self.lay(f"{release if seen else 'elsewhere'}/{name}", b"MZ" + bytes(5000) if name.endswith("exe") else b"\1\2" * 2500)
                    self.client.torrents[1]["files"] = [{"name": f"{release}/{name}", "length": 5000, "bytesCompleted": 5000} for name in files or ["read.txt"]]
                    self.assertEqual(self.drop(1, server="lidarr")[1], {1: "only_copy"} if stays else {})

    def test_how_long_it_should_be(self):
        """Half of an episode is none. Of something short the servers often do not know how long it is, and then it counts."""
        for runtime, minutes, stays in ((50, 20, False), (50, 31, True), (30, 10, True), (0, 5, True)):
            self.season(0)
            self.house.pieces["episode"][0]["runtime"] = runtime
            with mock.patch.object(stuck.media, "facts", lambda path: facts(minutes=minutes)):
                self.assertEqual(self.drop(11, server="sonarr")[1], {11: "only_copy"} if stays else {}, (runtime, minutes))

    def test_a_folder_the_desk_does_not_see(self):
        """Then it goes by the names that Transmission has, and what nobody can look into is a copy."""
        def holds(*names, done=True):
            self.client.torrents[1]["files"] = [{"name": f"{self.II}/{name}", "length": 10**9, "bytesCompleted": 10**9 if done else 5} for name in names]
        self.came(1, self.II, 4)
        for names, done in (((), True), (("film.mkv",), True), (("film.part1.rar",), True), (("BDMV/STREAM/00001.m2ts",), True), (("film.iso", "setup.exe"), True)):
            holds(*names, done=done)
            self.assertEqual(self.drop(1), ([], {1: "only_copy"}), names)
        for names, done in ((("sample.mkv",), True), (("film.exe", "film.nfo"), True), (("film.mkv",), False)):
            self.house.queue = []
            self.came(1, self.II, 4)
            holds(*names, done=done)
            self.assertEqual(self.drop(1)[0][0]["state"], "done", names)

    def test_while_it_is_checked_it_counts_as_whole(self):
        self.came(1, self.II, 4, share={"left": GB, "status": 2})
        self.assertEqual((self.drop(1), self.deleted()), (([], {1: "only_copy"}), []))

    def test_a_server_that_is_silent(self):
        self.came(1, self.II, 4, files=("film.mkv",))
        self.came(2, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
        self.came(4, "A.Band-An.Album-GRP", 8, 8, server="lidarr", files=("01.flac",))
        self.season(77, 78)
        for quiet, server, number in (("movie", "radarr", 1), ("movie", "radarr", 2), ("episode", "sonarr", 11), ("track", "lidarr", 4)):
            self.house.quiet = (quiet,)
            self.assertEqual(self.drop(number, server=server), ([], {number: "server_said"}), quiet)
        self.house.quiet = ("movie",)
        self.assertEqual((self.drop(1, 2), self.deleted()), (([], {1: "server_said", 2: "server_said"}), []))

    def test_an_answer_that_is_none(self):
        """A list that comes as something else is no library without films."""
        self.came(1, "Gone.2012.1080p-GRP", 99, files=("film.mkv",))
        answer = self.house.answer
        with mock.patch.object(self.house, "answer", lambda method, path, *rest: {"message": "starting"} if path.endswith("/movie") else answer(method, path, *rest)):
            self.assertEqual((self.drop(1), self.deleted()), (([], {1: "server_said"}), []))

    def test_it_is_asked_once_more_right_before(self):
        def lost(*numbers):
            for n in numbers:
                self.house.films[n]["hasFile"] = False
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
        self.came(2, "Great.Voyage.2010.1080p-GRP", 3, files=("film.mkv",))
        self.anew()
        rows = [{"server": "radarr", "n": n} for n in (1, 2)]
        self.assertEqual(self.held(lambda: stuck.drop(self.desk, rows[:1], False, False, NOW), lambda: lost(1)), ["only_copy"])
        self.house.films[1]["hasFile"] = True
        with mock.patch.object(stuck, "COUNTS", -1):   # so long ago that what was said of all of them counts no more
            self.assertEqual(self.held(lambda: stuck.drop(self.desk, rows, False, False, NOW), lambda: lost(1, 3)), ["only_copy", "only_copy"])
            self.house.films[1]["hasFile"] = self.house.films[3]["hasFile"] = True
            self.assertEqual(self.held(lambda: stuck.drop(self.desk, rows, False, False, NOW), lambda: setattr(self.house, "quiet", ("movie",))), ["server_said", "server_said"])
        self.assertEqual(self.deleted(), [])

    def test_a_torrent_that_is_added_while_the_servers_are_asked(self):
        """What the servers are asked takes its time. Whoever adds a torrent of a private tracker to the same files meanwhile
        does not lose them."""
        answer, due = self.house.answer, []

        def late(method, path, *rest):
            out = answer(method, path, *rest)
            if due and path.split("/v3/")[-1].startswith("movie"):
                name, folder = due.pop()
                self.client.torrents[9] = torrent(9, name, PRIVATE, private=True, folder=folder)
            return out
        with mock.patch.object(self.house, "answer", late):
            self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
            self.came(2, "Great.Voyage.2010.1080p-GRP", 3, files=("film.mkv",))
            self.came(3, "The.Dubbed.One.2004.720p-GRP", 1, protocol="usenet", at="/downloads/all/news")
            self.lay("all/news/film.mkv")
            for numbers, name, folder in (((1,), "The.Dubbed.One.2004.1080p-GRP", "/downloads"), ((1, 2), "The.Dubbed.One.2004.1080p-GRP", "/downloads"), ((3,), "news", "/downloads/all")):
                with self.subTest(numbers), mock.patch.object(stuck, "COUNTS", -1):   # of many as well, when what was said before counts no more
                    self.client.torrents.pop(9, None)
                    self.house.asked.clear()
                    self.anew()
                    codes = self.held(lambda: stuck.drop(self.desk, [{"server": "radarr", "n": n} for n in numbers], False, False, NOW), lambda: due.append((name, folder)))
                    self.assertEqual((codes[0], due, [name for name, _ in self.deleted()]), ("shared_guarded", [], ["queue/2"] if len(numbers) > 1 else []))
            self.client.torrents.pop(9, None)
            self.anew()
            due.append(("The.Dubbed.One.2004.1080p-GRP", "/downloads"))
            done = self.desk.torrents.act("remove", [1], {"files": True}, True)
            self.assertEqual((done["done"], [k["why"] for k in done["kept"]], sorted(self.client.torrents)), (0, ["shared_guarded"], [1, 9]))

    def test_a_torrent_that_changes_while_the_servers_are_asked(self):
        """What was said of it was said of something else."""
        answer, due = self.house.answer, []

        def late(method, path, *rest):
            out = answer(method, path, *rest)
            if due and path.split("/v3/")[-1].startswith("movie"):
                due.pop()()
            return out
        with mock.patch.object(self.house, "answer", late):
            for change, page, desk in ((lambda: self.client.torrents.pop(1), "gone", "source_unknown"), (lambda: self.client.torrents[1].update(downloadDir="/other"), "busy", "")):
                self.house.queue, self.client.torrents = [], {}
                self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
                self.anew()
                due.append(change)
                done = self.desk.torrents.act("remove", [1], {"files": True}, True)
                self.assertEqual((done["done"], [k["why"] for k in done["kept"]]), (0, [page]))
                self.client.torrents[1] = torrent(1, "The.Dubbed.One.2004.1080p-GRP")
                self.anew()
                self.assertEqual(self.held(lambda: stuck.drop(self.desk, [{"server": "radarr", "n": 1}], False, False, NOW), lambda: due.append(change)), [desk])

    def test_a_queue_that_is_late(self):
        """An album that was asked for a moment ago is in no older answer, and its torrent would go as one of nobody."""
        self.came(1, "Nobody.2001.1080p-GRP", None)
        self.anew()
        self.came(4, "Some-Name-GRP", 8, 8, server="lidarr", files=("01.flac",))   # only the queue of the server knows what it is
        hold, answer = threading.Event(), self.house.answer
        self.addCleanup(hold.set)

        def slow(method, path, *rest):
            if path.endswith("v1/queue"):
                hold.wait(20)
            return answer(method, path, *rest)
        act = self.desk.torrents.act
        with mock.patch.object(self.house, "answer", slow), mock.patch.object(stuck, "PATIENCE", .5), mock.patch("mediacontrol.shelf.MOMENT", .05):
            self.desk.shelf.asked = 0
            with self.assertRaises(Silent) as said:
                act("remove", [4], {"files": True}, True)
            self.assertEqual((said.exception.code, said.exception.detail, sorted(self.client.torrents)), ("server_slow", "Lidarr", [1, 4]))
            hold.set()
            end = time.monotonic() + 20
            while self.shelf.asking and time.monotonic() < end:
                time.sleep(.01)
        self.assertEqual([k["why"] for k in act("remove", [4], {"files": True}, True)["kept"]], ["only_copy"])

    def test_a_queue_that_is_being_asked_for_already(self):
        """What it told before the album was asked for is no answer to whoever comes after that."""
        self.came(1, "Nobody.2001.1080p-GRP", None)
        self.anew()
        under, hold, answer = threading.Event(), threading.Event(), self.house.answer
        self.addCleanup(hold.set)

        def slow(method, path, *rest):
            out = json.loads(json.dumps(answer(method, path, *rest)))
            if path.endswith("v1/queue") and not under.is_set():
                under.set()
                hold.wait(20)
            return out
        with mock.patch.object(self.house, "answer", slow), mock.patch("mediacontrol.shelf.MOMENT", .05):
            self.shelf.asked = 0
            self.shelf.queue(self.desk.clock())
            self.assertTrue(under.wait(20))
            self.came(4, "Some-Name-GRP", 8, 8, server="lidarr", files=("01.flac",))
            threading.Timer(.2, hold.set).start()
            self.assertEqual([k["why"] for k in self.desk.torrents.act("remove", [4], {"files": True}, True)["kept"]], ["only_copy"])

    def test_the_other_guards_come_first(self):
        self.came(1, self.II, 4, files=("film.mkv",), share={"private": True, "host": PRIVATE})
        self.came(2, "Great.Voyage.II.2013.720p-GRP", 4, at="/films/Great Voyage II", share={"folder": "/films"})
        self.came(3, "Great.Voyage.II.2013.2160p-GRP", 4, share=None)
        self.house.films[4]["path"] = "/films/Great Voyage II"
        self.assertEqual([self.drop(n)[1] for n in (1, 2, 3)], [{1: "guarded"}, {2: "in_library"}, {3: "source_unknown"}])
        self.assertEqual([self.drop(n, only=True)[1] for n in (1, 3)], [{1: "guarded"}, {3: "source_unknown"}])
        self.assertEqual(([w["code"] for w in self.drop(2, only=True)[0]], self.deleted()), (["in_library"], []))
        self.came(4, "Great.Voyage.II.2013.480p-GRP", 4)
        self.house.quiet = ("artist",)   # where the artists live is not known at the moment, and the film stays all the same
        self.assertEqual((self.drop(4)[1], self.deleted()), ({4: "only_copy"}, []))

    def test_what_shares_its_files_with_an_only_copy(self):
        self.came(1, "Twin-GRP", 1, files=("film.mkv",))
        self.came(2, "Twin-GRP", 4)
        self.assertEqual((self.drop(1, 2), self.deleted()), (([], {1: "shared", 2: "only_copy"}), []))
        self.house.films[4]["hasFile"] = True
        self.anew()
        with mock.patch.object(stuck, "COUNTS", -1):
            codes = self.held(lambda: stuck.drop(self.desk, [{"server": "radarr", "n": n} for n in (1, 2)], False, False, NOW), lambda: self.house.films[4].update(hasFile=False))
        self.assertEqual((codes, self.deleted()), (["shared", "only_copy"], []))

    def test_what_came_by_usenet(self):
        self.came(1, self.II, 4, protocol="usenet", at=f"/downloads/all/{self.II}", files=())
        self.lay(f"all/{self.II}/film.mkv")
        self.came(2, "All.2001-GRP", None, protocol="usenet", at="/downloads/all")
        self.assertEqual((self.drop(1), self.drop(2), self.deleted()), (([], {1: "only_copy"}), ([], {2: "only_copy"}), []))   # a folder goes with all that is in it
        self.assertEqual(self.drop(1, only=True)[0][0]["state"], "done")
        self.assertEqual(self.drop(2)[0][0]["state"], "done")

    def test_the_torrents_page(self):
        act = self.desk.torrents.act
        self.came(1, "Some.Name-GRP", 4, files=("film.mkv",))   # the queue knows for which film it is
        self.client.torrents |= {2: torrent(2, self.II), 3: torrent(3, "The.Dubbed.One.2004.1080p-GRP"), 4: torrent(4, "Nobody.2001.1080p-GRP"), 5: torrent(5, self.II + ".5", left=GB)}
        self.season(77, 0)
        self.anew()

        def why(ids, **more):
            return {k["id"]: k["why"] for k in act("remove", ids, {"files": True}, True, **more)["kept"]}
        self.assertEqual((why([1]), why([2]), why([11]), why([2], only=1)), ({1: "only_copy"}, {2: "only_copy"}, {11: "only_copy"}, {2: "only_copy"}))
        self.assertEqual(why([1, 2, 3, 4, 5, 11], only=True), {1: "only_copy", 2: "only_copy", 11: "only_copy"})
        self.assertEqual(sorted(self.client.torrents), [1, 2, 11])
        self.assertEqual((why([2], only=True), act("remove", [11], {"files": False})["done"], sorted(self.client.torrents)), ({}, 1, [1]))
        for quiet in ("movie", "queue"):   # without the queues nobody knows whose a torrent is
            self.house.quiet, self.shelf.asked = (quiet,), 0
            self.refused("server_said", act, "remove", [1], {"files": True}, True)
        self.assertEqual(sorted(self.client.torrents), [1])

    def test_the_torrents_page_with_its_guards(self):
        self.client.torrents = {1: torrent(1, self.II, PRIVATE, private=True), 2: torrent(2, "Twin-GRP"), 3: torrent(3, "Twin-GRP", host="open.example.net")}
        self.came(2, "Twin-GRP", 4)
        self.anew()
        act = self.desk.torrents.act
        self.assertEqual([k["why"] for k in act("remove", [1], {"files": True}, True, only=True)["kept"]], ["guarded"])
        self.assertEqual([k["why"] for k in act("remove", [2], {"files": True}, True, only=True)["kept"]], ["shared"])
        self.assertEqual({k["id"]: k["why"] for k in act("remove", [2, 3], {"files": True}, True)["kept"]}, {2: "only_copy", 3: "shared"})
        self.assertEqual(len(self.client.torrents), 3)

    def test_what_the_pages_are_told_before(self):
        self.came(1, self.II, 4, files=("film.mkv",))
        self.came(2, "The.Dubbed.One.2004.1080p-GRP", 1, files=("film.mkv",))
        self.came(3, "Nobody.2001.1080p-GRP", None, files=("film.mkv",))
        self.came(4, "Great.Voyage.II.2013.720p-GRP", 4, files=("sample.mkv",))
        self.assertEqual([self.look(n)["copy"] for n in (1, 2, 3, 4)], ["only", "has", "unknown", "none"])
        self.assertEqual(self.look(1)["can"]["drop"], "", "the button is there: somebody can want it all the same")
        self.house.quiet = ("movie",)
        self.assertEqual(self.look(1)["copy"], "")
        rows = {r["id"]: r["known"] for r in self.desk.torrents.page(NOW)["rows"]}
        self.assertEqual((rows, self.desk.torrents.one(3)["known"], self.desk.torrents.one(1)["known"]), ({1: True, 2: True, 3: False, 4: True}, False, True))


class Looking(Place):
    def test_a_film_beside_the_one_that_is_there(self):
        self.came(1, "The.Dubbed.One.2004.2160p.WEB-DL-GRP", 1, "Movie title mismatch", files=("film.mkv", "Sample/sample.mkv", "film.nfo", "film.srt"), quality="WEBDL-2160p", resolution=2160, share={"host": OPEN})
        one = self.look(1, media=facts(3840, 109.5, ("eng", "ara"), hdr="dv"))
        self.assertEqual((one["title"], one["sub"], one["art"], one["advice"], one["silent"]), ("The Dubbed One", "2004", "r1", "sharper", []))
        self.assertEqual(one["has"], {"file": 10, "sharp": "1080p", "quality": "Bluray-1080p", "size": 8 * GB, "minutes": 110.0, "spoken": ["Russian"], "sound": None})
        self.assertEqual({k: one["new"][k] for k in ("sharp", "minutes", "spoken", "hdr", "group", "sure", "right")}, {"sharp": "4K", "minutes": 109.5, "spoken": ["English", "Arabic"], "hdr": "dv", "group": "GRP", "sure": True, "right": True})
        self.assertEqual((one["source"], one["torrent"]["part"], one["torrent"]["seeds"], one["torrent"]["secs"]), ({"site": "example.com", "private": False, "guarded": False, "kind": "torrent", "known": True, "page": f"https://{OPEN}/torrents/1"}, 100, 12, 7200))
        self.assertEqual((one["files"]["from"], one["files"]["count"], {f["name"]: f["kind"] for f in one["files"]["rows"]}), ("disk", 4, {"film.mkv": "film", "Sample/sample.mkv": "sample", "film.nfo": "other", "film.srt": "subtitle"}))
        self.assertEqual(one["can"], {"take": "", "who": "", "unpack": "not_packed", "verify": "", "drop": ""})

    def test_one_word_of_advice(self):
        self.came(1, "Great.Voyage.II.2013.1080p-GRP", 4, "Movie title mismatch", files=("film.mkv",))
        self.came(2, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file", files=("film.mkv",))
        self.came(3, "Great.Voyage.2010.1080p-GRP", 3, "Not an upgrade for existing movie file", files=("film.mkv",))
        self.came(4, "Nobody.2001.1080p-GRP", None, "Unknown Movie", files=("film.mkv",))
        self.came(5, "Great.Voyage.2010.UHD-GRP", 3, "Movie title mismatch", files=("BDMV/STREAM/00001.m2ts",))
        self.came(6, "Night.Fear.2015.1080p-GRP", 5, "Sample", files=("sample.mkv",))
        self.came(7, "Night.Fear.2015.2160p-GRP", 5, "Unable to parse file", files=("film.exe",))
        self.came(8, "Night.Fear.2015.720p-GRP", 5, "Movie title mismatch", files=("film.mkv",), share={"left": GB})
        self.came(9, "Night.Fear.2015.480p-GRP", 5, "Movie file already imported", files=("film.mkv",))
        self.came(10, "Night.Fear.2015.DVD-GRP", 5, "No files found are eligible for import", files=("film.nfo",))
        for number, media, wished in ((1, facts(), "take"), (1, facts(real=False), "fake"), (1, facts(minutes=60), "broken"), (2, facts(), "language"), (2, facts(sound=("ita",)), "worse"), (2, facts(sound=("",)), "language"), (3, facts(), "worse"), (3, facts(3840), "worse"), (4, facts(), "who"), (5, facts(), "disc"), (6, None, "sample"),
                                      (7, None, "fake"), (8, facts(), "wait"), (9, facts(), "done"), (10, None, "broken")):
            self.assertEqual(self.look(number, media=media)["advice"], wished, (number, media))
        self.assertEqual([(t["file"], t["level"], t["download"]) for t in self.look(7)["threats"]], [("film.exe", "danger", {"server": "radarr", "n": 7})])   # the same rules say it, and the same finding stands on the page of the suspicious files
        self.assertEqual(self.look(1)["threats"], [])
        self.assertEqual({r["n"]: r["threat"] for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"] if r["threat"]}, {7: "danger"})
        self.came(11, "Great.Voyage.Both.2160p-GRP", 3, "Movie title mismatch", files=("one.mkv", "two.mkv"), share={"left": 0})
        both = self.look(11, media=facts(720))   # of two films nobody knows which one it is, so only the name of the download counts
        self.assertEqual((both["advice"], both["new"]["sure"], both["new"]["sharp"]), ("worse", False, "1080p"))
        self.assertEqual((self.look(5)["can"]["take"], self.look(6)["can"]["take"], self.look(8)["can"]["take"], self.look(4)["can"]["take"]), ("disc", "no_file", "not_whole", ""))

    def test_no_word_that_is_somebodys_leaves_the_desk(self):
        self.came(1, "Kept.2010.1080p-GRP", None, f"Failed at https://{PRIVATE}/{KEY}/get", share={"private": True, "host": PRIVATE, "error": 3, "errorString": f"no answer at https://{PRIVATE}/{KEY}/announce"}, indexer=f"https://{PRIVATE}/{KEY}")
        told = json.dumps([self.look(1), rooms.downloads(self.desk, NOW)])
        self.assertNotIn(KEY, told)
        self.assertNotIn(transmission.PASSWORD, told.replace(library.KEY, ""))
        self.assertIn("example.org", told)

    def test_an_odd_value_costs_no_page(self):
        """Half a letter in a name, and numbers that are none."""
        self.came(1, "Odd\ud800.2010.1080p-GRP", None, "Unknown Movie", size=float("inf"), outputPath=5)
        self.anew()
        row = [r for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"]][0]
        self.assertEqual((row["size"], self.shelf.rows[0]["path"], stuck.rights(self.desk, NOW)[:1]), (0, "5", stuck.rights(self.desk, NOW)[:1]))

    def test_an_episode_beside_what_is_there(self):
        """What the advice says and what is chosen beforehand, for one file each."""
        house = self.house.files["episodefile"]
        house[78] = {**house[77], "id": 78, "quality": {"quality": {"name": "WEBDL-720p", "resolution": 720}}}
        house[79] = {**house[77], "id": 79, "quality": {"quality": {"name": "WEBDL-2160p", "resolution": 2160}}}
        self.came(1, "A.Show.S01E01E02.1080p-GRP", 3, 31, "x", server="sonarr", files=("e1.mkv",))
        offer = {"path": "/downloads/A.Show.S01E01E02.1080p-GRP/e1.mkv", "relativePath": "e1.mkv", "size": 2 * GB, "series": {"id": 3, "title": "A Show"}, "quality": {"quality": {"name": "WEBDL-1080p", "resolution": 1080}}, "languages": [{"id": 1, "name": "English"}]}
        german, sample, lower = [{"id": 4, "name": "German"}], {"reason": "Unable to determine if file is a sample"}, {"reason": "Not an upgrade for existing episode file(s)"}
        for given, files, advice, fits in (({}, (78, 0), "take", True), ({"rejections": [lower]}, (78, 0), "take", False), ({}, (78, 79), "worse", False), ({}, (78,), "sharper", True), ({"languages": german}, (78,), "worse", False),
                                           ({"languages": german}, (0,), "take", True), ({"rejections": [sample, lower]}, (79,), "worse", False)):
            self.house.offers[hashed(1)] = [{**offer, "episodes": [library.episode(31 + i, file) for i, file in enumerate(files)], "rejections": [], **given}]
            one = self.look(1, "sonarr")
            self.assertEqual((one["advice"], one["rows"][0]["fits"]), (advice, fits), (given, files))
        self.assertTrue(self.look(1, "sonarr")["bin"])
        for number, quiet in ((99, ()), (77, ("episodefile",))):   # there is a file, and nothing more is told of it
            self.house.quiet, self.house.offers[hashed(1)] = quiet, [{**offer, "episodes": [library.episode(31, number)], "rejections": []}]
            one = self.look(1, "sonarr")
            self.assertEqual((one["advice"], one["rows"][0]["fits"], one["has"]["file"], one["has"]["sharp"], one["has"]["spoken"]), ("unknown", False, number, "", []))
        self.house.quiet = ("manualimport", "config")
        one = self.look(1, "sonarr")
        self.assertEqual((one["advice"], one["bin"]), ("unknown", False))   # nobody knows what the library has of it, and whether it could be had back

    def test_no_advice_from_a_server_that_said_nothing(self):
        self.came(5, "A.Show.S01E01.1080p-GRP", 3, 31, "Not an upgrade for existing episode file", server="sonarr", files=("a.mkv",))
        self.anew()
        self.house.quiet = ("manualimport",)
        one = self.look(5, "sonarr")
        self.assertEqual((self.shelf.item("sonarr", 5)["cause"], one["advice"], len(one["silent"])), ("worse", "unknown", 1))

    def test_a_library_that_is_read_again_meanwhile(self):
        self.came(1, "Great.Voyage.II.2013.1080p-GRP", 4, "Movie title mismatch", files=("film.mkv",))
        real = self.house.answer

        def answer(method, path, *rest):
            if path.endswith("/movie/4"):
                self.shelf.stamp = None
            return real(method, path, *rest)
        self.house.answer = answer
        self.assertEqual(self.look(1, media=facts())["advice"], "take")

    def test_a_server_that_is_still_being_asked(self):
        """Right after a start the rows of the other one are there already."""
        self.came(1, "Great.Voyage.II.2013.1080p-GRP", 4, "Movie title mismatch")
        self.came(5, "A.Show.S01E01.1080p-GRP", 3, 31, "Not an upgrade", server="sonarr", files=("a.mkv",))
        self.anew()
        self.shelf.rows = [i for i in self.shelf.rows if i["server"] == "radarr"]
        self.shelf.asked = 0
        self.assertEqual(stuck.examine(self.desk, "sonarr", 5, NOW)["n"], 5)

    def test_a_film_under_the_name_of_another(self):
        self.came(1, "Night.Fear.2015.2160p-GRP", 4, "Found matching movie via grab history, but release was matched to movie by ID", files=("film.mkv",))
        self.came(2, "Great.Voyage.Two.2013.2160p-GRP", 4, "Movie title mismatch", files=("film.mkv",))
        self.assertEqual([self.look(n, media=facts(3840))["advice"] for n in (1, 2)], ["who", "take"])

    def test_what_is_whole_is_never_called_broken(self):
        """Archives that the desk does not see or cannot read, and films with another ending."""
        self.came(1, "Night.Fear.2015.1080p-GRP", 5, "No files found are eligible for import", at="/elsewhere/Night.Fear.2015.1080p-GRP")
        self.client.torrents[1]["files"] = [{"name": f"Night.Fear.2015.1080p-GRP/film.{end}", "length": GB, "bytesCompleted": GB} for end in ("rar", "r00", "r01")]
        one = self.look(1)
        self.assertEqual((one["advice"], one["can"]["unpack"]), ("unpack", "no_right"))
        self.came(2, "Night.Fear.2015.7z-GRP", 5, "No files found are eligible for import", files=("film.7z",))
        self.came(3, "Night.Fear.2015.Part-GRP", 5, "No files found are eligible for import", files=("film.r00", "film.r01"))
        self.came(4, "Night.Fear.2015.Old-GRP", 5, "Movie title mismatch", files=("film.rmvb",))
        self.came(5, "Night.Fear.2015.DVD-GRP", 5, "Movie title mismatch", files=("VTS_01_1.VOB", "VTS_01_2.VOB"))
        self.assertEqual([self.look(n)["advice"] for n in (2, 3, 4, 5)], ["unpack", "broken", "worse", "disc"])
        self.came(6, "Night.Fear.2015.CDs-GRP", 5, "Movie title mismatch", files=("Night.Fear.2015.CD1.mkv", "Night.Fear.2015.CD2.mkv"))
        self.came(7, "Night.Fear.2015.ISO-GRP", 5, "Movie title mismatch", files=("night_dvd1.ISO", "night_dvd2.ISO"))
        self.assertEqual([(one["advice"], one["can"]["take"]) for one in map(self.look, (6, 7))], [("halves", "halves"), ("disc", "disc")])
        for name, code in (("Night.Fear.2015.CD{}.mkv", "halves"), ("night_dvd{}.ISO", "disc")):
            self.house.pack = [(name.format(n), 40) for n in (1, 2)]
            self.assertEqual(self.ended(self.shelf.bring([(6, 5, None, 50)], NOW))[0]["code"], code)
            self.assertIn(("radarr", 6), self.shelf.in_vain())
        self.house.pack = [("VTS_01_1.VOB", 40), ("VTS_01_2.VOB", 40)]
        self.assertEqual(self.ended(self.shelf.bring([(5, 5, None, 50)], NOW))[0]["code"], "no_file")

    def test_a_folder_that_is_named_like_a_film(self):
        name = "Night.Fear.2015.1080p-GRP.mkv"
        self.came(1, name, 5, "Movie title mismatch", files=("film.mkv",))
        self.anew()
        self.ended(self.shelf.bring([(1, 5, None, 50)], NOW))
        self.assertEqual([body["files"][0]["path"] for method, call, body in self.house.asked if call == "command" and body["name"] == "ManualImport"], [f"/downloads/{name}/film.mkv"])

    def test_a_guarded_one_says_why_it_stays(self):
        self.came(1, "Kept.2010.1080p-GRP", None, files=("film.mkv",), share={"private": True, "host": PRIVATE})
        self.came(2, "Twin.2010.1080p-GRP", None)
        self.client.torrents[3] = torrent(3, "Twin.2010.1080p-GRP")
        one, twin = self.look(1), self.look(2)
        self.assertEqual((one["source"]["guarded"], one["can"]["drop"], one["can"]["verify"], one["can"]["take"]), (True, "guarded", "guarded", ""))
        self.assertEqual((twin["can"]["drop"], twin["can"]["verify"]), ("shared", ""))
        self.desk.set_server("transmission", "", "")
        self.assertEqual({k: v for k, v in self.look(1)["can"].items() if k in ("drop", "verify")}, {"drop": "source_unknown", "verify": "no_transmission"})

    def test_a_part_that_is_silent_does_not_lose_the_others(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade", files=("film.mkv",))
        self.house.quiet = ("manualimport", "movie")
        one = self.look(1, media=facts())
        self.assertEqual((one["rows"], one["has"]["sharp"], one["new"]["sharp"], one["torrent"]["id"], one["silent"]), ([], "1080p", "1080p", 1, [{"code": "server_said", "detail": "database is locked"}]))
        self.house.quiet, self.client.mute = (), True
        one = self.look(1, media=facts())
        self.assertEqual((one["advice"], one["can"]["drop"], len(one["silent"])), ("language", "source_unknown", 1))
        with mock.patch.object(stuck, "PATIENCE", .2), mock.patch.object(stuck, "_disk", lambda *a: time.sleep(1)):
            one = self.look(1)
        self.assertIn({"code": "disk_slow", "detail": ""}, one["silent"])
        self.refused("gone", stuck.examine, self.desk, "radarr", 99, NOW)

    def test_a_name_that_is_not_in_utf_8(self):
        self.came(1, "Old.2010.1080p-GRP", None, files=("caf\udce9.mkv",))
        one = self.look(1, media=facts())
        self.assertEqual((one["files"]["rows"][0]["name"], one["media"]["width"]), ("caf?.mkv", 1920))
        self.assertTrue(json.dumps(one, ensure_ascii=False).encode("utf-8"))   # as the pages get it
        with mock.patch.object(crates, "unpack", side_effect=crates.Packed("packed_damaged", "caf\udce9.r01")), self.assertRaises(Refused) as said:
            stuck._unpack(self.desk, {}, self.shelf.item("radarr", 1), [{"size": 1}])
        self.assertEqual(said.exception.detail, "caf?.r01")

    def test_a_folder_that_the_desk_does_not_see(self):
        self.came(1, "Far.2010.1080p-GRP", None)
        self.assertEqual([(f["name"], f["kind"]) for f in self.look(1)["files"]["rows"]], [("film.mkv", "film"), ("film.nfo", "other")])
        self.desk.set_server("transmission", "", "")
        one = self.look(1)
        self.assertEqual((one["files"]["from"], one["files"]["rows"][1], one["rights"]["read"], one["media"]), ("server", {"name": "sample.mkv", "size": 50, "kind": "sample"}, False, None))

    def test_episodes_and_what_is_there_for_them(self):
        self.house.pieces["episode"] = [episode(31, 77), episode(32)]
        self.came(1, "A.Show.S01.1080p-GRP", 3, 31, "Episode file is not an upgrade", server="sonarr", files=("e1.mkv", "e2.mkv"))
        self.house.offers[hashed(1)] = [self.offer("A.Show.S01.1080p-GRP/e1.mkv", 31, 77, why="Not an upgrade for existing episode file(s)"), self.offer("A.Show.S01.1080p-GRP/e2.mkv", 32), self.offer("Elsewhere/e3.mkv", 32)]
        one = self.look(1, "sonarr")
        self.assertEqual((one["title"], one["sub"], one["art"], one["advice"], one["new"]), ("A Show", "S01", "s3", "take", None))
        self.assertEqual([(r["number"], r["what"], r["ids"], r["fits"], r["has"] and (r["has"]["file"], r["has"]["sharp"], r["has"]["size"])) for r in one["rows"]], [("S01E01", "Part 1", [31], False, (77, "4K", 3 * GB)), ("S01E02", "Part 2", [32], True, None)])

    def test_a_series_that_somebody_named(self):
        self.came(1, "Unnamed.S01E02.1080p-GRP", None, None, "Unknown Series", server="sonarr", files=("e2.mkv",))
        self.house.offers[hashed(1)] = [{**self.offer("Unnamed.S01E02.1080p-GRP/e2.mkv"), "may_be": [episode(32)]}]
        self.assertEqual((self.look(1, "sonarr")["advice"], self.look(1, "sonarr")["series"]), ("who", None))
        one = self.look(1, "sonarr", series=3)
        self.assertEqual((one["advice"], one["title"], one["series"], one["rows"][0]["ids"]), ("take", "A Show", 3, [32]))

    def offer(self, name, number=0, file=0, why=""):
        return {"path": f"/downloads/{name}", "relativePath": name.split("/")[-1], "size": 2 * GB, "series": {"id": 3, "title": "A Show"} if number else None, "episodes": [episode(number, file)] if number else [], "quality": {"quality": {"name": "WEBDL-1080p", "resolution": 1080}},
                "languages": [{"id": 1, "name": "English"}], "releaseGroup": "GRP", "releaseType": "singleEpisode", "rejections": [{"reason": why, "type": "permanent"}] if why else []}


class Late(Place):
    def test_one_that_has_become_whole_since_the_list_was_read(self):
        self.came(1, "Some.Film.2010.1080p-GRP", files=["film.mkv"], share={"left": 5})
        self.anew()
        self.assertRaises(Refused, stuck._ready, self.desk, "radarr", 1, NOW)
        self.client.torrents[1].update(leftUntilDone=0, percentDone=1, status=6)
        self.assertEqual(stuck._ready(self.desk, "radarr", 1, NOW)["n"], 1)
        self.anew()
        self.client.torrents[1].update(leftUntilDone=5, percentDone=.5, status=4)
        self.anew()
        with mock.patch.object(stuck, "_known", side_effect=Silent("server_slow", "Transmission")):   # what is not known anew stays as it was
            self.assertRaises(Refused, stuck._ready, self.desk, "radarr", 1, NOW)
        with mock.patch.object(stuck, "_known", return_value=None):
            self.assertRaises(Refused, stuck._ready, self.desk, "radarr", 1, NOW)

    def test_a_hidden_download_is_not_named_in_the_book(self):
        self.came(1, "Some.Film.2010.1080p-GRP", files=["film.mkv"], share={"labels": ["quiet"]})
        self.came(2, "Other.Film.2011.1080p-GRP", files=["film.mkv"], share={"left": 5, "labels": ["quiet"]})
        self.desk.settings["veil"] = ["quiet"]
        self.anew()
        self.assertEqual([self.shelf.told("radarr", n, "A title") for n in (1, 2)], ["", ""])
        n = self.desk.records.begin("drop")
        with self.desk.records.of(n):
            done = stuck.drop(self.desk, [{"server": "radarr", "n": 1}], False, False, NOW)
            self.desk.records.follow(n, done["work"])
        self.ended(done["work"])
        for _ in range(100):   # the book hears of it a moment after the page
            if self.desk.records.books["deeds"][n]["rows"]:
                break
            time.sleep(.02)
        self.assertEqual([r["title"] for r in self.desk.records.books["deeds"][n]["rows"]], [""])
        self.desk.settings["veil"] = []


class Unpacking(Place):
    def packed(self, number=1, release="Great.Voyage.II.2013.1080p-GRP", **more):
        self.came(number, release, 4, "Found archive file, might need to be extracted", **more)
        self.pack(f"{release}/film.zip", [("film.mkv", FILM * 50), ("film.nfo", b"words")])
        self.anew()
        return f"{self.folder}/{release}"

    def test_out_of_its_archive_into_the_library(self):
        place = self.packed()
        one = self.look(1)
        self.assertEqual((one["advice"], one["can"]["unpack"], one["can"]["take"], one["unpacked"], one["crates"][0]["parts"]), ("unpack", "", "no_file", False, 1))
        self.assertNotIn("first", one["crates"][0])
        packed = os.path.getsize(f"{place}/film.zip")
        self.assertEqual((one["frees"], one["unpacked_at"], one["unpacked_size"], one["at"]), (packed, None, 0, NOW))
        row = lambda: next((g["cause"], r["unpacked"]) for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"])
        self.assertEqual(row(), ("packed", False))
        work = self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])[0]
        self.assertEqual((work["state"], work["part"], sorted(os.listdir(place))), ("done", 99, ["film.zip", crates.UNPACKED]))
        self.assertEqual(row(), ("packed", True))   # it is not offered to be unpacked again
        one = self.look(1, media=facts())
        self.assertEqual((one["advice"], one["can"]["take"], one["can"]["unpack"], one["unpacked"], one["new"]["size"]), ("take", "", "", True, len(FILM * 50)))
        self.assertEqual((one["frees"], one["unpacked_size"], abs(one["unpacked_at"] - time.time()) < 60), (packed + len(FILM * 50) + len(b"words"), len(FILM * 50), True))
        os.link(f"{place}/film.zip", f"{self.folder}/elsewhere.zip")   # the library has it as well, as a second name of one file
        self.assertEqual(self.look(1, media=facts())["frees"], len(FILM * 50) + len(b"words"))
        os.remove(f"{self.folder}/elsewhere.zip")
        self.assertEqual([r["busy"] for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"]], [""])   # it is on the page still
        self.house.pack = [(f"{crates.UNPACKED}/film/film.mkv", 40)]
        self.assertEqual(self.ended(self.shelf.bring([(1, 4, None, 0)], NOW))[0]["state"], "done")
        self.assertEqual((os.listdir(place), self.house.asked[-1][2]["files"][0]["path"]), (["film.zip"], f"/downloads/Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/film/film.mkv"))

    def test_what_was_unpacked_goes_when_the_torrent_is_gone(self):
        """Radarr removes the torrent at the import when it was shared for long enough."""
        inside = f"{crates.UNPACKED}/film/film.mkv"
        for number, by_itself in ((1, True), (2, False)):
            place = self.packed(number, f"Great.Voyage.II.2013.{number}080p-GRP")
            self.ended([stuck.unpack(self.desk, "radarr", number, NOW)])
            self.assertTrue(os.path.isdir(f"{place}/{crates.UNPACKED}"))
            if by_itself:
                self.house.queue.clear()
                self.client.torrents.clear()
                self.house.history = [{"data": {"droppedPath": f"/downloads/Great.Voyage.II.2013.{number}080p-GRP/{inside}"}}]
                self.anew()
            else:
                self.house.pack, real = [(inside, 40)], self.house.take
                self.house.take = lambda *given: (real(*given), self.client.torrents.clear())
                self.assertEqual(self.ended(self.shelf.bring([(number, 4, None, 0)], NOW))[0]["state"], "done")
            self.assertEqual(os.listdir(place), ["film.zip"])

    def test_a_folder_that_came_with_a_torrent_whose_number_is_another_now(self):
        self.desk.clock = lambda: NOW   # so the list of before counts still
        self.packed(share={"private": True, "host": PRIVATE})
        theirs = f"Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/other/extra.mkv"
        path, one = self.lay(theirs), self.client.torrents[1]
        one["files"] = [{"name": theirs, "length": 9, "bytesCompleted": 9}]
        self.anew()
        self.client.torrents = {1: {**torrent(5, "Else"), "id": 1}, 2: {**one, "id": 2}}
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.assertTrue(os.path.exists(path))

    def test_what_the_desk_did_not_unpack_itself_is_left(self):
        place = self.packed()
        self.lay("Great.Voyage.II.2013.1080p-GRP/other.mkv")
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        item = self.item("Voyage")
        stuck.tidy(self.desk, item, ["/downloads/Great.Voyage.II.2013.1080p-GRP/other.mkv"])
        self.assertTrue(os.path.isdir(f"{place}/{crates.UNPACKED}"))   # nothing was taken from there
        self.lay(f"Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/film/second.mkv")
        stuck.tidy(self.desk, item, [f"/downloads/Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/film/film.mkv"])
        self.assertTrue(os.path.isdir(f"{place}/{crates.UNPACKED}"))   # another film is in there still
        stuck.tidy(self.desk, item, [f"/downloads/Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/film/{n}.mkv" for n in ("film", "second")])
        self.assertEqual(sorted(os.listdir(place)), ["film.zip", "other.mkv"])

    def test_a_folder_of_that_name_that_came_with_the_torrent(self):
        """Somebody else has a desk as well, and shares what it left there."""
        self.packed(share={"private": True, "host": PRIVATE})
        name = self.house.queue[0]["title"]
        theirs = self.lay(f"{name}/mediacontrol-unpacked/other/extra.mkv")
        self.client.torrents[1]["files"] = [{"name": f"{name}/mediacontrol-unpacked/other/extra.mkv", "length": 9, "bytesCompleted": 9}]
        self.anew()
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.assertTrue(os.path.exists(theirs))
        self.client.mute = 500   # nobody can say whose it is
        self.desk.torrents.anew()
        stuck._away(self.desk, self.shelf.item("radarr", 1))
        self.assertTrue(os.path.exists(theirs))

    def test_a_server_that_takes_the_unpacked_film_by_itself(self):
        place = self.packed()
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.anew()
        self.house.history = [{"data": {"droppedPath": f"/downloads/Great.Voyage.II.2013.1080p-GRP/{crates.UNPACKED}/film/film.mkv"}}, {"data": {}}]
        self.assertTrue(os.path.isdir(f"{place}/{crates.UNPACKED}"))   # it is in the queue still
        self.house.queue, self.house.quiet = [], ("history",)
        self.anew()
        self.assertTrue(os.path.isdir(f"{place}/{crates.UNPACKED}"))   # nobody knows what became of it
        self.house.quiet = ()
        self.anew()
        self.assertEqual((os.listdir(place), self.shelf.unpacked), (["film.zip"], {}))

    def test_what_was_unpacked_before_the_desk_was_started_again(self):
        folder = self.packed()
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.shelf.unpacked.clear()
        self.house.quiet = ("queue",)   # the server is up later than the desk
        self.anew()
        self.house.quiet = ()
        self.anew()
        self.house.queue.clear()
        self.house.history = [{"data": {"droppedPath": "/downloads/Great.Voyage.II.2013.1080p-GRP/mediacontrol-unpacked/film/film.mkv"}}]
        self.shelf.rest.clear()
        self.anew()
        self.assertFalse(os.path.exists(f"{folder}/mediacontrol-unpacked"))

    def test_one_that_left_the_queue_and_was_not_taken(self):
        place = self.packed()
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.house.queue = []
        self.anew()
        self.assertEqual((sorted(os.listdir(place)), self.shelf.unpacked), (["film.zip", crates.UNPACKED], {}))

    def test_half_of_a_film_is_never_taken(self):
        """The desk was stopped while it unpacked, and the servers see the folder."""
        half, whole = (f"/downloads/Pack/{crates.UNPACKED}/{name}" for name in (crates.UNDONE + "one.part", "two"))
        tree = {"/downloads/Pack": [f"/downloads/Pack/{crates.UNPACKED}"], f"/downloads/Pack/{crates.UNPACKED}": [half, whole]}

        def ask(server, call, path="", **more):
            return {"directories": [{"path": p} for p in tree.get(path, ())], "files": [{"name": "film.mkv", "path": path + "/film.mkv", "size": 9}]} if call == "filesystem" else [{"path": p + "/film.mkv"} for p in (half, whole)]
        with mock.patch.object(arr.Server, "ask", ask):
            server = self.shelf.server("sonarr")
            self.assertNotIn(half + "/film.mkv", [path for _, path in server.files_of("/downloads/Pack")])
            self.assertIn(whole + "/film.mkv", [path for _, path in server.files_of("/downloads/Pack")])
            self.assertEqual([r["path"] for r in stuck._offers(server, {"path": "/downloads/Pack", "download": "X"}, None)], [whole + "/film.mkv"])

    def test_a_series_that_is_called_like_an_extra(self):
        item = {"server": "sonarr", "n": 1, "of": 3, "path": "/downloads/Pack", "cause": "packed", "release": "Trailer.Show.S01-GRP", "download": "X", "season": 1, "state": "stuck"}
        self.pack("Pack/show.zip", [("Trailer.Show.S01E01.mkv", FILM), ("Trailer.Show.S01E02.mkv", FILM)])
        self.shelf.books().shows[3] = {**self.shelf.books().shows[3], "title": "Trailer Show"}
        self.assertEqual(stuck._disk(self.desk, item, "Trailer Show")["why"], "")
        stuck._unpack(self.desk, {}, item, crates.look(f"{self.folder}/Pack"))
        stuck.tidy(self.desk, item, [f"/downloads/Pack/{crates.UNPACKED}/show/Trailer.Show.S01E01.mkv"])
        self.assertTrue(os.path.isdir(f"{self.folder}/Pack/{crates.UNPACKED}"))   # the second one is in there still
        row = {"path": "/downloads/Pack/Trailer.Show.S01E01.mkv", "series": {"id": 3, "title": "Trailer Show"}}
        self.assertTrue(stuck._row("sonarr", row, [episode(31)], "episodeFileId", {})["fits"])
        self.assertFalse(stuck._row("sonarr", {**row, "series": {"id": 3, "title": "A Show"}}, [episode(31)], "episodeFileId", {})["fits"])

    def test_deleting_takes_the_unpacked_film_along(self):
        place = self.packed()
        self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])
        self.assertEqual(self.drop(1)[1], {1: "only_copy"})
        self.assertEqual((self.drop(1, only=True)[0][0]["state"], os.listdir(place)), ("done", ["film.zip"]))   # the rest belongs to Transmission

    def test_why_it_cannot_be_unpacked(self):
        self.packed(1, share={"left": GB})
        self.came(2, "Plain.2010.1080p-GRP", None, files=("film.mkv",))
        self.came(3, "alone.zip", None, "Found archive file", at="/downloads/alone.zip")
        self.pack("alone.zip", [("film.mkv", FILM)])
        self.came(4, "Texts.2010.1080p-GRP", None, files=("film.mkv",))
        self.pack("Texts.2010.1080p-GRP/texts.zip", [("film.srt", b"words")])
        self.came(5, "Far.2010.1080p-GRP", None, "Found archive file")
        self.came(6, "Gap.2010.1080p-GRP", None, "Found archive file")
        self.lay("Gap.2010.1080p-GRP/film.part02.rar", b"Rar!\x1a\x07\1\0" + bytes(50))
        self.anew()
        for number, why in ((1, "not_whole"), (2, "not_packed"), (3, "packed_alone"), (4, "not_packed"), (5, "no_right"), (6, "packed_gap")):
            self.assertEqual(self.look(number)["can"]["unpack"], why, number)
            self.refused(why, stuck.unpack, self.desk, "radarr", number, NOW)
        self.assertEqual(self.look(6)["advice"], "broken")
        self.packed(7, "Full.2010.1080p-GRP")
        with mock.patch.object(stuck.shutil, "disk_usage", return_value=mock.Mock(free=GB)):
            self.assertEqual(self.look(7)["can"]["unpack"], "packed_room")

    def test_one_that_fails_says_why_and_leaves_nothing(self):
        place = self.packed()
        with mock.patch.object(crates, "unpack", side_effect=crates.Packed("packed_damaged", "film.mkv")):
            work = self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])[0]
        self.assertEqual((work["state"], work["code"], work["detail"], os.listdir(place)), ("failed", "packed_damaged", "film.mkv", ["film.zip"]))
        self.shelf.closed = True
        self.assertEqual(self.ended([stuck.unpack(self.desk, "radarr", 1, NOW)])[0]["code"], "stopped")
        self.assertEqual(os.listdir(place), ["film.zip"])


class Living(Place):
    """A title that lives where it was downloaded."""
    def setUp(self):
        super().setUp()
        self.house.roots = ["/films", "/downloads"]
        about = self.house.films[1]
        about["path"], about["movieFile"]["path"] = "/downloads/Kept.One.2004-GRP", "/downloads/Kept.One.2004-GRP/film.mkv"
        self.house.files["episodefile"][77]["path"] = "/downloads/A.Show.S01E01-GRP/e1.mkv"
        self.client.torrents.update({50: torrent(50, "Kept.One.2004-GRP", PRIVATE, private=True), 51: torrent(51, "A.Show.S01E01-GRP", PRIVATE, private=True)})

    def bring(self):
        self.anew()
        return [(w["state"], w["code"]) for w in self.ended(self.shelf.bring([(1, 1, None, 10)], NOW))]

    def test_the_file_of_a_guarded_torrent_makes_no_room(self):
        self.came(1, "The.Dubbed.One.2004.2160p-GRP", 1, "Movie title mismatch", files=("film.mkv",))
        self.assertEqual((self.bring(), self.house.commands), ([("failed", "shared_guarded")], {}))
        for name, of, file in (("radarr", 1, 10), ("sonarr", 3, 77)):
            word, _ = self.shelf.candidates(name, of, file)
            self.refused("shared_guarded", self.shelf.grab, word, 0, True)
        self.assertEqual([p for m, p, _ in self.house.asked if m == "POST" and p == "release"], [])
        self.client.torrents[50]["isPrivate"] = False
        self.assertEqual(self.bring(), [("done", "")])

    def test_nor_does_its_episode(self):
        self.house.pieces["episode"] = [library.episode(31, 77)]
        path = "/downloads/A.Show.S01E01.2160p-GRP/e1.mkv"
        self.came(1, "A.Show.S01E01.2160p-GRP", 3, 31, "x", server="sonarr", files=("e1.mkv",))
        self.house.offers[hashed(1)] = [{"path": path, "relativePath": "e1.mkv", "size": GB, "series": {"id": 3, "title": "A Show"}, "episodes": [library.episode(31, 77)], "rejections": []}]
        self.anew()
        self.refused("shared_guarded", stuck.take, self.desk, "sonarr", 1, [{"path": path, "ids": [31], "has": [77]}], NOW)

    def test_a_release_with_more_than_the_one_episode(self):
        """Sonarr puts it in the place of the files of all its episodes."""
        files = self.house.files["episodefile"]
        files[78] = {**files[77], "id": 78}
        files[77]["path"] = "/series/A Show/e2.mkv"
        self.house.pieces["episode"] = [library.episode(31, 78), {**library.episode(32, 77), "episodeNumber": 2}]
        for about, wished in (({"fullSeason": True}, "shared_guarded"), ({"episodeNumbers": [1, 2]}, "shared_guarded"), ({"episodeNumbers": [2]}, "")):
            self.house.offered = {"seasonNumber": 1, **about}
            word, rows = self.shelf.candidates("sonarr", 3, 77)
            self.assertFalse({"season", "parts", "address"} & set(rows[0]))
            if wished:
                self.refused(wished, self.shelf.grab, word, 0, True)
            else:
                self.shelf.grab(word, 0, True)

    def test_a_file_does_not_make_room_for_itself(self):
        """The server puts the present one into its bin first, and that is the one it was to take."""
        self.came(1, "Kept.One.2004-GRP", 1, "Movie title mismatch", files=("film.mkv",))
        self.assertEqual(self.look(1)["can"]["take"], "own_file")
        self.assertEqual((self.bring(), self.house.commands), ([("failed", "own_file")], {}))


class Taking(Place):
    offer = Looking.offer

    def setUp(self):
        super().setUp()
        self.house.pieces["episode"], self.house.files["episodefile"][78] = [episode(31, 77), episode(32), episode(33, 78), episode(34, 78)], file_of(78)
        self.came(1, "A.Show.S01.1080p-GRP", 3, 31, "Not an upgrade", server="sonarr", files=("e1.mkv", "e2.mkv", "e3.mkv"))
        self.house.offers[hashed(1)] = [self.offer(f"A.Show.S01.1080p-GRP/e{n - 30}.mkv", n, file) for n, file in ((31, 77), (32, 0), (33, 78))]
        self.anew()

    def wish(self, number, *has, ids=None):
        return {"path": f"/downloads/A.Show.S01.1080p-GRP/e{number - 30}.mkv", "ids": ids or [number], "has": list(has)}

    def take(self, *files, **more):
        return self.ended([stuck.take(self.desk, "sonarr", 1, list(files), NOW, **more)])[0]

    def test_an_episode_that_is_missing(self):
        work = self.take(self.wish(32))
        self.assertEqual((work["state"], work["title"], work["rest"]), ("done", "A Show", True))
        method, name, body = self.house.asked[-1]
        self.assertEqual({**body, "files": 1}, {"name": "ManualImport", "importMode": "copy", "files": 1})
        self.assertEqual(body["files"], [{"path": self.wish(32)["path"], "quality": {"quality": {"name": "WEBDL-1080p", "resolution": 1080}}, "downloadId": hashed(1), "seriesId": 3, "episodeIds": [32], "languages": [{"id": 1, "name": "English"}], "releaseGroup": "GRP", "releaseType": "singleEpisode"}])
        self.assertEqual([p["episodeFileId"] > 0 for p in self.house.pieces["episode"]], [True] * 4)
        self.assertEqual([r["n"] for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"]], [1])   # there is more in it

    def test_no_file_makes_room_without_its_number(self):
        for wish in (self.wish(31), self.wish(31, 76), self.wish(31, 78)):
            self.refused("another_file", stuck.take, self.desk, "sonarr", 1, [wish], NOW)
        self.refused("another_file", stuck.take, self.desk, "sonarr", 1, [self.wish(31), self.wish(32, 77)], NOW)   # agreed to for another one
        self.assertEqual(self.house.asked, [])
        self.assertEqual((self.take(self.wish(31, 77))["state"], self.house.pieces["episode"][0]["episodeFileId"] > 1000), ("done", True))

    def test_a_file_that_came_after_the_button(self):
        go, held = self.shelf.go, []
        with mock.patch.object(self.shelf, "go", lambda jobs: held.append(jobs) or [0]):
            stuck.take(self.desk, "sonarr", 1, [self.wish(32)], NOW)
        self.house.pieces["episode"][1]["episodeFileId"] = 79
        work = self.ended(go(held[0]))[0]
        self.assertEqual((work["state"], work["code"], self.house.asked), ("failed", "another_file", []))

    def test_two_downloads_for_one_episode(self):
        """The second knows its series only by the names of its files, and its episode has a file by then."""
        self.came(2, "Unnamed.1080p-GRP", None, None, "Unknown Series", server="sonarr")
        self.house.offers[hashed(2)] = [self.offer("Unnamed.1080p-GRP/e2.mkv", 32)]
        self.anew()
        self.house.hold = threading.Event()
        one = stuck.take(self.desk, "sonarr", 1, [self.wish(32)], NOW)
        two = stuck.take(self.desk, "sonarr", 2, [{"path": "/downloads/Unnamed.1080p-GRP/e2.mkv", "ids": [32], "has": []}], NOW)
        time.sleep(.2)
        self.house.hold.set()
        self.assertEqual([(w["state"], w["code"]) for w in self.ended([one, two])], [("done", ""), ("failed", "another_file")])
        self.assertEqual(len(self.house.asked), 1)

    def test_a_sample_is_nothing_that_is_left(self):
        self.house.offers[hashed(1)] = [self.offer("A.Show.S01.1080p-GRP/e2.mkv", 32), self.offer("A.Show.S01.1080p-GRP/Sample/e2.sample.mkv", 32, why="Sample")]
        self.assertFalse(self.take(self.wish(32))["rest"])
        self.assertEqual(rooms.downloads(self.desk, NOW)["stuck"], [])

    def test_an_episode_that_would_be_lost_with_its_file(self):
        self.refused("more_in_it", stuck.take, self.desk, "sonarr", 1, [self.wish(33, 78)], NOW)   # the file has the fourth one too
        self.assertEqual(self.house.asked, [])
        self.house.offers[hashed(1)].append(self.offer("A.Show.S01.1080p-GRP/e4.mkv", 34, 78))
        self.assertEqual(self.take(self.wish(33, 78), self.wish(34, 78))["state"], "done")

    def test_what_the_server_does_not_say(self):
        for wishes in ([], [self.wish(39)], [self.wish(32, ids=[31])], [self.wish(32, ids=[32, 34])], [{**self.wish(32), "ids": []}], [{**self.wish(32), "path": "/films/x.mkv"}]):
            self.refused("gone", stuck.take, self.desk, "sonarr", 1, wishes, NOW)
        self.refused("twice", stuck.take, self.desk, "sonarr", 1, [self.wish(32), self.wish(32)], NOW)
        self.refused("no_action", stuck.take, self.desk, "radarr", 1, [self.wish(32)], NOW)
        self.client.torrents[1].update(leftUntilDone=GB, percentDone=.5)
        self.desk.torrents.anew()
        self.refused("not_whole", stuck.take, self.desk, "sonarr", 1, [self.wish(32)], NOW)
        self.assertEqual(self.house.asked, [])

    def test_a_server_that_falls_silent_after_it_took_a_file(self):
        put = library.House.put

        def quietly(house, number, f):
            put(house, number, f)
            house.quiet = ("manualimport", "series", "episodefile")
        with mock.patch.object(library.House, "put", quietly):
            self.assertEqual(self.take(self.wish(32))["state"], "done")

    def test_what_became_of_it(self):
        self.house.takes = False
        self.assertEqual(self.take(self.wish(32))["code"], "not_taken")
        self.house.takes = True
        put = library.House.put
        with mock.patch.object(library.House, "put", lambda house, number, f: put(house, number, f) if f["episodeIds"] == [32] else None):
            work = self.take(self.wish(31, 77), self.wish(32))
        self.assertEqual((work["state"], work["code"], work["detail"]), ("odd", "some_taken", "1 / 2"))
        self.house.brings = {"took": "20:00", "spoken": "eng"}
        work = self.take(self.wish(31, 77))
        self.assertEqual((work["state"], work["code"], work["detail"]), ("odd", "odd_short", "S01E01: 20 / 50"))

    def test_another_language(self):
        self.house.brings = {"took": "48:00", "spoken": "rus"}
        work = self.take(self.wish(32))
        self.assertEqual((work["state"], work["code"], work["detail"]), ("odd", "odd_language", "S01E02: Russian"))

    def test_a_download_nobody_recognised(self):
        self.came(2, "Unnamed.S01E02.1080p-GRP", None, None, "Unknown Series", server="sonarr")
        self.house.offers[hashed(2)] = [{**self.offer("Unnamed.S01E02.1080p-GRP/e2.mkv"), "may_be": [episode(32)]}]
        self.anew()
        wish = {"path": "/downloads/Unnamed.S01E02.1080p-GRP/e2.mkv", "ids": [32], "has": []}
        self.refused("gone", stuck.take, self.desk, "sonarr", 2, [wish], NOW)
        self.assertEqual(self.ended([stuck.take(self.desk, "sonarr", 2, [wish], NOW, series=3)])[0]["state"], "done")

    def test_songs(self):
        self.house.pieces["track"], self.house.files["trackfile"] = [track(61, 90), track(62), track(63, 91)], {90: file_of(90, "MP3-192", 0, GB), 91: file_of(91, "FLAC", 0, GB)}
        self.came(5, "A.Band-An.Album-GRP", 8, 8, "Has unmatched tracks", server="lidarr", files=("01.flac", "02.flac"))
        self.house.offers[hashed(5)] = [{"path": f"/downloads/A.Band-An.Album-GRP/0{n - 60}.flac", "name": f"0{n - 60}", "size": GB, "artist": {"id": 9, "artistName": "A Band"}, "album": {"id": 8, "title": "An Album"}, "albumReleaseId": 4, "tracks": [track(n, file)],
                                         "quality": {"quality": {"name": "FLAC"}}, "rejections": [], "indexerFlags": 0} for n, file in ((61, 90), (62, 0))]
        one = self.look(5, "lidarr")
        self.assertEqual((one["title"], one["sub"], one["art"], one["advice"], one["new"], one["can"]["who"], one["can"]["take"]), ("An Album", "A Band", "l8", "take", None, "only_there", ""))
        self.assertEqual([(r["number"], r["what"], r["quality"], r["has"] and (r["has"]["file"], r["has"]["sharp"])) for r in one["rows"]], [("01", "Song 1", "FLAC", (90, "MP3-192")), ("02", "Song 2", "FLAC", None)])
        wishes = [{"path": f"/downloads/A.Band-An.Album-GRP/0{n - 60}.flac", "ids": [n], "has": has} for n, has in ((61, [90]), (62, []))]
        self.refused("another_file", stuck.take, self.desk, "lidarr", 5, [{**wishes[0], "has": []}], NOW)
        work = self.ended([stuck.take(self.desk, "lidarr", 5, wishes, NOW)])[0]
        self.assertEqual((work["state"], work["rest"], self.house.asked[-1][2]["replaceExistingFiles"], self.house.pieces["track"][2]["trackFileId"]), ("done", False, False, 91))   # the third song keeps its file
        self.assertEqual({k: v for k, v in self.house.asked[-1][2]["files"][1].items() if k != "quality"}, {"path": wishes[1]["path"], "downloadId": hashed(5), "artistId": 9, "albumId": 8, "albumReleaseId": 4, "trackIds": [62], "indexerFlags": 0, "disableReleaseSwitching": True})


class Choosing(Place):
    def test_the_series_it_may_be(self):
        self.came(1, "A.Show.S01E02.1080p-GRP", None, None, server="sonarr")
        self.came(2, "2020.Unnamed.S01E02.1080p-GRP", None, None, server="sonarr")
        self.anew()
        self.assertEqual(stuck.who(self.desk, "sonarr", 1), [{"series": 3, "title": "A Show", "year": 2020, "art": "s3", "same": True}])
        self.assertEqual(stuck.who(self.desk, "sonarr", 2), [])
        self.assertEqual([r["title"] for r in stuck.who(self.desk, "sonarr", 2, "awaited")], ["Awaited"])
        self.assertEqual(stuck.NUMBERED.sub("", "a show 2020 s01e02 1080p").strip(), "a show")

    def test_the_film_it_may_be(self):
        self.came(1, "Nobody.Knows.This.2001.720p-GRP", None)
        self.anew()
        self.assertEqual([r["title"] for r in stuck.who(self.desk, "radarr", 1)], ["Nobody Knows This"])
        self.assertEqual(len(stuck.who(self.desk, "radarr", 1, "nobody knows")), 2)   # by the words of somebody the year does not matter
        self.refused("only_there", stuck.who, self.desk, "lidarr", 1)


class Page(Place):
    def setUp(self):
        super().setUp()
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Movie title mismatch", indexer="Example (Prowlarr)", share={"private": True, "host": PRIVATE})
        self.came(2, "Great.Voyage.2010.1080p-GRP", 3, "Not an upgrade", indexer="Example (Prowlarr)", share=None)
        self.came(3, "Nobody.2001.1080p-GRP", None, "Unknown Movie", protocol="usenet")
        self.came(4, "A.Band-An.Album-GRP", 3, 3, "Has unmatched tracks", server="lidarr", share={"host": PRIVATE, "private": True}, quality={"quality": {"name": "FLAC"}})   # its number is that of a series as well
        self.came(5, "A.Show.S01E01-GRP", 3, 31, "Unable to parse file", server="sonarr", share={"host": OPEN})
        self.came(6, "A.Band-Loading-GRP", 7, 7, server="lidarr", status="downloading", trackedDownloadState="downloading", sizeleft=GB, timeleft="00:10:00")

    def rows(self, **more):
        return {r["n"]: r for g in rooms.downloads(self.desk, NOW, **more)["stuck"] for r in g["rows"]}

    def test_an_album_is_no_series(self):
        page = rooms.downloads(self.desk, NOW)
        rows = {r["n"]: r for g in page["stuck"] for r in g["rows"]}
        self.assertEqual({k: rows[4][k] for k in ("server", "title", "sub", "art", "of", "sharp", "file", "right", "ready")}, {"server": "lidarr", "title": "An Album", "sub": "A Band", "art": "l3", "of": 3, "sharp": "FLAC", "file": 0, "right": True, "ready": False})
        self.assertEqual((rows[5]["title"], rows[5]["sub"], rows[5]["art"]), ("A Show", "", "s3"))
        self.assertEqual([(r["title"], r["art"], r["source"]["site"]) for r in page["active"]], [("An Album", "l7", "example.com")])
        self.assertEqual((page["servers"], sorted(page["pages"]), page["transmission"]), (["radarr", "sonarr", "lidarr"], ["lidarr", "radarr", "sonarr"], True))
        self.assertTrue(self.shelf.server("lidarr").picture(8, "poster-250.jpg").startswith(b"\xff\xd8"))

    def test_where_each_is_from(self):
        rows = self.rows()
        self.assertEqual([rows[n]["source"] for n in (1, 2, 3)], [{"site": "example.org", "private": True, "guarded": True, "kind": "torrent", "known": True}, {"site": "Example", "private": False, "guarded": False, "kind": "torrent", "known": False},
                                                                  {"site": "", "private": False, "guarded": False, "kind": "usenet", "known": True}])
        self.assertEqual(rooms.downloads(self.desk, NOW)["sites"], [["example.org", 2, True], ["Example", 1, False], ["", 1, False], ["example.com", 1, False]])

    def test_only_those_of_one_site(self):
        page = rooms.downloads(self.desk, NOW, site="example.org")
        self.assertEqual((sorted(self.rows(site="example.org")), sorted(self.rows(site="-")), self.rows(site="nowhere")), ([1, 4], [3], {}))
        self.assertEqual((sum(g["count"] for g in page["stuck"]), sum(g["size"] for g in page["stuck"]), len(page["sites"])), (2, 18 * GB, 4))

    def test_the_page_follows_transmission(self):
        self.assertFalse(self.rows()[2]["source"]["known"])
        self.client.torrents[2] = torrent(2, "Great.Voyage.2010.1080p-GRP")
        self.desk.torrents.asked = 0
        self.assertEqual(self.rows()[2]["source"]["site"], "example.com")
        self.desk.settings["guard"]["more"] = ["example.com"]
        self.assertTrue(self.rows()[2]["source"]["guarded"])
        self.client.mute, self.desk.torrents.asked = True, 0
        self.assertIn("transmission", rooms.downloads(self.desk, NOW)["silent"])

    def test_a_queue_that_comes_while_transmission_is_waited_for(self):
        self.anew()
        torrents, waits = self.shelf.torrents, [True]

        def later(now, old=60):
            if waits:
                self.shelf.rows, self.shelf.seen = self.shelf.rows[1:], self.shelf.seen + waits.pop()
            return torrents(now, old)
        with mock.patch.object(self.shelf, "torrents", later):
            self.assertEqual((sorted(self.rows()), sorted(self.rows())), ([2, 3, 4, 5], [2, 3, 4, 5]))   # and not the older one for as long as nothing else comes

    def test_without_transmission(self):
        self.desk.set_server("transmission", "", "")
        page = rooms.downloads(self.desk, NOW)
        self.assertEqual((page["transmission"], self.rows()[1]["source"]), (False, {"site": "Example", "private": False, "guarded": False, "kind": "torrent", "known": False}))
        self.assertNotIn("transmission", page["silent"])

    def test_the_work_of_two_servers_with_one_number(self):
        self.came(1, "A.Show.S01E03-GRP", 3, 33, "Unable to parse file", server="sonarr", downloadId="OTHER", share=None)
        self.anew()
        self.shelf.job("unpack", "x", NOW, n=1, server="sonarr")["part"] = 40
        rows = {(r["server"], r["n"]): (r["busy"], r.get("part")) for g in rooms.downloads(self.desk, NOW)["stuck"] for r in g["rows"] if r["n"] == 1}
        self.assertEqual(rows, {("sonarr", 1): ("unpack", 40), ("radarr", 1): ("", 100.0)})


if __name__ == "__main__":
    test_library.unittest.main()
