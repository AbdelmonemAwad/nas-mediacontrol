# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""A download that came and did not enter the library: what is in it, and what can be done with it. Two things hold for all
of this. A private tracker punishes whoever stops sharing, so a download is deleted only when its torrent is known, is
nobody's to guard and shares its files with none that is. And a file of the library makes room only when somebody agreed to
that very file, by its number."""
from __future__ import annotations

import os
import posixpath
import re
import shutil
import stat
import threading
import time

from library_check.rules import seconds

from . import arr, crates, insights, look, media, sections, store
from .torrents import Ground, place

PATIENCE = 25        # seconds for all that is asked about one download, side by side
LISTENS = 80         # and for one of Lidarr, which listens to each song: an album of 31 took it 19 seconds
HOMES = 120          # and for so long it is known where each title lives, while downloads are being deleted
ROOTS = 3600         # the folders of a library seldom change, and a server looks through them whenever it is asked for them
MOST, SHOWN = 5000, 40   # files of a download that are looked at, and that are told
BLIND = {"files": None, "unpacked": [], "crates": [], "worth": False, "why": "not_packed", "rights": {"read": False, "write": False, "room": None}, "media": None, "spoken": [], "size": 0, "frees": None, "since": None}   # when nothing was heard of the disk
MANY = 200           # downloads that are deleted at once
ROOM = 2**30         # stays free when something is unpacked
WHOLE, HALF, GONE = .85, .6, 6   # a film shorter than this part of its length is not whole, nor an episode that is shorter than this one and lacks so many minutes
SOUND = re.compile(r"\.(flac|mp3|m4a|ogg|oga|opus|wav|aiff?|ape|wv|dsf|dff|aac|alac|wma|mka|ac3|eac3|dts|thd)$", re.I)
TEXT = re.compile(r"\.(srt|sub|idx|ass|ssa|sup|vtt|smi)$", re.I)
PACKED = re.compile(r"\.(rar|[r-z]\d\d|zip|7z|tar|t?gz|bz2|xz|0\d\d)$", re.I)
FOREIGN = re.compile(r"\.(7z|tar|t?gz|bz2|xz|0\d\d)$", re.I)   # archives the desk itself cannot read
DISC = re.compile(r"(^|/)((BDMV|VIDEO_TS)/|VTS_\d\d_\d+\.VOB$)", re.I)
LOSSLESS = re.compile(r"FLAC|ALAC|APE|WAV", re.I)
PROGRAM = re.compile(r"\.(exe|scr|com|bat|cmd|msi|lnk|vbs|jar|apk|pif|ps1)$", re.I)
NUMBERED = re.compile(r"\b(?:s\d{1,2}(?:\s?e\d+)*|\d{1,2}x\d{2,3}|season|series \d+|episode|complete|(?:19|20)\d\d|(?:480|576|720|1080|2160)[pi])\b.*")
RANK = {"4K": 4, "1080p": 3, "720p": 2}
TITLES = {"radarr": "movie", "sonarr": "series", "lidarr": "artist"}   # what lives in the folders of a library
SEARCH = {"radarr": ("MoviesSearch", "movieIds"), "sonarr": ("EpisodeSearch", "episodeIds"), "lidarr": ("AlbumSearch", "albumIds")}
# What a series and an album are made of: how a row calls the whole and its pieces, how these are asked for, where one has the number of its file, and how that is asked for.
PIECES = {"sonarr": ("series", "episodes", "episode", "episodeIds", "episodeFileId", "episodefile", "episodeFileIds"), "lidarr": ("album", "tracks", "track", "trackIds", "trackFileId", "trackfile", "trackFileIds")}


def _item(desk, server, n, now) -> dict:
    if not any((i["server"], i["n"]) == (server, n) for i in desk.shelf.rows):   # nobody has looked since the desk was started, or its server is still being asked
        desk.shelf.queue(now)
    return desk.shelf.item(server, n)


def _norm(path) -> str:
    return posixpath.normpath(str(path).replace("\\", "/")) if path else ""


def _inside(path, folder) -> bool:
    return bool(folder) and (path == folder or path.startswith(folder.rstrip("/") + "/"))


def _spot(desk, path) -> str:
    """A path in the one form in which two can be compared. Programs in containers have names of their own for a folder,
    and Windows takes both ways of writing it for the same."""
    return _norm(desk.here(str(path))).casefold() if path else ""


def _title(desk, item) -> str:
    return insights.face(desk.shelf.books(), item)[1]["title"] or item["release"]


def _begin(desk, what, item, now) -> dict:
    """One thing at a time is done with a download."""
    with desk.shelf.lock:
        if desk.shelf.busy(item["server"], item["n"]):
            raise desk.shelf.refused("busy")
        return desk.shelf.job(what, _title(desk, item), now, n=item["n"], server=item["server"])


# ---- deleting it

def _ties(desk, items) -> dict:
    """{(server, number): why a download has to stay, or ""} for some that are to go together. Transmission is asked at this
    moment, and what it does not know, or cannot be asked about, stays: nobody can say then whether it is guarded. Only
    what came by Usenet has nobody who waits for it. That goes with its whole folder, though, whoever shares from there."""
    keeper, said, ground, news = desk.shelf.keeper, {}, Ground(()), [i for i in items if i["protocol"] == "usenet" and i["path"]]
    try:
        said = keeper.may_go([i["download"] for i in items if i["download"]]) if keeper and items else {}
        ground = keeper.ground() if keeper and news else ground
    except (arr.Silent, desk.shelf.refused):
        ground = None

    def why(item):
        found = said.get(item["download"].upper(), "gone")
        if found == "gone" and item in news:
            if ground is None:
                return "source_unknown"
            near = ground.beside([place(desk.here(item["path"]))], None)
            return "shared_guarded" if any(t["guarded"] for t in near) else "shared" if near else ""
        return "" if found == "gone" and item["protocol"] == "usenet" else "source_unknown" if found == "gone" or not item["path"] and item["protocol"] != "usenet" else found
    return {(i["server"], i["n"]): why(i) for i in items}


def _roots(desk, name) -> list:
    """The folders a server keeps its library in."""
    key = name, desk.shelf.era   # an answer of the server that was entered before is not one of this
    kept = desk.shelf.roots.get(key)
    if not kept or desk.clock() - kept[0] > ROOTS:
        kept = desk.shelf.roots[key] = desk.clock(), [_spot(desk, r["path"]) for r in desk.shelf.server(name).ask("rootfolder", timeout=PATIENCE) if r.get("path")]
    return kept[1]


def _libraries(desk) -> tuple:
    """([(server, folder)] of every library the desk knows, what kept one of them from being asked). All of them count for
    each download: one server may fetch into a folder that is the library of another."""
    found, fault = [], None
    for name in filter(desk.has, TITLES):
        try:
            found += [(name, root) for root in _roots(desk, name)]
        except (desk.shelf.refused, arr.Silent) as error:
            fault = fault or error
    return found, fault


def _whole(desk, item, libraries) -> bool:
    """Whether a download is a folder of the library, or holds one."""
    return any(_inside(root, _spot(desk, item["path"])) for _, root in libraries)


def _at_home(desk, item, libraries) -> bool:
    """Whether the files of a download are those of the library. That it lies in a folder of the library does not say so yet:
    with many the downloads arrive in one. Nor does it say no that it lies in none: a title can live outside of them. What
    counts is whether a film, a series or an artist lives there, by what the servers say now."""
    mine = _spot(desk, item["path"])
    return bool(mine) and (_whole(desk, item, libraries) or any(_inside(mine, home) or _inside(home, mine) for name in filter(desk.has, TITLES) for home in _homes(desk, name)))


def living(desk, places) -> dict:
    """{number: "in_library"} for those of these {number: path} that the library lives from."""
    if not places:
        return {}
    desk.shelf.homes.clear()
    libraries, fault = _libraries(desk)
    if fault:
        raise fault
    return {n: "in_library" for n, path in places.items() if _at_home(desk, {"path": path}, libraries)}


def spare(desk, item, paths):
    """What makes room for a new file is deleted by the server. A title can live where it was downloaded: then its file is
    the new one itself, or one that a guarded torrent shares."""
    paths, mine = [p for p in paths if p], _spot(desk, item["path"]) if item else ""
    if mine and any(_inside(_spot(desk, p), mine) for p in paths):
        raise desk.shelf.refused("own_file")
    if paths and desk.shelf.keeper and desk.shelf.keeper.guards(paths):
        raise desk.shelf.refused("shared_guarded")


def _homes(desk, name) -> set:
    """Where each film, series or artist of a server lives. It is a long list, so it is asked for only when something is
    about to be deleted, and once for all that go together."""
    key = name, desk.shelf.era   # another server may have been entered while this one was thinking
    kept = desk.shelf.homes.get(key)
    if not kept or not 0 <= desk.clock() - kept[0] <= HOMES:
        kept = desk.shelf.homes[key] = desk.clock(), {_spot(desk, x["path"]) for x in desk.shelf.server(name).ask(TITLES[name], timeout=120) if x.get("path")}
    return kept[1]


def drop(desk, rows, block, again, now) -> dict:
    """Deletes downloads with their files, through the server they came for. What must not go is left alone and told with
    its reason. The library keeps what it has. `block`: this release is not taken again. `again`: another one is looked for."""
    shelf, items, kept, works, details = desk.shelf, {}, {}, [], {}
    desk.records.note(count=len(rows), block=bool(block), again=bool(again), server=rows[0]["server"] if len({r["server"] for r in rows}) == 1 else "")
    if not 1 <= len(rows) <= MANY:
        raise shelf.refused("out_of_range", f"1–{MANY}")
    if again and not block:   # the same one would be the first to be found
        raise shelf.refused("again_alone")

    shelf.homes.clear()   # a title may have come to live there since the last ones were deleted
    libraries, fault = _libraries(desk)   # asked once: a silent server would keep each row waiting
    for key in dict.fromkeys((r["server"], r["n"]) for r in rows):
        try:
            items[key] = _item(desk, *key, now)
            kept[key], details[key] = ("busy", "") if shelf.busy(*key) else (fault.code, fault.detail) if fault else ("in_library" if _whole(desk, items[key], libraries) else "", "")
        except shelf.refused as error:
            kept[key], details[key] = error.code, error.detail
    kept.update(_ties(desk, [item for key, item in items.items() if not kept[key]]))
    for key, item in items.items():
        try:
            works += [] if kept[key] else [(_begin(desk, "drop", item, now), item)]
        except shelf.refused as error:
            kept[key] = error.code
    if works:
        going = [item for _, item in works]
        shelf.go([(job, lambda item=item: _drop(desk, item, going, block, again)) for job, item in works])
    return {"work": [job["id"] for job, _ in works], "kept": [{"server": key[0], "n": key[1], "title": _title(desk, items[key]) if key in items else "", "why": why, "detail": details.get(key, "")} for key, why in kept.items() if why]}


def _drop(desk, item, going, block, again):
    """All of it is looked at once more right before it is done: some time may have passed, and somebody may have added a
    torrent of a private tracker to these files meanwhile. `going` are those that somebody chose together: two that have
    their files in common can only go both."""
    shelf, server = desk.shelf, desk.shelf.server(item["server"])
    if shelf.item(item["server"], item["n"])["download"] != item["download"]:
        raise shelf.refused("gone")
    libraries, fault = _libraries(desk)
    if fault:
        raise fault
    why = "in_library" if _at_home(desk, item, libraries) else _ties(desk, going)[item["server"], item["n"]]
    if why:
        raise shelf.refused(why)
    _away(desk, item)   # Transmission deletes what is its own, and would leave this behind
    server.ask(f"queue/{item['n']}", method="DELETE", timeout=120, removeFromClient="true", blocklist="true" if block else "false", skipRedownload="true")
    if not again:
        return None
    (name, word), numbers = SEARCH[item["server"]], [item["of"]] if item["server"] == "radarr" and item["of"] else item["parts"]
    try:
        if numbers:
            server.command(name, **{word: numbers})
            return None
    except arr.Silent:   # it is deleted all the same, and that is what has to be told
        pass
    return "not_searched", ""


# ---- what lies in it

def _kind(name, title="") -> str:
    """What a file is by its name. `name` has the folders of the download in it, since a sample often lies in one of its own."""
    if arr.VIDEO.search(name):
        return "sample" if arr.extra(name, title) else "film"
    return "archive" if PACKED.search(name) else "subtitle" if TEXT.search(name) else "sound" if SOUND.search(name) else "other"


def _sent(name) -> str:
    """A name from the disk as it can go out. Those of old files are not always in UTF-8."""
    return name.encode("utf-8", "replace").decode("utf-8")


def _walk(folder, leave="") -> list:
    """The files below a folder as (name from there, size). Links are not followed: they lead to what is not of this
    download. Without `leave`, a folder in it, what is still being unpacked is left out."""
    out = []
    for base, folders, names in os.walk(folder):
        folders[:] = sorted(f for f in folders if base != folder or (f != leave if leave else not f.endswith(".part")))
        for name in names:
            path = os.path.join(base, name)
            try:
                about = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(about.st_mode):
                out.append((os.path.relpath(path, folder).replace(os.sep, "/"), about.st_size))
        if len(out) >= MOST:
            break
    return out


def _frees(place) -> int | None:
    """How much room there would be without a download. What has another name as well, in the library most of all, stays
    where it is and frees nothing. Of one with very many files it is not known."""
    out = 0
    for n, path in enumerate((os.path.join(base, name) for base, _, names in os.walk(place) for name in names) if os.path.isdir(place) else (place,)):
        if n >= MOST:
            return None
        try:
            about = os.lstat(path)
        except OSError:
            continue
        out += about.st_size if stat.S_ISREG(about.st_mode) and about.st_nlink < 2 else 0
    return out


def _ours(desk, item) -> str:
    """The folder in a download that holds what the desk unpacked of it."""
    return os.path.join(desk.here(item["path"]), crates.UNPACKED) if item["path"] else ""


def _brought(desk, item) -> bool:
    """Whether the folder came with the torrent: somebody else has a desk too, and shares what it left there."""
    try:
        return bool(desk.shelf.keeper and item["download"]) and desk.shelf.keeper.brings(item["download"], crates.UNPACKED)
    except (arr.Silent, desk.shelf.refused):   # nobody can say; it only stays in the way
        return item["protocol"] != "usenet"


def _away(desk, item):
    """Takes away what the desk unpacked of a download, and nothing else."""
    ours = _ours(desk, item)
    desk.shelf.unpacked.pop((item["server"], item["download"]), None)
    if ours and os.path.isdir(ours) and not _brought(desk, item) and not crates.away(ours):   # it is only in the way: what was asked for goes on
        desk.shelf.trouble("unpacked: a part of it is still there")


def tidy(desk, item, paths):
    """After files were taken in: when they are from what the desk unpacked, and nothing of worth is left there, it goes."""
    taken = {_norm(p).split(f"/{crates.UNPACKED}/", 1)[1] for p in paths if f"/{crates.UNPACKED}/" in _norm(p)}
    if taken and not [name for name, _ in _walk(_ours(desk, item)) if name not in taken and _kind(name, _title(desk, item)) == _wanted(item)]:
        _away(desk, item)


def sweep(desk, rows, silent):
    """A server looks into its downloads every minute, and may take an unpacked film by itself. The download has left its
    queue then, and nobody could have the desk take its copy away any more. What the server says it took counts as if the
    desk had brought it."""
    there = {(r["server"], r["download"]) for r in rows}
    for r in rows:   # what was unpacked before the desk was started again lies there still
        if r["download"] and r["path"] and (r["server"], r["download"]) not in desk.shelf.unpacked and os.path.isdir(_ours(desk, r)):
            desk.shelf.unpacked[r["server"], r["download"]] = r
    for key, item in list(desk.shelf.unpacked.items()):
        if key in there or key[0] in silent or not item["download"]:
            continue
        try:
            said = desk.shelf.server(key[0]).ask("history", timeout=PATIENCE, page=1, pageSize=200, downloadId=item["download"])
            taken = [(r.get("data") or {}).get("droppedPath") or "" for r in said.get("records") or ()]
        except (arr.Silent, desk.shelf.refused, AttributeError, TypeError):   # at the next look, then
            continue
        tidy(desk, item, taken)
        desk.shelf.unpacked.pop(key, None)


def _wanted(item) -> str:
    return "sound" if item["server"] == "lidarr" else "film"


def _boxes(desk, item, title) -> tuple:
    """(the archives of a download, those worth unpacking, why that cannot be done, what the desk may do in the folder)"""
    place = desk.here(item["path"]) if item["path"] else ""
    if not place or not os.path.exists(place):
        return [], [], "no_right", {"read": False, "write": False, "room": None}
    home, alone = (place, False) if os.path.isdir(place) else (os.path.dirname(place), True)
    rights = {"read": os.access(place, os.R_OK), "write": os.access(home, os.W_OK | os.X_OK), "room": shutil.disk_usage(home).free}
    boxes = crates.look(place)
    worth = [b for b in boxes if not b["files"] or any(_kind(f["name"], title) == _wanted(item) for f in b["files"])]
    good = [b for b in worth if b["stored"] and b["whole"] and not b["locked"]]
    if not worth:
        why = "not_packed" if rights["read"] else "no_right"
    elif not good:
        why = "packed_locked" if worth[0]["locked"] else "packed_gap" if not worth[0]["whole"] else "packed_tight"
    else:   # a single file has no folder in which something could lie beside it and still be a part of the download
        why = "packed_alone" if alone else "no_right" if not rights["write"] else "packed_room" if rights["room"] < sum(b["size"] for b in good) + ROOM else ""
    return boxes, good or worth, why, rights


def _disk(desk, item, title) -> dict:
    """What the desk sees of a download itself. A film that was unpacked stands for the archives it came out of."""
    boxes, worth, why, rights = _boxes(desk, item, title)
    out = {**BLIND, "crates": boxes, "worth": bool(worth), "why": why, "rights": rights}
    if not rights["read"]:
        return out
    place, ours = desk.here(item["path"]), _ours(desk, item)
    out["frees"] = _frees(place)
    if not os.path.isdir(place):
        out["files"], base = [(os.path.basename(place), os.path.getsize(place))], os.path.dirname(place)
    else:
        out["files"], base = _walk(place, os.path.basename(ours)), place
        out["unpacked"] = [f for f in _walk(ours) if _kind(f[0], title) == _wanted(item)] if os.path.isdir(ours) and not os.path.islink(ours) else []
        out["since"] = round(os.stat(ours).st_mtime) if out["unpacked"] else None
    films = [f for f in out["files"] if _kind(f[0], title) == "film"]
    name, size = max(films or out["unpacked"], key=lambda f: f[1], default=("", 0))
    if name and item["server"] != "lidarr":
        out["media"], out["size"] = media.facts(os.path.join(base if films else ours, *name.split("/"))), size
        out["spoken"] = [media.language(t["language"]) for t in (out["media"] or {}).get("sound", ())]
        for track in (t for kind in ("sound", "texts") for t in (out["media"] or {}).get(kind, ())):   # the page knows languages by their English names
            track["language"] = media.language(track["language"]) or (track["language"] if track["language"] != "und" else "")
    return out


# ---- what the server makes of it

def _file(name, f) -> dict:
    """A file of the library, as the server tells it."""
    info, quality = f.get("mediaInfo") or {}, (f.get("quality") or {}).get("quality") or {}
    kind = quality.get("name") or ""
    return {"file": f["id"], "sharp": kind if name == "lidarr" else insights.sharp({"resolution": quality.get("resolution"), "quality": kind}), "quality": kind, "size": f.get("size") or 0,
            "minutes": round((seconds(info.get("runTime")) or 0) / 60, 1) or None, "spoken": insights.spoken({"audio": info.get("audioLanguages") or ""}), "sound": info.get("audioStreamCount")}


def _read(f) -> dict:
    """The same out of what was read of the library last, for when the server is silent."""
    return {"file": f["id"], "sharp": insights.sharp(f), "quality": f["quality"], "size": f["size"], "minutes": f["min"] or None, "spoken": insights.spoken(f), "sound": None}


def _offers(server, item, series) -> list:
    """The rows of the files of this download. Lidarr can put those of the library beside them, and none of these is to be
    taken for something that came. Nor is what was still being unpacked when the desk was stopped: half of a film."""
    return [r for r in server.offers(item, series) if r.get("path") and (not item["path"] or _inside(_norm(r["path"]), _norm(item["path"]))) and f"/{crates.UNDONE}" not in _norm(r["path"])]


def _rows(server, item, series) -> list:
    """What the server reads out of each file, and the file of the library that is there for the same."""
    name, rows, files = server.name, _offers(server, item, series), {}
    _, word, _, _, number, call, many = PIECES.get(name, [""] * 7)
    there = {p[number] for r in rows for p in r.get(word) or () if p.get(number)}
    try:
        files = {f["id"]: _file(name, f) for f in server.several(call, many, there)} if there else {}
    except arr.Silent:
        pass   # the numbers are known, and it is these that somebody agrees to
    out = [_row(name, r, r.get(word) or [], number, files) for r in rows]
    largest = {}
    for r in out:   # of two files for the same episode only one can go in
        for i in r["ids"]:
            if r["fits"] and (i not in largest or r["size"] > largest[i]["size"]):
                largest[i] = r
    return [{**r, "fits": r["fits"] and all(largest[i] is r for i in r["ids"])} for r in out]


def _row(name, r, pieces, number, files) -> dict:
    quality, film, has = (r.get("quality") or {}).get("quality") or {}, r.get("movie") or {}, None
    why = [arr.clean(x.get("reason")) for x in r.get("rejections") or [] if x.get("reason")]
    numbers = list(dict.fromkeys(p[number] for p in pieces if p.get(number)))
    if numbers:   # a file with two episodes can take the place of two files
        known = [files[n] for n in numbers if n in files]
        has = {**max(known, key=lambda f: RANK.get(f["sharp"], 1), default={"file": numbers[0], "sharp": "", "quality": "", "minutes": None, "spoken": [], "sound": None}), "files": numbers, "size": sum(f["size"] for f in known), "lacks": len([p for p in pieces if not p.get(number)])}
    ids, path = [p["id"] for p in pieces] or ([film["id"]] if film.get("id") else []), str(r["path"])
    kind, what = quality.get("name") or "", film.get("title") or " / ".join(p["title"] for p in pieces if p.get("title"))
    title = f"{(r.get('series') or r.get('album') or film).get('title') or ''} {what}"
    sharp = kind if name == "lidarr" else insights.sharp({"resolution": quality.get("resolution"), "quality": kind})
    lower = name == "sonarr" and bool(has) and (not has["sharp"] or RANK.get(sharp, 1) < RANK.get(has["sharp"], 1))   # of a copy nothing is known of, nobody can say that it is worse
    return {"path": path, "name": r.get("relativePath") or re.split(r"[/\\]", path)[-1], "size": r.get("size") or 0, "number": _number(name, pieces), "what": what, "ids": ids,
            "quality": kind, "sharp": sharp, "languages": [x["name"] for x in r.get("languages") or [] if x.get("name")], "why": why, "has": has,
            "fits": bool(ids) and not lower and not arr.extra(path, title) and not {"worse", "done", "sample", "packed"}.intersection(arr.cause([w]) for w in why)}


def _number(name, pieces) -> str:
    """"S01E02E03" for episodes, and "03" or "2-03" for a song, the second where an album has several discs."""
    if not pieces:
        return ""
    if name == "sonarr":
        return f"S{pieces[0].get('seasonNumber') or 0:02}" + "".join(f"E{p.get('episodeNumber') or 0:02}" for p in pieces)
    track, disc = str(pieces[0].get("trackNumber") or ""), pieces[0].get("mediumNumber") or 1
    return (f"{disc}-" if disc > 1 else "") + track.zfill(2) if track else ""


# ---- looking into it

def _beside(desk, parts, patience=PATIENCE) -> tuple:
    """Asks for several things side by side: what came within the time, and what is said of those that did not come."""
    found, silent = {}, []

    def one(name, ask):
        try:
            found[name] = ask()
        except (arr.Silent, desk.shelf.refused) as error:
            silent.append({"code": error.code, "detail": error.detail})
        except Exception as error:   # an answer of a shape that nobody expects costs its own part only
            silent.append({"code": "inside", "detail": type(error).__name__})
            desk.shelf.trouble(f"examine {name}: {store.fault(error)}")
    threads, end = {name: threading.Thread(target=one, args=(name, part[0]), daemon=True) for name, part in parts.items()}, time.monotonic() + patience
    for thread in threads.values():
        thread.start()
    for name, thread in threads.items():
        thread.join(max(0, end - time.monotonic()))
        if thread.is_alive():
            silent.append({"code": parts[name][1], "detail": parts[name][2]})
    return dict(found), [dict(s) for s in {tuple(s.items()): s for s in list(silent)}.values()]


def examine(desk, server, n, now, series=None) -> dict:
    """Everything about one download, asked for when somebody opens it. Each part is asked for on its own, and one that does
    not answer leaves its place empty. `series` is the one that somebody named for a download nobody recognised."""
    shelf, item = desk.shelf, _item(desk, server, n, now)
    item = {**item, "of": series} if series and server == "sonarr" else item
    library = shelf.books()   # one and the same to the end: it can be read again meanwhile
    (one, about), there, keeper, row = insights.face(library, item), shelf.server(server), shelf.keeper, _torrent_of(desk, item, now)
    parts = {"rows": (lambda: _rows(there, item, series), "server_slow", there.label), "libraries": (lambda: _libraries(desk)[0], "server_slow", there.label), "listed": (lambda: _listed(desk, there, item), "server_slow", there.label),
             "ties": (lambda: _ties(desk, [item])[server, n], "server_slow", "Transmission"), "disk": (lambda: _disk(desk, item, about["title"]), "disk_slow", "")}
    if server == "radarr" and one:
        parts["film"] = lambda: there.ask(f"movie/{one['id']}"), "server_slow", there.label
    if server != "radarr":
        parts["bin"] = lambda: bool(there.ask("config/mediamanagement").get("recycleBin")), "server_slow", there.label
    if row:
        parts["torrent"] = lambda: _known(desk, item, row), "server_slow", "Transmission"
    found, silent = _beside(desk, parts, LISTENS if server == "lidarr" else PATIENCE)
    disk, rows, torrent, film, has = found.get("disk") or {**BLIND}, found.get("rows"), found.get("torrent"), None, None
    if server == "radarr" and one:
        film = {**look.film(found["film"]), "min": found["film"].get("runtime") or 0} if "film" in found else {"min": 0, **one}   # of a film without a file only the server knows how long it is
        has = _file(server, found["film"]["movieFile"]) if "film" in found and "file" in film else _read(film["file"]) if "file" in film else None
        rows = rows and [{**r, "has": has if r["ids"] else None} for r in rows]
    elif server == "sonarr" and rows and len(rows) == 1:
        has = rows[0]["has"]
    files, whence = (disk["files"], "disk") if disk["files"] is not None else _told(torrent, found.get("listed"))
    names = [name for name, _ in [*files, *disk["unpacked"]]]
    films = [name for name, _ in sorted([*files, *disk["unpacked"]], key=lambda f: -f[1]) if _kind(name, about["title"]) == "film"]
    known = {"waits": _waits(torrent or row), "language": (one or {}).get("language", ""), "other": server == "radarr" and bool(one) and _another(library, item, one), "disc": item["cause"] == "disc" or any(DISC.search(name) for name in names) or bool(films) and all(name.lower().endswith(".iso") for name in films), "names": names if whence else None, "title": about["title"]}
    known["halves"] = server == "radarr" and arr.halves(films, [name for name in films if one and insights.known(library, name.split("/")[-1]) is one])
    several = len(films) > 1   # which of them it is, nobody can say here
    new = None if server == "lidarr" or several and server == "sonarr" else _new(item, BLIND if several else disk, (film or one or {}).get("language", ""))
    if server == "sonarr" and rows:   # a dub is not chosen beforehand where it would take the place of the original
        rows = [{**r, "fits": r["fits"] and (not r["has"] or _heard(new, r, known["language"]))} for r in rows]
    own = server == "radarr" and "film" in found and _inside(_spot(desk, (found["film"].get("movieFile") or {}).get("path")), _spot(desk, item["path"]))
    busy, tied = shelf.busy(server, n), found.get("ties", "source_unknown")
    return {"server": server, "n": n, "series": series, "key": insights.key_of(item), "release": item["release"], "title": about["title"], "sub": about["sub"] or (f"S{item['season']:02}" if item["season"] is not None else str(about["year"] or "")), "art": about["art"],
            "film": {"of": film["id"], "language": film["language"], "min": film["min"]} if film else None,
            "source": {**insights.source(item, {item["download"].upper(): row} if row else {}), "page": (torrent or {}).get("comment_page") or ""},
            "torrent": _torrent(torrent or row, torrent) if row else None, "said": item["said"], "path": item["path"],
            "files": {"rows": [{"name": _sent(name), "size": size, "kind": _kind(name, about["title"])} for name, size in sorted(files, key=lambda f: -f[1])[:SHOWN]], "count": len(files), "from": whence},
            "crates": [{k: v for k, v in c.items() if k != "first"} for c in disk["crates"]], "unpacked": bool(disk["unpacked"]), "unpacked_at": disk["since"], "unpacked_size": sum(size for _, size in disk["unpacked"]), "frees": disk["frees"], "at": now, "bin": found.get("bin", False), "rights": disk["rights"], "media": disk["media"], "has": has, "new": new, "rows": rows or [],
            "advice": _advice(item, known, disk, film, has, new, rows), "silent": silent + ([{"code": keeper.silent, "detail": "Transmission"}] if keeper and keeper.silent and not row else []),
            "can": {name: busy and "busy" or why for name, why in {
                "take": "own_file" if own else _takes(item, known, disk, rows), "who": "only_there" if server == "lidarr" else "", "unpack": "not_whole" if known["waits"] and disk["crates"] else disk["why"],
                "verify": "no_transmission" if not keeper else "source_unknown" if not row else "" if tied == "shared" else tied, "drop": "in_library" if _whole(desk, item, found.get("libraries") or ()) else tied}.items()}}


def _torrent_of(desk, item, now):
    """The torrent of a download, as Transmission told it last, or None."""
    return desk.shelf.torrents(now).get(item["download"].upper())


def _known(desk, item, row):
    """The same with all there is to know, asked for at this moment. Transmission counts its torrents anew when it is
    started, so the one that answers to the number has to have the hash as well."""
    one = desk.torrents.whole(row["id"])
    return one if one["hash"].upper() == item["download"].upper() else None


def _waits(torrent) -> bool:
    """Whether a torrent is not whole, or is just being looked through: a server may think that it is."""
    return bool(torrent) and (torrent["part"] < 100 or torrent["state"] == "checking")


def _listed(desk, server, item) -> list:
    """The files as the server sees them, for a desk that does not see the folder."""
    if not item["path"] or os.path.exists(desk.here(item["path"])):
        return []
    if arr.VIDEO.search(item["path"]) and not server.folder(item["path"]):
        return [(posixpath.basename(_norm(item["path"])), item["size"])]
    top = _norm(item["path"]) + "/"
    return [(_norm(f["path"])[len(top):], f.get("size") or 0) for f in server.listed(item["path"]) if _norm(f["path"]).startswith(top)]


def _told(torrent, listed) -> tuple:
    """The files of a download that the desk does not see, and who told them. Transmission knows them all, and a server
    looks only so deep."""
    if torrent and torrent["file_rows"]:
        top = torrent["name"] + "/"
        return [(f["name"][len(top):] if f["name"].startswith(top) else f["name"], f["size"]) for f in torrent["file_rows"]], "torrent"
    return (listed, "server") if listed else ([], "")


def _torrent(row, one) -> dict:
    """`one` has what only a question about this single torrent brings."""
    seeds = [t["seeds"] for t in (one or {}).get("tracker_rows", ()) if (t["seeds"] if t["seeds"] is not None else -1) >= 0]
    return {**{k: row[k] for k in ("id", "hash", "state", "part", "size", "ratio", "added", "done", "error")}, "secs": one["secs"]["sharing"] if one else 0, "seeds": max(seeds, default=None), "corrupt": one["corrupt"] if one else 0}


def _new(item, disk, language) -> dict:
    """What came, by the file itself where the desk could read it, and else by its name. `right`: it can be heard in the
    language of the original, as far as anybody can tell."""
    facts = disk["media"]
    read = bool(facts and facts["real"] and (facts["width"] or facts["minutes"]))
    spoken = list(dict.fromkeys(filter(None, disk["spoken"]))) if read and any(disk["spoken"]) else insights.told(item)
    unnamed = read and "" in disk["spoken"]   # it may be the original
    return {"sharp": insights.sharp({"resolution": _lines(facts), "quality": item["quality"]} if read and facts["width"] else item), "quality": item["quality"], "size": disk["size"] or item["size"], "minutes": facts["minutes"] if read else None, "spoken": spoken,
            "hdr": facts["hdr"] if read else "", "group": arr.group_of(item["release"]), "sure": read, "right": unnamed or not spoken or language not in insights.LANGUAGES or _speaks(spoken, language)}


def _lines(facts) -> int:
    """The resolution of a picture as the servers count it: a wide film has fewer lines than its name says."""
    return next((n for n, wide, high in ((2160, 3200, 2100), (1080, 1800, 1000), (720, 1200, 700)) if facts["width"] >= wide or facts["height"] >= high), 480)


def _heard(new, row, language) -> bool:
    """Whether an episode can be heard in the language of the original: by the file itself, or by what the server says."""
    said = [name for name in row["languages"] if name not in ("Unknown", "Original")]
    return new["right"] if new and new["sure"] else not said or language not in insights.LANGUAGES or _speaks(said, language)


def _another(library, item, film) -> bool:
    """Whether the server took a download for a film that its name does not name."""
    (title, year), known = insights.named(item["release"]), insights.known(library, item["release"])
    return item["cause"] == "title" and known is not film and bool(known or title and abs(year - film["year"]) > 1)


def _speaks(spoken, language) -> bool:
    """Whether a language is among these. Some have two names and the same codes, as the Portuguese of two countries."""
    return any(insights.LANGUAGES.get(name, frozenset()) & insights.LANGUAGES.get(language, frozenset()) for name in spoken)


def _takes(item, known, disk, rows) -> str:
    """Why nothing of a download can be taken in, or "". Which film it is for is another question."""
    if known["disc"]:
        return "disc"
    if known["waits"]:
        return "not_whole"
    if known["halves"]:
        return "halves"
    if item["server"] != "radarr":
        return "" if rows is None or any(r["ids"] for r in rows) else "no_file"
    here = rows if known["names"] is None else [name for name in known["names"] if _kind(name, known["title"]) == "film"]
    return "no_file" if here == [] or disk["media"] and not disk["media"]["real"] else ""


def _advice(item, known, disk, film, has, new, rows) -> str:
    """One word for what is best done with it. What the file itself says counts more than what its name says."""
    if known["waits"] or item["state"] != "stuck" or item["cause"] == "soon":
        return "wait"
    if item["cause"] == "done" or known["disc"]:
        return item["cause"] if item["cause"] == "done" else "disc"
    kinds = [_kind(name, known["title"]) for name in known["names"]] if known["names"] is not None else [{"packed": "archive", "sample": "sample"}.get(item["cause"], _wanted(item))]
    if disk["media"] and not disk["media"]["real"]:
        return "fake"
    if _wanted(item) not in kinds:
        if disk["worth"] or "archive" in kinds and (disk["files"] is None or any(FOREIGN.search(name) for name in known["names"])):
            return "broken" if disk["why"] in ("packed_locked", "packed_gap", "packed_damaged") else "unpack"
        return "sample" if "sample" in kinds else "fake" if any(PROGRAM.search(name) for name in known["names"]) else "broken"
    if known["halves"]:
        return "halves"
    if item["server"] == "radarr":
        return _beside_has(film, has, new) if film and not known["other"] else "who"
    if not (any(r["ids"] for r in rows) if rows is not None else item["of"]):
        return "who"
    if rows is None:
        return "unknown"
    if any(r["fits"] and not r["has"] or r["ids"] and r["has"] and r["has"]["lacks"] for r in rows):
        return "take"
    if item["server"] == "sonarr" and any(r["ids"] and r["has"] and r["has"]["sharp"] and RANK.get(r["sharp"], 1) > RANK.get(r["has"]["sharp"], 1) and _heard(new, r, known["language"]) for r in rows):
        return "sharper"
    if item["server"] == "sonarr" and any(r["ids"] and r["has"] and not r["has"]["sharp"] for r in rows):
        return "unknown"
    if item["server"] == "lidarr" and any(r["fits"] and r["has"] and LOSSLESS.search(r["quality"]) and not LOSSLESS.search(r["has"].get("quality") or "FLAC") for r in rows):
        return "lossless"
    return "worse" if any(r["has"] for r in rows) else "take"


def _beside_has(film, has, new) -> str:
    """A film that came, beside the one that is there."""
    long, language = film["min"], film["language"]

    def cut(minutes):
        return bool(minutes) and long >= 40 and minutes < long * WHOLE
    if cut(new["minutes"]):
        return "broken"
    if not has:
        return "take"
    if not new["right"]:
        return "worse"
    if RANK.get(new["sharp"], 1) > RANK.get(has["sharp"], 1):
        return "sharper"
    if has["spoken"] and not _speaks(has["spoken"], language) and _speaks(new["spoken"], language):
        return "language"
    return "take" if cut(has["minutes"]) else "worse"


# ---- unpacking it

def _ready(desk, server, n, now) -> dict:
    """A download that something can be done with: it is there, whole, and nothing is being done with it already."""
    item = _item(desk, server, n, now)
    desk.records.note(server=server, title=desk.shelf.told(server, n, _title(desk, item)))
    if desk.shelf.busy(server, n):
        raise desk.shelf.refused("busy")
    row = _torrent_of(desk, item, now)
    if _waits(row):   # the list can be some minutes old, and by now it may be whole. What is not known anew stays as it was
        try:
            row = _known(desk, item, row) or row
        except (arr.Silent, desk.shelf.refused):
            pass
    if _waits(row):
        raise desk.shelf.refused("not_whole")
    return item


def rights(desk, now) -> list:
    """The folders downloads arrive in, as far as the queues and the torrents tell, each with what the desk may do there."""
    names = {re.sub(r"[/\\][^/\\]+[/\\]?$", "", item["path"]) for item in desk.shelf.queue(now) if item["path"] and sections.holds(desk, item["server"])} | set(desk.torrents.folders() if desk.torrents.ready() else ())
    names = {name.rstrip("/") for name in names if name}
    tops = sorted(name for name in names if not any(name != other and name.startswith(other + "/") for other in names))[:40]
    return [{"path": name, "read": os.access(desk.here(name), os.R_OK | os.X_OK), "write": os.access(desk.here(name), os.W_OK | os.X_OK)} for name in tops]


def unpack(desk, server, n, now) -> int:
    """Takes the film out of its archives, into a folder of its own beside them: they are shared, and stay as they are."""
    item = _ready(desk, server, n, now)
    _, boxes, why, _ = _boxes(desk, item, _title(desk, item))
    if why:
        raise desk.shelf.refused(why)
    job = _begin(desk, "unpack", item, now)
    return desk.shelf.go([(job, lambda: _unpack(desk, job, item, boxes))])[0]


def _unpack(desk, job, item, boxes):
    size, before = sum(b["size"] for b in boxes) or 1, 0
    _away(desk, item)   # what was taken out before
    for box in boxes:
        def told(done, all, before=before):
            job["part"] = min(99, (before + done) * 100 // size)
        try:
            crates.unpack(box, _ours(desk, item), told, lambda: desk.shelf.closed)
        except crates.Packed as error:
            raise desk.shelf.refused(error.code, _sent(error.detail)) from None
        before += box["size"]
    desk.shelf.unpacked[item["server"], item["download"]] = item


# ---- taking in episodes and songs

def take(desk, server, n, files, now, series=None) -> int:
    """`files`: for each its path, the episodes or songs it is, and the files of the library that somebody agreed to replace
    with it, by their numbers. All of it is held against what the server says now, and again right before it is done."""
    if server not in PIECES:
        raise desk.shelf.refused("no_action")
    item = _ready(desk, server, n, now)
    if item["cause"] == "disc":
        raise desk.shelf.refused("disc")
    _agreed(desk, item, _chosen(desk, item, files, series)[0], files)
    job = _begin(desk, "take", item, now)
    return desk.shelf.go([(job, lambda: _take(desk, job, item, files, series))])[0]


def _chosen(desk, item, files, series) -> tuple:
    """(what the server says of the files that somebody chose, all episodes or songs that are in this download). One that it
    does not name, or takes for something else now, was read from a page that is too old."""
    whole, word = PIECES[item["server"]][:2]
    rows = {r["path"]: r for r in _offers(desk.shelf.server(item["server"]), item, series)}
    out, ids = [rows.get(f["path"]) for f in files], [i for f in files for i in f["ids"]]
    if not files or not all(r and r.get(whole) and f["ids"] and {p["id"] for p in r.get(word) or ()} == set(f["ids"]) for r, f in zip(out, files)):
        raise desk.shelf.refused("gone")
    if len(set(ids)) < len(ids) or len({f["path"] for f in files}) < len(files):
        raise desk.shelf.refused("twice")
    return out, {p["id"] for r in rows.values() for p in r.get(word) or ()}


def _there(desk, item, files) -> dict:
    """{episode or song: the number of its file now, or None}"""
    _, _, call, many, number, _, _ = PIECES[item["server"]]
    ids = {i for f in files for i in f["ids"]}
    out = {p["id"]: p.get(number) or None for p in desk.shelf.server(item["server"]).several(call, many, ids)}
    if out.keys() != ids:
        raise desk.shelf.refused("gone")
    return out


def _agreed(desk, item, rows, files) -> dict:
    """What is there now, once it is sure that somebody agreed to each file that would make room. A file can hold more than
    what comes for it, as two episodes in one: the other one would be lost with it, and that nobody was told."""
    there, (whole, _, call, _, number, _, _) = _there(desk, item, files), PIECES[item["server"]]
    if any(there[i] and there[i] not in f["has"] for f in files for i in f["ids"]):
        raise arr.Silent("another_file")
    going = set(filter(None, there.values()))
    for of in {r[whole]["id"] for r in rows} if going else ():
        lost = [p for p in desk.shelf.server(item["server"]).ask(call, **{f"{whole}Id": of}) if p.get(number) in going and p["id"] not in there]
        if lost:
            raise arr.Silent("more_in_it", _number(item["server"], lost[:1]))
    if going:
        spare(desk, item, [f.get("path") for f in desk.shelf.server(item["server"]).several(*PIECES[item["server"]][5:], going)])
    return there


def _take(desk, job, item, files, series):
    shelf, name = desk.shelf, item["server"]
    server = shelf.server(name)
    with shelf.films[name]:   # of two downloads for one episode, the second is held against what the first has brought. The servers take one after the other too
        (rows, every), trouble = _chosen(desk, item, files, series), None
        before = _agreed(desk, item, rows, files)
        command = server.command("ManualImport", importMode="copy", files=[_order(item, r) for r in rows], **({"replaceExistingFiles": False} if name == "lidarr" else {}))   # with True it deletes every file of the album
        try:
            shelf.until_done(server, command)
        except arr.Silent as error:   # what is there now decides, not what was said about the way there
            trouble = error
        after = _there(desk, item, files)
    came = [f for f in files if all(after[i] and after[i] != before[i] for i in f["ids"])]
    if not came:
        raise trouble or arr.Silent("not_taken")
    job["rest"] = not every <= {i for f in came for i in f["ids"]}   # a sample beside an episode is no other one
    tidy(desk, item, [f["path"] for f in came])
    if len(came) < len(files):
        return "some_taken", f"{len(came)} / {len(files)}"
    return _odd(server, rows, after) if name == "sonarr" else None


def _order(item, r) -> dict:
    """A file as the server is told to take it: for what it said itself, in the quality it read, or in that of the download
    where the name of the file does not say one."""
    more = {"path": r["path"], "quality": r.get("quality") or item["how"]["quality"], "downloadId": item["download"]}
    if item["server"] == "sonarr":
        return {**more, "seriesId": r["series"]["id"], "episodeIds": [e["id"] for e in r["episodes"]], "languages": r.get("languages") or item["how"]["languages"] or [],
                "releaseGroup": r.get("releaseGroup") or arr.group_of(item["release"]), "releaseType": r.get("releaseType") or "unknown"}
    return {**more, "artistId": r["artist"]["id"], "albumId": r["album"]["id"], "albumReleaseId": r.get("albumReleaseId") or 0, "trackIds": [t["id"] for t in r["tracks"]], "indexerFlags": r.get("indexerFlags") or 0, "disableReleaseSwitching": True}


def _odd(server, rows, after):
    """What does not fit in the episodes that came in, by the same measures as for a film. An episode is often a little
    shorter than the server says, so it takes more for one to be odd."""
    try:
        about = {of: server.ask(f"series/{of}") for of in {r["series"]["id"] for r in rows}}
        files = {f["id"]: _file("sonarr", f) for f in server.several("episodefile", "episodeFileIds", set(after.values()))}
    except arr.Silent:   # they are in the library, and that is what was asked for
        return None
    short, other = [], []
    for r in rows:
        f, series, number = files.get(after[r["episodes"][0]["id"]]), about[r["series"]["id"]], _number("sonarr", r["episodes"])
        long, language = sum(e.get("runtime") or series.get("runtime") or 0 for e in r["episodes"]), (series.get("originalLanguage") or {}).get("name") or ""
        if f and f["minutes"] and f["minutes"] < long * HALF and long - f["minutes"] >= GONE:
            short.append(f"{number}: {round(f['minutes'])} / {long}")
        elif f and f["spoken"] and language in insights.LANGUAGES and not _speaks(f["spoken"], language):
            other.append(f"{number}: {', '.join(f['spoken'])}")
    return ("odd_short", " · ".join(short[:3])) if short else ("odd_language", " · ".join(other[:3])) if other else None


# ---- what it is

def who(desk, server, n, words="") -> list:
    """What somebody can choose from when nobody recognised a download: films as Radarr finds them, and for episodes the
    series of the library, since only one that is there can get them."""
    if server == "radarr":
        return desk.shelf.recognise(n, words)
    if server != "sonarr":
        raise desk.shelf.refused("only_there")
    item, name = _item(desk, server, n, desk.clock()), insights.plain(words)
    if not name:
        text = insights.plain(item["release"])
        name = NUMBERED.sub("", text).strip() or text   # a series can be named after a year
    out = []
    for s in desk.shelf.books().shows.values():
        title = insights.plain(s["title"])
        near = title == name or f" {name} " in f" {title} " or f" {title} " in f" {name} " or bool(set(title.split()) & {w for w in name.split() if len(w) > 3})
        if near:
            out.append(({"series": s["id"], "title": s["title"], "year": s["year"], "art": f"s{s['id']}", "same": title == name}, len(set(title.split()) ^ set(name.split()))))
    return [row for row, _ in sorted(out, key=lambda r: (not r[0]["same"], r[1], r[0]["title"]))[:12]]
