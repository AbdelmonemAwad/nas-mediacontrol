# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the pages about the library show: the plan of the day, the repairs, the series of films, the downloads, an
evening and the space. Calculated in insights.py from what shelf.py keeps, and put into one language here. What belongs
to a section that is switched off is left out here and nowhere before: whatever protects the library has to know all of it."""
from __future__ import annotations

from itertools import zip_longest

from . import arr, insights, judge, sections, views

# The shelf asks the desk for addresses and keys while others wait for it, so nothing here asks the shelf while it holds
# the lock of the desk: each would wait for the other for ever.
LISTED = 200   # so many rows of one group of downloads are sent
PAGE = 60      # films or series of one answer
DOUBTED = {"short", "unreadable", "before_release"}   # a film with such a finding may break off, or be another one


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
    library, begun, keeper, vain = shelf.books(), shelf.under_way(), shelf.keeper, shelf.in_vain()
    of = [library.of(r["link"]) for r in _rows(desk, now) if r["level"] == "high"]
    faulty = {one["id"] for server, one in of if one and server == "radarr"}
    return shelf.once("down", lambda: insights.downloads(shelf.books(), shelf.rows, shelf.without("hidden"), begun, faulty, shelf.torrents(now), set(shelf.unpacked), vain), keeper and keeper.seen, *begun.items(), *sorted(faulty), *sorted(shelf.unpacked), *sorted(vain))


def _seen(desk, now, of) -> dict:
    """The downloads as a page may show them: those of these sections, without those whose torrent somebody chose to leave out."""
    found, keeper = _down(desk, now), desk.shelf.keeper
    veiled = keeper.veiled(now) if keeper else ()
    return insights.only(found, lambda server, key: sections.OF.get(server, "") in of and key.partition(":")[2].upper() not in veiled)


def _spare(desk) -> str:
    """Where a finding stands that nobody can assign: with the first of the sections that is shown and has its program, so that
    it is not lost on a page that only asks for one."""
    shown = [s for s in ("films", "series") if sections.shown(desk, s)]
    return next((s for s in shown if desk.has(sections.SERVER[s])), shown[0] if shown else "")


def _part(desk, row) -> str:
    """The section whose page has this finding."""
    return sections.of_row(row, desk.tools[row["tool"]].get("ignore")) or _spare(desk)


def hide(desk, cause, now, section=""):
    """Every download that waits for the same reason, also those the page has no room for, and none that it does not show."""
    desk.shelf.hide(next((g["rows"] for g in _seen(desk, now, sections.choice(desk, section))["stuck"] if g["cause"] == cause), ()), now)


def _loved(desk):
    return desk.shelf.once("loved", lambda: insights.loved(desk.shelf.books(), desk.shelf.without("fine")))


def _space(desk, queue, now, of):
    limit = desk.settings["limit"]
    return desk.shelf.once(f"space {' '.join(sorted(of))}", lambda: insights.space(desk.shelf.books(), queue, now, limit, of), limit)


def _words(desk, row, language) -> dict:
    """A finding in one language, without what only the desk needs."""
    out = {k: v for k, v in row.items() if k not in ("link", "file", "title", "where", "notes")}
    return {**out, "title": judge.in_language(row["title"], language), "where": judge.in_language(row["where"], language), "file": judge.in_language(row["file"], language), "link": views._address(desk, row["link"]),
            "notes": [{"name": judge.in_language(n["name"], language), "text": judge.in_language(n["text"], language), "code": n["code"]} for n in row["notes"]]}


def about(desk, now) -> dict:
    """What every page of the library says of itself: from when it is, whether it is being read and how far that is, who is
    silent, and which sections are switched off although there is something in them."""
    shelf = desk.shelf
    return {"taken": shelf.books().taken or None, "reading": bool(shelf.process), "far": shelf.far if shelf.process else {}, "said": shelf.said, "silent": {s: code for s, code in shelf.silent.items() if sections.holds(desk, s)}, "unheard": [s for s in arr.NAMES if desk.has(s) and sections.holds(desk, s) and s not in shelf.heard], "servers": [s for s in ("radarr", "sonarr", "lidarr", "plex") if desk.has(s)],
            "bin": shelf.books().table.get("bin", True), "hidden": sections.hidden(desk)}


def frame(desk, now) -> dict:
    """The numbers beside the names of the pages, and the disk below them."""
    shelf = desk.shelf
    disk = next(iter(shelf.books().table.get("disks") or ()), None)
    of, off, series = sections.choice(desk), sections.off(desk), _sagas(desk)
    fix, down = [part for part in (_part(desk, r) for r in _rows(desk, now) if r["level"] == "high") if part in of], [sections.OF[r["server"]] for g in _seen(desk, now, of)["stuck"] for r in g["rows"]]
    return {"fix": len(fix), "fix_of": {s: fix.count(s) for s in ("films", "series") if s in of and (s in fix or desk.has(sections.SERVER[s]))}, "sagas": len(series["one"]) + len(series["more"]) if "films" in of else 0, "down": len(down), "down_of": {s: down.count(s) for s in ("films", "series", "music") if s in of},
            **desk.threats.numbers(), "disk": disk, "limit": desk.settings["limit"], "log": desk.records.ongoing(), "log_new": desk.records.unread(off), "sections": sections.chosen(desk), "hidden": sections.hidden(desk)}


def today(desk, language, now, section="") -> dict:
    """The plan of the day is made of the whole library and kept so. A step of a section that is switched off is only not
    told, and is there again with its section."""
    of, shelf = sections.choice(desk, section), desk.shelf
    library, queue, made = shelf.books(), shelf.queue(now), _made(desk)
    fixes = insights.repairs(library, [r for r in _rows(desk, now) if r["level"] == "high"], _come(desk, queue))
    series, poor, down, space = _sagas(desk), _loved(desk), _seen(desk, now, of), _space(desk, queue, now, of)
    plan = [{**p, "notes": [{"name": judge.in_language(n["name"], language), "text": judge.in_language(n["text"], language), "code": n["code"]} for n in p.get("notes", ())]} for p in _plan(desk, now, queue, insights.choices(library, fixes, series, poor, _come(desk, queue, sharper=True))) if sections.OF.get(p.get("server", "radarr")) in of]   # a part of a series of films has no server of its own
    fixes, series, poor = [r for r in fixes if _part(desk, r) in of], series["one"] if "films" in of else [], poor if "films" in of else []
    lanes = {"fix": {"count": len(fixes), "kinds": {k: sum(r["kind"] == k for r in fixes) for k in ("dub_only", "short", "gap")},
                     "faces": _faces({"art": r["art"], "title": r["about"]["title"], "kind": r["kind"], "part": round(100 * r["length"] / r["about"]["min"]) if r["kind"] == "short" and r["length"] and r["about"].get("min") else None} for r in fixes if r["about"] and not (r["come"] or {}).get("here"))},
             "part": {"count": len(series), "faces": _gap(series)}, "poor": {"count": len(poor), "faces": _faces({"art": f"r{f['id']}", "title": f["title"], "sharp": insights.sharp(f["file"])} for f in poor)},
             "stuck": {"count": sum(g["count"] for g in down["stuck"]), "better": sum(g["count"] for g in down["stuck"] if g["cause"] == "better"), "faces": _faces({"art": r["art"], "title": r["title"], "cause": g["cause"]} for turn in zip_longest(*(g["rows"] for g in down["stuck"])) for g, r in zip(down["stuck"], turn) if r)}}   # of each cause one, before there are two of any
    out = {**about(desk, now), **frame(desk, now)}
    with desk.lock:
        return {**out, "plan": plan, "lanes": lanes, "recent": insights.newest(library) if "films" in of else [], "night": night(desk, language, now), "kinds": space["kinds"], **({"music": space["music"]} if "music" in space else {}), "other": (space["disk"] or {}).get("other", 0), "made": made, "clock": desk.local(now).strftime("%H:%M"),
                "troubles": [{"id": n, "name": views.addons.say(desk.tools[n], desk.tools[n]["name"], language), "state": desk.state["runs"][n][0]["state"]} for n in desk.troubles()], "notes": desk.notes + list(desk.unread.values())}


def _faces(rows, many=4) -> list:
    """The first few that have a picture, each picture once, with what is to be seen of them."""
    out = {}
    for row in rows:
        if row["art"] and row["art"] not in out:
            out[row["art"]] = row
            if len(out) == many:
                break
    return list(out.values())


def _gap(sagas, many=4) -> list:
    """Of the best loved series the parts around the one that is missing, each with its place in it."""
    parts = [{"art": p["art"], "title": p["title"], "state": p["state"], "n": n} for n, p in enumerate((sagas[0]["parts"] if sagas else ()), 1) if p["state"] != "soon"]
    at = next((i for i, p in enumerate(parts) if p["state"] == "missing"), 0)
    start = max(0, min(at - many + 2, len(parts) - many))
    return parts[start:start + many]


def day_of(desk, now) -> str:
    return desk.local(now).strftime("%Y-%m-%d")


def _plan(desk, now, queue, choices) -> list:
    """The steps of this day, each with the word for how it was settled, or "" for one that is still to be done."""
    shelf = desk.shelf
    library = shelf.books()
    if not library.taken:
        return []
    day = day_of(desk, now)
    sure = queue is shelf.rows and "radarr" not in shelf.silent and day_of(desk, shelf.told_at) == day   # what came in the night is known, and `choices` are made of it
    coming, fine, parts, begun = {**_come(desk, shelf.rows), **_come(desk, shelf.rows, sharper=True)}, shelf.without("fine"), shelf.without("parts"), shelf.under_way()

    def how(step):
        if step["kind"] == "part":
            f, tmdb = library.by_tmdb.get(step["part"]["tmdb"]) or {}, str(step["part"]["tmdb"])
            return "here" if "file" in f else "unwanted" if tmdb in parts else "asked" if f.get("wanted") else ""
        f = library.all.get(step["of"]) or {}
        if "file" in f and f["file"]["id"] != step["file"]:
            return "replaced"
        with desk.lock:
            left = "tool" in step and str(step["id"]) in desk.shown(desk.aside, step["tool"], now, instead={}).get(step["group"], {})
        if str(step["of"]) in fine or left:
            return "fine" if str(step["of"]) in fine else "aside"
        if step["of"] in coming:
            return "" if coming[step["of"]]["here"] else "coming"
        waited = step.get("come") or step["done"] == "coming"   # it is in a queue, and nobody can see that just now
        return None if waited and not sure or step.get("tool") in desk.unread else ""
    return [{**s, "busy": bool(s.get("come")) and begun.get((s["come"]["server"], s["come"]["n"]), ("", None))[0]} for s in shelf.steps(day, choices, how, sure)]


def night(desk, language, now) -> list:
    """What works by itself: when, how long it usually takes, and how it went within the last day. A tool that has its own
    clock is told by its last run."""
    out = []
    for name, tool in desk.tools.items():
        own, runs = desk.own(name), desk.state["runs"].get(name, ())
        planned = own["schedule"]["on"] and tool["actions"]
        same = [r for r in runs if (r["action"] == own["schedule"]["action"] if planned else r["by"] == "itself")]   # to set it up, or to try it, takes another time
        done = next((r for r in same if r["started"] and r["ended"] and r["state"] in views.GOOD), None)
        itself = next((r for r in runs if r["by"] == "itself" and r["started"]), None)
        time = own["schedule"]["time"] if planned else desk.local(itself["started"]).strftime("%H:%M") if itself else ""
        if own["on"] and time:
            last = next((r for r in (desk.state["running"].get(name), *runs) if r and r["by"] in ("plan", "itself") and (r["ended"] or now) > now - 86400), None)
            before = desk.local(now if desk.local(now).strftime("%H:%M") >= time else now - 86400)   # the day on which this time was last passed
            out.append({"id": name, "name": views.addons.say(tool, tool["name"], language), "time": time, "due": not planned or before.weekday() in own["schedule"]["days"], "length": round(done["ended"] - done["started"]) if done else None, "state": runs[0]["state"] if runs else "new",
                        "usual": views.usual(same), "last": last and _went(desk, name, last, time, language)})
    return sorted(out, key=lambda j: j["time"])


def _went(desk, name, run, time, language) -> dict:
    """One that never began is told at the `time` it was planned for: nobody noticed it before the desk was there again."""
    code, detail = desk._reason(run) if run["ended"] else ("", "")
    return {"state": run["state"], "good": run["state"] in views.GOOD, "start": desk.local(run["started"]).strftime("%H:%M") if run["started"] else time, "seconds": round((run["ended"] or desk.clock()) - run["started"]) if run["started"] else None, "ended": run["ended"], "code": code, "detail": detail,
            "deed": desk.records.of_run(run["id"]), "facts": [{"label": views.addons.say(desk.tools[name], k, language), "value": v} for k, v in list((run.get("facts") or {}).items())[:2]]}


def _decided(what, key) -> str:
    """The section of something that was decided. A download is known by its server, and the rest is about films."""
    return sections.OF.get(key.partition(":")[0], "") if what == "hidden" else "films"


def repair(desk, language, now, levels, aside=False, poor=False, section="") -> dict:
    """The findings with their films. Everything that was left out, of any page, is one list, so that each can be taken back."""
    of, shelf = sections.choice(desk, section), desk.shelf
    rows, queue = [r for r in _rows(desk, now) if _part(desk, r) in of], shelf.queue(now)
    out = {**about(desk, now), "made": _made(desk), "counts": {level: sum(r["level"] == level for r in rows) for level in judge.LEVELS}}
    with desk.lock:
        given = [r for r in views.findings(desk, language, now, aside=True)["rows"] if (r["section"] or _spare(desk)) in of]
    kept = [{"what": what, "key": key, "title": one["title"], "at": one["at"]} for what in ("fine", "parts", "hidden") for key, one in shelf.decided[what].items() if _decided(what, key) in of]
    loved = _loved(desk) if "films" in of else []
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
    found = _sagas(desk) if sections.shown(desk, "films") else {"one": [], "more": [], "complete": []}
    return {**about(desk, now), "counts": {k: len(v) for k, v in found.items()}, "rows": found.get(kind, [])}


def downloads(desk, now, site="", section="") -> dict:
    """`site` leaves only what came from there, and the numbers are those of what is left; the sites themselves stay, as far
    as the section has something from them."""
    of, shelf = sections.choice(desk, section), desk.shelf
    found, keeper = _seen(desk, now, of), shelf.keeper
    stuck = insights.of_site(found["stuck"], site) if site else found["stuck"]
    pages = {s: (desk.settings["servers"][s]["page"] or desk.settings["servers"][s]["url"]) + "/activity/queue" for s in arr.NAMES if desk.has(s) and sections.OF[s] in of}
    out = {**about(desk, now), "active": found["active"][:60], "waits": found["waits"] + len(found["active"][60:]), "sites": found["sites"], "transmission": bool(keeper), "speeds": keeper.speeds() if keeper else None, "stuck": [{**g, "rows": g["rows"][:LISTED]} for g in stuck], "pages": pages, "aside": sum(_decided("hidden", key) in of for key in shelf.decided["hidden"]),
           "failed": sorted((j for j in shelf.jobs() if j["state"] in ("failed", "odd") and not j["read"] and sections.OF.get(j["server"], "") in of), key=lambda j: -j["at"])[:40]}
    marks = desk.threats.marks()

    def marked(rows):   # put on here, since what is found there changes without the library and the queue
        return [{**r, "threat": marks.get(r["key"].partition(":")[2].upper()) or marks.get(r["key"], "")} for r in rows]
    out = {**out, "active": marked(out["active"]), "stuck": [{**g, "rows": marked(g["rows"])} for g in out["stuck"]]}
    return {**out, "silent": {**out["silent"], "transmission": keeper.silent}} if keeper and keeper.silent else out


def tonight(desk, now, minutes, mood, family, unseen) -> dict:
    if not sections.shown(desk, "films"):
        return {**about(desk, now), "count": 0, "plex": False, "clock": desk.local(now).strftime("%H:%M"), "rows": []}
    library = desk.shelf.books()
    faulty = {r["of"] for r in insights.repairs(library, _rows(desk, now), {}) if r["server"] == "radarr" and (r["level"] == "high" and r["kind"] != "dub_only" or DOUBTED & {n["code"] for n in r["notes"]})}
    found = insights.evening(library, minutes, mood, family, unseen, faulty)
    return {**about(desk, now), "count": len(found), "plex": bool(library.table.get("plex", {}).get("films")), "clock": desk.local(now).strftime("%H:%M"), "rows": [{**insights.card(f), "plex": library.in_plex(f), "seen": library.seen(f)} for f in found[:240]]}


def space(desk, now, section="") -> dict:
    return {**about(desk, now), **_space(desk, desk.shelf.queue(now), now, sections.choice(desk, section))}


ORDER = {"title": lambda r: r["plain"], "newest": lambda r: (r["came"], r["plain"]), "largest": lambda r: (r["size"], r["plain"]), "rating": lambda r: (r["rating"], r["votes"])}


def _titles(desk, section) -> list:
    """What the list of a section is searched and put in order by, made once for each reading of the library: a large one has
    many thousand titles."""
    library = desk.shelf.books()

    def row(one, came, size, kind):
        return {"one": one, "plain": insights.plain(one["title"]), "words": f"{insights.plain(one['title'])} {one['year']}", "came": came, "size": size, "rating": one["rating"], "votes": one["votes"], "kind": kind}
    if section == "films":
        return [row(f, f["file"]["added"], f["file"]["size"], s if (s := insights.sharp(f["file"])) in ("4K", "1080p") else "less") for f in library.films]
    return [row(s, max(s["days"], default=""), s["size"], "4K" if s["large"] else "less") for s in library.series.values()]


def titles(desk, now, section="", words="", sort="title", quality="", start=0) -> dict:
    """The films or the series that have files, sixty at a time. `quality` is 4K, 1080p or less; of a series it is 4K when an
    episode is, and less when none is. When something came for a series is known for the last months only."""
    section = section or _spare(desk) or "films"
    sections.choice(desk, section)
    if section not in ("films", "series"):   # music has the board of its program, and the other videos are asked for live
        raise desk.shelf.refused("no_page")
    library, wanted, sort = desk.shelf.books(), insights.plain(words).split(), sort if sort in ORDER else "title"
    every = desk.shelf.once(f"titles {section}", lambda: _titles(desk, section))
    fits = [r for r in every if all(w in r["words"] for w in wanted)]
    counts = {k: sum(r["kind"] == k for r in fits) for k in (("4K", "1080p", "less") if section == "films" else ("4K", "less"))}
    sizes = {k: sum(r["size"] for r in fits if r["kind"] == k) for k in counts}
    fits = sorted((r for r in fits if not quality or r["kind"] == quality), key=ORDER[sort], reverse=sort != "title")
    start = start if 0 <= start < len(fits) else 0

    def told(r):
        one, size = r["one"], r["size"]
        if section == "films":
            return {**insights.card(one), "quality": one["file"]["quality"], "added": r["came"], "plex": library.in_plex(one), "seen": library.seen(one), "link": views._address(desk, {"server": "radarr", "path": f"/movie/{one['tmdb']}"})}
        return {**insights.small(one), "files": one["files"], "size": size, "large": one["large"], "large_size": one["large_size"], "share": round(100 * one["large"] / one["files"]) if one["files"] else 0, "last": r["came"],
                "link": views._address(desk, {"server": "sonarr", "path": f"/series/{one['slug']}"})}
    return {**about(desk, now), "section": section, "all": len(every), "count": len(fits), "size": sum(r["size"] for r in fits), "start": start, "qualities": counts, "sizes": sizes, "rows": [told(r) for r in fits[start:start + PAGE]]}


def holds(desk) -> dict:
    """How much is in each section, for the settings, as far as it is known. Nothing is asked for that: what is in Plex only,
    and the music while it is switched off, is not."""
    library = desk.shelf.books()
    return {"films": {"count": len(library.films), "size": sum(f["file"]["size"] for f in library.films)} if desk.has("radarr") and library.taken else None,
            "series": {"count": len(library.series), "size": sum(s["size"] for s in library.series.values())} if desk.has("sonarr") and library.taken else None,
            "music": {"count": library.music["artists"], "size": library.music["size"]} if desk.has("lidarr") and library.music else None, "other": None}
