# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The desk with a clock that is moved by hand: schedules, runs, tools that go silent, results that wait."""
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

from mediacontrol import addons, notify, rooms, store, views
from mediacontrol.desk import Desk, Refused

TOOL = {"name": "Sweeper", "about": "Sweeps.", "changes": "It moves dust.", "run": {"in": "container", "image": "example/sweeper"},
        "actions": [{"id": "run", "command": "sweep", "effect": "changes"}, {"id": "wipe", "command": "wipe", "effect": "deletes"}],
        "settings": [{"key": "ROOMS", "type": "number"}], "result": {"finished": "all done"}}
OTHER = {**TOOL, "name": "Duster"}
LOGGED = {"name": "Logger", "about": "Logs.", "watch": {"file": "log", "quiet_minutes": 30}, "result": {"finished": "all done"}}
LINKED = {"name": "Linked", "about": "Links.", "page": "http://192.168.1.10:1"}
START = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc).timestamp()   # a Monday


def result(films, *rows):
    return json.dumps({"result": 1, "rows": [{"group": "films", "id": str(i), "level": level, "title": f"Film {i}", "notes": [{"code": "short", "name": "Short", "text": "x"}]} for i, level in rows],
                       "facts": [{"code": "films", "label": "Films", "value": films}]}).encode()


def seconds_until(now, hour):
    """The seconds until this hour comes round again."""
    return (hour * 3600 - now % 86400) % 86400


class Case(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.data, self.now = place.name, START
        self.desk = self.open()
        self.desk.add("sweeper", TOOL)

    def open(self):
        return Desk(self.data, local=lambda t: datetime.fromtimestamp(t, timezone.utc), shipped=getattr(self, "shipped", {}), clock=lambda: self.now)

    def later(self, seconds, step=None):
        end = self.now + seconds
        while self.now < end:
            self.now = min(end, self.now + (step or seconds))
            self.desk.tick(self.now)

    def hello(self, name="sweeper", fresh=False):
        return dict(line.split("=", 1) for line in self.desk.hello(name, ["run", "wipe"], fresh, self.now).splitlines())

    def last(self, name="sweeper"):
        return self.desk.state["runs"][name][0]

    def through(self, name="sweeper", text=b"all done\n", code="0", raw=None):
        """One whole run, as runner.sh does it."""
        self.hello(name)
        self.desk.ask(name, "run", "you", self.now)
        self.later(1)
        run = self.hello(name)["id"]
        self.desk.output(name, run, 0, text, self.now)
        if raw is not None:
            self.desk.keep_result(name, run, raw, self.now)
        self.desk.done(name, run, code, self.now)
        return self.last(name)["state"]


class Runs(Case):
    def test_what_is_refused_changes_nothing(self):
        before = json.dumps(self.desk.own("sweeper"))
        for wrong in ({"log": "beside/me.log"}, {"schedule": {"on": True, "action": "run", "time": "04:00", "days": []}}, {"values": {"NOBODY": "1"}}):
            with self.assertRaises((Refused, ValueError)):
                self.desk.configure("sweeper", self.now, **{"schedule": {"on": True, "action": "run", "time": "04:00", "days": [1]}, "log": os.path.abspath("other.log"), **wrong})
            self.assertEqual(json.dumps(self.desk.own("sweeper")), before)

    def test_from_the_question_to_the_end(self):
        with self.assertRaises(Refused) as caught:
            self.desk.ask("sweeper", "run", "you", self.now)
        self.assertEqual(caught.exception.code, "not_connected")
        self.assertEqual(self.hello(fresh=True), {})
        self.desk.configure("sweeper", self.now, values={"ROOMS": "4"})
        self.desk.ask("sweeper", "run", "you", self.now)
        with self.assertRaises(Refused) as caught:
            self.desk.ask("sweeper", "run", "you", self.now)
        self.assertEqual(caught.exception.code, "already")
        self.later(1)
        told = self.hello()
        self.assertEqual((told["action"], told["set.ROOMS"]), ("run", "4"))
        self.assertEqual(self.desk.output("sweeper", told["id"], 0, b"one\n", self.now), "at=4\n")
        self.assertEqual(self.desk.output("sweeper", told["id"], 0, b"one\n", self.now), "at=4\n", "sent twice, kept once")
        self.assertEqual(self.desk.output("sweeper", told["id"], 9, b"late", self.now), "at=4\n", "what is missing in between is asked for again")
        self.desk.output("sweeper", told["id"], 4, b"all done\n", self.now)
        self.desk.done("sweeper", told["id"], "0", self.now)
        self.assertEqual((self.last()["state"], self.last()["exit"]), ("finished", 0))
        with open(self.desk.folder("sweeper", "output.log"), "rb") as f:
            self.assertEqual(f.read(), b"one\nall done\n")

    def test_code_0_without_the_last_line_is_not_finished(self):
        self.assertEqual(self.through(text=b"half\n"), "unfinished")
        self.assertEqual(self.through(text=b"all done\n", code="2"), "failed")
        self.assertEqual(self.through(code="refused"), "refused")

    def test_stopping(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.desk.stop("sweeper", self.now)
        self.assertEqual(self.last()["state"], "stopped")
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        run = self.hello()["id"]
        self.desk.output("sweeper", run, 0, b"x\n", self.now)
        self.desk.stop("sweeper", self.now)
        self.assertIn(f"stop={run}\n", self.desk.output("sweeper", run, 2, b"", self.now))
        self.desk.done("sweeper", run, "stopped", self.now)
        self.assertEqual((self.last()["state"], len(self.desk.state["runs"]["sweeper"])), ("stopped", 2))
        with self.assertRaises(Refused):
            self.desk.stop("sweeper", self.now)

    def deeds(self, state=""):
        return [e for e in self.desk.records.page("deeds", state=state)["rows"] if e["what"] == "run"]

    def test_the_book_says_why_a_run_did_not_do_well(self):
        for text, code, told in ((b"half\n", "0", ("failed", "run_unfinished", "")), (b"all done\n", "2", ("failed", "run_exit", "2")), (b"all done\n", "refused", ("refused", "run_refused", "")), (b"all done\n", "0", ("done", "", ""))):
            self.through(text=text, code=code)
            entry = self.deeds()[0]
            self.assertEqual((entry["state"], entry["code"], entry["detail"]), told)
        self.assertEqual(Desk._reason({"why": "[Errno 28] No space left", "state": "failed", "exit": None}), ("tool", "[Errno 28] No space left"))

    def test_a_run_that_was_given_up_and_comes_back_is_one_deed(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        run = self.hello()["id"]
        self.desk.output("sweeper", run, 0, b"one\n", self.now)
        self.later(400, 50)
        self.assertEqual([(e["state"], e["code"]) for e in self.deeds()], [("broken", "run_lost")])
        self.desk.output("sweeper", run, 4, b"all done\n", self.now)
        self.assertEqual([e["state"] for e in self.deeds()], ["runs"])
        self.desk.done("sweeper", run, "0", self.now)
        self.assertEqual([(e["state"], e["code"]) for e in self.deeds()], [("done", "")])

    def test_a_tool_that_is_removed_before_its_turn(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.desk.remove("sweeper")
        self.assertEqual([(e["state"], e["code"]) for e in self.deeds()], [("stopped", "tool_gone")])

    def test_a_tool_that_goes_silent_and_comes_back(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        run = self.hello()["id"]
        self.desk.output("sweeper", run, 0, b"one\n", self.now)
        self.later(400, 50)
        self.assertEqual(self.last()["state"], "lost")
        self.assertEqual(self.desk.output("sweeper", run, 4, b"", self.now), "at=4\n", "it goes on where it was")
        self.assertIn("sweeper", self.desk.state["running"])
        self.desk.output("sweeper", run, 4, b"all done\n", self.now)
        self.later(400, 50)
        self.desk.done("sweeper", run, "0", self.now)
        self.assertEqual([r["state"] for r in self.desk.state["runs"]["sweeper"]], ["finished"])
        self.assertNotIn("received", self.last())
        with open(self.desk.folder("sweeper", "output.log"), "rb") as f:
            self.assertEqual(f.read(), b"one\nall done\n")

    def begun(self, text=b"one\n", name="sweeper", action="run"):
        self.hello(name)
        self.desk.ask(name, action, "you", self.now)
        self.later(1)
        run = self.hello(name)["id"]
        self.desk.output(name, run, 0, text, self.now)
        return run

    def test_a_lost_run_goes_on_in_the_middle_of_a_line(self):
        for restart in (False, True):
            run = self.begun(b"looking ... all ")
            self.later(400, 50)
            self.assertEqual(self.last()["state"], "lost")
            if restart:
                self.desk = self.open()
            self.desk.output("sweeper", run, 16, b"done\n", self.now)
            self.desk.done("sweeper", run, "0", self.now)
            self.assertEqual(self.last()["state"], "finished")

    def test_a_run_that_comes_back_keeps_its_place(self):
        self.desk.tools["sweeper"]["alone"] = False
        run = self.begun()
        self.later(400, 50)
        self.desk.ask("sweeper", "run", "plan", self.now)
        self.desk.output("sweeper", run, 4, b"", self.now)
        self.later(3, 1)
        self.assertEqual((self.desk.state["running"]["sweeper"]["id"], len(self.desk.state["queue"])), (run, 1), "the next one waits for it")
        self.desk.stop("sweeper", self.now)
        self.assertEqual((self.desk.state["running"]["sweeper"]["id"], self.desk.state["queue"]), (run, []), "the one that waits is taken away first")
        self.desk.output("sweeper", run, 4, b"all done\n", self.now)
        self.desk.done("sweeper", run, "0", self.now)
        self.assertEqual([r["state"] for r in self.desk.state["runs"]["sweeper"]], ["finished", "stopped"])

    def test_a_container_that_ends_before_it_heard_of_the_stop(self):
        run = self.begun()
        self.desk.stop("sweeper", self.now)
        self.desk.done("sweeper", run, "interrupted", self.now)
        self.assertEqual(self.last()["state"], "stopped")

    def test_what_the_page_shows_is_what_a_run_is_given(self):
        self.desk.add("mopper", {**TOOL, "settings": [{"key": "DRY_RUN", "type": "switch", "default": "true"}, {"key": "WATER", "default": "warm"}, {"key": "SOAP"}]})
        given = lambda: self.desk._values("mopper")
        self.assertEqual(given(), {"DRY_RUN": "true", "WATER": "warm"})
        self.desk.configure("mopper", self.now, values={"DRY_RUN": False, "WATER": "", "SOAP": "x"})
        self.assertEqual(given(), {"DRY_RUN": "false", "SOAP": "x"})

    def test_a_tool_that_was_started_again_has_lost_its_run(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        self.desk.output("sweeper", self.hello()["id"], 0, b"one\n", self.now)
        self.assertEqual(self.hello(fresh=True), {})
        self.assertEqual(self.last()["state"], "interrupted")

    def test_the_desk_is_started_again_in_the_middle(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        run = self.hello()["id"]
        self.desk.output("sweeper", run, 0, b"one\n", self.now)
        self.desk.close(self.now)
        self.desk = self.open()
        received = int(self.desk.output("sweeper", run, 4, b"all done\n", self.now)[3:])
        self.desk.output("sweeper", run, received, b"one\nall done\n"[received:], self.now)
        self.desk.done("sweeper", run, "0", self.now)
        self.assertEqual(self.last()["state"], "finished")

    def test_one_at_a_time(self):
        self.desk.add("duster", OTHER)
        self.hello()
        self.hello("duster")
        self.desk.ask("sweeper", "run", "you", self.now)
        self.desk.ask("duster", "run", "you", self.now)
        self.later(1)
        run = self.hello()["id"]
        self.assertEqual((self.hello("duster"), self.desk.busy()), ({}, "sweeper"))
        self.desk.done("sweeper", run, "0", self.now)
        self.later(1)
        self.assertEqual(self.hello("duster")["action"], "run")

    def test_a_full_disk_ends_a_run_and_not_the_desk(self):
        self.hello()
        write, store.write = store.write, lambda path, *a, **b: (_ for _ in ()).throw(OSError(28, "No space left on device")) if path.endswith("output.log") else write(path, *a, **b)
        self.addCleanup(setattr, store, "write", write)
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        self.assertEqual((self.last()["state"], "No space" in self.last()["why"], self.desk.state["running"]), ("failed", True, {}))
        store.write = lambda path, *a, **b: (_ for _ in ()).throw(OSError(28, "No space left on device")) if path.endswith("seen.json") else write(path, *a, **b)
        self.assertEqual(self.through(raw=result(100, (1, "high"))), "failed")
        self.assertIn("No space", self.last()["why"])
        store.write = write
        self.assertEqual(self.through(raw=result(100, (1, "high"))), "finished")

    def test_a_file_that_cannot_be_opened_just_now_stays_where_it_is(self):
        self.through(raw=result(100, (1, "high")))
        self.desk.set_aside("sweeper", "films", "1", None, self.now)
        token = self.desk.token("sweeper")
        read, store.read = store.read, lambda *a, **b: (_ for _ in ()).throw(OSError(24, "Too many open files"))
        self.addCleanup(setattr, store, "read", read)
        for ask in (lambda: self.desk.findings("sweeper", self.now), lambda: self.desk.token("sweeper"), lambda: self.desk.fresh("sweeper")):
            with self.assertRaises(OSError):
                ask()
        store.read = read
        self.assertEqual((self.desk.findings("sweeper", self.now), self.desk.token("sweeper")), ([], token))

    def test_one_file_that_cannot_be_opened_does_not_take_the_page_along(self):
        self.desk.add("duster", OTHER)
        for name in ("sweeper", "duster"):
            self.through(name, raw=result(100, (1, "high")))
        read = store.read
        self.addCleanup(setattr, store, "read", read)
        for file in ("aside.json", "seen.json", "held.json", "result.json"):
            self.desk.results.clear()
            store.read = lambda path, *a, **b: (_ for _ in ()).throw(PermissionError(13, "Permission denied", path)) if path.endswith(os.path.join("sweeper", file)) else read(path, *a, **b)
            home = views.home(self.desk, "en", self.now)
            self.assertEqual([(n["code"], n["file"], n["detail"]) for n in home["notes"]], [("unread", f"sweeper/{file}", "Permission denied")])
            self.assertEqual({c["id"]: c["state"] for c in home["tools"]}, {"sweeper": "unread", "duster": "finished"}, file)
            self.assertIn("duster", [r["tool"] for r in views.findings(self.desk, "en", self.now)["rows"]])
            views.findings(self.desk, "en", self.now, aside=True)
            views.tool(self.desk, "sweeper", "en", self.now, "")
        store.read = read
        self.desk.results.clear()
        self.assertEqual(views.home(self.desk, "en", self.now)["notes"], [])

    def test_long_output_is_cut_and_still_judged(self):
        self.hello()
        self.desk.ask("sweeper", "run", "you", self.now)
        self.later(1)
        run, at = self.hello()["id"], 0
        for part in [b"all done\n"] + [b"x" * 899_999 + b"\n"] * 6:
            at = int(self.desk.output("sweeper", run, at, part, self.now)[3:])
        self.assertLess(os.path.getsize(self.desk.folder("sweeper", "output.log")), 4_000_100)
        self.desk.done("sweeper", run, "0", self.now)
        self.assertEqual(self.last()["state"], "finished")


class Schedules(Case):
    def plan(self, at, days=None, name="sweeper"):
        self.desk.configure(name, self.now, schedule={"on": True, "action": "run", "time": at, **({"days": days} if days else {})})

    def count(self):
        return [r["state"] for r in self.desk.state["runs"].get("sweeper", [])], len(self.desk.state["queue"]) + len(self.desk.state["running"])

    def test_once_a_day_and_not_for_a_time_that_has_passed(self):
        self.plan("11:00")
        self.hello()
        self.later(3600, 60)
        self.assertEqual(self.count(), ([], 0), "11:00 was over when the schedule was made")
        self.later(21 * 3600, 600)
        self.hello()
        self.later(3600 + 5, 5)   # 10:00 to 11:00 the next day
        self.assertEqual(self.desk.state["planned"], {"sweeper": "2026-01-06"})
        self.assertEqual(self.count()[1], 1)

    def test_only_on_its_days(self):
        self.plan("13:00", [2])
        self.later(86400 + 7200, 600)
        self.assertEqual(self.desk.state["planned"], {})
        self.later(86400, 600)
        self.assertEqual(self.desk.state["planned"], {"sweeper": "2026-01-07"})

    def test_a_short_absence_is_made_up_and_a_long_one_is_told(self):
        self.plan("13:00")
        self.now += 2 * 3600
        self.desk = self.open()
        self.hello()
        self.desk.tick(self.now)
        self.assertEqual(self.count(), ([], 1))
        self.desk.done("sweeper", self.hello()["id"], "0", self.now)
        self.now += 26 * 3600
        self.desk = self.open()
        self.desk.tick(self.now)
        self.assertEqual(self.count(), (["missed", "unfinished"], 0))

    def test_a_tool_that_is_not_there_is_waited_for_and_then_told(self):
        self.plan("13:00")
        self.later(3600 + 300, 60)
        self.assertEqual(self.count(), ([], 1))
        self.later(600, 60)
        self.assertEqual((self.count(), self.last()["why"]), ((["skipped"], 0), "not_connected"))
        self.assertEqual(self.desk.troubles(), ["sweeper"])

    def test_what_is_off_does_not_start(self):
        self.plan("13:00")
        self.desk.configure("sweeper", self.now, on=False)
        self.later(7200, 600)
        self.assertEqual(self.count(), ([], 0))

    def test_what_passed_while_it_was_off_is_not_made_up(self):
        self.plan("11:00")
        self.desk.configure("sweeper", self.now, on=False)
        self.later(5 * 86400, 3600)
        self.desk.configure("sweeper", self.now, on=True)
        self.hello()
        self.later(4 * 3600, 600)
        self.assertEqual((self.count(), self.desk.troubles()), (([], 0), []))

    def test_a_planned_run_that_did_nothing_is_told(self):
        self.plan("13:00")
        for wait, end in ((3590, "refused"), (86395, "interrupted")):
            self.now += wait
            self.hello()
            self.later(15, 5)
            self.desk.done("sweeper", self.hello()["id"], end, self.now)
            self.assertEqual((self.last()["state"], self.desk.troubles()), (end, ["sweeper"]))
        self.through(code="interrupted")
        self.assertEqual(self.desk.troubles(), [], "who started it by hand has seen it")

    def test_how_the_last_night_went(self):
        self.assertEqual(rooms.night(self.desk, "en", self.now), [])
        self.plan("13:00")
        self.assertEqual([(j["time"], j["usual"], j["last"]) for j in rooms.night(self.desk, "en", self.now)], [("13:00", None, None)])
        for seconds, code in ((60, "0"), (100, "0"), (80, "0"), (10, "3")):
            self.now += seconds_until(self.now, 13) - 10
            self.hello()
            self.later(15, 5)
            run = self.hello()["id"]
            self.desk.output("sweeper", run, 0, b"all done\n" if code == "0" else b"no\n", self.now)
            self.assertEqual(rooms.night(self.desk, "en", self.now)[0]["last"]["state"], "running")
            self.now += seconds
            self.desk.done("sweeper", run, code, self.now)
        night = rooms.night(self.desk, "en", self.now)[0]
        self.assertEqual((night["usual"], night["last"]["state"], night["last"]["good"], night["last"]["start"], night["last"]["code"], night["last"]["detail"]), (80, "failed", False, "13:00", "run_exit", "3"))
        self.assertIn(night["last"]["seconds"], range(10, 16))
        self.assertEqual(self.desk.records.books["deeds"][night["last"]["deed"]]["run"], self.last()["id"])
        self.assertIsNone(rooms.night(self.desk, "en", self.now + 86401)[0]["last"])

    def test_what_deletes_cannot_be_planned(self):
        with self.assertRaises(addons.Wrong):
            self.desk.configure("sweeper", self.now, schedule={"on": True, "action": "wipe", "time": "03:00"})


class Findings(Case):
    def test_the_first_time_nothing_is_new(self):
        self.through(raw=result(100, (1, "high"), (2, "medium"), (3, "info")))
        self.assertEqual((len(self.desk.findings("sweeper", self.now)), self.desk.fresh("sweeper")), (3, set()))
        self.through(raw=result(100, (1, "high"), (4, "high"), (5, "info")))
        self.assertEqual(self.desk.fresh("sweeper"), {"films|4|short"})
        self.through(raw=result(100, (1, "high"), (4, "high")))
        self.assertEqual(self.desk.fresh("sweeper"), {"films|4|short"}, "new until somebody has seen it")
        self.desk.all_seen()
        self.through(raw=result(100, (1, "high"), (2, "medium"), (4, "high")))
        self.assertEqual(self.desk.fresh("sweeper"), set(), "one that comes back is not new")

    def test_a_library_that_fell_waits_for_a_person(self):
        self.through(raw=result(100, (1, "high"), (2, "high")))
        self.assertEqual(self.through(raw=result(50, (1, "high"))), "look")
        self.assertEqual(len(self.desk.findings("sweeper", self.now)), 2)
        self.assertEqual(self.desk.held("sweeper")["fell"][0]["was"], 100)
        self.desk.accept("sweeper", False)
        self.assertEqual((len(self.desk.findings("sweeper", self.now)), self.desk.held("sweeper")), (2, None))
        self.through(raw=result(50, (1, "high")))
        self.desk.accept("sweeper", True)
        self.assertEqual(len(self.desk.findings("sweeper", self.now)), 1)
        with self.assertRaises(Refused):
            self.desk.accept("sweeper", True)

    def test_a_result_of_a_bad_run_is_not_taken(self):
        self.assertEqual(self.through(code="1", raw=result(100, (1, "high"))), "failed")
        self.assertEqual(self.desk.findings("sweeper", self.now), [])
        self.assertEqual(self.through(raw=b"{"), "failed")
        self.assertIn("result.json", self.last()["why"])

    def test_left_out_for_good_for_a_while_and_put_back(self):
        self.through(raw=result(100, (1, "high"), (2, "high")))
        self.desk.set_aside("sweeper", "films", "1", None, self.now)
        self.desk.set_aside("sweeper", "films", "2", 30, self.now)
        self.assertEqual(self.desk.findings("sweeper", self.now), [])
        self.assertEqual(self.desk.put_aside("sweeper", self.now), {"films": {"1": ["short"], "2": ["short"]}})
        self.assertEqual([r["id"] for r in self.desk.findings("sweeper", self.now + 31 * 86400)], ["2"])
        self.desk.put_back("sweeper", "films", "1", self.now)
        self.assertEqual([r["id"] for r in self.desk.findings("sweeper", self.now)], ["1"])

    def test_a_second_decision_does_not_undo_the_first(self):
        def night(*codes):
            """The check leaves out what was found right, so its next result has only what is new."""
            return json.dumps({"result": 1, "rows": [{"group": "gaps", "id": "3:1", "level": "medium", "title": "x", "notes": [{"code": c} for c in codes]}] if codes else [], "facts": []}).encode()
        self.through(raw=night("4"))
        self.assertEqual(self.desk.set_aside("sweeper", "gaps", "3:1", None, self.now), {})
        self.through(raw=night("9"))
        self.assertEqual(len(self.desk.findings("sweeper", self.now)), 1)
        self.assertEqual(self.desk.set_aside("sweeper", "gaps", "3:1", 30, self.now), {"4": None})
        self.assertEqual(self.desk.put_aside("sweeper", self.now), {"gaps": {"3:1": ["4", "9"]}})
        self.assertEqual(self.desk.put_aside("sweeper", self.now + 31 * 86400), {"gaps": {"3:1": ["4"]}}, "each has its own time")
        self.desk.put_back("sweeper", "gaps", "3:1", self.now, {"4": None})
        self.assertEqual(self.desk.put_aside("sweeper", self.now), {"gaps": {"3:1": ["4"]}}, "undone is only the last one")
        self.through(raw=night("4", "9"))
        self.desk.set_aside("sweeper", "gaps", "3:1", 30, self.now)
        self.assertEqual(self.desk.put_aside("sweeper", self.now + 31 * 86400), {"gaps": {"3:1": ["4"]}}, "for good stays for good")
        self.desk.put_back("sweeper", "gaps", "3:1", self.now)
        self.desk.set_aside("sweeper", "gaps", "3:1", 30, self.now)
        before = self.desk.set_aside("sweeper", "gaps", "3:1", None, self.now)
        self.desk.put_back("sweeper", "gaps", "3:1", self.now, before)
        self.assertEqual(self.desk.put_aside("sweeper", self.now + 31 * 86400), {}, "and what was for a while is so again")

    def test_a_long_list_of_episodes_is_kept_whole(self):
        code = " ".join(map(str, range(100, 160)))
        self.through(raw=json.dumps({"result": 1, "rows": [{"group": "gaps", "id": "3:1", "level": "medium", "notes": [{"code": code}]}], "facts": []}).encode())
        self.desk.set_aside("sweeper", "gaps", "3:1", None, self.now)
        self.assertEqual(self.desk.put_aside("sweeper", self.now), {"gaps": {"3:1": [code]}})

    def test_a_row_without_notes_can_be_left_out(self):
        self.through(raw=json.dumps({"result": 1, "rows": [{"group": "x", "id": "1", "level": "medium", "title": "x"}], "facts": []}).encode())
        self.desk.set_aside("sweeper", "x", "1", None, self.now)
        self.assertEqual(self.desk.findings("sweeper", self.now), [])

    def test_what_was_settled_is_not_told_again(self):
        self.through(raw=result(100))
        self.through(raw=result(100, (1, "high")))
        self.assertEqual(self.desk.new("sweeper", self.now), 1)
        self.desk.set_aside("sweeper", "films", "1", None, self.now)
        self.through(raw=result(100, (1, "high")))
        self.assertEqual(self.desk.new("sweeper", self.now), 0)
        for yes in (True, False):
            self.assertEqual(self.through(raw=result(20 if yes else 5, (2, "high"))), "look")
            self.assertEqual(self.desk.troubles(), ["sweeper"])
            self.desk.accept("sweeper", yes)
            self.assertEqual((self.last()["state"], self.desk.troubles()), ("finished", []))
        with self.assertRaises(Refused):
            self.desk.set_aside("sweeper", "films", "9", None, self.now)


class Program(Case):
    """A program that comes with the desk, here a few lines of Python in the place of the library check."""

    def setUp(self):
        code = ("import json, os, sys, time; work = sys.argv[1]; print('asked', os.environ.get('RADARR_URL'), 'PLEX_TOKEN' in os.environ, open(work + '/ignore.json').read()); "
                "json.dump({'result': 1, 'rows': [], 'facts': []}, open(work + '/result.json', 'w')); open(work + '/a.yml', 'w').write('x: 1'); print('all done'); time.sleep(float(sys.argv[2]))")
        table = {"name": "Inside", "about": "Inside.", "run": {"in": "program"}, "uses": ["radarr"], "ignore": True, "files": ["a.yml"], "alone": False, "limit_minutes": 1,
                 "actions": [{"id": "check", "command": ["{python}", "-c", code, "{work}", "0"], "effect": "none"}, {"id": "slow", "command": ["{python}", "-c", code, "{work}", "60"], "effect": "none"}],
                 "result": {"finished": "all done"}}
        self.shipped = {"inside": addons.check({**table, "actions": [{**a, "command": [c if c in ("{python}", "{work}") else c.replace("{", "{{").replace("}", "}}") for c in a["command"]]} for a in table["actions"]]}, shipped=True)}
        super().setUp()

    def wait(self, action="check", until=lambda d: not d.state["running"] and not d.state["queue"]):
        self.desk.ask("inside", action, "you", self.now)
        for _ in range(200):
            self.desk.tick(self.now)
            if until(self.desk):
                return
            time.sleep(0.05)
        self.fail("it did not come to that")

    def test_a_result_that_cannot_be_taken_is_no_good_end(self):
        self.desk.set_server("radarr", "http://192.168.1.10:7878/", "0123456789")
        whole, asked = store.read, []

        def read(path, limit=20_000_000, **more):
            if os.path.basename(path) != "result.json":
                return whole(path, limit, **more)
            asked.append(limit)
            raise OSError("result.json: larger than that")
        with mock.patch.object(store, "read", read):
            self.wait()
        self.assertEqual((self.last("inside")["state"], asked), ("failed", [100_000_000]))
        self.assertIn("larger than that", self.last("inside")["why"])

    def test_it_runs_with_what_it_needs_and_no_more(self):
        with self.assertRaises(Refused) as caught:
            self.desk.ask("inside", "check", "you", self.now)
        self.assertEqual(caught.exception.code, "setup")
        self.desk.set_server("radarr", "http://192.168.1.10:7878/", "0123456789")
        os.environ["PLEX_TOKEN"] = "x"
        self.addCleanup(os.environ.pop, "PLEX_TOKEN", None)
        self.wait()
        self.assertEqual(self.last("inside")["state"], "finished")
        with open(self.desk.folder("inside", "output.log"), encoding="utf-8") as f:
            self.assertTrue(f.read().startswith('asked http://192.168.1.10:7878 False {'))
        self.assertEqual(self.desk.published(self.desk.settings["out"], "inside", "a.yml"), b"x: 1")
        for secret, name, file in (("wrong", "inside", "a.yml"), (self.desk.settings["out"], "inside", "result.json"), (self.desk.settings["out"], "sweeper", "a.yml")):
            self.assertIsNone(self.desk.published(secret, name, file))

    def test_it_is_stopped_by_hand_by_its_limit_and_with_the_desk(self):
        self.desk.set_server("radarr", "http://192.168.1.10:7878", "0123456789")
        self.wait("slow", lambda d: "inside" in d.state["running"])
        self.desk.stop("inside", self.now)
        for _ in range(100):
            self.desk.tick(self.now)
            time.sleep(0.05)
            if not self.desk.state["running"]:
                break
        self.assertEqual(self.last("inside")["state"], "stopped")
        self.wait("slow", lambda d: "inside" in d.state["running"])
        self.now += 61
        for _ in range(100):
            self.desk.tick(self.now)
            time.sleep(0.05)
            if not self.desk.state["running"]:
                break
        self.assertEqual((self.last("inside")["state"], self.last("inside")["why"]), ("failed", "too_long"))
        self.wait("slow", lambda d: "inside" in d.state["running"])
        self.desk.close(self.now)
        self.assertEqual(self.last("inside")["state"], "interrupted")


class Kept(Case):
    def test_a_new_address_needs_the_key_again(self):
        self.desk.set_server("radarr", "http://192.168.1.10:7878", "0123456789")
        self.desk.set_server("radarr", "http://192.168.1.10:7878/", "", "http://192.168.1.10:9999")
        with self.assertRaises(Refused) as caught:
            self.desk.set_server("radarr", "http://192.0.2.1:7878", "")
        self.assertEqual((caught.exception.code, self.desk.settings["servers"]["radarr"]["url"]), ("key_needed", "http://192.168.1.10:7878"))
        with self.assertRaises(Refused):
            self.desk.set_server("radarr", "http://192.168.1.10:7878", "not a key\n")
        self.desk.set_server("radarr", "", "")
        self.assertEqual(self.desk.key("radarr"), "")

    def test_a_damaged_file_is_put_aside_and_told(self):
        for name in ("settings.json", "state.json"):
            with open(os.path.join(self.data, name), "w") as f:
                f.write('{"format": 1, "tools": [')
        self.desk = self.open()
        self.assertEqual([n["code"] for n in self.desk.notes], ["damaged"] * 2)
        self.assertEqual(sum(".damaged-" in n for n in os.listdir(self.data)), 2)
        self.assertEqual(self.open().notes, [])

    def test_a_description_that_went_bad_leaves_the_others(self):
        self.desk.settings["tools"]["bad"] = {"name": "x"}
        self.desk.save_settings()
        self.desk = self.open()
        self.assertEqual(([n["code"] for n in self.desk.notes], sorted(self.desk.tools)), (["tool"], ["sweeper"]))

    def test_removing_a_tool_takes_everything_of_it(self):
        self.through(raw=result(100, (1, "high")))
        token = self.desk.token("sweeper")
        self.desk.remove("sweeper")
        self.assertFalse(os.path.exists(self.desk.folder("sweeper")))
        self.desk.add("sweeper", TOOL)
        self.assertNotEqual(self.desk.token("sweeper"), token)
        self.assertEqual(self.desk.findings("sweeper", self.now), [])

    def test_an_ignore_list_is_added_and_checked(self):
        self.desk.tools["sweeper"]["ignore"] = True
        self.assertEqual(self.desk.import_aside("sweeper", {"unknown_codes": "skip", "films": {"1": ["short"], "2": ["short", "long"]}, "gaps": {"3:1": ["4 5"]}}, self.now), 3)
        self.assertEqual(self.desk.import_aside("sweeper", {"films": {"1": ["short"]}}, self.now), 0)
        self.assertEqual(self.desk.import_aside("sweeper", {"films": {"1": ["long"]}}, self.now), 1)
        self.assertEqual(self.desk.put_aside("sweeper", self.now)["films"]["1"], ["short", "long"])
        for table in ([], {"films": []}, {"films": {"a": ["short"]}}, {"films": {"1": "short"}}, {"../x": {}}, {"films": {"1": ["<b>"]}}, {"movies": {"1": ["short"]}}, {"gaps": {"3:1": ["short"]}}, {"films": {}, "file": {}}):
            with self.assertRaises(Refused):
                self.desk.import_aside("sweeper", table, self.now)


class Watching(Case):
    def test_a_log_tells_when_it_ran_and_how(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        log = os.path.join(place.name, "tool.log")
        self.desk.add("logger", LOGGED)
        for path in ("log", os.path.join(self.data, "state.json")):
            with self.assertRaises(Refused):
                self.desk.configure("logger", self.now, log=path)
        self.desk.configure("logger", self.now, log=log)
        self.later(30)
        self.assertEqual(self.desk.watched["logger"]["state"], "unreadable")

        def write(text, at):
            with open(log, "w") as f:
                f.write(text)
            os.utime(log, (at, at))
        write("one\n", self.now)
        self.later(30)
        self.assertEqual((self.desk.watched["logger"]["state"], self.desk.busy()), ("running", "logger"))
        write("one\nall done\n", self.now)
        self.later(30)
        self.assertEqual((self.desk.watched["logger"]["state"], self.desk.busy(), self.desk.state["runs"].get("logger")), ("idle", "", None), "its last lines may still come")
        self.later(60, 30)
        self.assertEqual((self.last("logger")["state"], self.last("logger")["by"]), ("finished", "itself"))
        self.later(300, 30)
        self.assertEqual(len(self.desk.state["runs"]["logger"]), 1)
        self.now += 86400
        write("two\n", self.now)
        self.later(3600, 60)
        self.assertEqual([r["state"] for r in self.desk.state["runs"]["logger"]], ["unfinished", "finished"])

    def log(self, name, tool, place=None):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.path = os.path.join(place.name, "tool.log")
        if name not in self.desk.tools:
            self.desk.add(name, tool)
        self.write("")
        self.desk.configure(name, self.now, log=self.path)

    def write(self, text, mode="a", back=0):
        with open(self.path, mode, newline="\n") as f:
            f.write(text)
        os.utime(self.path, (self.now - back, self.now - back))

    def test_a_log_that_goes_on_in_one_file(self):
        self.log("logger", LOGGED)
        self.write("one\nall done\n")
        self.later(300, 20)
        self.now += 86400
        self.desk = self.open()   # what was told is remembered over a restart
        for n in range(12):
            self.write("working\n")
            self.later(300, 20)
            self.assertEqual((self.desk.watched["logger"]["state"], self.desk.busy()), ("running", "logger") if n else ("idle", ""), "a single word is no run yet")
        self.later(3600, 60)
        self.assertEqual([r["state"] for r in self.desk.state["runs"]["logger"]], ["unfinished", "finished"])
        self.assertAlmostEqual(self.last("logger")["ended"] - self.last("logger")["started"], 55 * 60, delta=60)
        self.write("all done\n", "w")   # a new file, shorter than the old one
        self.later(300, 20)
        self.assertEqual(self.last("logger")["state"], "finished")

    def states(self):
        return [r["state"] for r in self.desk.state["runs"].get("logger", ())]

    def test_what_a_tool_says_after_its_end(self):
        self.log("logger", LOGGED)
        self.write("one\nall done\n")
        self.later(300, 20)
        self.write("next run in 12 hours\n")
        for _ in range(10):
            self.later(600, 20)
            self.assertEqual((self.desk.busy(), self.states(), self.desk.troubles()), ("", ["finished"], []))

    def test_an_end_counts_from_when_it_was_seen(self):
        self.log("logger", LOGGED)
        self.write("one\nall done\n")
        for _ in range(10):
            self.later(20, 20)
            self.write("still here\n")
        self.assertEqual((self.states(), self.last("logger")["ended"] <= START + 60), (["finished"], True))

    def test_a_first_line_tells_runs_from_what_is_said_between_them(self):
        self.log("logger", {**LOGGED, "result": {"started": "here we go", "finished": "all done", "failed": "gave up"}})
        for _ in range(20):
            self.write("waiting\n")
            self.later(300, 20)
            self.assertEqual((self.desk.busy(), self.states()), ("", []))
        self.write("here we go\n")
        self.later(40, 20)
        self.assertEqual(self.desk.busy(), "logger")
        self.write("all done\nwaiting\n")
        self.later(120, 20)
        self.write("here we go\n")
        self.later(4000, 20)
        self.assertEqual(self.states(), ["unfinished", "finished"])

    TOLD = {**LOGGED, "result": {"started": "here we go", "finished": "all done", "failed": "gave up"}}

    def lengths(self):
        return [round((r["ended"] - r["started"]) / 60) for r in self.desk.state["runs"]["logger"]]

    def test_a_run_that_fails_at_once(self):
        self.log("logger", LOGGED)
        for night in range(4):
            self.now = START + night * 86400
            self.write("here we go\n" + ("Traceback: Plex is not there\n" if night else "all done\n"))
            for _ in range(4):
                self.later(1000, 20)
                self.assertEqual(self.desk.busy(), "", "it is over, and holds nobody up")
        self.assertEqual((self.states(), self.desk.troubles()), (["unfinished"] * 3 + ["finished"], ["logger"]))

    def test_short_runs_of_a_tool_without_any_words(self):
        self.log("logger", {**LOGGED, "result": {}})
        for night in range(3):
            self.now = START + night * 86400
            self.write("looked at everything\n")
            self.later(3600, 20)
        self.assertEqual(self.states(), ["finished"] * 3)

    def test_two_runs_right_behind_each_other(self):
        self.log("logger", self.TOLD)
        self.later(20)
        for night in range(3):
            self.now = START + night * 86400
            for last in ("gave up\nall done\n", "all done\n"):
                self.write("here we go\n")
                self.later(600, 20)
                self.write(last)
            self.later(200, 20)
        self.assertEqual((self.states(), self.lengths()), (["finished", "failed"] * 3, [10] * 6))
        self.assertEqual(len({r["id"] for r in self.desk.state["runs"]["logger"]}), 6)

    def test_a_tool_that_begins_again_and_again(self):
        for gap in (5, 30, 50, 90):
            self.log("logger", self.TOLD)
            self.later(20)
            for n in range(12):
                self.write("here we go\n")
                self.later(600, 10)
                self.write(("gave up\n" if n % 3 == 0 else "") + ("" if n == 7 else "all done\n"))
                self.later(gap, 5)
            self.later(4000, 20)
            self.assertEqual(self.states(), ["failed" if n % 3 == 0 else "unfinished" if n == 7 else "finished" for n in reversed(range(12))], gap)
            lengths = self.lengths()
            del lengths[4]   # of the one that broke off nothing is known but its first line
            self.assertLessEqual(max(abs(n - 10) for n in lengths), 1, gap)
            self.desk.remove("logger")

    def test_what_is_said_between_runs_with_a_first_line_changes_nothing(self):
        self.log("logger", self.TOLD)
        for _ in range(3):
            for _ in range(24):
                self.write("waiting\n")
                self.later(1200, 20)
            self.write("here we go\n")
            self.later(600, 20)
            self.assertAlmostEqual(self.desk.watched["logger"]["started"], self.now - 600, delta=30)
            self.write("all done\n")
            self.later(200, 20)
            self.write("gave up: no new version, next look in 12 hours\n")
            for _ in range(10):
                self.later(900, 20)
                self.write("still here\n")
                self.assertEqual((self.desk.busy(), self.desk.troubles()), ("", []))
        self.assertEqual((self.states(), self.lengths()), (["finished"] * 3, [10] * 3))

    def test_a_new_file_before_the_old_one_was_told(self):
        for told in (True, False):
            self.log("logger", LOGGED)
            self.later(20)
            for text in ("one\nall done\n", "one\ntwo\n"):
                self.write("one\n", "w")
                self.later(600, 20)
                self.write(text, "w")
                self.later(30, 10)
                if told:   # as a tool does that puts its last log aside
                    os.replace(self.path, self.path + ".1")
            self.write("one\nall done\n", "w")
            self.later(200, 20)
            self.assertEqual((self.states(), self.lengths()), (["finished", "finished"], [0, 10]))
            self.desk.remove("logger")

    def test_the_times_in_a_log_with_several_runs(self):
        def lines(*rows, zone=-4 * 3600):
            return "".join(time.strftime("%Y-%m-%d %H:%M:%S ", time.localtime(self.now + zone + at)) + text + "\n" for at, text in rows)
        self.log("logger", self.TOLD)
        self.later(20)
        self.now += 7200
        self.desk = self.open()   # it was away while the tool worked
        self.write(lines((-3000, "here we go"), (-2400, "gave up"), (-2390, "all done"), (-1200, "here we go"), (-600, "all done"), (-90, "waiting")), back=90)
        self.later(40, 20)
        self.assertEqual([(r["state"], round(r["started"] - START), round(r["ended"] - START)) for r in self.desk.state["runs"]["logger"]],
                         [("finished", 6020, 7130), ("failed", 4220, 4830)])

    def test_an_old_log_is_judged_by_its_last_run(self):
        for given in (LOGGED["result"], {**LOGGED["result"], "started": "begin"}):
            self.log("logger", {**LOGGED, "result": {**given, "failed": "gave up"}})
            self.write("begin\ngave up\nall done\n" + "begin\nall done\n" * 3, back=7200)
            self.later(40, 20)
            self.assertEqual(self.states(), ["finished"])
            self.desk.configure("logger", self.now, log=self.path)   # saved again as it was
            self.later(4000, 20)
            self.assertEqual(self.states(), ["finished"])
            self.desk.remove("logger")

    def test_a_long_log_is_known_by_its_start(self):
        self.log("logger", {**LOGGED, "result": {"started": "begin", "finished": "all done"}})
        first = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(self.now - 5000))
        last = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now))
        self.write(f"{first} begin\n" + f"{last} working on it\n" * 80_000)
        self.later(40, 20)
        self.assertEqual((self.desk.busy(), round(self.desk.watched["logger"]["started"])), ("logger", round(START - 5000)))
        self.write(f"{last} all done\n")
        self.later(120, 20)
        self.assertEqual((self.states(), round(self.last("logger")["started"])), (["finished"], round(START - 5000)))

    def test_a_tool_that_is_removed_while_its_log_is_read(self):
        self.log("logger", LOGGED)
        self.write("one\n")
        part, self.desk._part = self.desk._part, lambda *a: ("logger" in self.desk.tools and self.desk.remove("logger"), part(*a))[1]
        self.later(30)
        self.assertEqual((self.desk.watched, self.desk.busy()), ({}, ""))

    def test_without_a_last_line_the_silence_counts(self):
        self.log("logger", {**LOGGED, "result": {}})
        for _ in range(6):
            self.write("working\n")
            self.later(600, 20)
        self.assertEqual((self.desk.watched["logger"]["state"], self.desk.state["runs"].get("logger")), ("running", None))
        self.later(1800, 20)
        self.assertEqual([r["state"] for r in self.desk.state["runs"]["logger"]], ["finished"])

    def test_the_log_of_a_tool_that_reports_itself_adds_nothing(self):
        self.log("both", {**TOOL, "watch": {"file": "log"}})
        for text, code in (("one\n", "stopped"), ("one\nall done\n", "0")):
            self.desk.hello("both", ["run"], False, self.now)
            self.desk.ask("both", "run", "you", self.now)
            self.later(1)
            self.write(text)
            run = self.hello("both")["id"]
            self.desk.output("both", run, 0, text.encode(), self.now)
            self.later(40, 10)
            self.desk.done("both", run, code, self.now)
            for _ in range(5):
                self.hello("both")
                self.later(20, 10)
            self.assertEqual(self.desk.busy(), "")
        self.later(7200, 60)   # its container is gone, and the log is still there
        self.assertEqual([r["by"] for r in self.desk.state["runs"]["both"]], ["you", "you"])

    def test_a_log_from_another_time_zone(self):
        def stamp(at, zone):
            return time.strftime("[%Y-%m-%d %H:%M:%S,000] x\n", time.localtime(at + zone))
        for zone in (0, -4 * 3600, 5 * 3600 + 1800):
            marks = {"first": stamp(self.now - 1260, zone)[1:20], "last": stamp(self.now - 1, zone)[1:20]}
            self.assertAlmostEqual(self.desk._time(marks["first"], marks["last"], self.now), self.now - 1260, delta=2)
        self.assertIsNone(self.desk._time(stamp(self.now + 9999, 0)[1:20], stamp(self.now + 9999, 0)[1:20], self.now))
        self.assertIsNone(self.desk._time("", "", self.now))


class Message(Case):
    def test_one_in_the_morning_when_there_is_something(self):
        sent = []
        send, notify.send = notify.send, lambda url, text: sent.append(text)
        self.addCleanup(setattr, notify, "send", send)
        self.desk.settings["message"] = {"on": True, "url": "http://192.168.1.10:1/x", "time": "08:00"}
        self.later(86400, 600)
        self.assertEqual(sent, [])
        self.through(raw=result(100))
        self.through(raw=result(100, (1, "high")))
        self.through(text=b"half\n")
        self.later(86400, 600)
        time.sleep(0.2)
        self.assertEqual(sent, ["NAS MediaControl. New findings: 1.\nDid not end well: Sweeper."])
        read, times = store.read, []
        self.addCleanup(setattr, store, "read", read)

        def closed(path, *a, **b):
            if path.endswith("seen.json") and len(times) < 3:
                times.append(1)
                raise OSError(24, "Too many open files", path)
            return read(path, *a, **b)
        store.read = closed
        self.later(86400 - 14_700)
        self.now = START + 3 * 86400 - 4 * 3600   # eight in the morning
        for _ in range(5):
            self.later(1)
        time.sleep(0.2)
        self.assertEqual((len(times), len(sent)), (3, 2), "a file that could not be opened for three seconds")

    def test_suspicious_files_are_told_of_once(self):
        """How many there are and no name, and not each morning again as long as nothing is new."""
        sent, told = [], []
        self.desk.settings["message"] = {"on": True, "url": "http://192.168.1.10:1/x", "time": "08:00"}
        self.desk.threats = mock.Mock(numbers=lambda: {"threats": 0, "dangers": 0}, morning=lambda: (2, not told), said=told.append)

        def came(many):
            end = time.monotonic() + 10
            while len(sent) < many and time.monotonic() < end:
                time.sleep(.01)
            return sent[many - 1:]
        with mock.patch.object(notify, "send", lambda url, text: sent.append(text)):
            self.later(3 * 86400, 600)
            self.assertEqual(came(1), ["Suspicious files: 2."])
            self.assertEqual(len(told), 1)   # and the watch knows that it was told
            self.through(raw=result(100))
            self.through(raw=result(100, (1, "high")))
            self.later(86400, 600)
            self.assertEqual(came(2), ["NAS MediaControl. New findings: 1.\nSuspicious files: 2."])


if __name__ == "__main__":
    unittest.main()
