# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The torrents: how the desk speaks to Transmission, what it knows of them, and above all that nothing it can be asked for
stops, removes, moves, verifies or slows a torrent of a private tracker, or takes files from it."""
import base64
import copy
import gzip
import http.client
import io
import json
import os
import random
import tempfile
import threading
import time
import unittest
from unittest import mock

from mediacontrol import sections, torrents, wire
from mediacontrol.desk import Desk, Refused
from mediacontrol.torrents import Keeper, Transmission, site_of
from mediacontrol.wire import Silent
from tests import transmission
from tests.transmission import GB, KEY, OPEN, PRIVATE, torrent

NOW = 1_767_700_000
STOPPING = {"stop": None, "verify": None, "remove": {"files": False}, "move": {"folder": "/elsewhere", "data": True}, "priority": -1, "limits": {"up": 5}}   # what a guarded torrent is never given


class Place(unittest.TestCase):
    """A desk with a Transmission, which is asked through the network, or in a class that asks a lot at once."""
    network = True

    @classmethod
    def setUpClass(cls):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(place.cleanup)
        cls.desk = Desk(place.name)   # one for all of a class, since it takes its time to be made
        cls.plain = copy.deepcopy(cls.desk.settings)

    def setUp(self):
        self.now, self.house, self.url = NOW, transmission.House(), "http://127.0.0.1:9091"
        if self.network:
            self.url = self.start(self.house)
        else:
            near = mock.patch.object(Transmission, "ask", lambda server, call, body, timeout, order: self.house.ask(body))
            near.start()
            self.addCleanup(near.stop)
        self.desk.clock, self.desk.settings = lambda: self.now, copy.deepcopy(self.plain)
        self.desk.set_server("transmission", self.url, transmission.PASSWORD, user=transmission.USER)
        self.keeper = Keeper(self.desk, Refused)

    def start(self, house):
        server, url = transmission.start(house)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return url

    def rows(self):
        return {r["id"]: r for r in self.keeper.all(self.now).values()}

    def refused(self, code, act, *args, **more):
        with self.assertRaises((Refused, Silent)) as said:
            act(*args, **more)
        self.assertEqual(said.exception.code, code)
        return said.exception.detail

    def why(self, answer):
        return {k["id"]: k["why"] for k in answer["kept"]}


class Line(Place):
    network = False

    def test_the_speeds_of_the_last_ten_minutes(self):
        self.house.torrents[2].update(rateDownload=5 * 10**6)
        for _ in range(30):
            self.keeper.sample()
            self.now += 30
        line = self.keeper.drawn()
        self.assertEqual((len(line), line[0][0], line[-1][0]), (20, 600, 30))
        self.assertEqual(self.keeper.speeds(), {"down": line[-1][1], "up": line[-1][2]})
        self.now += 61
        self.assertIsNone(self.keeper.speeds())
        self.assertEqual(self.keeper.pulse([2])["line"][-1][0], 0)
        for _ in range(5):   # the page asks more often than the line needs
            self.now += 2
            self.keeper.pulse([2])
        self.assertEqual([at for at, _, _ in self.keeper.drawn()][-2:], [10, 2])

    def test_one_that_is_away_is_told_and_left_alone_for_a_while(self):
        self.keeper.sample()
        with mock.patch.object(Transmission, "ask", side_effect=Silent("server_silent", "Transmission")) as asked:
            for seconds in (30, 30, 1, 30):
                self.now += seconds
                self.keeper.sample()
            self.assertEqual(asked.call_count, 2)
            self.assertEqual((self.keeper.rest, self.keeper.silent), (0, ""))   # a page that is opened asks for itself
            asked.side_effect = Silent("key_refused", "Transmission")
            self.now += 61
            for _ in range(20):
                self.keeper.sample()
                self.now += 60
            self.assertEqual(asked.call_count, 3)
        self.keeper.anew()
        self.keeper.sample()
        self.assertEqual(len(self.keeper.drawn()), 1)

    def test_nobody_disturbs_a_large_question(self):
        self.keeper._server().at = [{}]
        self.keeper.sample()
        self.assertEqual((self.house.asked, self.keeper.drawn()), ([], []))

    def test_the_hours_that_a_tracker_asks_for(self):
        site = site_of(PRIVATE)
        self.desk.settings["share_hours"] = {site: 72}
        rows = {r["id"]: r for r in self.keeper.page(self.now)["rows"]}
        self.assertEqual({r["asks"] for r in rows.values() if r["site"] == site}, {72})
        self.assertEqual({r["asks"] for r in rows.values() if r["site"] != site}, {0})
        self.assertEqual({r["shared"] for r in rows.values()}, {7200})
        self.assertEqual(self.keeper.one(next(n for n, r in rows.items() if r["site"] == site))["asks"], 72)

    def test_what_is_still_to_come(self):
        rows = self.rows().values()
        wished = sum(r["left"] for r in rows if r["state"] != "stopped")
        self.assertGreater(wished, 0)
        self.assertEqual(self.keeper.page(self.now)["to_come"], wished)


class Small(unittest.TestCase):
    def test_the_site_of_a_tracker(self):
        for host, site in (("tracker.example.org", "example.org"), ("announce.site.co.uk", "site.co.uk"), ("Tracker.EXAMPLE.org.", "example.org"), ("tracker.example.org:2710", "example.org"), ("192.0.2.7:80", "192.0.2.7"), ("[2001:db8::1]:80", "2001:db8::1"),
                           ("example.org", "example.org"), ("co.uk", "co.uk"), ("a.b.site.eu.org", "site.eu.org"), (f"https://{PRIVATE}:443/{KEY}/announce", "example.org"), ("udp://user:word@t.example.net:1/x?y=1", "example.net"), ("localhost", "localhost"), ("", ""),
                           ("tracker.b\u00fccher.example", "xn--bcher-kva.example"), ("tracker.xn--bcher-kva.example", "xn--bcher-kva.example")):
            self.assertEqual(site_of(host), site, host)

    def test_two_ways_to_write_one_place(self):
        for one, other in ((("/d", "Film"), ("/d/", "Film")), (("/d", "Film"), ("//d/x//../.", "film")), (("/d", "Caf\u00e9"), ("/d", "Cafe\u0301")), (("C:\\d", "Film"), ("c:/d", "Film"))):
            self.assertEqual(torrents.place(*one), torrents.place(*other))
        self.assertNotEqual(torrents.place("/d", "Film"), torrents.place("/d", "Film 2"))

    def test_no_key_in_what_is_said(self):
        for text, wished in ((f"see https://t.example.org/{KEY}/announce now", "see … now"), (f"unknown passkey {KEY}!", "unknown passkey …!"), (f"t.example.org:443/{KEY}/announce", "t.example.org:443/…/announce"), ("x" * 190 + " " + KEY, "… …"),
                             ("Unregistered torrent", "Unregistered torrent"), (None, "")):
            self.assertEqual(torrents.said(text), wished)

    def test_the_page_of_a_torrent(self):
        for comment, page in (("https://example.org/torrents/12", "https://example.org/torrents/12"), ("From http://example.org/a-long-name-of-a-film-2010. Enjoy", "http://example.org/a-long-name-of-a-film-2010"), (f"https://example.org/{KEY}/12", ""),
                              ("https://example.org/t?id=1", ""), ("https://user:word@example.org/1", ""), ("javascript:alert(1)", ""), ("", ""), (None, ""),
                              ("https://example.org/t/aB3dE9_xY-", ""), ("https://example.org/t/%2561%2562x", ""), ("http://nas.local/1", ""), ("https://example.org/rss/short or https://example.org/torrents/3", "https://example.org/torrents/3")):
            self.assertEqual(torrents.page_in(comment), page)

    def test_the_address(self):
        for url, wished in (("http://nas:9091", "/transmission/rpc"), ("http://nas:9091/", "/transmission/rpc"), ("http://nas:9091/transmission", "/transmission/rpc"), ("http://nas:9091/transmission/web/", "/transmission/rpc"), ("http://nas:9091/transmission/web/index.html#x", "/transmission/rpc"),
                            ("http://nas:9091/transmission/rpc", "/transmission/rpc"), ("http://nas:9091/other/rpc", "/other/rpc"), ("http://nas:9091/web/transmission/rpc", "/web/transmission/rpc"), ("http://nas:9091/t/web", "/t/rpc")):
            self.assertEqual(Transmission(url).url, "http://nas:9091" + wished, url)


class Speaking(Place):
    def test_the_word_of_the_session(self):
        server = Transmission(self.url, transmission.USER, transmission.PASSWORD)
        self.assertEqual(server.call("session-get", {"fields": ["version"]}), {"version": "4.1.0 (0123456789)"})
        self.house.word = "another-word"   # as after an hour
        server.call("torrent-stop", {"ids": [2]})
        self.assertEqual(self.house.changes(), [("torrent-stop", {"ids": [2]})])   # it was asked twice and done once

    def test_a_long_answer_comes_packed(self):
        """A busy Transmission needs a minute for what it could send in some seconds."""
        for n in range(100, 400):
            self.house.torrents[n] = torrent(n, f"Film.{n}")
        self.assertEqual(len(Transmission(self.url, transmission.USER, transmission.PASSWORD).call("torrent-get", {"fields": ["name"]})["torrents"]), len(self.house.torrents))
        self.assertEqual(self.house.packed, 1)

    def test_a_packed_answer_to_its_end(self):
        def answer(data, **headers):
            came = io.BytesIO(data)
            came.headers = {"Content-Encoding": "gzip", **headers}
            return came
        text = b"0123456789" * 1000
        packed = gzip.compress(text)
        self.assertEqual(wire.whole(answer(packed), 5), text)
        self.assertEqual(wire.whole(answer(packed, **{"Content-Encoding": "identity"}), 5), packed)
        self.assertEqual(len(wire.whole(answer(packed), 5, 500)), 500)   # a small answer can open to one without an end
        for bad in (packed[:-20], packed[:12], b"no gzip at all", b""):
            with self.assertRaises(http.client.HTTPException, msg=bad):
                wire.whole(answer(bad), 5)

    def test_whether_it_answers(self):
        login = transmission.USER, transmission.PASSWORD
        for url, user, word, code in ((self.url, *login, "ok"), (self.url + "/transmission/web/", *login, "ok"), (self.url, "", "", "key_refused"), (self.url, "desk", "wrong", "key_refused"), (self.url + "/moved/rpc", *login, "redirects"), (self.url + "/else", *login, "not_this_server"),
                                      ("http://127.0.0.1:0", *login, "no_answer"), ("ftp://127.0.0.1", *login, "not_this_server")):
            self.assertEqual(torrents.test(url, user, word)["code"], code, url)
        self.assertEqual(torrents.test(self.url, *login), {"code": "ok", "detail": "4.1.0"})
        with mock.patch.object(Transmission, "ask", return_value={"hello": 1}):
            self.assertNotEqual(torrents.test(self.url, *login)["code"], "ok")

    def test_one_that_lets_only_others_in(self):
        for self.house.mute in (403, 421):   # its lists of addresses and of names
            self.refused("not_let_in", self.keeper.act, "start", [2])
            self.assertEqual(torrents.test(self.url, transmission.USER, transmission.PASSWORD), {"code": "key_refused", "detail": str(self.house.mute)})

    def test_what_it_says_comes_without_addresses(self):
        self.house.says = f"could not open https://{PRIVATE}/{KEY}/file"
        self.assertEqual(self.refused("server_said", self.keeper.act, "start", [2]), "could not open …")

    def test_without_a_transmission(self):
        self.desk.set_server("transmission", "", "")
        self.assertEqual((self.keeper.ready(), self.keeper.all(NOW), self.keeper.of("AB"), self.keeper.page(NOW)["count"]), (False, {}, None, 0))
        for act, args in ((self.keeper.act, ("stop", [2])), (self.keeper.pulse, ([2],)), (self.keeper.one, (2,)), (self.keeper.session, ()), (self.keeper.add, ({"link": "http://example.org/1"}, NOW))):
            self.refused("setup", act, *args)
        self.assertEqual(self.house.asked, [])


class Reading(Place):
    def test_a_name_with_bytes_that_are_no_letters(self):
        """A file that somebody named in an old writing. Transmission hands its bytes on as they are, and the answer that has it is that of many others as well."""
        self.house.torrents[1]["name"] = "Caf\udce9 \U0001f480 2010"
        self.house.torrents[1]["files"][0]["name"] = "Caf\udce9/na\u00efve.mkv"
        self.assertEqual(self.rows()[1]["name"], "Caf\ufffd \U0001f480 2010")
        self.assertEqual(len(self.rows()), len(self.house.torrents))
        told = self.keeper._server().call("torrent-get", {"fields": ["id", "files"]})["torrents"]
        self.assertEqual(next(t["files"][0]["name"] for t in told if t["id"] == 1), "Caf\ufffd/na\u00efve.mkv")

    def test_a_row(self):
        rows = self.rows()
        self.assertEqual(len(rows), 10)
        one = rows[3]
        self.assertEqual((one["state"], one["part"], one["left"], one["down"], one["eta"], one["site"], one["private"], one["guarded"], one["done"]), ("loading", 50, 4 * GB, 5_000_000, 900, "example.com", False, False, 0))
        self.assertEqual((rows[1]["site"], rows[1]["guarded"], rows[1]["eta"], rows[1]["hash"], rows[10]["site"], rows[10]["sites"]), ("example.org", True, None, "01" * 20, "", []))
        self.assertEqual(self.keeper.of("0a" * 20)["id"], 10)
        self.assertEqual(rows[9]["error"], "No data found at … for …")

    def test_no_key_leaves_the_desk(self):
        out = [self.keeper.all(NOW), self.keeper.page(NOW), self.keeper.pulse(list(range(1, 11))), self.keeper.session(), *map(self.keeper.one, range(1, 11)), self.keeper.act("stop", [1, 2, 9])]
        text = json.dumps(out)
        for word in (KEY, "announce", "203.0.113.9", "lists.example.org", "done.sh"):
            self.assertNotIn(word, text)
        self.assertNotIn("script-torrent-done-filename", json.dumps(self.house.asked))   # it is not even asked for

    def test_it_is_read_once_a_minute(self):
        self.rows()
        self.now += 59
        self.keeper.page(self.now)
        self.assertEqual(len(self.house.asked), 1)
        self.now += 1
        self.keeper.page(self.now)
        self.assertEqual(len(self.house.asked), 2)

    def test_seen_goes_up_with_something_new(self):
        self.rows()
        seen = self.keeper.seen
        self.now += 60
        self.rows()
        self.assertEqual(self.keeper.seen, seen)
        self.house.torrents[2]["name"] = "Another"
        self.now += 60
        self.rows()
        self.assertEqual(self.keeper.seen, seen + 1)

    def test_one_that_is_silent_keeps_its_rows_and_is_left_alone(self):
        rows = self.rows()
        self.house.mute = 500
        self.now += 60
        with mock.patch.object(Transmission, "call", side_effect=Silent("server_silent", "Transmission")) as asked:
            self.assertEqual((self.rows(), self.keeper.silent, self.keeper.page(self.now)["silent"]), (rows, "server_silent", "server_silent"))
            self.now += 59
            self.keeper.all(self.now, 0)
            self.refused("server_silent", self.keeper.pulse, [1])
            self.assertEqual(asked.call_count, 1)
        self.house.mute = 0
        self.now += 1
        self.rows()
        self.assertEqual(self.keeper.silent, "")
        self.assertEqual(self.keeper.pulse([1])["rows"][0]["id"], 1)

    def test_one_that_is_slow_and_was_away_is_read_again_soon(self):
        self.rows()
        self.keeper.took = 60
        self.now += torrents.REST
        with mock.patch.object(Transmission, "call", side_effect=Silent("server_slow", "Transmission")):
            self.rows()
        self.assertEqual(self.keeper.silent, "server_slow")
        self.now += torrents.QUIET
        self.assertEqual((len(self.rows()), self.keeper.silent), (10, ""))

    def test_what_moves_is_not_asked_for_beside_a_long_question(self):
        self.rows()
        self.keeper.server.at = [{}]
        asked = len(self.house.asked)
        self.assertEqual((self.keeper.pulse([1]), len(self.house.asked)), ({"busy": True}, asked))

    def test_an_answer_ends_what_was_said_of_its_silence(self):
        self.rows()
        self.keeper.silent = "server_slow"
        self.keeper.pulse([1])
        self.assertEqual(self.keeper.silent, "")

    def test_one_that_never_answers_keeps_a_page_waiting_for_a_moment(self):
        self.house.hold = threading.Event()
        self.addCleanup(self.house.hold.set)
        with mock.patch("mediacontrol.torrents.MOMENT", .1):
            began = time.monotonic()
            self.assertEqual((self.rows(), self.keeper.taken), ({}, 0))
            self.assertLess(time.monotonic() - began, 2)

    def test_when_no_thread_is_to_be_had(self):
        with mock.patch.object(threading.Thread, "start", side_effect=RuntimeError("can't start new thread")):
            self.assertRaises(RuntimeError, self.keeper.all, NOW)
        self.assertEqual(len(self.rows()), 10)   # and it is not waited for ever after

    def test_an_address_that_is_changed_during_an_act(self):
        """What the old one says of its torrents afterwards is nothing the new one has."""
        real = Transmission.call

        def call(server, method, *args):
            answer = real(server, method, *args)
            if method == "torrent-stop":
                self.keeper.anew()
            return answer
        with mock.patch.object(Transmission, "call", call):
            self.assertEqual(self.keeper.act("stop", [2])["done"], 1)
        self.assertEqual(self.keeper.rows, {})

    def test_another_address(self):
        """What the old one still answers is not taken for what the new one has."""
        self.house.hold = threading.Event()
        with mock.patch("mediacontrol.torrents.MOMENT", .05):
            self.rows()
            late, other = self.keeper.asking, transmission.House([torrent(77, "Other")])
        self.desk.set_server("transmission", self.start(other), transmission.PASSWORD, user=transmission.USER)
        self.keeper.anew()
        self.assertEqual(list(self.rows()), [77])
        self.house.hold.set()
        late.join(5)
        self.assertEqual(list(self.rows()), [77])

    def test_what_was_read_before_a_change_does_not_undo_it(self):
        self.rows()
        self.now += 60
        real, change = Transmission.call, threading.Event()

        def slow(server, method, arguments=None, timeout=60):
            answer = real(server, method, arguments, timeout)
            if threading.current_thread() is self.keeper.asking:
                change.wait(5)
            return answer
        with mock.patch.object(Transmission, "call", slow), mock.patch("mediacontrol.torrents.MOMENT", .05):
            self.rows()
            reading = self.keeper.asking
            self.keeper.act("remove", [2], {"files": True}, True)
            change.set()
            reading.join(5)
            self.assertNotIn(2, self.rows())
        self.assertEqual(sorted(self.rows()), [1, *range(3, 11)])

    def test_the_page(self):
        page = self.keeper.page(NOW, sort="name", back=False)
        self.assertEqual([r["id"] for r in page["rows"]], [9, 5, 2, 1, 4, 3, 10, 6, 7, 8])
        self.assertEqual(page["states"], {"all": 10, "loading": 1, "sharing": 7, "waits": 0, "stopped": 2, "checking": 0, "trouble": 1, "active": 1})
        self.assertEqual((page["sites"], page["labels"], page["taken"], page["silent"]), ([["example.com", 6, False], ["example.org", 2, True], ["example.net", 1, False], ["", 1, False]], [["music", 1]], NOW, ""))
        for given, ids in (({"state": "stopped"}, [9, 8]), ({"state": "trouble"}, [9]), ({"state": "active"}, [3]), ({"site": "example.org"}, [6, 1]), ({"site": "-"}, [10]), ({"label": "music"}, [7]), ({"words": "FILM 2010"}, [4, 1]), ({"state": "all", "site": "example.net"}, [8]), ({"words": "nothing"}, [])):
            page = self.keeper.page(NOW, **given)
            self.assertEqual(([r["id"] for r in page["rows"]], page["count"], page["size"], page["states"]["all"]), (ids, len(ids), len(ids) * 8 * GB, 10), given)
        for sort in (*torrents.SORTS, "nonsense"):
            self.assertEqual(self.keeper.page(NOW, sort=sort)["count"], 10)
        self.assertEqual([(p["start"], [r["id"] for r in p["rows"]]) for p in (self.keeper.page(NOW, start=s, many=4) for s in (4, 8, 12))], [(4, [6, 5, 4, 3]), (8, [2, 1]), (0, [10, 9, 8, 7])])

    def test_what_is_not_shown(self):
        self.desk.settings["veil"] = ["Music", "/downloads/pack/"]
        page = self.keeper.page(NOW)
        self.assertEqual((page["veiled"], page["count"], page["states"]["all"], page["labels"], self.keeper.folders()), (3, 7, 7, [], ["/downloads"]))
        self.assertFalse({5, 6, 7} & {r["id"] for r in page["rows"]})
        self.assertEqual(len(self.keeper.all(NOW)), 10)   # the guard still knows of them
        self.assertEqual(self.keeper.guarded_sites(NOW), [["example.org", 2]])

    def test_what_moves(self):
        self.assertEqual(self.keeper.pulse([3, 1])["rows"], [])   # music is switched off, and nobody knows yet what these are
        self.desk.settings["sections"] = dict.fromkeys(sections.NAMES, True)
        now = self.keeper.pulse([3, 1])
        self.assertEqual((sorted(r["id"] for r in now["rows"]), now["down"], now["up"], now["free"], now["slow"]), ([1, 3], 5_000_000, 0, 900 * GB, False))
        self.assertLess(len(now["rows"][0]), 19)
        self.assertEqual(self.keeper.pulse([])["rows"], [])
        self.assertTrue(all(a.get("ids") for m, a in self.house.calls("torrent-get")))   # without ids it would tell of all
        self.keeper.pulse([1])
        self.assertEqual(len(self.house.calls("free-space")), 1)
        self.keeper.pulse(range(1, 300))
        self.assertEqual(len(self.house.calls("torrent-get")[-1][1]["ids"]), 100)

    def test_everything_about_one(self):
        self.house.torrents[2].update({"seedRatioMode": 1, "uploadLimited": True})
        one = self.keeper.one(2)
        self.assertEqual((one["name"], one["comment_page"], one["pieces"], one["secs"], one["limits"], one["have"]), ("Free.Film.2011", f"https://{OPEN}/torrents/2", [800, 2**20], {"loading": 600, "sharing": 7200}, {"down": None, "up": 100, "ratio": 2.0, "idle": None, "peers": 50}, 8 * GB))
        self.assertEqual(one["file_rows"][1], {"n": 1, "name": "Free.Film.2011/film.nfo", "size": 1000, "have": 1000, "wanted": True, "priority": 0})
        self.assertEqual((one["tracker_rows"][0]["site"], one["tracker_rows"][0]["seeds"], one["tracker_rows"][0]["said"], one["peer_rows"]), ("example.com", 12, "Success", [{"client": "Other 1.0", "flags": "TUE", "part": 50, "down": 0, "up": 2000, "secure": True}]))
        for number in (99, 0, -1):
            self.refused("gone", self.keeper.one, number)


class Guard(Place):
    """Whatever is asked: the guarded ones are 1 and 6. 4 has the data of 1, and 5 lies inside of 6."""
    network = False

    def untouched(self, *ids):
        """These are as they were, and no change was even asked for them: neither by their number or hash nor by leaving `ids` out."""
        for number in ids:
            self.assertEqual(self.house.torrents.get(number), self.before[number])
        for method, given in self.house.changes():
            if method != "session-set":
                self.assertTrue(given.get("ids"), method)
                self.assertFalse(set(given["ids"]) & ({*ids} | {self.before[i]["hashString"] for i in ids}), method)

    def setUp(self):
        super().setUp()
        self.before = copy.deepcopy(self.house.torrents)

    def test_a_guarded_one_is_left_alone(self):
        for what, value in STOPPING.items():
            for ids in ([1], [6], [1, 6]):
                answer = self.keeper.act(what, ids, value, True)
                self.assertEqual((answer["done"], self.why(answer)), (0, dict.fromkeys(ids, "guarded")), what)
        self.assertEqual(self.keeper.act("remove", [1], {"files": True}, True)["kept"], [{"id": 1, "name": "Kept.Film.2010", "why": "guarded"}])
        self.assertEqual(self.why(self.keeper.act("files", [1], {"unwanted": [0]})), {1: "guarded"})
        self.assertEqual(self.why(self.keeper.act("files", [1], {"wanted": [1], "unwanted": [0]})), {1: "guarded"})
        self.assertEqual(self.house.changes(), [])   # when nothing is left there is no call, which would be one about all torrents

    def test_among_others_it_is_left_out(self):
        for what, value in STOPPING.items():
            self.house.torrents = copy.deepcopy(self.before)
            answer = self.keeper.act(what, [2, 1, 3, 6, 4, 5, 2, 99], value, True)
            self.assertEqual((answer["done"], self.why(answer)), (2, {1: "guarded", 6: "guarded", 4: "shared_guarded", 5: "shared_guarded", 99: "gone"}), what)
            self.untouched(1, 4, 5, 6)
            self.assertNotEqual((self.house.torrents.get(2), self.house.torrents.get(3)), (self.before[2], self.before[3]), what)

    def test_all_that_are_there_at_once(self):
        answer = self.keeper.act("remove", list(range(1, 11)), {"files": True}, True)
        self.assertEqual((answer["done"], sorted(self.house.torrents)), (6, [1, 4, 5, 6]))
        self.untouched(1, 4, 5, 6)

    def test_the_same_data_written_in_another_way(self):
        for number, (folder, name) in enumerate((("/downloads/", "Kept.Film.2010"), ("/downloads/x/..", "kept.film.2010"), ("//downloads", "Kept.Film.2010/film.mkv"), ("/", "downloads"), ("/downloads/Pack/deep/er", "Thing"), ("\\downloads\\", "PACK")), 20):
            self.house.torrents[number] = torrent(number, name, folder=folder)
            self.before[number] = copy.deepcopy(self.house.torrents[number])
            for what, value in (*STOPPING.items(), ("remove", {"files": True})):
                self.assertEqual(self.why(self.keeper.act(what, [number], value, True)), {number: "shared_guarded"}, (folder, name, what))
            self.assertEqual(self.why(self.keeper.act("files", [number], {"unwanted": [0]})), {number: "shared_guarded"})
        self.assertEqual(self.house.changes(), [])

    def test_a_name_that_only_begins_the_same_is_another(self):
        self.house.torrents[20] = torrent(20, "Kept.Film.2010.Part.2")
        self.assertEqual(self.keeper.act("remove", [20], {"files": True}, True), {"done": 1, "kept": []})

    def test_two_of_one_name_that_are_still_loading(self):
        """Both may lie in the folder for what is not complete, wherever they go afterwards."""
        self.house.torrents.update({20: torrent(20, "New.Film", PRIVATE, "/a", True, left=GB, status=4), 21: torrent(21, "New.Film", folder="/b", left=GB, status=4), 22: torrent(22, "New.Film", folder="/c")})
        self.assertEqual(self.why(self.keeper.act("remove", [21, 22], {"files": True}, True)), {21: "shared_guarded"})

    def test_it_is_looked_at_right_before(self):
        """A torrent that became a private one after the page was read."""
        self.rows()
        self.house.torrents[2]["isPrivate"] = True
        self.house.torrents[20] = torrent(20, "Loading.Film.2012", PRIVATE, private=True)
        answer = self.keeper.act("remove", [2, 3], {"files": True}, True)
        self.assertEqual((answer["done"], self.why(answer), self.house.changes()), (0, {2: "guarded", 3: "shared_guarded"}, []))

    def test_when_it_cannot_be_looked_at_nothing_is_done(self):
        self.rows()
        self.house.mute = 500
        self.refused("server_said", self.keeper.act, "stop", [2])
        self.assertEqual(self.house.changes(), [])

    def test_the_numbers_of_another_run(self):
        """Transmission was started again, and has given the numbers anew."""
        self.rows()
        self.house.torrents = {2: torrent(3, "Loading.Film.2012") | {"id": 2}, 3: torrent(2, "Free.Film.2011") | {"id": 3}, 7: self.house.torrents[7]}
        answer = self.keeper.act("remove", [2, 7, 10], {"files": True}, True)
        self.assertEqual((answer["done"], [(k["id"], k["name"], k["why"]) for k in answer["kept"]]), (1, [(2, "Free.Film.2011", "gone"), (10, "Lonely.2016", "gone")]))
        self.assertEqual(self.house.changes(), [("torrent-remove", {"ids": ["07" * 20], "delete-local-data": True})])   # by the hash, which stays
        self.assertEqual(self.rows()[2]["name"], "Loading.Film.2012")

    def test_a_page_that_is_older_than_what_is_known(self):
        """Transmission was started again, and somebody else has looked since. By their hashes it is still those that were meant."""
        meant = [self.rows()[n]["hash"] for n in (1, 2)]
        self.house.torrents = {1: torrent(3, "Loading.Film.2012") | {"id": 1}, 2: torrent(1, "Kept.Film.2010", PRIVATE, private=True) | {"id": 2}, 3: torrent(2, "Free.Film.2011") | {"id": 3}}
        self.now += 60
        self.rows()
        answer = self.keeper.act("remove", [*meant, meant[1].lower(), 3, "0a" * 20], {"files": True}, True)
        self.assertEqual(answer, {"done": 1, "kept": [{"id": 2, "name": "Kept.Film.2010", "why": "guarded"}, {"id": "0A" * 20, "name": "", "why": "gone"}]})
        self.assertEqual(self.house.changes(), [("torrent-remove", {"ids": ["02" * 20], "delete-local-data": True})])
        self.assertEqual(self.keeper.act("labels", ["03" * 20], ["a"]), {"done": 1, "kept": []})
        self.assertEqual(self.rows()[1]["labels"], ["a"])

    def test_what_is_guarded_can_be_chosen(self):
        self.rows()
        guard = self.desk.settings["guard"]
        guard["more"] = ["Tracker.Example.com:443"]
        self.assertEqual({r["id"] for r in self.rows().values() if r["guarded"]}, {1, 2, 3, 4, 5, 6, 7, 9})   # at once, without another reading
        self.assertEqual(self.why(self.keeper.act("stop", [2, 8])), {2: "guarded", 8: "shared_guarded"})
        guard["free"] = ["https://private.example.org/announce"]
        self.assertFalse(self.rows()[1]["guarded"])
        guard["free"].append("example.com")
        self.assertEqual([r["id"] for r in self.rows().values() if r["guarded"]], [])   # free is stronger than guarded
        self.assertEqual(self.keeper.act("stop", [1, 2])["done"], 2)
        self.assertEqual(len(self.house.calls("torrent-get")), 4)   # one reading, then for each act one before; and one after what was changed

    def test_a_free_tracker_beside_another_one_frees_nothing(self):
        self.desk.settings["guard"] = {"more": ["second.example.net"], "free": ["example.org"]}
        self.house.torrents.update({20: torrent(20, "A", [PRIVATE, "other.example.edu"], private=True), 21: torrent(21, "B", [PRIVATE, "t.example.net"]), 22: torrent(22, "C", (), private=True), 23: torrent(23, "D", [PRIVATE], private=True)})
        self.assertEqual(self.why(self.keeper.act("stop", [20, 21, 22, 23])), dict.fromkeys((20, 21, 22), "guarded"))

    def test_when_it_is_not_said_whether_one_is_private(self):
        del self.house.torrents[2]["isPrivate"]
        self.assertEqual(self.why(self.keeper.act("stop", [2])), {2: "guarded"})

    def test_nothing_is_put_on_the_data_of_a_guarded_one(self):
        self.house.torrents.update({20: torrent(20, "Kept.Film.2010", folder="/a"), 21: torrent(21, "film.mkv", folder="/a"), 22: torrent(22, "Free.Film.2011", folder="/a"), 23: torrent(23, "Alone", folder="/a"), 24: torrent(24, "Same", folder="/a"), 25: torrent(25, "Same", folder="/b")})
        for data in (True, False):
            self.assertEqual(self.why(self.keeper.act("move", [20], {"folder": "/downloads", "data": data})), {20: "shared_guarded"})
            self.assertEqual(self.why(self.keeper.act("move", [21], {"folder": "/downloads/Kept.Film.2010/", "data": data})), {21: "shared_guarded"})
        self.assertEqual(self.house.changes(), [])
        answer = self.keeper.act("move", [22, 23, 24, 25], {"folder": "/downloads", "data": True})   # nor on that of any other one
        self.assertEqual((answer["done"], self.why(answer)), (2, {22: "shared", 25: "shared"}))
        self.assertEqual(self.house.changes(), [("torrent-set-location", {"ids": ["17" * 20, "18" * 20], "location": "/downloads", "move": True})])

    def test_nothing_is_put_on_what_a_guarded_one_still_loads(self):
        """The folder it goes to may be the one for what is not complete."""
        self.house.torrents.update({20: torrent(20, "New.Film", PRIVATE, "/a", True, left=GB, status=4), 21: torrent(21, "New.Film", folder="/b")})
        self.assertEqual(self.why(self.keeper.act("move", [21], {"folder": "/downloads/incomplete", "data": True})), {21: "shared_guarded"})
        self.assertEqual(self.keeper.act("remove", [21], {"files": True}, True)["done"], 1)

    def test_nothing_is_put_over_a_file_that_is_there(self):
        """Transmission writes over it without a word. What lies in the box of one that stays for this stays as well."""
        with tempfile.TemporaryDirectory() as films:
            self.desk.settings["folders"] = [["/films", films.replace(os.sep, "/")]]
            for name in ("Free.Film.2011", "Box"):
                os.mkdir(os.path.join(films, name))
            self.house.torrents.update({20: torrent(20, "Box", folder="/c"), 21: torrent(21, "Inside", folder="/c/Box")})
            answer = self.keeper.act("move", [2, 3, 20, 21], {"folder": "/films/", "data": True})
            self.assertEqual((answer["done"], self.why(answer)), (1, {2: "name_taken", 20: "name_taken", 21: "shared"}))
            self.assertEqual([a["ids"] for _, a in self.house.changes()], [["03" * 20]])
            self.assertEqual(self.keeper.act("move", [2], {"folder": "/films", "data": False}), {"done": 1, "kept": []})   # it is told that they are its own
            self.assertEqual(self.keeper.act("move", [2], {"folder": "/films", "data": True}), {"done": 1, "kept": []})   # where it is already

    def test_a_folder_the_desk_may_not_look_into(self):
        """Transmission is asked then. It knows how much room there is only where something is."""
        self.assertEqual(self.keeper.act("move", [2], {"folder": "/films", "data": True}), {"done": 1, "kept": []})
        self.house.there.add("/films/Loading.Film.2012")
        self.assertEqual(self.why(self.keeper.act("move", [3], {"folder": "/films", "data": True})), {3: "name_taken"})
        with tempfile.TemporaryDirectory() as films, mock.patch("os.lstat", side_effect=PermissionError(13, "Permission denied")):
            self.desk.settings["folders"] = [["/films", films.replace(os.sep, "/")]]
            self.house.there.add("/films/Lonely.2016")
            self.assertEqual(self.why(self.keeper.act("move", [7, 8, 10], {"folder": "/films", "data": True})), {10: "name_taken"})

    def test_what_the_library_lives_from(self):
        """A film of the library lives in 21, which lies inside of 20 and beside 22."""
        self.house.torrents.update({20: torrent(20, "Box", folder="/c"), 21: torrent(21, "Y", folder="/c/Box"), 22: torrent(22, "X", folder="/c/Box"), 23: torrent(23, "Else", folder="/c")})
        asked = []

        def living(desk, places):
            asked.append(places)
            return {n: "in_library" for n in places if n in (20, 21)}
        with mock.patch("mediacontrol.stuck.living", living):
            for what, value in (("remove", {"files": True}), ("move", {"folder": "/b", "data": True})):
                self.assertEqual(self.why(self.keeper.act(what, [1, 20, 21, 22], value, True)), {1: "guarded", 20: "in_library", 21: "in_library", 22: "shared"}, what)
            self.assertEqual(asked[0], {20: "/c/Box", 21: "/c/Box/Y", 22: "/c/Box/X"})
            self.assertEqual((self.keeper.act("move", [21], {"folder": "/b", "data": False})["done"], self.keeper.act("remove", [20], {"files": False})["done"], len(asked)), (1, 1, 2))

    def test_one_that_would_write_over_a_guarded_one_is_not_started(self):
        """31 brings something else, 32 is the same copy, 33 is guarded itself."""
        self.house.torrents.update({31: torrent(31, "Kept.Film.2010", status=0, left=3 * GB), 32: torrent(32, "Kept.Film.2010", status=0), 33: torrent(33, "Kept.Film.2010", PRIVATE, private=True, status=0, left=GB)})
        for what in ("start", "start_now"):
            self.assertEqual(self.why(self.keeper.act(what, [9, 31, 32, 33])), {31: "shared_guarded"})
        self.assertEqual(self.house.torrents[31]["status"], 0)
        self.assertEqual(self.keeper.act("verify", [31]), {"done": 1, "kept": []})   # it is only read, and may be the same copy after all
        self.house.torrents[31]["status"] = 4   # somebody started it in another program: it may be stopped, but not be looked through, since it would go on writing
        self.assertEqual(self.why(self.keeper.act("verify", [31])), {31: "shared_guarded"})
        self.assertEqual((self.keeper.act("stop", [31]), self.why(self.keeper.act("stop", [32]))), ({"done": 1, "kept": []}, {32: "shared_guarded"}))

    def test_files_that_another_one_shares(self):
        self.assertEqual(self.why(self.keeper.act("remove", [7], {"files": True}, True)), {7: "shared"})
        self.assertEqual(self.why(self.keeper.act("move", [7], {"folder": "/b", "data": True})), {7: "shared"})
        self.assertEqual(self.keeper.act("move", [7, 8], {"folder": "/b", "data": True}), {"done": 2, "kept": []})
        self.assertEqual(self.keeper.act("remove", [7, 8], {"files": True}, True), {"done": 2, "kept": []})
        # 21 lies around 20 and 22. When 22 stays, so does 21, and then 20.
        self.house.torrents.update({20: torrent(20, "X", folder="/c/Box"), 21: torrent(21, "Box", folder="/c"), 22: torrent(22, "Y", folder="/c/Box")})
        self.assertEqual(self.why(self.keeper.act("remove", [20, 21], {"files": True}, True)), {20: "shared", 21: "shared"})
        self.assertEqual(self.keeper.act("remove", [20], {"files": False})["done"], 1)   # out of the list alone hurts nobody

    def test_what_does_no_harm_is_done_for_a_guarded_one_too(self):
        for what, value, given in (("labels", ["a", " b ", "a"], {"labels": ["a", "b"]}), ("start", None, {}), ("start_now", None, {}), ("announce", None, {}), ("top", None, {}), ("up", None, {}), ("down", None, {}), ("bottom", None, {}), ("priority", 1, {"bandwidthPriority": 1}),
                                   ("priority", 0, {"bandwidthPriority": 0}), ("in_order", True, {"sequential_download": True}), ("limits", {"down": 700}, {"downloadLimited": True, "downloadLimit": 700}), ("limits", {"ratio": "none"}, {"seedRatioMode": 2})):
            self.assertEqual(self.keeper.act(what, [1, 2], value), {"done": 2, "kept": []}, what)
            self.assertEqual(self.house.changes()[-1], (torrents.METHODS[what], {"ids": ["01" * 20, "02" * 20], **given}))
        self.assertEqual((self.house.torrents[1]["status"], self.rows()[1]["labels"]), (6, ["a", "b"]))

    def test_nothing_rides_along_with_labels(self):
        for value in ({"labels": ["a"], "uploadLimit": 0}, "a", [{"uploadLimit": 0}], [1], None, ["a"] * 21):
            self.refused("not_json", self.keeper.act, "labels", [1], value)
        for value in (["a,b"], [""], ["x" * 61], ["a\nb"]):
            self.refused("label", self.keeper.act, "labels", [1], value)
        self.assertEqual(self.house.changes(), [])

    def test_limits_of_a_guarded_one_are_loosened_only(self):
        one = self.house.torrents[1]
        one.update({"uploadLimited": True, "uploadLimit": 500, "seedRatioMode": 1, "seedRatioLimit": 3, "seedIdleMode": 1, "seedIdleLimit": 90})
        for value in ({"up": 499}, {"ratio": 2.9}, {"ratio": None}, {"idle": 89}, {"peers": 49}, {"down": 10, "up": 1}, {"ratio": "none", "peers": 1}):
            self.assertEqual(self.why(self.keeper.act("limits", [1], value)), {1: "guarded"}, value)
        self.assertEqual(self.house.changes(), [])
        for value in ({"up": 500, "ratio": 3, "idle": 90, "peers": 50}, {"up": 900}, {"up": None}, {"ratio": 3.5}, {"idle": 100}, {"peers": 60}, {"idle": None}, {"ratio": "none"}):
            self.assertEqual(self.keeper.act("limits", [1], value)["kept"], [], value)
        self.assertEqual((one["uploadLimited"], one["seedRatioMode"], one["seedIdleMode"]), (False, 2, 2))   # and not under those for all
        for value in ({"up": 10**6}, {"ratio": 100}, {"idle": 60000}):
            self.assertEqual(self.why(self.keeper.act("limits", [1], value)), {1: "guarded"})
        self.assertEqual(self.keeper.act("limits", [1], {"down": None, "ratio": "none", "idle": None, "peers": 60})["done"], 1)   # as a page sends all of them, changed or not
        self.house.torrents[6]["seedRatioMode"] = 0
        self.assertEqual(self.keeper.act("limits", [6], {"down": 5, "up": None, "ratio": None, "idle": None, "peers": 50})["done"], 1)

    def test_limits_of_the_others(self):
        self.house.torrents[2].update(seedIdleMode=1)
        self.keeper.act("limits", [2, 3], {"down": None, "up": 20, "ratio": 1.5, "idle": None, "peers": 10})
        same = {"downloadLimited": False, "uploadLimited": True, "uploadLimit": 20, "seedRatioMode": 1, "seedRatioLimit": 1.5}
        self.assertEqual(self.house.changes(), [("torrent-set", {"ids": ["02" * 20], **same, "seedIdleMode": 0, "peer-limit": 10}), ("torrent-set", {"ids": ["03" * 20], **same, "peer-limit": 10})])
        self.assertEqual(self.keeper.one(2)["limits"], {"down": None, "up": 20, "ratio": 1.5, "idle": None, "peers": 10})

    def test_files(self):
        self.keeper.act("files", [2], {"unwanted": [1], "high": [0], "wanted": []})
        self.assertEqual(self.house.changes(), [("torrent-set", {"ids": ["02" * 20], "files-wanted": [0], "files-unwanted": [1], "priority-high": [0]})])   # an empty list would be all files
        self.assertEqual([(f["wanted"], f["priority"]) for f in self.keeper.one(2)["file_rows"]], [(True, 1), (False, 0)])
        self.keeper.act("files", [2], {"low": [1]})
        self.assertEqual([(f["wanted"], f["priority"]) for f in self.keeper.one(2)["file_rows"]], [(True, 1), (True, -1)])
        self.assertEqual(self.keeper.act("files", [1], {"high": [0], "unwanted": []}), {"done": 1, "kept": []})
        self.assertTrue(all(f["wanted"] for f in self.house.torrents[1]["fileStats"]))

    def test_what_is_not_exactly_right_is_refused(self):
        for what, ids, value, code in (("stop", [], None, "not_json"), ("stop", None, None, "not_json"), ("stop", "recently-active", None, "not_json"), ("stop", ["01" * 19], None, "not_json"), ("stop", [True], None, "not_json"), ("stop", [0], None, "not_json"), ("stop", [-1], None, "not_json"),
                                       ("stop", [2.0], None, "not_json"), ("stop", [2, None], None, "not_json"), ("stop", list(range(1, 502)), None, "not_json"), ("torrent-stop", [2], None, "no_action"), ("reload", [2], None, "no_action"), (["stop"], [2], None, "no_action"), ("remove", [2], None, "not_json"), ("remove", [2], {"files": "false"}, "not_json"),
                                       ("remove", [2], {"files": True}, "confirm"), ("remove", [2], {"files": False, "ids": [1]}, "not_json"), ("move", [2], {"folder": "/a"}, "not_json"), ("move", [2], {"folder": "/a", "data": 1}, "not_json"), ("move", [2], {"folder": "a", "data": True}, "folder"),
                                       ("move", [2], {"folder": "/a/../b", "data": True}, "folder"), ("move", [2], {"folder": "/a\nb", "data": True}, "folder"), ("move", [2], {"folder": None, "data": True}, "folder"), ("priority", [2], 2, "not_json"), ("priority", [2], True, "not_json"), ("in_order", [2], 1, "not_json"),
                                       ("files", [2, 3], {"wanted": [0]}, "not_json"), ("files", [2], {"wanted": []}, "not_json"), ("files", [2], {"wanted": [-1]}, "not_json"), ("files", [2], {"wanted": 0}, "not_json"), ("files", [2], {"wanted": [0], "labels": ["a"]}, "not_json"), ("limits", [2], {}, "not_json"),
                                       ("limits", [2], {"up": 0}, "out_of_range"), ("limits", [2], {"up": "5"}, "out_of_range"), ("limits", [2], {"ratio": float("nan")}, "out_of_range"), ("limits", [2], {"ratio": -1}, "out_of_range"), ("limits", [2], {"honorsSessionLimits": True}, "not_json"), ("limits", [2], {"idle": "none"}, "out_of_range")):
            self.refused(code, self.keeper.act, what, ids, value)
        self.refused("confirm", self.keeper.act, "remove", [2], {"files": True}, "false")
        self.assertEqual(self.house.asked, [])

    def test_only_what_was_changed_is_read_again(self):
        self.rows()
        self.house.asked.clear()
        seen = self.keeper.seen
        self.keeper.act("labels", [2], ["new"])
        self.assertEqual([a["ids"] for m, a in self.house.calls("torrent-get")], [[2], ["02" * 20]])
        self.assertEqual((self.rows()[2]["labels"], self.keeper.seen), (["new"], seen + 1))
        self.keeper.act("remove", [2], {"files": False})
        self.assertNotIn(2, self.rows())

    def test_before_another_program_removes_them(self):
        self.assertEqual(self.keeper.may_go(["01" * 20, "04" * 20, "07" * 20, "0a" * 20, "ff" * 20]), {"01" * 20: "guarded", "04" * 20: "shared_guarded", "07" * 20: "shared", "0A" * 20: "", "FF" * 20: "gone"})
        self.assertEqual(self.keeper.may_go(["07" * 20, "08" * 20]), {"07" * 20: "", "08" * 20: ""})
        self.house.mute = 500
        self.refused("server_said", self.keeper.may_go, ["02" * 20])

    def test_the_longer_it_needs_the_less_often_it_is_asked(self):
        """Transmission does nothing else while it tells of thousands of torrents."""
        def asked():
            return len([1 for m, a in self.house.calls("torrent-get") if "ids" not in a])
        self.keeper.page(NOW)
        first, self.keeper.took = asked(), 70
        for later, more in ((100, 0), (torrents.REST - 1, 0), (torrents.REST + 1, 1)):
            self.now = NOW + later
            self.keeper.page(self.now)
            self.assertEqual(asked(), first + more, later)

    def test_what_is_hidden_is_not_named_in_the_book(self):
        rows = {r["id"]: r for r in self.keeper.page(NOW)["rows"]}
        self.assertEqual((self.keeper.called(7), self.keeper.called(rows[7]["hash"])), (rows[7]["name"],) * 2)
        self.desk.settings["veil"] = [rows[7]["folder"]]
        self.assertEqual((self.keeper.called(7), self.keeper.called(999)), ("", ""))

    def test_by_chance(self):
        """Many small lists and acts, looked over with a measure of its own: what a guarded torrent has does not change, and no file of one that stays goes."""
        dice, words = random.Random(4), ("A", "B", "a", "C")

        def path(t):
            return (t["downloadDir"] + "/" + t["name"]).lower().split("/")

        def meet(one, other):
            n = min(len(path(one)), len(path(other)))
            return path(one)[:n] == path(other)[:n]
        kept = done = 0
        for _ in range(900):
            rows = [torrent(n, dice.choice(words), folder="/d" + "".join("/" + dice.choice(words) for _ in range(dice.randrange(3))), private=dice.random() < .2, status=6) for n in range(1, dice.randrange(3, 9))]
            self.house.torrents, before = {t["id"]: t for t in rows}, copy.deepcopy(rows)
            what, value = dice.choice((*STOPPING.items(), ("remove", {"files": True}), ("move", {"folder": "/d/A", "data": True}), ("move", {"folder": "/d", "data": False}), ("limits", {"ratio": 1, "down": 3})))
            answer = self.keeper.act(what, [dice.randrange(1, 10) for _ in range(dice.randrange(1, 6))], value, True)
            kept, done = kept + len(answer["kept"]), done + answer["done"]
            safe = [t for t in before if t["isPrivate"] or any(o["isPrivate"] and meet(t, o) for o in before)]
            for t in safe:
                self.assertEqual(self.house.torrents.get(t["id"]), t, (what, value))
            gone = [t for t in before if t["id"] not in self.house.torrents]
            if what == "remove" and value["files"]:
                self.assertFalse([t for t in gone for o in self.house.torrents.values() if meet(t, o)])
            if what == "move":
                moved = [t for t in self.house.torrents.values() if t["downloadDir"] == value["folder"] and t["downloadDir"] != before[t["id"] - 1]["downloadDir"]]
                self.assertFalse([t for t in moved for o in before if o["isPrivate"] and meet(t, o)])
        self.assertTrue(kept > 300 and done > 300)


class Settings(Place):
    network = False

    def values(self, session):
        return {f["id"]: f["value"] for g in session["groups"] for f in g["fields"]}

    def test_what_is_shown(self):
        now = self.keeper.session()
        self.assertEqual((now["version"], now["free"], [g["id"] for g in now["groups"]], now["acts"]), ("4.1.0", 900 * GB, ["speed", "queue", "sharing", "network", "folders", "blocklist"], ["blocklist-update", "port-test"]))
        found = {f["id"]: f for g in now["groups"] for f in g["fields"]}
        self.assertEqual(found["speed-limit-down"], {"id": "speed-limit-down", "kind": "number", "value": 5000, "unit": "speed", "least": 1, "most": 4_000_000, "of": [], "with": "speed-limit-down-enabled"})
        self.assertEqual((found["encryption"]["of"], found["seedRatioLimit"]["unit"], found["alt-speed-time-begin"]["value"], found["blocklist-enabled"]["value"]), (["required", "preferred", "tolerated"], "ratio", 540, False))
        self.assertFalse({"blocklist-url", "script-torrent-done-filename", "default-trackers", "version"} & set(found))
        del self.house.settings["tcp-enabled"]   # an older one does not have it
        self.assertNotIn("tcp-enabled", self.values(self.keeper.session()))
        self.refused("not_json", self.keeper.set_session, {"tcp-enabled": True})

    def test_what_is_fine_is_set(self):
        for values in ({"speed-limit-down": 800, "speed-limit-down-enabled": True}, {"alt-speed-enabled": True}, {"alt-speed-time-enabled": True, "alt-speed-time-begin": 0, "alt-speed-time-end": 1439, "alt-speed-time-day": 65}, {"speed-limit-up": 50, "speed-limit-up-enabled": True},
                       {"seedRatioLimit": 1.5, "seedRatioLimited": False}, {"encryption": "required", "peer-port": 6881, "dht-enabled": False}, {"download-dir": "/films", "incomplete-dir": "/films/new", "start-added-torrents": False}, {"peer-limit-global": 60}, {"tcp-enabled": False}):
            self.assertLessEqual(values.items(), self.values(self.keeper.set_session(values)).items())
            self.assertEqual(self.house.changes()[-1], ("session-set", values))
        before = len(self.house.changes())
        self.keeper.set_session({})
        self.assertEqual(len(self.house.changes()), before)

    def test_what_would_end_the_sharing_of_guarded_ones(self):
        fine = {"download-queue-size": 3, "dht-enabled": False}
        harmful = ({"seedRatioLimited": True}, {"seedRatioLimited": True, "seedRatioLimit": 1000}, {"idle-seeding-limit-enabled": True}, {"seed-queue-enabled": True}, {"speed-limit-up-enabled": True, "speed-limit-up": 1}, {"alt-speed-enabled": True, "alt-speed-up": 49},
                   {"alt-speed-time-enabled": True, "alt-speed-up": 1}, {"peer-limit-global": 1}, {"peer-limit-per-torrent": 1}, {"tcp-enabled": False, "utp-enabled": False})
        for values in harmful:
            for given in (values, {**fine, **values}, {**values, **fine}):   # all or nothing, whatever rides along
                self.refused("guarded_limits", self.keeper.set_session, given)
        self.assertEqual((self.house.changes(), self.house.settings), ([], transmission.SETTINGS))
        for number in (1, 6):
            del self.house.torrents[number]
        for values in harmful:   # without a guarded torrent it is nobody's harm
            self.house.settings = dict(transmission.SETTINGS)
            self.keeper.set_session(values)
            self.assertEqual(self.house.changes()[-1], ("session-set", values))

    def test_those_that_nobody_asks_anything_of_do_not_hold_the_queue(self):
        self.keeper.set_session({"queue-stalled-minutes": 40})   # nothing waits yet
        self.house.settings["seed-queue-enabled"] = True
        for values in ({"queue-stalled-minutes": 41}, {"queue-stalled-enabled": False}):
            self.assertEqual(self.refused("guarded_limits", self.keeper.set_session, values), "queue-stalled-enabled")
        self.keeper.set_session({"queue-stalled-minutes": 5})
        self.keeper.set_session({"queue-stalled-enabled": False, "seed-queue-enabled": False})

    def test_two_changes_at_the_same_moment(self):
        """Each is harmless by itself."""
        self.house.settings["speed-limit-up"] = 5000
        real, meet = Transmission.call, threading.Barrier(2)

        def call(server, method, *args):
            if method == "session-set":
                try:
                    meet.wait(.5)
                except threading.BrokenBarrierError:
                    pass
            return real(server, method, *args)

        def change(values):
            try:
                self.keeper.set_session(values)
            except Refused:
                pass
        with mock.patch.object(Transmission, "call", call):
            both = [threading.Thread(target=change, args=(values,)) for values in ({"speed-limit-up": 1}, {"speed-limit-up-enabled": True})]
            for one in both:
                one.start()
            for one in both:
                one.join()
        self.assertNotEqual((self.house.settings["speed-limit-up"], self.house.settings["speed-limit-up-enabled"]), (1, True))

    def test_in_two_steps_it_is_the_same(self):
        self.keeper.set_session({"alt-speed-up": 1, "speed-limit-up": 1, "seedRatioLimit": 0, "seed-queue-size": 1})   # none of them counts yet
        for name in ("alt-speed-enabled", "alt-speed-time-enabled", "speed-limit-up-enabled", "seedRatioLimited", "seed-queue-enabled"):
            self.refused("guarded_limits", self.keeper.set_session, {name: True})
        self.keeper.set_session({"alt-speed-up": 100})
        self.keeper.set_session({"alt-speed-enabled": True})
        self.refused("guarded_limits", self.keeper.set_session, {"alt-speed-up": 5})

    def test_one_that_was_there_can_be_loosened(self):
        self.house.settings.update({"seedRatioLimited": True, "seedRatioLimit": 2, "speed-limit-up-enabled": True, "speed-limit-up": 10})
        self.refused("guarded_limits", self.keeper.set_session, {"seedRatioLimit": 1.9})
        self.refused("guarded_limits", self.keeper.set_session, {"speed-limit-up": 9})
        for values in ({"seedRatioLimit": 3}, {"speed-limit-up": 20}, {"dht-enabled": False}, {"seedRatioLimited": False}):
            self.keeper.set_session(values)

    def test_an_hour_of_the_slow_speed_does_not_become_a_day(self):
        self.house.settings.update({"alt-speed-time-enabled": True, "alt-speed-up": 5, "alt-speed-time-begin": 1410, "alt-speed-time-end": 60, "alt-speed-time-day": 65})
        for values in ({"alt-speed-enabled": True}, {"alt-speed-enabled": True, "alt-speed-time-enabled": False}, {"alt-speed-time-end": 61}, {"alt-speed-time-end": 1410}, {"alt-speed-time-begin": 1409}, {"alt-speed-time-day": 67}):
            self.refused("guarded_limits", self.keeper.set_session, values)
        self.assertEqual(self.house.changes(), [])
        for values in ({"alt-speed-time-begin": 60, "alt-speed-time-end": 150}, {"alt-speed-time-day": 64}, {"alt-speed-time-end": 100}, {"alt-speed-up": 50, "alt-speed-time-day": 127}, {"alt-speed-enabled": True}):
            self.keeper.set_session(values)

    def test_what_is_not_in_the_table_is_never_set(self):
        for values, code in (({"script-torrent-done-filename": "/tmp/x"}, "not_json"), ({"blocklist-url": "http://example.org"}, "not_json"), ({"default-trackers": ""}, "not_json"), ({"download-dir": "/a", "script-torrent-done-enabled": True}, "not_json"), ({"dht-enabled": 1}, "not_json"),
                             ({"dht-enabled": None}, "not_json"), ({"encryption": "none"}, "not_json"), ({"encryption": ["required"]}, "not_json"), ({"speed-limit-down": 0}, "out_of_range"), ({"speed-limit-down": True}, "out_of_range"), ({"speed-limit-down": 5.5}, "out_of_range"), ({"peer-port": 70000}, "out_of_range"),
                             ({"seedRatioLimit": float("nan")}, "out_of_range"), ({"alt-speed-time-begin": 1440}, "out_of_range"), ({"alt-speed-time-day": 0}, "no_day"), ({"alt-speed-time-day": 128}, "out_of_range"), ({"download-dir": "films"}, "folder"), ({"incomplete-dir": ""}, "folder"), (["dht-enabled"], "not_json")):
            self.refused(code, self.keeper.set_session, values)
        self.assertEqual(self.house.changes(), [])

    def test_what_it_does_for_itself(self):
        self.assertEqual((self.keeper.act_session("port-test"), self.keeper.act_session("blocklist-update")), ("open", "updated"))
        self.house.port = False
        self.assertEqual(self.keeper.act_session("port-test"), "closed")
        self.refused("no_action", self.keeper.act_session, "session-close")


class Adding(Place):
    network = False
    MAGNET = "magnet:?xt=urn:btih:" + "1e" * 20 + "&dn=New.Film"
    LINK, FILE = "https://example.net/get/30", base64.b64encode(b"d8:announce3:abc4:infod4:name1:xee").decode()

    def setUp(self):
        super().setUp()
        self.house.brings = {self.MAGNET: torrent(30, "New.Film"), self.LINK: torrent(31, "Kept.Film.2010"), self.FILE: torrent(2, "Free.Film.2011")}

    def test_a_new_one(self):
        self.assertEqual(self.keeper.add({"link": f" {self.MAGNET} ", "folder": "/films", "labels": ["a"], "priority": 1, "paused": False}, NOW), {"id": 30, "name": "New.Film", "hash": "1E" * 20, "twice": False, "held": ""})
        self.assertEqual(self.house.changes(), [("torrent-add", {"paused": True, "filename": self.MAGNET, "download-dir": "/films", "labels": ["a"], "bandwidthPriority": 1}), ("torrent-start", {"ids": ["1e" * 20]})])
        self.assertEqual((self.rows()[30]["state"], self.rows()[30]["folder"]), ("sharing", "/films"))

    def test_one_that_is_to_wait(self):
        self.keeper.add({"link": self.MAGNET, "paused": True, "folder": ""}, NOW)
        self.assertEqual([m for m, _ in self.house.changes()], ["torrent-add"])

    def test_one_that_is_there_already_stays_as_it_is(self):
        self.assertEqual(self.keeper.add({"file": self.FILE, "labels": ["b"]}, NOW), {"id": 2, "name": "Free.Film.2011", "hash": "02" * 20, "twice": True, "held": ""})
        self.assertEqual((len(self.house.changes()), self.house.torrents[2]["labels"]), (1, []))

    def test_one_with_the_files_of_a_guarded_one_is_not_started(self):
        """It may bring something else, and that would be written over them."""
        self.assertEqual(self.keeper.add({"link": self.LINK}, NOW)["held"], "shared_guarded")
        self.assertEqual((self.house.torrents[31]["status"], [m for m, _ in self.house.changes()]), (0, ["torrent-add"]))

    def test_a_link_that_does_not_know_its_files_yet(self):
        """Until then nothing is left of it to load, and it may well meet a guarded one of its name that is loading too."""
        self.house.brings[self.MAGNET] = torrent(30, "New.Film", size=0, status=4, metadataPercentComplete=0)
        self.house.torrents[20] = torrent(20, "New.Film", PRIVATE, "/a", True, left=GB, status=4)
        self.assertEqual(self.keeper.add({"link": self.MAGNET}, NOW)["held"], "shared_guarded")

    def test_a_link_whose_files_turn_out_to_be_guarded(self):
        """It learns their names only while it runs. All that wait for that are asked for at once."""
        waits, self.house.there = {"size": 0, "status": 4, "metadataPercentComplete": 0}, set()
        for n, link in ((30, self.MAGNET), (31, self.LINK), (32, "https://example.net/get/32")):
            self.house.brings[link] = torrent(n, f"link {n}", **waits)
        with mock.patch.object(torrents, "BLINK", .02):
            self.assertEqual([self.keeper.add({"link": self.MAGNET}, NOW)["held"], self.keeper.add({"link": self.LINK}, NOW)["held"]], ["", ""])
            self.keeper.add({"link": "https://example.net/get/32", "paused": True}, NOW)
            self.assertEqual(self.keeper.act("start", [32])["done"], 1)
            self.assertEqual(len(self.keeper.unnamed), 3)
            self.house.mute = 500   # it is asked again later
            time.sleep(.1)
            self.house.mute = 0
            for n, name in ((30, "Kept.Film.2010"), (31, "Fine.2011"), (32, "Kept.Film.2010")):
                self.house.torrents[n].update(name=name, leftUntilDone=2 * GB, metadataPercentComplete=1)
            end = time.monotonic() + 5
            while self.keeper.watching and time.monotonic() < end:
                time.sleep(.02)
        self.assertEqual(([self.house.torrents[n]["status"] for n in (30, 31, 32)], self.keeper.unnamed, self.keeper.watching), ([0, 6, 0], {}, False))
        self.assertLess(len(threading.enumerate()), 20)

    def learns(self, *numbers):
        """These links know their files now, and they are those of a guarded torrent."""
        for n in numbers:
            self.house.torrents[n].update(name="Kept.Film.2010", leftUntilDone=2 * GB, metadataPercentComplete=1)
        end = time.monotonic() + 5
        while self.keeper.watching and time.monotonic() < end:
            time.sleep(.02)
        return [self.house.torrents[n]["status"] for n in numbers]

    def test_a_link_while_transmission_is_entered_again(self):
        for n, link in ((30, self.MAGNET), (31, self.LINK)):
            self.house.brings[link] = torrent(n, f"link {n}", size=0, status=4, metadataPercentComplete=0)
        with mock.patch.object(torrents, "BLINK", .05):
            self.keeper.add({"link": self.MAGNET}, NOW)
            self.desk.torrents = self.keeper
            self.desk.set_server("transmission", self.url, "", page="http://nas:9091", user=transmission.USER)
            self.keeper.add({"link": self.LINK}, NOW)
            time.sleep(.15)
            self.assertEqual(self.learns(30, 31), [0, 0])

    def test_a_link_whose_start_is_answered_too_late(self):
        self.house.brings[self.MAGNET] = torrent(30, "link", size=0, status=4, metadataPercentComplete=0)
        real = Transmission.call

        def call(server, method, *rest, **more):
            out = real(server, method, *rest, **more)
            if method == "torrent-start":
                raise Silent("server_slow", "Transmission")
            return out
        with mock.patch.object(torrents, "BLINK", .05):
            with mock.patch.object(Transmission, "call", call):
                self.assertEqual(self.keeper.add({"link": self.MAGNET}, NOW)["held"], "not_looked")   # it is there, and that has to be told
            self.assertEqual(self.learns(30), [0])

    def test_a_file_that_is_wanted_again(self):
        """One that runs would load it into the folder it has in common with a guarded one."""
        self.house.torrents[31] = torrent(31, "Same.2010")
        self.assertEqual(self.keeper.act("files", [31], {"unwanted": [1]})["done"], 1)
        self.house.torrents[40] = torrent(40, "Same.2010", PRIVATE, private=True)
        self.assertEqual([self.keeper.act("files", [31], {what: [1]})["kept"][0]["why"] for what in ("wanted", "high", "unwanted")], ["shared_guarded"] * 3)
        self.assertEqual(self.keeper.act("files", [40], {"wanted": [1]})["done"], 1)
        self.house.torrents[31]["status"] = 0
        self.assertEqual(self.keeper.act("files", [31], {"wanted": [1]})["done"], 1)   # nothing comes of it until it is started

    def test_a_link_without_files_may_be_stopped(self):
        self.house.brings[self.MAGNET] = torrent(30, "Kept.Film.2010", size=0, status=4, metadataPercentComplete=0)
        with mock.patch.object(torrents, "BLINK", 5):
            self.assertEqual((self.keeper.add({"link": self.MAGNET}, NOW)["held"], self.keeper.act("start", [30])["done"], self.keeper.act("stop", [30])["done"]), ("shared_guarded", 1, 1))

    def test_nothing_is_written_over_what_is_there(self):
        self.house.brings[self.LINK] = torrent(31, "Else.2011", left=8 * GB)
        self.house.there.add("/films/Else.2011")
        self.assertEqual(self.keeper.add({"link": self.LINK, "folder": "/films/"}, NOW)["held"], "name_taken")
        self.assertEqual(self.house.torrents.pop(31)["status"], 0)
        self.house.brings[self.LINK]["leftUntilDone"] = 0   # Transmission found that it is the same
        self.assertEqual(self.keeper.add({"link": self.LINK, "folder": "/films/"}, NOW)["held"], "")

    def test_what_is_no_torrent(self):
        hidden = f"https://example.net/{KEY}"
        for given in ({}, {"link": ""}, {"link": "/etc/passwd"}, {"link": "file:///etc/passwd"}, {"link": "magnet:?dn=x"}, {"link": "magnet:?xt=urn:btih:12"}, {"link": self.MAGNET + " x"}, {"link": 5}, {"file": "%%%"}, {"file": base64.b64encode(b"<html>").decode()}, {"file": None}, {"file": 7}, {"link": hidden}):
            self.assertEqual(self.refused("not_a_torrent", self.keeper.add, given, NOW), "")
        self.assertEqual(self.house.changes(), [("torrent-add", {"paused": True, "filename": hidden})])   # the rest was not even handed on
        self.refused("folder", self.keeper.add, {"link": self.MAGNET, "folder": "films"}, NOW)
        self.refused("label", self.keeper.add, {"link": self.MAGNET, "labels": ["a,b"]}, NOW)
        self.refused("not_json", self.keeper.add, {"link": self.MAGNET, "priority": 9}, NOW)


if __name__ == "__main__":
    unittest.main()
