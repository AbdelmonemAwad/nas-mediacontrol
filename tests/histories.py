# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The history of a made-up Radarr or Sonarr, entry by entry as the real ones write them: with everything in it that nobody
needs, and with the key of an account in each place where one can stand."""
import time

from tests.transmission import KEY

START = 1_760_000_000


def stamp(at) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(at))


def hashed(number) -> str:
    return f"{number:040X}"


class History(list):
    """`server` decides how a title is called in it. Every entry comes a minute after the one before unless it says `at`."""

    def __init__(self, server="radarr", at=START):
        super().__init__()
        self.films, self.at, self.last = server == "radarr", at, 0

    def write(self, kind, title, of, piece, load, data, at=None):
        self.at, self.last = (self.at + 60 if at is None else at), self.last + 1
        whose = {"movieId": of} if self.films else {"seriesId": of, "episodeId": piece}
        self.append({"id": self.last, **whose, "sourceTitle": title, "date": stamp(self.at), "eventType": kind, "languages": [{"id": 1, "name": "English"}], "quality": {"quality": {"id": 7, "name": "Bluray-1080p"}}, "customFormats": [], "data": data, **({"downloadId": load} if load else {})})
        return self[-1]

    def grabbed(self, number, title, of=1, piece=31, by="Example (Prowlarr)", site="example.org", kind="2", page=None, **more):
        address = f"https://{site}/torrents/{number}?passkey={KEY}&uid=7" if page is None else page
        return self.write("grabbed", title, of, piece, hashed(number), {"indexer": by, "nzbInfoUrl": address, "releaseGroup": title.rpartition("-")[2], "age": "1", "publishedDate": stamp(self.at - 3600), "downloadClient": "Transmission", "size": "8589934592", "protocol": kind, "indexerId": "3",
                                                                        "downloadUrl": f"https://{site}/download.php/{number}/{KEY}/x.torrent", "guid": f"https://{site}/details/{number}?torrent_pass={KEY}", "torrentInfoHash": hashed(number) if kind == "2" else None}, **more)

    def came(self, number, file, title, of=1, piece=31, client="Transmission", size=0, **more):
        """Without a `size` it is an entry of the days in which none was written down."""
        return self.write("downloadFolderImported", title, of, piece, number and hashed(number), {"fileId": str(file), "droppedPath": f"/downloads/{KEY}/{title}.mkv", "importedPath": f"/library/{title}/{title}.mkv", "downloadClient": client, "downloadClientName": client, "releaseGroup": title.rpartition("-")[2], **({"size": str(size)} if size else {})}, **more)

    def left(self, title, of=1, piece=31, why="Upgrade", **more):
        return self.write("movieFileDeleted" if self.films else "episodeFileDeleted", f"/library/{title}/{title}.mkv", of, piece, None, {"reason": why, "releaseGroup": "GRP", "size": "8589934592"}, **more)

    def failed(self, number, title, of=1, piece=31, **more):
        return self.write("downloadFailed", title, of, piece, hashed(number), {"downloadClient": "Transmission", "message": f"Unauthorized at https://example.org/rss/{KEY}", "releaseGroup": "GRP"}, **more)

    def other(self, title, of=1, piece=31, **more):
        """One that says nothing about where anything came from."""
        return self.write("movieFileRenamed" if self.films else "episodeFileRenamed", title, of, piece, None, {"sourcePath": f"/library/{KEY}.mkv", "path": "/library/x.mkv"}, **more)
