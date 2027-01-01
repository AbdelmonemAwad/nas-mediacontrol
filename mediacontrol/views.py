# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the pages show, put together from the desk in one language."""
from __future__ import annotations

from . import addons, apps, engine, judge, sections, store
from .desk import GOOD, SERVERS, Refused


def _facts(desk, name, language):
    """The counts of the last result, and otherwise what the last good run printed."""
    kept = desk.shown(desk.result, name, instead={}).get("facts")
    if kept:
        return [{"label": judge.in_language(f["label"], language), "value": f["value"]} for f in sections.told(desk, kept, desk.tools[name].get("ignore"))]
    for run in desk.state["runs"].get(name, ()):
        if run["state"] in GOOD and run["facts"]:
            return [{"label": addons.say(desk.tools[name], k, language), "value": v} for k, v in run["facts"].items()]
    return []


def usual(runs):
    """How long the good runs of a tool take, in seconds, by the one in the middle; None before there was one."""
    took = sorted([r["ended"] - r["started"] for r in runs if r["started"] and r["ended"] and r["state"] in GOOD][:15])
    return round(took[len(took) // 2]) if took else None


def _next(desk, name, now):
    plan = desk.own(name)["schedule"]
    if not plan["on"] or not desk.own(name)["on"]:
        return None
    today = desk.local(now)
    for ahead in range(8):
        day = desk.local(now + ahead * 86400)
        if day.weekday() in plan["days"] and (ahead or today.strftime("%H:%M") < plan["time"]):
            return {"day": ahead, "weekday": day.weekday(), "time": plan["time"]}
    return None


def _state(desk, name, now):
    """One word for a tool, for the colour and the word on its card."""
    tool, own = desk.tools[name], desk.own(name)
    if not own["on"]:   # one that could not be set up says so, although it is not in use
        last = next(iter(desk.state["runs"].get(name, ())), None)
        return last["state"] if last and last["action"] == "install" and last["state"] in ("failed", "interrupted") and not tool.get("inside") else "off"
    if name in desk.state["running"]:
        return desk.state["running"][name]["state"]
    if any(r["addon"] == name for r in desk.state["queue"]):
        return "waiting"
    if tool["kind"] == "desk":
        return "not_installed"
    if not desk.ready(name):
        return "setup"
    if tool["kind"] == "link":
        return {True: "up", False: "down"}.get(desk.up.get(name), "unknown")
    watched = desk.watched.get(name, {})
    connected = tool["kind"] == "program" or desk.connected(name, now)
    if not connected and watched.get("state") in ("running", "unreadable"):
        return watched["state"]
    if desk.shown(desk.held, name, instead=None):
        return "look"
    if not connected and not own["log"]:
        return "not_connected"
    runs = desk.state["runs"].get(name)
    return runs[0]["state"] if runs else "new"


def _run(run, desk, language):
    tool = desk.tools[run["addon"]]
    label = "install" if run["action"] == "install" else next((addons.say(tool, a["label"], language) for a in tool["actions"] if a["id"] == run["action"]), "")
    return {**{k: run.get(k) for k in ("id", "by", "asked", "started", "ended", "state", "exit", "why")}, "action": label,
            "facts": [{"label": addons.say(tool, k, language), "value": v} for k, v in (run.get("facts") or {}).items()]}


def card(desk, name, language, now):
    desk.unread.pop(name, None)
    tool, runs, of = desk.tools[name], desk.state["runs"].get(name, []), sections.choice(desk)
    running = desk.state["running"].get(name) or {}
    watched = desk.watched.get(name, {})
    offers = [a for a in desk.offers(name, now) if a["effect"] != "deletes"]
    waits = desk.busy() if any(r["addon"] == name for r in desk.state["queue"]) else ""
    out = {"id": name, "name": addons.say(tool, tool["name"], language), "about": addons.say(tool, tool["about"], language),
            "changes": addons.say(tool, tool.get("changes", ""), language), "stop_warning": addons.say(tool, tool.get("stop_warning", ""), language), "kind": tool["kind"], "inside": _inside(tool), "project": tool["install"]["repository"] if tool.get("install") else "", "installing": _step(desk, name, running), "on": desk.own(name)["on"],
            "state": _state(desk, name, now), "last": _run(runs[0], desk, language) if runs else None, "next": _next(desk, name, now), "facts": _facts(desk, name, language),
            "since": running.get("started") or (watched.get("started") if watched.get("state") == "running" else None), "page": tool.get("page", ""),
            "main": {"id": offers[0]["id"], "label": addons.say(tool, offers[0]["label"], language), "effect": offers[0]["effect"]} if offers else None,
            "waits_for": addons.say(desk.tools[waits], desk.tools[waits]["name"], language) if waits else "",
            "slow": bool(running.get("started") and now - running["started"] > tool["limit_minutes"] * 60),
            "new": desk.shown(desk.new, name, now, instead=0), "open": sum(r["level"] == "high" and sections.of_row(r, tool.get("ignore")) in of for r in desk.shown(desk.findings, name, now, instead=[]))}
    if name in desk.unread and not running:
        out["state"] = "unread"
    return out


def _inside(tool):
    about = tool.get("inside")
    return about and {"version": about["version"], "at": about["at"], "size": about["size"], "before": about["before"]["version"] if about.get("before") and engine.fits(about["before"]) else "", "fits": engine.fits(about)}


def _step(desk, name, running):
    """How far a tool is that is being set up: the step, and the last line it said."""
    if running.get("action") != "install":
        return None
    try:
        lines = store.read(desk.folder(name, "output.log"), 20_000, end=True).decode("utf-8", "replace").strip().splitlines()
    except OSError:
        lines = []
    steps = [line[5] for line in lines if line.startswith("step ")]
    return {"step": int(steps[-1]) if steps else 1, "line": judge.blank(lines[-1][:160]) if lines else ""}


def home(desk, language, now):
    cards = [card(desk, name, language, now) for name in desk.tools]
    order = {"program": 0, "container": 1, "desk": 1, "watch": 2, "link": 3}
    cards.sort(key=lambda c: (not c["on"], order[c["kind"]], c["name"].lower()))
    return {"now": now, "clock": desk.local(now).strftime("%H:%M"), "new": sum(c["new"] for c in cards if c["on"]), "open": sum(c["open"] for c in cards if c["on"]),
            "troubles": [{"id": c["id"], "name": c["name"], "state": c["state"]} for c in cards if c["id"] in desk.troubles()], "tools": cards, "notes": desk.notes + list(desk.unread.values())}


def tool(desk, name, language, now, address):
    description, own = desk.tools[name], desk.own(name)

    def say(text):
        return addons.say(description, text, language)
    offered = [a["id"] for a in desk.offers(name, now)]
    out = {**card(desk, name, language, now), "home": description.get("home", ""), "written_for": description.get("written_for", ""),
           "shipped": description["shipped"], "connected": description["kind"] == "program" or desk.connected(name, now),
           "actions": [{"id": a["id"], "label": say(a["label"]), "effect": a["effect"], "offered": a["id"] in offered,
                        "command": a["command"] if isinstance(a["command"], str) else ""} for a in description["actions"]],
           "settings": [{**s, "label": say(s["label"]), "help": say(s["help"]), **({"value": "", "set": s["key"] in desk.secrets_of(name)} if s["type"] == "secret" else {"value": own["settings"].get(s["key"], s["default"])})} for s in description["settings"]],
           "schedule": {k: own["schedule"][k] for k in ("on", "action", "time", "days")}, "clock": desk.local(now).strftime("%H:%M"),
           "watch": bool(description.get("watch")), "log": own["log"], "ignore": bool(description.get("ignore")),
           "runs": [_run(r, desk, language) for r in desk.state["runs"].get(name, ())]}
    if description["kind"] == "container":
        out["compose"] = addons.compose(name, description, desk.settings["address"] or address, desk.token(name))
    if not description["shipped"] and (description["kind"] == "container" or description.get("install")):
        out["published"] = addons.published(description) if description["kind"] == "container" else addons.written(desk.settings["tools"][name])
    if recipe := description.get("install"):
        out["recipe"] = {**{k: recipe[k] for k in ("repository", "version", "uses", "requirements")}, "lacks": [s for s in recipe["uses"] if not desk.has(s)], "changes": say(recipe.get("changes") or description.get("changes", ""))}
    if description.get("files"):
        out["files"] = [f"{desk.settings['address'] or address}/out/{desk.settings['out']}/{name}/{file}" for file in description["files"]]
    if held := desk.shown(desk.held, name, instead=None):
        out["fell"] = [{**f, "label": judge.in_language(f["label"], language)} for f in sections.told(desk, held["fell"], description.get("ignore"))]
    return out


def output(desk, name, secrets_known):
    """The last two hundred lines, with what looks like a key taken out."""
    own, runs = desk.own(name), desk.state["runs"].get(name)
    path = desk.folder(name, "output.log")
    # The log that is watched belongs to the tool in its container, and not to what was done with it in the desk.
    watched = own["log"] and desk.tools[name].get("watch") and (not runs or runs[0]["by"] == "itself" or desk.watched.get(name, {}).get("state") == "running")
    if watched and not (name in desk.state["running"] or desk.connected(name, desk.clock())):
        path = own["log"]
    try:
        text = store.read(path, 200_000, end=True).decode("utf-8", "replace")
    except OSError:
        text = ""
    lines = [line.rstrip("\r").rsplit("\r", 1)[-1][:1000] for line in text.split("\n")][-201:]
    return {"text": judge.blank("\n".join(lines), secrets_known).strip("\n"), "running": name in desk.state["running"]}


def findings(desk, language, now, only="", levels=("high", "medium"), aside=False, section=""):
    of, rows, counts = sections.choice(desk, section), [], {level: 0 for level in judge.LEVELS}
    for name, description in desk.tools.items():
        if only and name != only or not desk.own(name)["on"]:
            continue
        if aside:
            for group, part in desk.shown(desk.aside, name, now, instead={}).items():
                rows += [{"tool": name, "group": group, "id": number, "title": judge.in_language(e["title"], language), "where": judge.in_language(e["where"], language),
                          "until": min(filter(None, e["codes"].values()), default=None), "at": e["at"], "codes": list(e["codes"]), "section": s} for number, e in part.items() if (s := desk.section_of(name, group, e)) in of]
            continue
        fresh, order = desk.shown(desk.fresh, name, instead=set()), {"high": 0, "medium": 1, "info": 2}
        for row in desk.shown(desk.findings, name, now, instead=[]):
            if sections.of_row(row, description.get("ignore")) not in of:
                continue
            counts[row["level"]] += 1
            if row["level"] in levels:
                rows.append({"tool": name, "group": row["group"], "id": row["id"], "level": row["level"], "title": judge.in_language(row["title"], language), "where": judge.in_language(row["where"], language),
                             "file": judge.in_language(row["file"], language), "link": _address(desk, row["link"]), "server": (row["link"] or {}).get("server", "").capitalize(), "new": desk.mark(row) in fresh,
                             "notes": [{"name": judge.in_language(n["name"], language), "text": judge.in_language(n["text"], language), "code": n["code"]} for n in row["notes"]]})
        rows.sort(key=lambda r: (order[r["level"]], not r["new"]))
    if aside:
        rows.sort(key=lambda r: -r["at"])
    results = {n: desk.shown(desk.result, n, instead={}) for n in desk.tools}
    return {"rows": rows, "counts": counts, "new": sum(desk.shown(desk.new, n, now, instead=0) for n in desk.tools if desk.own(n)["on"]),
            "made": max(filter(None, (r.get("taken") for r in results.values())), default=None), "sources": [{"id": n, "name": addons.say(d, d["name"], language)} for n, d in desk.tools.items() if results[n]]}


def _address(desk, link):
    if not link:
        return ""
    if "url" in link:
        return link["url"]
    server = desk.settings["servers"].get(link["server"])
    return (server["page"] or server["url"]) + link["path"] if server else ""


def settings(desk):
    return {"language": desk.settings["language"], "collection_language": desk.settings["collection_language"] or desk.settings["language"], "names": desk.settings["names"], "address": desk.settings["address"],
            "limit": desk.settings["limit"], "sections": sections.chosen(desk),
            "servers": {s: {**desk.settings["servers"].get(s, {"url": "", "page": ""}), "key_set": bool(desk.key(s))} for s in SERVERS}, "message": desk.settings["message"],
            "guard": desk.settings["guard"], "share_hours": desk.settings["share_hours"], "veil": desk.settings["veil"], "folders": desk.settings["folders"], "ports": apps.PORTS, "names_of": apps.NAMES}


def log(desk, language, book, **query) -> dict:
    """A page of one of the two books, with the names of the tools that stand in it and how each server answers."""
    out = desk.records.page(book, **query, off=sections.off(desk))
    names = {n: addons.say(d, d["name"], language) for n, d in desk.tools.items()}
    acts = {n: {a["id"]: addons.say(d, a["label"], language) for a in d["actions"]} for n, d in desk.tools.items()}
    for row in out["rows"]:
        if row["tool"]:
            row["act_name"] = acts.get(row["tool"], {}).get(row.get("act"), "")
        if row["tool"] and row.get("state") == "runs":
            row["usual"] = usual([r for r in desk.state["runs"].get(row["tool"], ()) if r["action"] == row.get("act")])
    return {**out, "names": {p: names.get(p) or apps.NAMES.get(p, p) for p in out["programs"]}, "tools": [p for p in out["programs"] if p in desk.tools], "servers": {s: a for s, a in desk.records.answers().items() if desk.has(s)}, "hidden": sections.hidden(desk)}


__all__ = ["Refused", "card", "findings", "home", "log", "output", "settings", "tool"]
