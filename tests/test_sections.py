# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The sections of the library: what is switched off stands nowhere any more, and what protects the library still knows it.
One house has all four kinds. Each is hidden in turn, and every question a page can ask is asked."""
import contextlib
import io
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from mediacontrol import look, origins, rooms, sections, store, stuck, threats, web
from mediacontrol.desk import Desk, Refused
from mediacontrol.wire import Silent
from tests import apps, library, test_control
from tests.histories import History
from tests.library import GB
from tests.transmission import PRIVATE, torrent

# Words that stand in the titles of one section only, and in the names of its downloads, and how many films and episodes the check counted.
NAMED = {"films": ("The Dubbed One", "Étoile", "Great Voyage", "Night Fear", "Film 1", "86420", "films-site"), "series": ("A Show", "97531", "series-site"), "music": ("A Band", "An Album", "First Album"), "other": ("Summer at the Lake", "Winter in the Hills")}
COUNTED = [{"code": "films", "label": "Films", "value": 86420}, {"code": "episodes", "label": "Episodes", "value": 97531}]
WORKS = {"radarr": "The Dubbed One", "sonarr": "A Show", "lidarr": "An Album"}   # one of each was tried and failed


def said(answer) -> str:
    return json.dumps(answer, ensure_ascii=False).replace(".", " ")


def finding(group, number, title, link, code="dub_only"):
    return {"group": group, "id": str(number), "level": "high", "title": title, "where": "", "file": "", "link": link and {"server": link[0], "path": link[1]}, "notes": [{"code": code, "name": "Name", "text": "Text"}]}


FOUND = [finding("film_files", 10, "The Dubbed One", ("radarr", "/movie/1001")), finding("film_files", 50, "Night Fear", ("radarr", "/movie/1005"), "short"), finding("files", 77, "A Show", ("sonarr", "/series/a-show"), "low"),
         finding("gaps", 3, "A Show", ("sonarr", "/series/a-show"), "gap"), finding("film_files", 30, "Great Voyage", ("radarr", "/movie/1003"), "long"), finding("files", 78, "A Show", ("sonarr", "/series/a-show"), "other")]


class House(test_control.Control):
    """A desk with everything: Radarr, Sonarr and Lidarr each with a house of its own, Plex, Bazarr, SABnzbd and slskd
    behind another door, and a Transmission with what they all load."""

    def setUp(self):
        super().setUp()
        for limit in ("ONE", "CROWD"):   # each question here keeps its connection until the end
            many = mock.patch.object(web, limit, 10_000)
            many.start()
            self.addCleanup(many.stop)
        self.houses = {"radarr": self.house}
        for name, roots in (("sonarr", ["/series"]), ("lidarr", ["/music"])):
            house = self.houses[name] = library.House()
            house.shows, house.albums, house.roots = self.house.shows, self.house.albums, roots
            server, url = library.start(house)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            self.desk.set_server(name, url, library.KEY)
        self.house.roots = ["/films"]
        release = {"radarr": ("The.Dubbed.One.2004.720p-GRP", {"movie": {"title": "The Dubbed One", "year": 2004}}), "sonarr": ("A.Show.S01E02-GRP", {"series": {"title": "A Show"}, "episode": {"seasonNumber": 1, "episodeNumber": 2}}), "lidarr": ("A.Band-An.Album", {})}
        for name, house in self.houses.items():
            house.name = name.capitalize()
            house.clients = [{"name": "Transmission", "fields": [{"name": "password", "value": "HIDDEN-PASSWORD"}, {"name": "movieCategory", "value": "Cinema"}, {"name": "tvCategory", "value": "tele"}, {"name": "tvImportedCategory", "value": "tele-done"}, {"name": "musicCategory", "value": "tunes"}]}]
            house.history = [{"id": 1, "eventType": "grabbed", "sourceTitle": release[name][0], "date": "2026-01-06T10:00:00Z", **release[name][1]}]
        for name, file, of in (("radarr", 10, 1), ("sonarr", 77, 3)):   # each has a site that brought something for one section only
            past = History(name)
            for n in range(1, 4):
                past.grabbed(200 + n, release[name][0], of=of, site=f"{'films' if name == 'radarr' else 'series'}-site.example", by="Indexer")
            past.came(201, file, release[name][0], of=of)
            self.houses[name].history += [{**e, "id": e["id"] + 1, **release[name][1]} for e in past]
        self.houses["lidarr"].artists = [{"id": 9, "artistName": "A Band", "path": "/music/A Band", "monitored": True, "statistics": {"albumCount": 3, "trackFileCount": 20, "trackCount": 26, "sizeOnDisk": 5 * GB}}]
        self.houses["lidarr"].lacks = [{"id": 8, "title": "An Album", "artist": {"artistName": "A Band"}}]
        self.rest = apps.House()
        server, self.door = apps.start(self.rest)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.rest.shelves, self.rest.machine = [apps.HOME_VIDEOS, {"key": "3", "title": "Series", "type": "show"}], "0123456789abcdef0123"
        self.rest.videos = [apps.video(501, "Summer at the Lake", 30, 3 * GB, viewCount=1), apps.video(502, "Winter in the Hills", 5, GB, 1_767_100_000)]
        self.rest.movies = [apps.titled(601, "The Dubbed One", 2004, apps.copied(1, "/data/films/The Dubbed One/film.mkv"), apps.copied(2, "/data/films/The Dubbed One/The.Dubbed.One.2004.720p.mkv", GB, width=1280), tmdb=1001)]
        self.rest.episodes = [apps.titled(602, "The Second", 2020, *(apps.copied(n, f"/data/series/A Show/Season 1/A.Show.S01E02.{n}.mkv", n * GB, 50) for n in (3, 5)), grandparentTitle="A Show", parentIndex=1, index=2)]
        self.rest.playing = [{"title": title, "type": kind, "librarySectionID": where, "duration": 6_000_000, "viewOffset": 60_000, "grandparentTitle": of, "Player": {"state": "playing"}} for title, kind, where, of in (("Night Fear", "movie", "1", None), ("Summer at the Lake", "movie", "5", None), ("The Second", "episode", "3", "A Show"))]
        self.rest.sab["queue"] = [apps.slot("aa1", "Queued", "Night.Fear.2015.720p-GRP", cat="cinema"), apps.slot("bb2", "Queued", "A.Show.S01E03-GRP", cat="tele"), apps.slot("cc3", "Queued", "Something.Else-GRP", cat="*"), apps.slot("dd4", "Queued", "A.Band-An.Album-2", cat="x")]
        self.rest.sab["past"] = [{"nzo_id": "SABnzbd_nzo_ee5", "status": "Completed", "name": "A.Show.S01E01-GRP", "bytes": GB, "completed": 1, "category": "tele"}]
        for name in ("bazarr", "sabnzbd", "slskd"):
            self.desk.set_server(name, f"{self.door}/{name}", apps.KEYS[name])
        self.desk.set_server("plex", f"{self.door}/plex", apps.KEYS["plex"], films=["1", "5"], more=["3"], videos=["5"])
        self.came(1, "The.Dubbed.One.2004.1080p-GRP", 1, "Not an upgrade for existing movie file", files=["film.mkv"])
        self.came(2, "A.Show.S01E02.1080p-GRP", 3, 31, "Not an upgrade for existing episode file", server="sonarr")
        self.came(3, "A.Band-An.Album-GRP", 8, None, "Album match is not close enough", server="lidarr")
        self.came(4, "A.Band-An.Album-2", 8, None, "Album match is not close enough", server="lidarr", protocol="usenet", downloadId="SABnzbd_nzo_dd4")
        for number, name, more in ((5, "Night.Fear.2015.Old", {"folder": "/downloads/cinema"}), (6, "A.Show.S02.Old", {"labels": ["Tele-Done"]}), (7, "An.Album.Old", {"folder": "/downloads/lidarr/new"}), (8, "Nobody.Knows", {}), (9, "Another.Thing", {"labels": ["mine"], "left": GB})):
            self.client.torrents[number] = torrent(number, name, **more)
        self.show()
        self.fresh()
        self.read_again()
        self.desk._take("library-check", json.dumps({"result": 1, "rows": FOUND[:1], "facts": COUNTED}).encode(), time.time())
        self.desk._take("library-check", json.dumps({"result": 1, "rows": FOUND, "facts": COUNTED}).encode(), time.time())
        for row in FOUND[-2:]:
            self.post("aside", {"tool": "library-check", "group": row["group"], "id": row["id"], "days": None})
        for what, key, title in (("fine", "4", "Great Voyage II"), ("parts", "1091", "Great Voyage: Making Of"), ("hidden", "sonarr:X", "A Show S01E09"), ("hidden", "lidarr:Y", "An Album")):
            self.post("decide", {"what": what, "key": key, "title": title})
        self.post("torrents", {"what": "verify", "ids": [5]})
        self.post("torrents", {"what": "verify", "ids": [7]})
        self.post("app", {"app": "plex", "act": "scan", "id": "5"})
        for server, title in WORKS.items():
            job, deed = self.shelf.job("take", title, time.time(), server=server), self.desk.records.begin("take")
            self.desk.records.follow(deed, self.shelf.go([(job, self.fails)]))
            self.ended([job["id"]])

    @staticmethod
    def fails():
        raise Silent("server_said", "no")

    def read(self):
        """With a house for each there is another library than the one that the other tests share."""

    def read_again(self):
        look.run(self.shelf.path, self.desk.surroundings(("radarr", "sonarr", "lidarr", "plex")), lambda line: None)
        with mock.patch.object(origins, "PAUSE", 0):
            for server in filter(self.desk.has, origins.SERVERS):
                origins.read_on(self.desk.surroundings((server,)), self.desk.data, server, say=lambda line: None)

    def show(self, **given):
        """Everything is shown but what is named here."""
        return self.post("settings", {"sections": {**dict.fromkeys(sections.NAMES, True), **given}})

    def either(self, path):
        """The answer, also when it is a refusal."""
        return self.ask("GET", "/api/" + path)[1]


# Every question a page can ask, by the name of its route.
ROUTES = {"health": [""], "session": [""], "home": [""], "frame": [""], "today": [""], "repair": ["levels=high,medium,info", "aside=1", "poor=1"], "sagas": ["kind=one", "kind=more", "kind=complete"], "downloads": ["", "site=example.com"], "tonight": ["minutes=300&unseen=0"],
          "space": [""], "titles": ["", "section=films", "section=series", "section=music"], "videos": ["", "library=5&words=lake", "library=1"], "work": [""], "examine": ["server=radarr&n=1", "server=sonarr&n=2", "server=lidarr&n=3"],
          "torrents": ["", "state=all&words=old", "section=-"], "torrent": [f"id={n}" for n in range(1, 10)], "pulse": ["ids=1,2,3,4,5,6,7,8,9"], "torrent-settings": [""], "apps": [""], "board": [f"app={name}" for name in ("transmission", "radarr", "sonarr", "lidarr", "bazarr", "sabnzbd", "slskd", "plex")],
          "tool": ["id=library-check"], "output": ["id=library-check"], "findings": ["levels=high,medium,info", "aside=1", "tool=library-check"], "settings": [""], "plex-libraries": [""], "log": ["book=deeds", "book=faults", "book=deeds&all=1"], "origins": ["", "section=films", "section=series"], "threats": ["", "state=odd", "state=trusted", "state=gone", "section=-"], "threat": ["key=" + "0" * 12],
          "bin": ["", "section=films"], "copies": ["", "verdict=decided", "section=films", "section=series"], "copy": ["key=" + "0" * 12], "title": ["server=radarr&n=1", "server=sonarr&n=3", "server=lidarr&n=9"]}


class Hidden(House):
    def everything(self) -> dict:
        keys = [g["key"] for g in self.desk.copies.book()["groups"]]
        return {path: said(self.either(path)) for path in (*(f"{route}?{query}" for route, queries in ROUTES.items() for query in queries), *(f"copies/{key}" for key in keys))}

    def test_every_route_is_asked(self):
        self.assertEqual({n[4:].replace("_", "-") for n in dir(web.Handler) if n.startswith("get_")}, set(ROUTES))

    def test_each_section_in_turn(self):
        everything = self.everything()
        for section, words in NAMED.items():
            for word in words:
                self.assertTrue([path for path, text in everything.items() if word in text], word)   # each can be seen somewhere, or the rest would prove nothing
        self.assertGreater(min(sum(any(w in text for w in words) for text in everything.values()) for words in NAMED.values()), 2)
        for section in sections.NAMES:
            self.show(**{section: False})
            now = self.everything()
            for path, text in now.items():
                for word in NAMED[section]:
                    self.assertNotIn(word, text, (section, path))
            for other in set(NAMED) - {section}:
                for path, text in everything.items():
                    if any(w in text for w in NAMED[other]):
                        self.assertTrue(any(w in now[path] for w in NAMED[other]), (section, other, path))

    def test_only_one_section(self):
        for path in ("today", "repair", "repair?aside=1", "downloads", "space", "titles", "torrents", "findings", "origins", "copies"):
            for section in ("films", "series", "music"):
                answer = said(self.either(path + ("&" if "?" in path else "?") + f"section={section}"))
                for other in set(NAMED) - {section}:
                    for word in NAMED[other]:
                        self.assertNotIn(word, answer, (path, section))
        self.show(series=False)
        for path in ("today", "repair", "downloads", "space", "titles", "torrents", "findings", "origins", "copies"):
            self.assertEqual(self.get(f"{path}?section=series", 409)["error"], "section_off", path)
            self.assertEqual(self.get(f"{path}?section=nothing", 409)["error"], "no_page", path)

    def test_an_address_typed_by_hand_opens_nothing(self):
        copies = {g["section"]: g["key"] for g in self.desk.copies.book()["groups"]}
        self.show(films=False, series=False)
        for path, given in (("copies/decided", {"key": copies["films"], "what": "both"}), ("copies/decided", {"key": copies["series"], "what": ""}), ("candidates", {"server": "radarr", "of": 1, "file": "10"}), ("recognise", {"n": 1}), ("bring", {"rows": [{"n": 1, "of": 1}], "confirm": True}), ("want", {"saga": 1, "parts": [1004]}), ("who", {"server": "sonarr", "n": 2}), ("unpack", {"server": "radarr", "n": 1}),
                            ("take", {"server": "sonarr", "n": 2, "files": [{"path": "x", "ids": [1], "has": []}], "confirm": True}), ("drop", {"rows": [{"server": "sonarr", "n": 2}], "confirm": True})):
            self.assertEqual(self.post(path, given, 409)["error"], "section_off", path)
        self.assertEqual([c for h in self.houses.values() for c in h.asked], [])
        for app, act, number in (("bazarr", "search", "1"), ("bazarr", "search_series", "3-31"), ("plex", "scan", "1"), ("sabnzbd", "pause", "SABnzbd_nzo_bb2")):
            self.get(f"board?app={app}")
            self.assertEqual(self.post("app", {"app": app, "act": act, "id": number}, 409)["error"], "gone", (app, act))
        self.post("app", {"app": "plex", "act": "scan", "id": "5"})
        self.show(music=False)
        for app, act, number in (("lidarr", "refresh", "9"), ("slskd", "cancel", "x")):
            self.assertEqual(self.post("app", {"app": app, "act": act, "id": number}, 409)["error"], "gone", (app, act))

    def test_a_search_from_before(self):
        """What was found while the films were shown is not taken after that."""
        search = self.post("candidates", {"server": "radarr", "of": 1, "file": "10"})["search"]
        self.show(films=False)
        self.assertEqual(self.post("grab", {"search": search, "n": 1, "confirm": True}, 409)["error"], "section_off")

    def picture(self, name):
        return self.ask("GET", f"/art/{self.desk.settings['art']}/{name}/poster")[0]

    def test_pictures(self):
        self.get("videos")
        names = {"films": "r3", "series": "s3", "music": "l8", "other": "v501"}
        self.assertEqual({s: self.picture(n) for s, n in names.items()}, dict.fromkeys(names, 200))
        self.assertEqual((self.picture("v503"), self.picture("x1")), (404, 404))   # no page was told of this one
        for section, name in names.items():
            before = self.desk.settings["art"]
            self.assertEqual(self.show(**{section: False})["art"], self.desk.settings["art"])
            self.assertNotEqual(self.desk.settings["art"], before)   # an address from before opens nothing
            self.assertEqual({s: self.picture(n) for s, n in names.items()}, {s: 404 if s == section else 200 for s in names})
        self.rest.small = False
        self.assertEqual(self.ask("GET", f"/art/{self.desk.settings['art']}/v501/poster")[0], 404)   # the last that was hidden
        self.show()
        self.assertIn("large", self.ask("GET", f"/art/{self.desk.settings['art']}/v501/poster")[1])

    def test_the_numbers(self):
        frame = self.get("frame")
        self.assertEqual((frame["fix"], frame["fix_of"], frame["down_of"], frame["down"], frame["hidden"]), (4, {"films": 2, "series": 2}, {"films": 1, "series": 1, "music": 2}, 4, []))
        space = self.get("space")
        self.assertEqual((frame["copies_of"], self.get("today")["copies"]["open"]), ({"films": 1, "series": 1}, 2))
        self.assertEqual(self.get("today")["music"], space["music"])
        self.assertEqual((space["kinds"]["series"], space["kinds"]["music"], space["music"]), ([1, 3 * GB], [1, 5 * GB], {"artists": 1, "followed": 1, "albums": 3, "songs": 20, "wished": 6, "size": 5 * GB}))
        self.assertEqual((self.desk.new("library-check", time.time()), self.get("tool?id=library-check")["open"]), (3, 4))
        self.show(films=False, other=False)
        frame, less = self.get("frame"), self.get("space")
        self.assertEqual((frame["copies_of"], self.get("today")["copies"]["open"], self.get("copies")["counts"]["open"]), ({"series": 1}, 1, 1))
        self.assertEqual((frame["fix"], frame["fix_of"], frame["down_of"], frame["down"], frame["hidden"], frame["sagas"], frame["sections"]["films"]), (2, {"series": 2}, {"series": 1, "music": 2}, 3, ["films", "other"], 0, False))
        self.assertEqual((less["kinds"]["4K"], less["largest"], less["disk"]["used"], less["disk"]["pace"]), ([0, 0], [], space["disk"]["used"], space["disk"]["pace"]))
        self.assertEqual(less["disk"]["other"] - space["disk"]["other"], sum(space["kinds"][k][1] for k in ("4K", "1080p", "less")))
        self.assertEqual((self.desk.new("library-check", time.time()), self.get("tool?id=library-check")["open"]), (2, 2))   # what the morning message counts, and the card of the tool
        self.assertEqual([self.get(f"repair?section={s}")["counts"]["high"] for s in ("series", "music")], [2, 0])
        self.show(films=False, series=False)
        self.assertEqual(self.get("frame")["fix_of"], {})

    def test_how_much_is_not_looked_at_yet(self):
        """Of how many copies nobody knows what is in them is a number of each section as well."""
        book = store.read_json(self.desk.copies.path, {})
        self.assertEqual(sorted(g["section"] for g in book["groups"]), ["films", "series"])
        for g in book["groups"]:
            g["versions"][0]["told"] = False
        store.write_json(self.desk.copies.path, book)
        self.assertEqual([self.get(f"copies{q}")["left"] for q in ("", "?section=films", "?section=series")], [2, 1, 1])
        self.show(films=False)
        self.assertEqual(self.get("copies")["left"], 1)

    def test_how_far_a_reading_is(self):
        """It counts the series, and then all titles that there is more than one copy of."""
        for hides, at, told in (("series", "series", False), ("films", "series", True), ("films", "plex", False), ("series", "plex", False), ("music", "plex", True)):
            self.show(**{hides: False})
            with mock.patch.object(self.shelf, "process", mock.Mock()), mock.patch.object(self.shelf, "far", {"at": at, "done": 3, "all": 40}):
                self.assertEqual(rooms.about(self.desk, time.time())["far"], {"at": at, **({"done": 3, "all": 40} if told else {})}, (hides, at))

    def test_the_plan_is_only_not_told(self):
        before = self.get("today")
        self.assertTrue(before["plan"] and before["recent"] and before["lanes"]["fix"]["count"])
        kept = [s["name"] for s in self.shelf.plan["steps"]]
        self.show(films=False)
        today = self.get("today")
        self.assertEqual((today["plan"], today["recent"], today["lanes"]["fix"]["count"], today["lanes"]["fix"]["kinds"]["gap"], today["lanes"]["stuck"]["count"], today["lanes"]["part"]["count"], today["hidden"]), ([], [], 2, 1, 3, 0, ["films"]))
        self.assertEqual([s["name"] for s in self.shelf.plan["steps"]], kept)
        self.show()
        self.assertEqual([s["name"] for s in self.get("today")["plan"]], [s["name"] for s in before["plan"]])

    def test_a_finding_that_nobody_can_assign(self):
        """It stands with the first section that is shown, so that it is never lost without a word."""
        self.desk.tools["another"] = {**self.desk.tools["library-check"], "ignore": False}
        self.desk._put("another", {"rows": [{**finding("things", 1, "Nobody Knows", None), "link": None}], "facts": [], "taken": time.time()}, "work")
        self.assertEqual([self.get("frame")["fix_of"], len(self.get("repair?section=films")["rows"])], [{"films": 3, "series": 2}, 3])
        self.show(films=False)
        self.assertEqual([self.get("frame")["fix_of"], len(self.get("repair?section=series")["rows"])], [{"series": 3}, 3])
        self.show(films=False, series=False)
        self.assertEqual((self.get("frame")["fix"], [r["title"] for r in self.get("repair")["rows"]]), (1, ["Nobody Knows"]))

    def test_the_log(self):
        whole = self.get("log?book=deeds")
        self.assertEqual((whole["left_out"], whole["hidden"]), (0, []))
        answer = self.show(films=False)
        self.assertEqual(answer["sections"], {"films": False, "series": True, "music": True, "other": True})
        now = self.get("log?book=deeds")
        self.assertEqual((now["left_out"], now["hidden"]), (5, ["films"]))   # one put aside, two decisions, one torrent and one work
        self.assertEqual((now["rows"][0]["what"], now["rows"][0]["off"], now["rows"][0]["on"]), ("settings", ["films"], []))
        self.assertEqual([r["title"] for r in now["rows"] if r["what"] in ("decide_hidden", "torrents_verify")], ["An.Album.Old", "An Album", "A Show S01E09"])

    def test_entries_of_many(self):
        book = self.desk.records
        mixed, only = book.begin("drop", count=3), book.begin("drop", count=1)
        book.end(mixed, "part", "guarded", "The Dubbed One", rows=[{"title": "The Dubbed One", "state": "refused", "detail": "The Dubbed One", "section": "films"}, {"title": "A Show", "section": "series"}, {"title": "Nobody Knows"}])
        book.end(only, rows=[{"title": "The Dubbed One", "section": "films"}])
        silent, named = book.deed("app", "failed", "server_said", "/films/The Dubbed One", server="radarr", act="rss"), book.deed("app", server="radarr", act="run", title="Backup")
        rows, every = ({r["n"]: r for r in book.page("deeds", off=off)["rows"]} for off in ({"films"}, ()))
        self.assertEqual(([r["title"] for r in rows[mixed]["rows"]], rows[mixed]["count"], rows[mixed]["detail"]), (["A Show", "Nobody Knows"], 2, ""))
        self.assertEqual((only in rows, silent in rows, named in rows), (False, True, False))
        self.assertEqual((rows[silent]["code"], rows[silent]["detail"], every[silent]["detail"]), ("server_said", "", "/films/The Dubbed One"))   # what a server says can be a path
        self.assertEqual((len(every[mixed]["rows"]), every[mixed]["count"], every[mixed]["detail"], only in every), (3, 3, "The Dubbed One", True))   # nothing of it is lost
        late = book.begin("drop")
        book.end(late, "failed", "x", rows=[{"title": "The Dubbed One", "state": "failed", "section": "films"}])
        self.assertEqual((book.unread() - book.unread({"films"}), book.page("faults", off={"films"})["left_out"]), (2, 2))   # this one, and the work that failed before

    def test_what_is_done_is_written_down_with_its_section(self):
        """One deed of each kind, done as a page does it. Each is named in the book, and is not once its section is hidden."""
        magnets = ["magnet:?xt=urn:btih:" + f"{n:02x}" * 20 for n in (40, 41)]
        self.client.brings = {magnets[0]: torrent(40, "Film 1 Added", left=GB), magnets[1]: torrent(41, "Film 1 Unheard", left=GB)}
        self.came(15, "Night.Fear.2015.Guarded-GRP", 5, share={"private": True, "host": PRIVATE})
        self.came(16, "Great.Voyage.2010.Deleted-GRP", 3, "Sample")
        self.came(17, "Great.Voyage.II.2013.Once-GRP", 4, "Found archive file, might need to be extracted")
        self.client.torrents[18] = torrent(18, "Night.Fear.2015.Kept", PRIVATE, private=True, labels=["cinema"])
        self.fresh()
        self.get("board?app=sabnzbd")
        before = self.desk.records.last
        self.assertEqual(self.post("torrent-add", {"link": magnets[0], "labels": ["cinema"]})["name"], "Film 1 Added")
        with mock.patch.object(type(self.desk.torrents), "_begin", side_effect=Silent("server_slow", "Transmission")):
            self.post("torrent-add", {"link": magnets[1], "labels": ["cinema"]})   # nothing is known of it but what it was added with
        self.post("torrents", {"what": "stop", "ids": [18]})
        done = self.post("drop", {"rows": [{"server": "radarr", "n": 15}, {"server": "radarr", "n": 16}], "confirm": True})
        self.ended(done["work"])
        self.assertEqual(len(done["kept"]), 1)
        cause = next(g["cause"] for g in self.get("downloads")["stuck"] if any(r["n"] == 17 for r in g["rows"]))
        self.post("hide", {"cause": cause})
        self.post("app", {"app": "sabnzbd", "act": "pause", "id": "SABnzbd_nzo_aa1"})
        self.ended(self.post("recognise", {"n": 1}) and self.post("bring", {"rows": [{"n": 1, "of": 1, "file": 10}], "confirm": True})["work"])
        names = ("Film 1 Added", "Film 1 Unheard", "Night Fear 2015 Kept", "Night Fear", "Great Voyage", "Great Voyage II", "Night Fear 2015 720p-GRP", "The Dubbed One")

        def named():
            return [[x for x in (r["title"], *(one["title"] for one in r["rows"])) if x] for r in self.get("log?book=deeds")["rows"] if r["n"] > before and r["what"] != "settings"]
        every = [x.replace(".", " ") for titles in named() for x in titles]
        self.assertEqual([n for n in names if n not in every], [])
        self.show(films=False)
        self.assertEqual(named(), [])

    def test_a_torrent_that_just_came(self):
        """Nobody has read the list since, and the book names it all the same."""
        self.client.torrents[20] = torrent(20, "Night.Fear.2015.New", labels=["cinema"])
        self.post("torrents", {"what": "stop", "ids": [20]})
        told = self.get("log?book=deeds")["rows"][0]
        self.assertEqual((told["what"], told["title"], told["section"]), ("torrents_stop", "Night.Fear.2015.New", "films"))
        self.desk.settings["veil"], self.client.torrents[21] = ["secret"], torrent(21, "Nobody.Should.Know", labels=["secret"])
        self.post("torrents", {"what": "stop", "ids": [21]})
        self.assertNotIn("Nobody.Should.Know", said(self.get("log?book=deeds")))

    def test_what_the_desk_did_itself(self):
        """A link whose files turn out to be those of a guarded torrent is stopped by the desk."""
        link, guarded = "magnet:?xt=urn:btih:" + "2a" * 20, "Night.Fear.2015.Kept"
        self.client.brings[link] = torrent(42, "link 42", size=0, status=4, metadataPercentComplete=0)
        self.client.torrents[18] = torrent(18, guarded, PRIVATE, private=True)
        with mock.patch("mediacontrol.torrents.BLINK", .05):
            self.post("torrent-add", {"link": link, "labels": ["cinema"]})
            self.client.torrents[42].update(name=guarded, leftUntilDone=2 * GB, metadataPercentComplete=1)
            end = time.monotonic() + 5
            while self.desk.torrents.watching and time.monotonic() < end:
                time.sleep(.02)
        told = [r for r in self.get("log?book=deeds")["rows"] if r["what"] == "torrents_stop"]
        self.assertEqual([(r["by"], r["count"], r["section"]) for r in told], [("desk", 1, "films")])
        self.show(films=False)
        self.assertEqual([r for r in self.get("log?book=deeds")["rows"] if r["what"] == "torrents_stop" and r["title"]], [])

    def test_who_is_silent(self):
        self.houses["sonarr"].quiet = ("queue",)
        self.came(19, "A.Show.S03E01-GRP", 3, 31, server="sonarr", at="/elsewhere/A.Show.S03E01-GRP", share=None)
        self.fresh()
        self.houses["sonarr"].quiet, self.shelf.rest = (), {}
        self.assertEqual(list(self.get("space")["silent"]), ["sonarr"])
        self.show(series=False)
        self.assertEqual(self.get("space")["silent"], {})
        self.fresh()
        self.show()
        self.assertIn("/elsewhere", [r["path"] for r in self.get("settings")["rights"]])   # a folder whose name came with a download of a series
        self.show(series=False)
        self.assertNotIn("/elsewhere", [r["path"] for r in self.get("settings")["rights"]])

    def test_what_was_read_is_only_what_was_shown(self):
        """Somebody closes the lines of what was not done. Those of another section stay until they were on a page."""
        def failed(section=""):
            return sorted(j["server"] for j in self.get(f"downloads?section={section}")["failed"])
        self.assertEqual(failed(), ["lidarr", "radarr", "sonarr"])
        self.post("clear", {"section": "films"})
        self.assertEqual((failed(), failed("films")), (["lidarr", "sonarr"], []))
        self.show(music=False)
        self.assertEqual(self.post("clear", {"section": "music"}, 409)["error"], "section_off")
        self.post("clear", {})
        self.assertEqual(failed(), [])
        self.show()
        self.assertEqual(failed(), ["lidarr"])

    def test_what_is_hidden_has_to_be_there(self):
        """Nobody is told that music is switched off who has none."""
        self.show(music=False, other=False)
        self.assertEqual(self.get("frame")["hidden"], ["music", "other"])
        self.desk.set_server("lidarr", "", "")
        self.desk.set_server("plex", f"{self.door}/plex", "", videos=[])
        self.assertEqual(self.get("frame")["hidden"], [])


class Torrents(House):
    def test_whose_each_is(self):
        page = self.get("torrents")
        self.assertEqual({r["id"]: r["section"] for r in page["rows"]}, {1: "films", 2: "series", 3: "music", 5: "films", 6: "series", 7: "music", 8: "", 9: ""})
        self.assertEqual((page["sections"], page["veiled"]), ({"films": 2, "series": 2, "music": 2, "": 2}, 0))
        self.assertNotIn("HIDDEN", json.dumps([list(words) for _, words in self.shelf.labels.values()]))
        for section, ids in (("films", [5, 1]), ("series", [6, 2]), ("music", [7, 3]), ("-", [9, 8])):
            page = self.get(f"torrents?section={section}")
            self.assertEqual(([r["id"] for r in page["rows"]], page["states"]["all"], page["sections"]["films"]), (ids, 2, 2), section)
        self.assertEqual((self.get("torrents?section=-")["to_come"], self.get("torrents?section=films")["to_come"]), (GB, 0))
        self.assertEqual((self.get("torrent?id=6")["section"], self.get("torrent?id=8")["section"]), ("series", ""))

    def test_those_of_a_section_that_is_hidden(self):
        self.show(series=False)
        page = self.get("torrents")
        self.assertEqual(([r["id"] for r in page["rows"]], page["veiled"], page["sections"]), ([9, 8, 7, 5, 3, 1], 2, {"films": 2, "music": 2, "": 2}))
        self.assertEqual(self.get("torrent?id=6", 409)["error"], "gone")
        self.assertEqual({r["id"] for r in self.get("pulse?ids=1,2,6,8")["rows"]}, {1, 8})
        self.client.torrents[30] = torrent(30, "A.Show.S04", labels=["tele"])
        self.assertEqual({r["id"] for r in self.get("pulse?ids=1,30")["rows"]}, {1})   # a number that is not known yet may be that of a series
        before = len(self.client.changes())
        answer = self.post("torrents", {"what": "stop", "ids": [2, self.client.torrents[6]["hashString"]]})
        self.assertEqual(([(k["name"], k["why"]) for k in answer["kept"]], answer["done"], len(self.client.changes())), ([("", "gone")] * 2, 0, before))
        self.assertEqual(self.post("torrents", {"what": "stop", "ids": [2, 1]})["done"], 1)

    def test_those_that_somebody_veiled(self):
        """Neither their details nor their download are told, which was so for the list only."""
        self.desk.settings["veil"] = ["mine", "/downloads/The.Dubbed.One.2004.1080p-GRP"]
        self.assertEqual((self.get("torrents")["veiled"], self.get("torrent?id=9", 409)["error"]), (2, "gone"))
        self.assertEqual(self.post("torrents", {"what": "stop", "ids": [9]})["kept"], [{"id": 9, "name": "", "why": "gone"}])
        self.post("clear", {})
        downloads = self.get("downloads")
        self.assertNotIn("The Dubbed One", said(downloads))
        self.assertEqual((sum(g["count"] for g in downloads["stuck"]), self.get("frame")["down_of"]["films"]), (3, 0))
        self.assertEqual(self.get("examine?server=radarr&n=1", 409)["error"], "gone")
        for path, given in (("recognise", {"n": 1}), ("bring", {"rows": [{"n": 1, "of": 1, "file": 10}], "confirm": True}), ("drop", {"rows": [{"server": "radarr", "n": 1}], "confirm": True})):
            self.assertEqual(self.post(path, given, 409)["error"], "gone", path)
        self.shelf.go([(self.shelf.job("drop", "The Dubbed One", time.time(), n=1), self.fails)])
        self.assertEqual([j["title"] for j in self.get("work")["work"] if j["n"] == 1], [""])   # also what is at it already is not named

    def test_after_a_start_before_its_server_answers(self):
        """What was learnt of the torrents is there again with the desk. Where nothing was learnt yet, nobody can say that a
        torrent without a sign is none of the music, and it is counted and not named."""
        self.client.torrents[21] = torrent(21, "A.Band-Finished.Album", labels=["tunes"])
        self.show(music=False)
        self.houses["lidarr"].quiet = ("queue", "downloadclient")
        for known in (True, False):
            if not known:
                os.remove(self.desk._path("sorts.json"))
            self.desk = self.server.desk = Desk(self.desk.data)
            self.shelf = self.desk.shelf
            self.fresh()
            self.assertEqual(list(self.shelf.silent), ["lidarr"])
            page = self.get("torrents")
            self.assertEqual(({r["id"] for r in page["rows"]}, page["veiled"]), ({1, 2, 5, 6, 8, 9} if known else {1, 2, 5, 6}, 3 if known else 5))
            self.assertEqual([self.get(f"torrent?id={n}", 409)["error"] for n in (3, 21)], ["gone", "gone"])
            self.assertEqual(self.post("torrents", {"what": "verify", "ids": [3, 21]})["done"], 0)
            self.post("torrents", {"what": "verify", "ids": [21]})
            self.assertNotIn("Finished", said(self.get("log?book=deeds")))
        self.houses["lidarr"].quiet, self.shelf.rest = (), {}
        self.fresh()
        self.assertEqual({r["id"] for r in self.get("torrents")["rows"]}, {1, 2, 5, 6, 8, 9})
        with open(self.desk._path("sorts.json"), "rb") as file:
            kept = file.read()
        self.assertEqual([w for w in (b"Album", b"HIDDEN", b"Band", b"Show") if w in kept], [])
        self.desk.set_server("lidarr", f"{self.url}/other", library.KEY)   # what the one at the old address said is not known of this one
        self.assertEqual(set(self.shelf.labels), {"radarr", "sonarr"})

    def test_a_word_that_two_servers_use(self):
        for house in self.houses.values():
            house.clients = [{"fields": [{"name": name, "value": "all"} for name in ("movieCategory", "tvCategory", "musicCategory")]}]
        self.shelf.labels = {}
        self.fresh()
        of = self.shelf.sorter()
        row = {"hash": "", "labels": ["all"], "folder": "/downloads"}
        self.assertEqual((of(row), of({**row, "folder": "/downloads/sonarr"}), of({**row, "hash": test_hash(1)})), ("", "series", "films"))

    def test_a_server_that_does_not_tell_its_categories(self):
        self.houses["sonarr"].quiet = ("downloadclient",)
        kept = self.shelf.labels["sonarr"][1]
        self.shelf.labels["sonarr"] = 0, kept
        self.fresh()
        self.assertEqual(self.shelf.labels["sonarr"][1], kept)
        self.assertLess(self.shelf.labels["sonarr"][0], time.time() - stuck.ROOTS + 700)   # it is asked again before the hour is over


def test_hash(number) -> str:
    return f"{number:02X}" * 20


class Threats(House):
    """A suspicious file is counted wherever it is, and what is hidden has no name: level, sign and section, and nothing else."""

    def setUp(self):
        super().setUp()
        self.watch, self.names = self.desk.threats, {5: "Night.Fear.2015.Old", 6: "A.Show.S02.Old", 7: "An.Album.Old", 9: "Another.Thing"}
        for number, name in self.names.items():
            for file in (f"{name}.mkv.exe", f"{name}.url"):
                self.client.torrents[number]["files"].append({"name": f"{name}/{file}", "length": 5_000_000, "bytesCompleted": 5_000_000 if number != 9 else 0})
                self.client.torrents[number]["fileStats"].append({"bytesCompleted": 0, "wanted": True, "priority": 0})
        self.watch.look([f"{n:02x}".upper() * 20 for n in self.names], self.desk.torrents._server(), time.time())
        for number, name, server in ((2, "A.Show.S01E02.scr", "sonarr"), (4, "An.Album.mp3.exe", "lidarr")):
            self.watch.hear(self.shelf.item(server, number), [(name, 5_000_000)], [], time.time())
        table = store.read_json(self.shelf.path)
        table["names"]["found"] = [{"server": "radarr", "title": "The Dubbed One", "group": "GRP", "added": 5, **s} for s in threats.judged([("The Dubbed One\u202e.mkv", GB)])]
        store.write_json(self.shelf.path, table)
        self.watch._library(time.time())
        self.keys = {r["key"]: r for state in ("open", "odd") for r in self.get(f"threats?state={state}")["rows"]}

    def asked(self) -> dict:
        return {**Hidden.everything(self), **{f"threat?key={key}": said(self.either(f"threats/{key}")) for key in self.keys}}

    def test_they_are_there(self):
        page = self.get("threats")
        self.assertEqual((page["count"], page["sections"], page["counts"]["open"]), (7, {"films": 2, "series": 2, "music": 2, "": 1}, {"danger": 7, "suspect": 0, "odd": 4}))
        frame = self.get("frame")
        self.assertEqual((frame["threats"], frame["dangers"], self.get("today")["dangers"]), (7, 7, 7))
        self.assertEqual({r["id"]: r["threat"] for r in self.get("torrents")["rows"]}, {1: "", 2: "danger", 3: "", 5: "danger", 6: "danger", 7: "danger", 8: "", 9: "danger"})
        self.assertEqual({(r["server"], r["n"]): r["threat"] for g in self.get("downloads")["stuck"] for r in g["rows"]}, {("radarr", 1): "", ("sonarr", 2): "danger", ("lidarr", 3): "", ("lidarr", 4): "danger"})
        self.assertEqual([t["sign"] for t in self.get("torrent?id=5")["threats"]], ["disguised", "link"])
        self.assertEqual([t["file"] for t in self.get("examine?server=sonarr&n=2")["threats"]], ["A.Show.S01E02.scr"])
        for key, row in self.keys.items():
            self.assertEqual(self.get(f"threats/{key}")["file"], row["file"])
        known = {r["release"]: self.get(f"threats/{key}")["known"] for key, r in self.keys.items()}   # before it is deleted the page says so of one that nobody knows
        self.assertEqual(known, {"The Dubbed One": False, "A.Band-An.Album-2": True, "A.Show.S01E02.1080p-GRP": True, "Night.Fear.2015.Old": True, "A.Show.S02.Old": False, "An.Album.Old": False, "Another.Thing": False})

    def test_each_section_in_turn(self):
        everything, page = self.asked(), self.get("threats")
        for section, words in NAMED.items():
            self.show(**{section: False})
            for path, text in self.asked().items():
                for word in words:
                    self.assertNotIn(word, text, (section, path))
            now, mine = self.get("threats"), [key for key, r in self.keys.items() if r["section"] == section]
            self.assertEqual((now["count"], now["counts"], self.get("frame")["threats"]), (page["count"], page["counts"], 7))
            bare = [r for r in now["rows"] if not r["named"]]
            self.assertEqual(len(bare), page["sections"].get(section, 0))
            for row in bare:
                self.assertEqual((set(row), row["section"], row["hidden"]), ({"named", "level", "sign", "section", "hidden", "state"}, section, "section_off"))
            self.assertEqual(sum(s["count"] for s in now["sites"]), sum(s["count"] for s in page["sites"]) - sum(bool(self.keys[k]["source"]["site"]) and self.keys[k]["level"] != "odd" for k in mine))
            for key in mine:
                self.assertEqual(self.get(f"threats/{key}", 409)["error"], "section_off")
                self.assertEqual(self.post("threats/trust", {"keys": [key], "on": True}, 409)["error"], "section_off")
                self.assertEqual(self.post("threats/again", {"key": key}, 409)["error"], "section_off")
            if section != "other":
                self.assertEqual(self.get(f"threats?section={section}", 409)["error"], "section_off")
                self.assertTrue(mine and all(f"threat?key={k}" in everything for k in mine))

    def test_one_that_somebody_veiled(self):
        self.desk.settings["veil"] = ["mine", "/downloads/cinema"]
        for path, text in self.asked().items():
            for word in ("Another Thing", "Night Fear 2015 Old") if not path.startswith("log?") else ():   # what was written down while it was shown stays there
                self.assertNotIn(word, text, path)
        self.assertEqual((sorted(r["section"] for r in self.get("threats")["rows"] if not r["named"]), self.get("frame")["threats"]), (["", "films"], 7))
        self.watch._forget("09" * 20, time.time(), "left")
        self.assertNotIn("Another", said(self.get("threats?state=gone")))   # nor in the history

    def test_in_the_log_as_well(self):
        found = [r for r in self.get("log?book=deeds")["rows"] if r["what"] == "threat_found"]
        self.assertEqual({r["title"] for r in found}, {"Night.Fear.2015.Old", "A.Show.S02.Old", "An.Album.Old", "Another.Thing", "A.Show.S01E02.1080p-GRP", "A.Band-An.Album-2", "The Dubbed One"})
        key = next(k for k, r in self.keys.items() if r["release"] == "Night.Fear.2015.Old")
        self.assertEqual(self.post("threats/trust", {"keys": [key], "on": True})["done"], 1)
        self.assertEqual(self.post("threats/trust", {"keys": [key], "on": False})["done"], 1)
        self.post("threats/again", {"key": key})
        self.post("threats/again", {"all": True})
        rows = self.get("log?book=deeds")["rows"][:4]
        self.assertEqual([(r["what"], r["title"], r.get("section", "")) for r in rows], [("threats_again_all", "", ""), ("threats_again", "Night.Fear.2015.Old", "films"), ("threats_trust_back", "Night.Fear.2015.Old", "films"), ("threats_trust", "Night.Fear.2015.Old", "films")])
        self.show(films=False)
        self.assertNotIn("Night Fear", said(self.get("log?book=deeds")))
        self.desk.settings["veil"] = ["mine"]
        self.client.torrents[9]["files"].append({"name": "Another.Thing/new.mkv.exe", "length": 5_000_000, "bytesCompleted": 0})
        before = self.desk.records.last
        self.watch.look(["09" * 20], self.desk.torrents._server(), time.time())
        self.assertEqual([(r["what"], r["title"]) for r in self.get("log?book=deeds")["rows"] if r["n"] > before], [("threat_found", "")])

    def test_what_is_no_question(self):
        for given in ({}, {"keys": [], "on": True}, {"keys": "x", "on": True}, {"keys": [5], "on": True}, {"keys": ["x"]}, {"keys": ["x"], "on": 1}, {"keys": ["x"] * 501, "on": True}):
            self.assertEqual(self.post("threats/trust", given, 400)["error"], "not_json")
        for given in ({}, {"key": ""}, {"key": 5}, {"all": 1}, {"all": True, "key": "x"}):
            self.assertEqual(self.post("threats/again", given, 400)["error"], "not_json")
        self.assertEqual(self.get("threats/" + "0" * 12, 409)["error"], "gone")
        self.assertEqual((self.ask("GET", "/api/threats/x")[0], self.ask("GET", "/api/threats/trust")[0], self.ask("POST", "/api/threats/" + "0" * 12, {})[0]), (404, 404, 404))
        self.assertEqual(self.get("threats?state=x", 409)["error"], "no_page")
        self.assertEqual(self.get("threats?page=x")["page"], 0)

    def test_after_a_start_before_its_server_answers(self):
        """Nobody can say then that a torrent without a sign is none of the music."""
        self.desk.close(time.time())
        self.show(music=False)
        self.houses["lidarr"].quiet = ("queue", "downloadclient")
        os.remove(self.desk._path("sorts.json"))
        self.desk = self.server.desk = Desk(self.desk.data)
        page = self.get("threats")
        self.assertEqual((page["count"], "Another Thing" in said(page), "An Album" in said(page)), (7, False, False))

    def test_the_guards(self):
        """One in a torrent of a private tracker is not deleted from this page either."""
        self.came(20, "Night.Fear.2015.Guarded-GRP", 5, share={"private": True, "host": PRIVATE})
        self.fresh()
        item = self.shelf.item("radarr", 20)
        bad = {"name": f"{item['release']}/setup.exe", "length": 5_000_000, "bytesCompleted": 0}
        own = next(t for t in self.client.torrents.values() if t["hashString"].upper() == item["download"].upper())
        own["files"].append(bad)
        own["fileStats"].append({"bytesCompleted": 0, "wanted": True, "priority": 0})
        self.watch.look([item["download"].upper()], self.desk.torrents._server(), time.time())
        row = next(r for r in self.get("threats")["rows"] if r["file"] == "setup.exe")
        one = self.get(f"threats/{row['key']}")
        self.assertEqual((one["can"], one["torrent"]["guarded"], one["download"]), ({"drop": "guarded", "leave": "guarded", "remove": "guarded", "trust": ""}, True, {"server": "radarr", "n": 20}))
        before = len(self.client.changes())
        self.assertEqual(self.post("drop", {"rows": [one["download"]], "confirm": True, "block": True, "again": True})["kept"][0]["why"], "guarded")
        for what, value in (("remove", {"files": True}), ("files", {"unwanted": [2]})):
            self.assertEqual(self.post("torrents", {"what": what, "ids": [one["torrent"]["hash"]], "value": value, "confirm": True})["kept"][0]["why"], "guarded")
        self.assertEqual((len(self.client.changes()), self.get("threats")["count"]), (before, 8))

    def test_a_download_that_is_deleted(self):
        row = next(r for r in self.get("threats")["rows"] if r["file"] == "A.Show.S01E02.scr")
        self.ended(self.post("drop", {"rows": [row["download"]], "confirm": True, "block": True, "again": True})["work"])
        gone = self.get("threats?state=gone")["rows"]
        self.assertEqual([(r["file"], r["done"][-1]["what"], r["gone"] > 0) for r in gone], [("A.Show.S01E02.scr", "blocked", True)])


class Protected(House):
    def test_what_is_hidden_is_guarded_as_before(self):
        """A download of a series that lies in the folder of a film is refused also while the films are hidden: to delete it would take the film away."""
        self.came(11, "Mixed.Up", 3, 31, server="sonarr", at="/films/Great Voyage", share={"folder": "/films", "host": ()})
        self.came(12, "Shared.S01", 3, 31, server="sonarr")
        self.came(14, "Whole.Library", 3, 31, server="sonarr", at="/films")
        self.client.torrents[13] = torrent(13, "Shared.S01", PRIVATE, private=True, labels=["cinema"])   # another one that shares the same files
        self.fresh()
        answers = []
        for films in (True, False):
            self.show(films=films)
            done = self.post("drop", {"rows": [{"server": "sonarr", "n": 11}, {"server": "sonarr", "n": 12}, {"server": "sonarr", "n": 14}], "confirm": True})
            answers.append(({k["n"]: k["why"] for k in done["kept"]}, [(w["state"], w["code"]) for w in self.ended(done["work"])]))
            self.assertEqual(self.post("torrents", {"what": "remove", "ids": [12], "value": {"files": True}, "confirm": True})["kept"][0]["why"], "shared_guarded")
        self.assertEqual(answers, [({12: "shared_guarded", 14: "in_library"}, [("failed", "in_library")])] * 2)
        self.assertEqual([c for h in self.houses.values() for c in h.asked if c[0] == "DELETE"], [])
        self.assertNotIn(13, {r["id"] for r in self.get("torrents")["rows"]})
        self.assertEqual(self.get("torrent-settings")["guarded"], [["example.org", 1]])

    def test_the_check_counts_everything(self):
        whole = len(self.desk.findings("library-check", time.time())), self.desk.put_aside("library-check", time.time()), set(self.desk.surroundings(("radarr", "sonarr")))
        self.show(**dict.fromkeys(sections.NAMES, False))
        self.assertEqual((len(self.desk.findings("library-check", time.time())), self.desk.put_aside("library-check", time.time()), set(self.desk.surroundings(("radarr", "sonarr")))), whole)
        self.assertEqual((self.desk._take("library-check", json.dumps({"result": 1, "rows": FOUND, "facts": COUNTED}).encode(), time.time()), self.get("findings")["counts"]["high"]), (None, 0))
        self.assertTrue(rooms._down(self.desk, time.time())["stuck"])
        self.assertEqual(len(self.shelf.rows), 4)


class Lists(House):
    def test_the_films(self):
        page = self.get("titles?section=films")
        self.assertEqual((page["section"], page["all"], page["count"], page["size"], page["start"], page["qualities"]), ("films", 4, 4, 98 * GB, 0, {"4K": 1, "1080p": 2, "less": 1}))
        self.assertEqual(page["sizes"], {"4K": 80 * GB, "1080p": 16 * GB, "less": 2 * GB})
        self.assertEqual([r["title"] for r in page["rows"]], ["Étoile & Sons", "Great Voyage", "Night Fear", "The Dubbed One"])
        self.assertEqual({k: page["rows"][1][k] for k in ("art", "quality", "sharp", "size", "link", "seen")}, {"art": "r3", "quality": "Remux-2160p", "sharp": "4K", "size": 80 * GB, "link": f"{self.url}/movie/1003", "seen": False})
        for query, titles in (("words=etoile", ["Étoile & Sons"]), ("words=great+2010", ["Great Voyage"]), ("quality=4K", ["Great Voyage"]), ("quality=less", ["Étoile & Sons"]), ("words=nothing", []), ("sort=largest&quality=1080p&words=the", ["The Dubbed One"])):
            self.assertEqual([r["title"] for r in self.get(f"titles?section=films&{query}")["rows"]], titles, query)
        self.assertEqual([r["title"] for r in self.get("titles?sort=largest")["rows"]][0], "Great Voyage")
        self.assertEqual(self.get("titles?section=films&words=nothing&start=60")["start"], 0)
        self.assertEqual(self.get("titles?section=music", 409)["error"], "no_page")

    def test_the_series(self):
        page = self.get("titles?section=series")
        self.assertEqual((page["count"], page["qualities"], page["sizes"], page["rows"][0]["link"].endswith("/series/a-show")), (1, {"4K": 1, "less": 0}, {"4K": 3 * GB, "less": 0}, True))
        self.assertEqual({k: page["rows"][0][k] for k in ("art", "title", "files", "size", "large", "share")}, {"art": "s3", "title": "A Show", "files": 1, "size": 3 * GB, "large": 1, "share": 100})
        self.show(films=False)
        self.assertEqual(self.get("titles")["section"], "series")
        self.show(films=False, series=False)
        self.assertEqual(self.get("titles", 409)["error"], "section_off")

    def test_sixty_at_a_time(self):
        self.house.films = {n: library.film(n, f"Number {n:03d}", 2000, size=n * GB) for n in range(1, 131)}
        self.read_again()
        pages = [self.get(f"titles?section=films&start={start}") for start in (0, 60, 120)]
        self.assertEqual([(p["count"], p["start"], len(p["rows"]), p["rows"][0]["title"]) for p in pages], [(130, 0, 60, "Number 001"), (130, 60, 60, "Number 061"), (130, 120, 10, "Number 121")])
        self.assertEqual(self.get("titles?section=films&sort=largest")["rows"][0]["title"], "Number 130")

    def test_the_other_videos(self):
        page = self.get("videos")
        self.assertEqual((page["libraries"], page["library"], page["count"], page["start"], page["hidden"]), ([{"id": "5", "name": "Home Videos"}], "5", 2, 0, []))
        self.assertEqual(page["rows"][0], {"id": 501, "title": "Summer at the Lake", "year": 0, "seconds": 1800, "art": "v501", "size": 3 * GB, "added": 1_767_000_000, "sharp": "1080p", "codec": "h264", "seen": True,
                                           "plex": "https://app.plex.tv/desktop/#!/server/0123456789abcdef0123/details?key=%2Flibrary%2Fmetadata%2F501"})
        self.assertNotIn("HIDDEN", json.dumps(page))
        for query, ids in (("sort=newest", [502, 501]), ("sort=longest", [501, 502]), ("sort=largest", [501, 502]), ("words=winter", [502]), ("sort=nonsense", [501, 502])):
            page = self.get(f"videos?{query}")
            self.assertEqual(([r["id"] for r in page["rows"]], page["all"]), (ids, 2), query)
        self.rest.videos = [apps.video(n, f"Number {n:03d}") for n in range(1, 131)]
        self.assertEqual([(p["count"], len(p["rows"]), p["rows"][0]["id"]) for p in (self.get(f"videos?start={start}") for start in (0, 120))], [(130, 60, 1), (130, 10, 121)])
        self.assertEqual({a[3].get("X-Plex-Container-Size") for a in self.rest.asked if a[0] == "plex" and a[2] == "/library/sections/5/all" and a[3].get("sort")}, {"60"})   # it is never read whole
        for library_ in ("1", "3", "9"):
            self.assertEqual(self.get(f"videos?library={library_}", 409)["error"], "section_off")
        self.show(other=False)
        self.assertEqual(self.get("videos", 409)["error"], "section_off")
        self.show()
        self.desk.set_server("plex", f"{self.door}/plex", "", videos=[])
        self.assertEqual((self.get("videos")["libraries"], self.get("videos")["rows"]), ([], []))

    def test_how_many_other_videos_there_are(self):
        """All of them, whichever library is open and whatever is searched for in it."""
        self.rest.shelves.append({**apps.HOME_VIDEOS, "key": "6", "title": "Courses"})
        self.desk.set_server("plex", f"{self.door}/plex", "", videos=["5", "6"])
        page = self.get("videos?library=5&words=winter")
        self.assertEqual(([one["name"] for one in page["libraries"]], page["count"], page["all"]), (["Home Videos", "Courses"], 1, 9))

    def test_no_title_of_a_video_is_written_down(self):
        self.rest.fails = {("plex", "/library/sections/5/all"): (500, b"no answer for Summer at the Lake")}
        answer = self.get("videos?words=Summer", 502)
        self.assertEqual((answer["error"], answer["detail"]), ("server_said", "500"))
        self.rest.fails = {}
        self.get("videos?words=Summer")
        for top, _, names in os.walk(self.desk.data):
            for name in names:
                with open(os.path.join(top, name), "rb") as file:
                    self.assertNotIn(b"Summer", file.read(), name)

    def test_what_kind_a_library_is(self):
        kinds = {r["id"]: r["kind"] for r in self.get("plex-libraries")["libraries"]}
        self.assertEqual(kinds, {"1": "movie", "2": "movie", "5": "video", "3": "show"})
        for about, kind in (({"type": "movie", "agent": "com.plexapp.agents.none", "scanner": "Plex Video Files Scanner"}, "video"), ({"type": "movie", "agent": "tv.plex.agents.movie", "scanner": "Plex Movie"}, "movie"), ({"type": "show", "agent": "x.none"}, "show"), ({}, "")):
            self.assertEqual(sections.kind_of(about), kind)


class Chosen(House):
    def test_what_is_refused_changes_nothing(self):
        before = json.dumps(self.desk.settings)
        for given in ([], {"films": 1}, {"films": "yes"}, {"films": None}, {"nobody": True}, {"films": False, "": True}):
            self.assertEqual(self.post("settings", {"sections": given, "limit": 55, "radarr": {"url": "http://127.0.0.1:9", "key": "another-key-0123"}}, 400)["error"], "not_json", given)
            self.assertEqual(json.dumps(self.desk.settings), before, given)
        self.assertEqual(self.desk.key("radarr"), library.KEY)
        self.assertEqual(self.post("settings", {"sections": {"music": False}})["sections"], {"films": True, "series": True, "music": False, "other": True})   # what is not named stays
        self.assertEqual(self.post("settings", {"limit": 55})["sections"]["music"], False)

    def test_who_is_told(self):
        self.assertEqual(self.get("session")["sections"], dict.fromkeys(sections.NAMES, True))
        inside, self.session = self.session, ""
        self.assertFalse({"sections", "art"} & set(self.get("session")))
        self.assertFalse({"sections", "art"} & set(self.post("login", {"password": "wrong"}, 403)))
        self.assertEqual(self.post("login", {"password": "correct horse"})["sections"], dict.fromkeys(sections.NAMES, True))
        self.session = inside

    def test_the_settings(self):
        settings = self.get("settings")
        self.assertEqual((settings["holds"], settings["servers"]["plex"]["videos"]), ({"films": {"count": 4, "size": 98 * GB}, "series": {"count": 1, "size": 3 * GB}, "music": {"count": 1, "size": 5 * GB}, "other": None}, ["5"]))

    def test_music_is_read_when_it_is_switched_on(self):
        self.show(music=False)
        with mock.patch("mediacontrol.shelf.subprocess.Popen", return_value=mock.Mock(returncode=0, stdout=mock.Mock(__iter__=lambda s: iter(()), close=lambda: None))) as started:
            self.shelf.refresh(time.time(), 0)
            self.assertNotIn("LIDARR_URL", started.call_args[1]["env"])
            for _ in range(100):
                if not self.shelf.process:
                    break
                time.sleep(.02)
            started.reset_mock()
            self.show(music=True)
            self.get("frame")   # the library is as new as before, and is read all the same
            self.assertIn("LIDARR_URL", started.call_args[1]["env"])

    def test_the_reading(self):
        env = self.desk.surroundings(("radarr", "sonarr", "lidarr", "plex"))
        self.assertEqual(env["PLEX_FILMS"], "1")   # it was picked as one of films once, and is one of other videos
        env["PLEX_FILMS"] = "1,5"
        self.rest.asked.clear()
        table = look.look(env, lambda line: None)
        self.assertEqual((table["format"], table["music"]["songs"], [a[2] for a in self.rest.asked if a[2].endswith("/all")]), (1, 20, ["/library/sections/1/all", "/library/sections/3/all"]))   # the other videos are never read
        self.assertNotIn("A Band", json.dumps(table))
        self.houses["lidarr"].quiet = ("artist",)
        with mock.patch("library_check.sources.PAUSE", 0):
            table = look.look(env, lambda line: None)
        self.assertEqual(("music" in table, len(table["films"]), len(table["series"])), (False, 5, 1))
        only = {k: v for k, v in env.items() if not k.startswith(("RADARR", "SONARR", "PLEX"))}
        self.houses["lidarr"].quiet = ()
        with tempfile.TemporaryDirectory() as place, mock.patch.dict(os.environ, only, clear=True), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(look.main([os.path.join(place, "out.json")]), 0)
            table = store.read_json(os.path.join(place, "out.json"), {})
        self.assertEqual((table["music"]["artists"], table["disks"][0]["total"]), (1, 1000 * GB))

    def test_a_house_with_music_only(self):
        self.desk.set_server("radarr", "", "")
        self.desk.set_server("sonarr", "", "")
        self.show(films=False, series=False)
        self.read_again()
        self.fresh()
        self.assertEqual((self.get("frame")["hidden"], self.get("frame")["down_of"], self.get("space?section=music")["kinds"]["music"]), ([], {"music": 2}, [1, 5 * GB]))
        self.assertEqual([p["id"] for p in self.get("board?app=lidarr")["lists"]], ["artists", "missing"])

    def test_a_house_without_films(self):
        """Nothing leads to the repairs of the films where there is no Radarr, although their section is shown."""
        self.desk.tools["another"] = {**self.desk.tools["library-check"], "ignore": False}
        self.desk._take("library-check", json.dumps({"result": 1, "rows": FOUND[2:4], "facts": []}).encode(), time.time())
        self.desk._put("another", {"rows": [{**finding("things", 1, "Nobody Knows", None), "link": None}], "facts": [], "taken": time.time()}, "work")
        self.assertEqual(self.get("frame")["fix_of"], {"films": 1, "series": 2})
        self.desk.set_server("radarr", "", "")
        self.assertEqual((self.get("frame")["fix_of"], self.get("frame")["fix"]), ({"series": 3}, 3))
        self.assertEqual(len(self.get("repair?section=series")["rows"]), 3)

    def test_what_was_left_out_of_the_downloads(self):
        """It can be seen and taken back in each section, also in one that has no page for repairs."""
        self.assertEqual([self.get(f"downloads?section={s}")["aside"] for s in ("", "films", "series", "music")], [2, 0, 1, 1])
        rows = self.get("repair?section=music&aside=1")["aside"]
        self.assertEqual([(r["what"], r["key"], r["title"]) for r in rows], [("hidden", "lidarr:Y", "An Album")])
        self.post("decide", {"what": "hidden", "key": "lidarr:Y", "back": True})
        self.assertEqual(self.get("downloads?section=music")["aside"], 0)
        self.show(series=False)
        self.assertEqual(self.get("downloads")["aside"], 0)

    def test_boards(self):
        self.show(music=False, other=False, films=False)
        boards = {app: self.get(f"board?app={app}") for app in ("radarr", "sonarr", "lidarr", "bazarr", "slskd", "sabnzbd", "plex")}
        self.assertEqual({app: b["hidden"] for app, b in boards.items()}, {"radarr": ["films"], "sonarr": [], "lidarr": ["music"], "bazarr": ["films"], "slskd": ["music"], "sabnzbd": ["films", "music"], "plex": ["films", "other"]})
        lists = {app: {p["id"]: [r["title"] for r in p["rows"]] for p in b["lists"]} for app, b in boards.items()}
        self.assertEqual((list(lists["bazarr"]), lists["sabnzbd"]["queue"], lists["plex"]), (["episodes", "providers", "tasks"], ["A.Show.S01E03-GRP", "Something.Else-GRP"], {"playing": ["The Second"], "libraries": ["Series"]}))
        self.assertEqual(next(p["count"] for p in boards["sabnzbd"]["lists"] if p["id"] == "queue"), 2)

    def figures(self, *names):
        return {app: {f["id"]: f["value"] for f in self.get(f"board?app={app}")["facts"]} for app in names}

    def test_the_figures_of_the_programs(self):
        """How many there are of something is left out with it. How a program goes, how fast and what is free stays."""
        for name in ("radarr", "sonarr", "lidarr"):
            self.desk.set_server(name, f"{self.door}/{name}", apps.KEYS[name])
        names = ("radarr", "sonarr", "lidarr", "bazarr", "slskd", "plex")
        every, gone = self.figures(*names), {"films": {"radarr": {"queue", "missing"}, "bazarr": {"films_lack"}, "plex": {"films"}}, "series": {"sonarr": {"queue", "missing"}, "bazarr": {"episodes_lack"}, "plex": {"series", "episodes"}},
                                            "music": {"lidarr": {"queue", "missing", "artists", "followed"}, "slskd": {"loading", "waiting", "failed", "shared"}}, "other": {"plex": {"videos"}}}
        for section in sections.NAMES:
            self.show(**{section: False})
            now = self.figures(*names)
            self.assertEqual({app: set(every[app]) - set(now[app]) for app in names}, {app: gone[section].get(app, set()) for app in names}, section)
            cards = {c["id"]: [f["id"] for f in c["facts"]] for c in self.get("apps")["apps"]}
            self.assertEqual([app for app in names if set(cards[app]) - set(now[app])], [], section)
        self.assertEqual((every["plex"]["playing"], now["plex"]["playing"], now["plex"]["films"]), (3, 2, 1234))

    def test_the_figures_of_what_loads(self):
        """Those of SABnzbd without what is waited for by a section that is hidden, and of Transmission as its own page has them, at once."""
        every = self.figures("sabnzbd", "transmission")
        self.assertEqual((every["sabnzbd"]["queue"], every["transmission"]["torrents"]), (4, 8))
        for section, loads in (("films", 6), ("series", 6), ("music", 6), ("other", 8)):
            self.show(**{section: False})
            now = self.figures("sabnzbd", "transmission")
            less = section != "other"
            self.assertEqual((now["sabnzbd"]["queue"], every["sabnzbd"]["left"] - now["sabnzbd"]["left"], now["transmission"]["torrents"]), (4 - less, 250 * apps.MB * less, loads), section)
            self.assertEqual(now["sabnzbd"]["speed"], every["sabnzbd"]["speed"])

    def test_what_a_program_says_of_a_list_that_is_hidden(self):
        """An error can have a path in it. That there is one is told all the same."""
        self.desk.set_server("radarr", f"{self.door}/radarr", apps.KEYS["radarr"])
        self.rest.fails = {("bazarr", "/api/movies/wanted"): (500, b"/films/The Dubbed One is gone"), ("radarr", "/api/v3/queue/status"): (500, b"/films/The Dubbed One is gone")}
        for films in (True, False):
            self.show(films=films)
            for app in ("bazarr", "radarr"):
                self.desk.apps.anew()
                board = self.get(f"board?app={app}")
                self.assertEqual((board["silent"], any("The Dubbed One" in p["text"] for p in board["problems"])), ("server_said", films), app)

    def test_a_warning_with_a_title_in_it(self):
        self.desk.set_server("radarr", f"{self.door}/radarr", apps.KEYS["radarr"])
        health = [{"type": "error", "source": "RemovedMovieCheck", "message": "The Dubbed One (tmdbid 1001) was removed"}, {"type": "error", "source": "DownloadClientCheck", "message": "Nobody answers"}]
        self.rest.fails = {("radarr", "/api/v3/health"): (200, health)}
        self.assertEqual(len(self.get("board?app=radarr")["problems"]), 2)
        self.show(films=False)
        self.assertEqual([p["text"] for p in self.get("board?app=radarr")["problems"]], ["Nobody answers"])


class Settled(unittest.TestCase):
    """What stands in the settings, without a server."""

    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.place = place.name

    def test_what_is_shown_at_first(self):
        desk = Desk(self.place)
        self.assertEqual((desk.settings["sections"], sections.chosen(desk), sections.off(desk)), (sections.DEFAULT, {"films": True, "series": True, "music": False, "other": False}, {"music", "other"}))
        desk.settings.update(limit=77)
        del desk.settings["sections"]
        desk.save_settings()   # as a version before this one left it
        again = Desk(self.place)
        self.assertEqual((again.settings["sections"], again.settings["limit"], again.notes), (sections.DEFAULT, 77, []))
        again.settings["sections"] = {"films": False, "music": "yes", "nobody": True}   # somebody wrote into the file
        self.assertEqual(sections.chosen(again), {**sections.DEFAULT, "films": False})

    def test_the_words_of_the_module(self):
        desk = Desk(self.place)
        self.assertEqual([sections.holds(desk, s) for s in ("radarr", "lidarr", "slskd", "plex", "transmission", None)], [True, False, False, True, True, True])
        self.assertEqual((sections.choice(desk), sections.choice(desk, "series")), ({"", "films", "series"}, {"series"}))
        for section, code in (("music", "section_off"), ("nothing", "no_page")):
            with self.assertRaises(Refused) as said_:
                sections.choice(desk, section)
            self.assertEqual(said_.exception.code, code)
        self.assertEqual((sections.of_row({"group": "gaps", "link": None}, True), sections.of_row({"group": "gaps", "link": None}, False), sections.of_row({"group": "x", "link": {"server": "lidarr"}}, False)), ("series", "", "music"))


if __name__ == "__main__":
    unittest.main()
