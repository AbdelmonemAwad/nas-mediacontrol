# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Everything that is known of one film or one series, on one page: its files with what is in them, where each came from, what
loads for it, what was found about it, and what its server wrote down of it. The server is asked at the moment somebody opens
the page, for all of it side by side; what it does not tell in time is named, and the rest is there without it. Nothing is
changed anywhere."""
from __future__ import annotations

import re
from collections import defaultdict

from library_check.rules import LANGUAGE_OF, seconds

from . import arr, copies, insights, look, origins, rooms, sections, stuck, views

PATIENCE = 20   # seconds for all that is asked of the server, side by side
PAGE = 60       # episodes of one answer
TOLD = 100      # and lines of the history, of which the newest come first
WENT = {"better": "replaced", "hand": "deleted", "missing": "missing"}   # what became of a file, by the reason that its server gave


def page(desk, language, server, n, now, season=None, start=0) -> dict:
    """`season` is the one whose episodes are told, sixty at a time from `start` on; without it the first one that has files."""
    shelf, films = desk.shelf, server == "radarr"
    if server not in origins.SERVERS:
        raise shelf.refused("no_page")
    section = sections.OF[server]
    sections.choice(desk, section)
    there, library = shelf.server(server), shelf.books()
    queue, keeper = shelf.queue(now), shelf.keeper
    shelf.torrents(now)   # asked for before the rest, since each part below needs them
    parts = {name: (lambda call=call: there.ask(call), "server_slow", there.label) for name, call in (
        {"one": f"movie/{n}", "history": f"history/movie?movieId={n}"} if films else {"one": f"series/{n}", "files": f"episodefile?seriesId={n}", "episodes": f"episode?seriesId={n}", "history": f"history/series?seriesId={n}"}).items()}
    found, silent = stuck._beside(desk, parts, PATIENCE)
    live, kept = found.get("one") or {}, (library.all if films else library.shows).get(n)
    if live.get("id") != n and not kept:
        away = next((s for s in silent if s["code"] != "server_said"), None)
        raise arr.Silent(away["code"], away["detail"]) if away else shelf.refused("gone")
    about = _about(live, films) if live.get("id") == n else {**_about({}, films), **{k: v for k, v in kept.items() if k in ("title", "year", "language", "min", "genres", "rating", "votes", "cert", "wanted", "slug", "tmdb")}}
    files = [live["movieFile"]] if films and live.get("hasFile") and live.get("movieFile") else found.get("files") or []
    told = {f["id"]: _file(desk, server, n, f, about["language"]) for f in files}
    if films:
        told = {number: {**f, **_length(f["minutes"], about["min"])} for number, f in told.items()} or ({kept["file"]["id"]: _kept(desk, n, kept)} if not live and kept and "file" in kept else {})
    own = [i for i in queue if i["server"] == server and i["of"] == n]
    down = rooms._seen(desk, now, {section})   # what does not stand on the page of the downloads does not stand here, and both tell the same cause
    causes = {r["key"]: g["cause"] for g in down["stuck"] for r in g["rows"]}
    shown = {*causes, *(r["key"] for r in down["active"]), *(key for _, key in down["waiting"])}
    facts = sorted((f for e in found.get("history") or () if (f := origins.fact(e))), key=lambda f: f["id"])
    numbers = {x for x in (*(f["source"]["download"] for f in told.values()), *(f.get("load") for f in facts), *(i["download"].upper() for i in own)) if x}
    rows = keeper._shown([row for number in numbers if (row := keeper.rows.get(number))]) if keeper else []
    groups = [g for g in rooms._copies(desk, now, {section}) if g["of"] == n]
    return {**rooms.about(desk, now), "at": now, "server": server, "section": section, "n": n, "art": f"{server[0]}{n}", **{k: v for k, v in about.items() if k not in ("slug", "tmdb")}, "live": "one" in found, "silent": silent, "unread": [name for name in parts if name not in found],
            "link": views._address(desk, {"server": server, "path": f"/movie/{about['tmdb']}" if films else f"/series/{about['slug']}"}), "plex": library.in_plex(kept) if films and kept else "",
            **({"files": list(told.values())} if films else _episodes(found.get("episodes") or (), told, season, start, about["min"])),
            "torrents": [{k: row[k] for k in ("id", "hash", "name", "site", "private", "guarded", "state", "part", "size", "ratio", "added")} for row in sorted(rows, key=lambda r: -r["added"])],
            "downloads": [{**insights.brief(i), "key": key, "season": i["season"], "state": i["state"], "cause": causes.get(key, ""), "source": insights.source(i, keeper.rows if keeper else {}, desk.origins.book())} for i in own if (key := insights.key_of(i)) in shown],
            "findings": [rooms._words(desk, r, language) for r in rooms._rows(desk, now) if (of := library.of(r["link"]))[0] == server and of[1] and of[1]["id"] == n],
            "threats": desk.threats.of_title(server, set(told), numbers), "copies": [{**{k: g[k] for k in ("key", "season", "episode", "verdict")}, "decided": (shelf.decided["copies"].get(g["key"]) or {}).get("what", "")} for g in groups],
            **_history(desk, server, facts, found.get("episodes") or ()), "transmission": bool(keeper)}


def _about(x, films) -> dict:
    value, votes = look.rating(x)
    return {"title": x.get("title") or "", "year": x.get("year") or 0, "language": (x.get("originalLanguage") or {}).get("name") or "", "min": x.get("runtime") or 0, "genres": (x.get("genres") or [])[:4], "rating": value, "votes": votes, "cert": x.get("certification") or "", "wanted": bool(x.get("monitored")),
            **({"tmdb": x.get("tmdbId")} if films else {"slug": x.get("titleSlug")})}


def _file(desk, server, of, f, language) -> dict:
    """A file as its server tells it, and where it came from. `original`: whether it has the sound of the original, None when
    nobody can tell, and `unnamed` how many of its tracks tell no language."""
    info, size, length, path = f.get("mediaInfo") or {}, f.get("size") or 0, seconds((f.get("mediaInfo") or {}).get("runTime")) or 0, str(f.get("path") or f.get("relativePath") or "")
    tags = [t.strip() for t in str(info.get("audioLanguages") or "").split("/") if t.strip()]
    tracks, spoken, short = info.get("audioStreamCount") or len(tags), insights.spoken({"audio": "/".join(tags)}), stuck._file(server, f)
    unnamed = max(0, tracks - sum(t.lower() in LANGUAGE_OF for t in tags))
    every, picture = size * 8 / length if length else 0, info.get("videoBitrate")
    picture = picture if type(picture) is int and 0 < picture <= 1.05 * every else 0   # without it the data is that of the whole file, with the sound
    return {"file": f["id"], "name": re.split(r"[/\\]", path)[-1], "path": path, "size": size, "sharp": short["sharp"], "quality": short["quality"], "picture": str(info.get("resolution") or ""), "hdr": str(info.get("videoDynamicRangeType") or ""), "video": str(info.get("videoCodec") or ""),
            "data": round((picture or every) / 1e6, 1) or None, "whole": not picture, "sound": {"codec": str(info.get("audioCodec") or ""), "channels": info.get("audioChannels") or None, "tracks": tracks or None}, "spoken": spoken, "unnamed": unnamed,
            "original": copies.speaks({"told": True, "sound": [[name] for name in (*spoken, *[""] * unnamed)]}, language), "subtitles": list(dict.fromkeys(LANGUAGE_OF.get(t.strip().lower(), t.strip()) for t in str(info.get("subtitles") or "").split("/") if t.strip())),
            "minutes": short["minutes"], **_length(None, 0), "added": origins.when(f.get("dateAdded")), "source": desk.origins.of_file(server, f["id"], of, size)}


def _kept(desk, of, film) -> dict:
    """The file of a film as the library was read last, while Radarr is silent. What nobody kept of it is not known."""
    f, language = film["file"], film["language"]
    return {**_file(desk, "radarr", of, {"id": f["id"], "size": f["size"], "dateAdded": f["added"], "quality": {"quality": {"name": f["quality"], "resolution": f["resolution"]}}, "mediaInfo": {"audioLanguages": f["audio"], "videoDynamicRangeType": f["hdr"], "runTime": f"{f['min'] // 60}:{f['min'] % 60:02}:00" if f["min"] else ""}}, language), **_length(f["min"] or None, film["min"])}


def _length(minutes, expected) -> dict:
    """How long it should be, and whether it is: "fits", "short", "long", or "" when one of the two is not known."""
    return {"expected": expected or None, "length": "" if not minutes or not expected else "short" if minutes < expected * (1 - copies.APART) else "long" if minutes > expected * (1 + copies.APART) else "fits"}


def _episodes(rows, files, season, start, usual) -> dict:
    """The seasons with how much there is of each, and the episodes of one of them. A file that holds several episodes is told
    with each, and is as long as all of them together."""
    table, held = defaultdict(list), defaultdict(float)
    for e in sorted(rows, key=lambda e: (e.get("seasonNumber") or 0, e.get("episodeNumber") or 0)):
        table[e.get("seasonNumber") or 0].append(e)
        held[e.get("episodeFileId") or 0] += e.get("runtime") or usual
    seasons = [{"season": n, "episodes": len(some), "have": sum(e.get("episodeFileId") in files for e in some), "files": len(here := {e["episodeFileId"] for e in some if e.get("episodeFileId") in files}), "size": sum(files[f]["size"] for f in here)} for n, some in table.items()]
    season = season if season in table else next((s["season"] for s in sorted(seasons, key=lambda s: (not s["files"], not s["season"], s["season"]))), None)
    some = table.get(season, [])
    start = start if 0 <= start < len(some) else 0

    def told(e):
        f = files.get(e.get("episodeFileId"))
        return {"n": e["id"], "season": season, "episode": e.get("episodeNumber") or 0, "name": origins.words(e.get("title")), "aired": str(e.get("airDate") or "")[:10], "wanted": bool(e.get("monitored")), "file": {**f, **_length(f["minutes"], held[f["file"]])} if f else None}
    return {"seasons": sorted(seasons, key=lambda s: (not s["season"], s["season"])), "season": season, "start": start, "count": len(some), "episodes": [told(e) for e in some[start:start + PAGE]]}


def _history(desk, server, facts, episodes) -> dict:
    """What came, what was replaced and what was deleted, the newest first. A whole season that came at once is one line.
    Nothing but what `origins.fact` takes out of an entry gets here: an entry has the key of an account in it. One that tells
    of a file that left names no download, so that is looked for in what was there before it, and by its name."""
    keeper, book, asked, out, held = desk.torrents, desk.origins.book(), {f["load"]: f for f in facts if f["what"] == "asked"}, {}, {}
    veiled = desk.origins.veiled(server, {f["load"] for f in facts if f.get("load")})
    secret = {f["name"] for f in facts if f["what"] == "came" and f["load"] in veiled and f.get("name")}
    places = {e["id"]: (e.get("seasonNumber") or 0, e.get("episodeNumber") or 0) for e in episodes}
    for f in facts:
        if f["what"] not in ("came", "left"):
            continue
        what, load = "came" if f["what"] == "came" else WENT.get(f["why"], "gone"), f.get("load") or ""
        if f["what"] == "came":
            held[f["piece"]], away = load, load in veiled
        else:
            away = held.pop(f["piece"], "") in veiled or re.sub(r"\.\w{2,4}$", "", f["name"]) in secret
        key = what, load or f["name"], "" if load else f["at"] // 600
        if key not in out:
            first, row = asked.get(load) or {}, keeper.rows.get(load) if load and keeper.ready() else None
            line = book.line() if away or not load else book.line(server, load, row, first.get("site") or first.get("by", ""), first.get("kind", ""), f["name"])
            line["page"] = line["page"] or ("" if away else first.get("page", ""))
            out[key] = {"what": what, "name": "" if away else f["name"], "pieces": set(), "source": {**line, "why": "veiled" if away else "" if what != "came" else line["why"] if load else "by_hand"}}
        out[key]["at"] = max(f["at"], out[key].get("at", 0))
        out[key]["pieces"].update([places[f["piece"]]] if f.get("piece") in places else [])
    rows = sorted(out.values(), key=lambda r: -r["at"])
    return {"history": [{**r, "pieces": [f"S{s:02}E{e:02}" for s, e in sorted(r["pieces"])]} for r in rows[:TOLD]], "history_count": len(rows)}
