# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""A stand-in Radarr and Sonarr at one address, with one film and one series. The tests use it; started alone,
`python -m tests.standin 8099`, it serves work on the pages without a real server."""
import http.server
import json
import sys
import threading

KEY = "stand-in"
MOVIE = {"id": 7, "title": "Two <Discs>", "year": 1999, "tmdbId": 11, "hasFile": True, "runtime": 180, "originalLanguage": {"id": 1, "name": "English"},
         "inCinemas": "1999-01-01T00:00:00Z",
         "movieFile": {"id": 70, "path": "/films/Two Discs/disc1.mkv", "size": 1, "dateAdded": "2020-01-01T00:00:00Z",
                       "quality": {"quality": {"name": "DVD"}}, "mediaInfo": {"runTime": "1:28:00", "audioLanguages": "rus", "audioStreamCount": 1, "resolution": "720x480"}}}
SHOW = {"id": 3, "title": "A Show", "year": 2020, "tvdbId": 22, "titleSlug": "a-show", "originalLanguage": {"id": 1, "name": "English"}, "statistics": {"episodeFileCount": 1}}
EPISODES = [{"id": i, "seasonNumber": 1, "episodeNumber": i, "title": t, "airDateUtc": "2020-01-01T00:00:00Z", "runtime": 45, "episodeFileId": 30 + i if i < 4 else 0}
            for i, t in enumerate(("The First Door", "The Second Door", "The Third Door", "The Fourth Door"), 1)]
FILES = [{"id": 30 + i, "path": f"/tv/A Show/A Show S01E0{i} {t}.mkv", "dateAdded": "2020-02-01T00:00:00Z", "mediaInfo": {"runTime": "44:00", "audioLanguages": "eng"}}
         for i, t in enumerate(("The First Door", "The Third Door", "The Third Door"), 1)]
ANSWERS = {"/api/v3/movie": [MOVIE, {"id": 8, "title": "No file", "hasFile": False}], "/api/v3/series": [SHOW, {"id": 4, "title": "Empty", "statistics": {}}],
           "/api/v3/episode?seriesId=3": EPISODES, "/api/v3/episodefile?seriesId=3": FILES, "/api/v3/system/status": {"appName": "Radarr", "version": "6.0.0"}}


class StandIn(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        self.seen.append((self.command, self.path))
        if self.path.startswith("/cut"):   # more is announced than is sent
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            self.wfile.write(b'[{"id": 1')
            return
        if self.path.startswith("/moved"):
            self.send_response(302)
            self.send_header("Location", "/api/v3/movie")
            self.end_headers()
            return
        good = self.headers.get("X-Api-Key") == KEY and self.path in ANSWERS
        self.send_response(200 if good else 401)
        self.end_headers()
        self.wfile.write(json.dumps(ANSWERS.get(self.path) if good else {}).encode())

    def log_message(self, *args):
        pass


def start(port=0):
    """The server and its address. Close it with shutdown() and server_close()."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), StandIn)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}/"


if __name__ == "__main__":
    running, address = start(int(sys.argv[1]) if len(sys.argv) > 1 else 8099)
    print(f"{address} with the key {KEY!r}; Ctrl+C ends it")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        running.shutdown()
