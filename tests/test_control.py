# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The pages for the downloads, the torrents and the other programs, asked as a browser asks them."""
import base64
import json
import threading
import time
from unittest import mock

from mediacontrol import access, web
from mediacontrol.wire import Silent
from tests import apps, library, test_stuck, test_web, transmission
from tests.transmission import KEY, PRIVATE


class Control(test_stuck.Place):
    """A desk with a library, a Transmission and a Lidarr, all made up, behind its own door."""
    ask, sign_in = test_web.Site.ask, test_web.Site.sign_in

    def setUp(self):
        super().setUp()
        self.server = web.Server(("127.0.0.1", 0), self.desk, access.Access(self.desk.data), lambda line: None)
        threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.session = ""
        self.sign_in()

    def get(self, path, status=200):
        said, answer = self.ask("GET", "/api/" + path)
        self.assertEqual(said, status, answer)
        return answer

    def post(self, path, body, status=200):
        said, answer = self.ask("POST", "/api/" + path, body)
        self.assertEqual(said, status, answer)
        return answer

    def fresh(self):
        self.shelf.queue(time.time(), 0)
        self.desk.torrents.asked = 0   # where the reading before took long, the next one would have to wait
        self.desk.torrents.all(time.time(), 0)


class Downloads(Control):
    def setUp(self):
        super().setUp()
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file", files=["film.mkv"])
        self.came(2, "Kept.2010.1080p-GRP", None, "Unknown Movie", share={"private": True, "host": PRIVATE})
        self.fresh()

    def test_where_each_one_is_from_and_only_those_of_one_site(self):
        page = self.get("downloads")
        self.assertEqual((sorted(map(tuple, page["sites"])), page["transmission"]), ([("example.com", 1, False), ("example.org", 1, True)], True))
        rows = [r for g in self.get("downloads?site=example.org")["stuck"] for r in g["rows"]]
        self.assertEqual([(r["n"], r["source"]["guarded"]) for r in rows], [(2, True)])

    def test_one_is_looked_into(self):
        about = self.get("examine?server=radarr&n=1")
        self.assertEqual((about["source"]["site"], about["can"]["drop"], about["files"]["from"]), ("example.com", "", "disk"))
        self.assertEqual(self.get("examine?server=radarr&n=2")["can"]["drop"], "guarded")
        self.assertNotIn(KEY, json.dumps(about))
        self.get("examine?server=radarr&n=99", 409)
        self.get("examine?server=radarr&n=x", 400)
        self.get("examine?server=plex&n=1", 409)

    def test_nothing_is_deleted_without_a_word(self):
        rows = [{"server": "radarr", "n": 1}, {"server": "radarr", "n": 2}]
        self.assertEqual(self.post("drop", {"rows": rows}, 409)["error"], "confirm")
        self.assertEqual(self.deleted(), [])
        for bad in ({}, {"rows": []}, {"rows": [1]}, {"rows": [{"server": "radarr", "n": "x"}]}, {"rows": [{"server": "radarr", "n": True}]}):
            self.post("drop", {**bad, "confirm": True}, 400)
        done = self.post("drop", {"rows": rows, "confirm": True})
        self.ended(done["work"])
        self.assertEqual(([k["n"] for k in done["kept"]], [name for name, _ in self.deleted()]), ([2], ["queue/1"]))

    def test_the_only_copy_is_asked_about_once_more(self):
        """The first answer is a question, and that is nothing for the book. Of many nobody can be asked, so there it is."""
        self.came(3, "Great.Voyage.II.2013.1080p-GRP", 4, "Movie title mismatch", files=["film.mkv"])
        self.fresh()
        book, rows, wish = self.desk.records, [{"server": "radarr", "n": 3}], {"confirm": True, "block": True}
        before = book.page("deeds")["count"]
        self.assertEqual(self.get("examine?server=radarr&n=3")["copy"], "only")
        for only in ({}, {"only": False}, {"only": 1}, {"only": "true"}):
            self.assertEqual(self.post("drop", {"rows": rows, **wish, **only}), {"work": [], "kept": [{"server": "radarr", "n": 3, "title": "Great Voyage II", "why": "only_copy", "detail": ""}]})
        self.assertEqual((self.deleted(), book.page("deeds")["count"]), ([], before))
        done = self.post("drop", {"rows": rows + [{"server": "radarr", "n": 2}], **wish, "only": True})
        self.assertEqual({k["n"]: k["why"] for k in done["kept"]}, {3: "only_copy", 2: "guarded"})
        self.assertEqual((book.page("deeds")["count"], [r["code"] for r in book.page("deeds")["rows"][0]["rows"]]), (before + 1, ["only_copy", "guarded"]))
        self.assertEqual(self.ended(self.post("drop", {"rows": rows, **wish, "only": True})["work"])[0]["state"], "done")
        self.assertEqual([(name, query["blocklist"]) for name, query in self.deleted()], [("queue/3", "true")])

    def test_files_are_taken_in_only_as_they_were_shown(self):
        for files in (None, [], [{"path": "/x"}], [{"path": "/x", "ids": ["1"], "has": []}], [{"path": 5, "ids": [1], "has": []}]):
            self.post("take", {"server": "sonarr", "n": 1, "files": files, "confirm": True}, 400)
        self.assertEqual(self.post("take", {"server": "sonarr", "n": 1, "files": [{"path": "/x", "ids": [1], "has": []}]}, 409)["error"], "confirm")

    def test_what_it_may_be(self):
        self.assertIsInstance(self.post("who", {"server": "radarr", "n": 1, "words": "The Dubbed One"})["rows"], list)
        self.assertEqual(self.post("unpack", {"server": "radarr", "n": 1}, 409)["error"], "not_packed")


class Torrents(Control):
    def setUp(self):
        super().setUp()
        self.client.torrents = {t["id"]: t for t in transmission.torrents()}
        self.fresh()

    def test_the_list_and_one_of_it(self):
        page = self.get("torrents?state=all&sort=name&back=0")
        self.assertEqual((page["set"], page["count"], page["states"]["all"]), (True, 10, 10))
        self.assertEqual([r["id"] for r in self.get("torrents?words=loading%20film")["rows"]], [3])
        self.assertEqual({r["site"] for r in self.get("torrents?site=example.org")["rows"]}, {"example.org"})
        one = self.get("torrent?id=1")
        self.assertEqual((one["guarded"], len(one["file_rows"])), (True, 2))
        self.assertNotIn(KEY, json.dumps([page, one, self.get("torrent-settings")]))
        self.get("torrent?id=x", 404)
        self.assertEqual(self.get("torrent?id=77", 409)["error"], "gone")

    def test_what_moves(self):
        self.assertEqual(sorted(r["id"] for r in self.get("pulse?ids=3,1")["rows"]), [1, 3])
        self.get("pulse?ids=")
        self.get("pulse?ids=" + ",".join("1" * 101), 400)
        self.get("pulse?ids=a", 400)

    def test_guarded_ones_are_left_alone(self):
        done = self.post("torrents", {"what": "stop", "ids": [1, 2]})
        self.assertEqual((done["done"], [(k["id"], k["why"]) for k in done["kept"]]), (1, [(1, "guarded")]))
        self.assertEqual(self.post("torrents", {"what": "stop", "ids": ["03" * 20, "01" * 20]})["done"], 1)
        self.assertEqual(self.post("torrents", {"what": "remove", "ids": [2], "value": {"files": True}}, 409)["error"], "confirm")
        for bad in ([], ["1"], ["03" * 19], None, [True], list(range(501))):
            self.post("torrents", {"what": "stop", "ids": bad}, 400)

    def test_the_only_copy_is_asked_about_once_more(self):
        name = "Great.Voyage.II.2013.1080p-GRP"
        self.client.torrents |= {20: transmission.torrent(20, name), 21: transmission.torrent(21, name + ".2")}
        self.desk.torrents.asked = 0   # it was read a moment ago
        self.fresh()
        self.assertEqual({r["id"]: r["known"] for r in self.get("torrents?state=all")["rows"]}, {**dict.fromkeys(range(1, 11), False), 20: True, 21: True})
        self.assertEqual((self.get("torrent?id=20")["known"], self.get("torrent?id=2")["known"]), (True, False))
        book, wish = self.desk.records, {"what": "remove", "value": {"files": True}, "confirm": True}
        before, left = book.page("deeds")["count"], [{"id": 20, "name": name, "why": "only_copy"}]
        for only in ({}, {"only": "yes"}):
            self.assertEqual(self.post("torrents", {**wish, "ids": ["14" * 20], **only}), {"done": 0, "kept": left})
        self.assertEqual(book.page("deeds")["count"], before)
        self.assertEqual(self.post("torrents", {**wish, "ids": ["14" * 20, "02" * 20], "only": True}), {"done": 1, "kept": left})
        self.assertEqual({k: book.page("deeds")["rows"][0][k] for k in ("what", "state", "code")}, {"what": "torrents_remove_files", "state": "part", "code": "only_copy"})
        self.assertEqual(self.post("torrents", {**wish, "ids": ["14" * 20], "only": True}), {"done": 1, "kept": []})
        self.assertEqual(self.post("torrents", {**wish, "ids": ["15" * 20], "value": {"files": False}}), {"done": 1, "kept": []})

    def test_one_is_added(self):
        self.post("torrent-add", {"link": "ftp://somewhere"}, 409)
        with mock.patch.object(type(self.desk.torrents), "add", return_value={"id": 1, "name": "A", "hash": "B", "twice": False, "held": ""}) as add:
            large = base64.b64encode(bytes(2_000_000)).decode()   # larger than what a page usually may send
            self.assertEqual(self.post("torrent-add", {"file": large})["name"], "A")
        self.assertEqual(add.call_args.args[0]["file"], large)

    def late(self, *methods):
        """Transmission does what these say, and its answer does not come in time. After that it says nothing any more."""
        real, given = type(self.desk.torrents._server()).call, []

        def call(server, method, *args, **more):
            if given:
                raise Silent("server_slow", "Transmission")
            out = real(server, method, *args, **more)
            if method in methods:
                given.append(method)
                if methods[-1] == "":
                    raise Silent("server_slow", "Transmission", True)
            return out
        return mock.patch.object(type(self.desk.torrents._server()), "call", call)

    def entry(self):
        return {k: self.desk.records.page("deeds")["rows"][0][k] for k in ("what", "state", "code", "title")}

    def test_what_was_done_does_not_look_failed(self):
        """Only the questions after an order were not answered."""
        with self.late("session-set"):
            self.assertTrue(self.post("torrent-settings", {"values": {"alt-speed-enabled": True}})["set"])
        self.assertEqual((self.entry()["state"], self.client.settings["alt-speed-enabled"]), ("done", True))
        self.client.brings["magnet:?xt=urn:btih:" + "4d" * 20] = transmission.torrent(77, "New.Film.2020")
        with self.late("torrent-add"):
            self.assertEqual(self.post("torrent-add", {"link": "magnet:?xt=urn:btih:" + "4d" * 20})["held"], "not_looked")
        self.assertEqual(self.entry(), {"what": "torrent_add", "state": "odd", "code": "not_looked", "title": "New.Film.2020"})
        self.fresh()
        with self.late("torrent-stop", ""):
            self.post("torrents", {"what": "stop", "ids": [2]}, 502)
        self.assertEqual((self.entry()["state"], self.entry()["code"], self.client.torrents[2]["status"]), ("broken", "sent_unheard", 0))

    def test_a_torrent_that_is_hidden_is_not_named_in_the_book(self):
        self.desk.settings["veil"] = ["music"]
        self.fresh()
        self.post("torrents", {"what": "stop", "ids": [7]})
        self.assertNotIn("Twin", json.dumps(self.desk.records.page("deeds")))

    def test_a_word_is_no_yes(self):
        self.assertEqual(self.post("torrents", {"what": "remove", "ids": [2], "value": {"files": True}, "confirm": "false"}, 409)["error"], "confirm")
        self.assertEqual(self.client.changes(), [])

    def test_the_hours_of_sharing_that_a_tracker_asks_for(self):
        self.post("settings", {"share_hours": {"https://tracker.example.org/announce": 72, "example.com": 0, "": 5}})
        self.assertEqual((self.get("settings")["share_hours"], self.get("torrent-settings")["share_hours"]), ({"example.org": 72}, {"example.org": 72}))
        self.assertEqual({r["asks"] for r in self.get("torrents?site=example.org")["rows"]}, {72})
        self.post("settings", {"guard": {"free": []}})
        self.assertEqual(self.desk.settings["share_hours"], {"example.org": 72})
        for wrong in ([], {"example.org": -1}, {"example.org": "72"}, {"example.org": True}, {"example.org": 10_001}):
            self.post("settings", {"share_hours": wrong}, 400)
        self.post("settings", {"share_hours": {}})
        self.assertEqual({r["asks"] for r in self.get("torrents")["rows"]}, {0})

    def test_half_of_the_guard_leaves_the_other_half(self):
        self.post("settings", {"guard": {"more": ["example.com"], "free": ["example.org"]}})
        self.post("settings", {"guard": {"free": []}})
        self.assertEqual(self.desk.settings["guard"], {"more": ["example.com"], "free": []})
        for given in ({"guard": {"more": "example.net"}}, {"guard": {"more": 5}}, {"guard": {"more": None}}, {"guard": {"more": []}, "names": ["not a name!"]}):
            self.post("settings", given, 400)   # nothing of it is taken over, in the memory neither
        self.assertEqual(self.desk.settings["guard"], {"more": ["example.com"], "free": []})

    def test_its_settings_and_whom_the_desk_guards(self):
        now = self.get("torrent-settings")
        self.assertEqual((now["set"], [g[0] for g in now["guarded"]]), (True, ["example.org"]))
        self.assertTrue(self.post("torrent-settings", {"values": {"speed-limit-down-enabled": True}})["set"])
        self.assertTrue(self.client.settings["speed-limit-down-enabled"])
        self.post("torrent-settings", {}, 400)
        self.assertEqual(self.post("torrent-settings", {"act": "port-test"})["said"], "open")
        self.post("settings", {"guard": {"more": ["https://tracker.example.com/announce", ""], "free": []}, "veil": [" music "]})
        self.assertEqual((self.desk.settings["guard"]["more"], self.desk.settings["veil"]), (["example.com"], ["music"]))
        self.assertEqual(self.post("torrents", {"what": "stop", "ids": [2]})["kept"][0]["why"], "guarded")

    def test_before_it_is_entered(self):
        self.post("settings", {"transmission": {"url": "", "key": ""}})
        self.assertEqual((self.get("torrents"), self.get("torrent-settings"), self.get("downloads")["transmission"]), ({"set": False}, {"set": False}, False))
        self.assertEqual(self.post("torrents", {"what": "stop", "ids": [1]}, 409)["error"], "setup")
        self.get("settings")


class Programs(Control):
    def setUp(self):
        super().setUp()
        self.rest = apps.House()
        server, self.door = apps.start(self.rest)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

    def enter(self, *names):
        for name in names:
            self.post("settings", {name: {"url": f"{self.door}/{name}", "key": apps.KEYS[name]}})

    def test_each_is_entered_tried_and_shown(self):
        self.enter("prowlarr", "bazarr")
        self.assertEqual(self.post("test", {"server": "prowlarr", "url": f"{self.door}/prowlarr", "key": ""})["code"], "ok")
        self.assertEqual(self.post("test", {"server": "prowlarr", "url": f"{self.door}/prowlarr", "key": "a-wrong-key-0123"})["code"], "key_refused")
        self.assertEqual(self.post("test", {"server": "bazarr", "url": f"{self.door}/elsewhere", "key": ""}, 409)["error"], "key_needed", "a key that is kept does not go to another address")
        cards = {c["id"]: c for c in self.get("apps")["apps"]}
        self.assertEqual((cards["prowlarr"]["state"], cards["bazarr"]["state"], cards["sabnzbd"]["state"]), ("up", "up", "unset"))
        self.assertNotIn("HIDDEN", json.dumps([cards, self.get("board?app=prowlarr"), self.get("board?app=bazarr")]))

    def test_lidarr_is_tried_at_its_own_address(self):
        about = {"server": "lidarr", "url": self.url, "key": library.KEY}
        self.assertEqual((self.post("test", about), self.post("test", {**about, "key": "a-wrong-key-0123"})["code"]), ({"code": "ok", "detail": "6.0.0"}, "key_refused"))

    def test_of_settings_that_are_refused_nothing_stays(self):
        before = json.dumps(self.desk.settings)
        for given in ({"names": ["nas.example"], "address": "nas:8780"}, {"limit": 55, "names": ["not a name!"]}, {"veil": ["x"], "folders": [["a", "b"]]}, {"folders": [["/a", "/b"]], "message": {"time": "99:99"}},
                      {"language": "ar", "guard": {"more": ["example.net"]}, "prowlarr": {"url": "http://127.0.0.1:9", "key": KEY}, "names": ["not a name!"]}, {"limit": 55, "prowlarr": {"url": "nas:9696", "key": KEY}}):
            self.post("settings", given, 400)
            self.assertEqual(json.dumps(self.desk.settings), before, given)
        self.assertEqual(self.post("settings", {"names": ["nas.example"], "limit": 55})["limit"], 55)

    def test_a_test_while_the_address_changes(self):
        """The key that is kept is not for the address that is asked."""
        said = []
        asks = threading.Thread(target=lambda: said.append(self.ask("POST", "/api/test", {"server": "radarr", "url": self.url})))
        with self.desk.lock:
            asks.start()
            time.sleep(.3)
            self.desk.set_server("radarr", "http://127.0.0.1:9", "another-key")
        asks.join(10)
        self.assertEqual([(status, answer["error"]) for status, answer in said], [(409, "key_needed")])

    def test_a_change_that_is_refused_writes_no_key(self):
        """A new key would go to the old address with the next question."""
        self.enter("prowlarr")
        for given in ({"prowlarr": {"url": "http://127.0.0.1:9", "key": "a-new-key-0123", "page": "nas:9696"}}, {"transmission": {"url": "http://127.0.0.1:9", "key": "", "user": "", "page": "nas:9091"}}):
            self.assertEqual(self.post("settings", given, 400)["error"], "address")
        self.assertEqual((self.desk.key("prowlarr"), self.desk.key("transmission")), (apps.KEYS["prowlarr"], transmission.PASSWORD))

    def test_no_key_in_what_a_tool_writes(self):
        self.enter("prowlarr", "slskd")
        self.assertTrue({library.KEY, apps.KEYS["prowlarr"], apps.KEYS["slskd"]} <= set(self.desk.hidden("check")))

    def test_what_is_nobody_and_nothing(self):
        self.post("app", {"app": ["prowlarr"], "act": "x"}, 404)
        for server in ([], {"a": 1}, None):
            self.post("test", {"server": server}, 400)

    def test_something_is_done_in_one(self):
        self.enter("prowlarr")
        self.post("app", {"app": "prowlarr", "act": "switch", "id": "1", "value": False})
        self.assertEqual([call[:2] for call in self.rest.did("prowlarr")][0][0], "PUT")
        self.assertEqual(self.post("app", {"app": "prowlarr", "act": "nonsense"}, 409)["error"], "no_action")
        self.post("app", {"app": "nobody", "act": "x"}, 404)
        self.get("board?app=nobody", 404)
        self.assertEqual(self.get("board?app=sabnzbd", 409)["error"], "setup")

    def test_transmission_with_its_name_and_word(self):
        url = self.desk.settings["servers"]["transmission"]["url"]
        self.assertEqual(self.post("test", {"server": "transmission", "url": url, "key": "", "user": transmission.USER})["code"], "ok")
        self.assertEqual(self.post("test", {"server": "transmission", "url": url, "key": "wrong", "user": transmission.USER})["code"], "key_refused")
        self.assertEqual(self.post("test", {"server": "transmission", "url": url, "key": "", "user": "another"}, 409)["error"], "key_needed")

    def test_folders_under_other_names(self):
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file", files=["film.mkv"])
        self.fresh()
        settings = self.get("settings")
        self.assertEqual([(r["path"], r["read"]) for r in settings["rights"]], [("/downloads", True)])
        self.post("settings", {"folders": [["downloads", "/x"]]}, 400)
        self.post("settings", {"folders": [["/downloads", "/nowhere/at/all"]]})
        self.assertEqual([(r["path"], r["read"]) for r in self.get("settings")["rights"]], [("/downloads", False)])
        self.assertNotIn(library.KEY, json.dumps(settings))
