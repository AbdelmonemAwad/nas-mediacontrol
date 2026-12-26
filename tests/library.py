# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""A made-up Radarr and Sonarr that hold a small library and do what they are asked, in memory. Nothing in it is anybody's."""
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


SERIES = [{"id": 3, "title": "A Show", "year": 2020, "titleSlug": "a-show", "originalLanguage": {"id": 1, "name": "English"}, "ratings": {"value": 8.0, "votes": 90_000}, "statistics": {"episodeFileCount": 1}},
          {"id": 4, "title": "Awaited", "year": 2026, "titleSlug": "awaited", "statistics": {"episodeFileCount": 0}}]
SAGAS = [{"id": 1, "title": "Great Voyage Collection", "qualityProfileId": 6, "rootFolderPath": "/films", "movies": [
    {"tmdbId": 1003, "title": "Great Voyage", "year": 2010, "runtime": 110, "status": "released", "ratings": {"tmdb": {"value": 7, "votes": 900}}}, {"tmdbId": 1004, "title": "Great Voyage II", "year": 2013, "runtime": 100, "status": "released"},
    {"tmdbId": 1090, "title": "Great Voyage III", "year": 2030, "runtime": 0, "status": "announced"}, {"tmdbId": 1091, "title": "Great Voyage: Making Of", "year": 2011, "runtime": 60, "status": "released"}]}]


class House:
    """What both servers know, and everything they were asked to do."""

    def __init__(self):
        self.films, self.queue, self.asked, self.commands, self.numbers = {f["id"]: f for f in films()}, queue(), [], {}, itertools.count(1)
        self.takes, self.brings = True, {"spoken": "eng", "took": "1:50:00"}   # whether an import works, and what is in the file
        self.pack = [("sample.mkv", 50), ("film.mkv", 40), ("film.nfo", 90)]   # what lies in the folder of a download
        self.trips = 0   # so many questions about a work are answered with an error
        self.hold, self.later, self.stays = None, {}, False   # an import waits for this event; and whether what was taken in stays in the queue

    def answer(self, method, path, query, body):
        name = path.removeprefix("/api/v3/")
        if method != "GET":
            self.asked.append((method, name, body))
        if found := re.fullmatch(r"movie/(\d+)", name):
            return self.films[int(found[1])]
        if found := re.fullmatch(r"command/(\d+)", name):
            self.trips -= 1
            if int(found[1]) in self.later and self.hold.is_set():
                self.take(int(found[1]), self.later.pop(int(found[1])))
            return self.commands[int(found[1])] if self.trips < 0 else ...
        if name == "command":
            return self.command(body)
        if name == "movie" and method == "POST":
            made = film(max(self.films) + 1, body["title"], body["year"], size=0) | {"tmdbId": body["tmdbId"]}
            self.films[made["id"]] = made
            return made
        if name == "queue":
            return {"totalRecords": len(self.queue), "records": self.queue} if query.get("includeUnknownMovieItems") else {"totalRecords": 0, "records": []}
        if name == "filesystem":
            return {"directories": [], "files": [{"name": name, "path": f"{query['path']}/{name}", "size": size} for name, size in self.pack]}
        if name == "movie/lookup":
            return [{"tmdbId": 5001, "title": "Nobody Knows This", "year": 2001, "runtime": 95}, {"tmdbId": 5002, "title": "Nobody Knows", "year": 1950}]
        if name == "release":
            rows = [("Remux-2160p", 2160, "French", 50, ()), ("Bluray-1080p", 1080, "English", 40, ()), ("WEBDL-1080p", 1080, "English", 2, ()), ("DVD", 480, "English", 9, ("Wrong movie",))]
            return {} if method == "POST" else [{"guid": f"http://indexer/{i}?key=HIDDEN", "indexerId": i, "indexer": "Example", "title": f"R{i}", "quality": {"quality": {"name": q, "resolution": r}}, "size": GB, "languages": [{"name": words}], "seeders": n,
                                                 "releaseWeight": i, "rejections": list(why)} for i, (q, r, words, n, why) in enumerate(rows)]
        return {"system/status": {"appName": "Radarr", "version": "6.0.0"}, "movie": list(self.films.values()), "series": SERIES, "collection": SAGAS, "diskspace": [{"path": "/films", "totalSpace": 1000 * GB, "freeSpace": 150 * GB}],
                "config/mediamanagement": {"recycleBin": "/bin"}, "movie/lookup/tmdb": {"tmdbId": int(query.get("tmdbId", 0)), "title": "Great Voyage II", "year": 2013}, "movie/editor": [],
                "episode": [{"id": 31, "episodeFileId": 77, "seasonNumber": 1, "episodeNumber": 1}], "episodefile": [{"id": 77, "size": 3 * GB, "dateAdded": "2026-01-02T00:00:00Z", "quality": {"quality": {"name": "WEBDL-2160p", "resolution": 2160}}}]}.get(name)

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
            made = film(f["movieId"], "x", 1, took=self.brings["took"], spoken=self.brings["spoken"])["movieFile"]
            self.films[f["movieId"]].update(hasFile=True, movieFile={**made, "id": 9000 + number, "quality": f["quality"]})
            self.queue = [r for r in self.queue if self.stays or r["downloadId"] != f["downloadId"]]


def start(house, port=0):
    """The server and its address. Close it with shutdown() and server_close()."""
    class Door(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            path, _, query = self.path.partition("?")
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if path.startswith("/api/v3/mediacover/3/"):
                return self.send(200, b"\xff\xd8picture", "image/jpeg")
            answer = house.answer(self.command, path, dict(urllib.parse.parse_qsl(query)), json.loads(body) if body else None) if self.headers.get("X-Api-Key") == KEY else None
            if answer is ...:
                return self.send(500, b'{"message": "database is locked"}', "application/json")
            self.send(200 if answer is not None else 401 if self.headers.get("X-Api-Key") != KEY else 404, json.dumps(copy.copy(answer)).encode(), "application/json")

        do_POST = do_PUT = do_GET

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
