# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Radarr and Sonarr as the desk speaks to them: what is asked while somebody looks at a page, and the few things it
changes there because somebody pressed a button. A server's key goes to its own address and nowhere else."""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

NAMES = {"radarr": "Radarr", "sonarr": "Sonarr"}
LARGEST = 80_000_000
# Why a finished download is not in the library, by what the server says about it; the first that fits is taken.
CAUSES = [("unread", "Unable to determine if file is a sample"), ("title", "title mismatch|matched to movie by ID|matched to series by ID|Unknown Movie|Unknown Series"), ("worse", "Not an upgrade|Not a Custom Format upgrade|Not a quality revision upgrade"),
          ("done", "already imported|been imported"), ("sample", "^Sample$"), ("packed", "archive|multi-part|all episodes in seasons|Found multiple"),
          ("unread", "Unable to parse|Invalid season|Unable to determine|No files found|Episode .* was not found|not found in the grabbed release")]
CAUSES = [(name, re.compile(pattern, re.I | re.M)) for name, pattern in CAUSES]
EXTRA = re.compile(r"\b(sample|trailer|featurette)\b", re.I)
VIDEO = re.compile(r"\.(mkv|mp4|avi|m2ts|ts|m4v|mov|wmv|mpg|mpeg|webm|iso)$", re.I)


class Silent(Exception):
    """A server that did not do what it was asked. `code` is a word the page has a sentence for."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, detail


class Stay(urllib.request.HTTPRedirectHandler):
    """urllib would send the key on to the new address, whatever server that is."""

    def redirect_request(self, *args):
        return None


class Server:
    def __init__(self, name, url, key):
        self.name, self.url, self.key = name, url.rstrip("/"), key

    def _open(self, path, body=None, method=None, timeout=60, kind="application/json"):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.url + "/api/v3/" + path, data, {"X-Api-Key": self.key, "Accept": kind, **({"Content-Type": "application/json"} if data else {})}, method=method)
        try:
            return urllib.request.build_opener(Stay).open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            said = ""
            if error.code in (400, 404, 409, 500):
                try:
                    said = _said(json.loads(error.read(20_000)))
                except (OSError, ValueError, http.client.HTTPException):
                    pass
            if error.code in (401, 403):
                raise Silent("key_refused", NAMES[self.name]) from None
            raise Silent("server_said", said or str(error.code)) from None
        except TimeoutError:
            raise Silent("server_slow", NAMES[self.name]) from None
        except (OSError, http.client.HTTPException):
            raise Silent("server_silent", NAMES[self.name]) from None

    def ask(self, call, body=None, method=None, timeout=60, **query):
        """What the server answers, read as JSON."""
        call += "?" + urllib.parse.urlencode(query) if query else ""
        try:
            with self._open(call, body, method, timeout) as answer:
                data = answer.read(LARGEST)
            return json.loads(data) if data else {}
        except TimeoutError:
            raise Silent("server_slow", NAMES[self.name]) from None
        except (OSError, ValueError, http.client.HTTPException):
            raise Silent("server_silent", NAMES[self.name]) from None

    def picture(self, number, name) -> bytes:
        try:
            with self._open(f"mediacover/{int(number)}/{name}", timeout=30, kind="image/*") as answer:
                if not answer.headers.get("Content-Type", "").startswith("image/"):
                    raise Silent("server_said")
                return answer.read(20_000_000)
        except (OSError, http.client.HTTPException):
            raise Silent("server_silent", NAMES[self.name]) from None

    def command(self, name, **more) -> int:
        return self.ask("command", {"name": name, **more})["id"]

    # ---- the queue

    def queue(self, timeout=45) -> list:
        """Every download it knows, one for each: a season is one download with many episodes."""
        word = "Movie" if self.name == "radarr" else "Series"
        rows, page = [], 1
        while page <= 20:
            part = self.ask("queue", timeout=timeout, page=page, pageSize=1000, **{f"includeUnknown{word}Items": "true"})
            rows += part.get("records", [])
            if len(rows) >= part.get("totalRecords", 0) or not part.get("records"):
                break
            page += 1
        out = {}
        for r in rows:
            one = out.get(r.get("downloadId") or r["id"])
            if not one:
                one = out[r.get("downloadId") or r["id"]] = self._download(r)
            if r.get("episodeId"):
                one["episodes"].append(r["episodeId"])
            if self.name == "sonarr" and len(one["episodes"]) > 1 and r.get("size") != one["size"]:
                one["size"], one["left"] = one["size"] + (r.get("size") or 0), one["left"] + (r.get("sizeleft") or 0)
        return list(out.values())

    def _download(self, r) -> dict:
        said = [str(line) for part in r.get("statusMessages") or [] for line in part.get("messages") or [] if line]
        stuck = r.get("trackedDownloadState") in ("importBlocked", "importPending", "importFailed", "failedPending")
        quality = (r.get("quality") or {}).get("quality") or {}
        disc = quality.get("name") == "BR-DISK"   # a whole disc: many files, and none of them is the film for sure
        return {"server": self.name, "n": r["id"], "of": r.get("movieId") or r.get("seriesId"), "season": r.get("seasonNumber"), "episodes": [], "release": r.get("title") or "",
                "size": r.get("size") or 0, "left": r.get("sizeleft") or 0, "rest": seconds(r.get("timeleft")) if r.get("status") == "downloading" else None,
                "state": "stuck" if stuck else "active" if r.get("status") in ("downloading", "completed") else "waits", "cause": ("disc" if disc else cause(said)) if stuck else "", "said": said[:3],
                "resolution": 2160 if disc and re.search(r"2160p|\b4k\b|\buhd\b", r.get("title") or "", re.I) else quality.get("resolution") or 0, "quality": quality.get("name") or "", "languages": [x["name"] for x in r.get("languages") or [] if x.get("name")],
                "path": r.get("outputPath") or "", "download": r.get("downloadId") or "", "how": {"quality": r.get("quality"), "languages": r.get("languages")}}

    # ---- a file that arrived and was not taken

    def files_of(self, path, title="") -> list:
        """The films in a download as (size, path), the largest first, without samples and extras."""
        if VIDEO.search(path):
            return [(0, path)]
        listed = self.ask("filesystem", path=path, includeFiles="true", allowFoldersWithoutTrailingSlashes="true")
        found, folders = list(listed.get("files", ())), [d["path"] for d in listed.get("directories", ())][:20]
        for folder in folders:
            found += self.ask("filesystem", path=folder, includeFiles="true", allowFoldersWithoutTrailingSlashes="true").get("files", ())
        films = [f for f in found if VIDEO.search(f.get("name", "")) and not extra(f["name"], title)]
        return sorted(((f.get("size") or 0, f["path"]) for f in films), key=lambda f: -f[0])

    def bring(self, item, film, fits, title="") -> int:
        """Takes the file of a finished download for this film, whatever the server thought of it. It is copied, or
        linked where Radarr does so: the download itself stays as it is and goes on being shared."""
        if item["cause"] == "disc":
            raise Silent("disc")
        found = self.files_of(item["path"], title) if item["path"] else []
        if not found:
            raise Silent("no_file")
        how = item["how"]
        return self.command("ManualImport", importMode="copy", files=[{"path": the_one(found, fits), "movieId": film, "quality": how["quality"], "languages": how["languages"] or [],
                                                                       "releaseGroup": group_of(item["release"]), "downloadId": item["download"]}])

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
    films = sum(one is not None for one in said.values())   # those whose name has a title and a year of its own
    if len(large) == 1 and (large[0] in named or not named and (said[large[0]] is None or films == 1)):   # the rest are extras
        return large[0]
    if len(named) == 1 and (named[0] in large or all(said[path] is False for path in large)):
        return named[0]
    raise Silent("several")


def _said(answer) -> str:
    """The sentence in an answer that is an error; it can quote an address with a key in it, so only its start is kept."""
    one = answer[0] if isinstance(answer, list) and answer else answer
    said = str((one or {}).get("errorMessage") or (one or {}).get("message") or "") if isinstance(one, dict) else ""
    return re.sub(r"https?://\S+", "…", said)[:200]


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
