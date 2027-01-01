# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The other programs: what each does now, and the few things that can be done in it from here. All are told in one shape,
so that one page draws them all. Of an answer only what is shown is kept: the rest of it holds logins, addresses with a
key in them, and what somebody else in the house watches."""
from __future__ import annotations

import hashlib
import html
import http.client
import json
import math
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from urllib.parse import quote, urlencode, urlsplit

from . import judge, sections, store, wire
from .records import undone
from .rhythm import REFUSED, ROUND
from .wire import Silent

ORDER = ("transmission", "radarr", "sonarr", "lidarr", "prowlarr", "bazarr", "jackett", "sabnzbd", "slskd", "plex")
PORTS = {"transmission": 9091, "radarr": 7878, "sonarr": 8989, "lidarr": 8686, "prowlarr": 9696, "bazarr": 6767, "jackett": 9117, "sabnzbd": 8080, "slskd": 5030, "plex": 32400}
NAMES = {**{name: name.capitalize() for name in ORDER}, "sabnzbd": "SABnzbd", "slskd": "slskd"}
MOMENT = 4       # the cards wait so long, all of them together
PATIENT = 8      # and a board for its parts; what takes longer is there at its next look
SMALL = 39       # so long a busy program may take to say that it is there; from wire.LARGE on it would not count as slow
KEPT = 60        # after so long a card is asked for anew
AGAIN = 15       # and after so long a server that did not answer
WAIT = 20        # so long a button waits for what may take minutes
MANY = 60        # rows of a list at a time
FORGOTTEN = 600  # a page of a list nobody turned to for so long is not kept
TRIED = 3600     # what came of a test is shown for so long
BLINK = 2        # a command of a server is looked at after so long, and then less and less often
PATIENCE = 7200  # and for so long at most
TONES = {"grabbed": "soft", "imported": "good", "deleted": "warn", "failed": "bad", "runs": "soft", "works": "good", "fails": "bad", "failing": "bad", "tested": "soft", "sync_full": "good", "sync_add": "soft", "sync_off": "warn", "rests": "warn",
         "loading": "good", "waits": "soft", "paused": "warn", "done": "good", "busy": "soft", "plays": "good", "scans": "soft", "now": "good"}
EVENTS = [("imported", re.compile("Imported$")), ("deleted", re.compile("FileDeleted$")), ("failed", re.compile("Failed$")), ("grabbed", re.compile("^grabbed$"))]


# ---- what an answer says

def sentence(text) -> str:
    """What a server says in words of its own, without the addresses in it and without what looks like a key."""
    return judge.blank(wire.clean(" ".join(str(text or "").split()), 300))


def told(data) -> str:
    """The sentence in an answer that is an error: JSON of several shapes, the XML of Jackett or a line of text. A page of a browser has none."""
    text = data.decode("utf-8", "replace").strip()
    try:
        one = json.loads(text)
    except (ValueError, RecursionError):
        found = re.search(r'<error [^<>]*description="([^"]*)"', text)
        return sentence(html.unescape(found[1])) if found else "" if text.startswith("<") else sentence(text)
    one = one[0] if isinstance(one, list) and one else one
    if isinstance(one, dict):
        one = next((one[k] for k in ("errorMessage", "message", "error", "detail", "title") if isinstance(one.get(k), str) and one[k]), "")
    return sentence(one) if isinstance(one, str) else ""


def tree(data) -> ET.Element:
    """The XML of an answer. With a DOCTYPE a few lines can be made to grow into gigabytes, and no server here sends one."""
    text = data.decode("utf-8-sig")
    if re.search(r"<!(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("a DOCTYPE")
    return ET.fromstring(text)


def when(text):
    """A time as the servers write it, in seconds. None for none, and for the year 1, which some of them write for never."""
    found = re.fullmatch(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?", str(text or ""))
    try:
        at = datetime.fromisoformat(f"{found[1]}T{found[2]}{'+00:00' if found[3] in (None, 'Z') else found[3]}").timestamp() if found else 0
    except (ValueError, OverflowError):
        at = 0
    return int(at) if at > 0 else None


def amount(text, times=1):
    """A number that a server wrote as a text."""
    try:
        return round(float(text) * times)
    except (TypeError, ValueError, OverflowError):
        return None


def finite(value) -> bool:
    """Python reads NaN and numbers of any length out of JSON, and a browser does not."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 2**63


def percent(value):
    return max(0, min(100, round(value, 1))) if finite(value) else None


def site(address) -> str:
    """The name of a site, and nothing else of its address."""
    try:
        return urlsplit(str(address or "")).hostname or ""
    except ValueError:
        return ""


def fact(name, value, kind="number"):
    """One number of a program; None for what it did not say. A time is in seconds since 1970, a day too, as its noon in
    London, so that it is the same day nearly everywhere; a speed in bytes a second."""
    if kind == "text":
        value = wire.clean(value, 120)
        return {"id": name, "value": value, "kind": kind} if value else None
    return {"id": name, "value": value, "kind": kind} if finite(value) else None


def cut(rows, start=0, words="") -> dict:
    """A part of a list, from those that have all the words."""
    wanted = words.casefold().split()
    rows = [r for r in rows if all(w in f"{r['title']} {r['sub']}".casefold() for w in wanted)] if wanted else rows
    start = min(start, max(0, len(rows) - 1) // MANY * MANY)   # the list may have become shorter meanwhile
    return {"count": len(rows), "start": start, "rows": rows[start:start + MANY]}


def total(rows, *keys):
    return sum(r[k] for r in rows for k in keys if isinstance(r.get(k), (int, float)))


# ---- one program

class App(wire.Wire):
    """One program. Its board has parts, and each is one question: `ask_<part>` puts it and keeps of the answer what is shown.
    `AGES` says after how many seconds each is asked again, `CARD` which of them its card needs, the first of these being
    the one that tells whether it lets the desk in, and `PAGED` which are lists that the server itself cuts into pages."""
    HEAD, START, KIND, AGES, CARD, PAGED = "X-Api-Key", "/", "application/json", {}, (), ()
    ACTS = {}       # what can be done: {name: (whether it has to be confirmed, tone)}
    COMMANDS = {}   # those of them that are a command of the server
    LISTS, ROWS = {}, {}   # the section of a list that holds titles of one, and of what is done with a row of it
    TALLIES = {}   # and of a figure that counts what one has. How it goes, how fast and what is free is told whatever is hidden

    def __init__(self, name, url, key, about=None, house=None):
        super().__init__(NAMES[name], url, {self.HEAD: key} if self.HEAD else {}, self.START)
        self.name, self.key, self.about, self.house = name, key, about or {}, house
        if house:
            self.heard = house.desk.records.heard
        self.lock, self.kept, self.busy, self.doing, self.tried = threading.RLock(), {}, {}, set(), {}

    # ---- asking

    def fault(self, error) -> Silent:
        try:
            data = wire.whole(error, 5, 200_000)
        except (OSError, http.client.HTTPException):
            data = b""
        silent = Silent("key_refused", self.label) if error.code in (401, 403) else Silent("server_said", told(data) or str(error.code))
        silent.status, silent.told, silent.data = error.code, str(error.code), data
        return silent

    def strange(self, itself="") -> Silent:
        """What answers at this address is another program; `itself` is how it calls itself."""
        silent = Silent("other_server", self.label)
        silent.status, silent.told = 200, itself
        return silent

    def read(self, call, body=None, method=None, timeout=None, order=None, **query) -> bytes:
        call += "?" + urlencode(query) if query else ""
        order = (method or ("GET" if body is None else "POST")) != "GET" if order is None else order
        try:
            with self.open(call, body, method, timeout, self.KIND, order=order) as answer:
                return wire.whole(answer, timeout or wire.USUAL)
        except TimeoutError:
            raise self.broke("server_slow", order) from None
        except (OSError, http.client.HTTPException):
            raise self.broke("server_silent", order) from None

    def ask(self, call, body=None, method=None, timeout=None, order=None, **query):
        data = self.read(call, body, method, timeout, order, **query)
        try:
            return wire.read(data) if data.strip() else {}
        except (ValueError, RecursionError):
            raise self.strange() from None

    def rows_of(self, call, **query) -> list:
        """The same, where only a list is an answer of this program."""
        return self.whole_list(self.ask(call, **query))

    def whole_list(self, data) -> list:
        if not isinstance(data, list):
            raise self.strange()
        return data

    def keys(self, names, only="", start=0, words="") -> list:
        return [(n, *((start, words) if n == only else (0, ""))) if n in self.PAGED else (n,) for n in names]

    def begin(self, parts, now, age=None) -> list:
        """Asks for what is not known well enough, each part in a thread of its own, and gives the threads that are at it.
        One that is asked for already is not asked for twice, however slowly it comes."""
        with self.lock:
            for part in [p for p, one in self.kept.items() if p[0] in self.PAGED and p not in parts and now - one["at"] > FORGOTTEN]:
                del self.kept[part]
            for part in parts:
                one, good = self.kept.get(part), age or self.AGES[part[0]]
                if one and one["fault"]:   # some write a warning whenever a wrong key comes, so such a one is not asked again soon
                    good = max(good, KEPT) if one["fault"][0] == "key_refused" else min(good, AGAIN)
                if part not in self.busy and not (one and 0 <= now - one["at"] < good):
                    thread = threading.Thread(target=self._fill, args=(part, now), daemon=True)
                    self.busy[part] = thread, time.monotonic()
                    thread.start()
            return [self.busy[part] for part in parts if part in self.busy]

    def _fill(self, part, now):
        """Of a part that is not answered, what was said last stays."""
        value, fault, last = None, None, self.kept.get(part)
        try:
            value = getattr(self, "ask_" + part[0])(*part[1:])
        except Exception as error:
            if getattr(error, "status", 0) != 404 or part[0] == self.CARD[0]:   # an older version of a program may not have it
                fault = getattr(error, "code", "server_said"), getattr(error, "detail", "")
            if not isinstance(error, (Silent, self.house.refused)) and not (last and last["fault"]):   # an answer of another shape, told once
                self.house.trouble(f"{self.name}: {store.fault(error)}")
        with self.lock:
            if self.busy.get(part, (None,))[0] is threading.current_thread():   # otherwise something was changed since it was asked
                self.kept[part] = {"at": now, "value": last["value"] if fault and last else value, "fault": fault}
                del self.busy[part]

    def forget(self):
        """After a change everything is asked anew, and what was asked before it does not count."""
        with self.lock:
            self.busy = {}
            for one in self.kept.values():
                one["at"] = -math.inf

    def known(self, parts) -> dict:
        with self.lock:
            return {part[0]: self.kept[part]["value"] if part in self.kept else None for part in parts}

    # ---- telling

    def called(self, number, where="") -> str:
        """The title of a row, by what the lists say of it. Rows of two lists can have one number."""
        with self.lock:
            values = [one["value"] for part, one in self.kept.items() if not where or part[0] == where]
        for rows in (v.get("rows") if isinstance(v, dict) else v for v in values):
            for r in rows if isinstance(rows, list) else ():
                if isinstance(r, dict) and str(r.get("id")) == number:
                    return str(r.get("title") or r.get("name") or "")
        return ""

    def row(self, number, title, sub="", facts=(), state="", on=None, acts=(), part=None) -> dict:
        return {"id": str(number), "title": wire.clean(title, 300), "sub": wire.clean(sub, 300), "facts": [f for f in facts if f], "state": {"id": state, "tone": TONES[state]} if state else None,
                "on": on, "acts": self.deeds(acts), "part": part}

    def deeds(self, acts) -> list:
        return [{"id": what, "ask": self.ACTS[what][0], "tone": self.ACTS[what][1]} for what in acts]

    def version(self, got) -> str:
        return str((got.get("status") or {}).get("version") or "")[:40]

    def facts(self, got) -> list:
        """The most telling first: a card has room for three."""
        return []

    def figures(self, got) -> list:
        """Those of them that may be told."""
        off = sections.off(self.house.desk)
        return [f for f in self.facts(got) if f and self.TALLIES.get(f["id"]) not in off]

    def problems(self, got) -> list:
        return [p for p in got.get("health") or () if p["text"]]

    def acts(self, got):
        return [what for what in self.ACTS if what in self.COMMANDS]

    def lists(self, got) -> list:
        """(part, rows, what can be done with all of them, whether it can be searched). Where the rows of a list are not all
        of one section, each has a word `of`, which `owner` reads and which stays here."""
        return []

    def owner(self, row) -> str:
        """The section a row belongs to, or "" when it belongs to none or nobody can tell."""
        return row.get("of") or ""

    def meant(self, what, number) -> str:
        """The section of the row that something is to be done with."""
        return self.ROWS.get(what, "")

    def card(self) -> dict:
        parts = self.keys(self.CARD)
        first, got = self.kept.get(parts[0]), self.known(parts)
        state = "asking" if not first else "up" if not first["fault"] else "refused" if first["fault"][0] == "key_refused" else "silent"
        return {"set": True, "state": state, "why": first["fault"][0] if first and first["fault"] else "", "version": self.version(got), "facts": self.figures(got)[:3] if state == "up" else [], "problems": len(self.problems(got)) if state == "up" else 0}

    def board(self, now, only="", start=0, words="") -> dict:
        parts = self.keys(self.AGES, only, start, words)
        for thread, began in self.begin(parts, now):
            thread.join(max(0, began + PATIENT - time.monotonic()))
        got, lists, off, hidden = self.known(parts), [], sections.off(self.house.desk), set()
        with self.lock:
            faults = [(*self.kept[p]["fault"], p[0]) for p in parts if p in self.kept and self.kept[p]["fault"]] + [("server_slow", "", p[0]) for p in parts if p not in self.kept]
        mute = {part for *_, part in faults if sections.PROGRAMS.get(self.name) in off or self.LISTS.get(part) in off}   # what is said of these can be a path with a title in it
        said = [{"tone": "warn", "text": text} for text in dict.fromkeys(text for code, text, part in faults if code == "server_said" and part not in mute) if text and not text.isdigit()]
        for name, rows, acts, searched in self.lists(got):
            if self.LISTS.get(name) in off:
                hidden.add(self.LISTS[name])
            elif rows is not None:   # one that was never answered is not shown as an empty one
                every = [(r, self.owner(r)) for r in (rows["rows"] if name in self.PAGED else rows)]
                told = [{k: v for k, v in r.items() if k != "of"} for r, of in every if of not in off]
                hidden |= {of for _, of in every if of in off}
                page = {**rows, "rows": told, "count": max(0, rows["count"] - len(every) + len(told)) if finite(rows["count"]) else 0} if name in self.PAGED else cut(told, *((start, words) if name == only else ()))
                lists.append({"id": name, "count": page["count"] if finite(page["count"]) else 0, "start": page["start"], "rows": page["rows"], "acts": self.deeds(acts), "words": searched})
        return {"version": self.version(got), "silent": faults[0][0] if faults else "", "facts": self.figures(got), "problems": said + self.problems(got), "acts": self.deeds(self.acts(got) if any(got.values()) else ()), "lists": lists, "hidden": [s for s in sections.NAMES if s in hidden]}

    # ---- doing

    def do(self, what, number, value) -> str:
        if what in self.COMMANDS:
            return self.command(self.COMMANDS[what])
        return getattr(self, "do_" + what)(number, value) or ""

    def number(self, given) -> int:
        if not re.fullmatch(r"[0-9]{1,9}", given):
            raise self.house.refused("gone")
        return int(given)

    def beside(self, key, work, wait=None) -> str:
        """Does what may take minutes in a thread, so that a page does not wait for ever: what comes of it soon is the answer,
        and otherwise it goes on, and the book of the desk is told its end. The same is not begun a second time meanwhile."""
        records = self.house.desk.records
        with self.lock:
            if key in self.doing:
                records.end(records.at_it(), "refused", "already")
                return "goes_on"
            self.doing.add(key)
        end, left = [], []

        def run():
            try:
                came = work()
            except Exception as error:
                came = error
            with self.lock:
                end.append(came)
                self.doing.discard(key)
            self.forget()
            if left:   # nobody waits for the answer any more
                self.house.ended(left[0], f"{self.name}: {key[0]}", came)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        thread.join(WAIT if wait is None else wait)
        with self.lock:
            if not end:
                left.append(records.keep())
                return "goes_on"
        if isinstance(end[0], Exception):
            raise end[0]
        return end[0]

    def test_of(self, key, number, question) -> str:
        """Tries one site: `question` gives how many things it found, where that is known. What came of it stands in its row for a while."""
        def work():
            try:
                found = question()
            except Silent as error:
                if error.code == "server_said":
                    self.tried[number] = {"state": "fails", "said": error.detail, "found": None, "at": self.house.desk.clock()}
                raise
            self.tried[number] = {"state": "works", "said": "", "found": found, "at": self.house.desk.clock()}
            return "works"
        return self.beside((key, number), work)

    def tests(self, number) -> dict:
        """What is known of one site from its tests."""
        last = self.tried.get(number)
        last = last if last and self.house.desk.clock() - last["at"] < TRIED else {"state": "", "said": "", "found": None}
        return {**last, "state": "tested"} if ("test", number) in self.doing or ("test_all", 0) in self.doing else last


# ---- Radarr and its family

class Arr(App):
    """Radarr, Sonarr, Lidarr and Prowlarr were made from one another: the same questions, and commands with a name."""
    START = "/api/v3/"
    AGES = {"status": 60, "health": 60, "queue": 10, "missing": 60, "disks": 60, "tasks": 10, "history": 30}
    CARD = ("status", "health", "queue", "missing", "disks")
    COMMANDS = {"rss": "RssSync", "refresh_queue": "RefreshMonitoredDownloads", "backup": "Backup", "search_missing": "MissingMoviesSearch"}
    ACTS = {"rss": (False, ""), "refresh_queue": (False, ""), "backup": (False, ""), "search_missing": (True, ""), "run": (False, "")}
    LISTS, TALLIES = {"history": "films"}, {"queue": "films", "missing": "films"}

    def command(self, name, **more) -> str:
        made = self.ask("command", {"name": name, **more})
        self.house.follow(self, made.get("id") if isinstance(made, dict) else None)
        return "begun"

    def ask_status(self):
        about = self.ask("system/status", timeout=SMALL)
        if str(about.get("appName", "")).lower() != self.name:
            raise self.strange(str(about.get("appName", ""))[:40])
        return {"version": about.get("version")}

    def ask_health(self):
        """One about a film that its catalogue does not know any more has its title."""
        return [{"tone": "bad" if h.get("type") == "error" else "warn", "text": sentence(h.get("message")), "named": str(h.get("source") or "").startswith("Removed")} for h in self.rows_of("health") if h.get("type") != "ok"]

    def problems(self, got):
        told = sections.holds(self.house.desk, self.name)
        return [{k: p[k] for k in ("tone", "text")} for p in super().problems(got) if told or not p["named"]]

    def ask_queue(self):
        return self.ask("queue/status").get("totalCount")

    def ask_missing(self):
        return self.ask("wanted/missing", page=1, pageSize=1, monitored="true").get("totalRecords")

    def ask_disks(self):
        """What is free where the library lies. A container tells of several disks, and that is the largest of them."""
        return max(self.rows_of("diskspace"), key=lambda d: d.get("totalSpace") or 0, default={}).get("freeSpace")

    def ask_tasks(self):
        running = {c.get("name") for c in self.rows_of("command") if c.get("status") in ("queued", "started")}
        rows = [self.row(t["taskName"], t["name"], facts=[fact("last", when(t.get("lastExecution")), "time"), fact("next", when(t.get("nextExecution")), "time")], state="runs" if t["taskName"] in running else "", acts=["run"]) for t in self.rows_of("system/task")]
        return sorted(rows, key=lambda r: r["title"].casefold())

    def ask_history(self):
        """Its last events. What else a server tells of each stays here: the address of a download has a key in it."""
        out = []
        with_ = {"includeMovie": "true"} if self.name == "radarr" else {"includeSeries": "true", "includeEpisode": "true"}
        for r in self.ask("history", page=1, pageSize=100, sortKey="date", sortDirection="descending", **with_).get("records") or ():
            event = next((name for name, pattern in EVENTS if pattern.search(r.get("eventType") or "")), "")
            if event:
                film, series, episode, release = r.get("movie"), r.get("series"), r.get("episode") or {}, r.get("sourceTitle") or ""
                title = f"{film.get('title')} ({film.get('year')})" if film else f"{series.get('title')} S{episode.get('seasonNumber') or 0:02d}E{episode.get('episodeNumber') or 0:02d}" if series else release
                out.append(self.row(r["id"], title, release if release != title else "", [fact("at", when(r.get("date")), "time"), fact("quality", ((r.get("quality") or {}).get("quality") or {}).get("name"), "text")], event))
        return out[:MANY]

    def facts(self, got):
        return [fact("queue", got.get("queue")), fact("missing", got.get("missing")), fact("free", got.get("disks"), "size")]

    def lists(self, got):
        return [("tasks", got["tasks"], (), False), ("history", got["history"], (), True)]

    def do_run(self, number, value):
        if number not in {t["id"] for t in self.ask_tasks()}:
            raise self.house.refused("gone")
        return self.command(number)


class Sonarr(Arr):
    COMMANDS, LISTS, TALLIES = {**Arr.COMMANDS, "search_missing": "MissingEpisodeSearch"}, {"history": "series"}, {"queue": "series", "missing": "series"}


class Lidarr(Arr):
    START = "/api/v1/"
    AGES = {"status": 60, "health": 60, "queue": 10, "missing": 60, "disks": 60, "artists": 120, "tasks": 10}
    PAGED = ("missing",)
    COMMANDS = {**Arr.COMMANDS, "search_missing": "MissingAlbumSearch"}
    ACTS = {**Arr.ACTS, "refresh": (False, ""), "search_artist": (True, ""), "search": (False, ""), "switch": (False, "")}
    LISTS, ROWS = {"artists": "music", "missing": "music"}, dict.fromkeys(("refresh", "search_artist", "search", "switch"), "music")
    TALLIES = dict.fromkeys(("queue", "missing", "artists", "followed"), "music")

    def ask_artists(self):
        rows = []
        for a in self.rows_of("artist"):
            about = a.get("statistics") or {}
            rows.append(self.row(a["id"], a["artistName"], a.get("disambiguation"), [fact("albums", about.get("albumCount")), fact("songs", about.get("trackFileCount")), fact("size", about.get("sizeOnDisk"), "size")], on=bool(a.get("monitored")),
                                 acts=["refresh", "search_artist"], part=percent(about.get("percentOfTracks"))))
        return sorted(rows, key=lambda r: r["title"].casefold())

    def ask_missing(self, start, words):
        found = self.ask("wanted/missing", page=start // MANY + 1, pageSize=MANY, sortKey="albums.releaseDate", sortDirection="descending", monitored="true", includeArtist="true")
        rows = [self.row(a["id"], a["title"], (a.get("artist") or {}).get("artistName"), [fact("out", when(f"{str(a.get('releaseDate'))[:10]}T12:00:00Z"), "day")], acts=["search"]) for a in found.get("records") or ()]
        return {"count": found.get("totalRecords") or 0, "start": start, "rows": rows}

    def facts(self, got):
        artists = got.get("artists")
        return [fact("queue", got.get("queue")), fact("missing", (got.get("missing") or {}).get("count")), fact("free", got.get("disks"), "size"),
                *((fact("artists", len(artists)), fact("followed", sum(a["on"] for a in artists))) if artists is not None else ())]

    def lists(self, got):
        return [("artists", got["artists"], (), True), ("missing", got["missing"], (), False), ("tasks", got["tasks"], (), False)]

    def do_refresh(self, number, value):
        return self.command("RefreshArtist", artistId=self.number(number))

    def do_search_artist(self, number, value):
        return self.command("ArtistSearch", artistId=self.number(number))

    def do_search(self, number, value):
        return self.command("AlbumSearch", albumIds=[self.number(number)])

    def do_switch(self, number, value):
        self.ask("artist/editor", {"artistIds": [self.number(number)], "monitored": value}, "PUT")


class Prowlarr(Arr):
    START, LISTS, TALLIES = "/api/v1/", {}, {}
    AGES = {"status": 60, "health": 60, "indexers": 30, "resting": 30, "asked": 120, "apps": 120}
    CARD = ("status", "health", "indexers", "resting")
    COMMANDS = {"sync": "ApplicationIndexerSync"}
    ACTS = {"sync": (False, ""), "test_all": (False, ""), "test": (False, ""), "switch": (False, "")}
    PRIVACY = {"semiPrivate": "semi_private"}
    SYNC = {"fullSync": "sync_full", "addOnly": "sync_add", "disabled": "sync_off"}

    def ask_indexers(self):
        """Without `fields`, which hold the logins of the sites."""
        rows = [{"id": int(i["id"]), "name": i["name"], "on": bool(i.get("enable")), "privacy": self.PRIVACY.get(i.get("privacy"), i.get("privacy")), "site": site((i.get("indexerUrls") or [""])[0])} for i in self.rows_of("indexer")]
        return sorted(rows, key=lambda i: i["name"].casefold())

    def ask_resting(self):
        """The sites it leaves alone for a while, since they did not answer: {number: until when}"""
        return {r["indexerId"]: when(r.get("disabledTill")) for r in self.rows_of("indexerstatus")}

    def ask_asked(self):
        return {r["indexerId"]: (total([r], "numberOfQueries", "numberOfRssQueries", "numberOfAuthQueries"), total([r], "numberOfGrabs"), total([r], *(k for k in r if k.startswith("numberOfFailed")))) for r in self.ask("indexerstats").get("indexers") or ()}

    def ask_apps(self):
        return [self.row(a["id"], a["name"], a.get("implementationName") if a.get("implementationName") != a["name"] else "", state=self.SYNC.get(a.get("syncLevel"), "")) for a in self.rows_of("applications")]

    def facts(self, got):
        rows, resting, asked = got.get("indexers"), got.get("resting"), got.get("asked")
        return [*((fact("indexers_on", sum(i["on"] for i in rows)), fact("failing", None if resting is None else len(resting)), fact("indexers_off", sum(not i["on"] for i in rows))) if rows is not None else ()),
                *((fact(name, sum(one[n] for one in asked.values())) for n, name in enumerate(("questions", "grabs", "failures"))) if asked is not None else ())]

    def lists(self, got):
        rows = None if got["indexers"] is None else []
        resting, asked = got["resting"] or {}, got["asked"] or {}
        for i in got["indexers"] or ():
            test, (questions, grabs, failures) = self.tests(i["id"]), asked.get(i["id"], (None, None, None))
            rows.append(self.row(i["id"], i["name"], test["said"] or i["site"], [fact("privacy", i["privacy"], "text"), fact("questions", questions), fact("grabs", grabs), fact("failures", failures), fact("until", resting.get(i["id"]), "time")],
                                 test["state"] if test["state"] == "tested" else "failing" if i["id"] in resting else test["state"], i["on"], ["test"]))
        return [("indexers", rows, ["test_all"], True), ("apps", got["apps"], (), False)]

    def do_switch(self, number, value):
        """The server wants the whole description back, and tries the site before it is kept unless it is told not to."""
        one = self.ask(f"indexer/{self.number(number)}")
        self.ask(f"indexer/{one['id']}", {**one, "enable": value}, "PUT", forceSave="true")

    def do_test(self, number, value):
        one = self.ask(f"indexer/{self.number(number)}")

        def question():
            self.ask("indexer/test", one, "POST", timeout=180)
        return self.test_of("test", one["id"], question)

    def do_test_all(self, number, value):
        def work():
            try:
                rows = self.ask("indexer/testall", method="POST", timeout=1800)
            except Silent as error:   # one bad site makes an error of the whole answer, and which one it was stands in it
                try:
                    rows = json.loads(getattr(error, "data", b""))
                except (ValueError, RecursionError):
                    rows = None
                if not isinstance(rows, list):
                    raise error from None
            bad = {r["id"]: r.get("validationFailures") or [{}] for r in rows if not r.get("isValid", not r.get("validationFailures"))}
            for r in rows:
                self.tried[r["id"]] = {"state": "fails" if r["id"] in bad else "works", "said": sentence(bad[r["id"]][0].get("errorMessage")) if r["id"] in bad else "", "found": None, "at": self.house.desk.clock()}
            return "some_fail" if bad else "works"
        return self.beside(("test_all", 0), work)


# ---- the others

class Bazarr(App):
    HEAD, START = "X-API-KEY", "/api/"
    AGES = {"status": 600, "badges": 30, "health": 60, "films": 60, "episodes": 60, "providers": 30, "tasks": 10}
    CARD, PAGED = ("status", "badges", "health"), ("films", "episodes")
    ACTS = {"search": (False, ""), "search_series": (False, ""), "reset": (False, ""), "run": (False, "")}
    LISTS, ROWS = {"films": "films", "episodes": "series"}, {"search": "films", "search_series": "series"}
    TALLIES = {"films_lack": "films", "episodes_lack": "series"}

    def ask_status(self):
        about = self.ask("system/status", timeout=SMALL).get("data")
        if not isinstance(about, dict) or not about.get("bazarr_version"):
            raise self.strange()
        return {"version": about["bazarr_version"]}

    def ask_badges(self):
        about = self.ask("badges")
        return {k: about.get(k) for k in ("movies", "episodes", "providers")}

    def ask_health(self):
        return [{"tone": "warn", "text": sentence(f"{h.get('object')}: {h.get('issue')}")} for h in self.ask("system/health").get("data") or ()]

    @staticmethod
    def _lacks(one):
        return ", ".join(str(s.get("name")) for s in one.get("missing_subtitles") or ())

    def ask_films(self, start, words):
        found = self.ask("movies/wanted", start=start, length=MANY)
        return {"count": found.get("total") or 0, "start": start, "rows": [self.row(m["radarrId"], m["title"], self._lacks(m), acts=["search"]) for m in found.get("data") or ()]}

    def ask_episodes(self, start, words):
        found = self.ask("episodes/wanted", start=start, length=MANY)
        rows = [self.row(f"{e['sonarrSeriesId']}-{e['sonarrEpisodeId']}", f"{e['seriesTitle']} {e.get('episode_number') or ''}".strip(), " · ".join(filter(None, (e.get("episodeTitle"), self._lacks(e)))), acts=["search_series"]) for e in found.get("data") or ()]
        return {"count": found.get("total") or 0, "start": start, "rows": rows}

    def ask_providers(self):
        rows = []
        for p in self.ask("providers").get("data") or ():
            well = p.get("status") in ("Good", "", None)
            rows.append(self.row(p["name"], p["name"], "" if well else sentence(p["status"]), [] if well or p.get("retry") in ("-", None) else [fact("retry", p["retry"], "text")], "works" if well else "rests"))
        return rows

    def ask_tasks(self):
        rows = [self.row(t["job_id"], t["name"], t.get("interval"), [fact("next", t.get("next_run_in"), "text")], "runs" if t.get("job_running") else "", acts=["run"]) for t in self.ask("system/tasks").get("data") or ()]
        return sorted(rows, key=lambda r: r["title"].casefold())

    def facts(self, got):
        about = got.get("badges") or {}
        return [fact("films_lack", about.get("movies")), fact("episodes_lack", about.get("episodes")), fact("providers_rest", about.get("providers"))]

    def lists(self, got):
        return [("films", got["films"], (), False), ("episodes", got["episodes"], (), False), ("providers", got["providers"], ["reset"], False), ("tasks", got["tasks"], (), False)]

    def _look_for(self, kind, **which) -> str:
        def work():
            self.ask(kind, method="PATCH", timeout=900, **which, action="search-missing")
            return "looked"
        return self.beside((kind, *which.values()), work)

    def do_search(self, number, value):
        return self._look_for("movies", radarrid=self.number(number))

    def do_search_series(self, number, value):
        """It looks for a whole series at once; for one episode it would have to be told each language."""
        return self._look_for("series", seriesid=self.number(number.partition("-")[0]))

    def do_reset(self, number, value):
        self.ask("providers", method="POST", action="reset")

    def do_run(self, number, value):
        if number not in {t["id"] for t in self.ask_tasks()}:
            raise self.house.refused("gone")
        self.ask("system/tasks", method="POST", taskid=number)
        return "begun"


class Sabnzbd(App):
    """Its key is a part of every address, so an address of it is never told or written down."""
    HEAD = ""
    AGES = {"queue": 5, "history": 20, "warnings": 30}
    CARD, PAGED = ("queue", "warnings"), ("queue", "history")
    ACTS = {"resume": (False, "go"), "pause": (False, ""), "delete": (True, "bad"), "retry": (False, ""), "forget": (False, ""), "limit": (False, ""), "clear_warnings": (False, "")}
    STATES = {"Downloading": "loading", "Paused": "paused", "Completed": "done", "Failed": "failed"}
    LIMITS = (100, 75, 50, 25)

    def fault(self, error):
        silent = super().fault(error)
        if b"ostname" in silent.data:   # it knows the key, and does not want to be called by this name
            silent.code, silent.detail = "server_said", told(silent.data)
        return silent

    def call(self, mode, **more) -> dict:
        answer = self.ask("api", mode=mode, output="json", apikey=self.key, order="name" in more or mode in ("pause", "resume", "retry"), **more)
        if not isinstance(answer, dict):
            raise self.strange()
        if answer.get("status") is False:
            raise Silent("key_refused", self.label) if "API Key" in str(answer.get("error")) else Silent("server_said", sentence(answer.get("error"))) if answer.get("error") else self.house.refused("gone")
        return answer

    @staticmethod
    def _name(text):
        """A name can have the password of its archive behind it."""
        return re.sub(r"\s*(?:\{\{.*?\}\}|password=\S*)", "", str(text or ""))

    def ask_queue(self, start=0, words=""):
        about = self.call("queue", start=start, limit=MANY, **({"search": words} if words else {})).get("queue")
        if not isinstance(about, dict) or "version" not in about:
            raise self.strange()
        rows = []
        for s in about.get("slots") or ():
            state = self.STATES.get(s.get("status"), "waits")
            rows.append({**self.row(s["nzo_id"], self._name(s.get("filename")), s.get("cat") if s.get("cat") not in ("*", "None") else "", [fact("size", amount(s.get("mb"), 2**20), "size"), fact("left", amount(s.get("mbleft"), 2**20), "size")], state,
                                    acts=["resume" if state == "paused" else "pause", "delete"], part=percent(amount(s.get("percentage")))), "of": str(s.get("cat") or "")})
        limit = amount(about.get("speedlimit")) if amount(about.get("speedlimit_abs")) else None   # it also tells of a part of a speed that nobody entered, and then nothing is held back
        return {"count": about.get("noofslots") or 0, "start": start, "rows": rows, "version": about["version"], "paused": bool(about.get("paused")), "loads": about.get("status") == "Downloading", "all": about.get("noofslots_total", about.get("noofslots")),
                "speed": amount(about.get("kbpersec"), 1024), "left": amount(about.get("mbleft"), 2**20), "free": amount(about.get("diskspace2"), 2**30), "limit": 100 if limit is None else limit}

    def ask_history(self, start=0, words=""):
        about = self.call("history", start=start, limit=MANY, **({"search": words} if words else {})).get("history") or {}
        rows = []
        for s in about.get("slots") or ():
            state = self.STATES.get(s.get("status"), "busy")
            rows.append({**self.row(s["nzo_id"], self._name(s.get("name")), sentence(s.get("fail_message")), [fact("size", s.get("bytes"), "size"), fact("at", s.get("completed") or None, "time")], state, acts=[*(["retry"] if state == "failed" else ()), *(["forget"] if state != "busy" else ())]), "of": str(s.get("category") or "")})
        return {"count": about.get("noofslots") or 0, "start": start, "rows": rows}

    def ask_warnings(self):
        return [{"tone": "bad" if w.get("type") in ("ERROR", "CRITICAL") else "warn", "text": sentence(w.get("text"))} for w in self.call("warnings").get("warnings") or ()][-20:]

    def version(self, got):
        return str((got["queue"] or {}).get("version") or "")[:40]

    def facts(self, got):
        """It counts all there is. Of those of a section that is switched off the ones that came with the answer are taken away
        again: it gives the first sixty."""
        q = got["queue"]
        if q and (off := sections.off(self.house.desk)):
            first = (self.kept.get(("queue", 0, "")) or {}).get("value") or q   # the page may have only those with some words
            away = [r for r in first["rows"] if self.owner(r) in off]
            q = {**q, "all": max(0, q["all"] - len(away)) if finite(q["all"]) else None, "left": max(0, q["left"] - sum(f["value"] for r in away for f in r["facts"] if f["id"] == "left")) if finite(q["left"]) else None}
        return [fact("status", "paused" if q["paused"] else "loading" if q["loads"] else "idle", "text"), fact("speed", q["speed"], "speed"), fact("queue", q["all"]), fact("left", q["left"], "size"), fact("free", q["free"], "size")] if q else []

    def problems(self, got):
        return [p for p in got["warnings"] or () if p["text"]]

    def acts(self, got):
        return [*(["resume" if got["queue"]["paused"] else "pause"] if got["queue"] else ()), *(["clear_warnings"] if got["warnings"] else ())]

    def lists(self, got):
        limits = got["queue"] and [self.row(n, f"{n} %", state="now" if n == got["queue"]["limit"] else "", acts=["limit"] if n != got["queue"]["limit"] else ()) for n in self.LIMITS]
        return [("queue", got["queue"], (), True), ("limits", limits, (), False), ("history", got["history"], (), True)]

    def owner(self, row):
        """A download here has what a torrent has: a number that the server knows which waits for it, and a category."""
        return self.house.desk.shelf.sorter()({"hash": row["id"], "labels": [row["of"]], "folder": ""}) if "of" in row else ""

    def meant(self, what, number):
        with self.lock:
            rows = [r for part, one in self.kept.items() if part[0] in self.PAGED for r in (one["value"] or {}).get("rows", ())]
        return self.owner(next((r for r in rows if r["id"] == number), {"id": number, "of": ""}))

    def job(self, number) -> str:
        """The number of one download. A word like `all` in its place would mean every one of them."""
        if not re.fullmatch(r"SABnzbd_nzo_[A-Za-z0-9_-]{1,80}", number):
            raise self.house.refused("gone")
        return number

    def do_pause(self, number, value, what="pause"):
        self.call("queue", name=what, value=self.job(number)) if number else self.call(what)

    def do_resume(self, number, value):
        self.do_pause(number, value, "resume")

    def do_delete(self, number, value):
        self.call("queue", name="delete", value=self.job(number), del_files=1)

    def do_retry(self, number, value):
        self.call("retry", value=self.job(number))

    def do_forget(self, number, value):
        self.call("history", name="delete", value=self.job(number))

    def do_clear_warnings(self, number, value):
        self.call("warnings", name="clear")

    def do_limit(self, number, value):
        part = self.number(number)
        if not 1 <= part <= 100:
            raise self.house.refused("gone")
        self.call("config", name="speedlimit", value=part)
        if part < 100 and not amount(self.call("queue", limit=1)["queue"].get("speedlimit_abs")):   # a part of a speed that was never entered there is none
            raise self.house.refused("no_line_speed")


class Slskd(App):
    HEAD, START = "X-API-Key", "/api/v0/"
    AGES = {"status": 10, "downloads": 10, "shares": 120}
    CARD = ("status", "downloads")
    ACTS = {"connect": (False, "go"), "disconnect": (True, ""), "rescan": (False, ""), "cancel": (False, "bad"), "retry": (False, "")}
    LISTS, ROWS = {"downloads": "music", "shares": "music"}, {"cancel": "music", "retry": "music"}
    TALLIES = dict.fromkeys(("loading", "waiting", "failed", "shared"), "music")

    def ask_status(self):
        about = self.ask("application", timeout=SMALL)
        server, version = about.get("server"), about.get("version")
        if not isinstance(server, dict) or not version:
            raise self.strange()
        return {"version": version.get("full") or version.get("current") if isinstance(version, dict) else version, "shared": (about.get("shares") or {}).get("files"),
                "net": "connected" if server.get("isLoggedIn") or "LoggedIn" in str(server.get("state")) else "connecting" if server.get("isConnecting") or server.get("isLoggingIn") else "disconnected"}

    def _folders(self) -> list:
        """The downloads by the folder they come in, the newest first. With whom each is, is known here and told to nobody."""
        out = []
        for person in self.rows_of("transfers/downloads"):
            for d in person.get("directories") or ():
                files = [{**f, "is": self._is(str(f.get("state")))} for f in d.get("files") or ()]
                if files:
                    out.append({"id": hashlib.sha1(f"{person['username']}\n{d['directory']}".encode("utf-8", "replace")).hexdigest()[:16], "who": person["username"], "place": [p for p in re.split(r"[\\/]", d["directory"]) if p], "files": files})
        return sorted(out, key=lambda f: max(str(x.get("requestedAt") or "") for x in f["files"]), reverse=True)

    @staticmethod
    def _is(state):
        return "done" if "Succeeded" in state else "failed" if "Completed" in state else "loading" if "InProgress" in state or "Initializing" in state else "waits"

    def ask_downloads(self):
        rows, speed, count = [], 0, {"loading": 0, "waits": 0, "failed": 0, "done": 0}
        for f in self._folders():
            files, has = f["files"], {x["is"] for x in f["files"]}
            size, here = total(files, "size"), total(files, "bytesTransferred")
            speed += total([x for x in files if x["is"] == "loading"], "averageSpeed")
            for x in files:
                count[x["is"]] += 1
            rows.append(self.row(f["id"], (f["place"] or [""])[-1], " / ".join(f["place"][-2:-1]), [fact("files", len(files)), fact("size", size, "size")], next(s for s in count if s in has),
                                 acts=[*(["cancel"] if has & {"loading", "waits"} else ()), *(["retry"] if "failed" in has else ())], part=percent(here / size * 100) if size else None))
        return {"rows": rows, "speed": speed, **count}

    def ask_shares(self):
        """By the machine they lie on, since other machines can lend it theirs."""
        shares = [s for of in self.ask("shares").values() for s in self.whole_list(of) if not s.get("isExcluded")]
        return [self.row(n, s.get("alias") or s.get("localPath"), s.get("localPath") if s.get("alias") else "", [fact("folders", s.get("directories")), fact("files", s.get("files"))]) for n, s in enumerate(shares)]

    def facts(self, got):
        about, down = got["status"], got["downloads"]
        return [*([fact("net", about["net"], "text")] if about else ()), *([fact("loading", down["loading"]), fact("speed", down["speed"], "speed"), fact("waiting", down["waits"]), fact("failed", down["failed"])] if down else ()), *([fact("shared", about["shared"])] if about else ())]

    def acts(self, got):
        return ["disconnect" if got["status"]["net"] == "connected" else "connect"] if got["status"] else []

    def lists(self, got):
        return [("downloads", got["downloads"] and got["downloads"]["rows"], (), True), ("shares", got["shares"], ["rescan"], False)]

    def do_connect(self, number, value):
        self.ask("server", method="PUT")
        return "begun"

    def do_disconnect(self, number, value):
        self.ask("server", "asked for in NAS MediaControl", "DELETE")

    def do_rescan(self, number, value):
        def work():
            self.ask("shares", method="PUT", timeout=900)
            return "begun"
        return self.beside(("rescan", 0), work, MOMENT)

    def _folder(self, number) -> tuple:
        found = next((f for f in self._folders() if f["id"] == number), None)
        if not found:
            raise self.house.refused("gone")
        return found["who"], found["files"]

    def _of(self, who, call, *more, **query):
        """Asks something about the downloads from one person, whose name stays out of what the server says to it."""
        try:
            self.ask("transfers/downloads/" + quote(who, safe="") + call, *more, **query)
        except Silent as error:
            error.detail = re.sub(rf"(?<!\w){re.escape(who)}(?!\w)", "…", error.detail)
            raise

    def do_cancel(self, number, value):
        """One that is not there any more came to its end meanwhile, and does not keep the others."""
        who, files = self._folder(number)
        for f in files:
            if f["is"] in ("loading", "waits"):
                try:
                    self._of(who, "/" + quote(str(f["id"]), safe=""), None, "DELETE", remove="false")
                except Silent as error:
                    if getattr(error, "status", 0) != 404:
                        raise

    def do_retry(self, number, value):
        who, files = self._folder(number)
        again = [{"filename": f["filename"], "size": f["size"]} for f in files if f["is"] == "failed"]
        if not again:
            raise self.house.refused("gone")
        self._of(who, "", again, "POST")
        return "begun"


class Jackett(App):
    """All that it answers without a login of its page is its indexers, and what each of them has. Its key is a part of every address."""
    HEAD, START, KIND = "", "/api/v2.0/indexers/", "application/xml, text/xml, */*"
    AGES, CARD = {"indexers": 300}, ("indexers",)
    ACTS = {"test": (False, "")}
    PRIVACY = {"semi-private": "semi_private"}

    def table(self, site, timeout=None, **query) -> ET.Element:
        try:
            top = tree(self.read(f"{site}/results/torznab/api", timeout=timeout, **query, apikey=self.key))
        except (ValueError, ET.ParseError):
            raise self.strange() from None
        if top.tag == "error":
            raise Silent("key_refused", self.label) if top.get("code") == "100" else Silent("server_said", sentence(top.get("description")))
        return top

    def ask_indexers(self):
        top = self.table("all", t="indexers", configured="true")
        if top.tag != "indexers":
            raise self.strange()
        rows = [{"id": i.get("id") or "", "name": i.findtext("title") or i.get("id") or "", "privacy": self.PRIVACY.get(i.findtext("type"), i.findtext("type")), "site": site(i.findtext("link"))} for i in top.iter("indexer")]
        return sorted(rows, key=lambda i: i["name"].casefold())

    def facts(self, got):
        rows = got["indexers"]
        return [fact("indexers", len(rows)), fact("private", sum(i["privacy"] != "public" for i in rows))] if rows is not None else []

    def lists(self, got):
        rows = None if got["indexers"] is None else []
        for i in got["indexers"] or ():
            test = self.tests(i["id"])
            rows.append(self.row(i["id"], i["name"], test["said"] or i["site"], [fact("privacy", i["privacy"], "text"), fact("found", test["found"])], test["state"], acts=["test"]))
        return [("indexers", rows, (), True)]

    def do_test(self, number, value):
        """Asks one site for the newest it has, which is a question every site understands."""
        if number not in {i["id"] for i in self.ask_indexers()}:
            raise self.house.refused("gone")
        return self.test_of("test", number, lambda: sum(1 for _ in self.table(quote(number, safe=""), 120, t="search", q="").iter("item")))


class Plex(App):
    """Only of the libraries that were chosen in the settings a title is told. Of anything else, only that something plays,
    and how many libraries there are besides."""
    HEAD = "X-Plex-Token"
    AGES = {"playing": 10, "libraries": 60, "status": 600}
    CARD = ("playing", "status", "libraries")
    ACTS = {"scan": (False, ""), "tidy": (True, "")}
    COUNTS = {"movie": {"films": 1}, "show": {"series": 2, "episodes": 4}, "artist": {"artists": 8, "albums": 9}, "photo": {"photos": 13}, "video": {"videos": 1}}   # what a library of each kind has, by the numbers of Plex
    SORTS = {"title": "titleSort", "newest": "addedAt:desc", "longest": "duration:desc", "largest": "mediaSize:desc"}
    SHARP = {"4k": "4K", "1080": "1080p", "720": "720p"}

    def __init__(self, *about):
        super().__init__(*about)
        self.owns, self.machine, self.thumbs = None, None, {}   # {number of a library: its section}; the name of this Plex in its links; and {number of a video: where its picture is}, of those a page was told
        self.held = {}   # {number of a library of other videos: (when, how many it has)}

    def container(self, path, **query) -> dict:
        about = self.ask(path, **query).get("MediaContainer")
        if not isinstance(about, dict):
            raise self.strange()
        return about

    def chosen(self) -> list:
        return [str(n) for part in ("films", "more", "videos") for n in self.about.get(part, ())]

    def kinds(self, rows) -> dict:
        """What is picked as other videos is that, whatever it says of itself."""
        videos = {str(n) for n in self.about.get("videos", ())}
        self.owns = {str(d.get("key")): "other" if str(d.get("key")) in videos else sections.PLEX.get(sections.kind_of(d), "") for d in rows}
        return self.owns

    def meant(self, what, number):
        return (self.kinds(self.container("library/sections").get("Directory") or ()) if self.owns is None else self.owns).get(number, "")

    def ask_status(self):
        return {"version": str(self.container("identity").get("version") or "").split("-")[0]}

    def ask_playing(self):
        rows = []
        for n, m in enumerate(self.container("status/sessions").get("Metadata") or ()):
            state = "plays" if (m.get("Player") or {}).get("state") != "paused" else "paused"
            shown, length, sub = str(m.get("librarySectionID")) in self.chosen(), m.get("duration") or 0, str(m.get("year") or "")
            of = self.meant("", str(m.get("librarySectionID"))) if shown else ""
            if m.get("type") == "episode":
                sub = f"{m.get('grandparentTitle') or ''} S{m.get('parentIndex') or 0:02d}E{m.get('index') or 0:02d}"
            elif m.get("type") == "track":
                sub = " · ".join(str(m[k]) for k in ("grandparentTitle", "parentTitle") if m.get(k))
            rows.append({**self.row(n, m.get("title"), sub, [fact("minutes", round(length / 60_000) or None, "minutes")], state, part=percent((m.get("viewOffset") or 0) / length * 100) if length else None), "of": of} if shown else self.row(n, "", state=state))
        return rows

    def ask_libraries(self):
        rows, others, every = [], 0, self.container("library/sections").get("Directory") or ()
        owns = self.kinds(every)
        for d in every:
            if str(d.get("key")) not in self.chosen():
                others += 1
                continue
            counts = [fact(what, self.container(f"library/sections/{int(d['key'])}/all?type={number}&X-Plex-Container-Start=0&X-Plex-Container-Size=0").get("totalSize")) for what, number in self.COUNTS.get("video" if owns[str(d["key"])] == "other" else d.get("type"), {}).items()]
            rows.append({**self.row(d["key"], d["title"], facts=[*counts, fact("scanned", d.get("scannedAt"), "time")], state="scans" if d.get("refreshing") else "", acts=["scan", "tidy"]), "of": owns[str(d["key"])]})
        return {"rows": rows, "others": others}

    def facts(self, got):
        about, playing, off = got["libraries"] or {"rows": (), "others": 0}, got["playing"], sections.off(self.house.desk)
        counts = Counter()
        for f in (f for r in about["rows"] if r["of"] not in off for f in r["facts"] if f["kind"] == "number"):
            counts[f["id"]] += f["value"]
        return [fact("playing", sum(r.get("of") not in off for r in playing)) if playing is not None else None, *(fact(what, counts[what]) for part in self.COUNTS.values() for what in part if what in counts), fact("not_chosen", about["others"] or None)]

    def lists(self, got):
        return [("playing", got["playing"], (), False), ("libraries", got["libraries"] and got["libraries"]["rows"], (), False)]

    def videos(self, library, words, sort, start) -> dict:
        """One page of a library of other videos. It can have more than ten thousand, so Plex is asked for these few each
        time, and nothing of them is kept but where their pictures are. A title of them stands in no file and no log: of an
        error only its number is told."""
        picked = [str(n) for n in self.about.get("videos", ())]
        if library and library not in picked:
            raise self.house.refused("section_off")
        start, out = start if 0 <= start < 10**7 else 0, {"libraries": [], "library": "", "all": 0, "count": 0, "start": 0, "rows": []}
        if not picked:
            return out
        try:
            out["libraries"] = [{"id": str(d["key"]), "name": wire.clean(d.get("title"), 80)} for d in self.container("library/sections").get("Directory") or () if str(d.get("key")) in picked and d.get("type") == "movie"]
            out["library"] = library = next((one["id"] for one in out["libraries"] if one["id"] == library), out["libraries"][0]["id"] if out["libraries"] else "")
            if not library:
                return out
            if self.machine is None:
                self.machine = str(self.container("identity").get("machineIdentifier") or "")
            found = self.container(f"library/sections/{self.number(library)}/all", type=1, sort=self.SORTS.get(sort, "titleSort"), **({"title": words} if words else {}), **{"X-Plex-Container-Start": start, "X-Plex-Container-Size": MANY})
            out["all"] = sum(self._many(one["id"]) for one in out["libraries"])
        except Silent as error:
            raise Silent(error.code, str(getattr(error, "status", "") or "")) from None
        rows = found.get("Metadata") or ()
        return {**out, "count": found.get("totalSize") or len(rows), "start": start, "rows": [self._video(m) for m in rows if re.fullmatch("[0-9]{1,9}", str(m.get("ratingKey")))]}

    def _many(self, library) -> int:
        """How many videos are in a library, asked for without any of them, and not again within a minute."""
        now = self.house.desk.clock()
        at, n = self.held.get(library, (0, 0))
        if now - at >= KEPT:
            n = self.container(f"library/sections/{self.number(library)}/all", type=1, **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": 0}).get("totalSize") or 0
            self.held[library] = now, n
        return n

    def _video(self, m) -> dict:
        number, media, thumb = str(m["ratingKey"]), next(iter(m.get("Media") or ()), {}), str(m.get("thumb") or "").lstrip("/")
        length = m.get("duration") or media.get("duration") or 0
        if re.fullmatch(r"library/metadata/[0-9]{1,9}/thumb/[0-9]{1,15}", thumb):
            with self.lock:
                self.thumbs[number] = thumb
                for old in list(self.thumbs)[:-2000]:
                    del self.thumbs[old]
        else:
            thumb = ""
        return {"id": int(number), "title": wire.clean(m.get("title"), 300), "year": m.get("year") or 0, "seconds": round(length / 1000), "art": f"v{number}" if thumb else "", "size": total([p for one in m.get("Media") or () for p in one.get("Part") or ()], "size"), "added": m.get("addedAt") or 0,
                "sharp": self.SHARP.get(str(media.get("videoResolution") or "").lower(), "SD") if media else "", "codec": wire.clean(media.get("videoCodec"), 20), "seen": bool(m.get("viewCount")),
                "plex": f"https://app.plex.tv/desktop/#!/server/{self.machine}/details?key=%2Flibrary%2Fmetadata%2F{number}" if re.fullmatch(r"[0-9a-f]{20,64}", self.machine or "") else ""}

    def picture(self, number) -> bytes:
        """The picture of a video that a page was told of. Of anything else in Plex none is given out, whatever its number."""
        thumb = self.thumbs.get(str(int(number)))
        if not thumb:
            raise self.house.refused("gone")
        try:
            data = self.read("photo/:/transcode", timeout=SMALL, width=400, height=225, minSize=1, upscale=0, url="/" + thumb)
        except Silent as error:   # one that makes no small ones gives the large one
            if error.code != "server_said":
                raise
            data = self.read(thumb, timeout=SMALL)
        if not data.startswith((b"\xff\xd8", b"\x89PNG", b"RIFF")):
            raise self.strange()
        return data

    def library(self, number) -> int:
        if number not in self.chosen():
            raise self.house.refused("gone")
        return self.number(number)

    def do_scan(self, number, value):
        self.ask(f"library/sections/{self.library(number)}/refresh")
        return "begun"

    def look_into(self, number, folder):
        """One folder of a library alone: all of it can take hours."""
        self.ask(f"library/sections/{self.library(number)}/refresh", path=folder)

    def do_tidy(self, number, value):
        self.ask(f"library/sections/{self.library(number)}/emptyTrash", method="PUT")
        return "begun"


class Transmission(App):
    """What the desk knows of the torrents already; they have pages of their own."""
    HEAD = ""
    AGES, CARD = {"torrents": 10}, ("torrents",)

    def ask_torrents(self):
        keeper = self.house.desk.torrents
        page = keeper.page(self.house.desk.clock(), many=1)
        if page["silent"] or not page["taken"]:
            raise Silent(page["silent"] or "server_slow", self.label)
        live, about = keeper.pulse([]), keeper.session()
        return {"version": about["version"], "down": live.get("down"), "up": live.get("up"), "free": live.get("free"), **{k: page["states"].get(k, 0) for k in ("all", "loading", "sharing", "stopped", "trouble")}}

    def version(self, got):
        return str((got["torrents"] or {}).get("version") or "")[:40]

    def facts(self, got):
        t = got["torrents"]
        return [fact("down", t["down"], "speed"), fact("up", t["up"], "speed"), fact("loading", t["loading"]), fact("sharing", t["sharing"]), fact("stopped", t["stopped"]), fact("trouble", t["trouble"]), fact("torrents", t["all"]), fact("free", t["free"], "size")] if t else []


KINDS = {"transmission": Transmission, "radarr": Arr, "sonarr": Sonarr, "lidarr": Lidarr, "prowlarr": Prowlarr, "bazarr": Bazarr, "jackett": Jackett, "sabnzbd": Sabnzbd, "slskd": Slskd, "plex": Plex}


def test(server, url, key, user="") -> dict:
    """Whether this program answers there and lets the desk in with this key. Asked is something that needs the key."""
    try:
        app = KINDS[server](server, judge.web_address(url).rstrip("/"), key)
        got = {app.CARD[0]: getattr(app, "ask_" + app.CARD[0])()}
        return {"code": "ok", "detail": app.version(got)}
    except Silent as error:
        status = getattr(error, "status", 0)
        return {"code": "key_refused" if error.code == "key_refused" else "redirects" if 300 <= status < 400 else "no_answer" if error.code == "server_silent" else "slow" if error.code == "server_slow" else "not_this_server", "detail": getattr(error, "told", "")}
    except (ValueError, AttributeError, KeyError, TypeError):
        return {"code": "not_this_server", "detail": ""}


class Apps:
    """All of them, for the pages."""

    def __init__(self, desk, refused):
        self.desk, self.refused, self.lock, self.apps = desk, refused, threading.RLock(), {}

    def anew(self):
        """An address or a key is another one: nothing that was known counts any more."""
        with self.lock:
            self.apps = {}

    def turned(self):
        """Another section is shown or hidden now: what was counted for that of Transmission counts no more. All the others
        are told by what is shown at that moment."""
        with self.lock:
            self.apps.pop("transmission", None)

    def trouble(self, words):
        self.desk.shelf.trouble(self._shut(words))

    def _app(self, name) -> App:
        with self.desk.lock:   # in the middle of a change a new key could go to the old address
            about = self.desk.settings["servers"].get(name) if name in KINDS else None
            if not about or not self.desk.has(name):
                raise self.refused("setup")
            key = self.desk.key(name)
        with self.lock:
            app = self.apps.get(name)
            if not app or (app.key, app.about) != (key, about):
                app = self.apps[name] = KINDS[name](name, about["url"], key, dict(about), self)
            return app

    def _shut(self, value):
        return self.desk.shut(value)

    # ---- what goes on after the answer

    def ended(self, deed, name, came):
        """How something ended that took longer than anybody waited for it."""
        records = self.desk.records
        if isinstance(came, (Silent, self.refused)):
            records.end(deed, *undone(came))
            if not deed:
                self.trouble(f"{name}: {came.code}")
        elif isinstance(came, Exception):
            records.end(deed, "failed", "inside", type(came).__name__)
            self.trouble(f"{name}: {store.fault(came)}")
        else:
            records.end(deed, "odd" if came == "some_fail" else "done", came or "")

    def follow(self, app, number):
        """A command of Radarr and its family ends long after its answer. How it did is told in the book of the desk."""
        if self.desk.records.at_it() and type(number) is int:
            threading.Thread(target=self._command, args=(app, number, self.desk.records.keep()), daemon=True).start()

    def _command(self, app, number, deed):
        records, pause, end = self.desk.records, BLINK, time.monotonic() + PATIENCE
        while time.monotonic() < end:
            time.sleep(pause)
            pause = min(30, pause * 1.5)
            if not self._is(app):   # it has another address or key by now, or is not to be asked any more
                break
            try:
                about = app.ask(f"command/{number}", timeout=30)
                state = str(about.get("status") or "").lower()
            except Exception as error:
                if getattr(error, "status", 0) == 404:   # it keeps them for a while only
                    return records.end(deed, "odd", "end_unknown")
                continue
            if state == "completed" and str(about.get("result") or "").lower() == "unsuccessful":
                state = "failed"
            if state == "completed":
                return records.end(deed, "done", detail=sentence(about.get("message")))
            if state in ("failed", "aborted", "cancelled", "orphaned"):
                return records.end(deed, "failed", "command_failed", sentence(str(about.get("exception") or about.get("message") or state).splitlines()[0]))
        records.end(deed, "odd", "end_unknown")

    def _is(self, app) -> bool:
        """Whether this is still the server that the settings name."""
        with self.desk.lock:
            about = self.desk.settings["servers"].get(app.name)
            return bool(about) and self.desk.has(app.name) and (app.key, app.about["url"]) == (self.desk.key(app.name), about["url"])

    def rounds(self):
        """Whoever was not asked for a while is asked the smallest thing there is, also while nobody looks: that a server was
        gone in the night stands in the book then, and not only that it is there again."""
        now, records = self.desk.clock(), self.desk.records
        for name in ORDER:
            if name == "transmission" or records.rhythm.quiet(name) < (REFUSED if records.refuses(name) else ROUND):   # that one is asked by its own
                continue
            try:
                app = self._app(name)
            except self.refused:
                continue   # it is not entered in the settings
            app.begin(app.keys(app.CARD[:1]), now, ROUND)

    def cards(self, now) -> list:
        """One line of each. They are asked side by side and kept for a minute, and one that takes the call and says nothing
        keeps the page waiting for a moment only."""
        apps = {}
        for name in ORDER:
            try:
                apps[name] = self._app(name)
            except self.refused:
                pass   # it is not entered in the settings
        for thread, began in [one for app in apps.values() for one in app.begin(app.keys(app.CARD), now, KEPT)]:
            thread.join(max(0, began + MOMENT - time.monotonic()))
        unset = {"set": False, "state": "unset", "why": "", "version": "", "facts": [], "problems": 0}
        return self._shut([{"id": name, "name": NAMES[name], **(apps[name].card() if name in apps else unset)} for name in ORDER])

    def board(self, name, now, **query) -> dict:
        """Everything about one. `list`, `start` and `words` turn the pages of one of its lists; the others are at their beginning."""
        app, start = self._app(name), str(query.get("start") or 0)
        start = int(start) // MANY * MANY if re.fullmatch(r"[0-9]{1,7}", start) else 0
        return self._shut({"id": name, "name": NAMES[name], "page": app.about.get("page") or app.url, **app.board(now, str(query.get("list") or ""), start, str(query.get("words") or "").strip()[:100])})

    def videos(self, library="", words="", sort="title", start=0) -> dict:
        """One page of the other videos, of the libraries that were picked for that, and only while their section is shown."""
        if not sections.shown(self.desk, "other"):
            raise self.refused("section_off")
        return self._shut(self._app("plex").videos(str(library), str(words).strip()[:100], sort, start))

    def picture(self, number) -> bytes:
        return self._app("plex").picture(number)

    def act(self, name, what, id="", value=None, confirm=False, where="") -> dict:
        """Does one thing. `switch` is what turns a row on or off, and `value` says which of the two."""
        app = self._app(name)
        if what not in app.ACTS or what == "switch" and not isinstance(value, bool):
            raise self.refused("no_action")
        if app.ACTS[what][0] and not confirm:
            raise self.refused("confirm")
        try:
            of = app.meant(what, str(id)) if id else ""
            self.desk.records.note(title=app.called(str(id), where) if id else "", section=of)
            if not sections.shown(self.desk, of):   # no page has this row, so it is as if it was not there
                raise self.refused("gone")
            said = app.do(what, str(id), value)
        except Silent as error:
            if getattr(error, "status", 0) == 404:
                raise self.refused("gone") from None
            raise Silent(error.code, self._shut(error.detail), error.sent) from None
        finally:
            app.forget()
        return {"said": said}


__all__ = ["Apps", "NAMES", "ORDER", "PORTS", "test"]
