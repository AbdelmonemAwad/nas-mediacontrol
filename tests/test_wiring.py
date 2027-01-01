# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What ties the parts together: the threads, the files at a start, and what one part may take for granted of another. Most of
these are faults that were there once."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from mediacontrol import arr, insights, rooms, store, stuck, web
from mediacontrol.desk import Desk
from mediacontrol.records import Records
from mediacontrol.rhythm import ROUND, Rhythm
from mediacontrol.torrents import LONG, Transmission
from mediacontrol.wire import Silent, Wire
from tests import library, test_desk, test_torrents
from tests.library import GB
from tests.test_library import NOW, Pages as Doors, Place


class Beat(unittest.TestCase):
    def test_the_servers_are_asked_also_while_nobody_looks(self):
        desk, stop, said, enough = mock.Mock(up={}), threading.Event(), [], threading.Event()
        desk.torrents.sample.side_effect = desk.threats.round.side_effect = ValueError("odd")
        desk.apps.rounds.side_effect = lambda: enough.set() if desk.apps.rounds.call_count > 2 and desk.origins.round.call_count else None
        wait = stop.wait
        with mock.patch.object(stop, "wait", lambda seconds: wait(.01)):
            thread = threading.Thread(target=web.beat, args=(desk, stop, said.append), daemon=True)
            thread.start()
            self.assertTrue(enough.wait(10))
            stop.set()
            thread.join(10)
        self.assertGreater(desk.torrents.sample.call_count, 2)
        self.assertTrue(said[0].startswith("ValueError: odd"))


class Start(Place):
    def test_a_reading_that_hangs_is_ended(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; print('at films', flush=True); time.sleep(60)"], stdout=subprocess.PIPE)
        began = time.monotonic()
        with mock.patch("mediacontrol.shelf.TOO_LONG", 2):
            self.shelf._wait(child, self.shelf.era)
        self.assertLess(time.monotonic() - began, 30)
        self.assertEqual((self.shelf.far, self.shelf.process), ({"at": "films"}, None))

    def test_the_plan_is_there_after_a_restart(self):
        rows = [[{"name": f"r{n}", "kind": "poor", "of": n, "file": 0, "server": "radarr", "about": {"title": str(n)}} for n in range(12)]]
        self.shelf.steps("d", rows, str)
        self.shelf.more_today("d")
        before = self.shelf.steps("d", rows, str)
        self.assertEqual((len(before), Desk(self.desk.data).shelf.steps("d", [], lambda step: None)), (8, before))

    def test_the_small_files_never_stop_the_desk(self):
        wrong = {"rhythm.json": [{"servers": {"radarr": one}} for one in (None, {"hours": {}}, {"first": 1}, {"first": 1, "hours": {"x": [1, 0, 0]}}, {"first": 1, "hours": {"5": [1, 0]}})],
                 "plan.json": [{"day": "2020-01-01", "many": 4, "steps": [one]} for one in (None, 5, {}, {"name": "r9"}, {"name": "r9", "kind": "poor", "of": 9, "about": {"title": "x"}})],
                 "sorts.json": [{"words": {"radarr": one}} for one in (None, "x", [], ["http://x"], [1, []], ["http://x", "cinema"], ["http://x", [5]])] + [{"words": []}, {"whose": {"A": "nobody"}}, {"whose": {"A": None}}],
                 "threats.json": [{"looked": {"A": None}}, {"found": {"a": {}}}, {"found": []}, {"gone": [5]}, {"downloads": {"radarr:x": 1}}, {"library": {"at": []}}, {"told": None}]}
        for name, tables in wrong.items():
            for table in [*tables, ...]:
                with self.subTest(name=name, table=str(table)), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
                    path = os.path.join(place, name)
                    if table is ...:
                        os.mkdir(path)   # as good as a file that cannot be opened
                    else:
                        store.write_json(path, {"format": 1, **table})
                    desk = Desk(place)
                    desk.set_server("radarr", self.url, library.KEY)
                    store.write_json(desk.shelf.path, self.shelf.books().table)
                    self.assertEqual([n["code"] for n in desk.notes], ["damaged"])
                    self.assertEqual(desk.shelf.server("radarr").ask("system/status")["appName"], "Radarr")
                    self.assertIn("ok", desk.records.answers()["radarr"]["hours"])
                    rooms.today(desk, "en", NOW)
                    self.assertEqual(Desk(place).notes, [])

    def test_a_file_with_decisions_does_stop_it(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            os.mkdir(os.path.join(place, "decided.json"))
            self.assertRaises(OSError, Desk, place)

    def test_the_marks_stay_with_the_same_server(self):
        self.desk.records.heard("radarr", "server_silent")
        self.desk.set_server("radarr", self.url, "", page="http://nas.example:7878")
        self.assertIn("away", self.desk.records.rhythm.of("radarr")["hours"])
        self.desk.set_server("radarr", self.url + "/other", library.KEY)
        self.assertNotIn("away", self.desk.records.rhythm.of("radarr")["hours"])

    def test_a_late_answer_of_a_server_that_was_taken_out(self):
        self.desk.set_server("sonarr", "", "")
        self.desk.records.heard("sonarr", "server_slow")
        self.assertEqual((self.desk.records.ongoing(), "sonarr" in self.desk.records.rhythm.table["servers"]), (0, False))

    def test_a_download_of_very_many_files(self):
        with tempfile.TemporaryDirectory() as place, mock.patch("mediacontrol.stuck.MOST", 3):
            for n in range(3):
                store.write(os.path.join(place, str(n)), b"12345")
            self.assertEqual(stuck._frees(place), 15)
            store.write(os.path.join(place, "more"), b"1")
            self.assertIsNone(stuck._frees(place))


class Plan(Place):
    """The plan of the day, while the servers go their own ways."""

    def setUp(self):
        super().setUp()
        self.house.queue = []
        self.found(10)

    def found(self, *files):
        """What the check of the library has against the first film."""
        rows = [{"group": "film_files", "id": str(n), "level": "high", "title": "The Dubbed One", "where": "", "file": "", "link": {"server": "radarr", "path": "movie/1001"}, "notes": [{"code": "dub_only", "name": "x", "text": "x"}]} for n in files]
        look = mock.patch.object(Desk, "shown", lambda desk, what, name, *_, instead=None: rows if instead == [] and name == "library-check" else instead)
        look.start()
        self.addCleanup(look.stop)

    def plan(self, desk=None, now=NOW):
        desk = desk or self.desk
        desk.shelf.asked = 0
        return {s["name"]: s["done"] for s in rooms.today(desk, "en", now)["plan"]}

    def comes(self):
        self.house.queue = [library.waits(50, "The.Dubbed.One.2004.1080p.BluRay-NEW", 1, status="downloading", state="downloading", sizeleft=3 * GB, timeleft="01:00:00")]

    def another(self, film, number, **more):
        self.house.films[film]["movieFile"] = {**self.house.films[film]["movieFile"], "id": number, **more}

    def test_a_copy_that_radarr_took_in_by_itself(self):
        self.assertEqual(self.plan()["r1"], "")
        self.comes()
        self.assertEqual(self.plan()["r1"], "coming")
        self.house.queue = []
        self.another(1, 999, mediaInfo={"runTime": "1:50:00", "audioLanguages": "eng"})
        self.assertEqual(self.plan()["r1"], "replaced")   # at once, and not when the library is read the next time

    def test_a_copy_that_was_taken_in_is_written_down_once(self):
        self.plan()
        self.comes()
        self.assertEqual(self.plan()["r1"], "coming")
        self.house.queue = []
        self.another(1, 999, mediaInfo={"runTime": "1:50:00", "audioLanguages": "eng"})
        with mock.patch.object(self.shelf, "_patch", wraps=self.shelf._patch) as patch:
            for _ in range(4):   # a page that stays open, and it is not the one with the plan
                self.shelf.asked = 0
                rooms.downloads(self.desk, NOW)
        self.assertEqual((patch.call_count, self.shelf.books().all[1]["file"]["id"]), (1, 999))
        self.assertEqual(self.plan()["r1"], "replaced")

    def test_a_copy_that_was_given_up(self):
        self.plan()
        self.comes()
        self.assertEqual(self.plan()["r1"], "coming")
        self.house.queue = []
        self.assertEqual(self.plan()["r1"], "")

    def test_a_film_that_is_gone_with_its_download(self):
        self.plan()
        self.comes()
        self.assertEqual(self.plan()["r1"], "coming")
        self.house.queue = []
        self.house.quiet = ("movie",)
        self.plan()
        self.assertEqual(self.shelf.silent, {})   # of the queue itself nothing is wrong

    def test_on_its_way_over_a_restart(self):
        self.plan()
        self.comes()
        self.assertEqual(self.plan()["r1"], "coming")
        self.house.quiet = ("queue",)
        again = Desk(self.desk.data)
        self.assertEqual((self.plan(again)["r1"], again.shelf.silent), ("coming", {"radarr": "server_said", "sonarr": "server_said"}))
        self.assertEqual({s["name"]: s["done"] for s in store.read_json(self.desk._path("plan.json"), {})["steps"]}["r1"], "coming")

    def test_nothing_is_fixed_before_the_queue_is_known(self):
        self.house.queue = library.queue()
        with mock.patch.object(self.shelf, "queue", side_effect=lambda now: []):   # it takes longer than a page waits
            first = rooms.today(self.desk, "en", NOW)["plan"]
        self.assertEqual((first[0]["kind"], os.path.exists(self.desk._path("plan.json"))), ("poor", False))
        self.shelf.asked = 0
        self.assertEqual(rooms.today(self.desk, "en", NOW)["plan"][0]["kind"], "arrived")
        self.assertEqual(store.read_json(self.desk._path("plan.json"), {})["steps"][0]["kind"], "arrived")

    def test_the_queue_of_yesterday_makes_no_plan_for_today(self):
        self.plan()
        self.shelf.told_at = NOW - 86400
        with mock.patch.object(self.shelf, "queue", side_effect=lambda now: self.shelf.rows):
            rooms.today(self.desk, "en", NOW + 86400)
            self.assertEqual(self.shelf.plan["day"], rooms.day_of(self.desk, NOW))

    def test_a_step_whose_film_has_another_weak_copy(self):
        self.assertEqual(self.plan()["r2"], "")
        self.another(2, 21, quality={"quality": {"name": "WEBDL-720p", "resolution": 720}})
        self.read()
        self.assertEqual(self.plan()["r2"], "")
        self.shelf.decide("fine", "2", "x", NOW)
        self.assertEqual(self.plan()["r2"], "fine")   # and not "replaced", which nobody did
        self.assertEqual({s["name"]: s["file"] for s in store.read_json(self.desk._path("plan.json"), {})["steps"]}["r2"], 21)

    def test_each_word_for_a_step(self):
        hows = []
        with mock.patch.object(self.shelf, "steps", side_effect=lambda day, choices, how, sure: hows.append(how) or []), \
             mock.patch("mediacontrol.rooms._come", side_effect=lambda desk, queue, sharper=False: {2: {"here": False}, 3: {"here": True}}):
            rooms._plan(self.desk, NOW, self.shelf.queue(NOW), [])
            self.shelf.silent = {"radarr": "server_silent"}
            rooms._plan(self.desk, NOW, self.shelf.rows, [])
        books = self.shelf.books()
        step = lambda of, **more: {"kind": "poor", "of": of, "server": "radarr", "done": "", "file": books.all[of]["file"]["id"] if "file" in books.all[of] else 0, **more}
        part = lambda film: {"kind": "part", "part": {"tmdb": books.all[film]["tmdb"]}}
        how, unsure = hows
        self.assertEqual((how(step(1)), how(step(2)), how({**step(1), "file": 7})), ("", "coming", "replaced"))
        self.assertEqual((how(part(1)), how(part(4))), ("here", ""))
        with mock.patch.dict(books.by_tmdb[books.all[4]["tmdb"]], {"wanted": True}):
            self.assertEqual(how(part(4)), "asked")
        with mock.patch.object(self.desk, "aside", return_value={"g": {"10": {}}}), mock.patch.object(Desk, "shown", lambda desk, what, *_, instead=None: what()):
            self.assertEqual(how(step(1, tool="library-check", group="g", id=10)), "aside")
        self.assertEqual((unsure(step(1, come={"n": 1})), unsure(step(1, done="coming")), unsure(step(1))), (None, None, ""))
        self.desk.unread["library-check"] = "damaged"
        self.assertIsNone(how(step(1, tool="library-check", group="g", id=10)))


class Downloads(Place):
    TORRENT = {"state": "loading", "down": 0, "active": 50, "added": 10, "site": "x", "private": False, "guarded": False}

    def items(self, rests):
        item = next(iter(self.shelf.queue(NOW)))
        return [{**item, "state": "loads", "n": n, "download": f"d{n}", "rest": rest} for n, rest in enumerate(rests, 1)]

    def test_what_stands_still_is_listed_too(self):
        torrents = {"D1": self.TORRENT, "D2": {**self.TORRENT, "active": 80}, "D3": {**self.TORRENT, "down": 7}, "D4": {**self.TORRENT, "down": 9}}
        out = insights.downloads(self.shelf.books(), self.items((None, None, 90, None)), torrents=torrents)
        self.assertEqual([(r["n"], r["speed"], r["still"]) for r in out["active"]], [(3, 7, None), (4, 9, None), (2, 0, 80), (1, 0, 50)])   # what moves is never cut before what does not

    def test_those_beyond_the_sixtieth_are_counted(self):
        found = {"active": [{"n": n, "key": f"radarr:D{n}"} for n in range(100)], "waits": 3, "sites": [], "stuck": []}
        with mock.patch("mediacontrol.rooms._seen", return_value=found):
            out = rooms.downloads(self.desk, NOW)
        self.assertEqual((len(out["active"]), out["waits"]), (60, 43))

    def test_the_speeds_stand_on_the_page(self):
        self.desk.set_server("transmission", "http://127.0.0.1:9", "x", user="y")
        self.desk.torrents.line.append((self.desk.clock(), 5, 6))
        with mock.patch.object(type(self.desk.torrents), "all", return_value={}):
            self.assertEqual(rooms.downloads(self.desk, NOW)["speeds"], {"down": 5, "up": 6})


class Shown(Place):
    def test_of_each_cause_one_before_there_are_two_of_any(self):
        stuck = [{"cause": cause, "count": n, "rows": [{"art": f"{cause}{i}", "title": "x", "server": "radarr"} for i in range(n)]} for cause, n in (("better", 5), ("title", 1), ("packed", 2))]
        with mock.patch("mediacontrol.rooms._seen", return_value={"stuck": stuck, "active": [], "waits": 0}):
            faces = rooms.today(self.desk, "en", NOW)["lanes"]["stuck"]["faces"]
        self.assertEqual([f["art"] for f in faces], ["better0", "title0", "packed0", "better1"])

    def test_no_film_for_tonight_that_is_not_whole(self):
        def titles(*codes, level="high"):
            rows = [{"group": "film_files", "id": "10", "level": level, "title": "The Dubbed One", "where": "", "file": "", "link": {"server": "radarr", "path": "movie/1001"}, "notes": [{"code": code, "name": "x", "text": "x"} for code in codes]}]
            with mock.patch.object(Desk, "shown", lambda desk, what, name, *_, instead=None: rows if instead == [] and name == "library-check" else instead):
                return {r["title"] for r in rooms.tonight(self.desk, NOW, 300, "any", False, False)["rows"]}
        for codes, level in ((("dub_only",), "high"), (("long",), "medium"), (("dub_first",), "info")):
            self.assertIn("The Dubbed One", titles(*codes, level=level), codes)
        for codes, level in ((("short",), "high"), (("short",), "medium"), (("dub_only", "short"), "high"), (("unreadable",), "medium"), (("before_release",), "medium")):
            self.assertNotIn("The Dubbed One", titles(*codes, level=level), codes)

    def test_a_server_that_never_told_its_queue(self):
        self.assertEqual(rooms.downloads(self.desk, NOW)["unheard"], [])
        self.house.quiet = ("queue",)
        again = Desk(self.desk.data)
        self.assertEqual([rooms.downloads(again, NOW)["unheard"], rooms.today(again, "en", NOW)["unheard"]], [["radarr", "sonarr"]] * 2)
        self.house.quiet, again.shelf.asked = (), 0
        again.shelf.rest.clear()
        self.assertEqual(rooms.downloads(again, NOW)["unheard"], [])
        self.house.quiet, again.shelf.asked = ("queue",), 0
        self.assertEqual((rooms.downloads(again, NOW)["unheard"], sorted(again.shelf.silent)), ([], ["radarr", "sonarr"]))   # it was heard once: there is a last reading

    AWAY = "http://192.0.2.1:7878"

    def away(self, wait=lambda: None):
        """Nobody is at that address, and it takes `wait` until that is known."""
        queue = arr.Server.queue

        def asked(server):
            if server.url == self.AWAY:
                wait()
                raise Silent("server_silent", server.label)
            return queue(server)
        return mock.patch("mediacontrol.arr.Server.queue", asked)

    def test_a_server_at_another_address_has_told_nothing_yet(self):
        def seen():
            with self.away():
                out = rooms.downloads(self.desk, NOW)
            return out["unheard"], {r["server"] for r in self.shelf.rows}   # nothing waits in the queue of this Sonarr
        self.assertEqual(seen(), ([], {"radarr"}))
        self.desk.set_server("plex", self.url, "abcdefgh12")   # another one was entered: that says nothing about these
        self.assertEqual((sorted(self.shelf.heard), {r["server"] for r in self.shelf.rows}), (["radarr", "sonarr"], {"radarr"}))
        self.desk.set_server("radarr", self.AWAY, library.KEY)
        self.assertEqual(seen(), (["radarr"], set()))
        self.desk.set_server("sonarr", "", "")
        self.desk.set_server("sonarr", self.AWAY, library.KEY)
        self.assertEqual(seen(), (["radarr", "sonarr"], set()))
        self.desk.set_server("radarr", self.url, library.KEY)
        self.assertEqual(seen(), (["sonarr"], {"radarr"}))

    def test_a_corrected_address_is_asked_at_once(self):
        """Not only when the wrong one has been waited for to the end."""
        known = threading.Event()
        self.addCleanup(known.set)
        self.desk.set_server("radarr", self.AWAY, library.KEY)
        with self.away(lambda: known.wait(30)):
            with mock.patch("mediacontrol.shelf.MOMENT", .1):
                self.assertEqual(self.shelf.queue(NOW), [])
            slow = self.shelf.asking
            self.desk.set_server("radarr", self.url, library.KEY)
            self.assertTrue(self.shelf.queue(NOW))
            self.assertTrue(slow.is_alive())
            known.set()
            slow.join(30)
        self.assertEqual((sorted(self.shelf.heard), self.shelf.silent, self.shelf.asking), (["radarr", "sonarr"], {}, None))

    def test_an_answer_of_the_old_address_is_not_kept(self):
        self.shelf.queue(NOW)
        queue = type(self.shelf.server("radarr")).queue

        def moved(server):
            rows = queue(server)
            if server.name == "radarr" and server.url == self.url:
                self.desk.set_server("radarr", self.AWAY, library.KEY)
            return rows
        self.shelf.asked = 0
        with mock.patch("mediacontrol.arr.Server.queue", moved):
            self.assertEqual(self.shelf.queue(NOW), [])
        self.assertEqual((sorted(self.shelf.heard), self.shelf.asked), (["sonarr"], 0))   # and all are asked again at the next look

    def test_why_a_program_is_silent(self):
        self.house.quiet = ("system",)
        cards = {c["id"]: c for c in self.desk.apps.cards(NOW)}
        self.assertEqual([(cards[n]["state"], cards[n]["why"]) for n in ("radarr", "plex")], [("silent", "server_said"), ("unset", "")])


class Night(test_desk.Case):
    plan = test_desk.Schedules.plan

    def test_only_the_same_work_says_how_long_it_takes(self):
        self.plan("13:00")
        runs = [{"id": f"{n}", "addon": "sweeper", "action": action, "by": by, "asked": self.now - 90000, "started": self.now - 90000, "ended": self.now - 90000 + took, "state": state, "exit": 0, "why": "", "facts": {}}
                for n, (action, by, took, state) in enumerate((("install", "you", 900, "finished"), ("look", "you", 3, "finished"), ("run", "plan", 50, "failed")))]
        self.desk.state["runs"]["sweeper"] = runs
        night = rooms.night(self.desk, "en", self.now)[0]
        self.assertEqual((night["usual"], night["length"]), (None, None))
        runs.append({**runs[2], "id": "9", "state": "finished", "ended": runs[2]["started"] + 60})
        night = rooms.night(self.desk, "en", self.now)[0]
        self.assertEqual((night["usual"], night["length"]), (60, 60))

    def test_on_a_day_it_was_not_planned_for_nothing_is_missing(self):
        def due(ahead):
            return rooms.night(self.desk, "en", self.now + ahead)[0]["due"]
        today = self.desk.local(self.now)
        self.plan("13:00", days=[today.weekday()])
        at = test_desk.seconds_until(self.now, 13)
        self.assertEqual([due(s) for s in (at - 60, at + 60, at + 86400 - 60, at + 86400 + 60)], [False, True, True, False])

    def test_a_run_that_was_missed_is_told_at_its_time(self):
        self.plan("13:00")
        self.now += test_desk.seconds_until(self.now, 13) + 5 * 3600
        self.desk._never("sweeper", "run", "missed", self.now)
        last = rooms.night(self.desk, "en", self.now)[0]["last"]
        self.assertEqual((last["state"], last["start"], last["seconds"]), ("missed", "13:00", None))


class Slow(unittest.TestCase):
    """A server that is late is there all the same."""

    def test_only_a_question_that_was_given_time_is_large(self):
        heard, wire = [], Wire("Plex", "http://nas.example")
        wire.heard = lambda server, code="", detail="", seconds=0.0, large=False: heard.append(large)
        with mock.patch("urllib.request.OpenerDirector.open", return_value=mock.MagicMock()) as opened:
            for given in (None, 15, 60):
                wire.open("x", timeout=given)
        self.assertEqual((heard, [c.kwargs["timeout"] for c in opened.call_args_list]), ([False, False, True], [60, 15, 60]))
        self.assertTrue(Transmission.small(None, {"method": "session-stats"}))
        self.assertFalse(Transmission.small(None, {"method": "torrent-get"}))

    def test_the_hours_of_a_late_server(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            book = Records(place, lambda: NOW)
            for name, code, seconds, large in (("plex", "", 4, False), ("sonarr", "server_slow", 40, False), ("radarr", "server_silent", 0, False), ("lidarr", "", 60, True)):
                book.heard(name, code, seconds=seconds, large=large)
            self.assertEqual({n: a["hours"][-1] for n, a in book.answers().items()}, {"plex": "slow", "sonarr": "slow", "radarr": "away", "lidarr": "ok"})
            book.heard("plex", seconds=.1)
            book.heard("plex", seconds=5)
            book.heard("plex", seconds=60, large=True)   # it says nothing about how quick the others are
            self.assertEqual(book.answers()["plex"]["hours"][-1], "slow")

    def test_the_disk_keeps_nobody_waiting(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            rhythm, writes, goes_on = Rhythm(os.path.join(place, "rhythm.json"), lambda: NOW, []), threading.Event(), threading.Event()
            with mock.patch("mediacontrol.rhythm.store.write_json", side_effect=lambda path, table: writes.set() or goes_on.wait(10)):
                thread = threading.Thread(target=rhythm.keep, daemon=True)
                thread.start()
                self.assertTrue(writes.wait(10))
                began = time.monotonic()
                rhythm.heard("radarr", False, .1)
                self.assertEqual(rhythm.of("radarr")["hours"][-1], "ok")
                self.assertLess(time.monotonic() - began, 5)
                goes_on.set()
                thread.join(10)

    def test_a_clock_that_was_set_back(self):
        now = [NOW + 6 * 3600]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            rhythm = Rhythm(os.path.join(place, "rhythm.json"), lambda: now[0], [])
            rhythm.heard("radarr", False)
            now[0] = NOW
            self.assertGreater(rhythm.quiet("radarr"), ROUND)
            rhythm.heard("radarr", False)
            self.assertTrue(os.path.exists(rhythm.path))


class Sample(test_torrents.Place):
    network = False

    def test_it_is_given_the_time_that_others_take(self):
        with mock.patch.object(Transmission, "call", return_value={}) as asked:
            self.keeper.sample()
        self.assertEqual(asked.call_args.kwargs["timeout"], LONG)

    def test_a_clock_that_was_set_back(self):
        self.house.torrents[2].update(rateDownload=5 * 10**6)
        self.now += 6 * 3600
        self.keeper.sample()
        self.now -= 6 * 3600
        self.assertEqual((self.keeper.speeds(), self.keeper.drawn()), (None, []))
        self.keeper.sample()
        self.assertEqual([at for at, _, _ in self.keeper.drawn()], [0])

    def test_a_login_that_is_let_in_again(self):
        with mock.patch.object(Transmission, "ask", side_effect=Silent("not_let_in", "Transmission")):
            self.keeper.sample()
        self.assertGreater(self.keeper.nap, self.now)
        self.keeper.pulse([2])
        self.assertEqual(self.keeper.nap, 0)

    def test_the_answer_to_an_old_login(self):
        def late(server, *_, **__):
            self.keeper.anew()   # another login is entered while this question is on its way
            raise Silent("key_refused", "Transmission")
        with mock.patch.object(Transmission, "ask", late):
            self.keeper.sample()
        self.assertEqual(self.keeper.nap, 0)

    def test_how_far_the_checking_is(self):
        self.house.torrents[2].update(status=2, recheckProgress=.4567)
        self.house.torrents[4].update(status=1, recheckProgress=0)
        self.keeper.all(self.now)
        rows = {r["id"]: r["checked"] for r in self.keeper.pulse([2, 4, 5])["rows"]}
        self.assertEqual(rows, {2: 45.7, 4: None, 5: None})

    def test_since_when_nothing_has_come(self):
        def came():
            self.keeper.asked = 0
            return self.keeper.all(self.now)["03" * 20]["came"]
        self.house.torrents[3].update(rateDownload=0, activityDate=self.now)
        self.assertEqual(came(), self.now)
        self.now += 1500
        self.house.torrents[3].update(activityDate=self.now)   # it gives to others
        self.assertEqual(came(), self.now - 1500)
        self.keeper.act("priority", [3], 1)   # an order brings nothing
        self.assertEqual(self.keeper.rows["03" * 20]["came"], self.now - 1500)
        self.assertEqual(came(), self.now - 1500)
        self.house.torrents[3].update(leftUntilDone=3 * GB, activityDate=self.now)
        self.assertEqual(came(), self.now)


class Rounds(Place):
    def test_the_cards_keep_what_they_knew(self):
        now = [NOW]
        self.desk.clock = lambda: now[0]

        def done():
            for thread, _ in list(self.desk.apps.apps["radarr"].busy.values()):
                thread.join(10)
        self.desk.apps.cards(NOW)
        done()
        known = set(self.desk.apps.apps["radarr"].kept)
        for _ in range(6):
            now[0] += ROUND + 1
            self.desk.records.rhythm.last.clear()   # its clock is the real one
            self.desk.apps.rounds()
            done()
        self.assertGreater(len(known), 2)
        self.assertEqual(set(self.desk.apps.apps["radarr"].kept), known)


class Period(unittest.TestCase):
    def test_what_goes_on_is_in_every_period(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            now = [NOW]
            book = Records(place, lambda: now[0])
            over, runs, failed = book.begin("bring"), book.begin("bring"), book.begin("bring")
            book.end(over, "done")
            book.heard("plex", "key_refused")
            book.heard("sonarr", "server_silent")
            book.heard("sonarr")
            now[0] += 100_000
            book.end(failed, "failed", "server_said")
            now[0] += 10
            self.assertEqual({r["n"] for r in book.page("deeds", since=now[0] - 1000)["rows"]}, {runs, failed})
            self.assertEqual({r["server"] for r in book.page("faults", since=now[0] - 1000)["rows"]}, {"", "plex"})


class Doorway(Doors):
    test_every_page_before_anything_is_set_up_and_after = test_what_replaces_is_confirmed = test_a_picture_needs_the_word_of_the_page = test_a_server_that_refuses = None

    def test_more_steps_and_a_period_of_the_book(self):
        self.sign_in()
        self.fill()
        self.assertEqual(self.ask("GET", "/api/today")[0], 200)
        self.assertEqual((self.ask("POST", "/api/plan-more", {})[0], self.desk.shelf.plan["many"]), (200, 8))
        self.assertGreater(self.ask("GET", "/api/log?book=deeds")[1]["count"], 0)
        self.assertEqual(self.ask("GET", f"/api/log?book=deeds&since={int(time.time()) + 1000}")[1]["count"], 0)


if __name__ == "__main__":
    unittest.main()
