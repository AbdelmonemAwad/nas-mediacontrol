# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What runs, what waits, and what came of it. `tick(now)` is called once a second and is given the time, so that a
week of nights can be tried in a moment."""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta

from library_check.__main__ import GROUPS

from . import __version__, addons, engine, judge, notify, origins, sections, store
from .apps import Apps
from .bins import Bins
from .copies import Copies
from .origins import Origins
from .records import ENDS, Records
from .shelf import Shelf
from .threats import Watch
from .torrents import Keeper

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTACT = 60          # a tool that has said nothing for so long is not connected
LOST = 300            # and one that was running is given up after this
LATE = 2 * 3600       # a start missed by less is made up
PATIENCE = 600        # how long a planned run waits for its tool to be connected
SETTLED = 60          # a log that says it has finished may still get its last lines for so long
TAIL = 2_000_000      # so much of the end of a log is read
KEEP = 30             # runs kept for each tool
OUTPUT = 4_000_000    # an output file is cut to half of this when it grows past it
GOOD = ("finished", "warnings")
SETTINGS = {"language": "en", "collection_language": "", "servers": {}, "tools": {}, "addons": {}, "names": [], "out": "", "art": "", "limit": 90,
            "message": {"on": False, "url": "", "time": "08:00"}, "address": "", "guard": {"more": [], "free": []}, "share_hours": {}, "veil": [], "folders": [], "sections": dict(sections.DEFAULT)}
# What the desk can speak to, and how each lets it in: by a key, or by a name with a password, which may both be empty.
SERVERS = {"radarr": "key", "sonarr": "key", "lidarr": "key", "transmission": "login", "plex": "key", "prowlarr": "key", "bazarr": "key", "jackett": "key", "sabnzbd": "key", "slskd": "key"}
STATE = {"running": {}, "queue": [], "planned": {}, "runs": {}, "message_day": "", "logs": {}}


class Refused(Exception):
    """A request that cannot be met; the page has a sentence for each code."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, detail


def _end(process, hard=False):
    """A program with everything it started itself: what sets up a tool has pip at work, and a tool may have others.
    Windows knows no gentle end for a program without a window."""
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL if hard else signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        try:
            subprocess.run([os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "taskkill.exe"), "/PID", str(process.pid), "/T", "/F"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            pass
        process.kill()   # has no effect on one that has ended


class Desk:
    def __init__(self, data, local=datetime.fromtimestamp, shipped=None, clock=time.time):
        self.data, self.local, self.clock = os.path.abspath(data), local, clock
        self.lock = threading.RLock()
        self.notes = []
        os.makedirs(self.data, exist_ok=True)
        self.settings = store.kept(self._path("settings.json"), SETTINGS, self.notes)
        self.state = store.kept(self._path("state.json"), STATE, self.notes)
        for word in ("out", "art"):   # part of an address: that of the files for other programs, and that of the pictures
            if not self.settings[word]:
                self.settings[word] = secrets.token_urlsafe(18)
                self.save_settings()
        self.shipped = addons.shipped() if shipped is None else shipped
        self.tools = {}
        self._load_tools()
        self.contact, self.watched, self.up, self.unread = {}, {}, {}, {}
        self.children, self.readers, self.results = {}, {}, {}
        self.dirty = False
        self.records = Records(self.data, clock, self.shut, self.notes, self.has)
        self.shelf, self.torrents, self.apps, self.threats, self.origins, self.copies, self.bins = Shelf(self, Refused), Keeper(self, Refused), Apps(self, Refused), Watch(self, Refused), Origins(self, Refused), Copies(self, Refused), Bins(self, Refused)
        now = clock()
        for name in self.tools:
            self._fit(name)
        # An installation may have been cut off, at any point of it. A gigabyte takes its time to go.
        rest = [name for name in self.tools if self.tools[name].get("install") and engine.rests(self.folder(name, "inside"))]
        self.cleaning = threading.Thread(target=lambda: [self._tidy(name) for name in rest], daemon=True)
        if rest:
            self.cleaning.start()
        for name, run in list(self.state["running"].items()):
            if name not in self.tools or self.ours(run):
                self._finish(run, "interrupted", now)   # a program of ours ended with us
            else:
                self.contact[name] = {"at": now, "actions": [], "words": False}
        self.records.wake(__version__, {run["id"] for run in [*self.state["queue"], *self.state["running"].values()]})

    # ---- files and settings

    def _path(self, *parts):
        return os.path.join(self.data, *parts)

    def folder(self, name, *parts):
        return self._path("addons", name, *parts)

    def save_settings(self):
        store.write_json(self._path("settings.json"), self.settings)

    def save_state(self):
        self.dirty = True   # until it is on the disk; a full one is tried again
        store.write_json(self._path("state.json"), self.state)
        self.dirty = False

    def _load_tools(self):
        self.tools = {name: self._here(name, table) for name, table in self.shipped.items()}
        for name, table in self.settings["tools"].items():
            try:
                if name in self.shipped or not addons.number_of(name):
                    raise addons.Wrong("the name is taken or not a name")
                self.tools[name] = self._here(name, addons.check(table))
            except addons.Wrong as error:
                self.notes.append({"code": "tool", "file": str(name), "detail": str(error)})

    # ---- projects that were set up inside the desk

    def _here(self, name, table) -> dict:
        """The description of a tool as it stands: one that was set up in the desk is a program of the desk from then on."""
        about = engine.installed(self.folder(name, "inside")) if table.get("install") else None
        return addons.inside(table, about) if about else table

    def _again(self, name):
        """After something was set up or taken away."""
        table, was = self.shipped.get(name) or addons.check(self.settings["tools"][name]), self.tools[name]["kind"]
        self.tools[name] = self._here(name, table)
        self._fit(name, was)

    def _fit(self, name, was=""):
        """A tool has other actions and settings in the desk than in its container. What was chosen for one way of
        running it is put aside while it runs the other way, and is there again afterwards."""
        own, kind = self.settings["addons"].setdefault(name, {}), self.tools[name]["kind"]
        was = own.get("kind") or was or (self.shipped.get(name) or self.tools[name])["kind"]
        if was != kind:
            parts = ("settings", "schedule", "on")
            own.setdefault("kept", {})[was] = {part: own.pop(part) for part in parts if part in own}
            own.update({"on": kind == "program" or name not in self.shipped, **own["kept"].pop(kind, {})})
            if "schedule" in own:
                own["schedule"]["since"] = self.clock()   # a time that passed meanwhile is not made up
            self.state["planned"].pop(name, None)
        if own.get("kind") != kind:
            own["kind"] = kind
            self.save_settings()

    def _tidy(self, name):
        try:
            engine.tidy(self.folder(name, "inside"))
        except OSError:
            pass   # what cannot be taken away now is taken away at the next start

    def install(self, name, newest, now):
        """Sets a tool up, or its newest version beside the one that is there. It is a run like any other."""
        recipe = self.tools[name].get("install")
        if not recipe:
            raise Refused("no_action")
        store.write_json(self.folder(name, "recipe.json"), {**{k: recipe[k] for k in ("repository", "version", "commit", "requirements", "keep", "try")}, **({"commit": "newest"} if newest else {})})
        return self._queue(name, "install", "you", now, {})

    def give_back(self, name):
        """The version before takes the place of the one that is there."""
        self._rests(name)
        if not engine.back(self.folder(name, "inside")):
            raise Refused("no_before")
        self._again(name)

    def uninstall(self, name, everything):
        self._rests(name)
        engine.remove(self.folder(name, "inside"), everything)
        if everything and os.path.exists(self._path("keys", f"tool-{name}.json")):
            os.remove(self._path("keys", f"tool-{name}.json"))
        self._again(name)
        if everything:
            self.settings["addons"][name].get("kept", {}).pop("program", None)
            self.save_settings()

    def _rests(self, name):
        if name in self.state["running"] or any(r["addon"] == name for r in self.state["queue"]):
            raise Refused("running")

    def ours(self, run) -> bool:
        """Whether a run is a program of the desk; otherwise it is one of a container that asks for its work."""
        return run["action"] == "install" or self.tools[run["addon"]]["kind"] == "program"

    def secrets_of(self, name) -> dict:
        """What was entered for a tool and is shown nowhere: a key it needs for another service."""
        try:
            return store.read_json(self._path("keys", f"tool-{name}.json"), {})
        except store.Damaged:
            return {}

    def shut(self, value):
        """The last door: whatever a server wrote into its answer, no key of the desk goes out with it, and no half of a
        letter, with which a page could not be sent at all."""
        keys = [k for key in (self.key(name) for name in SERVERS if SERVERS[name] != "login") if len(key) >= 6 for k in {key, urllib.parse.quote(key, safe="")}]

        def shut(one):
            if isinstance(one, str):
                for key in keys:
                    one = one.replace(key, "…")
                    if key[:6] in one[-len(key):]:   # a text that was cut to its length can end in the middle of one
                        one = next((one[:-n] + "…" for n in range(len(key) - 1, 5, -1) if one.endswith(key[:n])), one)
                return one.encode("utf-8", "replace").decode("utf-8")
            return {k: shut(v) for k, v in one.items()} if isinstance(one, dict) else [shut(v) for v in one] if isinstance(one, (list, tuple)) else one
        return shut(value)

    def own(self, name) -> dict:
        """What was chosen for one tool: on, schedule, settings, and the log that is watched."""
        chosen = self.settings["addons"].setdefault(name, {})
        chosen.setdefault("on", self.tools[name]["kind"] == "program" or name not in self.shipped)
        chosen.setdefault("settings", {})
        chosen.setdefault("log", "")
        chosen.setdefault("schedule", {**self.tools[name]["schedule"], "on": False, "since": 0})
        return chosen

    def key(self, server) -> str:
        try:
            return store.read(self._path("keys", server), 1000).decode("utf-8").strip()
        except (OSError, ValueError):
            return ""

    def has(self, server) -> bool:
        return server in self.settings["servers"] and (SERVERS.get(server) == "login" or bool(self.key(server)))

    def here(self, path) -> str:
        """Where a folder that another program speaks of lies for the desk."""
        return store.here(path, self.settings["folders"])

    def surroundings(self, uses=()) -> dict:
        """What a program of the desk is given to see, with the addresses of the servers it reads and the files their
        keys lie in."""
        kept = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "TZ", "LANG", "LD_LIBRARY_PATH", "PYTHONHOME")
        env = {**{k: v for k, v in os.environ.items() if k.upper() in kept}, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": APP}
        for server in filter(self.has, uses):
            env[server.upper() + "_URL"] = self.settings["servers"][server]["url"]
            env[server.upper() + "_KEY_FILE"] = self._path("keys", server)
        if "PLEX_URL" in env:
            plex = self.settings["servers"]["plex"]
            env["PLEX_FILMS"] = ",".join(f for f in plex.get("films", ()) if f not in plex.get("videos", ()))
            env["PLEX_MORE"], env["PLEX_FOLDERS"] = ",".join(plex.get("more", ())), json.dumps(self.settings["folders"])
        return env

    def other_art(self):
        """The word in the addresses of the pictures is another one from now on, for whoever was sent away."""
        self.settings["art"] = secrets.token_urlsafe(18)
        self.save_settings()

    def set_server(self, server, url, key, page="", films=None, user="", more=None, videos=None):
        """A changed address needs its key again: the one that is kept could otherwise be sent to a stranger."""
        old, login = self.settings["servers"].get(server, {}), SERVERS[server] == "login"
        before = old.get("url"), old.get("user"), self.key(server)
        if not url:
            self.settings["servers"].pop(server, None)
            if os.path.exists(self._path("keys", server)):
                os.remove(self._path("keys", server))
        else:
            url, page = judge.web_address(url).rstrip("/"), judge.web_address(page).rstrip("/") if page else ""   # before anything is written: a new key would go to the old address
            if key:
                if not re.fullmatch(r"[^\x00-\x1f\x7f]{1,200}" if login else r"[A-Za-z0-9_=+/-]{8,200}" if server == "slskd" else r"[A-Za-z0-9_-]{8,200}", key):
                    raise Refused("key_shape")
                store.write(self._path("keys", server), key, private=True)
            elif login and not user:   # it lets everybody in
                if os.path.exists(self._path("keys", server)):
                    os.remove(self._path("keys", server))
            elif old.get("url") != url or not self.key(server) or login and old.get("user") != user:
                raise Refused("key_needed")
            self.settings["servers"][server] = {"url": url, "page": page, **({"user": user[:100]} if login else {})}
            if server == "plex":   # the film libraries are read for the evening and for the tools, and of the others only what the page of Plex shows
                for part, given in (("films", films), ("more", more), ("videos", videos)):
                    self.settings["servers"][server][part] = [str(f) for f in (old.get(part, ()) if given is None else given) if re.fullmatch(r"[0-9]{1,6}", str(f))][:40]
        self.save_settings()
        for part in (self.shelf, self.apps, *([self.torrents, self.threats] if server == "transmission" else []), *([self.origins] if server in origins.SERVERS else [])):
            part.anew()
        new = self.settings["servers"].get(server, {})
        if (new.get("url"), new.get("user"), self.key(server)) != before:   # with another address for the browser it is still the same server
            self.records.anew(server)

    def ready(self, name) -> bool:
        """The check reads the servers there are, so one is enough for it; another project needs each that it names."""
        uses, about = self.tools[name]["uses"], self.tools[name].get("inside")
        if about and not engine.fits(about):
            return False
        return not uses or (all if about else any)(map(self.has, uses))

    def token(self, name) -> str:
        """The word a tool shows when it reports; made when it is first asked for."""
        try:
            table = store.read_json(self._path("keys", "tools.json"), {})
        except store.Damaged:
            table = {}
        if name not in table:
            table[name] = secrets.token_urlsafe(24)
            store.write_json(self._path("keys", "tools.json"), table, private=True)
        return table[name]

    def new_token(self, name):
        table = store.read_json(self._path("keys", "tools.json"), {})
        table.pop(name, None)
        store.write_json(self._path("keys", "tools.json"), table, private=True)
        self.contact.pop(name, None)

    def add(self, name, table):
        if not addons.number_of(name) or name in self.tools:
            raise Refused("name_taken")
        description = addons.check(table)
        self.settings["tools"][name] = table
        self.tools[name] = description
        self.own(name)["on"] = True
        self._fit(name)
        self.save_settings()

    def remove(self, name):
        if name not in self.settings["tools"]:
            raise Refused("shipped")
        if name in self.state["running"]:
            raise Refused("running")
        self.settings["tools"].pop(name)
        self.settings["addons"].pop(name, None)
        self.tools.pop(name, None)
        for run in self.state["queue"]:
            if run["addon"] == name:   # nobody will ever do it
                self.records.end(run.get("deed", 0), "stopped", "tool_gone")
        for part in ("planned", "runs", "logs"):
            self.state[part].pop(name, None)
        self.state["queue"] = [r for r in self.state["queue"] if r["addon"] != name]
        for part in (self.contact, self.watched, self.up, self.results, self.unread):
            part.pop(name, None)
        self.new_token(name)
        if os.path.exists(self._path("keys", f"tool-{name}.json")):
            os.remove(self._path("keys", f"tool-{name}.json"))
        shutil.rmtree(self.folder(name), ignore_errors=True)
        self.save_settings()
        self.save_state()

    def configure(self, name, now, on=None, schedule=None, values=None, log=None):
        tool, own = self.tools[name], self.own(name)
        if log is not None:   # what may be refused comes before anything is changed
            log = str(log).strip()
            inside = os.path.realpath(log) if log else ""
            if log and (not os.path.isabs(log) or re.search(r"[\x00-\x1f]", log) or len(log) > 500):
                raise Refused("log_path")
            if inside and (inside + os.sep).startswith(os.path.realpath(self.data) + os.sep):
                raise Refused("log_path")
        if schedule is not None:
            schedule = {**addons.schedule(schedule, tool["actions"]), "on": bool(schedule.get("on")), "since": now}
        if values is not None:
            hidden = {s["key"] for s in tool["settings"] if s["type"] == "secret"}
            shown, given = addons.settings(tool, {k: v for k, v in values.items() if k not in hidden}), addons.settings(tool, {k: v for k, v in values.items() if k in hidden and v})
            own["settings"] = shown
            if given:
                store.write_json(self._path("keys", f"tool-{name}.json"), {**self.secrets_of(name), **given}, private=True)
        if schedule is not None:
            own["schedule"] = schedule
            self.state["planned"].pop(name, None)
        if log is not None and log != own["log"]:   # the same one is read on from where it was
            own["log"] = log
            self.watched.pop(name, None)
            self.state["logs"].pop(name, None)
        if on is not None:
            if on and not own["on"]:
                own["schedule"]["since"] = now   # a time that passed while it was off is not made up
            own["on"] = bool(on)
        self.save_settings()

    # ---- asking for a run and stopping one

    def connected(self, name, now) -> bool:
        seen = self.contact.get(name)
        return bool(seen and seen["words"] and now - seen["at"] < CONTACT)

    def offers(self, name, now) -> list:
        """The actions that can be started: for a container, those it has a command for."""
        tool = self.tools[name]
        if tool["kind"] == "program":
            return tool["actions"]
        if tool["kind"] != "container" or not self.connected(name, now):
            return []
        return [a for a in tool["actions"] if a["id"] in self.contact[name]["actions"]]

    def ask(self, name, action, by, now, values=None):
        tool = self.tools.get(name)
        chosen = next((a for a in tool["actions"] if a["id"] == action), None) if tool else None
        if not chosen:
            raise Refused("no_action")
        if not self.ready(name):
            raise Refused("setup")
        if by == "you" and chosen not in self.offers(name, now):
            raise Refused("not_connected")
        return self._queue(name, action, by, now, self._values(name, values))

    def _queue(self, name, action, by, now, values):
        if name in self.state["running"] or any(r["addon"] == name for r in self.state["queue"]):
            raise Refused("already")
        stamp = self.local(now).strftime("%Y%m%d-%H%M%S")
        used = {r["id"] for r in self.state["runs"].get(name, ())}
        run_id = next(i for i in (f"{stamp}-{name}{n}" for n in ("", *(f"-{k}" for k in range(2, 99)))) if i not in used)
        run = {"id": run_id, "addon": name, "action": action, "by": by, "asked": now, "started": None, "ended": None, "state": "waiting", "exit": None, "received": 0,
               "marks": None, "settings": values, "stop": False}
        run["deed"] = self.records.begin("install" if action == "install" else "run", by=by, tool=name, act=action, run=run_id)
        self.state["queue"].append(run)
        self.save_state()
        return run

    def _values(self, name, values=None) -> dict:
        """What a run is given: what was saved, and the default of what was not, since that is what the page shows."""
        tool = self.tools[name]
        known = {s["key"] for s in tool["settings"]}   # a newer version may have dropped one
        saved = addons.settings(tool, values if values is not None else {k: v for k, v in self.own(name)["settings"].items() if k in known})
        return {k: v for k, v in {**{s["key"]: s["default"] for s in tool["settings"]}, **saved}.items() if v != ""}

    def stop(self, name, now):
        waiting = next((r for r in self.state["queue"] if r["addon"] == name), None)
        run = self.state["running"].get(name)
        if waiting:
            self.state["queue"].remove(waiting)
            self._finish(waiting, "stopped", now)
        elif run:
            run["stop"], run["stop_at"] = True, now
            if name in self.children:
                _end(self.children[name]["process"])
            self.save_state()
        else:
            raise Refused("not_running")

    # ---- once a second

    def tick(self, now):
        """One part that goes wrong does not keep the others from their work; what went wrong first is raised at the end."""
        trouble = None
        for part in (self._watch, self._programs, self._lost, self._plan, self._next, self._message, self._save):
            try:
                if part == self._watch:   # outside the lock, since a log on a slow disk takes its time to be read
                    part(now)
                else:
                    with self.lock:
                        part(now)
            except Exception as error:
                trouble = trouble or error
        if trouble:
            raise trouble

    def _save(self, now):
        if self.dirty and int(now) % 10 == 0:
            self.save_state()

    def _due(self, name, now):
        """The dates, yesterday or today, whose time has come and which were not looked at yet."""
        plan = self.own(name)["schedule"]
        today = self.local(now)
        for back in (1, 0):
            day = (today - timedelta(days=back)).replace(hour=int(plan["time"][:2]), minute=int(plan["time"][3:]), second=0, microsecond=0)
            late = (today.replace(tzinfo=None) - day.replace(tzinfo=None)).total_seconds()
            if day.weekday() in plan["days"] and late >= 0 and day.strftime("%Y-%m-%d") > self.state["planned"].get(name, "") and now - late >= plan.get("since", 0):
                yield day.strftime("%Y-%m-%d"), late

    def _plan(self, now):
        for name in self.tools:
            plan = self.own(name)["schedule"]
            if not plan["on"] or not self.own(name)["on"] or not self.tools[name]["actions"]:
                continue
            for day, late in list(self._due(name, now)):
                self.state["planned"][name] = day
                if late > LATE:
                    self._never(name, plan["action"], "missed", now)
                    continue
                try:
                    self.ask(name, plan["action"], "plan", now)
                except Refused as error:
                    self._never(name, plan["action"], "skipped", now, error.code)
                except addons.Wrong as error:
                    self._never(name, plan["action"], "skipped", now, str(error))

    def _never(self, name, action, state, now, why=""):
        self._history({"id": f"{self.local(now).strftime('%Y%m%d-%H%M%S')}-{name}-{state}", "addon": name, "action": action, "by": "plan", "asked": now, "started": None,
                       "ended": now, "state": state, "exit": None, "why": why, "facts": {}})
        self.save_state()

    def busy(self) -> str:
        """The tool that stands in the way of others: only one that changes things runs at a time, and one that is
        only watched counts too, since it cannot be asked to wait."""
        for name, run in self.state["running"].items():
            if self.tools[name]["alone"] and run["action"] != "install":
                return name
        return next((n for n, w in self.watched.items() if w.get("state") == "running" and self.tools[n]["alone"]), "")

    def _next(self, now):
        for run in list(self.state["queue"]):
            name = run["addon"]
            tool = self.tools[name]
            ours = self.ours(run)
            if self.cleaning.is_alive() and (run["action"] == "install" or tool.get("inside")):
                continue
            if name in self.state["running"] or tool["alone"] and run["action"] != "install" and self.busy():   # one that was given up may have come back
                continue
            if not ours and not self.connected(name, now):
                if now - run["asked"] > PATIENCE:
                    self.state["queue"].remove(run)
                    self._finish(run, "skipped", now, "not_connected")
                continue
            self.state["queue"].remove(run)
            self.state["running"][name] = run
            run["state"], run["handed"] = "starting", now
            try:
                store.write(self.folder(name, "output.log"), b"")
                if ours:
                    self._start(run, now)
            except OSError as error:   # a full disk, most of all
                self._finish(run, "failed", now, str(error))
            self.save_state()

    def _lost(self, now):
        for name, run in list(self.state["running"].items()):
            if self.ours(run) and name not in self.children:
                self._finish(run, "failed", now)
            elif not self.ours(run) and now - max(self.contact.get(name, {"at": 0})["at"], run.get("handed", 0)) > LOST:
                self._finish(run, "lost", now)

    # ---- programs that come with the desk

    def _start(self, run, now):
        name = run["addon"]
        tool, work = self.tools[name], self.folder(name, "work")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work, exist_ok=True)
        if tool.get("ignore"):
            store.write_json(os.path.join(work, "ignore.json"), {"unknown_codes": "skip", **self.put_aside(name, now)})
        words = {"python": sys.executable, "work": work, "language": self.settings["language"], "collection_language": self.settings["collection_language"] or self.settings["language"]}
        inside, env, place = self.folder(name, "inside"), self.surroundings(tool["uses"]), APP
        env.update(run["settings"])
        if run["action"] == "install":
            command = [sys.executable, "-m", "mediacontrol.engine", inside, self.folder(name, "recipe.json")]
        else:
            if tool.get("inside"):   # a project of somebody else sees its own files and what it was given, and nothing of the desk
                code = os.path.join(inside, *tool["inside"]["path"].split("/"))
                words.update(data=os.path.join(inside, "data"), code=os.path.join(code, "code"),
                             **{f"{s}_{what}": value for s in ("radarr", "sonarr", "plex") for what, value in (("url", self.settings["servers"].get(s, {}).get("url", "")), ("key", self.key(s)))})
                place = words["code"]
                env = {**engine.surroundings(inside), **run["settings"], **self.secrets_of(name), **{k: v.format(**words) for k, v in tool["env"].items()}, "PYTHONPATH": os.path.join(code, "libs"), "RESULT_FILE": os.path.join(work, "result.json")}
            command = [part.format(**words) for part in next(a for a in tool["actions"] if a["id"] == run["action"])["command"]]
            if tool.get("prepare"):   # a part of the desk writes its settings first and then starts it
                env.update(DESK_CODE=place, DESK_LIBS=env["PYTHONPATH"], DESK_DATA=words["data"], PYTHONPATH=APP, DESK_FILMS=self.folder("library-check", "out", "library_check_films.yml"),
                           DESK_SHOWS=self.folder("library-check", "out", "library_check_shows.yml"))
                command, place = [sys.executable, "-m", tool["prepare"], *command], APP
        run["started"], run["state"] = now, "running"
        with open(self.folder(name, "output.log"), "wb") as out:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=place, env=env, start_new_session=os.name == "posix")
        self.children[name] = {"process": process, "read": 0, "installs": run["action"] == "install"}

    def _programs(self, now):
        for name, child in list(self.children.items()):
            run, process = self.state["running"].get(name), child["process"]
            ended = process.poll()
            if run is None:
                _end(process, hard=True)
                del self.children[name]
                if child["installs"]:
                    try:
                        process.wait(5)
                    except subprocess.TimeoutExpired:
                        pass
                    self._tidy(name)
                continue
            with open(self.folder(name, "output.log"), "rb") as f:
                f.seek(child["read"])
                data = f.read(2_000_000)
            child["read"] += len(data)
            self._read(run, data)
            if ended is None:
                # Of a project of somebody else the page says at its limit that it takes longer than usual. It is ended
                # much later, since one that hangs would keep the others from their work for ever.
                limit = self.tools[name]["limit_minutes"]
                limit = 180 if child["installs"] else max(3 * limit, 1440) if self.tools[name].get("inside") else limit
                if now - run["started"] > limit * 60 and not run["stop"]:
                    run["stop"], run["stop_at"], run["why"] = True, now, "too_long"
                    _end(process)
                elif run["stop"] and now - run["stop_at"] > 10:
                    _end(process, hard=True)
                continue
            if data:
                continue   # there may be more to read; the end is taken at the next look
            del self.children[name]
            raw = None
            try:
                raw = store.read(self.folder(name, "work", "result.json"), 100_000_000 if self.tools[name]["shipped"] else 20_000_000)
            except FileNotFoundError:
                pass
            except OSError as error:   # it is there and cannot be taken, which is no good end
                raw = error
            why = run.get("why", "") or (engine.WHY.get(ended, "") if child["installs"] and not run["stop"] else "")
            self._finish(run, "failed" if run.get("why") == "too_long" else "stopped" if run["stop"] else ended, now, why, raw)
            if run["action"] == "install":
                self._tidy(name)   # it does so itself, unless it had to be killed
                self._again(name)

    def close(self, now):
        """The desk itself ends: its own programs end with it, a tool in a container goes on."""
        with self.lock:
            for name, child in list(self.children.items()):
                _end(child["process"])
                try:
                    child["process"].wait(5)
                except subprocess.TimeoutExpired:
                    _end(child["process"], hard=True)
                if name in self.state["running"]:
                    self._finish(self.state["running"][name], "interrupted", now)
            self.children.clear()
            self.shelf.close()
            self.threats.close()
            self.origins.close()
            self.copies.close()
            self.save_state()
            self.records.sleep()

    # ---- what a run shows and how it ends

    def _rules(self, name, tool=None):
        tool = tool or self.tools[name]
        return judge.Rules(tool["result"], tool["shipped"], self.hidden(name))

    def hidden(self, name) -> list:
        """Every word that no output may show: the keys, and those that are part of an address."""
        return [*(self.key(s) for s in SERVERS if SERVERS[s] != "login"), *self.secrets_of(name).values(), self.settings["out"], self.settings["art"]]

    def _reader(self, run):
        if run["id"] not in self.readers:
            self.readers[run["id"]] = judge.Reader(self._rules(run["addon"]), run["marks"])
        return self.readers[run["id"]]

    def _read(self, run, data):
        reader = self._reader(run)
        reader.feed(data)
        run["marks"] = reader.marks
        self.dirty = True

    def _finish(self, run, end, now, why="", raw=None):
        """`end` is an exit code or a word. The result, when there is one and the run was good, replaces the last."""
        name = run["addon"]
        if self.state["running"].get(name, run)["id"] == run["id"]:
            self.state["running"].pop(name, None)
        tool = self.tools.get(name)
        reader = self.readers.pop(run["id"], None)
        if tool and (reader or isinstance(end, int)):
            reader = reader or judge.Reader(self._rules(name), run["marks"])
            if end != "lost":   # it may be heard again, and go on in the middle of a line
                reader.end()
            run["marks"] = reader.marks
            action = {"judged": False} if run["action"] == "install" else next((a for a in tool["actions"] if a["id"] == run["action"]), {"judged": True})
            state = judge.outcome(reader.rules if action["judged"] else judge.Rules({"ok_codes": [0] if run["action"] == "install" else tool["result"]["ok_codes"]}, False), reader.marks, end)
        else:
            state = end if isinstance(end, str) else "failed"
        run.update(state=state, exit=end if isinstance(end, int) else None, ended=now, why=why, facts=(run["marks"] or {}).get("facts", {}))
        if raw and state in GOOD:
            try:
                if isinstance(raw, OSError):
                    raise raw
                run["state"] = self._take(name, raw, now) or state
            except Exception as error:   # whatever it is, the run has an end and a reason
                run.update(state="failed", why=f"result.json: {error}")
        for part in ("stop", "stop_at", "handed", "settings", *(() if state == "lost" else ("marks", "received"))):
            run.pop(part, None)
        self._history(run)
        self.save_state()

    def _history(self, run):
        n = run.pop("deed", 0)
        if not self.records.has(n):
            n = self.records.begin("install" if run["action"] == "install" else "run", by=run["by"], at=run["started"] or run["asked"], tool=run["addon"], act=run["action"], run=run["id"])
        code, detail = self._reason(run)
        self.records.end(n, ENDS.get(run["state"], "failed"), code, detail, at=run["ended"], outcome=run["state"], **({"exit": run["exit"]} if run["exit"] else {}))
        if run["state"] == "lost":   # should it be heard again, this is the deed that goes on
            run["deed"] = n
        rows = [r for r in self.state["runs"].get(run["addon"], []) if r["id"] != run["id"]]
        self.state["runs"][run["addon"]] = [run, *rows][:KEEP]

    @staticmethod
    def _reason(run) -> tuple:
        """(the word for why a run ended as it did, what else is known of it)"""
        if run["why"]:
            return (run["why"], "") if re.fullmatch("[a-z_]{1,40}", run["why"]) else ("tool", run["why"])
        if run["exit"] and run["state"] == "failed":
            return "run_exit", str(run["exit"])
        return f"run_{run['state']}" if run["state"] in ("failed", "unfinished", "lost", "look", "refused", "missed", "expired", "warnings") else "", ""

    # ---- tools in containers; web.py calls these with what runner.sh sends

    def hello(self, name, actions, fresh, now) -> str:
        run = self.state["running"].get(name)
        self.contact[name] = {"at": now, "actions": [a for a in actions if re.fullmatch(r"[a-z][a-z0-9_]{0,30}", a)], "words": True}
        if not run or run["action"] == "install":   # while it is set up in the desk, its container goes on asking
            return ""
        if run["state"] == "running":
            # It asks for work, so it does not have this run any more: its container was started again.
            self._finish(run, "stopped" if run["stop"] else "interrupted", now)
            return ""
        if run["stop"]:
            self._finish(run, "stopped", now)
            return ""
        run["handed"] = now
        return "".join(f"{k}={v}\n" for k, v in [("id", run["id"]), ("action", run["action"]), *((f"set.{k}", v) for k, v in run["settings"].items())])

    def _reported(self, name, run_id, now):
        """The run a tool speaks of. One that was given up is taken back when its tool is heard again."""
        self.contact[name] = {**self.contact.get(name, {"actions": []}), "at": now, "words": True}
        run = self.state["running"].get(name)
        if run and run["id"] == run_id:
            return run
        old = next((r for r in self.state["runs"].get(name, ()) if r["id"] == run_id and r["state"] == "lost"), None)
        if run or not old:
            return None
        if self.state["runs"][name][0] is not old or "received" not in old:   # another one has written there since
            old.update(marks=None, received=0)
            store.write(self.folder(name, "output.log"), b"")
        self.state["runs"][name].remove(old)
        old.update(state="running", ended=None, stop=False, settings={}, handed=now, deed=self.records.again(old.get("deed", 0)))
        self.state["running"][name] = old
        return old

    def output(self, name, run_id, at, data, now) -> str:
        run = self._reported(name, run_id, now)
        if not run:
            return f"at={at + len(data)}\n"   # nobody waits for it; the tool goes on by itself
        if run["state"] != "running":
            run["state"], run["started"] = "running", run["started"] or now
            self.save_state()
        if at == run["received"] and data:
            path = self.folder(name, "output.log")
            with open(path, "ab") as f:
                f.write(data)
                size = f.tell()
            if size > OUTPUT:
                store.write(path, b"[...]\n" + store.read(path, OUTPUT // 2, end=True))
            run["received"] += len(data)
            self._read(run, data)
        return f"at={run['received']}\n" + (f"stop={run_id}\n" if run["stop"] else "")

    def keep_result(self, name, run_id, data, now):
        if self._reported(name, run_id, now):
            store.write(self.folder(name, "work", "result.json"), data)

    def done(self, name, run_id, end, now):
        run = self._reported(name, run_id, now)
        if not run:
            return
        run["started"] = run["started"] or now
        path, raw = self.folder(name, "work", "result.json"), None
        if os.path.exists(path):
            raw = store.read(path)
            os.remove(path)
        if run["stop"] and end == "interrupted":   # its container was ended before it heard that it should stop
            end = "stopped"
        self._finish(run, int(end) if re.fullmatch(r"[0-9]{1,3}", end) else end if end in ("stopped", "interrupted", "refused") else "failed", now, "", raw)

    # ---- the log of a tool that runs by itself

    def _watch(self, now):
        """A log is read from where the last run that was told from it ended, since many tools go on writing into one
        file. A file that is another one, or became shorter, is read from its start."""
        for name, tool in list(self.tools.items()):
            own = self.settings["addons"].get(name, {})
            log = own.get("log")
            if not log or not tool.get("watch") or not own.get("on"):
                self.watched.pop(name, None)
                continue
            last = self.watched.get(name, {})
            if now - last.get("looked", 0) < 20:
                continue
            seen = {"state": "unknown", **{k: last.get(k) for k in ("size", "written", "marks", "last", "begun", "over", "opening")}, "looked": now}
            known, ended, new, cut = self.state["logs"].get(name), (), False, None
            place = known or {"size": 0}
            try:
                about = os.stat(log)
                if not stat.S_ISREG(about.st_mode):
                    raise OSError("not an ordinary file")
                opening = self._part(log, 0, 200)
                new = bool(known) and (place["file"] != about.st_ino or about.st_size < max(place["size"], seen["size"] or 0)
                                       or not opening.startswith(seen["opening"] or bytes.fromhex(place["opening"])))
                if new:
                    if seen["over"]:   # the end of the last run in the old file was seen, and not told yet
                        cut = seen["marks"], seen["begun"], seen["over"][1]
                    place = {"size": 0}
                    seen.update(marks=None, begun=None, over=None)
                if (about.st_size, about.st_mtime) != (seen["size"], seen["written"]) or not seen["marks"]:
                    seen.update(size=about.st_size, written=about.st_mtime)
                    seen["opening"] = opening
                    seen["marks"], seen["last"], ended = self._told(self._rules(name, tool), log, place["size"], about.st_size)
            except OSError as error:
                about = None
                seen.update(state="unreadable", why=type(error).__name__, size=None)
            with self.lock:
                if self.tools.get(name) is not tool or self.settings["addons"].get(name, {}).get("log") != log:
                    continue   # it was removed, or given another log, while this one was read
                self.watched[name] = seen
                if not about:
                    continue

                def done_with(size, at):
                    self.state["logs"][name] = {"file": about.st_ino, "size": size, "opening": opening.hex(), "written": at}
                    self.save_state()
                if name in self.state["running"] or self.connected(name, now):   # the desk knows its runs from the tool itself
                    seen.update(state="idle", marks=None, begun=None, over=None)
                    if place["size"] < about.st_size or new or not known:
                        done_with(about.st_size, about.st_mtime)
                    continue
                if cut:
                    self._tell(name, tool, *cut)
                if known:   # of a log that is new to the desk, only the last run is told
                    at = None
                    if ended and seen["begun"]:   # the first of them was seen before: when its end was, or how far it had come
                        at = seen["over"][1] if seen["over"] else last["looked"] if ended[0]["marks"]["finished"] else last["written"]
                    for run in ended:
                        at = self._time(run["last"], seen["last"], seen["written"]) or at or seen["written"]
                        self._tell(name, tool, run["marks"], self._time(run["marks"]["first"], seen["last"], seen["written"]) or seen["begun"] or at, at)
                        seen["begun"], at = at, None
                if ended or new or not known:
                    place = {"size": ended[-1]["to"] if ended else place["size"], "written": seen["begun"] or seen["written"]}
                    seen.update(begun=None, over=None)
                    done_with(place["size"], place["written"])
                at = self._settle(name, tool, seen, now, place)
                if at:
                    done_with(about.st_size, at)
                    seen.update(marks=None, begun=None, over=None)

    @staticmethod
    def _part(path, start, length):
        with open(path, "rb") as f:
            f.seek(start)
            return f.read(length)

    def _told(self, rules, log, start, size):
        """What the log shows from `start` on: of the last run, the last time that stands there, and the runs before it."""
        at, marks = max(start, size - TAIL), None
        if at > start:   # the start of a long run is not in the last part of the log
            head = judge.Log(rules)
            head.feed(self._part(log, start, 65536))
            if not head.marks["finished"] and not head.ended and head.marks["started"] == bool(rules.started):
                marks = {k: head.marks[k] for k in ("started", "first")}
        reader = judge.Log(rules, at, marks)
        reader.feed(self._part(log, at, size - at))
        return reader.marks, reader.last, reader.ended

    def _settle(self, name, tool, seen, now, place):
        """What stands in the log behind `place` is the next run. It ended when its last line is there, or when nothing
        was written for long. The time of its last line when that part of the log is done with."""
        seen["state"] = "idle"
        if seen["size"] <= place["size"]:
            return None
        marks, written, rules, silence = seen["marks"], seen["written"], self._rules(name), tool["watch"]["quiet_minutes"] * 60
        begun = self._time(marks["first"], seen["last"], written) or seen["begun"] or written
        seen["over"] = over = (seen["over"] or (now, written)) if marks["finished"] else None
        # A tool may say something between its runs. The first line tells what is one. Without it a run is what stands in a
        # new file, or goes on for a while. A few lines after a long silence were one too, most likely one that failed at
        # once; but that is said when they are over, so that a word in passing holds nobody up.
        if rules.started:
            run = late = marks["finished"] or marks["started"]
        else:
            run = marks["finished"] or marks["failed"] or not place["size"] or written - begun > SETTLED
            late = run or begun - place.get("written", begun) > silence
        seen["begun"] = begun if late or not rules.started else None
        quiet = now - written > silence
        if run and not over and not quiet:
            seen.update(state="running", started=begun)
        if not quiet and not (over and now - min(over[0], written) > SETTLED):
            return None
        if late:
            self._tell(name, tool, marks, begun, over[1] if over else written)
        return written

    def _tell(self, name, tool, marks, begun, ended):
        """Writes a run that was read from a log into the history."""
        begun, used = min(begun, ended), {r["id"] for r in self.state["runs"].get(name, ())}
        plain = number = f"{self.local(begun).strftime('%Y%m%d-%H%M%S')}-{name}-log"
        while number in used:
            number = f"{plain}{len(number) - len(plain) + 2}"
        self._history({"id": number, "addon": name, "action": "", "by": "itself", "asked": begun, "started": begun, "ended": ended, "exit": None, "why": "",
                       "state": judge.outcome(self._rules(name), marks, None), "facts": marks["facts"]})
        self.state["runs"][name].sort(key=lambda r: r["asked"], reverse=True)

    @staticmethod
    def _time(text, last, written):
        """A time that stands in the log. A container often writes another zone than ours: its last line was written when
        the file was, and what lies between the two is the difference of the zones, in quarters of an hour."""
        try:
            at, last = (time.mktime(time.strptime(t, "%Y-%m-%d %H:%M:%S")) for t in (text, last))
        except ValueError:
            return None
        zone = round((written - last) / 900) * 900
        if abs(written - last - zone) <= 60 and abs(zone) <= 14 * 3600:
            at += zone
        return at if at <= written else None

    # ---- results

    def shown(self, read, name, *more, instead):
        """For a page. One file that cannot be opened just now does not take the others along: the page says which it is.
        Whatever writes to the file reads it without this, and stops."""
        try:
            return read(name, *more)
        except OSError as error:
            self.unread[name] = {"code": "unread", "file": f"{name}/{os.path.basename(error.filename or '')}", "detail": error.strerror or str(error)[:200]}
            return instead

    def result(self, name) -> dict:
        if name not in self.results:
            try:
                self.results[name] = store.read_json(self.folder(name, "result.json"), {})
            except store.Damaged as error:
                self.notes.append({"code": "damaged", "file": f"{name}/result.json", "detail": str(error)})
                self.results[name] = {}
        return self.results[name]

    def _take(self, name, raw, now):
        """The new findings, with the files that go with them. When a count fell far, both wait to be accepted."""
        new = judge.result(raw)
        new["taken"] = now
        if fell := judge.shrunk(self.result(name), new):
            store.write_json(self.folder(name, "held.json"), {"result": new, "fell": fell})
            shutil.rmtree(self.folder(name, "held"), ignore_errors=True)
            self._copy_files(name, "work", "held")
            return "look"
        self._put(name, new, "work")
        return None

    def _copy_files(self, name, source, target):
        for file in self.tools[name].get("files", ()):
            path = self.folder(name, source, file)
            if os.path.isfile(path):
                store.write(self.folder(name, target, file), store.read(path))

    def _put(self, name, new, source):
        seen = self._seen(name)
        keys = {self.mark(r) for r in new["rows"] if r["level"] != "info"}
        fresh = set() if seen["known"] is None else (set(seen["fresh"]) & keys) | (keys - set(seen["known"]))
        store.write_json(self.folder(name, "seen.json"), {"known": sorted(keys | set(seen["known"] or ())), "fresh": sorted(fresh)})
        store.write_json(self.folder(name, "result.json"), new)
        self.results[name] = new
        self.shelf.checked = self.clock()   # it may speak of films that came after the library was read
        self._copy_files(name, source, "out")
        if os.path.exists(self.folder(name, "held.json")):
            os.remove(self.folder(name, "held.json"))

    def held(self, name):
        try:
            return store.read_json(self.folder(name, "held.json"))
        except store.Damaged:
            return None

    def accept(self, name, yes: bool):
        held = self.held(name)
        if not held:
            raise Refused("nothing_held")
        if yes:
            self._put(name, held["result"], "held")
        else:
            os.remove(self.folder(name, "held.json"))
        for run in self.state["runs"].get(name, ()):
            if run["state"] == "look":   # it did end well; what it brought has been looked at
                run["state"] = "finished"
        self.save_state()

    @staticmethod
    def mark(row) -> str:
        return "|".join([row["group"], row["id"], *(n["code"] for n in row["notes"])])

    def _seen(self, name) -> dict:
        try:
            table = store.read_json(self.folder(name, "seen.json"), {})
        except store.Damaged:
            table = {}
        return {"known": table.get("known"), "fresh": table.get("fresh", [])}

    def fresh(self, name) -> set:
        return set(self._seen(name)["fresh"])

    def new(self, name, now) -> int:
        """How many of the open findings nobody has seen yet, of the sections that are shown: of another one the pages could not
        tell what is new."""
        fresh, off = self.fresh(name), sections.off(self)
        return sum(self.mark(r) in fresh and sections.of_row(r, self.tools[name].get("ignore")) not in off for r in self.findings(name, now)) if fresh else 0

    def all_seen(self):
        for name in self.tools:
            seen = self._seen(name)
            if seen["fresh"]:
                store.write_json(self.folder(name, "seen.json"), {**seen, "fresh": []})

    def aside(self, name, now) -> dict:
        """{group: {id: {"codes": {code: until when, or None for good}, "title", "where", "at"}}} without what has run
        out. Each code has its own limit: a second finding on the same file is a decision of its own."""
        try:
            table = store.read_json(self.folder(name, "aside.json"), {})
        except store.Damaged as error:
            self.notes.append({"code": "damaged", "file": f"{name}/aside.json", "detail": str(error)})
            os.replace(self.folder(name, "aside.json"), self.folder(name, f"aside.damaged-{int(now)}.json"))
            table = {}
        for part in table.values():
            for number, entry in list(part.items()):
                entry["codes"] = {c: until for c, until in entry["codes"].items() if not until or until > now}
                if not entry["codes"]:
                    del part[number]
        return table

    def put_aside(self, name, now) -> dict:
        """The same as the checker reads it."""
        return {g: {i: list(e["codes"]) for i, e in part.items()} for g, part in self.aside(name, now).items() if part}

    @staticmethod
    def codes(row) -> list:
        return [n["code"] for n in row["notes"]] or [""]   # a row that says nothing more is left out as a whole

    def set_aside(self, name, group, number, days, now) -> dict:
        """Leaves out what the row says now, and gives back what was decided about it before."""
        row = next((r for r in self.result(name).get("rows", ()) if r["group"] == group and r["id"] == number), None)
        if not row:
            raise Refused("no_row")
        table = self.aside(name, now)
        old = table.setdefault(group, {}).get(number, {"codes": {}})["codes"]
        limit, section = now + days * 86400 if days else None, sections.of_row(row, self.tools[name].get("ignore"))
        table[group][number] = {"codes": {**old, **{c: None if old.get(c, 0) is None else limit for c in self.codes(row)}}, "title": row["title"], "where": row["where"], "at": now, **({"section": section} if section else {})}
        store.write_json(self.folder(name, "aside.json"), table)
        self.records.note(title=judge.in_language(row["title"], self.settings["language"]), section=section)
        return old

    def put_back(self, name, group, number, now, before=None):
        """Nothing about the row is decided any more, or only what was `before`."""
        table = self.aside(name, now)
        entry = table.get(group, {}).get(number)
        if not entry:
            raise Refused("no_row")
        entry["codes"] = dict(before or {})
        if not entry["codes"]:
            del table[group][number]
        store.write_json(self.folder(name, "aside.json"), table)
        self.records.note(title=judge.in_language(entry["title"], self.settings["language"]), section=self.section_of(name, group, entry))

    def section_of(self, name, group, entry) -> str:
        """The section of something that was left out. Before 0.8 it was not written down, and the group tells it."""
        return entry.get("section") or (sections.GROUPS.get(group, "") if self.tools[name].get("ignore") else "")

    def import_aside(self, name, given, now) -> int:
        """The ignore file of the command line, added to what is there."""
        if not isinstance(given, dict) or not self.tools[name].get("ignore"):
            raise Refused("not_a_list")
        table, count = self.aside(name, now), 0
        for group, part in given.items():
            if group == "unknown_codes":
                continue
            if group not in GROUPS or not isinstance(part, dict):   # the check stops at a file with another one in it
                raise Refused("not_a_list")
            shape = r"\d+( \d+)*" if group == "gaps" else r"[a-z_]{1,40}"
            for number, codes in part.items():
                if not isinstance(codes, list) or not codes or not re.fullmatch(r"\d+:\d+" if group == "gaps" else r"\d+", str(number)) or not all(re.fullmatch(shape, str(c)) for c in codes):
                    raise Refused("not_a_list")
                entry = table.setdefault(group, {}).setdefault(number, {"codes": {}, "title": "", "where": "", "at": now})
                added = [str(c) for c in codes if str(c) not in entry["codes"]]
                entry["codes"].update(dict.fromkeys(map(str, codes)))
                count += bool(added)
        store.write_json(self.folder(name, "aside.json"), table)
        self.records.note(count=count)
        return count

    def findings(self, name, now) -> list:
        """The rows that are open: one put aside since the last run is gone from the list at once."""
        aside = self.aside(name, now)
        return [r for r in self.result(name).get("rows", ()) if not set(self.codes(r)) <= set(aside.get(r["group"], {}).get(r["id"], {}).get("codes", ()))]

    def published(self, secret, name, file):
        """A file for another program, under an address that only who was given it knows."""
        if not secrets.compare_digest(secret.encode(), self.settings["out"].encode()) or file not in self.tools.get(name, {}).get("files", ()):
            return None
        try:
            return store.read(self.folder(name, "out", file))
        except OSError:
            return None

    # ---- links and the morning message

    def look_at_links(self):
        """Called from a thread of its own, since a page that is down takes long to say so."""
        for name, tool in list(self.tools.items()):
            if tool["kind"] == "link" and self.settings["addons"].get(name, {}).get("on", True):
                self.up[name] = notify.answers(tool["page"])

    def troubles(self) -> list:
        """The tools whose last run did not end well, and for a day those that could not be set up."""
        return [name for name, runs in self.state["runs"].items() if name in self.tools and runs and (self.own(name)["on"] or runs[0]["action"] == "install" and self.clock() - (runs[0]["ended"] or 0) < 86400)
                and (runs[0]["state"] in ("failed", "unfinished", "lost", "look", "missed", "skipped", "refused") or runs[0]["state"] == "interrupted" and runs[0]["by"] == "plan")]

    def _message(self, now):
        plan, today = self.settings["message"], self.local(now)
        day = today.strftime("%Y-%m-%d")
        if not plan["on"] or not plan["url"] or self.state["message_day"] == day or today.strftime("%H:%M") < plan["time"]:
            return
        used = [n for n in self.tools if self.own(n)["on"]]
        self.unread.clear()
        new = sum(self.shown(self.new, n, now, instead=0) for n in used)
        if self.unread and today.strftime("%H:%M") == plan["time"]:
            return   # a file that cannot be opened just now: it is tried again for a minute
        bad = [n for n in used if n in self.troubles() or n in self.unread]
        self.state["message_day"] = day
        threats, fresh = self.threats.morning()
        if new or bad or fresh:   # the files that were there yesterday already are told of with something new, and are no reason to write again
            text = notify.text(self.settings["language"], new, [self.tools[n]["name"] for n in bad], threats)
            self.threats.said(now)
            threading.Thread(target=notify.send, args=(plan["url"], text), daemon=True).start()
        self.save_state()
