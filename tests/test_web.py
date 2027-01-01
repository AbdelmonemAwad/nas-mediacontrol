# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The web side as a browser and as a tool would use it, and that no word is missing from the pages."""
import contextlib
import html
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from library_check.words import Words, available
from mediacontrol import access, records, store, threats, torrents, web, wire
from mediacontrol.desk import Desk, Refused
from tests import standin
from tests.test_desk import TOOL, result

HERE = os.path.dirname(os.path.abspath(web.__file__))


def text_of(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


class Site(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.said = []
        self.desk = Desk(place.name)
        self.server = web.Server(("127.0.0.1", 0), self.desk, access.Access(place.name), self.said.append)
        threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.session = ""

    def ask(self, method, path, body=None, raw=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        self.addCleanup(connection.close)
        headers = {"X-Desk-Session": self.session, **({"Content-Type": "application/json"} if body is not None else {}), **{k.replace("_", "-"): v for k, v in headers.items()}}
        connection.request(method, path, json.dumps(body) if body is not None else raw, headers)
        answer = connection.getresponse()
        data = answer.read()
        connection.close()   # one visitor may hold only so many, and some tests ask more often than that
        self.headers = answer.headers
        return answer.status, json.loads(data) if answer.headers["Content-Type"].startswith("application/json") else data.decode("utf-8", "replace")

    def sign_in(self):
        status, answer = self.ask("POST", "/api/setup", {"password": "correct horse", "language": "ar"})
        self.assertEqual(status, 200)
        self.session = answer["session"]


class Books(Site):
    """What is asked for on a page stands in the book, with what came of it."""

    def entry(self, **about):
        rows = self.ask("GET", "/api/log?book=deeds")[1]["rows"]
        return next((r for r in rows if all(r.get(k) == v for k, v in about.items())), None)

    def test_whatever_a_page_can_ask_for_is_written_down_or_only_a_question(self):
        quiet = {"setup", "login", "clear", "look", "candidates", "recognise", "who", "read", "seen", "log_seen", "log_clear", "page_fault", "plan_more"}   # who came in and what the page itself broke is written down where it is known
        for name in [n[5:] for n in dir(web.Handler) if n.startswith("post_")]:
            self.assertEqual(web.deed_of(name, {}) is None, name in quiet, name)

    def test_a_stranger_cannot_fill_the_books(self):
        self.sign_in()
        self.session = ""
        for _ in range(5):
            self.assertGreaterEqual(self.ask("POST", "/api/setup", {"password": "another long one", "language": "en"})[0], 400)
        self.assertEqual(self.ask("GET", "//[x")[0], 404)
        self.assertEqual(self.ask("POST", "/api/login", {"password": "x"}, Origin="http://[")[0], 403)
        self.assertEqual(([e["what"] for e in self.desk.records.page("deeds")["rows"] if e["what"] == "setup"], self.desk.records.page("faults")["count"]), (["setup"], 0))

    def test_an_order_whose_answer_never_came(self):
        """Nobody knows whether it was carried out, and to say that it failed would ask for doing it twice."""
        self.sign_in()
        for sent, told in ((True, ("broken", "sent_unheard", "Transmission")), (False, ("failed", "server_slow", "Transmission"))):
            with mock.patch.object(web.Handler, "_kept", return_value=self.desk.torrents), mock.patch.object(self.desk.torrents, "act", side_effect=wire.Silent("server_slow", "Transmission", sent)):
                self.assertEqual(self.ask("POST", "/api/torrents", {"what": "stop", "ids": [1]})[1]["error"], "server_slow")
            entry = self.desk.records.page("deeds")["rows"][0]
            self.assertEqual((entry["state"], entry["code"], entry["detail"]), told)

    def test_an_order_that_is_not_carried_out(self):
        self.sign_in()
        self.assertEqual(self.entry(what="setup")["state"], "done")
        status, said = self.ask("POST", "/api/grab", {"film": 5, "guid": "x", "indexer": 1})
        entry = self.entry(what="grab")
        self.assertEqual((status >= 400, entry["state"], entry["code"], said["log"]), (True, "refused", said["error"], entry["n"]))
        self.assertEqual(self.ask("GET", f"/api/log?book=faults&one={entry['n']}")[1]["rows"][0]["n"], entry["n"])

    def test_a_question_back_is_not_written_down(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/log-clear", {"book": "deeds"})[1]["error"], "confirm")
        before = self.ask("GET", "/api/log?book=deeds")[1]["count"]
        with mock.patch.object(web.Handler, "_kept", return_value=self.desk.torrents), mock.patch.object(self.desk.torrents, "act", side_effect=Refused("confirm")):
            self.assertEqual(self.ask("POST", "/api/torrents", {"what": "remove", "ids": [1], "value": {"files": True}})[1], {"error": "confirm", "detail": ""})
        self.assertEqual(self.ask("GET", "/api/log?book=deeds")[1]["count"], before)

    def test_what_goes_wrong_inside_is_told_with_its_place(self):
        self.sign_in()
        with mock.patch.object(web.Handler, "_kept", return_value=self.desk.torrents), mock.patch.object(self.desk.torrents, "act", side_effect=KeyError("lost")):
            status, said = self.ask("POST", "/api/torrents", {"what": "stop", "ids": [1]})
        entry, fault = self.entry(what="torrents_stop"), self.ask("GET", "/api/log?book=faults")[1]["rows"][0]
        self.assertEqual((status, said["log"], entry["state"], entry["code"]), (500, entry["n"], "failed", "inside"))
        self.assertEqual((fault["code"], fault["deed"], "test_web.py" in fault["detail"] or "KeyError" in fault["detail"]), ("inside", entry["n"], True))

    def test_what_is_done_stays_done_when_it_cannot_be_written_down(self):
        self.sign_in()
        with mock.patch.object(web, "outcome", side_effect=KeyError("held")):
            self.assertEqual(self.ask("POST", "/api/settings", {"limit": 77})[0], 200)
        self.assertEqual((self.entry(what="settings")["state"], self.desk.settings["limit"]), ("done", 77))
        self.assertIn("held", self.ask("GET", "/api/log?book=faults")[1]["rows"][0]["detail"])

    def test_what_was_left_alone_is_told_one_by_one(self):
        self.sign_in()
        with mock.patch.object(web.Handler, "_kept", return_value=self.desk.torrents), mock.patch.object(self.desk.torrents, "act", return_value={"done": 1, "kept": [{"id": 7, "name": "One", "why": "guarded"}]}), mock.patch.object(self.desk.torrents, "called", lambda n: f"name {n}"):
            self.ask("POST", "/api/torrents", {"what": "stop", "ids": [7, 8]})
        entry = self.entry(what="torrents_stop")
        self.assertEqual((entry["state"], entry["code"], [(r["title"], r["state"], r["code"]) for r in entry["rows"]]), ("part", "guarded", [("name 7", "refused", "guarded")]))

    def test_a_test_that_fails_is_a_deed_with_its_reason(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/test", {"server": "radarr", "url": "http://127.0.0.1:1", "key": "x" * 32})[1]["code"], "no_answer")
        entry = self.entry(what="test")
        self.assertEqual((entry["server"], entry["state"], entry["code"]), ("radarr", "failed", "test_no_answer"))
        self.assertNotIn("x" * 32, json.dumps(self.ask("GET", "/api/log?book=deeds&all=1")[1]))

    def test_the_name_of_whoever_could_not_come_in(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/login", {"password": "wrong wrong"})[1]["error"], "wrong_password")
        fault = self.ask("GET", "/api/log?book=faults")[1]["rows"][0]
        self.assertEqual((fault["code"], fault["place"]), ("wrong_password", "127.0.0.1"))
        self.assertNotIn("wrong wrong", json.dumps(fault))

    def test_what_breaks_in_the_page_itself(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/page-fault", {"words": "x is not a function", "place": "log.js:12"})[0], 200)
        fault = self.ask("GET", "/api/log?book=faults")[1]["rows"][0]
        self.assertEqual((fault["code"], fault["detail"], fault["place"], self.ask("GET", "/api/frame")[1]["log_new"]), ("page", "x is not a function", "log.js:12", 1))
        self.ask("POST", "/api/log-seen", {})
        self.assertEqual({k: self.ask("GET", "/api/frame")[1][k] for k in ("log", "log_new")}, {"log": 0, "log_new": 0})

    def test_a_run_ends_in_the_book(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/run", {"id": "library-check", "action": "nothing"})[1]["error"], "no_action")
        self.assertEqual((self.entry(what="run")["state"], self.entry(what="run")["code"], self.entry(what="run")["tool"]), ("refused", "no_action", "library-check"))


class Busy(Site):
    """A program that takes the call and then has no time for it. That is something else than one that is not there."""

    def test_it_is_told_apart_from_one_that_is_not_there(self):
        with socket.create_server(("127.0.0.1", 0)) as deaf, mock.patch.object(wire, "TRIAL", .4), mock.patch.object(torrents, "TRIAL", .4):
            url = f"http://127.0.0.1:{deaf.getsockname()[1]}"
            self.sign_in()
            for server in ("transmission", "radarr", "plex"):
                began = time.monotonic()
                self.assertEqual(self.ask("POST", "/api/test", {"server": server, "url": url, "key": "a key of it", "user": "x"})[1], {"code": "slow", "detail": ""}, server)
                self.assertLess(time.monotonic() - began, 5)


class SignIn(Site):
    def test_nothing_without_a_session(self):
        names = [n for n in dir(web.Handler) if re.match(r"(get|post)_", n)]
        self.assertGreater(len(names), 20)
        for name in names:
            method, path = name.split("_", 1)
            path = path.replace("_", "-")
            if (method.upper(), path) not in web.OPEN:
                self.assertEqual(self.ask(method.upper(), f"/api/{path}", {} if method == "post" else None)[0], 401, name)

    def test_the_first_visitor_chooses_the_password_and_nobody_after(self):
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "short"})[1]["error"], "password_short")
        self.sign_in()
        self.assertEqual(self.ask("GET", "/api/home")[0], 200)
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "another word"})[1]["error"], "set_up_already")
        with open(os.path.join(self.desk.data, "keys", "password.json"), "w") as f:
            f.write("{")
        self.assertEqual(self.ask("POST", "/api/setup", {"password": "another word"})[1]["error"], "set_up_already")
        self.assertEqual(self.ask("POST", "/api/login", {"password": "correct horse"})[1]["error"], "password_damaged")

    def test_wrong_passwords_slow_down(self):
        self.sign_in()
        for _ in range(3):
            self.assertEqual(self.ask("POST", "/api/login", {"password": "wrong word"})[1]["error"], "wrong_password")
        self.assertEqual(self.ask("POST", "/api/login", {"password": "correct horse"})[0], 429)
        self.assertEqual(self.ask("GET", "/api/home")[0], 200, "who is signed in is not held up")
        self.assertEqual(self.ask("POST", "/api/password", {"old": "correct horse", "new": "battery staple"})[0], 200)

    def test_a_stranger_who_guesses_does_not_keep_the_owner_out(self):
        self.sign_in()
        way, now = self.server.access, time.time()
        for _ in range(12):
            try:
                way.right("wrong word", now, "192.168.1.66")
            except PermissionError as wait:
                now += int(str(wait))
        self.assertFalse(way.right("wrong word", now + 300, "192.168.1.66"))
        now += 300
        with self.assertRaises(PermissionError):
            way.right("correct horse", now, "192.168.1.66")
        self.assertTrue(way.right("correct horse", now, "192.168.1.20"))
        self.assertTrue(way.right("correct horse", now + 3700, "192.168.1.66"), "after an hour it starts anew")

    def test_a_new_password_ends_the_other_sessions(self):
        self.sign_in()
        old = self.session
        self.session = self.ask("POST", "/api/password", {"old": "correct horse", "new": "battery staple"})[1]["session"]
        self.assertEqual(self.ask("GET", "/api/home")[0], 200)
        self.assertEqual(self.ask("GET", "/api/home", X_Desk_Session=old)[0], 401)
        self.ask("POST", "/api/logout", {})
        self.assertEqual(self.ask("GET", "/api/home")[0], 401)

    def test_who_is_sent_away_sees_no_pictures_either(self):
        self.sign_in()
        words = [self.desk.settings["art"]]
        self.session = self.ask("POST", "/api/password", {"old": "correct horse", "new": "another horse"})[1]["session"]
        words.append(self.desk.settings["art"])
        self.ask("POST", "/api/logout", {})
        self.assertEqual(self.desk.settings["art"], words[-1])
        self.session = self.ask("POST", "/api/login", {"password": "another horse"})[1]["session"]
        self.ask("POST", "/api/logout", {"everyone": True})
        self.assertEqual(len({*words, self.desk.settings["art"]}), 3)

    def test_nothing_that_was_typed_is_kept_as_it_is(self):
        self.sign_in()
        keys = os.path.join(self.desk.data, "keys")
        kept = "".join(text_of(keys, n) for n in os.listdir(keys))
        self.assertNotIn("correct horse", kept)
        self.assertNotIn(self.session, kept)


class Doors(Site):
    def test_only_names_of_the_home_network(self):
        for host, known in (("192.168.1.10:8780", True), ("[::1]:8780", True), ("nas", True), ("nas.local:8780", True), ("nas.example.com", False), ("192.168.1.10.example.com", False), ("", False), ("a b", False)):
            self.assertEqual(self.ask("GET", "/api/health", Host=host)[0], 200 if known else 421, host)
        self.desk.settings["names"] = ["nas.example.com"]
        self.assertEqual(self.ask("GET", "/api/health", Host="nas.example.com:8780")[0], 200)

    def test_another_site_cannot_ask(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/seen", {}, Origin="http://example.com")[1]["error"], "other_site")
        self.assertEqual(self.ask("POST", "/api/seen", raw="{}", Content_Type="text/plain")[1]["error"], "not_json")
        self.assertEqual(self.ask("POST", "/api/seen", {}, Origin=f"http://127.0.0.1:{self.server.server_port}")[0], 200)

    def test_what_is_not_there(self):
        self.sign_in()
        for path in ("/../store.py", "/static/app.js", "/api/words/../en", "/api/words/xx", "/api/__class__", "/out/x/library-check/library_check_films.yml", "/runner/library-check/hello"):
            self.assertIn(self.ask("GET", path)[0], (404, 405), path)
        self.assertEqual(self.ask("GET", "/api/tool?id=none")[1]["error"], "no_tool")

    def test_pages_come_with_their_rules(self):
        for path in web.FILES:
            self.assertEqual(self.ask("GET", path)[0], 200, path)
            self.assertIn("script-src 'self'", self.headers["Content-Security-Policy"])
            self.assertEqual(self.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.ask("GET", "/app.webmanifest")[0], 200)
        self.assertEqual(re.findall(r"<style|\sstyle=|\son\w+=|<script>", text_of(HERE, "static", "index.html")), [])

    def test_a_page_that_does_not_arrive_whole_says_so(self):
        """In the language the browser asks for, and in English: none of its scripts may be there to choose one."""
        def said(asked):
            page = self.ask("GET", "/", **({"Accept_Language": asked} if asked else {}))[1]
            for language in available(web.WORDS):
                table = Words(language, web.WORDS).table
                self.assertEqual(f'<p class="late" lang="{language}" dir="{table["dir"]}">{html.escape(table["late"])} <a href="">{html.escape(table["late_go"])}</a></p>' in page, f'lang="{language}" dir' in page, language)
            return re.findall(r'<p class="late" lang="(\w+)"', page)
        for language in available(web.WORDS):
            self.assertEqual(said(f"{language}-XX,{language};q=0.9,xx;q=0.8"), list(dict.fromkeys(["en", language])))
        self.assertEqual([said(asked) for asked in ("", "xx", ",;=\u00e9".encode().decode("latin-1"), "ar" * 5000, "arn, ar-EG")], [["en"], ["en"], ["en"], ["en"], ["en", "ar"]])


class Strangers(Site):
    """What somebody on the network without the password can do to the desk."""

    def raw(self, head, body=b""):
        s = socket.create_connection(("127.0.0.1", self.server.server_port), timeout=20)
        self.addCleanup(s.close)
        s.sendall(head.encode("latin-1") + b"\r\nHost: 127.0.0.1\r\n\r\n" + body)
        return s

    def test_who_it_is_comes_before_what_it_brings(self):
        begun = time.monotonic()
        for path in ("/runner/x/result", "/api/import"):
            answer = self.raw(f"POST {path} HTTP/1.1\r\nContent-Length: 19000000").recv(1000)
            self.assertIn(answer.split()[1], (b"401", b"403"))
        self.assertLess(time.monotonic() - begun, 10)
        self.assertEqual(self.ask("POST", "/api/login", {"password": "x" * 30_000})[0], 413)
        self.assertEqual(self.ask("POST", "/api/import", {"table": "x" * 900_000}), (401, {"error": "sign_in", "detail": ""}))
        self.desk.add("sweeper", TOOL)
        self.assertEqual(self.ask("POST", "/runner/sweeper/result?run=x", raw=b"x" * 21_000_000, X_Desk_Tool=self.desk.token("sweeper"))[0], 413)

    def test_a_visitor_no_thread_was_to_be_had_for_is_not_counted(self):
        start, self.server.handle_error = threading.Thread.start, lambda *a: None

        def none(thread):
            raise RuntimeError("can't start new thread")
        self.addCleanup(setattr, threading.Thread, "start", start)
        threading.Thread.start = none
        for _ in range(web.ONE + 5):
            with self.raw("GET /api/health HTTP/1.1") as s, contextlib.suppress(ConnectionError):
                s.recv(100)
        threading.Thread.start = start
        self.assertEqual((dict(self.server.guests), self.ask("GET", "/api/health")[0]), ({}, 200))

    def test_a_file_of_sessions_that_cannot_be_opened(self):
        self.sign_in()
        read, path = store.read, os.path.join("keys", "sessions.json")
        self.addCleanup(setattr, store, "read", read)
        store.read = lambda p, *a, **b: (_ for _ in ()).throw(PermissionError(13, "Permission denied")) if p.endswith(path) else read(p, *a, **b)
        self.assertEqual((self.ask("GET", "/api/home")[0], self.ask("GET", "/api/session")[1]["signed_in"]), (401, False))
        self.assertEqual(self.ask("POST", "/api/login", {"password": "correct horse"})[0], 200)

    def test_slow_visitors_do_not_shut_the_door(self):
        self.sign_in()
        slow = [self.raw("POST /api/login HTTP/1.1\r\nContent-Length: 1000", b"{") for _ in range(web.ONE - 5)]
        self.assertEqual(self.ask("GET", "/api/home")[0], 200)
        more = [self.raw("POST /api/login HTTP/1.1\r\nContent-Length: 1000", b"{") for _ in range(10)]
        try:
            said = more[-1].recv(100)
        except ConnectionError:   # Windows says so when something that was sent is still unread
            said = b""
        self.assertEqual(said, b"", "one visitor has only so many connections")
        for s in slow + more:
            s.close()
        for _ in range(100):
            if len(self.server.guests) == 0 or sum(self.server.guests.values()) < 5:
                break
            time.sleep(0.05)
        self.assertEqual(self.ask("GET", "/api/home")[0], 200)

    def test_a_body_has_one_time_for_all_of_it(self):
        handler = web.Handler.__new__(web.Handler)
        ours, theirs = socket.socketpair()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        handler.headers, handler.connection, handler.rfile, handler.body_read = {"Content-Length": "100"}, ours, ours.makefile("rb"), False
        self.addCleanup(handler.rfile.close)
        stop = threading.Event()

        def drip():
            while not stop.wait(0.05):
                theirs.send(b"x")
        threading.Thread(target=drip, daemon=True).start()
        with self.assertRaises(TimeoutError):
            handler._body(1000, 0.5)
        stop.set()

    def test_the_log_does_not_grow_with_every_request(self):
        for _ in range(20):
            self.assertEqual(self.raw("POST /runner/" + "a" * 5000 + "/hello HTTP/1.1\r\nContent-Length: \xb2").recv(1000).split()[1], b"403")
            self.assertEqual(self.raw("POST /api/login HTTP/1.1\r\nContent-Type: application/json\r\nContent-Length: \xb2").recv(1000).split()[1], b"411")
        self.assertEqual(self.said, [])
        for n in range(200):
            self.server.trouble("the same")
            self.server.trouble(f"another {n} " + "x" * 5000)
        self.assertEqual((len(self.said), max(map(len, self.said))), (50, 400))

    def test_what_nobody_can_read_is_not_sent(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/add", raw=b'{"id": "x", "description": {"name": "\\ud800"}}', Content_Type="application/json")[0], 400)
        self.assertEqual(self.ask("POST", "/api/seen", raw=b"[" * 5000, Content_Type="application/json")[0], 400)


class Work(Site):
    def test_from_the_servers_to_the_findings(self):
        server, url = standin.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/test", {"server": "radarr", "url": url, "key": standin.KEY})[1], {"code": "ok", "detail": "6.0.0"})
        for given, code in (({"url": url, "key": "wrong"}, "key_refused"), ({"url": url + "moved", "key": standin.KEY}, "redirects"), ({"url": "http://127.0.0.1:1", "key": "x"}, "no_answer"), ({"url": "file:///etc/passwd", "key": "x"}, "not_this_server")):
            self.assertEqual(self.ask("POST", "/api/test", {"server": "radarr", **given})[1]["code"], code)
        self.assertEqual(self.ask("POST", "/api/test", {"server": "radarr", "url": url})[1]["error"], "key_needed")
        status, kept = self.ask("POST", "/api/settings", {name: {"url": url, "key": standin.KEY} for name in ("radarr", "sonarr")})
        self.assertEqual((status, kept["servers"]["radarr"]["key_set"]), (200, True))
        self.assertNotIn(standin.KEY, json.dumps(kept))
        self.ask("POST", "/api/run", {"id": "library-check", "action": "check"})
        for _ in range(100):
            self.desk.tick(time.time())
            card = self.ask("GET", "/api/home")[1]["tools"][0]
            if card["state"] not in ("waiting", "starting", "running"):
                break
            time.sleep(0.1)
        self.assertEqual((card["state"], card["open"], card["new"]), ("finished", 2, 0))
        found = self.ask("GET", "/api/findings?levels=high&l=ar")[1]
        self.assertEqual([r["title"] for r in found["rows"]], ["Two <Discs>", "A Show"])
        self.assertEqual(found["rows"][0]["link"], url + "movie/11")
        row = found["rows"][0]
        self.assertEqual(self.ask("POST", "/api/aside", {"tool": row["tool"], "group": row["group"], "id": row["id"], "days": 30}), (200, {"before": {}}))
        for before in ([1], {"short": "x"}, {"short": True}):
            self.assertEqual(self.ask("POST", "/api/back", {"tool": row["tool"], "group": row["group"], "id": row["id"], "before": before})[0], 400)
        self.assertEqual(self.ask("POST", "/api/back", raw=json.dumps({"tool": row["tool"], "group": row["group"], "id": row["id"], "before": {"short": float("nan")}}).encode(), Content_Type="application/json")[0], 400)
        self.assertEqual(len(self.ask("GET", "/api/findings?levels=high")[1]["rows"]), 1)
        self.assertEqual(self.ask("GET", "/api/findings?aside=1")[1]["rows"][0]["title"], "Two <Discs>")
        address = self.ask("GET", "/api/tool?id=library-check")[1]["files"][0]
        self.session = ""
        status, text = self.ask("GET", address.split(str(self.server.server_port), 1)[1])
        self.assertEqual((status, "- 11" in text), (200, True))
        self.assertEqual(self.said, [])

    def test_a_tool_reports_with_its_own_word_only(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/api/add", {"id": "sweeper", "description": TOOL})[0], 200)
        word = self.desk.token("sweeper")

        def tool(what, raw=b"", token=word, name="sweeper"):
            return self.ask("POST", f"/runner/{name}/{what}", raw=raw, X_Desk_Tool=token)
        for token, name in (("", "sweeper"), ("wrong", "sweeper"), (word, "library-check"), (word, "kometa")):
            self.assertEqual(tool("hello", token=token, name=name)[0], 403)
        self.assertEqual(tool("hello", b"actions=run wipe\n"), (200, ""))
        self.assertEqual(self.ask("POST", "/api/run", {"id": "sweeper", "action": "run"})[1]["error"], "confirm")
        self.assertEqual(self.ask("POST", "/api/run", {"id": "sweeper", "action": "wipe", "confirm": True})[1]["error"], "confirm")
        run = self.ask("POST", "/api/run", {"id": "sweeper", "action": "wipe", "confirm": "sweeper"})[1]["run"]
        self.desk.tick(time.time())
        self.assertIn(f"id={run}\naction=wipe\n", tool("hello", b"actions=run wipe\n")[1])
        tool(f"output?run={run}&at=0", b"X-Plex-Token=abcdef1234567\nall done\n")
        tool(f"result?run={run}", result(100, (1, "high")))
        tool(f"done?run={run}&exit=0")
        self.assertEqual(self.ask("GET", "/api/output?id=sweeper")[1]["text"], "X-Plex-Token=[hidden]\nall done")
        self.assertEqual([r["title"] for r in self.ask("GET", "/api/findings")[1]["rows"]], ["Film 1"])
        self.ask("POST", "/api/token", {"id": "sweeper"})
        self.assertEqual(tool("hello")[0], 403)

    def test_bad_settings_change_nothing(self):
        self.sign_in()
        before = self.ask("GET", "/api/settings")[1]
        for given in ({"names": ["a b"]}, {"address": "ftp://x"}, {"message": {"on": True, "time": "8"}}, {"message": {"url": "x", "time": "08:00"}}, {"message": {"on": True, "url": "", "time": "08:00"}}, {"guard": {"more": ["not a tracker !!"]}}, {"guard": {"more": ["a.example.org, b.example.net"]}},
                      {"guard": {"free": ["example"]}}, {"radarr": {"url": "javascript:1", "key": "0123456789"}}, {"radarr": {"url": "http://192.168.1.10", "key": ""}}):
            self.assertIn(self.ask("POST", "/api/settings", given)[0], (400, 409), given)
        self.assertEqual(self.ask("GET", "/api/settings")[1], before)
        self.assertEqual(self.ask("POST", "/api/settings", {"guard": {"more": ["https://tracker.example.org:443/announce", " ", "http://[2001:db8::1]/x"]}})[0], 200)
        self.assertEqual(self.desk.settings["guard"]["more"], ["example.org", "2001:db8::1"])

    def test_a_tracker_in_the_own_network_has_a_name_without_a_dot(self):
        self.sign_in()
        guard = lambda **sites: (self.ask("POST", "/api/settings", {"guard": sites, "veil": ["x"]})[0], self.desk.settings["guard"])
        self.assertEqual(guard(more=["homebox"]), (400, {"more": [], "free": []}))   # as good as half a name
        self.assertEqual(guard(more=["http://homebox:8080/announce"]), (200, {"more": ["homebox"], "free": []}))
        self.assertEqual(guard(more=["homebox"]), (200, {"more": ["homebox"], "free": []}))   # as the page sends it again
        self.desk.torrents.rows = {"H": {"sites": ["example.org", "tower"]}}
        self.assertEqual(guard(more=["homebox"], free=["tower"]), (200, {"more": ["homebox"], "free": ["tower"]}))
        self.assertEqual(guard(more=["home box"])[0], 400)


FORMS = {"zero", "one", "two", "few", "many", "other"}
# As many of them as a language needs for whole numbers (CLDR, as Intl.PluralRules has it), and in which "one" is said of other numbers than 1 too: of 0, or of 21.
NEEDS = {"ar": FORMS, "de": {"one", "other"}, "en": {"one", "other"}, "es": {"one", "other"}, "fr": {"one", "other"}, "it": {"one", "other"}, "nl": {"one", "other"}, "pl": {"one", "few", "many", "other"},
         "pt": {"one", "other"}, "ru": {"one", "few", "many", "other"}, "tr": {"one", "other"}, "zh": {"other"}}
ONE_OF_MANY = {"fr", "pt", "ru"}


class Scripts(unittest.TestCase):
    """The scripts of the page share one scope, and nothing puts them together before a browser reads them."""

    def setUp(self):
        self.names = re.findall(r'<script src="(\w+)\.js" defer></script>', text_of(HERE, "static", "index.html"))
        self.texts = {name: text_of(HERE, "static", f"{name}.js") for name in self.names}

    def piece(self, script, name):
        """One function or constant, as it stands in that script."""
        return re.search(rf"^(?:const {name} = .*?;(?: +//[^\n]*)?$|(?:async )?function {name}\(.*?^\}}$)", self.texts[script], re.M | re.S)[0]

    def said(self, *lines):
        """What the last of these lines comes to. Node has no page, so this is for what needs none."""
        node = shutil.which("node")
        if not node:
            self.skipTest("Node is not installed")
        script = "(async () => {\n" + "\n".join(lines[:-1]) + f"\nconsole.log(JSON.stringify({lines[-1]}));\n}})();"
        done = subprocess.run([node, "-"], input=script, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return json.loads(done.stdout)

    def test_each_is_given_out(self):
        self.assertEqual([f"/{name}.js" for name in self.names], [path for path in web.FILES if path.endswith(".js")])

    def test_no_name_is_given_twice(self):
        """A second one of the same name would keep the whole script from running."""
        names = [name for text in self.texts.values() for name in re.findall(r"^(?:async )?(?:function|const|let|class) (\w+)", text, re.M)]
        self.assertGreater(len(names), 300)
        self.assertEqual(sorted({name for name in names if names.count(name) > 1}), [])

    def test_they_can_be_read_together(self):
        """Also the names that stand further on in a line are in one scope. Nothing of it is run."""
        whole = json.dumps("\n".join(self.texts.values()))
        self.assertIs(self.said(f"new (require('vm').Script)({whole})", "true"), True)
        twice = json.dumps("const one = 1, two = 2;\nconst three = 3, two = 4;")
        self.assertIn("two", self.said(f"let why; try {{ new (require('vm').Script)({twice}); }} catch (error) {{ why = error.message; }}", "why"))

    def test_where_an_address_of_before_leads(self):
        """A repair goes to the section that its name tells of, and what belongs to none to the first that is shown."""
        pieces = [self.piece("base", "SECTIONS"), self.piece("base", "shownSections"), self.piece("base", "sectionPlace"), self.piece("sections", "PARTS"), self.piece("app", "moved")]

        def leads(shown, *wheres):
            return self.said(f"const about = {{ sections: {json.dumps(dict.fromkeys(shown, True))} }};", *pieces, f"{json.dumps(wheres)}.map(where => moved(where.split('/').slice(1)))")
        table = {"#/fix": "#/films/fix", "#/fix/short": "#/films/fix/short", "#/fix/all/library-check.film_files.12": "#/films/fix/all/library-check.film_files.12", "#/fix/all/library-check.films.12/search": "#/films/fix/all/library-check.films.12/search",
                 "#/fix/all/library-check.files.7": "#/series/fix/all/library-check.files.7", "#/fix/all/library-check.gaps.7-2": "#/series/fix/all/library-check.gaps.7-2", "#/fix/all/another.things.1": "#/films/fix/all/another.things.1", "#/fix/poor/12": "#/films/fix/poor/12",
                 "#/sagas": "#/films/sagas", "#/sagas/more": "#/films/sagas/more", "#/tonight": "#/films/tonight", "": "", "#/": "", "#/down": "", "#/films/fix": "", "#/series/all": "", "#/log/faults": "", "#/films/copies": "", "#/films/12": "", "#/sources": ""}
        self.assertEqual(dict(zip(table, leads(("films", "series"), *table))), table)
        self.assertEqual(leads(("series", "music"), "#/fix", "#/fix/all/another.things.1", "#/fix/all/library-check.films.12", "#/sagas"), ["#/series/fix", "#/series/fix/all/another.things.1", "#/films/fix/all/library-check.films.12", "#/films/sagas"])
        self.assertEqual(leads(("music",), "#/fix"), ["#/films/fix"])   # which says that it is switched off

    def test_the_way_to_a_title(self):
        """By the number its server gives it, or by the name of its picture. An album, a clip and nothing at all have no such page."""
        pieces = [self.piece("base", name) for name in ("SECTIONS", "sectionPlace", "titlePlace", "titleOf")]
        self.assertEqual(self.said(*pieces, "['r12', 's3', 'l7', 'x', '', undefined, 'r', 'r1/../x'].map(titleOf).concat(titlePlace('sonarr', 3, 2, 60), titlePlace('lidarr', 3), titlePlace('radarr', 0))"),
                         ["#/films/12", "#/series/3", "", "", "", "", "", "", "#/series/3/2/60", "", ""])

    def test_a_name_may_stand_twice_in_a_sentence(self):
        """An element stands only in one place, so that one made for both would be missing from the first."""
        self.assertEqual(self.said(self.piece("base", "woven"), "const made = []", "[woven('{name} and {name}, {else}', { name: () => { made.push(made.length); return made.length; } }), woven('a {b}', { b: 'c' })]"), [["", 1, " and ", 2, ", ", "{else}", ""], ["a ", "c", ""]])

    def test_nothing_is_deleted_from_the_pages_about_copies(self):
        """They show and they remember. What is put into the bin can be put back, and only there something is deleted for good,
        after a question."""
        asked = {name: set(re.findall(r"\b(?:post|api)\('([^']+)'", self.texts[name])) for name in ("bin", "copies", "title", "origins")}
        self.assertEqual(asked, {"bin": {"bin/move", "bin/back", "bin/delete"}, "copies": {"copies/decided", "look"}, "title": set(), "origins": set()})
        self.assertRegex(self.texts["bin"], r"if \(!await ask\([^;]*\) return;\s*const [^;]*post\('bin/delete', \{[^}]*confirm: true")
        for name in ("copies", "title", "origins"):
            self.assertEqual(re.findall(r"btn[^']*\b(?:bad|away)\b", self.texts[name]), [], name)

    def test_what_was_not_done_is_read_in_its_own_section(self):
        """Somebody who closes the line above the films has not seen what failed for a series."""
        deed = {"what": "drop", "title": "", "state": "failed", "code": "", "detail": "", "at": 1, "end": 1, "server": "", "rows": []}
        book = [{**deed, "n": 9, "title": "One Film", "server": "radarr"}, {**deed, "n": 8, "title": "One Series", "server": "sonarr", "section": "series"}, {**deed, "n": 7, "title": "One Album", "server": "lidarr"},
                {**deed, "n": 6, "rows": [{**deed, "title": "Two Films", "section": "films"}, {**deed, "title": "Two Albums", "section": "music"}]}, {**deed, "n": 5, "title": "Nobody Knows"}]
        pieces = [self.piece("base", "SECTIONS"), self.piece("down", "DEEDS_HERE"), self.piece("down", "readSoFar"), self.piece("down", "undone")]

        def left(kept):
            return self.said(f"const localStorage = {{ getItem: () => {json.dumps(kept)} }};", *pieces, f"undone([], {json.dumps(book)}, readSoFar()).map(u => [u.title, u.server])")
        every = [["One Film", "radarr"], ["One Series", "sonarr"], ["One Album", "lidarr"], ["Two Films", "radarr"], ["Two Albums", "lidarr"], ["Nobody Knows", ""]]
        self.assertEqual(left(None), every)
        self.assertEqual(left('{"films": 9}'), [u for u in every if u[1] != "radarr"])
        self.assertEqual(left('{"": 9, "films": 9, "series": 7}'), [["One Series", "sonarr"], ["One Album", "lidarr"], ["Two Albums", "lidarr"]])
        self.assertEqual(left("7"), every[:2])   # one number for all of them, from a version before

    def test_a_name_is_shown_as_it_truly_is(self):
        """What is meant to stay unseen in a name is written out, and the ending set apart is the one that the desk goes by."""
        pieces = [self.piece("threats", name) for name in ("UNSEEN", "unseen", "spelled", "plainly", "threatParts")]
        written = {"Film\u202evkm.exe": "Film\u27e8U+202E\u27e9vkm.exe", "Film.mkv" + " " * 12 + ".exe": "Film.mkv\u2423\u00d712.exe", "Film.mkv\u3164\u3164\u00a0 .exe": "Film.mkv\u2423\u00d74.exe", "Film.mkv" + "." * 20 + "exe": "Film.mkv.\u00d720exe",
                   "a\u200bb\tc\u200f\u200f.exe": "a\u27e8U+200B\u27e9b\u27e8U+0009\u27e9c\u27e8U+200F\u27e9\u00d72.exe", "Film\U000e0041.exe": "Film\u27e8U+E0041\u27e9.exe", "A  Film... (2026).mkv": "A  Film... (2026).mkv",
                   "\u0641\u064a\u0644\u0645 \u200c2026.mkv": "\u0641\u064a\u0644\u0645 \u200c2026.mkv", "\u96fb\u5f71\U0001f3ac.mkv": "\u96fb\u5f71\U0001f3ac.mkv"}
        self.assertEqual(dict(zip(written, self.said(*pieces, f"{json.dumps(list(written))}.map(spelled)"))), written)
        self.assertEqual(self.said(*pieces, f"{json.dumps(['a' + chr(0x202e) + 'b', chr(0x200f) + 'c'])}.map(plainly)"), ["a\u27e8U+202E\u27e9b", "\u200fc"])   # on the other pages a mark that turns nothing stays as it is
        parts = {"Season 1/Film.mkv.exe": ["Season 1/", "Film.mkv", ".exe", ""], "a\\b.scr": ["a\\", "b", ".scr", ""], "setup.exe. .": ["", "setup", ".exe", ". ."], "setup.exe.part": ["", "setup", ".exe", ".part"], "setup.exe .!qB": ["", "setup", ".exe", " .!qB"], "setup.exe .": ["", "setup", ".exe", " ."],
                 "film. exe": ["", "film", ". exe", ""], "README": ["", "README", "", ""], "": ["", "", "", ""], "www.site.\u0643\u0648\u0645": ["", "www.site.\u0643\u0648\u0645", "", ""], ".exe": ["", "", ".exe", ""], "x.y/noending": ["x.y/", "noending", "", ""]}
        self.assertEqual(dict(zip(parts, self.said(*pieces, f"{json.dumps(list(parts))}.map(threatParts)"))), parts)
        for name, (folder, _, ending, _) in parts.items():
            self.assertEqual(ending[1:].strip().lower(), threats._parts(name[len(folder):])[1], name)

    def test_what_may_be_the_only_copy_is_asked_about_twice(self):
        """Nothing goes before both questions have a yes, and the second is for one alone. Another reason is no question."""
        pieces = [self.piece("down", name) for name in ("askOnly", "onlyCopy", "drop")] + [self.piece("threats", name) for name in ("unseen", "plainly")] + [self.piece("torrents", name) for name in ("torrentAct", "torrentRemove")]
        page = """const asked = [], sent = [], told = [], t = key => key, gap = () => ' ', many = (what, n) => `${n} ${what}`, measured = n => [String(n), 'B'], size = String, phrase = key => key, because = code => code, why = because, follow = () => {}, tell = words => told.push([words].flat(9).join(''));
            const h = (tag, given, ...inside) => ({ tag, ...given, inside, checked: false, addEventListener() {}, toString() { return inside.flat(9).filter(Boolean).join(''); } }), ask = async text => { asked.push([text].flat(9).filter(Boolean).join('')); return answers.shift(); }, portions = rows => [rows];
            const needs = [], tick = text => [text].flat(9).forEach(x => { if (x?.tag === 'label') needs.push(x.inside[0].required === true); }), post = async (path, body) => { sent.push([path, body.only === true]); return path === 'drop' ? { work: body.only ? ['w'] : [], kept: body.only ? [] : body.rows.map(r => ({ ...r, why: reason, detail: '' })) } : { done: body.only ? 1 : 0, kept: body.only ? [] : body.ids.map(id => ({ id, name: '', why: reason })) }; };"""

        def went(act, answers, reason="only_copy"):
            return self.said(f"const answers = {json.dumps(answers)}, reason = {json.dumps(reason)};", page, *pieces, f"await {act}.then(done => [!!done, sent.map(x => x[1]), asked.map(x => ['only_ask', 'only_unknown_some', 'only_unknown'].filter(key => x.includes(key))[0] || ''), told.length])")
        one, two = "{server: 'radarr', n: 1, size: 5, title: 'A', release: 'A'}", "{server: 'radarr', n: 2, size: 5, title: '', release: 'B'}"
        drop, take = (lambda *rows: f"drop([{', '.join(rows)}], async () => {{}})"), (lambda *ids: f"torrentAct('remove', {json.dumps([{'hash': i} for i in ids])}, {{ files: true }}, true)")
        self.assertEqual(went(drop(one), [True, True]), [True, [False, True], ["", "only_ask"], 1])
        self.assertEqual(went(drop(one), [True, False]), [False, [False], ["", "only_ask"], 0])
        self.assertEqual(went(drop(one), [False]), [False, [], [""], 0])
        self.assertEqual(went(drop(one), [True], "busy"), [True, [False], [""], 1])
        self.assertEqual(went(drop(one, two), [True]), [True, [False], ["only_unknown_some"], 1])   # of several nothing is asked again: the answer says which were left
        self.assertEqual(went(drop(two), [True, True])[2], ["only_unknown", "only_ask"])
        self.assertEqual(went(drop(two.replace("title: ''", "title: '', copy: 'has'")), [True, True])[2], ["", "only_ask"])   # somebody has looked into it since
        self.assertEqual(went(take("a"), [True]), [True, [False, True], ["only_ask"], 1])
        self.assertEqual(went(take("a"), [False]), [False, [False], ["only_ask"], 0])
        self.assertEqual(went(take("a", "b"), []), [False, [False], [], 1])
        self.assertIn("required: true", self.piece("down", "askOnly"))   # the dialog does not take a yes without the tick

    def test_every_address_leads_to_a_page(self):
        sections = re.search(r"^const SECTIONS = \{(.*)\};$", self.texts["base"], re.M)[1]
        places = set(re.findall(r"\w+: \['(\w+)'", sections))
        pages = places | {""} | set(re.findall(r"(\w+): (?:\w+Page|\(mine)", re.search(r"^const PAGES = \{(.*?)\};$", self.texts["app"], re.M | re.S)[1]))
        self.assertEqual(places, {"films", "series", "music", "videos"})
        self.assertLess({"down", "torrents", "space", "sources", "security", "apps", "tools", "log", "settings", "more"}, pages)
        self.assertEqual(sorted({where for text in self.texts.values() for where in re.findall(r"'#/(\w*)", text)} - pages), [])
        moved = re.search(r"^function moved\(.*?^\}$", self.texts["app"], re.M | re.S)[0]
        for where in ("fix", "sagas", "tonight"):   # pages of their own in versions before, and still in somebody's bookmarks
            self.assertIn(f"'{where}'", moved)

    def test_every_drawing_is_there(self):
        drawings = set(re.findall(r"^  (\w+): '", re.search(r"^const ICONS = \{$(.*?)^\};$", self.texts["base"], re.M | re.S)[1], re.M))
        asked = {name for text in self.texts.values() for name in re.findall(r"\bicon\('(\w+)'", text)} | {"film", "series", "music", "video"}
        self.assertEqual(sorted(asked - drawings), [])


class Language(unittest.TestCase):
    """A sentence that is missing shows as its key, which only a visitor would see."""

    def setUp(self):
        self.tables = {n: Words(n, web.WORDS).table for n in available(web.WORDS)}
        self.page = "".join(text_of(HERE, "static", f"{n}.js") for n in ("base", "library", "sections", "down", "torrents", "threats", "bin", "copies", "title", "origins", "apps", "tools", "log", "app"))

    def test_the_languages_say_the_same_things(self):
        def shape(value):
            return {k: shape(v) for k, v in value.items() if k != "counted"} if isinstance(value, dict) else sorted(re.findall(r"\{\w+\}", value))
        for name in available(web.WORDS):
            self.assertEqual(shape(json.loads(text_of(web.WORDS, f"{name}.json"))), shape(json.loads(text_of(web.WORDS, "en.json"))), name)

    def test_what_is_counted_has_every_form_its_language_needs(self):
        english = self.tables["en"]["counted"]
        for name in available(web.WORDS):
            table = json.loads(text_of(web.WORDS, f"{name}.json"))["counted"]
            self.assertEqual(set(table), set(english), name)
            for what, forms in table.items():
                self.assertEqual(set(forms) | {"zero"}, NEEDS[name] | {"zero"}, f"{name}: {what}")   # without one of its own, zero is said like the rest
                numbered = "{count}" in english[what]["other"]
                for form, text in forms.items():
                    self.assertLessEqual(set(re.findall(r"\{\w+\}", text)), set(re.findall(r"\{\w+\}", english[what]["other"])), f"{name}: {what}, {form}")
                    if numbered and (form not in ("zero", "one", "two") or form == "one" and name in ONE_OF_MANY):
                        self.assertIn("{count}", text, f"{name}: {what}, {form}: which number it is, is not said")

    def test_no_sentence_stands_there_twice(self):
        def once(pairs):
            self.assertEqual(sorted(k for k, _ in pairs), sorted({k for k, _ in pairs}))
            return dict(pairs)
        for name in available(web.WORDS):
            json.loads(text_of(web.WORDS, f"{name}.json"), object_pairs_hook=once)

    def test_every_word_the_page_asks_for_is_there(self):
        table = self.tables["en"]
        used = set(re.findall(r"\b(?:t|sentence)\('(\w+)'", self.page))
        self.assertGreater(len(used), 100)
        begun = {k for k in used if k.endswith("_")}   # the rest of these is chosen while the page is drawn
        self.assertEqual(sorted(k for k in begun if not any(name.startswith(k) for name in table)), [])
        self.assertEqual(sorted(k for k in used - begun if not isinstance(table.get(k), str)), [])
        self.assertEqual(sorted(k for k in set(re.findall(r"\bof\('(\w+)'", self.page)) if not any(isinstance(v, dict) and (name == k or k.endswith("_") and name.startswith(k)) for name, v in table.items())), [])
        self.assertEqual(sorted(k for k in set(re.findall(r"\bmany\('(\w+)'", self.page)) if not any(name == k or k.endswith("_") and name.startswith(k) for name in table["counted"])), [])

    def test_every_error_and_state_has_its_sentence(self):
        source = "".join(text_of(HERE, n) for n in ("web.py", "desk.py", "access.py", "views.py", "shelf.py", "arr.py", "wire.py", "stuck.py", "crates.py", "sections.py", "torrents.py", "apps.py", "threats.py", "origins.py", "title.py", "bins.py"))
        codes = set(re.findall(r'(?:Answer\(\d+, |[Rr]efused\(|ValueError\(|Silent\(|Packed\()"([a-z_]+)"', source)) - {"tool_refused"}   # that one goes to a tool
        codes |= set(re.findall(r'(?:_need|Wrong)\([^\n]*, "([a-z_]+)"\)(?: from None)?$', text_of(HERE, "addons.py"), re.M))
        self.assertIn("not_github", codes)
        self.assertEqual(sorted(codes - set(self.tables["en"]["errors"]) - set(self.tables["en"]["cannot"])), [])
        self.assertEqual(sorted(set(self.tables["en"]["app_silent"]) - set(re.findall(r'Silent\("([a-z_]+)"', source))), [])   # what a card can be silent for
        table, deeds = self.tables["en"], set(re.findall(r'(?:deed|begin)\("([a-z_]+)"', source + text_of(HERE, "records.py"))) - {"log_read"}
        deeds |= web.PLAIN | set(web.TOOLS) - {"held"} | {"held_yes", "held_no", "logout", "logout_all", "server_set", "server_removed", "settings", "test", "app", "desk_updated", "desk_started", "held", "torrent_settings", "threats_trust", "threats_trust_back", "threats_again", "threats_again_all", "copies_both", "copies_later", "copies_back"}
        deeds |= {f"torrents_{what}" for what in torrents.METHODS} | {"torrents_remove_files"} | {f"decide_{what}" for what in ("fine", "parts", "hidden", "back")} | {"torrent_port_test", "torrent_blocklist_update"} | set(records.OLDER.values())
        self.assertEqual(sorted(deeds ^ set(table["deeds"])), ["other"])
        faults = set(re.findall(r'\bfault\("([a-z_]+)"', source + text_of(HERE, "records.py"))) | set(records.AWAY) | {"server_said"}
        self.assertEqual(sorted(faults ^ set(table["faults"])), ["other"])
        told = set(re.findall(r'"code": "([a-z_]+)"', source)) - {"ok", "damaged", "code", "tool", "unread"}
        tests = set(table["tests"]) - {"ok"}
        self.assertEqual(sorted(code for code in tests if f'"{code}"' not in source), [])
        self.assertEqual(sorted({f"test_{code}" for code in tests} - set(table["log_reasons"])), [])
        reasons = set(re.findall(r'(?:end|deed)\([^)\n]*"(?:done|odd|refused|failed|broken)", "([a-z_]+)"', source + text_of(HERE, "records.py")))
        self.assertGreater(len(reasons), 5)
        words = [set(table[name]) for name in ("log_reasons", "errors", "cannot", "why", "app_said")]
        self.assertEqual(sorted(code for code in (reasons | told) - tests - {"code"} if not any(code in w for w in words)), [])
        self.assertEqual(sorted(set(table["log_help"]) - set.union(*words)), [])
        self.assertEqual(sorted({f"run_{state}" for state in ("failed", "exit", *records.ENDS)} - {"run_finished", "run_stopped", "run_skipped"} - set(table["log_reasons"])), [])
        self.assertEqual(sorted(set(records.SURE) | {"runs", "all", "now", "over", "order"}), sorted(table["log_states"]))
        from mediacontrol.engine import WHY
        self.assertEqual(sorted(set(WHY.values()) - set(self.tables["en"]["why"])), [])
        from mediacontrol.judge import STATES
        self.assertEqual(sorted(set(STATES) - set(self.tables["en"]["states"])), [])


if __name__ == "__main__":
    unittest.main()
