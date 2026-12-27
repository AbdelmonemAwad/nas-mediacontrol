# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Radarr, Sonarr and Lidarr as the desk speaks to them: what is asked while somebody looks at a page, and the few things it
changes there because somebody pressed a button. A server's key goes to its own address and nowhere else."""
from __future__ import annotations

import http.client
import re

from .crates import UNDONE, UNPACKED
from .wire import Silent, Wire, clean, whole

NAMES = {"radarr": "Radarr", "sonarr": "Sonarr", "lidarr": "Lidarr"}
# Why a finished download is not in the library, by what the server says about it; the first that fits is taken.
CAUSES = [("unread", "Unable to determine if file is a sample"),
          ("title", "title mismatch|name mismatch|matched to movie by ID|matched to series by ID|Unknown Movie|Unknown Series|Unknown Artist|match is not close enough|Worst track match|No tracks matched|unmatched tracks"),
          ("worse", "Not an upgrade|Not a Custom Format upgrade|Not a quality revision upgrade|fewer tracks than|contains more (?:tracks|episodes)"),
          ("done", "already imported|been imported"), ("sample", "^Sample$"), ("packed", "archive|multi-part|all episodes in seasons|Found multiple"),
          ("unread", "Unable to parse|Invalid season|Unable to determine|No files found|Episode .* was not found|not found in the grabbed release|missing tracks")]
CAUSES = [(name, re.compile(pattern, re.I | re.M)) for name, pattern in CAUSES]
EXTRA = re.compile(r"\b(sample|trailer|featurette)\b", re.I)
VIDEO = re.compile(r"\.(mkv|mp4|avi|m2ts|mts|ts|m4v|mov|wmv|asf|mpg|mpeg|m2v|vob|webm|iso|divx|rmvb|rm|flv|ogm|ogv|3gp)$", re.I)
PART = re.compile(r"(?<![^\W_])(?:cd|dis[ck]|dvd|part|pt|parte|partie|teil)[ ._-]*(\d{1,2}|i{1,3}|iv|v)(?![^\W_])", re.I)   # "CD1", "Part 2"
SLICE = re.compile(r"(^|[/\\])(VTS_\d\d_\d+|VIDEO_TS)\.VOB$", re.I)   # a piece of a DVD, and never a whole film


class Server(Wire):
    def __init__(self, name, url, key):
        super().__init__(NAMES[name], url, {"X-Api-Key": key}, "/api/v1/" if name == "lidarr" else "/api/v3/")
        self.name, self.key = name, key

    def picture(self, number, name) -> bytes:
        """The poster of a film or a series, and for music the cover of an album, which has the sizes of a poster."""
        way = f"album/{int(number)}/cover-{250 if '250' in name else 500}.jpg" if self.name == "lidarr" else f"{int(number)}/{name}"
        try:
            with self.open(f"mediacover/{way}", timeout=30, kind="image/*") as answer:
                if not answer.headers.get("Content-Type", "").startswith("image/"):
                    raise Silent("server_said")
                return whole(answer, 30, 20_000_000)
        except (OSError, http.client.HTTPException):
            raise Silent("server_silent", self.label) from None

    def command(self, name, **more) -> int:
        return self.ask("command", {"name": name, **more})["id"]

    def several(self, call, word, numbers) -> list:
        """The rows with these numbers, a hundred at a time, since an address has its limit."""
        numbers, out = sorted(numbers), []
        for at in range(0, len(numbers), 100):
            out += self.ask(f"{call}?" + "&".join(f"{word}={int(n)}" for n in numbers[at:at + 100]))
        return out

    # ---- the queue

    def queue(self, timeout=45) -> list:
        """Every download it knows, one for each: a season is one download with many episodes."""
        more = {"radarr": {"includeUnknownMovieItems": "true"}, "sonarr": {"includeUnknownSeriesItems": "true"}, "lidarr": {"includeUnknownArtistItems": "true", "includeArtist": "true", "includeAlbum": "true"}}[self.name]
        rows, page = [], 1
        while page <= 20:
            part = self.ask("queue", timeout=timeout, page=page, pageSize=1000, **more)
            rows += part.get("records", [])
            if len(rows) >= part.get("totalRecords", 0) or not part.get("records"):
                break
            page += 1
        out = {}
        for r in rows:
            one = out.get(r.get("downloadId") or r["id"])
            if not one:
                one = out[r.get("downloadId") or r["id"]] = self._download(r)
            if r.get("episodeId") or r.get("albumId"):
                one["parts"].append(r.get("episodeId") or r["albumId"])
            if self.name == "sonarr" and len(one["parts"]) > 1 and r.get("size") != one["size"]:
                one["size"], one["left"] = one["size"] + (r.get("size") or 0), one["left"] + (r.get("sizeleft") or 0)
        return list(out.values())

    def _download(self, r) -> dict:
        """`of` is the number of its film, its series or its album, and `parts` those of its episodes or albums. The desk
        reads no music library, so an album comes with its names."""
        said = [clean(line) for part in r.get("statusMessages") or [] for line in part.get("messages") or [] if line]
        stuck = r.get("trackedDownloadState") in ("importBlocked", "importPending", "importFailed", "failedPending")
        quality = (r.get("quality") or {}).get("quality") or {}
        disc = quality.get("name") == "BR-DISK"   # a whole disc: many files, and none of them is the film for sure
        return {"server": self.name, "n": r["id"], "of": r.get({"radarr": "movieId", "sonarr": "seriesId", "lidarr": "albumId"}[self.name]), "season": r.get("seasonNumber"), "parts": [], "release": r.get("title") or "",
                "album": (r.get("album") or {}).get("title") or "", "artist": (r.get("artist") or {}).get("artistName") or "", "indexer": clean(r.get("indexer")), "protocol": r.get("protocol") or "",
                "size": r.get("size") or 0, "left": r.get("sizeleft") or 0, "rest": seconds(r.get("timeleft")) if r.get("status") == "downloading" else None,
                "state": "stuck" if stuck else "active" if r.get("status") in ("downloading", "completed") else "waits", "cause": ("disc" if disc else cause(said)) if stuck else "", "said": said[:12],
                "resolution": 2160 if disc and re.search(r"2160p|\b4k\b|\buhd\b", r.get("title") or "", re.I) else quality.get("resolution") or 0, "quality": quality.get("name") or "", "languages": [x["name"] for x in r.get("languages") or [] if x.get("name")],
                "path": str(r.get("outputPath") or ""), "download": r.get("downloadId") or "", "how": {"quality": r.get("quality"), "languages": r.get("languages")}}

    # ---- a file that arrived and was not taken

    def files_of(self, path, title="") -> list:
        """The films in a download as (size, path), the largest first, without samples and extras."""
        if VIDEO.search(path) and not self.folder(path):
            return [(0, path)]
        films = [f for f in self.listed(path) if VIDEO.search(f.get("name", "")) and not SLICE.search(f["name"]) and not extra(f["name"], title)]
        return sorted(((f.get("size") or 0, f["path"]) for f in films), key=lambda f: -f[0])

    def folder(self, path) -> bool:
        """Whether what is named like a film is a folder, as with some torrents. Of a file the server lists what is beside it."""
        said = self.ask("filesystem", path=path, includeFiles="true", allowFoldersWithoutTrailingSlashes="true")
        return any(x["path"].startswith((path + "/", path + "\\")) for kind in ("files", "directories") for x in said.get(kind) or ())

    def listed(self, path, deep=1) -> list:
        """The files of a folder and of those in it. What the desk unpacked lies one folder deeper than the rest, and what is
        not whole yet is no film."""
        listed = self.ask("filesystem", path=path, includeFiles="true", allowFoldersWithoutTrailingSlashes="true")
        found, folders = list(listed.get("files", ())), [(d["path"], re.split(r"[/\\]", d["path"].rstrip("/\\"))[-1]) for d in listed.get("directories", ())]
        for folder, name in sorted((f for f in folders if not f[1].startswith(UNDONE)), key=lambda f: f[1] != UNPACKED)[:20]:
            if deep or name == UNPACKED:
                found += self.listed(folder, deep - (name != UNPACKED))
        return found

    def offers(self, item, series=None) -> list:
        """What the server reads out of a download: a row for each file, with what it takes it for and what it has against
        it. `series` is the one somebody named for a download that the server did not recognise."""
        more = {"radarr": {}, "sonarr": {"seriesId": int(series)} if series else {}, "lidarr": {"replaceExistingFiles": "false"}}[self.name]
        rows = self.ask("manualimport", timeout=120, filterExistingFiles="false", downloadId=item["download"], **more) if item["download"] else []
        return rows or (self.ask("manualimport", timeout=120, filterExistingFiles="false", folder=item["path"], **more) if item["path"] else [])

    def bring(self, item, film, fits, title="") -> tuple:
        """Takes the file of a finished download for this film, whatever the server thought of it: the number of the
        command, and the file. It is copied, or linked where Radarr does so: the download itself stays as it is and goes
        on being shared."""
        if item["cause"] == "disc":
            raise Silent("disc")
        found = self.files_of(item["path"], title) if item["path"] else []
        if not found:
            raise Silent("no_file")
        if all(path.lower().endswith(".iso") for _, path in found):   # a disc in one file, which nothing plays as a film
            raise Silent("disc")
        how, path = item["how"], the_one(found, fits)
        return self.command("ManualImport", importMode="copy", files=[{"path": path, "movieId": film, "quality": how["quality"], "languages": how["languages"] or [],
                                                                       "releaseGroup": group_of(item["release"]), "downloadId": item["download"]}]), path

    def done(self, number) -> str:
        """"" while a command runs, then "completed", "failed" or another word of the server."""
        about = self.ask(f"command/{int(number)}")
        return "" if about.get("status") in ("queued", "started") else about.get("status", "failed") if about.get("result") != "unsuccessful" else "failed"


def extra(name, title="") -> bool:
    """Whether a name is that of a trailer and the like, and not of a film that has such a word in its title."""
    return any(word.lower() not in title.lower() for word in EXTRA.findall(name))


def the_one(found, fits) -> str:
    """The file of a download that is the film. `fits` says of a name whether it is this film (True), another one (False)
    or says nothing (None). A pack has several whole films, and the largest may be any of them: what cannot be told
    apart by the names is left to whoever can look."""
    said = {path: fits(re.split(r"[/\\]", path)[-1]) for _, path in found}
    large, named = [path for size, path in found if size >= found[0][0] * .4], [path for path in said if said[path]]
    if halves(list(said), named):
        raise Silent("halves")
    films = sum(one is not None for one in said.values())   # those whose name has a title and a year of its own
    if len(large) == 1 and (large[0] in named or not named and (said[large[0]] is None or films == 1)):   # the rest are extras
        return large[0]
    if len(named) == 1 and (named[0] in large or all(said[path] is False for path in large)):
        return named[0]
    raise Silent("several")


def halves(names, named=()) -> bool:
    """Whether the first of these is a piece of a film and another one goes on with it: a name that differs in nothing but
    the number of the part. `named` are those that have the title of the film: where it is a single one, the number is a
    part of that title, and the other is the next film."""
    if len(named) == 1:
        return False
    first, *rest = [(PART.sub("", re.sub(r"\.\w+$", "", name)).casefold(), [n.casefold() for n in PART.findall(name)]) for name in names] or [("", [])]
    return bool(first[1]) and any(other[0] == first[0] and other[1] and other[1] != first[1] for other in rest)


def cause(said) -> str:
    text = "\n".join(said)
    return next((name for name, pattern in CAUSES if pattern.search(text)), "other" if text else "soon")


def seconds(text):
    """"1.02:03:04" as Radarr writes a time, in seconds. None when nothing is known."""
    found = re.fullmatch(r"(?:(\d+)\.)?(\d\d):(\d\d):(\d\d)(?:\.\d+)?", text or "")
    if not found:
        return None
    days, hours, minutes, rest = (int(x or 0) for x in found.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + rest or None


def group_of(release) -> str:
    found = re.search(r"-([A-Za-z0-9]{2,20})(?:\[[^\]]*\])?(?:\.(?:mkv|mp4|avi))?$", release or "")
    return found.group(1) if found else ""
