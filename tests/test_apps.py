# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The boards of the other programs: that all have one shape, that each button does what it says and nothing else, and that
no login and no key comes out with them."""
import json
import tempfile
import threading
import time
import unittest
from unittest import mock

from mediacontrol import apps, sections, store
from mediacontrol.desk import SERVERS, Desk, Refused
from mediacontrol.wire import Silent
from tests import apps as made

NOW = 1_767_700_000   # 2026-01-06
KINDS = {"number": (int, float), "size": (int, float), "speed": (int, float), "text": str, "time": int, "day": int, "minutes": int}


class Keeper:
    """What the desk knows of the torrents, as far as a board asks for it."""

    def __init__(self):
        self.silent = ""

    def anew(self):
        pass

    def page(self, now, **more):
        return {"silent": self.silent, "taken": NOW, "states": {"all": 9, "loading": 1, "sharing": 7, "stopped": 1, "trouble": 2}}

    def pulse(self, ids):
        return {"rows": [], "down": 1000, "up": 2000, "free": 3 * made.GB, "slow": False}

    def session(self):
        return {"version": "4.1.0", "free": 3 * made.GB, "groups": []}


class Place(unittest.TestCase):
    """A desk that all of the programs are entered in."""

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.house = made.House()
        server, self.url = made.start(self.house)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with mock.patch("mediacontrol.store.os.fsync"):   # nothing here has to outlive a power cut
            self.desk, self.said = Desk(place.name), []
            self.desk.torrents, self.desk.shelf.trouble = Keeper(), self.said.append
            self.desk.settings["sections"] = dict.fromkeys(sections.NAMES, True)
            for name in apps.ORDER:
                self.desk.settings["servers"][name] = {"url": f"{self.url}/{name}", "page": "", **({"films": ["1"]} if name == "plex" else {})}
                store.write(self.desk._path("keys", name), made.KEYS.get(name, ""))
        self.apps = apps.Apps(self.desk, Refused)

    def list(self, app, name, now=NOW, **query):
        return next(part for part in self.apps.board(app, now, **query)["lists"] if part["id"] == name)

    def rows(self, app, name, now=NOW, **query):
        return {r["id"]: r for r in self.list(app, name, now, **query)["rows"]}

    def facts(self, of):
        return {f["id"]: f["value"] for f in of["facts"]}

    def refused(self, code, *what, **more):
        with self.assertRaises(Refused) as said:
            self.apps.act(*what, **more)
        self.assertEqual(said.exception.code, code)

    def until(self, true):
        for _ in range(250):
            if true():
                return
            time.sleep(.02)
        self.fail("it never came to that")


class Shape(Place):
    def check_fact(self, f):
        self.assertEqual(set(f), {"id", "value", "kind"})
        self.assertIsInstance(f["value"], KINDS[f["kind"]], f)
        self.assertNotIsInstance(f["value"], bool)

    def check_acts(self, app, acts):
        for a in acts:
            self.assertEqual(set(a), {"id", "ask", "tone"})
            self.assertIn(a["tone"], ("", "go", "bad"))
            self.assertIs(type(a["ask"]), bool)
            self.assertIn(a["id"], apps.KINDS[app].ACTS)

    def test_every_board_is_told_in_the_same_shape(self):
        for app in apps.ORDER:
            board = self.apps.board(app, NOW)
            self.assertEqual((set(board), board["silent"]), ({"id", "name", "version", "page", "silent", "facts", "problems", "acts", "lists", "hidden"}, ""), app)
            self.assertEqual(board["hidden"], [])
            self.assertEqual((board["id"], board["name"], board["page"]), (app, apps.NAMES[app], f"{self.url}/{app}"))
            self.assertTrue(board["facts"], app)
            json.dumps(board, allow_nan=False)   # a browser reads no other number
            for p in board["problems"]:
                self.assertEqual((set(p), p["tone"] in ("bad", "warn"), bool(p["text"])), ({"tone", "text"}, True, True))
            for f in board["facts"]:
                self.check_fact(f)
            self.check_acts(app, board["acts"])
            for part in board["lists"]:
                self.assertEqual(set(part), {"id", "count", "start", "rows", "acts", "words"})
                self.assertLessEqual(len(part["rows"]), 60)
                self.assertGreaterEqual(part["count"], len(part["rows"]))
                self.assertEqual(len({r["id"] for r in part["rows"]}), len(part["rows"]))
                self.check_acts(app, part["acts"])
                for r in part["rows"]:
                    self.assertEqual(set(r), {"id", "title", "sub", "facts", "state", "on", "acts", "part"})
                    self.assertTrue(isinstance(r["id"], str) and isinstance(r["title"], str) and isinstance(r["sub"], str), r)
                    self.assertIn(r["on"], (True, False, None))
                    self.assertTrue(r["part"] is None or 0 <= r["part"] <= 100)
                    self.assertTrue(r["state"] is None or set(r["state"]) == {"id", "tone"} and r["state"]["tone"] in ("good", "warn", "bad", "soft"))
                    self.check_acts(app, r["acts"])
                    for f in r["facts"]:
                        self.check_fact(f)
        self.assertEqual(self.said, [])   # and nothing was amiss

    def test_which_lists_there_are(self):
        self.assertEqual({app: [part["id"] for part in self.apps.board(app, NOW)["lists"]] for app in apps.ORDER},
                         {"transmission": [], "radarr": ["tasks", "history"], "sonarr": ["tasks", "history"], "lidarr": ["artists", "missing", "tasks"], "prowlarr": ["indexers", "apps"], "bazarr": ["films", "episodes", "providers", "tasks"], "jackett": ["indexers"],
                          "sabnzbd": ["queue", "limits", "history"], "slskd": ["downloads", "shares"], "plex": ["playing", "libraries"]})

    def test_the_cards(self):
        cards = self.apps.cards(NOW)
        self.assertEqual([c["id"] for c in cards], list(apps.ORDER))
        for c in cards:
            self.assertEqual(set(c), {"id", "name", "set", "state", "why", "version", "facts", "problems"})
            self.assertEqual((c["set"], c["state"]), (True, "up"), c)
            self.assertTrue(2 <= len(c["facts"]) <= 3, c)
            for f in c["facts"]:
                self.check_fact(f)
        by = {c["id"]: c for c in cards}
        self.assertEqual((by["radarr"]["version"], by["radarr"]["problems"], self.facts(by["radarr"])), ("6.0.1", 2, {"queue": 7, "missing": 42, "free": 150 * made.GB}))
        self.assertEqual((by["plex"]["version"], self.facts(by["plex"])), ("1.43.0", {"playing": 2, "films": 1234, "not_chosen": 1}))
        self.assertEqual(self.facts(by["transmission"]), {"down": 1000, "up": 2000, "loading": 1})
        self.assertEqual(self.facts(by["prowlarr"]), {"indexers_on": 2, "failing": 1, "indexers_off": 1})
        self.assertEqual(set(apps.ORDER), set(SERVERS))
        self.assertEqual(set(apps.PORTS), set(apps.ORDER))

    def test_no_login_and_no_key_comes_out(self):
        """In whatever way the answers hold them, and also when a server says them in an error."""
        out = [self.apps.cards(NOW), self.apps.act("prowlarr", "switch", "1", False)]
        for app in apps.ORDER:
            out.append(self.apps.board(app, NOW))
        for app, what, number in (("prowlarr", "test", "3"), ("jackett", "test", "beta")):
            self.house.empties = ["beta"]
            with self.assertRaises(Silent) as said:
                self.apps.act(app, what, number)
            out += [said.exception.code, said.exception.detail, self.apps.board(app, NOW)]
        self.house.fails = {(app, ""): (500, f"broken at http://x.example/api?apikey={key} and {key}, password: HIDDEN-PASSWORD".encode()) for app, key in made.KEYS.items()}   # they write everything they were given into an error
        self.apps.anew()
        out.append(self.apps.cards(NOW))
        for app in made.KEYS:
            out.append(self.apps.board(app, NOW))
            what, number = {"jackett": ("test", "beta"), "sabnzbd": ("pause", ""), "slskd": ("connect", ""), "plex": ("scan", "1"), "bazarr": ("reset", ""), "prowlarr": ("sync", "")}.get(app, ("rss", ""))
            with self.assertRaises(Silent) as said:
                self.apps.act(app, what, number)
            out += [said.exception.code, said.exception.detail]
            self.desk.records.deed("app", "failed", said.exception.code, said.exception.detail, server=app)
            self.desk.records.fault(said.exception.code, said.exception.detail, app)
        for name in ("deeds.log", "faults.log"):
            with open(self.desk._path(name), encoding="utf-8") as f:
                out.append(f.read())
        text = json.dumps([out, self.said], ensure_ascii=False)
        for word in (*made.HIDDEN, *made.KEYS.values()):
            self.assertNotIn(word, text)
        self.assertIn("No answer from …", text)   # the sentence itself is told


class Knowing(Place):
    def test_what_is_not_entered(self):
        for app in ("lidarr", "transmission"):
            self.desk.set_server(app, "", "")
            self.assertEqual([c for c in self.apps.cards(NOW) if c["id"] == app], [{"id": app, "name": apps.NAMES[app], "set": False, "state": "unset", "why": "", "version": "", "facts": [], "problems": 0}])
            for ask in (lambda: self.apps.board(app, NOW), lambda: self.apps.act(app, "rss"), lambda: self.apps.board("../keys", NOW), lambda: self.apps.board("another", NOW)):
                with self.assertRaises(Refused) as said:
                    ask()
                self.assertEqual(said.exception.code, "setup")

    def test_a_card_is_asked_for_once_a_minute(self):
        self.apps.cards(NOW)
        asked = len(self.house.asked)
        self.apps.cards(NOW + 59)
        self.assertEqual(len(self.house.asked), asked)
        self.apps.cards(NOW + 60)
        self.assertGreater(len(self.house.asked), asked)

    def test_a_key_that_is_refused(self):
        for app in made.KEYS:
            self.desk.set_server(app, f"{self.url}/{app}", "another-key-0002", films=["1"])
        for c in self.apps.cards(NOW):
            if c["id"] != "transmission":
                self.assertEqual((c["state"], c["facts"], c["problems"]), ("refused", [], 0), c)
        board = self.apps.board("radarr", NOW)
        self.assertEqual((board["silent"], board["facts"], board["lists"], board["acts"], board["problems"]), ("key_refused", [], [], [], []))
        with self.assertRaises(Silent) as said:
            self.apps.act("radarr", "rss")
        self.assertEqual((said.exception.code, said.exception.detail), ("key_refused", "Radarr"))
        self.apps.board("sabnzbd", NOW)
        asked = len(self.house.asked)
        self.apps.board("sabnzbd", NOW + 50)
        self.assertEqual(len(self.house.asked), asked)   # it writes a warning whenever a wrong key comes
        self.desk.set_server("radarr", f"{self.url}/radarr", made.KEYS["radarr"])   # and the right one counts at once
        self.assertEqual(self.apps.board("radarr", NOW)["silent"], "")

    def test_a_server_that_is_gone_keeps_what_it_said_last(self):
        before = self.apps.board("radarr", NOW)
        self.apps.cards(NOW)
        self.house.fails = {("radarr", ""): (500, {"message": "database is locked"})}
        after = self.apps.board("radarr", NOW + 100)
        self.assertEqual((after["silent"], after["lists"], after["facts"]), ("server_said", before["lists"], before["facts"]))
        self.assertIn({"tone": "warn", "text": "database is locked"}, after["problems"])
        health = lambda: sum(a[2].endswith("/health") for a in self.house.asked)
        asked = health()
        self.apps.board("radarr", NOW + 114)
        self.assertEqual(health(), asked)
        self.apps.board("radarr", NOW + 115)   # sooner than one that answers
        self.assertEqual(health(), asked + 1)
        self.assertEqual(next(c for c in self.apps.cards(NOW + 200) if c["id"] == "radarr")["state"], "silent")
        self.desk.torrents.silent = "key_refused"
        self.assertEqual(next(c for c in self.apps.cards(NOW + 300) if c["id"] == "transmission")["state"], "refused")

    def test_one_part_that_fails_does_not_take_the_others_with_it(self):
        self.house.fails = {("radarr", "/api/v3/history"): (500, b""), ("radarr", "/api/v3/wanted"): (404, b"")}
        board = self.apps.board("radarr", NOW)
        self.assertEqual((board["silent"], [part["id"] for part in board["lists"]], sorted(self.facts(board))), ("server_said", ["tasks"], ["free", "queue"]))   # not told as an empty one
        self.house.fails = {("radarr", "/api/v3/history"): (404, b""), ("radarr", "/api/v3/health"): (200, [7])}
        self.apps.anew()
        self.assertEqual(self.apps.board("radarr", NOW)["silent"], "server_said")
        self.assertRegex(self.said[-1], r"^radarr: AttributeError: .* \(apps\.py:\d+\)$")
        self.apps.board("radarr", NOW + 20)
        self.assertEqual(len(self.said), 1)   # it is told once
        self.house.fails = {("radarr", "/api/v3/history"): (404, b"")}
        self.apps.anew()
        board = self.apps.board("radarr", NOW)
        self.assertEqual((board["silent"], [part["id"] for part in board["lists"]]), ("", ["tasks"]))   # what an older version does not have is no fault

    def test_answers_nobody_would_expect(self):
        for app, call, said, silent in (("jackett", "", b'<!DOCTYPE a [<!ENTITY b "c">]><indexers/>', "other_server"), ("jackett", "", b"<rss/>", "other_server"), ("sabnzbd", "", {"status": False, "error": "API Key Incorrect"}, "key_refused"), ("sabnzbd", "", [], "other_server"),
                                        ("slskd", "", {"server": 7}, "other_server"), ("bazarr", "", {"data": []}, "other_server"), ("plex", "", {}, "other_server"), ("lidarr", "/api/v1/system", {"appName": "Radarr"}, "other_server"), ("prowlarr", "/api/v1/indexer", [{"id": 1}], "server_said"), ("slskd", "/api/v0/transfers", b"[" * 9_000, "other_server"),
                                        *((app, call, {"hello": "I am another program"}, "other_server") for app, call in (("slskd", "/api/v0/transfers"), ("slskd", "/api/v0/shares"), ("radarr", "/api/v3/health"), ("radarr", "/api/v3/system/task"), ("lidarr", "/api/v1/artist"), ("prowlarr", "/api/v1/indexer"), ("prowlarr", "/api/v1/applications")))):
            self.house.fails, self.said[:] = {(app, call): (200, said)}, []
            self.apps.anew()
            self.assertEqual(self.apps.board(app, NOW)["silent"], silent, (app, said))
            self.assertEqual(self.said, [] if silent != "server_said" else self.said, (app, call))   # the fault is not one of the desk
        self.house.fails = {("radarr", "/api/v3/queue"): (200, b'{"totalCount": NaN}'), ("prowlarr", "/api/v1/indexer"): (200, [{"id": 1, "name": "At http://x.example/?passkey=1", "indexerUrls": ["http://["]}])}
        self.assertNotIn("queue", self.facts(self.apps.board("radarr", NOW)))
        self.apps.anew()
        self.assertEqual([(r["title"], r["sub"]) for r in self.rows("prowlarr", "indexers").values()], [("At …", "")])

    def test_no_answer_keeps_a_page_from_being_sent(self):
        """It is sent as UTF-8 and without NaN, and the cards of all programs are one page: a single odd answer would take all of them away."""
        self.house.indexers[0]["name"] = "Be\udce9ta"
        self.house.fails = {("bazarr", "/api/badges"): (200, ["no table"]), ("lidarr", "/api/v1/wanted"): (200, b'{"totalRecords": NaN}'), ("radarr", "/api/v3/queue"): (200, b'{"totalCount": 1%s}' % (b"0" * 400))}
        cards, *boards = self.apps.cards(NOW), *(self.apps.board(app, NOW) for app in ("prowlarr", "bazarr", "lidarr", "radarr"))
        json.dumps([cards, boards], ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.assertEqual([c["state"] for c in cards], ["up"] * len(apps.ORDER))
        self.assertIn("Be?ta", [r["title"] for r in boards[0]["lists"][0]["rows"]])
        self.assertEqual((boards[1]["silent"], len(boards[1]["lists"]), boards[2]["lists"][1]["count"]), ("server_said", 4, 0))
        self.assertNotIn("queue", self.facts(boards[3]))

    def test_a_new_key_does_not_go_to_the_old_address(self):
        """The settings change one after the other, and a page that asks between the two waits for the second."""
        seen = []
        asks = threading.Thread(target=lambda: seen.append(self.apps._app("radarr")))
        with self.desk.lock:   # as the page of the settings holds it
            store.write(self.desk._path("keys", "radarr"), "another-key-0002")
            asks.start()
            asks.join(.1)
            self.desk.settings["servers"]["radarr"] = {"url": f"{self.url}/new", "page": ""}
        asks.join(5)
        self.assertEqual([(app.url, app.key) for app in seen], [(f"{self.url}/new", "another-key-0002")])

    def test_a_server_that_takes_the_call_and_says_nothing(self):
        end = threading.Event()
        self.addCleanup(end.set)
        self.house.hold = {"sonarr": end}
        with mock.patch.multiple(apps, MOMENT=1, PATIENT=.3):
            began = time.monotonic()
            states = {c["id"]: c["state"] for c in self.apps.cards(NOW)}
            self.assertEqual((states["sonarr"], states["radarr"]), ("asking", "up"))
            for step in range(4):
                self.assertEqual(self.apps.board("sonarr", NOW + 100 * step)["silent"], "server_slow")
            self.assertLess(time.monotonic() - began, 3)
            self.assertLessEqual(sum(t.is_alive() and "_fill" in t.name for t in threading.enumerate()), len(apps.Sonarr.AGES))   # and nobody asks once more meanwhile
        end.set()
        self.until(lambda: next(c for c in self.apps.cards(NOW) if c["id"] == "sonarr")["state"] == "up")

    def test_the_test_of_an_address(self):
        for app, version in (("radarr", "6.0.1"), ("sonarr", "6.0.1"), ("lidarr", "6.0.1"), ("prowlarr", "6.0.1"), ("bazarr", "1.5.3"), ("jackett", ""), ("sabnzbd", "4.5.0"), ("slskd", "0.25.0")):
            key = made.KEYS[app]
            self.assertEqual(apps.test(app, f"{self.url}/{app}/", key), {"code": "ok", "detail": version}, app)
            self.assertEqual(apps.test(app, f"{self.url}/{app}", "another-key")["code"], "key_refused", app)
            self.assertEqual(apps.test(app, "no address", key)["code"], "not_this_server", app)
            for said, code in (((200, b"<html>hello</html>"), "not_this_server"), ((200, {}), "not_this_server"), ((200, []), "not_this_server"), ((302, b""), "redirects"), ((500, b""), "not_this_server"), ((200, b""), "not_this_server"), ((0, b""), "no_answer")):
                self.house.fails = {(app, ""): said}
                self.assertEqual(apps.test(app, f"{self.url}/{app}", key)["code"], code, (app, said))
            self.house.fails = {}
        self.assertEqual(apps.test("sonarr", f"{self.url}/radarr", made.KEYS["radarr"]), {"code": "not_this_server", "detail": "Radarr"})
        for app, said in (("sabnzbd", {"status": False, "error": "not implemented"}), ("jackett", b'<error code="201" description="No such site" />')):
            self.house.fails = {(app, ""): (200, said)}   # it does answer
            self.assertEqual(apps.test(app, f"{self.url}/{app}", made.KEYS[app])["code"], "not_this_server", app)
        self.house.fails = {("sabnzbd", ""): (403, b"Access denied - Hostname verification failed: https://x.example/")}
        self.assertEqual(apps.test("sabnzbd", f"{self.url}/sabnzbd", made.KEYS["sabnzbd"]), {"code": "not_this_server", "detail": "403"})

    def test_small_readings(self):
        self.assertEqual([apps.when(t) for t in ("2026-01-06T11:46:40Z", "2026-01-06T11:46:40.1234567Z", "2026-01-06T13:46:40+02:00", "2026-01-06 11:46:40", "0001-01-01T00:00:00Z", "2026-13-01T00:00:00Z", "soon", None)], [NOW, NOW, NOW, NOW, None, None, None, None])
        self.assertEqual([apps.told(d) for d in (b'[{"errorMessage": "No"}]', b'{"message": "No"}', b'{"error": {"a": 1}}', b'"No"', b"No", b"<html>No</html>", b'<error code="1" description="A &amp; B" />', b"", b"\xff", b"[" * 100_000)][:9], ["No", "No", "", "No", "No", "", "A & B", "", "\ufffd"])
        began = time.monotonic()
        self.assertEqual(apps.told(b"<error " * 28_000), "")
        self.assertLess(time.monotonic() - began, 1)
        for value in (True, "7", None, float("nan"), float("inf"), 10**400, {}):
            self.assertIsNone(apps.fact("x", value))
        self.assertEqual((apps.percent(140), apps.percent(33.333), apps.percent(None), apps.amount("nan"), apps.amount("1.5", 2)), (100, 33.3, None, None, 3))
        rows = [{"title": f"Name {n}", "sub": "even" if n % 2 == 0 else ""} for n in range(130)]
        self.assertEqual([(c["count"], c["start"], len(c["rows"])) for c in (apps.cut(rows), apps.cut(rows, 120), apps.cut(rows, 600), apps.cut(rows, 0, "EVEN name 12"), apps.cut([], 60))], [(130, 0, 60), (130, 120, 10), (130, 120, 10), (7, 0, 7), (0, 0, 0)])
        for text in ('<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>', '<!doctype a><a/>'):
            with self.assertRaises(ValueError):
                apps.tree(text.encode())


class Family(Place):
    """Radarr, Sonarr, Lidarr and Prowlarr."""

    def test_events_and_tasks(self):
        rows = self.rows("radarr", "history")
        self.assertEqual([(r["title"], r["state"]["id"], r["state"]["tone"]) for r in rows.values()], [("A Film (2001)", "grabbed", "soft"), ("A Film (2001)", "imported", "good"), ("A Film (2001)", "deleted", "warn"), ("A.Film.2001.1080p-GRP", "failed", "bad")])
        self.assertEqual(self.facts(rows["5"]), {"at": apps.when("2026-01-06T15:00:00Z"), "quality": "Bluray-1080p"})
        self.assertEqual(self.rows("sonarr", "history")["5"]["title"], "A Show S01E02")
        tasks = self.rows("radarr", "tasks")
        self.assertEqual([(r["state"] or {}).get("id") for r in tasks.values()], ["runs", None])
        self.assertEqual(set(self.facts(tasks["Backup"])), {"next"})   # it has never run

    def test_the_commands(self):
        for app, missing in (("radarr", "MissingMoviesSearch"), ("sonarr", "MissingEpisodeSearch"), ("lidarr", "MissingAlbumSearch")):
            self.refused("confirm", app, "search_missing")
            for what, name in (("rss", "RssSync"), ("refresh_queue", "RefreshMonitoredDownloads"), ("backup", "Backup"), ("search_missing", missing)):
                self.assertEqual(self.apps.act(app, what, confirm=True), {"said": "begun"})
                self.assertEqual(self.house.did(app)[-1][3], {"name": name})
            self.assertEqual(self.apps.act(app, "run", "Backup"), {"said": "begun"})
            self.refused("gone", app, "run", "MissingMoviesSearch")   # only what its own page offers there
        for app, what in (("radarr", "switch"), ("radarr", "anything"), ("plex", "rss"), ("radarr", "command"), ("lidarr", "switch")):
            self.refused("no_action", app, what, "1", confirm=True)

    def test_how_a_command_ended_is_told_in_the_book(self):
        """The answer to a command says only that it was taken. What came of it is asked for afterwards."""
        with mock.patch.object(apps, "BLINK", .02):
            for state, told in (({"status": "completed", "message": "Completed"}, ("done", "")), ({"status": "failed", "message": "No room on the disk", "exception": "System.IO.IOException: No room\n   at Radarr.Core"}, ("failed", "command_failed")),
                                ({"status": "completed", "result": "unsuccessful", "message": "System.IO.IOException: No room"}, ("failed", "command_failed"))):
                self.house.ends = state
                n = self.desk.records.begin("app", server="radarr", act="backup")
                with self.desk.records.of(n):
                    self.apps.act("radarr", "backup")
                self.assertTrue(self.desk.records.stays(n))
                entry = self.over(n)
                self.assertEqual((entry["state"], entry["code"]), told)
            self.assertEqual(entry["detail"], "System.IO.IOException: No room")

    def test_a_command_of_a_server_that_is_no_longer_entered(self):
        """It is not asked for ever after, and what it says is not told of the new one."""
        self.house.ends = {"status": "started"}
        with mock.patch.object(apps, "BLINK", .02):
            n = self.desk.records.begin("app", server="radarr", act="backup")
            with self.desk.records.of(n):
                self.apps.act("radarr", "backup")
            self.desk.set_server("plex", "", "")
            time.sleep(.1)
            self.assertEqual(self.desk.records.books["deeds"][n]["state"], "runs")   # another one was changed
            self.desk.set_server("radarr", "", "")
            entry = self.over(n)
        self.assertEqual((entry["state"], entry["code"]), ("odd", "end_unknown"))

    def over(self, n):
        for _ in range(300):
            entry = self.desk.records.books["deeds"][n]
            if entry["state"] != "runs":
                return entry
            time.sleep(.02)
        self.fail("it never ended")

    def test_what_nobody_waited_for_ends_in_the_book_as_well(self):
        app, gate = self.apps._app("radarr"), threading.Event()

        def work():
            gate.wait(10)
            raise Silent("server_said", "no more room")
        n = self.desk.records.begin("app", server="radarr")
        with self.desk.records.of(n):
            self.assertEqual(app.beside(("x", 1), work, .05), "goes_on")
        again = self.desk.records.begin("app", server="radarr")
        with self.desk.records.of(again):
            self.assertEqual(app.beside(("x", 1), work, .05), "goes_on")
        self.assertEqual(self.over(again)["code"], "already")
        self.assertEqual(self.desk.records.books["deeds"][n]["state"], "runs")
        gate.set()
        self.assertEqual({k: self.over(n)[k] for k in ("state", "code", "detail")}, {"state": "failed", "code": "server_said", "detail": "no more room"})

    def test_after_a_change_the_board_is_asked_anew(self):
        self.apps.board("radarr", NOW)
        asked = len(self.house.asked)
        self.apps.board("radarr", NOW)
        self.assertEqual(len(self.house.asked), asked)
        self.apps.act("radarr", "rss")
        self.apps.board("radarr", NOW)
        self.assertGreater(len(self.house.asked), asked + 5)

    def test_what_was_asked_before_a_change_does_not_count(self):
        """It comes after the change, and tells how it was before."""
        app, end = self.apps._app("lidarr"), threading.Event()
        self.addCleanup(end.set)
        real = app.ask

        def slow(call, *more, **query):
            said = real(call, *more, **query)
            if call == "artist":
                end.wait(20)
            return said
        with mock.patch.object(app, "ask", slow):
            with mock.patch.object(apps, "PATIENT", .1):
                self.apps.board("lidarr", NOW)
            early = app.busy[("artists",)][0]
            self.apps.act("lidarr", "switch", "1", False)
            end.set()
            early.join(5)
            self.assertIs(self.rows("lidarr", "artists")["1"]["on"], False)

    def test_artists_and_albums(self):
        board = self.apps.board("lidarr", NOW)
        self.assertEqual(self.facts(board), {"queue": 7, "missing": 70, "free": 150 * made.GB, "artists": 130, "followed": 65})
        self.assertEqual([(part["id"], part["count"], len(part["rows"]), part["words"]) for part in board["lists"]], [("artists", 130, 60, True), ("missing", 70, 60, False), ("tasks", 2, 2, False)])
        one = board["lists"][0]["rows"][0]
        self.assertEqual((one["title"], one["on"], one["part"], self.facts(one)), ("Band 001", True, 66.7, {"albums": 3, "songs": 20, "size": made.GB}))
        self.assertEqual(board["lists"][1]["rows"][0]["facts"], [{"id": "out", "value": 981_201_600, "kind": "day"}])   # noon of the day it came out
        turned = self.apps.board("lidarr", NOW, list="missing", start="60")["lists"]
        self.assertEqual([(part["start"], len(part["rows"])) for part in turned], [(0, 60), (60, 10), (0, 2)])   # only the one that was turned
        self.apps.board("lidarr", NOW + 1000)
        self.assertNotIn(("missing", 60, ""), self.apps._app("lidarr").kept)   # nobody looks at that page any more
        self.assertEqual(list(self.rows("lidarr", "artists", list="artists", words="band 12", start="0")), ["12", "112", *(str(n) for n in range(120, 130))])
        self.assertEqual(self.list("lidarr", "artists", list="artists", start="-1 or so")["start"], 0)
        self.apps.act("lidarr", "switch", "1", False)
        self.assertEqual(self.house.did("lidarr"), [("PUT", "/api/v1/artist/editor", {}, {"artistIds": [1], "monitored": False})])
        self.assertIs(self.rows("lidarr", "artists")["1"]["on"], False)
        self.refused("confirm", "lidarr", "search_artist", "4")
        for what, number, body in (("refresh", "4", {"name": "RefreshArtist", "artistId": 4}), ("search_artist", "4", {"name": "ArtistSearch", "artistId": 4}), ("search", "9", {"name": "AlbumSearch", "albumIds": [9]})):
            self.assertEqual(self.apps.act("lidarr", what, number, confirm=True), {"said": "begun"})
            self.assertEqual(self.house.did("lidarr")[-1][3], body)
            self.refused("gone", "lidarr", what, "x/../1", confirm=True)

    def test_the_sites_of_prowlarr(self):
        board = self.apps.board("prowlarr", NOW)
        self.assertEqual(self.facts(board), {"indexers_on": 2, "failing": 1, "indexers_off": 1, "questions": 121, "grabs": 5, "failures": 8})
        rows = self.rows("prowlarr", "indexers")
        self.assertEqual([(r["title"], r["sub"], r["on"], (r["state"] or {}).get("id"), self.facts(r)["privacy"]) for r in rows.values()],
                         [("Alpha", "www.alpha.example", False, None, "public"), ("Beta", "www.beta.example", True, "failing", "private"), ("Gamma", "www.gamma.example", True, None, "semi_private")])
        self.assertEqual({k: v for k, v in self.facts(rows["1"]).items() if k != "privacy"}, {"questions": 121, "grabs": 5, "failures": 8, "until": apps.when("2026-01-06T20:00:00Z")})
        self.assertEqual([(r["title"], r["sub"], r["state"]["id"]) for r in self.rows("prowlarr", "apps").values()], [("Radarr", "", "sync_full"), ("For music", "Lidarr", "sync_off")])
        before = json.loads(json.dumps(self.house.indexers[1]))
        self.apps.act("prowlarr", "switch", "2", True)
        self.assertEqual(self.house.did("prowlarr"), [("PUT", "/api/v1/indexer/2", {"forceSave": "true"}, {**before, "enable": True})])   # everything else as it was, its login too
        self.assertIs(self.rows("prowlarr", "indexers")["2"]["on"], True)
        self.refused("gone", "prowlarr", "switch", "99", True)
        self.assertEqual(self.apps.act("prowlarr", "sync"), {"said": "begun"})

    def test_a_site_is_tried(self):
        self.assertEqual(self.apps.act("prowlarr", "test", "2"), {"said": "works"})
        with self.assertRaises(Silent) as said:
            self.apps.act("prowlarr", "test", "3")
        self.assertEqual((said.exception.code, said.exception.detail), ("server_said", "Unable to connect: … answers 503"))
        rows = self.rows("prowlarr", "indexers")
        self.assertEqual([(rows[n]["state"]["id"], rows[n]["sub"]) for n in "123"], [("failing", "www.beta.example"), ("works", "www.alpha.example"), ("fails", "Unable to connect: … answers 503")])
        self.desk.clock = lambda: time.time() + 2 * apps.TRIED
        self.assertIsNone(self.rows("prowlarr", "indexers")["2"]["state"])   # it was too long ago
        self.assertEqual(self.apps.act("prowlarr", "test_all"), {"said": "some_fail"})
        self.assertEqual([(r["state"] or {}).get("id") for r in self.rows("prowlarr", "indexers").values()], ["works", "failing", "fails"])
        self.house.broken = {}
        self.assertEqual(self.apps.act("prowlarr", "test_all"), {"said": "works"})
        self.house.fails = {("prowlarr", "/api/v1/indexer/testall"): (500, {"message": "no"})}
        with self.assertRaises(Silent):
            self.apps.act("prowlarr", "test_all")

    def test_what_takes_long_goes_on_without_the_page(self):
        app, end = self.apps._app("prowlarr"), threading.Event()
        self.addCleanup(end.set)
        real, begun = app.ask, []

        def slow(call, *more, **query):
            if call == "indexer/test":
                begun.append(call)
                end.wait(20)
            return real(call, *more, **query)
        with mock.patch.object(app, "ask", slow), mock.patch.object(apps, "WAIT", .1):
            for _ in range(2):
                self.assertEqual(self.apps.act("prowlarr", "test", "2"), {"said": "goes_on"})
            self.assertEqual(len(begun), 1)   # it is not begun a second time
            self.assertEqual(self.rows("prowlarr", "indexers")["2"]["state"]["id"], "tested")
            end.set()
            self.until(lambda: self.rows("prowlarr", "indexers")["2"]["state"]["id"] == "works")
            end.clear()
            self.assertEqual(self.apps.act("prowlarr", "test", "3"), {"said": "goes_on"})
            end.set()
            self.until(lambda: self.said)
        self.assertEqual(self.said, ["prowlarr: test: server_said"])   # nobody waits for it any more, so the log has it


class Others(Place):
    def test_bazarr(self):
        board = self.apps.board("bazarr", NOW)
        self.assertEqual((board["version"], self.facts(board), board["problems"]), ("1.5.3", {"films_lack": 64, "episodes_lack": 1, "providers_rest": 1}, [{"tone": "warn", "text": "A folder: It is not there"}]))
        self.assertEqual([(part["count"], len(part["rows"])) for part in board["lists"]], [(64, 60), (1, 1), (2, 2), (1, 1)])
        self.assertEqual(list(self.rows("bazarr", "films", list="films", start="60")), ["61", "62", "63", "64"])
        self.assertEqual([(r["id"], r["title"], r["sub"]) for r in board["lists"][1]["rows"]], [("3-31", "A Show 1x02", "The Second · Arabic")])
        self.assertEqual([((r["state"])["id"], r["sub"], self.facts(r)) for r in board["lists"][2]["rows"]], [("works", "", {}), ("rests", "TooManyRequests", {"retry": "in 3 hours"})])
        self.assertEqual([(r["state"]["id"], r["sub"], self.facts(r)) for r in board["lists"][3]["rows"]], [("runs", "every 6 hours", {"next": "in an hour"})])
        for what, number, said, call in (("search", "7", "looked", ("PATCH", "/api/movies", {"radarrid": "7", "action": "search-missing"}, None)), ("search_series", "3-31", "looked", ("PATCH", "/api/series", {"seriesid": "3", "action": "search-missing"}, None)),
                                         ("reset", "", "", ("POST", "/api/providers", {"action": "reset"}, None)), ("run", "wanted_search", "begun", ("POST", "/api/system/tasks", {"taskid": "wanted_search"}, None))):
            self.assertEqual(self.apps.act("bazarr", what, number), {"said": said})
            self.assertEqual(self.house.did("bazarr")[-1], call)
        for what, number in (("search", ""), ("search_series", "x"), ("run", "another")):
            self.refused("gone", "bazarr", what, number)

    def test_sabnzbd(self):
        board = self.apps.board("sabnzbd", NOW)
        self.assertEqual((board["version"], self.facts(board)), ("4.5.0", {"status": "loading", "speed": 2048 * 1024, "queue": 3, "left": 500 * made.MB, "free": round(100.5 * made.GB)}))
        self.assertEqual([p["tone"] for p in board["problems"]], ["warn", "bad"])
        self.assertEqual([a["id"] for a in board["acts"]], ["pause", "clear_warnings"])
        queue = self.rows("sabnzbd", "queue")
        first, second, third = queue.values()
        self.assertEqual((first["title"], first["sub"], first["part"], first["state"]["id"], [a["id"] for a in first["acts"]]), ("A.Film.2001-GRP", "films", 75, "loading", ["pause", "delete"]))
        self.assertEqual(([a["id"] for a in second["acts"]], third["sub"], third["state"]["id"]), (["resume", "delete"], "", "waits"))
        self.assertEqual([[a["id"] for a in r["acts"]] for r in self.rows("sabnzbd", "history").values()], [["forget"], ["retry", "forget"], []])
        self.assertEqual(self.list("sabnzbd", "queue", list="queue", words="b.film")["count"], 1)
        for part in ("queue", "history"):   # the server cuts them into pages itself
            self.list("sabnzbd", part, list=part, start="60", words="film")
            self.assertIn({"start": "60", "limit": "60", "search": "film"}, [{k: a[3].get(k) for k in ("start", "limit", "search")} for a in self.house.asked if a[3].get("mode") == part])
        self.assertEqual(self.apps.act("sabnzbd", "pause", first["id"]), {"said": ""})
        self.assertEqual(self.rows("sabnzbd", "queue")[first["id"]]["state"]["id"], "paused")
        self.assertFalse(self.house.sab["paused"])
        self.apps.act("sabnzbd", "pause")
        board = self.apps.board("sabnzbd", NOW)
        self.assertEqual((self.facts(board)["status"], board["acts"][0]), ("paused", {"id": "resume", "ask": False, "tone": "go"}))
        self.apps.act("sabnzbd", "resume")
        self.apps.act("sabnzbd", "clear_warnings")
        self.assertEqual((self.house.sab["paused"], self.house.sab["warnings"]), (False, []))
        self.refused("confirm", "sabnzbd", "delete", first["id"])
        self.apps.act("sabnzbd", "delete", first["id"], confirm=True)
        self.assertEqual(self.house.asked[-1][3]["del_files"], "1")
        self.assertEqual(list(self.rows("sabnzbd", "queue")), [second["id"], third["id"]])
        self.refused("gone", "sabnzbd", "delete", first["id"], confirm=True)
        self.apps.act("sabnzbd", "retry", "SABnzbd_nzo_ee5")
        self.apps.act("sabnzbd", "forget", "SABnzbd_nzo_ee5")
        self.assertNotIn("SABnzbd_nzo_ee5", self.rows("sabnzbd", "history"))

    def test_a_word_for_every_download_is_no_number_of_one(self):
        """`all` and a row of numbers mean many downloads there, and whoever asks for one must not lose the rest."""
        for number in ("all", "failed", "SABnzbd_nzo_aa1,SABnzbd_nzo_bb2", "", "SABnzbd_nzo_aa1 "):
            for what in ("delete", "forget", "retry"):
                self.refused("gone", "sabnzbd", what, number, confirm=True)
        self.assertEqual([a for a in self.house.asked if a[3].get("name") or a[3].get("mode") == "retry"], [])
        self.refused("gone", "sabnzbd", "pause", "all")

    def test_a_part_of_the_speed(self):
        self.assertEqual([(r["title"], (r["state"] or {}).get("id"), len(r["acts"])) for r in self.rows("sabnzbd", "limits").values()], [("100 %", "now", 0), ("75 %", None, 1), ("50 %", None, 1), ("25 %", None, 1)])
        self.apps.act("sabnzbd", "limit", "50")
        self.assertEqual(self.rows("sabnzbd", "limits")["50"]["state"], {"id": "now", "tone": "good"})
        self.house.sab["line"] = False
        self.refused("no_line_speed", "sabnzbd", "limit", "25")
        self.assertEqual([r["id"] for r in self.rows("sabnzbd", "limits").values() if r["state"]], ["100"])   # the server says 25, and holds nothing back
        for number in ("0", "101", "x"):
            self.refused("gone", "sabnzbd", "limit", number)

    def test_slskd(self):
        board = self.apps.board("slskd", NOW)
        self.assertEqual((board["version"], self.facts(board), [a["id"] for a in board["acts"]]), ("0.25.0", {"net": "connected", "loading": 1, "speed": 1000.5, "waiting": 1, "failed": 1, "shared": 340}, ["disconnect"]))
        (number, folder), = self.rows("slskd", "downloads").items()
        self.assertEqual((folder["title"], folder["sub"], folder["part"], folder["state"]["id"], [a["id"] for a in folder["acts"]], self.facts(folder)), ("First Album", "Some Band", 37.5, "loading", ["cancel", "retry"], {"files": 4, "size": 40 * made.MB}))
        self.assertEqual([(r["title"], self.facts(r)) for r in self.rows("slskd", "shares").values()], [("music", {"folders": 12, "files": 340})])
        self.assertEqual(self.apps.act("slskd", "retry", number), {"said": "begun"})
        self.assertEqual(self.house.did("slskd"), [("POST", "/api/v0/transfers/downloads/stranger one", {}, [{"filename": "@@share\\music\\Some Band\\First Album\\04.flac", "size": 10 * made.MB}])])
        self.apps.act("slskd", "cancel", number)   # what is there already is left alone
        self.assertEqual([(a[0], a[1][-5:], a[2]) for a in self.house.did("slskd")[1:]], [("DELETE", f"/id-{n}", {"remove": "false"}) for n in (2, 3, 4)])
        self.refused("gone", "slskd", "cancel", "another")
        self.house.fails = {("slskd", "/api/v0/transfers/downloads/stranger one"): (500, b"User stranger one appears to be offline")}
        for song, state in zip(self.house.songs[1:], ("InProgress", "Queued, Remotely", "Completed, Errored")):
            song["state"] = state
        for what in ("retry", "cancel"):
            with self.assertRaises(Silent) as said:
                self.apps.act("slskd", what, number)
            self.assertEqual((said.exception.code, said.exception.detail), ("server_said", "User … appears to be offline"))
        self.house.fails = {("slskd", "/api/v0/transfers/downloads/stranger one/id-2"): (404, {})}   # it came to its end meanwhile
        self.assertEqual(self.apps.act("slskd", "cancel", number), {"said": ""})
        self.assertEqual([a[1][-5:] for a in self.house.did("slskd")[-2:]], ["/id-2", "/id-3"])
        self.house.fails = {}
        self.refused("confirm", "slskd", "disconnect")
        self.apps.act("slskd", "disconnect", confirm=True)
        board = self.apps.board("slskd", NOW)
        self.assertEqual((self.facts(board)["net"], [a["id"] for a in board["acts"]]), ("disconnected", ["connect"]))
        self.assertEqual([self.apps.act("slskd", what) for what in ("connect", "rescan")], [{"said": "begun"}] * 2)
        self.assertEqual(self.house.did("slskd")[-1][:2], ("PUT", "/api/v0/shares"))

    def test_jackett(self):
        self.assertEqual(self.facts(self.apps.board("jackett", NOW)), {"indexers": 3, "private": 2})
        self.assertEqual([(r["title"], r["sub"], self.facts(r)["privacy"]) for r in self.rows("jackett", "indexers").values()], [("Alpha", "alpha.example", "public"), ("Beta", "beta.example", "private"), ("Gamma", "gamma.example", "semi_private")])
        self.assertEqual(self.apps.act("jackett", "test", "alpha"), {"said": "works"})
        self.house.empties = ["beta"]
        with self.assertRaises(Silent) as said:
            self.apps.act("jackett", "test", "beta")
        self.assertEqual(said.exception.detail, "Jackett.Exception: … & more: no answer")
        rows = self.rows("jackett", "indexers")
        self.assertEqual([(rows[n]["state"] or {}).get("id") for n in ("alpha", "beta", "gamma")], ["works", "fails", None])
        self.assertEqual(self.facts(rows["alpha"])["found"], 2)
        self.refused("gone", "jackett", "test", "all/../x")
        self.house.fails = {("jackett", ""): (200, b'<?xml version="1.0"?><error code="100" description="Invalid API Key" />')}   # an older one says it without the status of an error
        self.assertEqual(apps.test("jackett", f"{self.url}/jackett", made.KEYS["jackett"])["code"], "key_refused")

    def test_plex_tells_only_of_the_libraries_that_were_chosen(self):
        rows = list(self.rows("plex", "playing").values())
        self.assertEqual([(r["title"], r["sub"], r["part"], r["state"]["id"], self.facts(r)) for r in rows], [("A Film", "2001", 25, "plays", {"minutes": 100}), ("", "", None, "paused", {})])
        self.assertEqual([(r["title"], self.facts(r)) for r in self.rows("plex", "libraries").values()], [("Films", {"films": 1234, "scanned": 1_767_600_000})])
        self.assertEqual(self.apps.act("plex", "scan", "1"), {"said": "begun"})
        self.refused("confirm", "plex", "tidy", "1")
        self.apps.act("plex", "tidy", "1", confirm=True)
        self.assertEqual([a[:2] for a in self.house.did("plex")], [("SCAN", "/library/sections/1/refresh"), ("PUT", "/library/sections/1/emptyTrash")])
        for what in ("scan", "tidy"):
            self.refused("gone", "plex", what, "2", confirm=True)
        self.desk.set_server("plex", f"{self.url}/plex", "", films=[])
        board = self.apps.board("plex", NOW)
        self.assertEqual(([r["title"] for part in board["lists"] for r in part["rows"]], self.facts(board)), (["", ""], {"playing": 2, "not_chosen": 2}))

    def test_plex_has_more_than_films(self):
        self.house.shelves = [{"key": "3", "title": "Shows", "type": "show"}, {"key": "4", "title": "Songs", "type": "artist"}]
        self.desk.set_server("plex", f"{self.url}/plex", "", films=["1"], more=["3", "4", "x", "4000000000"])
        self.assertEqual({k: self.desk.settings["servers"]["plex"][k] for k in ("films", "more")}, {"films": ["1"], "more": ["3", "4"]})
        self.assertEqual({r["title"]: {k: v for k, v in self.facts(r).items() if k != "scanned"} for r in self.rows("plex", "libraries").values()}, {"Films": {"films": 1234}, "Shows": {"series": 40, "episodes": 900}, "Songs": {"artists": 30, "albums": 200}})
        self.assertEqual(self.facts(self.apps.board("plex", NOW)), {"playing": 2, "films": 1234, "series": 40, "episodes": 900, "artists": 30, "albums": 200, "not_chosen": 1})
        self.assertEqual(self.apps.act("plex", "scan", "4"), {"said": "begun"})
        self.assertNotIn("Hidden Title", json.dumps(self.apps.board("plex", NOW)))
        self.assertEqual(self.desk.surroundings("kometa").get("PLEX_FILMS", "1"), "1")   # what works on films is told of those alone

    def test_transmission_is_what_the_desk_knows_of_it(self):
        board = self.apps.board("transmission", NOW)
        self.assertEqual((board["version"], self.facts(board)), ("4.1.0", {"down": 1000, "up": 2000, "loading": 1, "sharing": 7, "stopped": 1, "trouble": 2, "torrents": 9, "free": 3 * made.GB}))
        self.assertEqual([a for a in self.house.asked if a[0] == "transmission"], [])


if __name__ == "__main__":
    unittest.main()
