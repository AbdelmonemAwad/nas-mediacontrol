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

import re
from itertools import zip_longest

from . import arr, insights, judge, sections, views
from .copies import VERDICTS, data, heard, lines, sharp, speaks
from .origins import LEAST, OPEN, SERVERS

# The shelf asks the desk for addresses and keys while others wait for it, so nothing here asks the shelf while it holds
# the lock of the desk: each would wait for the other for ever.
LISTED = 200   # so many rows of one group of downloads are sent
PAGE = 60      # films or series of one answer
BESIDE = 30    # and so many that there is more than one copy of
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
    library, begun, keeper, vain, origins = shelf.books(), shelf.under_way(), shelf.keeper, shelf.in_vain(), desk.origins.book()
    of = [library.of(r["link"]) for r in _rows(desk, now) if r["level"] == "high"]
    faulty = {one["id"] for server, one in of if one and server == "radarr"}
    return shelf.once("down", lambda: insights.downloads(shelf.books(), shelf.rows, shelf.without("hidden"), begun, faulty, shelf.torrents(now), set(shelf.unpacked), vain, origins), desk.origins.version(), keeper and keeper.seen, *begun.items(), *sorted(faulty), *sorted(shelf.unpacked), *sorted(vain))


def _seen(desk, now, of) -> dict:
    """The downloads as a page may show them: those of these sections, without those whose torrent somebody chose to leave out."""
    return insights.only(_down(desk, now), lambda server, key: sections.OF.get(server, "") in of and not desk.origins.veiled(server, [key.partition(":")[2].upper()]))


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
    silent, and which sections are switched off although there is something in them. How many series there are, or how many
    titles with more than one copy, is not told while one of the sections they are counted in is switched off."""
    shelf, off = desk.shelf, sections.off(desk)
    far = {k: v for k, v in shelf.far.items() if k == "at" or not off & {"series": {"series"}, "plex": {"films", "series"}}.get(shelf.far.get("at"), set())}
    return {"taken": shelf.books().taken or None, "reading": bool(shelf.process), "far": far if shelf.process else {}, "said": shelf.said, "silent": {s: code for s, code in shelf.silent.items() if sections.holds(desk, s)}, "unheard": [s for s in arr.NAMES if desk.has(s) and sections.holds(desk, s) and s not in shelf.heard], "servers": [s for s in ("radarr", "sonarr", "lidarr", "plex") if desk.has(s)],
            "bin": shelf.books().table.get("bin", True), "hidden": sections.hidden(desk)}


def _copies(desk, now, of) -> list:
    """What there is more than one copy of in these sections, each with its verdict. A torrent has to be known for that, and
    what the last check could not read counts as damaged."""
    if not desk.has("plex") or not {"films", "series"} & of:
        return []
    faulty = frozenset((server, int(r["id"])) for r in _rows(desk, now) if r["group"] in ("film_files", "files") and str(r["id"]).isdigit() and "unreadable" in [n["code"] for n in r["notes"]] and (server := (r["link"] or {}).get("server")))
    return [g for g in desk.copies.judged(faulty) if g["section"] in of]


def _open(desk, groups) -> list:
    """Those that wait for a look: not what somebody decided about already, and not one file with two names."""
    decided = desk.shelf.decided["copies"]
    return [g for g in groups if g["verdict"] != "same" and g["key"] not in decided]


def _spare_copies(groups) -> dict:
    """What would be free without the superfluous ones, and of how many of them nobody knows that. A file with two episodes
    stands with each of them, and is one file; and while one of the two needs it, it is not counted at all."""
    marks = [((v["path"], v["size"]), v["mark"], v["frees"]) for g in groups for v in g["rows"]]
    extra = {file: frees for file, mark, frees in marks if mark == "extra"}
    for file, mark, _ in marks:
        if mark not in ("extra", "same"):
            extra.pop(file, None)
    return {"count": len(extra), "size": sum(filter(None, extra.values())), "unknown": sum(x is None for x in extra.values())}


def frame(desk, now) -> dict:
    """The numbers beside the names of the pages, and the disk below them."""
    shelf = desk.shelf
    disk = next(iter(shelf.books().table.get("disks") or ()), None)
    of, off, series = sections.choice(desk), sections.off(desk), _sagas(desk)
    fix, down = [part for part in (_part(desk, r) for r in _rows(desk, now) if r["level"] == "high") if part in of], [sections.OF[r["server"]] for g in _seen(desk, now, of)["stuck"] for r in g["rows"]]
    twice = [g["section"] for g in _open(desk, _copies(desk, now, of))]
    return {"copies_of": {s: twice.count(s) for s in ("films", "series") if s in of and desk.has("plex")}, "fix": len(fix), "fix_of": {s: fix.count(s) for s in ("films", "series") if s in of and (s in fix or desk.has(sections.SERVER[s]))}, "sagas": len(series["one"]) + len(series["more"]) if "films" in of else 0, "down": len(down), "down_of": {s: down.count(s) for s in ("films", "series", "music") if s in of},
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
    out, twice = {**about(desk, now), **frame(desk, now)}, _open(desk, _copies(desk, now, of))
    out["copies"] = {"open": len(twice), **_spare_copies(twice)} if twice else None   # one quiet line in the block about the space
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


def origins(desk, now, section="") -> dict:
    """What each site brought: what came into the library and is still there, what hangs, and what was dangerous. Only the
    histories of films and series are read, so the music is in none of these numbers. What is known of fewer than `LEAST`
    downloads says nothing about a site, and only how many such sites there are is told."""
    of = sections.choice(desk, section)
    if section not in ("", *(sections.OF[s] for s in SERVERS)):
        raise desk.shelf.refused("no_page")
    servers, library = [s for s in SERVERS if desk.has(s) and sections.OF[s] in of], desk.shelf.books()
    down, known = _seen(desk, now, {sections.OF[s] for s in servers}), desk.origins.book()
    rows, lacks = known.tally(servers, set().union(*map(desk.origins.veiled, servers)))
    more = {}   # {download that is in no history, as one that another program handed over and that was not taken in: its site}

    def met(one, number, source):
        if number and not any(known.load(s, number) for s in servers):
            more.setdefault(number, one)
        one.update(private=one["private"] or source["private"], guarded=one["guarded"] or source["guarded"], kind=one["kind"] or source["kind"], last=max(one["last"], source["when"]))
    for group in down["stuck"]:
        for r in group["rows"]:
            one = known.row(rows, r["source"]["site"])
            one["hangs"][group["cause"]] += 1
            met(one, r["key"].partition(":")[2].upper(), r["source"])
    for f in desk.threats.brought({sections.OF[s] for s in servers} | ({""} if "" in of and servers else set())):
        one = known.row(rows, f["site"])
        one[f["level"]] += 1
        one[f["level"] + "_open"] += not f["gone"]
        met(one, f["number"] if not f["gone"] or now - f["gone"] < OPEN else "", f["source"])   # one that left long ago may be among those that are only counted
    for one in more.values():
        one["all"] += 1
    for one in rows.values():
        one["all"] = max(one["all"], one["danger"] + one["suspect"])
    nameless, sites = rows.pop("", None), sorted(rows.values(), key=lambda r: (-r["all"], r["site"]))
    files = {"films": len(library.films), "series": sum(s["files"] for s in library.series.values())}
    every, read = sum(files[sections.OF[s]] for s in servers), [s for s in servers if s in known.servers]
    old = sum(max(0, files[sections.OF[s]] - known.holds(s)) for s in read)
    return {**about(desk, now), "section": section, "rows": [r for r in sites if r["all"] >= LEAST], "few": sum(r["all"] < LEAST for r in sites), "nameless": nameless, "least": LEAST,
            "files": {"all": every, "known": sum(r["has"] for r in sites), "no_site": lacks["no_site"], "by_hand": lacks["by_hand"], "before": old, "unread": sum(files[sections.OF[s]] for s in servers if s not in read)}, "histories": desk.origins.state(servers)}


def tonight(desk, now, minutes, mood, family, unseen) -> dict:
    if not sections.shown(desk, "films"):
        return {**about(desk, now), "count": 0, "plex": False, "clock": desk.local(now).strftime("%H:%M"), "rows": []}
    library = desk.shelf.books()
    faulty = {r["of"] for r in insights.repairs(library, _rows(desk, now), {}) if r["server"] == "radarr" and (r["level"] == "high" and r["kind"] != "dub_only" or DOUBTED & {n["code"] for n in r["notes"]})}
    found = insights.evening(library, minutes, mood, family, unseen, faulty)
    return {**about(desk, now), "count": len(found), "plex": bool(library.table.get("plex", {}).get("films")), "clock": desk.local(now).strftime("%H:%M"), "rows": [{**insights.card(f), "plex": library.in_plex(f), "seen": library.seen(f)} for f in found[:240]]}


def space(desk, now, section="") -> dict:
    of = sections.choice(desk, section)
    every = _open(desk, _copies(desk, now, of))
    twice = {s: _spare_copies([g for g in every if g["section"] == s]) for s in ("films", "series") if s in of}
    return {**about(desk, now), **_space(desk, desk.shelf.queue(now), now, of), "twice": {s: x for s, x in twice.items() if x["size"]}, "binned": desk.bins.holds(of)}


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


def copies(desk, now, section="", verdict="", number=0) -> dict:
    """What there is more than one copy of, thirty at a time: what is superfluous first, and of that the largest. `verdict` is
    one of `VERDICTS`, "decided" for what somebody decided about, or "" for all that waits for a look."""
    of, shelf = sections.choice(desk, section), desk.shelf
    if section not in ("", "films", "series") or verdict not in ("", "decided", *VERDICTS):   # of music and other videos nobody compares anything
        raise shelf.refused("no_page")
    shelf.torrents(now)   # asked first, since each verdict depends on them
    lacks, every, decided = desk.copies.book().get("lacks", ()), _copies(desk, now, of), shelf.decided["copies"]
    opened = _open(desk, every)
    found = opened if not verdict else [g for g in every if g["key"] in decided] if verdict == "decided" else [g for g in every if g["verdict"] == verdict and g["key"] not in decided]
    found = sorted(found, key=lambda g: (-decided[g["key"]]["at"] if verdict == "decided" else VERDICTS.index(g["verdict"]), -g["frees"], insights.plain(g["title"]), g["season"] or 0, g["episode"] or 0))
    number = number if 0 <= number * BESIDE < len(found) else 0
    counts = {"open": len(opened), **{v: sum(g["verdict"] == v and g["key"] not in decided for g in every) for v in VERDICTS}, "decided": sum(g["key"] in decided for g in every)}
    return {**_read(desk, now), "section": section, "verdict": verdict, "counts": counts, "frees": _spare_copies(opened), "count": len(found), "page": number, "pages": max(1, -(-len(found) // BESIDE)), "rows": [_copy(desk, g) for g in found[number * BESIDE:(number + 1) * BESIDE]],
            "left": sum(not all(v["told"] for v in g["rows"]) for g in every), "lacks": [s for s in lacks if s in of]}


def copy(desk, key, now) -> dict:
    """One of them, by its key. One that is gone, or that has another file by now, is not there any more."""
    desk.shelf.torrents(now)
    return {**_read(desk, now), "copy": _copy(desk, group_of(desk, key, now))}


def group_of(desk, key, now) -> dict:
    found = next((g for g in _copies(desk, now, {"films", "series"}) if g["key"] == key), None)
    if not found:
        raise desk.shelf.refused("gone")
    sections.choice(desk, found["section"])
    return found


def decide_copy(desk, key, what, now) -> dict:
    """What somebody thinks of it: that both stay, that it waits, or "" to take that back. It counts for these very files: with
    another one it is another group and open again."""
    found = group_of(desk, key, now)
    desk.records.note(title=_called(found), section=found["section"])
    desk.shelf.decide("copies", key, found["title"], now, not what, {"what": what})
    return {"key": key, "what": what}


def shelves(desk) -> list:
    """The folders that copies lie in, each with what the desk may do there. Of a section that is switched off none is named."""
    return desk.bins.rights(sections.choice(desk, "")) if desk.has("plex") else []


def bin_page(desk, section="") -> dict:
    """What was taken out of the library and can be put back. In which folder it lies now is told too: nobody shall have to
    trust the desk to find a file again."""
    return desk.bins.page(sections.choice(desk, section))


def bin_move(desk, key, path, now) -> dict:
    """Takes one superfluous copy out of the library. It is judged by what is known at this moment, and not by what the page
    showed."""
    desk.shelf.torrents(now)
    found = group_of(desk, key, now)
    one = next((v for v in found["rows"] if v["path"] == path), None)
    if not one:
        raise desk.shelf.refused("gone")
    desk.records.note(title=_called(found), section=found["section"])
    return desk.bins.move(found, one, _copies(desk, now, {"films", "series"}), now)


def bin_act(desk, what, n, size=0) -> dict:
    """Puts one back or deletes it for good."""
    row = desk.bins.rows.get(n) or {}
    if not row or row["section"] not in sections.choice(desk, ""):
        raise desk.shelf.refused("gone")
    desk.records.note(title=_called(row), section=row["section"])
    return desk.bins.back(n) if what == "back" else desk.bins.delete(n, size)


def _called(g) -> str:
    return f"{g['title']} S{g['season'] or 0:02}E{g['episode'] or 0:02}" if g["section"] == "series" else g["title"]


def _read(desk, now) -> dict:
    """What a page about the copies says of itself: whether Plex is there, from when it is what it told, and who is silent."""
    out, keeper, book = about(desk, now), desk.shelf.keeper, desk.copies.book()
    return {**out, "plex": desk.has("plex"), "compared": book.get("taken"), "transmission": bool(keeper), "unread": desk.copies.unread(), "silent": {**out["silent"], **({"transmission": keeper.silent} if keeper and keeper.silent else {})}}


def _copy(desk, g) -> dict:
    """A film or an episode with its versions as a page shows them. Of a torrent that is not to be told of it only says that
    it is the reason."""
    films, shelf, keeper = g["section"] == "films", desk.shelf, desk.shelf.keeper
    server, library = "radarr" if films else "sonarr", shelf.books()
    one = (library.all if films else library.shows).get(g["of"]) or {}
    path, made = (f"/movie/{one.get('tmdb')}" if films else f"/series/{one.get('slug')}"), shelf.decided["copies"].get(g["key"]) or {}
    there = {h: row for v in g["rows"] for h in v["torrents"] if keeper and (row := keeper.rows.get(h))}
    shown = {row["hash"] for row in keeper._shown(list(there.values()))} if there else set()
    return {**{k: g[k] for k in ("key", "section", "of", "title", "year", "season", "episode", "name", "language", "min", "verdict", "why", "advice", "better", "frees", "unknown")}, "server": server, "art": f"{server[0]}{g['of']}" if one else "", "decided": made.get("what", ""), "at": made.get("at"),
            "plex": insights.plex_page(desk.copies.book().get("machine", ""), g["plex"]), "link": views._address(desk, {"server": server, "path": path}) if one else "", "versions": [_version(desk, g, v, server, there, shown) for v in g["rows"]]}


def _version(desk, g, v, server, there, shown) -> dict:
    """One version. Where it came from is told by a torrent only when it is certain that it has this file, and of two of them
    by the one that is guarded: a name that is alike says nothing about that."""
    mine = [there[h] for h in v["torrents"] if h in shown]
    sure = sorted((row for row in mine if row["hash"] in v["sure"]), key=lambda r: (not r["guarded"], r["added"]))
    source = desk.origins.of_file(server, v["file"], g["of"], v["size"]) if v["file"] else {**desk.origins.book().of_file("", 0), "why": "stranger" if v["known"] is False else ""}
    veiled = bool(v["held"] and not mine and v["torrents"])   # a torrent holds it that is not told of
    secret = v["guarded"] and not set(v["whose"]) & shown and ("" not in v["whose"] or source["why"] == "veiled")   # only one that is not told of keeps it
    if not source["site"] and sure and source["why"] != "veiled":   # its server does not know where it is from, and its torrent does
        source = {**source, **desk.origins.book().line("", sure[0]["hash"], sure[0], release=sure[0]["name"])}
    return {"mark": v["mark"], "why": [{**w, "code": "veiled_keeps"} if secret and w["code"] in ("private_keeps", "private_once") else w for w in v["why"]], "path": v["path"], "name": re.split(r"[/\\]", v["path"])[-1], "size": v["size"], "minutes": round(v["seconds"] / 60, 1) or None, "picture": sharp(v), "lines": lines(v), "width": v["width"], "height": v["height"],
            "video": v["video"], "hdr": v["hdr"], "data": data(v)["rate"] or None, "whole": data(v)["whole"], "sound": [dict(zip(("language", "codec", "channels", "lossless"), s)) for s in v["sound"]], "heard": heard(v, g["language"]), "subtitles": v["subs"], "told": v["told"], "original": speaks(v, g["language"]), "several": v["several"],
            "known": v["known"], "file": v["file"] or None, "guarded": None if secret else v["guarded"], "held": None if veiled else v["held"], "can": "" if v["mark"] != "extra" else "bin_unasked" if veiled else desk.bins.can(g, v), "damaged": v["damaged"], "torrents": [{k: row[k] for k in ("id", "name", "site", "private", "guarded", "state")} for row in mine], "source": source, "frees": v["frees"], "beside": v["beside"]}


def holds(desk) -> dict:
    """How much is in each section, for the settings, as far as it is known. Nothing is asked for that: what is in Plex only,
    and the music while it is switched off, is not."""
    library = desk.shelf.books()
    return {"films": {"count": len(library.films), "size": sum(f["file"]["size"] for f in library.films)} if desk.has("radarr") and library.taken else None,
            "series": {"count": len(library.series), "size": sum(s["size"] for s in library.series.values())} if desk.has("sonarr") and library.taken else None,
            "music": {"count": library.music["artists"], "size": library.music["size"]} if desk.has("lidarr") and library.music else None, "other": None}
