# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Made-up servers of the other programs, all behind one door: each lives at an address of its own below it. They answer in
the form the real ones do, with everything in it that must never be passed on. Nothing in it is anybody's."""
import http.server
import json
import re
import threading
import urllib.parse

KEYS = {name: f"key-of-{name}-0001" for name in ("radarr", "sonarr", "lidarr", "prowlarr", "bazarr", "jackett", "sabnzbd", "slskd", "plex")}
HEADS = {"radarr": "X-Api-Key", "sonarr": "X-Api-Key", "lidarr": "X-Api-Key", "prowlarr": "X-Api-Key", "bazarr": "X-API-KEY", "slskd": "X-API-Key", "plex": "X-Plex-Token"}
FAMILY = ("radarr", "sonarr", "lidarr", "prowlarr")
# Words that stand in the answers and must not come out of the desk again.
HIDDEN = ("HIDDEN-LOGIN", "HIDDEN-PASSWORD", "HIDDEN-PASSKEY", "Hidden Title", "somebody", "stranger")
MB, GB = 2**20, 2**30


def tasks():
    return [{"name": "RSS Sync", "taskName": "RssSync", "interval": 15, "lastExecution": "2026-01-06T10:00:00.1234567Z", "nextExecution": "2026-01-06T10:15:00Z"}, {"name": "Backup", "taskName": "Backup", "interval": 10080, "lastExecution": "0001-01-01T00:00:00Z", "nextExecution": "2026-01-07T00:00:00Z"}]


def past(number, event, release, **more):
    return {"id": number, "eventType": event, "sourceTitle": release, "date": f"2026-01-06T1{number % 10}:00:00Z", "quality": {"quality": {"name": "Bluray-1080p"}}, "data": {"downloadUrl": "http://indexer/get?passkey=HIDDEN-PASSKEY"}, **more}


def indexer(number, name, enable=True, privacy="private"):
    return {"id": number, "name": name, "enable": enable, "privacy": privacy, "protocol": "torrent", "priority": 25, "indexerUrls": [f"https://www.{name.lower()}.example/"],
            "fields": [{"name": "username", "value": "HIDDEN-LOGIN"}, {"name": "password", "value": "HIDDEN-PASSWORD"}, {"name": "baseUrl", "value": f"https://{name.lower()}.example/rss?passkey=HIDDEN-PASSKEY"}]}


def slot(number, status, name, **more):
    return {"nzo_id": f"SABnzbd_nzo_{number}", "status": status, "filename": name, "cat": "films", "mb": "1000.0", "mbleft": "250.0", "percentage": "75", "password": "HIDDEN-PASSWORD", **more}


def song(number, state, size=10 * MB, here=0, **more):
    return {"id": f"id-{number}", "username": "stranger one", "filename": f"@@share\\music\\Some Band\\First Album\\0{number}.flac", "size": size, "state": state, "bytesTransferred": here, "averageSpeed": 1000.5, "requestedAt": "2026-01-06T10:00:00", **more}


def video(number, title, minutes=10, size=GB, added=1_767_000_000, **more):
    """One entry of a library of other videos."""
    return {"ratingKey": str(number), "type": "movie", "title": title, "duration": minutes * 60_000, "addedAt": added, "thumb": f"/library/metadata/{number}/thumb/{added}",
            "Media": [{"duration": minutes * 60_000, "width": 1920, "height": 1080, "videoResolution": "1080", "videoCodec": "h264", "Part": [{"size": size, "file": "/videos/HIDDEN-LOGIN.mkv"}]}], **more}


def copied(number, path, size=8 * GB, minutes=110, width=1920, height=800, video="h264", sound=("eng",), subs=("eng",), exists=True, channels=6, codec="ac3", **picture):
    """One version of a film or an episode, as the page of its title in Plex tells it. Lists leave `Stream` and `exists` out."""
    paths = [path] if isinstance(path, str) else path
    streams = [{"streamType": 1, "codec": video, "height": height, "width": width, **picture}, *({"streamType": 2, "codec": codec, "channels": channels, **({"languageCode": s} if s else {})} for s in sound), *({"streamType": 3, "codec": "srt", "languageCode": s} for s in subs)]
    return {"id": number, "duration": minutes * 60_000, "width": width, "height": height, "videoResolution": "1080", "videoCodec": video, "Part": [{"id": number * 10 + n, "file": p, "size": size, "exists": exists, "Stream": streams} for n, p in enumerate(paths)]}


def titled(number, title, year, *media, tmdb=0, **more):
    """A film in a library of Plex with its versions, or with `grandparentTitle` in `more` an episode."""
    return {"ratingKey": str(number), "type": "episode" if "grandparentTitle" in more else "movie", "title": title, "year": year, "Guid": [{"id": f"tmdb://{tmdb}"}] if tmdb else [], "Media": list(media), **more}


def listed(row):
    """The same in the list of a whole library."""
    return {**row, "Media": [{**m, "Part": [{k: v for k, v in p.items() if k not in ("Stream", "exists")} for p in m["Part"]]} for m in row["Media"]]}


HOME_VIDEOS = {"key": "5", "title": "Home Videos", "type": "movie", "agent": "tv.plex.agents.none", "scanner": "Plex Video Files", "scannedAt": 1_767_600_000, "refreshing": False}


class House:
    """What all of them know, and what each was asked to do."""

    def __init__(self):
        self.ends, self.shelves = {"status": "completed"}, []   # how a command ends, and further libraries of Plex
        self.movies, self.episodes = [], []   # what is in its libraries 1 and 3, as `titled` makes it
        self.asked, self.fails, self.hold = [], {}, None   # `fails`: {(program, start of the call): (status, body)}, with status 0 it hangs up; `hold`: a call to a program in it waits for its event
        self.artists = [{"id": n, "artistName": f"Band {n:03d}", "monitored": bool(n % 2), "statistics": {"albumCount": 3, "trackFileCount": 20, "sizeOnDisk": GB, "percentOfTracks": 66.666}} for n in range(1, 131)]
        self.albums = [{"id": n, "title": f"Album {n}", "releaseDate": "2001-02-03T00:00:00Z", "artist": {"artistName": f"Band {n:03d}", "path": "/music/HIDDEN-LOGIN"}} for n in range(1, 71)]
        self.indexers = [indexer(1, "Beta"), indexer(2, "Alpha", False, "public"), indexer(3, "Gamma", privacy="semiPrivate")]
        self.broken = {3: "Unable to connect: https://gamma.example/rss?passkey=HIDDEN-PASSKEY answers 503"}   # what a test of these sites says
        self.sab = {"paused": False, "limit": "100", "line": True, "warnings": [{"type": "WARNING", "text": "Could not fetch http://news.example/get?apikey=HIDDEN-PASSKEY", "time": 1}, {"type": "ERROR", "text": "Disk full", "time": 2}],
                    "queue": [slot("aa1", "Downloading", "A.Film.2001-GRP{{HIDDEN-PASSWORD}}"), slot("bb2", "Paused", "B.Film.2002-GRP"), slot("cc3", "Queued", "C.Film.2003-GRP", cat="*")],
                    "past": [{"nzo_id": "SABnzbd_nzo_dd4", "status": "Completed", "name": "D.Film.2004-GRP", "bytes": 3 * GB, "completed": 1_767_600_000, "fail_message": "", "url": "http://news.example/get?apikey=HIDDEN-PASSKEY", "storage": "/x"},
                             {"nzo_id": "SABnzbd_nzo_ee5", "status": "Failed", "name": "E.Film.2005-GRP", "bytes": GB, "completed": 1_767_500_000, "fail_message": "Aborted, cannot be completed", "password": "HIDDEN-PASSWORD"}, {"nzo_id": "SABnzbd_nzo_ff6", "status": "Extracting", "name": "F.Film", "bytes": GB, "completed": 0}]}
        self.net = "Connected, LoggedIn"
        self.songs = [song(1, "Completed, Succeeded", here=10 * MB), song(2, "InProgress", here=5 * MB), song(3, "Queued, Remotely"), song(4, "Completed, Errored", exception="stranger one said no")]
        self.sites = [("alpha", "Alpha", "public"), ("beta", "Beta", "private"), ("gamma", "Gamma", "semi-private")]
        self.empties = []
        who = {"User": {"title": "somebody"}, "Player": {"state": "playing", "title": "somebody's phone", "address": "192.0.2.7"}}
        self.machine, self.videos, self.small = "HIDDEN-LOGIN", [], True   # the videos of the library 5, as `video` makes them, and whether it makes small pictures
        self.playing = [{"title": "A Film", "year": 2001, "librarySectionID": "1", "duration": 6_000_000, "viewOffset": 1_500_000, **who}, {"title": "Hidden Title", "grandparentTitle": "Hidden Title", "librarySectionID": "2", "duration": 60, "viewOffset": 30, **who, "Player": {"state": "paused"}}]

    def did(self, program) -> list:
        """What was changed in one of them, as (method, call, query, body)."""
        return [a[1:] for a in self.asked if a[0] == program and a[1] != "GET"]

    def answer(self, program, method, path, query, body):
        """What the program says: something for JSON, bytes, or (status, either)."""
        self.asked.append((program, method, path, query, body))
        for (who, start), (status, said) in self.fails.items():
            if who == program and path.startswith(start):
                return status, said
        return self._arr(program, method, path, query, body) if program in FAMILY else getattr(self, "_" + program)(method, path, query, body)

    # ---- Radarr and its family

    def _arr(self, program, method, path, query, body):
        name = path.removeprefix("/api/v3/" if program in ("radarr", "sonarr") else "/api/v1/")
        if name == path:
            return 404, {}
        if name == "command":
            return {"id": 1, "name": body["name"], "status": "queued"} if method == "POST" else [{"name": "Backup", "status": "started"}, {"name": "RssSync", "status": "completed"}]
        if name.startswith("command/"):
            return {"id": 1, **self.ends}
        if own := getattr(self, "_" + program, None):
            found = own(method, name, query, body)
            if found is not None:
                return found
        release, film, series = "A.Film.2001.1080p-GRP", {"title": "A Film", "year": 2001}, {"series": {"title": "A Show"}, "episode": {"seasonNumber": 1, "episodeNumber": 2}}
        about = film if program == "radarr" else None
        return {"system/status": {"appName": program.capitalize(), "version": "6.0.1", "startupPath": "/x", "authentication": "forms"},
                "health": [{"type": "error", "source": "IndexerStatusCheck", "message": f"No answer from https://site.example/api?apikey=HIDDEN-PASSKEY since today, api key: {KEYS[program]}", "wikiUrl": "https://wiki.example/"}, {"type": "warning", "message": "An update is there"}, {"type": "ok", "message": "Well"}],
                "queue/status": {"totalCount": 7, "errors": True}, "wanted/missing": {"totalRecords": 42, "records": []}, "diskspace": [{"path": "/", "freeSpace": 5, "totalSpace": GB}, {"path": "/films", "freeSpace": 150 * GB, "totalSpace": 1000 * GB}], "system/task": tasks(),
                "history": {"records": [past(5, "grabbed", release, movie=about, **(series if program == "sonarr" else {})), past(4, "downloadFolderImported", release, movie=about), past(3, "movieFileRenamed", release, movie=about), past(2, "movieFileDeleted", "/films/A Film/a.mkv", movie=about),
                                        past(1, "downloadFailed", release)]}}.get(name, (404, {"message": "NotFound"}))

    def _lidarr(self, method, name, query, body):
        if name == "wanted/missing":
            start = (int(query["page"]) - 1) * int(query["pageSize"])
            return {"totalRecords": len(self.albums), "records": self.albums[start:start + int(query["pageSize"])]}
        if name == "artist/editor" and method == "PUT":
            for a in self.artists:
                a["monitored"] = body["monitored"] if a["id"] in body["artistIds"] else a["monitored"]
            return 202, []
        return self.artists if name == "artist" else None

    def _prowlarr(self, method, name, query, body):
        if name == "indexer/test":
            said = self.broken.get(body["id"])
            return (400, [{"propertyName": "", "errorMessage": said, "severity": "error"}]) if said else {}
        if name == "indexer/testall":
            rows = [{"id": i["id"], "isValid": i["id"] not in self.broken, "validationFailures": [{"errorMessage": self.broken[i["id"]]}] if i["id"] in self.broken else []} for i in self.indexers]
            return (400 if self.broken else 200), rows
        if found := re.fullmatch(r"indexer/(\d+)", name):
            place = next((n for n, i in enumerate(self.indexers) if i["id"] == int(found[1])), None)
            if place is None:
                return 404, {"message": "NotFound"}
            if method == "PUT":
                self.indexers[place] = body
            return self.indexers[place]
        return {"indexer": self.indexers, "indexerstatus": [{"id": 1, "indexerId": 1, "disabledTill": "2026-01-06T20:00:00Z"}],
                "indexerstats": {"indexers": [{"indexerId": 1, "indexerName": "Beta", "numberOfQueries": 100, "numberOfRssQueries": 20, "numberOfAuthQueries": 1, "numberOfGrabs": 5, "numberOfFailedQueries": 7, "numberOfFailedGrabs": 1}], "hosts": [{"host": "somebody"}]},
                "applications": [{"id": 1, "name": "Radarr", "implementationName": "Radarr", "syncLevel": "fullSync", "fields": [{"name": "apiKey", "value": "HIDDEN-PASSWORD"}]}, {"id": 2, "name": "For music", "implementationName": "Lidarr", "syncLevel": "disabled"}]}.get(name)

    # ---- the others

    def _bazarr(self, method, path, query, body):
        name, start = path.removeprefix("/api/"), int(query.get("start", 0))
        if method != "GET":
            return 204, b""
        lack = [{"name": "Arabic", "code2": "ar", "forced": False}, {"name": "English", "code2": "en"}]
        films = [{"title": f"Film {n}", "radarrId": n, "missing_subtitles": lack, "sceneName": "x"} for n in range(1, 65)]
        return {"system/status": {"data": {"bazarr_version": "1.5.3", "bazarr_config_directory": "/HIDDEN-LOGIN"}}, "badges": {"episodes": 1, "movies": 64, "providers": 1, "status": 0}, "system/health": {"data": [{"object": "A folder", "issue": "It is not there"}]},
                "movies/wanted": {"data": films[start:start + int(query.get("length", 0))], "total": 64},
                "episodes/wanted": {"data": [{"seriesTitle": "A Show", "episode_number": "1x02", "episodeTitle": "The Second", "missing_subtitles": lack[:1], "sonarrSeriesId": 3, "sonarrEpisodeId": 31}], "total": 1},
                "providers": {"data": [{"name": "first", "status": "Good", "retry": "-"}, {"name": "second", "status": "TooManyRequests", "retry": "in 3 hours"}]},
                "system/tasks": {"data": [{"job_id": "wanted_search", "name": "Search for wanted", "interval": "every 6 hours", "next_run_in": "in an hour", "job_running": True}]}}.get(name, (404, {}))

    def _sabnzbd(self, method, path, query, body):
        if path != "/api" or query.get("apikey") != KEYS["sabnzbd"]:
            return 403, b"API Key Incorrect"
        s, mode, name, value = self.sab, query["mode"], query.get("name"), query.get("value")
        if mode in ("pause", "resume"):
            s["paused"] = mode == "pause"
        elif mode == "queue" and name:
            if not any(x["nzo_id"] == value for x in s["queue"]):
                return {"status": False, "nzo_ids": []}
            s["queue"] = [x if x["nzo_id"] != value else {**x, "status": {"pause": "Paused", "resume": "Queued"}.get(name)} for x in s["queue"] if name != "delete" or x["nzo_id"] != value]
        elif mode == "queue":
            slots = [x for x in s["queue"] if query.get("search", "").lower() in x["filename"].lower()]
            return {"queue": {"version": "4.5.0", "paused": s["paused"], "status": "Paused" if s["paused"] else "Downloading", "kbpersec": "2048.0", "mbleft": "500.0", "diskspace2": "100.5", "speedlimit": s["limit"], "speedlimit_abs": "1000" if s["line"] else "0", "noofslots": len(slots), "noofslots_total": len(s["queue"]),
                              "slots": slots[int(query.get("start", 0)):][:int(query["limit"])]}}
        elif mode == "history" and not name:
            return {"history": {"noofslots": len(s["past"]), "slots": s["past"]}}
        elif mode == "history":
            s["past"] = [x for x in s["past"] if x["nzo_id"] != value]
        elif mode == "warnings" and not name:
            return {"warnings": s["warnings"]}
        elif mode == "warnings":
            s["warnings"] = []
        elif mode == "config":
            s["limit"] = value
        elif mode != "retry":
            return {"status": False, "error": "not implemented"}
        return {"status": True}

    def _slskd(self, method, path, query, body):
        name = path.removeprefix("/api/v0/")
        if name == "server":
            self.net = "Connected, LoggedIn" if method == "PUT" else "Disconnected"
            return 204, b""
        if name == "shares":
            return {"local": [{"id": "a1", "alias": "music", "localPath": "/music", "directories": 12, "files": 340, "isExcluded": False}, {"id": "a2", "localPath": "/music/HIDDEN-LOGIN", "isExcluded": True}]} if method == "GET" else (204, b"")
        if found := re.fullmatch(r"transfers/downloads/stranger one/([a-z0-9-]+)", name):
            for x in self.songs:
                x["state"] = "Completed, Cancelled" if x["id"] == found[1] else x["state"]
            return 204, b""
        if name == "transfers/downloads/stranger one":
            for x in self.songs:
                x["state"] = "Queued, Locally" if any(x["filename"] == f["filename"] for f in body) else x["state"]
            return 201, {}
        return {"application": {"version": {"full": "0.25.0", "current": "0.25.0"}, "server": {"state": self.net, "isLoggedIn": "LoggedIn" in self.net, "address": "vps.example:2271"}, "user": {"username": "HIDDEN-LOGIN"}, "shares": {"files": 340}},
                "transfers/downloads": [{"username": "stranger one", "directories": [{"directory": "@@share\\music\\Some Band\\First Album", "fileCount": 4, "files": self.songs}, {"directory": "empty", "files": []}]}]}.get(name, (404, {}))

    def _jackett(self, method, path, query, body):
        found = re.fullmatch(r"/api/v2\.0/indexers/([a-z]+)/results/torznab/api", path)
        if not found or query.get("apikey") != KEYS["jackett"]:
            return 401 if found else 302, b'<?xml version="1.0" encoding="UTF-8"?><error code="100" description="Invalid API Key" />'
        if query["t"] == "indexers":
            return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?><indexers>" + "".join(f'<indexer id="{i}" configured="true"><title>{name}</title><link>https://{i}.example/?passkey=HIDDEN-PASSKEY</link><type>{kind}</type></indexer>' for i, name, kind in self.sites) + "</indexers>").encode()
        if found[1] in self.empties:
            return 500, f'<error code="900" description="Jackett.Exception: https://{found[1]}.example/?apikey={KEYS["jackett"]} &amp; more: no answer" />'.encode()
        return b'<?xml version="1.0"?><rss><channel><item><title>R1</title><link>http://x/dl?jackett_apikey=HIDDEN-PASSKEY</link></item><item><title>R2</title></item></channel></rss>'

    def _plex(self, method, path, query, body):
        if method == "PUT" or path.endswith("/refresh"):
            self.asked[-1] = ("plex", "PUT" if method == "PUT" else "SCAN", path, query, body)
            return b""
        if path == "/library/sections/5/all":
            rows = [v for v in self.videos if query.get("title", "").casefold() in v["title"].casefold()]
            name, _, down = query.get("sort", "titleSort").partition(":")
            rows.sort(key=lambda v: {"titleSort": v["title"], "mediaSize": v["Media"][0]["Part"][0]["size"]}.get(name) or v.get(name, 0), reverse=down == "desc")
            start, size = int(query.get("X-Plex-Container-Start", 0)), int(query.get("X-Plex-Container-Size", len(rows)))
            return {"MediaContainer": {"size": len(rows[start:start + size]), "totalSize": len(rows), "Metadata": rows[start:start + size]}}
        rows = {("/library/sections/1/all", "1"): self.movies, ("/library/sections/3/all", "4"): self.episodes}.get((path, query.get("type")))
        if rows and "X-Plex-Container-Size" not in query:
            return {"MediaContainer": {"size": len(rows), "Metadata": [listed(r) for r in rows]}}
        if found := re.fullmatch(r"/library/metadata/(\d+)", path):
            return next(({"MediaContainer": {"size": 1, "Metadata": [r]}} for r in (*self.movies, *self.episodes) if r["ratingKey"] == found[1]), (404, b"<html>404</html>"))
        if path == "/photo/:/transcode" and self.small or re.fullmatch(r"/library/metadata/\d+/thumb/\d+", path):
            return b"\xff\xd8" + (b"small " if path.startswith("/photo") else b"large ") + (query.get("url") or path).encode()
        return {"/identity": {"MediaContainer": {"version": "1.43.0-abc", "machineIdentifier": self.machine}},
                "/status/sessions": {"MediaContainer": {"size": 2, "Metadata": self.playing}},
                "/library/sections": {"MediaContainer": {"Directory": [{"key": "1", "title": "Films", "type": "movie", "scannedAt": 1_767_600_000, "refreshing": False}, {"key": "2", "title": "Hidden Title", "type": "movie"}, *self.shelves]}},
                "/library/sections/1/all": {"MediaContainer": {"size": 0, "totalSize": 1234}}, "/library/sections/6/all": {"MediaContainer": {"totalSize": 7}}, "/library/sections/3/all": {"MediaContainer": {"totalSize": {"2": 40, "4": 900}.get(query.get("type"), 0)}}, "/library/sections/4/all": {"MediaContainer": {"totalSize": {"8": 30, "9": 200}.get(query.get("type"), 0)}}}.get(path, (404, b"<html>404</html>"))


def start(house, port=0):
    """The door and its address: a program is at `<address>/<its name>`. Close it with shutdown() and server_close()."""
    class Door(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            path, _, query = self.path.partition("?")
            data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            _, program, rest = urllib.parse.unquote(path).split("/", 2)
            if house.hold and program in house.hold:
                house.hold[program].wait(20)
            if program in HEADS and self.headers.get(HEADS[program]) != KEYS[program]:
                said = 401, {"error": "Unauthorized"}
            else:
                said = house.answer(program, self.command, "/" + rest, dict(urllib.parse.parse_qsl(query, keep_blank_values=True)), json.loads(data) if data else None)
            status, body = said if isinstance(said, tuple) else (200, said)
            if not status:   # it hangs up
                self.close_connection = True
                return
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            if 300 <= status < 400:
                self.send_header("Location", "/login")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass   # who asked did not want to wait

        do_POST = do_PUT = do_PATCH = do_DELETE = do_GET

        def log_message(self, *args):
            pass
    class Doors(http.server.ThreadingHTTPServer):
        daemon_threads, request_queue_size = True, 64   # ten programs are asked at once here
    server = Doors(("127.0.0.1", port), Door)
    threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
