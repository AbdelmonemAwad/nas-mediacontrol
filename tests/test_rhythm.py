# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""How the servers answered during the last day, and the questions that are asked while nobody looks."""
import os
import tempfile
import unittest
from unittest import mock

from library_desk import store
from library_desk.desk import Desk
from library_desk.records import Records
from library_desk.rhythm import HOURS, REFUSED, ROUND, Rhythm
from library_desk.wire import Silent
from tests import library

NOW = 1_767_700_000 // 3600 * 3600   # the start of an hour


class Hours(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.folder, self.path, self.now = place.name, os.path.join(place.name, "rhythm.json"), NOW
        self.rhythm = self.open()

    def open(self):
        return Rhythm(self.path, lambda: self.now, [])

    def test_a_day_of_marks(self):
        self.assertEqual(self.rhythm.of("radarr"), {"first": 0, "hours": [""] * HOURS})
        self.rhythm.heard("radarr", False, .1)
        self.now += 3600
        for seconds in (9, 9, .1):
            self.rhythm.heard("radarr", False, seconds)
        self.now += 7200
        self.rhythm.heard("radarr", False, .1)
        self.rhythm.heard("radarr", True)
        self.assertEqual(self.rhythm.of("radarr"), {"first": NOW, "hours": [""] * 20 + ["ok", "slow", "", "away"]})
        self.assertEqual(self.rhythm.of("sonarr")["hours"], [""] * HOURS)
        self.now += 21 * 3600
        self.assertEqual(self.rhythm.of("radarr")["hours"], ["slow", "", "away"] + [""] * 21)
        self.rhythm.heard("radarr", False, .1)
        self.assertEqual(len(self.rhythm.table["servers"]["radarr"]["hours"]), 3)   # what is older is not kept

    def test_an_answer_that_may_take_its_time_is_not_slow(self):
        self.rhythm.heard("transmission", False, 40, large=True)
        self.assertEqual(self.rhythm.of("transmission")["hours"][-1], "ok")

    def test_after_a_restart_it_is_still_known(self):
        self.rhythm.heard("radarr", True)
        self.assertFalse(os.path.exists(self.path))
        self.now += 700
        self.rhythm.heard("radarr", False)
        self.assertEqual(self.open().of("radarr")["hours"][-1], "away")
        self.now += 5
        self.rhythm.heard("plex", False)
        self.rhythm.keep()
        self.assertEqual(self.open().of("plex")["hours"][-1], "ok")

    def test_a_full_disk_stops_nothing(self):
        self.now += 700
        with mock.patch("library_desk.rhythm.store.write_json", side_effect=OSError(28, "No space left on device")):
            self.rhythm.heard("radarr", False)
        self.assertEqual(self.rhythm.of("radarr")["hours"][-1], "ok")

    def test_another_address_begins_anew(self):
        self.rhythm.heard("radarr", True)
        self.rhythm.forget("radarr")
        self.assertEqual(self.rhythm.of("radarr")["hours"], [""] * HOURS)
        self.assertGreater(self.rhythm.quiet("radarr"), ROUND)

    def test_the_books_tell_it(self):
        book = Records(self.folder, lambda: self.now)
        book.heard("radarr", seconds=.2)
        book.heard("sonarr", "server_silent")
        book.heard("plex", "key_refused")
        self.assertEqual({name: about["hours"][-1] for name, about in book.answers().items()}, {"radarr": "ok", "sonarr": "away", "plex": "away"})
        self.assertEqual((book.ongoing(), book.refuses("plex"), book.refuses("sonarr"), book.refuses("lidarr")), (2, True, False, False))
        book.heard("sonarr")
        self.assertEqual(book.ongoing(), 1)
        book.sleep()
        self.assertEqual(sorted(store.read_json(self.path, {})["servers"]), ["plex", "radarr", "sonarr"])

    def test_a_period_of_the_books(self):
        book = Records(self.folder, lambda: self.now)
        old = book.begin("bring")
        book.end(old, "done")
        book.heard("sonarr", "server_silent")   # this one lasts
        self.now += 100_000
        new = book.begin("bring")
        book.end(new, "failed", "server_said")
        book.heard("sonarr", "server_silent")
        self.assertEqual([r["n"] for r in book.page("deeds", since=self.now - 1000)["rows"]], [new])
        self.assertEqual(len(book.page("deeds")["rows"]), 2)
        self.assertEqual({r.get("server") for r in book.page("faults", since=self.now - 1000)["rows"]}, {"", "sonarr"})


class Rounds(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        server, url = library.start(library.House())
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.now = NOW
        self.desk = Desk(place.name, clock=lambda: self.now)
        self.desk.set_server("radarr", url, library.KEY)

    def round(self):
        """The questions of one round, each with its answer."""
        self.desk.apps.rounds()
        for thread, _ in list(self.desk.apps.apps["radarr"].busy.values()) if "radarr" in self.desk.apps.apps else ():
            thread.join(10)

    def test_whoever_was_not_asked_for_a_while_is_asked(self):
        self.round()
        self.assertEqual(self.desk.records.answers()["radarr"]["hours"][-1], "ok")
        with mock.patch("library_desk.apps.App.ask", side_effect=Silent("server_silent", "Radarr")) as asked:
            self.now += ROUND - 1
            self.round()
            self.assertEqual(asked.call_count, 0)
            self.now += 2
            self.round()
            self.assertEqual(asked.call_count, 1)

    def test_a_key_that_was_refused_is_not_sent_every_few_minutes(self):
        self.desk.records.heard("radarr", "key_refused")
        with mock.patch("library_desk.apps.App.ask", side_effect=Silent("key_refused", "Radarr")) as asked:
            for _ in range(11):
                self.now += ROUND
                self.round()
            self.assertEqual(asked.call_count, 0)
            self.now += REFUSED
            self.round()
            self.assertEqual(asked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
