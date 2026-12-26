# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Where the library is read from: Radarr and Sonarr, or a copy of their answers saved earlier.

Only GET requests are sent. The API keys come from the environment, or from a file it names; they are never
printed, and never written into what is saved."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

FILMS, SERIES = "films.json", "series.json"


def load(folder):
    out = []
    for name in (FILMS, SERIES):
        path = os.path.join(folder, name)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                out.append(json.load(f))
        else:
            out.append([])
    return tuple(out)


def save(folder, films, series):
    os.makedirs(folder, exist_ok=True)
    for name, data in ((FILMS, films), (SERIES, series)):
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False)


def fetch(env=os.environ, workers=2):
    """Both servers are optional; a server that is named and does not answer is an error, not an empty library."""
    films, series = [], []
    if env.get("RADARR_URL"):
        films = [_film(m) for m in _get(env, "RADARR", "movie") if m.get("hasFile")]
    if env.get("SONARR_URL"):
        shows = [s for s in _get(env, "SONARR", "series") if (s.get("statistics") or {}).get("episodeFileCount")]
        with ThreadPoolExecutor(workers) as pool:
            series = list(pool.map(lambda s: _show(env, s), shows))
    return films, series


def _key(env, name):
    path = env.get(name + "_KEY_FILE")
    if path:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            value = f.read()
    else:
        value = env.get(name + "_KEY") or ""
    value = value.strip()
    if not value:
        raise SystemExit(f"{name}_URL is set, but no key: set {name}_KEY or {name}_KEY_FILE")
    if not re.fullmatch(r"[!-~]+", value):   # it would be printed by the error a header with it raises
        raise SystemExit(f"the {name} key is not one line of plain characters")
    return value


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib would send the key on to the new address, whatever server that is."""
    def redirect_request(self, *args):
        return None


def _get(env, name, path):
    request = urllib.request.Request(env[name + "_URL"].rstrip("/") + "/api/v3/" + path,
                                     headers={"X-Api-Key": _key(env, name), "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=300) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        why = {401: "the key is refused", 404: "no such address; is a URL base missing?"}.get(error.code, "")
        if error.code in (301, 302, 303, 307, 308):
            why = "it redirects; set the address it redirects to"
        raise SystemExit(f"{name}_URL answered {error.code}" + (f": {why}" if why else "")) from None
    except (OSError, ValueError) as error:
        raise SystemExit(f"{name}_URL gave no usable answer: {getattr(error, 'reason', None) or type(error).__name__}") from None


def _name(value):
    return (value or {}).get("name")


def _file(x):
    info = x.get("mediaInfo") or {}
    return {"id": x.get("id"), "path": x.get("path"), "size": x.get("size"), "added": x.get("dateAdded"),
            "length": info.get("runTime"), "audio": info.get("audioLanguages"),
            "tracks": info.get("audioStreamCount"), "resolution": info.get("resolution"),
            "quality": _name((x.get("quality") or {}).get("quality"))}


def _film(m):
    return {**_file(m.get("movieFile") or {}), "id": m["id"], "title": m["title"], "year": m.get("year"), "tmdb": m.get("tmdbId"),
            "original_language": _name(m.get("originalLanguage")), "runtime": m.get("runtime"), "cinema": m.get("inCinemas"),
            "release": min((d for d in (m.get("digitalRelease"), m.get("physicalRelease")) if d), default=None)}


def _show(env, s):
    episodes = _get(env, "SONARR", f"episode?seriesId={s['id']}")
    files = _get(env, "SONARR", f"episodefile?seriesId={s['id']}")
    return {"id": s["id"], "title": s["title"], "year": s.get("year"), "tvdb": s.get("tvdbId"),
            "original_language": _name(s.get("originalLanguage")), "files": [_file(f) for f in files],
            "episodes": [{"id": e["id"], "season": e["seasonNumber"], "episode": e["episodeNumber"], "title": e.get("title"),
                          "aired": e.get("airDateUtc"), "runtime": e.get("runtime"), "file_id": e.get("episodeFileId")}
                         for e in episodes]}
