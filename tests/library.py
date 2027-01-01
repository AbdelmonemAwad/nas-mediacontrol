# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""A made-up Radarr, Sonarr and Lidarr that hold a small library and do what they are asked, in memory. Nothing in it is anybody's."""
import copy
import http.server
import itertools
import json
import re
import threading
import urllib.parse

KEY = "stand-in"
GB = 2**30


def film(number, title, year, resolution=1080, quality="Bluray-1080p", size=8 * GB, spoken="eng", language="English", minutes=110, took="1:50:00", **more):
    """A film as Radarr tells it; without a file when `size` is 0."""
    out = {"id": number, "title": title, "year": year, "tmdbId": 1000 + number, "titleSlug": str(1000 + number), "monitored": True, "hasFile": bool(size), "runtime": minutes, "certification": "PG", "genres": ["Drama", "Crime"],
           "originalLanguage": {"id": 1, "name": language}, "ratings": {"imdb": {"value": 8.1, "votes": 400_000}}, "path": f"/films/{title}"}
    if size:
        out["movieFile"] = {"id": number * 10, "size": size, "dateAdded": "2026-01-05T10:00:00Z", "quality": {"quality": {"name": quality, "resolution": resolution}}, "mediaInfo": {"runTime": took, "audioLanguages": spoken},
                            "path": f"/films/{title}/film.mkv"}
    return {**out, **more}


def waits(number, release, of=None, said="", state="importBlocked", quality="Bluray-1080p", resolution=1080, size=9 * GB, **more):
    """One line of the queue, of a download that has come and was not taken."""
    return {"id": number, "title": release, "movieId": of, "status": "completed", "trackedDownloadState": state, "statusMessages": [{"title": release, "messages": [said] if said else []}], "size": size, "sizeleft": 0,
            "quality": {"quality": {"id": 7, "name": quality, "resolution": resolution}, "revision": {"version": 1}}, "languages": [{"id": 1, "name": "English"}], "outputPath": f"/downloads/{release}", "downloadId": f"D{number}", **more}


def films() -> list:
    return [film(1, "The Dubbed One", 2004, spoken="rus"), film(2, "Étoile & Sons", 1999, 480, "DVD", 2 * GB), film(3, "Great Voyage", 2010, 2160, "Remux-2160p", 80 * GB), film(4, "Great Voyage II", 2013, size=0, monitored=False),
            film(5, "Night Fear", 2015, genres=["Horror"], certification="R")]


def queue() -> list:
    return [waits(1, "The.Dubbed.One.2004.1080p.BluRay.x264-GRP", 1, "Not an upgrade for existing movie file"), waits(2, "Etoile.and.Sons.1999.2160p.WEB-DL-GRP", None, "Movie title mismatch, automatic import is not possible", resolution=2160, quality="WEBDL-2160p"),
            waits(3, "Great Voyage II 2013 COMPLETE UHD Blu-ray 2160p-GRP", 4, "Movie title mismatch", quality="BR-DISK"), waits(4, "Great.Voyage.II.2013.1080p-GRP", 4, "Movie title mismatch"),
            waits(5, "Nobody.Knows.This.2001.720p-GRP", None, "Unknown Movie", quality="WEBDL-720p", resolution=720), waits(6, "Night.Fear.2015.2160p-GRP", 5, status="downloading", state="downloading", sizeleft=3 * GB, timeleft="01:00:00")]


def part(number, release, of=None, piece=None, said="", server="sonarr", **more):
    """The same for an episode, or for an album of the artist 9."""
    names = {"seriesId": of, "episodeId": piece, "seasonNumber": 1} if server == "sonarr" else {"albumId": of, "artistId": 9, "album": {"id": of, "title": "An Album"} if of else None, "artist": {"id": 9, "artistName": "A Band"} if of else None}
    return {**waits(number, release, said=said), "movieId": None, "protocol": "torrent", **names, **more}


def episode(number, file=0, season=1, title="", **more):
    return {"id": number, "episodeFileId": file, "seasonNumber": season, "episodeNumber": number - 30, "title": title or f"Part {number - 30}", "runtime": 50, **more}


def track(number, file=0):
    return {"id": number, "trackFileId": file, "hasFile": bool(file), "trackNumber": str(number - 60), "mediumNumber": 1, "title": f"Song {number - 60}"}


def file_of(number, quality="WEBDL-1080p", resolution=1080, size=3 * GB, took="50:00", spoken="eng", **more):
    return {**more, "id": number, "size": size, "dateAdded": "2026-01-02T00:00:00Z", "quality": {"quality": {"name": quality, "resolution": resolution}}, "mediaInfo": {"runTime": took, "audioLanguages": spoken, "audioStreamCount": 1}}


def line(**more):
    """Where something came from, as every page tells it."""
    return {"site": "", "private": False, "guarded": False, "kind": "", "known": False, "group": "", "when": 0, "page": "", "why": "", **more}


SERIES = [{"id": 3, "title": "A Show", "year": 2020, "titleSlug": "a-show", "originalLanguage": {"id": 1, "name": "English"}, "ratings": {"value": 8.0, "votes": 90_000}, "statistics": {"episodeFileCount": 1}},
          {"id": 4, "title": "Awaited", "year": 2026, "titleSlug": "awaited", "statistics": {"episodeFileCount": 0}}]
SAGAS = [{"id": 1, "title": "Great Voyage Collection", "qualityProfileId": 6, "rootFolderPath": "/films", "movies": [
    {"tmdbId": 1003, "title": "Great Voyage", "year": 2010, "runtime": 110, "status": "released", "ratings": {"tmdb": {"value": 7, "votes": 900}}}, {"tmdbId": 1004, "title": "Great Voyage II", "year": 2013, "runtime": 100, "status": "released"},
    {"tmdbId": 1090, "title": "Great Voyage III", "year": 2030, "runtime": 0, "status": "announced"}, {"tmdbId": 1091, "title": "Great Voyage: Making Of", "year": 2011, "runtime": 60, "status": "released"}]}]


class House:
    """What the servers know, and everything they were asked to do."""

    def __init__(self):
        self.films, self.queue, self.asked, self.commands, self.numbers = {f["id"]: f for f in films()}, queue(), [], {}, itertools.count(1)
        self.takes, self.brings = True, {"spoken": "eng", "took": "1:50:00"}   # whether an import works, and what is in the file
        self.pack = [("sample.mkv", 50), ("film.mkv", 40), ("film.nfo", 90)]   # what lies in the folder of a download
        self.trips = 0   # so many questions about a work are answered with an error
        self.hold, self.later, self.stays = None, {}, False   # an import waits for this event; and whether what was taken in stays in the queue
        self.shows, self.albums = [], []   # the queues of Sonarr and Lidarr
        self.pieces = {"episode": [{"id": 31, "episodeFileId": 77, "seasonNumber": 1, "episodeNumber": 1}], "track": []}
        self.files = {"episodefile": {77: {"id": 77, "size": 3 * GB, "dateAdded": "2026-01-02T00:00:00Z", "quality": {"quality": {"name": "WEBDL-2160p", "resolution": 2160}}}}, "trackfile": {}}
        self.artists = [{"id": 9, "artistName": "A Band", "path": "/music/A Band"}]
        self.offers, self.roots, self.client = {}, ["/films", "/series", "/music"], None   # {download: what is read out of its files}; the folders of the library; the Transmission that a download is deleted from
        self.history = []   # what a server took in, and from where
        self.quiet = ()   # what is not answered
        self.offered = {}   # what else is said of a release
        self.name, self.clients, self.lacks = "", [], []   # what it calls itself; the programs it has its downloads loaded by; and the albums it waits for

    def answer(self, method, path, query, body):
        name = re.sub("^/api/v[13]/", "", path)
        if method != "GET":
            self.asked.append((method, name, query if method == "DELETE" else body))
        if name.split("/")[0] in self.quiet:
            return ...
        if name == "history" and "sortKey" in query:   # the newest first, a part at a time, as its pages are numbered at this moment
            page, many, rows = int(query["page"]), int(query["pageSize"]), sorted(self.history, key=lambda e: (e["date"], e["id"]), reverse=True)
            return {"page": page, "pageSize": many, "totalRecords": len(rows), "records": rows[(page - 1) * many:page * many]}
        if name in ("history/movie", "history/series"):   # of one film or series, and without pages
            word = "movieId" if name == "history/movie" else "seriesId"
            return [e for e in self.history if str(e.get(word)) == query[word]]
        if name == "history/since":
            return sorted((e for e in self.history if e["date"][:19] >= query["date"][:19]), key=lambda e: e["date"])
        if found := re.fullmatch(r"queue/(\d+)", name):
            return self.delete(int(found[1]), query)
        if name == "manualimport":
            return self.offers.get(query.get("downloadId") or query["folder"], []) if "seriesId" not in query else [{**r, "series": {"id": int(query["seriesId"])}, "episodes": r["may_be"]} for r in self.offers[query["downloadId"]]]
        if name in self.pieces and len(query) and not {"seriesId", "albumId"} & query.keys():
            wished = query["episodeIds" if name == "episode" else "trackIds"]
            return [p for p in self.pieces[name] if str(p["id"]) in wished]
        if name in self.files and "seriesId" not in query:
            return [f for number, f in self.files[name].items() if str(number) in query["episodeFileIds" if name == "episodefile" else "trackFileIds"]]
        if found := re.fullmatch(r"series/(\d+)", name):
            return next(s for s in SERIES if s["id"] == int(found[1]))
        if found := re.fullmatch(r"movie/(\d+)", name):
            return self.films.get(int(found[1]))
        if found := re.fullmatch(r"command/(\d+)", name):
            self.trips -= 1
            if int(found[1]) in self.later and self.hold.is_set():
                self.take(int(found[1]), self.later.pop(int(found[1])))
            return self.commands[int(found[1])] if self.trips < 0 else ...
        if name == "command":
            return self.command(body) if body else []
        if name == "movie" and method == "POST":
            made = film(max(self.films) + 1, body["title"], body["year"], size=0) | {"tmdbId": body["tmdbId"]}
            self.films[made["id"]] = made
            return made
        if name == "queue":
            rows = self.queue if query.get("includeUnknownMovieItems") else self.albums if query.get("includeUnknownArtistItems") else self.shows
            return {"totalRecords": len(rows), "records": rows}
        if name == "filesystem":
            return {"directories": [], "files": [{"name": name, "path": f"{query['path']}/{name}", "size": size} for name, size in self.pack]}
        if name == "movie/lookup":
            return [{"tmdbId": 5001, "title": "Nobody Knows This", "year": 2001, "runtime": 95}, {"tmdbId": 5002, "title": "Nobody Knows", "year": 1950}]
        if name == "release":
            rows = [("Remux-2160p", 2160, "French", 50, ()), ("Bluray-1080p", 1080, "English", 40, ()), ("WEBDL-1080p", 1080, "English", 2, ()), ("DVD", 480, "English", 9, ("Wrong movie",))]
            return {} if method == "POST" else [{"guid": f"http://indexer/{i}?key=HIDDEN", "indexerId": i, "indexer": "Example", "title": f"R{i}", "quality": {"quality": {"name": q, "resolution": r}}, "size": GB, "languages": [{"name": words}], "seeders": n,
                                                 "releaseWeight": i, "rejections": list(why), **self.offered} for i, (q, r, words, n, why) in enumerate(rows)]
        return {"system/status": {"appName": self.name or ("Lidarr" if path.startswith("/api/v1/") else "Radarr"), "version": "6.0.0"}, "movie": list(self.films.values()), "series": SERIES, "artist": self.artists, "collection": SAGAS, "diskspace": [{"path": "/films", "totalSpace": 1000 * GB, "freeSpace": 150 * GB}],
                "downloadclient": self.clients, "wanted/missing": {"totalRecords": len(self.lacks), "records": self.lacks}, "history": {"page": 1, "totalRecords": len(self.history), "records": self.history}, "config/mediamanagement": {"recycleBin": "/bin"}, "movie/lookup/tmdb": {"tmdbId": int(query.get("tmdbId", 0)), "title": "Great Voyage II", "year": 2013}, "movie/editor": [],
                "rootfolder": [{"id": n, "path": path} for n, path in enumerate(self.roots)], "episode": self.pieces["episode"], "track": [t for t in self.pieces["track"] if "albumId" not in t or str(t["albumId"]) == query.get("albumId")], "episodefile": list(self.files["episodefile"].values())}.get(name)

    def delete(self, number, query):
        """Deletes a download and, when it is told to, the torrent with its files, whoever else needs them."""
        for rows in (self.queue, self.shows, self.albums):
            for r in [r for r in rows if r["id"] == number]:
                rows.remove(r)
                if self.client and query.get("removeFromClient") == "true":
                    self.client.torrents = {n: t for n, t in self.client.torrents.items() if t["hashString"].upper() != r["downloadId"]}
        return {}

    def command(self, body):
        number = next(self.numbers)
        self.commands[number] = {"id": number, "status": "completed", "result": "successful"}
        if body["name"] == "ManualImport" and self.takes:
            if self.hold:
                self.later[number] = body
                self.commands[number] = {"id": number, "status": "started"}
            else:
                self.take(number, body)
        return self.commands[number]

    def take(self, number, body):
        self.commands[number] = {"id": number, "status": "completed", "result": "successful"}
        for f in body["files"]:
            if "movieId" not in f:
                self.put(number, f)
                continue
            made = film(f["movieId"], "x", 1, took=self.brings["took"], spoken=self.brings["spoken"])["movieFile"]
            self.films[f["movieId"]].update(hasFile=True, movieFile={**made, "id": 9000 + number, "quality": f["quality"]})
            self.queue = [r for r in self.queue if self.stays or r["downloadId"] != f["downloadId"]]

    def put(self, number, f):
        """An episode or a song gets its file, and every other piece of the file that was there loses it."""
        name, word = ("episode", "episodeIds") if "episodeIds" in f else ("track", "trackIds")
        new, old = number * 1000 + f[word][0], {p[name + "FileId"] for p in self.pieces[name] if p["id"] in f[word]} - {0}
        for p in self.pieces[name]:
            p[name + "FileId"] = new if p["id"] in f[word] else 0 if p[name + "FileId"] in old else p[name + "FileId"]
        self.files[name + "file"][new] = file_of(new, took=self.brings["took"], spoken=self.brings["spoken"])


def start(house, port=0):
    """The server and its address. Close it with shutdown() and server_close()."""
    class Door(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            path, _, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if path.startswith(("/api/v3/mediacover/3/", "/api/v1/mediacover/album/8/cover-250.jpg")):
                return self.send(200, b"\xff\xd8picture", "image/jpeg")
            answer = house.answer(self.command, path, {k: v if k.endswith("Ids") else v[-1] for k, v in urllib.parse.parse_qs(query).items()}, json.loads(body) if body else None) if self.headers.get("X-Api-Key") == KEY else None
            if answer is ...:
                return self.send(500, b'{"message": "database is locked"}', "application/json")
            self.send(200 if answer is not None else 401 if self.headers.get("X-Api-Key") != KEY else 404, json.dumps(copy.copy(answer)).encode(), "application/json")

        do_POST = do_PUT = do_DELETE = do_GET

        def send(self, status, body, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Door)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
