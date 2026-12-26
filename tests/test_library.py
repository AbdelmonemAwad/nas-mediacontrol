# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The library pages: what is read, what is calculated from it, and what is done in Radarr when a button is pressed."""
import json
import os
import re
import tempfile
import threading
import time
import unittest
from unittest import mock

from library_desk import arr, insights, look, rooms, store
from library_desk.desk import Desk, Refused
from tests import library
from tests.test_web import Site

NOW = 1_767_700_000   # 2026-01-06


class Place(unittest.TestCase):
    """A desk with both servers and the library read once."""

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.house = library.House()
        server, self.url = library.start(self.house)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.desk = Desk(place.name)
        for name in ("radarr", "sonarr"):
            self.desk.set_server(name, self.url, library.KEY)
        self.shelf = self.desk.shelf
        pause = mock.patch("library_desk.shelf.PAUSE", .02)
        pause.start()
        self.addCleanup(pause.stop)
        self.read()

    def read(self):
        store.write_json(self.shelf.path, look.look(self.desk.surroundings(("radarr", "sonarr")), lambda line: None))

    def ended(self, numbers):
        for _ in range(200):
            if all(self.shelf.work[n]["state"] != "runs" for n in numbers):
                return [self.shelf.work[n] for n in numbers]
            time.sleep(.02)
        self.fail("the work never ended")

    def item(self, words):
        return next(i for i in self.shelf.queue(NOW) if words in i["release"])


class Names(unittest.TestCase):
    def test_the_title_and_year_of_a_release(self):
        for release, wished in (("The.Dubbed.One.2004.1080p.BluRay.x264-GRP", ("the dubbed one", 2004)), ("www.Site.org    -    Étoile & Sons (1999) [1080p]", ("etoile and sons", 1999)), ("2012.2009.1080p.BluRay", ("2012", 2009)),
                                ("Blade.Runner.2049.2017.2160p", ("blade runner 2049", 2017)), ("\u5929\u5730.2.2010.1080p.mkv", ("\u5929\u5730 2", 2010)), ("\u0401\u043b\u043a\u0438.2.2011.1080p", ("\u0435\u043b\u043a\u0438 2", 2011)), ("No.Year.1080p", ("", 0)), ("", ("", 0))):
            self.assertEqual(insights.named(release), wished, release)

    def test_why_a_download_was_not_taken(self):
        for said, cause in (("Movie title mismatch, automatic import is not possible. Manual Import required.", "title"), ("Not an upgrade for existing movie file. Existing quality: Bluray-1080p", "worse"), ("Sample", "sample"),
                            ("Found archive file, might need to be extracted", "packed"), ("Unable to parse file", "unread"), ("Unable to determine if file is a sample", "unread"), ("Something new", "other")):
            self.assertEqual(arr.cause([said]), cause)
        self.assertEqual(arr.cause(["Sample", "Unable to determine if file is a sample"]), "unread")   # the film itself lies beside the sample
        self.assertEqual(arr.cause([]), "soon")

    def test_the_film_among_the_files_of_a_download(self):
        def fits(name):
            title, year = insights.named(name)
            return (title, year) == ("voyage ii", 2013) if title else None
        one, two, three = (52, "d/Voyage.I.2010.mkv"), (42, "d/Voyage.II.2013.mkv"), (55, "d/Voyage.III.2016.mkv")
        for files, wished in (([(50, "d/abc.mkv"), (3, "d/extra.mkv")], "d/abc.mkv"), ([three, one, two], two[1]), ([(60, "d/Voyage.I.2010.mkv"), (10, "d/Voyage.II.2013.mkv")], "d/Voyage.II.2013.mkv"),
                              ([(50, "d/Voyage.II.2013.mkv"), (4, "d/Voyage.II.2013.featurette.mkv")], "d/Voyage.II.2013.mkv")):
            self.assertEqual(arr.the_one(files, fits), wished)
        for files in ([three, one], [(50, "d/cd1.mkv"), (45, "d/cd2.mkv")], [(50, "d/Voyage.II.2013.CD1.mkv"), (45, "d/Voyage.II.2013.CD2.mkv")], [(60, "d/00001.mkv"), (10, "d/Voyage.II.2013.mkv")]):
            with self.assertRaises(arr.Silent) as said:
                arr.the_one(files, fits)
            self.assertEqual(said.exception.code, "several")

    def test_small_readings(self):
        self.assertEqual([arr.seconds(t) for t in ("00:01:05", "1.02:00:00", "00:00:00", None, "soon")], [65, 93600, None, None, None])
        self.assertEqual([arr.group_of(r) for r in ("A.Film.2001-GRP", "A.Film.2001-GRP[site].mkv", "A Film")], ["GRP", "GRP", ""])
        self.assertEqual([insights.sharp(f) for f in ({"resolution": 2160}, {"resolution": 1080}, {"resolution": 720}, {"resolution": 480, "quality": "DVD-R"}, {})], ["4K", "1080p", "720p", "DVD", "SD"])


class Reading(Place):
    def test_what_is_kept_of_the_library(self):
        books = self.shelf.books()
        self.assertEqual((len(books.all), len(books.films), list(books.series), list(books.shows)), (5, 4, [3], [4, 3]))
        self.assertEqual(books.all[1]["file"]["audio"], "rus")
        self.assertTrue(books.table["bin"])
        self.assertNotIn(library.KEY, json.dumps(books.table))

    def test_a_download_is_known_by_its_name(self):
        books = self.shelf.books()
        self.assertEqual(insights.known(books, "Etoile.and.Sons.1999.2160p-GRP")["id"], 2)
        self.assertEqual(insights.known(books, "Etoile.and.Sons.2000.2160p-GRP")["id"], 2)
        self.assertIsNone(insights.known(books, "Etoile.and.Sons.2005.2160p-GRP"))

    def test_what_another_version_kept_is_read_anew(self):
        store.write_json(self.shelf.path, {"format": 0, "films": [{"id": 1}], "taken": NOW})
        again = Desk(self.desk.data)
        self.assertEqual((again.shelf.books().all, again.shelf.books().taken, os.path.exists(self.shelf.path)), ({}, 0, False))

    def test_series_of_films(self):
        found = insights.sagas(self.shelf.books())
        self.assertEqual([(s["title"], s["have"], s["gone"]) for s in found["one"]], [("Great Voyage", 1, 1)])
        self.assertEqual([p["state"] for p in found["one"][0]["parts"]], ["here", "missing", "soon"])   # and the making of is no part
        self.assertEqual(insights.sagas(self.shelf.books(), {1004})["one"], [])

    def test_downloads_by_their_reason(self):
        found = insights.downloads(self.shelf.books(), self.shelf.queue(NOW))
        self.assertEqual([(g["cause"], g["count"], g["ready"]) for g in found["stuck"]], [("title", 3, 1), ("worse", 1, 0), ("disc", 1, 0)])
        rows = {r["release"][:5]: r for g in found["stuck"] for r in g["rows"] if g["cause"] != "disc"}
        self.assertEqual((rows["Etoil"]["of"], rows["Etoil"]["better"], rows["Etoil"]["has"]), (2, True, "DVD"))
        self.assertEqual((rows["Great"]["sure"], rows["Great"]["has"]), (True, ""))
        self.assertIsNone(rows["Nobod"]["of"])
        self.assertEqual([(a["title"], a["part"], a["rest"]) for a in found["active"]], [("Night Fear", 66.7, 3600)])
        self.assertEqual([g["cause"] for g in insights.downloads(self.shelf.books(), self.shelf.queue(NOW), {"radarr:D1"})["stuck"]], ["title", "disc"])

    def test_a_disc_is_shown_as_sharp_as_it_is_and_never_taken_for_a_film(self):
        disc = self.item("COMPLETE")
        self.assertEqual((disc["cause"], insights.sharp(disc)), ("disc", "4K"))
        self.assertEqual(insights.come(self.shelf.books(), [{**disc, "of": 1}]), {})
        with self.assertRaises(arr.Silent):
            self.shelf.server("radarr").bring(disc, 4, lambda name: None)

    def test_a_download_that_may_be_another_film_is_no_better_copy(self):
        books = self.shelf.books()
        self.house.queue = [library.waits(1, "Another.Film.Entirely.1987.1080p.BluRay-GRP", 1, "Movie title mismatch"), library.waits(2, "Night.Fear.2015.iTALiAN.2160p.WEB-DL-GRP", 5, "Not an upgrade", resolution=2160, languages=[{"name": "Italian"}]),
                            library.waits(3, "Etoile.and.Sons.1999.HDTV-GRP", 2, "Not an upgrade", resolution=480, quality="SDTV"), library.waits(4, "The.Dubbed.One.2004.720p-GRP", 1, "Not an upgrade", resolution=720, languages=[{"name": "Unknown"}])]
        found = insights.come(books, self.shelf.queue(NOW))
        self.assertEqual((sorted(found), found[1]["release"], found[1]["better"], found[1]["languages"], found[1]["file"]), ([1, 2], "The.Dubbed.One.2004.720p-GRP", False, [], 10))
        self.assertIsNone(insights.poor(books, books.all[2], found)["come"])   # it is no sharper than the DVD
        self.assertEqual(list(insights.come(books, self.shelf.queue(NOW), {"radarr:D4"})), [2])
        rows = {r["of"]: r for g in insights.downloads(books, self.shelf.queue(NOW))["stuck"] for r in g["rows"] if r["of"] != 1}
        self.assertEqual((rows[5]["has"], rows[5]["better"], rows[5]["right"], rows[5]["languages"], rows[5]["language"]), ("1080p", False, False, ["Italian"], "English"))

    def test_the_best_of_two_downloads_goes_in_without_a_question(self):
        self.house.queue = [library.waits(1, "Great.Voyage.II.2013.720p-GRP", 4, "Movie title mismatch", resolution=720), library.waits(2, "Great.Voyage.II.2013.2160p-GRP", 4, "Movie title mismatch", resolution=2160),
                            library.waits(3, "Great.Voyage.II.2013.FRENCH.2160p-GRP", 4, "Movie title mismatch", resolution=2160, size=90 * library.GB, languages=[{"name": "French"}])]
        found = insights.downloads(self.shelf.books(), self.shelf.queue(NOW))["stuck"][0]
        self.assertEqual((found["ready"], [r["n"] for r in found["rows"] if r["ready"]]), (1, [2]))

    def test_an_evening(self):
        books = self.shelf.books()
        self.assertEqual([f["title"] for f in insights.evening(books)], ["The Dubbed One", "Great Voyage", "Night Fear"])   # not the DVD
        self.assertEqual([f["title"] for f in insights.evening(books, family=True)], ["The Dubbed One", "Great Voyage"])
        self.assertEqual(insights.evening(books, minutes=90), [])
        books.table["plex"] = {"films": {"1003": ["1", 1]}}
        self.assertEqual([f["title"] for f in insights.evening(books, family=True)], ["The Dubbed One"])

    def test_the_space(self):
        found = insights.space(self.shelf.books(), self.shelf.queue(NOW), NOW)
        self.assertEqual({k: v[0] for k, v in found["kinds"].items()}, {"4K": 1, "1080p": 2, "less": 1, "series": 1})
        self.assertEqual((found["disk"]["until"], found["heavy"][0], found["large"][:2], found["stuck"][0]), (50 * library.GB, 1, [1, 1], 5))
        self.assertEqual(found["disk"]["days"], round(50 / ((8 + 2 + 80 + 8 + 3) / 14)))


class Doing(Place):
    def test_a_copy_that_came_takes_the_place_of_the_dub(self):
        self.assertTrue(insights.come(self.shelf.books(), self.shelf.queue(NOW))[1]["here"])
        job = self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))[0]
        self.assertEqual((job["state"], job["code"]), ("done", ""))
        asked = self.house.asked[-1][2]
        self.assertEqual((asked["importMode"], asked["files"][0]["path"], asked["files"][0]["movieId"], asked["files"][0]["releaseGroup"]), ("copy", "/downloads/The.Dubbed.One.2004.1080p.BluRay.x264-GRP/film.mkv", 1, "GRP"))
        self.assertEqual(self.shelf.books().all[1]["file"]["audio"], "eng")   # without reading the library again

    def test_a_file_nobody_was_asked_about_stays(self):
        first, second = library.waits(11, "Great.Voyage.II.2013.2160p-GRP", 4, "Movie title mismatch", resolution=2160), library.waits(12, "Great.Voyage.II.2013.720p-GRP", 4, "Movie title mismatch", resolution=720)
        self.house.queue = [first, second]
        self.shelf.queue(NOW)
        jobs = self.ended(self.shelf.bring([(11, 4, None, 0), (12, 4, None, 0)], NOW))
        self.assertEqual([(j["state"], j["code"]) for j in jobs], [("done", ""), ("failed", "another_file")])
        self.assertEqual(self.house.films[4]["movieFile"]["quality"]["quality"]["resolution"], 2160)
        self.assertEqual(self.shelf.books().all[4]["file"]["resolution"], 2160)

    def test_one_film_out_of_a_pack(self):
        self.house.pack = [("Great.Voyage.2010.mkv", 60), ("Great.Voyage.II.2013.mkv", 40)]
        self.assertEqual(self.ended(self.shelf.bring([(4, 4, None, 0)], NOW))[0]["state"] if self.shelf.queue(NOW) else "", "done")
        self.assertEqual(self.house.asked[-1][2]["files"][0]["path"], "/downloads/Great.Voyage.II.2013.1080p-GRP/Great.Voyage.II.2013.mkv")

    def test_a_server_that_stumbles_in_the_middle(self):
        self.house.trips = 2
        self.house.brings = {"spoken": "fra", "took": "1:50:00"}
        self.assertEqual((self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))[0]["code"], self.shelf.books().all[1]["file"]["audio"]), ("odd_language", "fra"))

    def test_a_film_taken_in_while_the_library_is_read(self):
        old = store.read_json(self.shelf.path, {})
        self.shelf.process = mock.Mock(returncode=0, communicate=lambda timeout=0: (b"", None))
        self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))
        self.assertEqual(self.shelf.books().all[1]["file"]["audio"], "eng")
        store.write_json(self.shelf.path, {**old, "taken": old["taken"] + 1})   # the reading ends with what it saw before
        self.assertEqual(self.shelf.books().all[1]["file"]["audio"], "eng")
        self.shelf._wait(self.shelf.process)
        self.assertEqual(Desk(self.desk.data).shelf.books().all[1]["file"]["audio"], "eng")

    def test_a_repaired_film_is_counted_nowhere(self):
        row = {"group": "film_files", "id": "10", "level": "high", "title": "The Dubbed One", "where": "", "file": "", "link": {"server": "radarr", "path": "movie/1001"}, "notes": [{"code": "dub_only", "name": "x", "text": "x"}]}
        with mock.patch.object(self.desk, "shown", side_effect=lambda what, name, *_, instead=None: [row] if instead == [] and name == "library-check" else instead):
            self.assertEqual((rooms.frame(self.desk, NOW)["fix"], len(rooms._rows(self.desk, NOW))), (1, 1))
            self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))
            self.assertEqual((rooms.frame(self.desk, NOW)["fix"], rooms._rows(self.desk, NOW)), (0, []))

    def test_a_whole_group_is_hidden_at_once(self):
        self.shelf.hide("title", NOW)
        self.assertEqual(([g["cause"] for g in rooms.downloads(self.desk, NOW)["stuck"]], len(self.shelf.without("hidden"))), (["worse", "disc"], 3))

    def test_what_does_not_fit_in_the_new_file_is_said(self):
        self.house.brings = {"spoken": "fra", "took": "1:50:00"}
        self.assertEqual(self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))[0]["code"], "odd_language")
        self.house.brings = {"spoken": "eng", "took": "0:30:00"}
        self.assertEqual(self.ended(self.shelf.bring([(self.item("Great.Voyage.II")["n"], 4, None, 0)], NOW))[0]["code"], "odd_short")

    def test_a_file_radarr_did_not_take(self):
        self.house.takes = False
        job = self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))[0]
        self.assertEqual((job["state"], job["code"]), ("failed", "not_taken"))
        self.assertEqual([j["title"] for j in rooms.downloads(self.desk, NOW)["failed"]], ["The Dubbed One"])   # it stands there until somebody has seen it

    def test_a_fault_of_the_desk_itself_goes_into_its_log(self):
        said = []
        self.shelf.trouble = said.append
        with mock.patch.object(self.shelf, "_bring", side_effect=lambda *_: insights.named(7)):
            job = self.ended(self.shelf.bring([(self.item("Dubbed")["n"], 1, None, 10)], NOW))[0]
        self.assertEqual((job["state"], job["code"], job["detail"]), ("failed", "inside", "TypeError"))
        self.assertRegex(said[0], r"^bring: TypeError: .* \(insights\.py:\d+\)$")

    def test_a_film_nobody_had(self):
        item = self.item("Nobody")
        self.assertEqual([(m["title"], m["same"]) for m in self.shelf.recognise(item["n"])], [("Nobody Knows This", True)])
        self.assertEqual(self.ended(self.shelf.bring([(item["n"], None, 5001, 0)], NOW))[0]["state"], "done")
        self.assertEqual([a[1] for a in self.house.asked], ["movie", "command"])
        self.assertFalse(self.house.asked[0][2]["addOptions"]["searchForMovie"])
        with self.assertRaises(Refused):
            self.shelf.bring([(999, 1, None, 10)], NOW)

    def test_a_missing_part(self):
        self.assertEqual(self.ended(self.shelf.want(1, [1004], NOW))[0]["state"], "done")   # Radarr has it and does not look for it
        self.assertEqual([(a[0], a[1]) for a in self.house.asked], [("PUT", "movie/editor"), ("POST", "command")])
        del self.house.films[4]
        self.read()
        self.assertEqual(self.ended(self.shelf.want(1, [1004], NOW))[0]["state"], "done")
        made = self.house.asked[-1][2]
        self.assertEqual((made["qualityProfileId"], made["rootFolderPath"], made["addOptions"]["searchForMovie"]), (6, "/films", True))
        for saga, parts in ((1, [5]), (2, [1004]), (1, [])):
            with self.assertRaises(Refused):
                self.shelf.want(saga, parts, NOW)

    def test_other_copies(self):
        search, rows = self.shelf.candidates("radarr", 1, "")
        self.assertEqual([(r["release"], r["right"], r["fits"]) for r in rows], [("R1", True, True), ("R2", True, False), ("R0", False, False)])   # the wrong film is not among them
        self.assertNotIn("HIDDEN", json.dumps(rows))
        with self.assertRaises(Refused) as said:   # there is a file, and nobody agreed to replace it
            self.shelf.grab(search, 0, False)
        self.assertEqual(said.exception.code, "confirm")
        self.assertEqual(self.shelf.candidates("radarr", 5, "")[1][0]["release"], "R1")   # another search takes nothing from the first
        self.shelf.grab(search, 0, True)
        self.assertEqual(self.house.asked[-1][2], {"guid": "http://indexer/1?key=HIDDEN", "indexerId": 1})
        self.assertEqual(len(self.shelf.candidates("sonarr", 3, "77")[1]), 3)
        for wrong in ((search, 40), ("another", 0)):
            with self.assertRaises(Refused):
                self.shelf.grab(*wrong, True)

    def test_decisions_stay_and_can_be_taken_back(self):
        self.assertEqual(len(insights.loved(self.shelf.books(), self.shelf.without("fine"))), 1)
        self.shelf.decide("fine", "2", "Étoile & Sons", NOW)
        again = Desk(self.desk.data)
        self.assertEqual(again.shelf.without("fine"), {"2"})
        self.assertEqual(rooms.repair(again, "en", NOW, ["high"], poor=True)["poor"], [])
        self.assertEqual([r["what"] for r in rooms.repair(again, "en", NOW, ["high"], aside=True)["aside"]], ["fine"])
        self.shelf.decide("fine", "2", "", NOW, back=True)
        self.assertEqual(Desk(self.desk.data).shelf.without("fine"), set())

    def test_a_silent_server_leaves_what_it_said_last(self):
        self.assertEqual(len(self.shelf.queue(NOW)), 6)
        self.desk.set_server("radarr", self.url, "another-key")
        self.assertEqual(len(self.shelf.queue(NOW + 60)), 6)
        self.assertEqual(self.shelf.silent, {"radarr": "key_refused"})

    def test_a_server_that_takes_the_call_and_says_nothing(self):
        end = threading.Event()
        self.addCleanup(end.set)
        with mock.patch.object(arr.Server, "queue", side_effect=lambda: end.wait(20) and [] or []) as asked, mock.patch("library_desk.shelf.MOMENT", .2):
            began = time.monotonic()
            for step in range(4):
                self.shelf.queue(NOW + 100 * step)
            self.assertLess(time.monotonic() - began, 2)
            self.assertEqual(asked.call_count, 1)   # and nobody asks once more while it is silent

    def test_an_error_never_carries_an_address(self):
        self.assertEqual(arr._said([{"errorMessage": "no answer from http://indexer/1?key=HIDDEN today"}]), "no answer from … today")

    def test_pages_and_readings_at_the_same_time(self):
        """Each has a lock, and each asks the other: in the wrong order they would wait for ever."""
        end, trouble = time.monotonic() + 1.5, []

        def go(what):
            while time.monotonic() < end:
                try:
                    what()
                except Exception as error:
                    trouble.append(repr(error))
        self.shelf.refresh = type(self.shelf).refresh.__get__(self.shelf)
        works = [lambda: rooms.today(self.desk, "en", time.time()), lambda: rooms.repair(self.desk, "en", time.time(), ["high"]), lambda: self.shelf.refresh(time.time(), 0), lambda: rooms.frame(self.desk, time.time()),
                 lambda: self.desk.tick(time.time())]
        threads = [threading.Thread(target=go, args=(w,), daemon=True) for w in works]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertEqual((sum(t.is_alive() for t in threads), trouble), (0, []))
        for _ in range(300):
            if not self.shelf.process:
                break
            time.sleep(.05)
        self.assertIsNone(self.shelf.process)


class Pages(Site):
    """The same through the door, as the page asks for it."""

    def setUp(self):
        super().setUp()
        self.house = library.House()
        server, url = library.start(self.house)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = url

    def fill(self):
        for name in ("radarr", "sonarr"):
            self.assertEqual(self.ask("POST", "/api/settings", {name: {"url": self.url, "key": library.KEY}})[0], 200)
        store.write_json(self.desk.shelf.path, look.look(self.desk.surroundings(("radarr", "sonarr")), lambda line: None))

    def test_every_page_before_anything_is_set_up_and_after(self):
        for path in ("frame", "today", "repair", "sagas", "downloads", "tonight", "space", "work"):
            self.assertEqual(self.ask("GET", f"/api/{path}")[0], 401, path)
        self.sign_in()
        for _ in range(2):
            for path in ("frame", "today?l=ar", "today?l=en", "repair?l=ar", "repair?l=en&levels=medium", "repair?aside=1", "repair?poor=1", "sagas?kind=one", "sagas?kind=x", "downloads", "tonight?minutes=130&mood=any", "tonight?minutes=x&mood=y", "space", "work"):
                status, answer = self.ask("GET", f"/api/{path}")
                self.assertEqual(status, 200, f"{path}: {answer}")
                self.assertNotIn(library.KEY, json.dumps(answer))
            self.fill()
        self.assertEqual(self.ask("GET", "/api/frame")[1]["down"], 5)

    def test_what_replaces_is_confirmed(self):
        self.sign_in()
        self.fill()
        number = next(r["n"] for g in self.ask("GET", "/api/downloads")[1]["stuck"] for r in g["rows"] if r["of"] == 1)
        self.assertEqual(self.ask("POST", "/api/bring", {"rows": [{"n": number, "of": 1}]})[1]["error"], "confirm")
        self.assertEqual(self.house.asked, [])
        self.assertEqual(self.ask("POST", "/api/bring", {"rows": [{"n": number, "of": 1, "file": 10}], "confirm": True})[0], 200)
        search = self.ask("POST", "/api/candidates", {"server": "radarr", "of": 5})[1]["search"]
        self.assertEqual(self.ask("POST", "/api/grab", {"search": search, "n": 0})[1]["error"], "confirm")
        self.assertEqual(self.ask("POST", "/api/grab", {"search": search, "n": 0, "confirm": True})[0], 200)
        self.assertEqual(self.ask("POST", "/api/hide", {"cause": "title"})[0], 200)
        self.assertEqual(len(self.desk.shelf.without("hidden")), 3)
        for wrong in ({}, {"rows": []}, {"rows": [{"n": "1", "of": 1}]}, {"rows": [{"n": 1}]}):
            self.assertEqual(self.ask("POST", "/api/bring", {**wrong, "confirm": True})[0], 400, wrong)

    def test_a_picture_needs_the_word_of_the_page(self):
        self.sign_in()
        self.fill()
        word = self.ask("GET", "/api/session")[1]["art"]
        self.assertEqual(self.ask("GET", f"/art/{word}/r3/poster")[0], 200)
        self.assertIn("private", self.headers["Cache-Control"])
        for path in (f"/art/{'x' * len(word)}/r3/poster", f"/art/{word}/r3/other", f"/art/{word}/x3/poster", f"/art/{word}/r9/poster"):
            self.assertEqual(self.ask("GET", path)[0], 404, path)
        self.session = ""
        self.assertNotIn("art", self.ask("GET", "/api/session")[1])

    def test_a_server_that_refuses(self):
        self.sign_in()
        self.fill()
        self.desk.set_server("radarr", self.url, "another-key")
        self.assertEqual(self.ask("POST", "/api/candidates", {"server": "radarr", "of": 1}), (502, {"error": "key_refused", "detail": "Radarr"}))


class Looks(unittest.TestCase):
    def test_a_disk_is_told_once(self):
        rows = [{"path": "/volume1/films", "totalSpace": 100 * library.GB, "freeSpace": 5}, {"path": "/volume1", "totalSpace": 100 * library.GB, "freeSpace": 5}, {"path": "/", "totalSpace": library.GB, "freeSpace": 5}]
        self.assertEqual([d["path"] for d in look._disks(rows)], ["/volume1"])

    def test_no_file_of_the_tests_names_a_real_address(self):
        with open(os.path.join(os.path.dirname(__file__), "library.py"), encoding="utf-8") as f:
            self.assertEqual(re.findall(r"\b(?:192\.168|10\.\d+)\.\d+\.\d+", f.read()), [])


if __name__ == "__main__":
    unittest.main()
