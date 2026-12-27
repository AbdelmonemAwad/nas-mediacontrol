# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the pages about the library show: the plan of the day, the repairs, the series of films, the downloads, an
evening and the space. Calculated in insights.py from what shelf.py keeps, and put into one language here."""
from __future__ import annotations

from . import arr, insights, judge, views

# The shelf asks the desk for addresses and keys while others wait for it, so nothing here asks the shelf while it holds
# the lock of the desk: each would wait for the other for ever.
LISTED = 200   # so many rows of one group of downloads are sent


def _rows(desk, now) -> list:
    """The open findings of every tool that is in use, each with the name of its tool, without those about a file that
    has been replaced since."""
    with desk.lock:
        rows = [{**r, "tool": name} for name in desk.tools if desk.own(name)["on"] for r in desk.shown(desk.findings, name, now, instead=[])]
    library = desk.shelf.books()
    return [r for r in rows if insights.stands(library, r)]


def _made(desk):
    with desk.lock:
        return max(filter(None, (desk.shown(desk.result, n, instead={}).get("taken") for n in desk.tools)), default=None)


def _come(desk, queue, sharper=False):
    return desk.shelf.once("sharper" if sharper else "come", lambda: insights.come(desk.shelf.books(), queue, desk.shelf.without("hidden"), sharper))


def _sagas(desk):
    return desk.shelf.once("sagas", lambda: insights.sagas(desk.shelf.books(), {int(k) for k in desk.shelf.without("parts")}))


def _down(desk, now):
    shelf = desk.shelf
    shelf.queue(now)
    shelf.torrents(now)   # both are asked for first: how often they changed is a part of the version
    library, begun, keeper = shelf.books(), shelf.under_way(), shelf.keeper
    of = [library.of(r["link"]) for r in _rows(desk, now) if r["level"] == "high"]
    faulty = {one["id"] for server, one in of if one and server == "radarr"}
    return shelf.once("down", lambda: insights.downloads(shelf.books(), shelf.rows, shelf.without("hidden"), begun, faulty, shelf.torrents(now)), keeper and keeper.seen, *begun.items(), *sorted(faulty))


def hide(desk, cause, now):
    """Every download that waits for the same reason, also those the page has no room for."""
    desk.shelf.hide(next((g["rows"] for g in _down(desk, now)["stuck"] if g["cause"] == cause), ()), now)


def _loved(desk):
    return desk.shelf.once("loved", lambda: insights.loved(desk.shelf.books(), desk.shelf.without("fine")))


def _space(desk, queue, now):
    limit = desk.settings["limit"]
    return desk.shelf.once("space", lambda: insights.space(desk.shelf.books(), queue, now, limit), limit)


def _words(desk, row, language) -> dict:
    """A finding in one language, without what only the desk needs."""
    out = {k: v for k, v in row.items() if k not in ("link", "file", "title", "where", "notes")}
    return {**out, "title": judge.in_language(row["title"], language), "where": judge.in_language(row["where"], language), "file": judge.in_language(row["file"], language), "link": views._address(desk, row["link"]),
            "notes": [{"name": judge.in_language(n["name"], language), "text": judge.in_language(n["text"], language), "code": n["code"]} for n in row["notes"]]}


def about(desk, now) -> dict:
    """What every page of the library says of itself: from when it is, whether it is being read, and who is silent."""
    shelf = desk.shelf
    return {"taken": shelf.books().taken or None, "reading": bool(shelf.process), "said": shelf.said, "silent": shelf.silent, "servers": [s for s in ("radarr", "sonarr", "lidarr", "plex") if desk.has(s)],
            "bin": shelf.books().table.get("bin", True)}


def frame(desk, now) -> dict:
    """The numbers beside the names of the pages, and the disk below them."""
    shelf = desk.shelf
    disk = next(iter(shelf.books().table.get("disks") or ()), None)
    down, series = _down(desk, now), _sagas(desk)
    return {"fix": sum(r["level"] == "high" for r in _rows(desk, now)), "sagas": len(series["one"]) + len(series["more"]), "down": sum(g["count"] for g in down["stuck"]), "disk": disk, "limit": desk.settings["limit"], "log": desk.records.unread()}


def today(desk, language, now) -> dict:
    shelf = desk.shelf
    library, queue, made = shelf.books(), shelf.queue(now), _made(desk)
    fixes = insights.repairs(library, [r for r in _rows(desk, now) if r["level"] == "high"], _come(desk, queue))
    series, poor, down, space = _sagas(desk), _loved(desk), _down(desk, now), _space(desk, queue, now)
    plan = [{**p, "notes": [{"name": judge.in_language(n["name"], language), "text": judge.in_language(n["text"], language), "code": n["code"]} for n in p.get("notes", ())]} for p in insights.plan(library, fixes, series, poor, _come(desk, queue, sharper=True))]
    arrived = [r for g in down["stuck"] for r in g["rows"] if r["art"]]
    lanes = {"fix": {"count": len(fixes), "kinds": {k: sum(r["kind"] == k for r in fixes) for k in ("dub_only", "short")}, "art": _faces(r["art"] for r in fixes if r["about"] and not (r["come"] or {}).get("here"))},
             "part": {"count": len(series["one"]), "art": _faces(next(p["art"] for p in s["parts"] if p["state"] == "here") for s in series["one"])},
             "poor": {"count": len(poor), "art": _faces(f"r{f['id']}" for f in poor)}, "stuck": {"count": sum(g["count"] for g in down["stuck"]), "art": _faces(r["art"] for r in arrived)}}
    out = {**about(desk, now), **frame(desk, now)}
    with desk.lock:
        return {**out, "plan": plan, "lanes": lanes, "recent": insights.newest(library), "night": night(desk, language), "kinds": space["kinds"], "made": made, "clock": desk.local(now).strftime("%H:%M"),
                "troubles": [{"id": n, "name": views.addons.say(desk.tools[n], desk.tools[n]["name"], language), "state": desk.state["runs"][n][0]["state"]} for n in desk.troubles()], "notes": desk.notes + list(desk.unread.values())}


def _faces(art, many=4) -> list:
    return [a for a, _ in zip(dict.fromkeys(filter(None, art)), range(many))]


def night(desk, language) -> list:
    """What works by itself, with its time and how long it took last. A tool that has its own clock is told by its last run."""
    out = []
    for name, tool in desk.tools.items():
        own, runs = desk.own(name), desk.state["runs"].get(name, ())
        done = next((r for r in runs if r["started"] and r["ended"] and r["state"] in views.GOOD), None)
        itself = next((r for r in runs if r["by"] == "itself" and r["started"]), None)
        time = own["schedule"]["time"] if own["schedule"]["on"] and tool["actions"] else desk.local(itself["started"]).strftime("%H:%M") if itself else ""
        if own["on"] and time:
            out.append({"id": name, "name": views.addons.say(tool, tool["name"], language), "time": time, "length": round(done["ended"] - done["started"]) if done else None, "state": runs[0]["state"] if runs else "new"})
    return sorted(out, key=lambda j: j["time"])


def repair(desk, language, now, levels, aside=False, poor=False) -> dict:
    """The findings with their films. Everything that was left out, of any page, is one list, so that each can be taken back."""
    shelf = desk.shelf
    rows, queue = _rows(desk, now), shelf.queue(now)
    out = {**about(desk, now), "made": _made(desk), "counts": {level: sum(r["level"] == level for r in rows) for level in judge.LEVELS}}
    with desk.lock:
        given = views.findings(desk, language, now, aside=True)["rows"]
    kept = [{"what": what, "key": key, "title": one["title"], "at": one["at"]} for what in ("fine", "parts", "hidden") for key, one in shelf.decided[what].items()]
    loved = _loved(desk)
    out["counts"].update(aside=len(given) + len(kept), poor=len(loved))
    if poor:
        sharper = _come(desk, queue, sharper=True)
        return {**out, "rows": [], "poor": [insights.poor(shelf.books(), f, sharper) for f in loved]}
    if aside:
        return {**out, "rows": [], "aside": sorted([*({"what": "finding", **r} for r in given), *kept], key=lambda r: -r["at"])}
    found = insights.repairs(shelf.books(), [r for r in rows if r["level"] in levels], _come(desk, queue))
    library = shelf.books()
    with desk.lock:
        fresh = {name: desk.shown(desk.fresh, name, instead=set()) for name in {r["tool"] for r in found}}
        return {**out, "rows": [{**_words(desk, r, language), "new": desk.mark(r) in fresh[r["tool"]], "plex": library.in_plex(library.all[r["of"]]) if r["server"] == "radarr" and r["of"] in library.all else ""} for r in found]}


def sagas(desk, kind, now) -> dict:
    found = _sagas(desk)
    return {**about(desk, now), "counts": {k: len(v) for k, v in found.items()}, "rows": found.get(kind, [])}


def downloads(desk, now, site="") -> dict:
    """`site` leaves only what came from there, and the numbers are those of what is left; the sites themselves stay."""
    shelf = desk.shelf
    found, keeper = _down(desk, now), shelf.keeper
    stuck = insights.of_site(found["stuck"], site) if site else found["stuck"]
    pages = {s: (desk.settings["servers"][s]["page"] or desk.settings["servers"][s]["url"]) + "/activity/queue" for s in arr.NAMES if desk.has(s)}
    out = {**about(desk, now), "active": found["active"][:60], "waits": found["waits"], "sites": found["sites"], "transmission": bool(keeper), "stuck": [{**g, "rows": g["rows"][:LISTED]} for g in stuck], "pages": pages,
           "failed": sorted((j for j in shelf.jobs() if j["state"] in ("failed", "odd") and not j["read"]), key=lambda j: -j["at"])[:40]}
    return {**out, "silent": {**out["silent"], "transmission": keeper.silent}} if keeper and keeper.silent else out


def tonight(desk, now, minutes, mood, family, unseen) -> dict:
    library = desk.shelf.books()
    found = insights.evening(library, minutes, mood, family, unseen)
    return {**about(desk, now), "count": len(found), "plex": bool(library.table.get("plex", {}).get("films")), "clock": desk.local(now).strftime("%H:%M"), "rows": [{**insights.card(f), "plex": library.in_plex(f), "seen": library.seen(f)} for f in found[:240]]}


def space(desk, now) -> dict:
    return {**about(desk, now), **_space(desk, desk.shelf.queue(now), now)}
