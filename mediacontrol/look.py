# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Reads the whole library once and writes what the pages need of it into one small file:

    python -m mediacontrol.look OUT.json      with RADARR_URL, RADARR_KEY_FILE and the same for SONARR, LIDARR and PLEX

It is a program of its own because the answers of a large library take some hundred megabytes while they are read, and
the desk that runs day and night should not keep them. It asks only; nothing is changed anywhere.

What Plex has more than one version of goes into a file of its own beside that one, `copies.json`, once the library is
written. When Plex gives no usable answer, the one that is there stays as it is."""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from library_check.rules import seconds
from library_check.sources import get, read, settled

from . import copies, sections, store
from .origins import when
from .threats import judged
from .wire import Stay

SHORTEST = 45   # minutes; what is shorter is an extra of a series of films and no part of it
ODD = (OSError, ValueError, LookupError, TypeError, AttributeError, ArithmeticError, http.client.HTTPException)   # what an answer can end in that is none, or has a shape that nobody expects
CLOSER = 600    # so many titles with more than one version are looked at closely in one reading; the others have their turn in the next ones
SPENT, WAITS = 300, 30   # and no longer than so many seconds for all of them, and for each
STILL = 86400   # what was seen of files that the desk can see itself is not asked for again so soon


def rating(x) -> tuple:
    """The one of IMDb, and otherwise of TMDb: (value, votes)."""
    table = x.get("ratings") or {}
    one = table.get("imdb") or table.get("tmdb") or (table if "votes" in table else {})
    return round(one.get("value") or 0, 1), one.get("votes") or 0


FORMAT = 1   # another number whenever something else is kept: what an older version wrote is then read anew


def film(m) -> dict:
    out = {"id": m["id"], "tmdb": m.get("tmdbId"), "wanted": bool(m.get("monitored")), "title": m["title"], "year": m.get("year") or 0, "language": (m.get("originalLanguage") or {}).get("name") or ""}
    f = m.get("movieFile") if m.get("hasFile") else None
    if not f:
        return out
    value, votes = rating(m)
    info, quality = f.get("mediaInfo") or {}, (f.get("quality") or {}).get("quality") or {}
    return {**out, "min": m.get("runtime") or 0, "genres": (m.get("genres") or [])[:4], "rating": value, "votes": votes, "cert": m.get("certification") or "",
            "file": {"id": f["id"], "size": f.get("size") or 0, "added": f.get("dateAdded") or "", "resolution": quality.get("resolution") or 0, "quality": quality.get("name") or "",
                     "audio": info.get("audioLanguages") or "", "min": round((seconds(info.get("runTime")) or 0) / 60), "hdr": info.get("videoDynamicRangeType") or ""}}


def saga(c) -> dict:
    parts = [{"tmdb": m["tmdbId"], "title": m["title"], "year": m.get("year") or 0, "min": m.get("runtime") or 0, "out": m.get("status") == "released", "votes": rating(m)[1]}
             for m in c.get("movies") or [] if not m.get("isExcluded") and (m.get("runtime") or SHORTEST) >= SHORTEST]
    return {"id": c["id"], "title": c["title"], "profile": c.get("qualityProfileId"), "root": c.get("rootFolderPath"), "parts": sorted(parts, key=lambda p: p["year"] or 9999)}


def show(s, files) -> dict:
    value, votes = rating(s)
    large = [f for f in files if (((f.get("quality") or {}).get("quality") or {}).get("resolution") or 0) >= 2160]
    return {"id": s["id"], "slug": s.get("titleSlug"), "title": s["title"], "year": s.get("year") or 0, "rating": value, "votes": votes, "language": (s.get("originalLanguage") or {}).get("name") or "", "size": sum(f.get("size") or 0 for f in files), "files": len(files), "ids": [f["id"] for f in files],
            "large": len(large), "large_size": sum(f.get("size") or 0 for f in large), "days": _days((f.get("dateAdded"), f.get("size")) for f in files)}


def _days(files) -> dict:
    """How much came on which day, for the days of the last months."""
    out, since = {}, time.strftime("%Y-%m-%d", time.gmtime(time.time() - 120 * 86400))
    for added, size in files:
        if added and added[:10] >= since:
            out[added[:10]] = out.get(added[:10], 0) + (size or 0)
    return out


def names(server, title, files) -> tuple:
    """(how many files of a film or a series have a name, what these names give away of some of them). Only the second is
    kept, since the names of a whole library are a large file."""
    about = {(str(f.get("relativePath") or re.split(r"[/\\]", str(f["path"]))[-1]), f.get("size") or None): f for f in files if f.get("relativePath") or f.get("path")}
    return len(about), [{"server": server, "title": title, **s, "group": about[s["file"], s["size"]].get("releaseGroup") or "", "id": about[s["file"], s["size"]].get("id"), "added": when(about[s["file"], s["size"]].get("dateAdded"))} for s in judged(about)]


def asker(env):
    """What Plex answers to the address of one of its pages."""
    def ask(path, patience=300):
        request = urllib.request.Request(env["PLEX_URL"].rstrip("/") + path, headers={"X-Plex-Token": env["PLEX_KEY"], "Accept": "application/json"})
        with urllib.request.build_opener(Stay).open(request, timeout=patience) as answer:
            return read(answer.read())["MediaContainer"]
    return ask


def plex(env, ask, twice) -> dict:
    """What has been watched, by the number of TMDb, and where each film is in Plex. Only the libraries that were named
    in the settings are read. What has more than one version is put into `twice`: for the films it stands in the same answer,
    and the episodes are one more question for each library of series."""
    films, kinds = {}, {}
    with contextlib.suppress(OSError, ValueError, KeyError, AttributeError):   # one of other videos may have been picked as one of films before its kind was known, and it can hold ten thousand of them
        kinds = {str(d.get("key")): sections.kind_of(d) for d in ask("/library/sections").get("Directory", ())}
    for section in (s for s in env.get("PLEX_FILMS", "").split(",") if s and kinds.get(s) != "video"):
        for one in ask(f"/library/sections/{int(section)}/all?type=1&includeGuids=1").get("Metadata", ()):
            number = next((g["id"][7:] for g in one.get("Guid", ()) if g.get("id", "").startswith("tmdb://")), "")
            if number:
                films[number] = [one["ratingKey"], int(bool(one.get("viewCount") or one.get("viewOffset")))]
            twice.add(section, one)
    machine = ask("/identity").get("machineIdentifier", "")
    for section in (s for s in env.get("PLEX_MORE", "").split(",") if s and kinds.get(s) == "show"):
        try:
            for one in ask(f"/library/sections/{int(section)}/all?type=4").get("Metadata", ()):
                twice.add(section, one)
        except ODD:   # the films are there without them
            twice.lacks.add("series")
    if env.get("PLEX_MORE") and not kinds:
        twice.lacks.add("series")
    return {"machine": machine, "films": films}


class Twice:
    """What Plex has more than one version of, while the library is read."""

    def __init__(self):
        self.groups, self.lacks, self.index, self.held = [], set(), copies.Index(), {}   # `held`: {path: the episodes in this file, as (season, number)}
        self.env, self.ask, self.machine = {}, None, None   # the last one is known once Plex has told all its films

    def add(self, library, entry):
        with contextlib.suppress(*ODD):   # one of another shape is nothing that could be compared
            self._add(library, entry)

    def _add(self, library, entry):
        if entry.get("type") == "episode" and type(entry.get("parentIndex")) is type(entry.get("index")) is int:
            for path in {p["file"] for m in entry.get("Media") or () for p in m.get("Part") or () if p.get("file")}:
                self.held.setdefault(path, set()).add((entry["parentIndex"], entry["index"]))
        if len(entry.get("Media") or ()) > 1 and len(rows := copies.versions(entry)) > 1:
            self.groups.append(copies.group(entry, library, rows))

    def closer(self, before, say):
        """What only the page of each title tells. It is asked for one after the other, those first of which nothing is known
        yet; what was told of the others before is still true as long as their files are the same."""
        old, folders, now, began, asked = {g.get("listed", g["key"]): g for g in (before or {}).get("groups", ())}, json.loads(self.env.get("PLEX_FOLDERS") or "[]"), round(time.time()), time.monotonic(), 0
        for g in self.groups:
            kept = old.get(g["key"], {})
            there = {v["path"]: v for v in kept.get("versions", ())}
            g["seen"] = kept.get("seen", 0)
            for v in g["versions"]:
                v["holds"] = sorted(set().union(*(self.held.get(path, ()) for path, _ in v["files"])))
                v.update({k: there[v["path"]][k] for k in ("told", "hdr", "rate", "sound", "talk", "described", "subs", "forced", "uneven") if v["path"] in there})
                copies.look_at(v, folders)
        order = [g for g in sorted(self.groups, key=lambda g: g["seen"]) if g["plex"].isdigit() and not (0 <= now - g["seen"] < STILL and all(v["spot"] and v["told"] for v in g["versions"]))][:CLOSER]
        for g in order:
            if time.monotonic() - began > SPENT:
                break
            if asked % 10 == 0:
                say(f"at plex {asked} {len(order)}")
            asked += 1
            with contextlib.suppress(*ODD):   # one that is not told now is asked for again the next time
                entry = self.ask(f"/library/metadata/{g['plex']}?checkFiles=1", WAITS)["Metadata"][0]
                for v in g["versions"]:
                    copies.detailed(v, entry)
                    copies.look_at(v, folders)
                g["seen"] = now

    def table(self, before, say) -> dict:
        """What is written of it. A version whose file is gone is none."""
        env = self.env
        self.closer(before, say)
        for g in self.groups:
            g["versions"] = [v for v in g["versions"] if v["there"] is not False]
        groups = [g for g in self.groups if len(g["versions"]) > 1]
        for g in groups:   # Plex may list one that is gone for a long time, and without it this is another group: what was decided about them counts no more
            g["listed"], g["key"] = g["key"], copies.key_of(g["section"], g["season"], g["episode"], g["versions"])
        copies.assign(groups, self.index, {s for s in ("radarr", "sonarr") if env.get(f"{s.upper()}_URL")})
        for v in (v for g in groups for v in g["versions"]):
            del v["media"]
        return {"format": copies.FORMAT, "url": env["PLEX_URL"], "machine": self.machine, "taken": time.time(), "lacks": sorted(self.lacks), "groups": groups}


def music(artists) -> dict:
    """How much there is, without a name. The songs that are wished for are those of the followed albums that have no file."""
    every = [a.get("statistics") or {} for a in artists]
    return {"artists": len(every), "followed": sum(bool(a.get("monitored")) for a in artists), "albums": sum(s.get("albumCount") or 0 for s in every), "songs": sum(s.get("trackFileCount") or 0 for s in every),
            "wished": sum(max(0, (s.get("trackCount") or 0) - (s.get("trackFileCount") or 0)) for s in every), "size": sum(s.get("sizeOnDisk") or 0 for s in every)}


def look(env, say=print, twice=None) -> dict:
    """The library. What is met on the way of what Plex has twice is put into `twice`, which is asked for it afterwards."""
    env, twice = settled(env), twice or Twice()
    if env.get("PLEX_URL"):
        with contextlib.suppress(OSError), open(env["PLEX_KEY_FILE"], encoding="utf-8") as f:
            env["PLEX_KEY"] = f.read().strip()   # now, for the same reason
    if env.get("LIDARR_URL") and env.get("LIDARR_KEY_FILE"):
        with contextlib.suppress(OSError), open(env.pop("LIDARR_KEY_FILE"), encoding="utf-8") as f:
            env["LIDARR_KEY"] = f.read().strip()
    out = {"format": FORMAT, "films": [], "sagas": [], "series": [], "disks": [], "plex": {}, "names": {"count": 0, "found": []}}

    def named(many, found):
        out["names"]["count"] += many
        out["names"]["found"] += found
    if env.get("RADARR_URL"):
        say("at films")
        every = get(env, "RADARR", "movie")
        out["films"] = [film(m) for m in every]
        for m in every:
            twice.index.film(m)
            named(*names("radarr", m["title"], [m["movieFile"]] if m.get("hasFile") and m.get("movieFile") else []))
        say(f"films: {len(out['films'])}")
        out["sagas"] = [saga(c) for c in get(env, "RADARR", "collection")]
        out["disks"] = _disks(get(env, "RADARR", "diskspace"))
        out["bin"] = bool((get(env, "RADARR", "config/mediamanagement") or {}).get("recycleBin"))
    if env.get("SONARR_URL"):
        every = get(env, "SONARR", "series")
        shows = [s for s in every if (s.get("statistics") or {}).get("episodeFileCount")]
        out["awaited"] = [{"id": s["id"], "title": s["title"], "year": s.get("year") or 0} for s in every if not (s.get("statistics") or {}).get("episodeFileCount")]

        def files_of(s):
            files = get(env, "SONARR", f"episodefile?seriesId={s['id']}")
            twice.index.show(s, files)
            return show(s, files), names("sonarr", s["title"], files)
        with ThreadPoolExecutor(3) as pool:
            for one, said in pool.map(files_of, shows):
                out["series"].append(one)
                named(*said)
                if len(out["series"]) % 10 == 1:
                    say(f"at series {len(out['series'])} {len(shows)}")
        out["disks"] = _disks([*out["disks"], *get(env, "SONARR", "diskspace")])
        say(f"series: {len(shows)}")
    if env.get("LIDARR_URL"):
        try:
            say("at music")
            out["music"] = music(get(env, "LIDARR", "artist", "/api/v1/"))
            say(f"artists: {out['music']['artists']}")
            out["disks"] = out["disks"] or _disks(get(env, "LIDARR", "diskspace", "/api/v1/"))
        except (SystemExit, KeyError, TypeError, ValueError, AttributeError) as error:   # the films and the series are there without it
            say(f"Lidarr gave no usable answer: {error if isinstance(error, SystemExit) else type(error).__name__}")
    if env.get("PLEX_URL"):
        try:
            say("at plex")
            twice.env, twice.ask = env, asker(env)
            out["plex"] = plex(env, twice.ask, twice)
            twice.machine = out["plex"]["machine"]
            say(f"films in Plex: {len(out['plex']['films'])}")
        except (OSError, ValueError, KeyError) as error:   # the library is there without it
            say(f"Plex gave no usable answer: {type(error).__name__}")
    out["taken"] = time.time()
    return out


def _disks(rows) -> list:
    """Each disk once. A share, a snapshot folder and a container's folder on one volume all say the same numbers."""
    seen = {}
    for r in rows:
        size, free = r.get("totalSpace", r.get("total")) or 0, r.get("freeSpace", r.get("free")) or 0
        if size > 50 * 2**30 and len(r["path"]) < len(seen.get(size, {"path": "x" * 999})["path"]):
            seen[size] = {"path": r["path"], "total": size, "free": free}
    return sorted(seen.values(), key=lambda d: -d["total"])


def run(path, env, say) -> bool:
    """Reads the library and writes it to `path`. What Plex has more than once comes after it and beside it: whatever goes wrong
    with that, or however long it takes, the library is there already."""
    twice, beside, before = Twice(), os.path.join(os.path.dirname(os.path.abspath(path)), "copies.json"), None
    found = look(env, say, twice)
    if not found["films"] and not found["series"] and not found.get("music"):
        say("nothing was read")
        return False
    store.write(path, json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    if twice.machine is not None:
        with contextlib.suppress(store.Damaged, *ODD):   # one that nobody can use is made anew
            before = copies.sound(store.read_json(beside, {}))
        try:
            table = twice.table(before, say)
            store.write(beside, json.dumps(table, ensure_ascii=False, separators=(",", ":")))
            say(f"more than once in Plex: {len(table['groups'])}")
        except ODD as error:
            say(f"what Plex has more than once could not be compared: {type(error).__name__}")
    return True


def main(argv) -> int:
    return 0 if run(argv[0], os.environ, lambda line: print(line, flush=True)) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
