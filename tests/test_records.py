# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from library_desk import records
from library_desk.records import Records

NOW = 1_767_700_000


class Book(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.folder, self.now = place.name, NOW
        self.book = self.open()

    def open(self, **more):
        return Records(self.folder, lambda: self.now, **more)

    def lines(self, name):
        with open(os.path.join(self.folder, name), encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def deed(self, n, book=None):
        return (book or self.book).books["deeds"][n]

    def faults(self, book=None):
        return list((book or self.book).books["faults"].values())


class Deeds(Book):
    def test_what_was_asked_and_what_came_of_it(self):
        n = self.book.begin("bring", server="radarr", title="A Film", count=1)
        self.assertEqual((self.deed(n)["state"], self.deed(n)["end"]), ("runs", None))
        self.now += 5
        self.book.end(n, "failed", "server_said", "no room")
        self.book.end(n, "done")   # it has ended, and stays as it was
        told = {k: self.deed(n)[k] for k in ("state", "code", "detail", "at", "end", "server", "title")}
        self.assertEqual(told, {"state": "failed", "code": "server_said", "detail": "no room", "at": NOW, "end": NOW + 5, "server": "radarr", "title": "A Film"})
        self.assertEqual({k: self.deed(n, self.open())[k] for k in told}, told)   # and after a restart as well

    def test_a_deed_that_waits_for_several_works(self):
        for turn, (ends, state, code) in enumerate(((("done", "done"), "done", ""), (("done", "failed"), "part", "why"), (("failed", "failed"), "failed", "why"), (("odd", "done"), "odd", "why"))):
            n = self.book.begin("bring")
            self.book.follow(n, [f"a{turn}", f"b{turn}"])
            for work, how in zip("ab", ends):
                self.assertEqual(self.deed(n)["state"], "runs")
                self.book.worked(f"{work}{turn}", f"Film {work}", how, "" if how == "done" else "why")
            self.assertEqual((self.deed(n)["state"], self.deed(n)["code"], [r["title"] for r in self.deed(n)["rows"]]), (state, code, ["Film a", "Film b"]))
            self.assertEqual(self.open().page("deeds", one=n), self.book.page("deeds", one=n))

    def test_a_work_can_be_over_before_its_deed_names_it(self):
        n = self.book.begin("unpack")
        self.book.worked("w", "A Film", "failed", "packed_gap")
        self.book.follow(n, ["w"], [{"title": "Another", "state": "refused", "code": "guarded"}])
        self.assertEqual((self.deed(n)["state"], self.deed(n)["code"], len(self.deed(n)["rows"])), ("failed", "packed_gap", 2))

    def test_two_deeds_can_wait_for_the_same_work(self):
        one, two = self.book.begin("bring"), self.book.begin("bring")
        self.book.follow(one, ["w"])
        self.book.follow(two, ["w"])
        self.book.worked("w", "A Film", "done")
        self.assertEqual([self.deed(n)["state"] for n in (one, two)], ["done", "done"])

    def test_what_somebody_stopped_is_no_fault(self):
        n = self.book.begin("unpack")
        self.book.follow(n, ["w"])
        self.book.worked("w", "A Film", "failed", "stopped")
        self.assertEqual((self.deed(n)["state"], self.book.unread()), ("stopped", 0))

    def test_what_is_learned_on_the_way(self):
        n = self.book.begin("grab")
        with self.book.of(n):
            self.book.note(server="radarr", title="A Film", count=3)
            other = threading.Thread(target=lambda: self.book.note(title="Of another thread"))
            other.start()
            other.join()
        self.book.note(title="Of nothing")
        self.book.end(n)
        self.assertEqual([self.deed(n, b)[k] for b in (self.book, self.open()) for k in ("server", "title", "count")], ["radarr", "A Film", 3] * 2)

    def test_a_question_back_is_no_deed(self):
        n = self.book.begin("drop")
        self.book.forget(n)
        self.assertEqual((self.book.has(n), self.open().has(n)), (False, False))

    def test_no_key_and_no_address_is_written(self):
        book = self.open(shut=lambda v: {k: x.replace("SECRET", "…") if isinstance(x, str) else x for k, x in v.items()} if isinstance(v, dict) else v)
        n = book.begin("app", title="a SECRET title")
        book.end(n, "failed", "server_said", "GET http://site.example/api?apikey=OTHER says\nno: SECRET")
        book.fault("inside", "SECRET \ud800 line")
        with open(os.path.join(self.folder, "deeds.log"), encoding="utf-8") as f, open(os.path.join(self.folder, "faults.log"), encoding="utf-8") as g:
            text = f.read() + g.read()
        for word in ("SECRET", "OTHER"):
            self.assertNotIn(word, text)
        json.dumps(book.page("faults"), ensure_ascii=False).encode()

    def test_a_name_with_a_sign_that_ends_a_line_elsewhere(self):
        for sign in "\x85\u2028\u2029\x0c":
            n = self.book.begin("torrents_remove", title=f"A{sign} Film")
            self.book.end(n, "done", title=f"A{sign} Film")
            book = self.open()
            self.assertEqual((self.deed(n, book)["state"], self.deed(n, book)["title"]), ("done", f"A{sign} Film"))

    def test_what_a_full_disk_did_not_take_is_written_later(self):
        n = self.book.begin("bring")
        with mock.patch("builtins.open", side_effect=OSError(28, "No space left on device")):
            self.book.end(n, "done")
        self.book.deed("grab")
        self.assertEqual([e["state"] for e in self.open().books["deeds"].values()], ["done", "done"])

    def test_half_a_line_does_not_spoil_the_next(self):
        n = self.book.begin("bring")
        with open(os.path.join(self.folder, "deeds.log"), "ab") as f:
            f.write(b'{"n": 9, "what": "gr')
        self.open().end(n, "done")
        self.assertEqual(self.deed(n, self.open())["state"], "done")

    def test_one_that_goes_on_is_known_after_a_restart(self):
        n = self.book.begin("app", server="radarr")
        with self.book.of(n):
            self.book.note(title="A Film")
            self.book.keep()
        self.assertEqual(self.deed(n, self.open())["title"], "A Film")
        self.book.end(n, "failed", "command_failed")
        self.assertEqual((self.book.unread(), self.open().unread()), (1, 1))

    def test_one_that_was_given_up_and_goes_on(self):
        n = self.book.begin("run", tool="kometa", run="r")
        self.book.end(n, "broken", "run_lost", outcome="lost")
        self.book.again(n)
        self.assertEqual((self.deed(n)["state"], self.book.page("faults")["count"], self.deed(n, self.open())["end"]), ("runs", 0, None))
        self.book.end(n, "done", at=self.now + 9)
        self.assertEqual([(self.deed(n, b)["state"], self.deed(n, b)["end"], self.deed(n, b)["code"]) for b in (self.book, self.open())], [("done", self.now + 9, "")] * 2)

    def test_a_line_that_nobody_can_read_costs_only_itself(self):
        n = self.book.begin("bring", title="A Film")
        with open(os.path.join(self.folder, "deeds.log"), "ab") as f:
            f.write(b'{"n": 5, "at"\n\xff\xfe\n[]\n{"n": "x"}\n{"n": 77, "what": 5, "at": 1}\n{"n": 78, "end": 1}\n{"n": 1, "row": 5}\n')
        book = self.open()
        self.assertEqual((list(book.books["deeds"]), self.deed(n, book)["title"]), ([n], "A Film"))
        self.assertGreater(book.begin("bring"), n)

    def test_the_book_does_not_grow_without_end(self):
        with mock.patch.object(records, "LONG", 2000), mock.patch.object(records, "KEPT", 20):
            for i in range(120):
                self.book.deed("bring", title=f"Film {i}")
            self.assertLess(sum(os.path.getsize(os.path.join(self.folder, n)) for n in os.listdir(self.folder)), 6000)
            self.assertEqual([len(b.books["deeds"]) <= 20 for b in (self.book, self.open())], [True, True])
            self.assertEqual(self.open().page("deeds")["rows"][0]["title"], "Film 119")

    def test_the_journal_of_older_versions_is_taken_over_once(self):
        old = [{"at": NOW - 50, "what": "asked", "tool": "kometa"}, {"at": NOW - 40, "what": "ended", "tool": "kometa", "state": "failed"}, {"at": NOW - 30, "what": "torrents", "act": "stop", "count": 2}, {"at": NOW - 20, "what": "server", "server": "plex", "set": True}, {"at": NOW - 10, "what": "wrong_password"}]
        os.remove(os.path.join(self.folder, "deeds.log")) if os.path.exists(os.path.join(self.folder, "deeds.log")) else None
        with open(os.path.join(self.folder, "journal.log"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(line) + "\n" for line in old)
        for _ in range(2):
            book = self.open()
            self.assertEqual([(r["what"], r["state"], r["at"]) for r in book.page("deeds")["rows"]], [("login", "refused", NOW - 10), ("server_set", "done", NOW - 20), ("torrents_stop", "done", NOW - 30), ("run", "failed", NOW - 40)])


class Faults(Book):
    def test_the_same_again_is_one_entry_with_a_number(self):
        for _ in range(5):
            n = self.book.fault("inside", "GET /api/today: KeyError")
            self.now += 100
        self.assertEqual([(f["n"], f["times"], f["at"], f["last"]) for f in self.faults()], [(n, 5, NOW, NOW + 400)])
        self.book.fault("inside", "another place")
        self.now += 1000
        self.book.fault("inside", "GET /api/today: KeyError")
        self.assertEqual(len(self.faults()), 3)
        self.assertEqual(len(self.faults(self.open())), 3)

    def test_a_server_that_is_away_is_one_entry_until_it_answers(self):
        for _ in range(40):
            self.book.heard("transmission", "server_slow", "Transmission", 45)
            self.now += 60
        self.assertEqual((len(self.faults()), self.book.answers()["transmission"]["code"], self.book.page("faults")["states"]), (1, "server_slow", {"all": 1, "now": 1}))
        self.book.heard("transmission", seconds=2.5)
        told = self.book.answers()["transmission"]
        self.assertEqual((told["code"], told["at"], told["usual"], told["broke"]["at"], told["broke"]["over"]), ("", self.now, 2.5, NOW, self.now))
        self.assertEqual(self.book.page("faults")["states"], {"all": 1, "over": 1})
        self.assertEqual({k: self.faults(self.open())[0][k] for k in ("at", "over", "times")}, {"at": NOW, "over": self.now, "times": 40})

    def test_a_server_that_is_away_for_days(self):
        self.book.heard("lidarr", "server_silent", "Lidarr")
        for hour in range(1, 60):
            self.now = NOW + 3600 * hour
            self.book.fault("wrong_password", place="10.0.0.1") if hour == 1 else self.book.heard("lidarr", "server_silent", "Lidarr")
        self.book.heard("lidarr", seconds=.1)
        self.assertEqual([(f["code"], f["at"], f.get("over")) for f in self.faults() if f["server"]], [("server_silent", NOW, self.now)])

    def test_an_error_in_an_answer_is_an_answer(self):
        self.book.heard("radarr", "server_said", "500", 1)
        self.assertEqual((self.faults(), self.book.answers()["radarr"]["code"]), ([], ""))

    def test_another_address_begins_anew(self):
        self.book.heard("plex", "server_silent", "Plex")
        self.book.anew("plex")
        self.assertEqual((self.book.answers(), self.faults()[0]["over"]), ({}, NOW))

    def test_a_flood_ends(self):
        for i in range(records.FLOOD + 50):
            self.book.fault("wrong_password", place=f"10.0.{i // 250}.{i % 250}")
        self.assertEqual(len(self.faults()), records.FLOOD)
        self.book.heard("radarr", "server_silent", "Radarr")   # that a server is away is told all the same
        self.assertEqual(self.faults()[-1]["server"], "radarr")

    def test_the_page_of_faults_has_what_was_not_done(self):
        self.book.deed("bring", title="Went well")
        bad = self.book.deed("grab", "failed", "server_said", "no room", title="Went wrong", server="radarr")
        self.book.fault("inside", "somewhere")
        page = self.book.page("faults")
        self.assertEqual([(r["n"], "what" in r) for r in page["rows"]], [(bad + 1, False), (bad, True)])
        self.assertEqual((page["states"], page["programs"]), ({"all": 2, "over": 1, "order": 1}, ["radarr"]))
        self.assertEqual([r["n"] for r in self.book.page("faults", state="order")["rows"]], [bad])

    def test_what_is_new_is_counted_until_somebody_looks(self):
        self.book.fault("inside", "x")
        n = self.book.begin("bring")
        self.book.follow(n, ["w"])
        self.book.deed("bring", "refused", "guarded")   # whoever pressed has the answer already
        self.assertEqual(self.book.unread(), 1)
        self.book.worked("w", "A Film", "failed", "x")
        self.assertEqual((self.book.unread(), self.open().unread()), (2, 2))
        self.book.looked()
        self.assertEqual((self.book.unread(), self.open().unread()), (0, 0))
        late = self.book.begin("take")
        self.book.follow(late, ["later"])
        self.book.fault("inside", "y")
        self.book.looked()
        self.now += 60
        self.book.worked("later", "A Show", "failed", "x")
        self.assertEqual((self.book.unread(), self.open().unread()), (1, 1))
        self.assertNotIn("log_read", [r["what"] for r in self.book.page("deeds")["rows"]])


class Days(Book):
    def test_the_desk_was_cut_off(self):
        self.book.wake("0.4")
        n, run = self.book.begin("bring"), self.book.begin("run", run="r1")
        self.book.heard("radarr", "server_silent", "Radarr")
        self.now += 100
        book = self.open()
        book.wake("0.4", {"r1"})
        self.assertEqual((self.deed(n, book)["state"], self.deed(n, book)["code"], self.deed(run, book)["state"]), ("broken", "desk_stopped", "runs"))
        self.assertEqual([(f["code"], bool(f.get("over"))) for f in self.faults(book)], [("server_silent", True), ("desk_broke", False)])

    def test_the_time_of_the_last_sign(self):
        self.book.wake("0.4")
        run = self.book.begin("run", run="r1")
        self.now += 86400
        book = self.open()
        book.end(run, "broken", "run_interrupted")   # what the desk does with a run of its own before it writes that it is there again
        book.wake("0.4")
        self.assertIn(time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW)), self.faults(book)[0]["detail"])

    def test_the_desk_was_closed(self):
        self.book.wake("0.4")
        self.book.sleep()
        book = self.open()
        book.wake("0.5")
        self.assertEqual(self.faults(book), [])
        self.assertEqual([(r["what"], r["title"]) for r in reversed(book.page("deeds")["rows"])], [("desk_started", "0.4"), ("desk_ended", ""), ("desk_updated", "0.5")])


class Page(Book):
    def test_a_page_of_it(self):
        for i in range(130):
            self.book.deed("bring" if i % 2 else "grab", "done" if i % 10 else "failed", title=f"Film {i}", server="radarr" if i % 3 else "sonarr")
        first = self.book.page("deeds")
        self.assertEqual((len(first["rows"]), first["count"], first["rows"][0]["title"], first["states"]), (50, 130, "Film 129", {"all": 130, "done": 117, "failed": 13}))
        self.assertEqual(self.book.page("deeds", start=100)["rows"][-1]["title"], "Film 0")
        self.assertEqual((self.book.page("deeds", start=5000)["start"], self.book.page("deeds", most=records.KEPT)["rows"][-1]["title"]), (0, "Film 0"))
        self.assertEqual([r["title"] for r in self.book.page("deeds", words="FILM 77")["rows"]], ["Film 77"])
        self.assertEqual([r["title"] for r in self.book.page("deeds", words="#77")["rows"]], ["Film 76"])
        self.assertEqual({r["server"] for r in self.book.page("deeds", program="sonarr")["rows"]}, {"sonarr"})
        at = self.book.page("deeds", one=20)
        self.assertEqual((at["start"], any(r["n"] == 20 for r in at["rows"])), (100, True))

    def test_a_book_is_cleared(self):
        self.book.deed("bring")
        self.book.fault("inside")
        self.book.clear("deeds")
        self.assertEqual(([r["what"] for r in self.book.page("deeds")["rows"]], len(self.faults())), (["log_cleared"], 1))
        self.book.clear("faults")
        self.assertEqual((self.book.page("faults")["count"], self.open().page("faults")["count"]), (0, 0))

    def test_what_goes_on_outlives_the_clearing(self):
        self.book.fault("inside")
        self.book.looked()
        n = self.book.begin("bring", title="A Film")
        self.book.follow(n, ["w"])
        self.book.clear("deeds")
        self.book.worked("w", "A Film", "failed", "x")
        for book in (self.book, self.open()):
            self.assertEqual((self.deed(n, book)["state"], book.unread()), ("failed", 1))

    def test_the_faults_are_cleared_with_the_orders_among_them(self):
        n = self.book.deed("grab", "failed", "server_said")
        self.now += 5
        self.book.clear("faults")
        self.assertEqual((self.book.page("faults")["count"], self.book.has(n), self.book.unread()), (0, True, 0))
        self.now += 5
        self.book.deed("grab", "failed", "server_said")
        self.assertEqual(self.book.page("faults")["count"], 1)


if __name__ == "__main__":
    unittest.main()
