# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The library as it was read last, the queue as it is now, what was decided about both, and the few changes that are
made in the servers. Each of them is made because somebody pressed its button; none is made by itself. What takes
longer than a moment goes on in a thread and has a line in `work` until its end has been seen."""
from __future__ import annotations

import itertools
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict

from . import arr, insights, look, sections, store, stuck
from .records import undone

OLD = 1800           # a library read longer ago is read again when somebody looks at it
FRESH = 20           # and the queue after so many seconds
MOMENT = 4           # a page waits so long for the queue; what takes longer is there at its next look
QUIET = 60           # a server that did not answer is left alone for so long
PAUSE = 2            # between two questions about an import
FAINT = 300          # and one that falls silent in the middle of an import is asked again for so long
TOO_LONG = 1800      # for one reading of the library
PATIENCE = 3 * 3600  # a film of eighty gigabytes that has to be copied takes its time
AGAIN = 600          # the categories of a server that did not tell them are asked for again after so long
KNOWN = 20_000       # so many downloads are remembered by the section they came for
LEAVING = 600        # a download that was taken in is still in the queue of the server for a while
DECIDED = {"fine": {}, "parts": {}, "hidden": {}, "copies": {}}
STEPS = 4            # the plan of a day has so many, and whoever wants more gets as many again
PLAN = {"day": "", "many": STEPS, "steps": []}
SORTS = {"words": {}, "whose": {}}   # as `Shelf.whose` and `Shelf.labels` are kept: {server: [its address, its categories]}, and {download: section}
WRONG_ONE = ("wrong movie", "unknown movie", "movie mismatch", "wrong series", "unknown series", "blocklist", "sample", "wrong season", "wrong episode")


def _fits(plan) -> bool:
    """Whether each step has what the plan is made anew from."""
    try:
        return all(isinstance(s["name"] + s["kind"] + s["done"] + s["about"]["title"], str) and all(isinstance(n, int) for n in ([s["part"]["tmdb"]] if s["kind"] == "part" else [s["of"], s["file"], len(s["server"])])) for s in plan["steps"])
    except (KeyError, TypeError):
        return False


def _sorted(sorts) -> bool:
    return all(isinstance(a, list) and len(a) == 2 and isinstance(a[0], str) and isinstance(a[1], list) and all(isinstance(w, str) for w in a[1]) for a in sorts["words"].values()) and all(s in sections.NAMES for s in sorts["whose"].values())


def _mark(step) -> tuple:
    """What of a step has to be the same for the file to stay as it is."""
    return step["name"], step["done"], step.get("kind"), step.get("file"), (step.get("come") or {}).get("n")


class Shelf:
    def __init__(self, desk, refused):
        self.desk, self.refused = desk, refused
        self.lock, self.asking, self.began = threading.RLock(), None, 0
        self.library, self.stamp = insights.Library({}), None
        self.process, self.tried, self.said, self.far = None, 0, "", {}   # how far the reading is
        self.patched = {}   # films that changed here while the library was being read
        self.checked, self.closed = 0, False   # when a check brought new findings: they may be about files that came since the reading
        self.films = defaultdict(threading.Lock)   # of one film, one download after the other is taken in
        self.rows, self.asked, self.silent, self.seen, self.rest, self.era = [], 0, {}, 0, {}, 0
        self.heard = {}   # {server that has told its queue since the desk began: the address it did so at}
        self.told_at = 0    # when the queue was asked for that is known
        self.newest, self.spoke = 0, {}   # when it was asked for last, and {server: when it was asked for what it told last}
        self.found, self.work, self.numbers, self.made, self.roots = {}, {}, itertools.count(1), {}, {}
        self.homes = {}   # {server: (when, where each of its titles lives)}
        self.sorts = store.kept(desk._path("sorts.json"), SORTS, desk.notes, _sorted)
        self.whose, self.labels = dict(self.sorts["whose"]), {}   # {hash or number of a download: the section that waits or waited for it}, and {server: (when, the categories of its downloads)}
        self.met = {}   # {server that has told its categories: the address it did so at}
        for server, (url, words) in self.sorts["words"].items():   # without them a torrent of a section that is hidden would stand there with its name after each start, until its server answers
            if url == desk.settings["servers"].get(server, {}).get("url"):
                self.met[server], self.labels[server] = url, (0, set(words))
        self.unpacked = {}   # {(server, download): the download} of which the desk has a copy lying beside its archives
        self.decided = store.kept(desk._path("decided.json"), DECIDED, desk.notes)
        self.plan = store.kept(desk._path("plan.json"), PLAN, desk.notes, _fits)
        self.turn = 0
        self.trouble = lambda words: None   # the log of the package, once the pages are served

    # ---- the library

    @property
    def path(self):
        return self.desk._path("library.json")

    def books(self) -> insights.Library:
        """What was read last. The file is looked at each time, since a program of its own writes it."""
        try:
            about = os.stat(self.path)
        except OSError:
            return self.library
        with self.lock:
            if (about.st_mtime_ns, about.st_size) != self.stamp:
                try:
                    table = store.read_json(self.path, {})
                    if table.get("format") != look.FORMAT:
                        raise store.Damaged(self.path)
                    if self.patched:   # what was read is older than what was done here meanwhile
                        table["films"] = [f for f in table.get("films", ()) if f["id"] not in self.patched] + list(self.patched.values())
                    self.library, self.stamp = insights.Library(table), (about.st_mtime_ns, about.st_size)
                except store.Damaged:   # it is made again in a moment
                    os.remove(self.path)
        return self.library

    def refresh(self, now, old=OLD):
        """Reads the library anew when what is there is old. It takes about as long as a check."""
        read = ("radarr", "sonarr", *(("lidarr",) if sections.shown(self.desk, "music") else ()))
        uses, env = [s for s in read if self.desk.has(s)], self.desk.surroundings((*read, "plex"))
        with self.lock:
            taken = self.books().taken
            if self.process or self.closed or not uses or now - taken < old and taken >= self.checked or now - self.tried < 60 and old:
                return
            self.tried, self.said, self.far, self.patched, era = now, "", {}, {}, self.era
            self.process = subprocess.Popen([sys.executable, "-m", "mediacontrol.look", self.path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=env["PYTHONPATH"], env=env)
        threading.Thread(target=self._wait, args=(self.process, era), daemon=True).start()

    def _wait(self, process, era):
        said, late = [], threading.Timer(TOO_LONG, process.kill)
        late.daemon = True
        late.start()
        for line in process.stdout:
            line = line.decode("utf-8", "replace").strip()
            if found := re.fullmatch(r"at ([a-z]+)(?: (\d+) (\d+))?", line):
                self.far = {"at": found[1], **({"done": int(found[2]), "all": int(found[3])} if found[2] else {})}
            elif line:
                said = [*said[-40:], line]
        process.stdout.close()
        process.wait()
        late.cancel()
        with self.lock:
            self.process, self.said = None, said[-1][:200] if process.returncode and said else ""
            if process.returncode and not self.closed:
                self.desk.records.fault("reading", self.said, place=str(process.returncode))
            if self.patched:
                store.write_json(self.path, self.books().table)
                self.stamp, self.patched = None, {}
        if era != self.era:   # a server was entered or changed meanwhile, and what was read does not have it
            self.refresh(self.desk.clock(), 0)

    def outdated(self):
        """What was read last has not all that is asked for now, and the next look at a page has it read again."""
        with self.lock:
            self.checked, self.tried, self.asked, self.era = self.desk.clock(), 0, 0, self.era + 1

    def close(self):
        with self.lock:
            self.closed = True
            if self.process:
                self.process.terminate()

    # ---- the queue

    def server(self, name) -> arr.Server:
        if name not in arr.NAMES or not self.desk.has(name):
            raise self.refused("setup")
        with self.desk.lock:   # an address and its key are changed together, and are read together
            server = arr.Server(name, self.desk.settings["servers"][name]["url"], self.desk.key(name))
        server.heard = self.desk.records.heard
        return server

    def anew(self):
        """A server has another address or key: whatever is known of it is asked again at once. What one at another address
        said is not known of this one."""
        with self.lock:
            self.heard = {s: url for s, url in self.heard.items() if url == self.desk.settings["servers"].get(s, {}).get("url")}
            self.rows, self.seen = [r for r in self.rows if r["server"] in self.heard], self.seen + 1
            self.asked = self.tried = 0
            self.asking = None   # what is still asked at the old address may take its time there
            self.met = {s: url for s, url in self.met.items() if url == self.desk.settings["servers"].get(s, {}).get("url")}
            self.labels = {s: (0, words) for s, (_, words) in self.labels.items() if s in self.met}
            self.rest, self.roots, self.homes, self.era = {}, {}, {}, self.era + 1

    def queue(self, now, old=FRESH, patience=0) -> list:
        """The queue of the servers as they told it last. They are asked beside the request, so that one that takes a
        call and then says nothing keeps a page waiting for a moment and not for minutes. `patience`: whoever goes by it to
        delete something waits for so many seconds, and sees in `spoke` who has answered by then."""
        with self.lock:
            if not self.asking and now - self.asked >= old:
                self.asked, self.newest, self.began = now, now, time.monotonic()
                self.asking = threading.Thread(target=self._ask, args=(now, self.era), daemon=True)
                self.asking.start()
            asking, left = self.asking, patience or self.began + MOMENT - time.monotonic()
        if asking and left > 0:
            asking.join(left)
        return self.rows

    def _ask(self, now, era):
        """Of a server that does not answer, what it said last stays. When one was entered or changed meanwhile, all are asked
        again and nothing of this is kept."""
        try:
            rows, silent = self._answers(era, now)
            with self.lock:
                if era != self.era:
                    return
                self.rows, self.silent, self.seen, self.told_at = rows, silent, self.seen + 1, now
                if self.asked == now:   # otherwise somebody wants to know it anew already
                    self.asked = self.desk.clock()
                for r in rows:
                    if r["download"]:
                        self.whose[r["download"].upper()] = sections.OF[r["server"]]
                for old in list(self.whose)[:-KNOWN]:
                    del self.whose[old]
            stuck.sweep(self.desk, rows, silent)
            self._categories(era, silent)
            self._keep_sorts()
        finally:   # whatever happened, the next page asks again
            with self.lock:
                if self.asking is threading.current_thread():
                    self.asking = None

    def _categories(self, era, silent):
        """What the servers call their downloads in the programs that load them. That seldom changes. Of the whole answer
        only these words are kept: the logins stand beside them."""
        for name in arr.NAMES:
            at, known = self.labels.get(name, (0, set()))
            if not self.desk.has(name) or name in silent or self.desk.clock() - at < stuck.ROOTS:
                continue
            try:
                server = self.server(name)
                found = server.ask("downloadclient", timeout=QUIET / 2)
                words = {str(f.get("value") or "").strip().casefold() for c in found or () for f in c.get("fields") or () if f.get("name") in sections.CATEGORIES[name]} - {""}
            except (arr.Silent, self.refused, AttributeError, TypeError):
                at, words, met = self.desk.clock() - stuck.ROOTS + AGAIN, known, self.met.get(name)
            else:
                at, met = self.desk.clock(), server.url
            with self.lock:
                if era == self.era:
                    self.labels[name] = at, words
                    if met:
                        self.met[name] = met

    def _keep_sorts(self):
        """Hashes and categories and no title, and written only when there is something new among them."""
        with self.lock:
            sorts = {"format": store.FORMAT, "words": {s: [url, sorted(self.labels[s][1])] for s, url in self.met.items() if s in self.labels}, "whose": dict(self.whose)}
            if sorts == self.sorts:
                return
            self.sorts = sorts
        try:
            store.write_json(self.desk._path("sorts.json"), sorts)
        except OSError as error:   # a full disk: it is known until the desk is started again
            self.trouble(f"sorts: {store.fault(error)}")


    def sorter(self, sure=False):
        """Tells of a torrent whose section it is. It takes no lock: who asks holds that of the torrents. A word that two
        servers use for their downloads tells nothing. While a server of a section that is switched off has never told what it
        calls its own, whatever nobody can assign may be of that section and counts as that, unless only what is `sure` is asked for."""
        known, off = {}, sections.off(self.desk)
        rest = next((of for server, of in sections.OF.items() if of in off and server not in self.met and self.desk.has(server)), "")
        for server, (_, words) in list(self.labels.items()):
            for word in words:
                known[word] = sections.OF[server] if known.get(word, sections.OF[server]) == sections.OF[server] else ""
        whose, known = self.whose, {w: s for w, s in known.items() if s}
        return lambda row: sections.of_torrent(row, whose, known) or ("" if sure else rest)

    def _answers(self, era, now) -> tuple:
        rows, silent = [], {}
        for name in arr.NAMES:
            if not self.desk.has(name):
                continue
            last = [r for r in self.rows if r["server"] == name]
            if self.desk.clock() < self.rest.get(name, 0):
                rows, silent[name] = rows + last, self.silent.get(name, "server_silent")
                continue
            try:
                server = self.server(name)
                fresh = server.queue()
                if name == "radarr":
                    self._landed({r["of"] for r in fresh})
                rows += fresh
                with self.lock:
                    if era == self.era:
                        self.heard[name], self.spoke[name] = server.url, now
            except Exception as error:
                if not isinstance(error, (arr.Silent, self.refused)):
                    self.trouble(f"queue: {store.fault(error)}")
                rows, silent[name] = rows + last, getattr(error, "code", "server_said")
                if era == self.era:
                    self.rest[name] = self.desk.clock() + QUIET
            with self.lock:   # one that is slow does not keep back what those before it said
                later = list(arr.NAMES)[list(arr.NAMES).index(name) + 1:]
                if era == self.era:
                    self.rows, self.seen = rows + [r for r in self.rows if r["server"] in later], self.seen + 1
        return rows, silent

    def _landed(self, awaited):
        """What was on its way for a step of the plan and is in the queue no more was taken in by Radarr itself, or given up.
        The film can tell, and the next reading of the library may be half an hour away."""
        for step in [s for s in self.plan["steps"] if s["done"] == "coming" and s["of"] not in awaited]:
            try:
                about = self.server("radarr").ask(f"movie/{step['of']}", timeout=QUIET / 2)
            except arr.Silent:   # the film is gone as well, or the next reading tells
                continue
            known = (self.books().all.get(step["of"]) or {}).get("file") or {}
            if (about.get("movieFile") or {}).get("id") not in (step["file"], known.get("id")):
                self._patch(about)

    # ---- the torrents

    @property
    def keeper(self):
        """Who knows the torrents, or None while Transmission is not in the settings."""
        keeper = getattr(self.desk, "torrents", None)
        return keeper if keeper and keeper.ready() else None

    def torrents(self, now, old=60) -> dict:
        """{hash of a download: its torrent}, as Transmission told them last."""
        return self.keeper.all(now, old) if self.keeper else {}

    def once(self, name, make, *also):
        """A calculation is made once for each state of the library, the queue and the decisions, and of what else it uses."""
        version = (self.stamp, self.seen, self.turn, self.library.taken, *also)
        with self.lock:
            kept = self.made.get(name)
        if not kept or kept[0] != version:
            kept = version, make()
            with self.lock:
                self.made[name] = kept
        return kept[1]

    # ---- what was decided

    def without(self, what) -> set:
        return set(self.decided[what])

    def decide(self, what, key, title, now, back=False, more=None):
        """`fine`: this copy is good enough. `parts`: this part of a series is not wanted. `hidden`: not this download.
        `copies`: what somebody thinks of more than one copy of something, as `what` in `more`."""
        with self.lock:
            if back:
                self.decided[what].pop(key, None)
            else:
                self.decided[what][key] = {"title": str(title)[:200], "at": now, **(more or {})}
            self._keep()

    def hide(self, rows, now):
        """Many downloads at once, as the page has them."""
        with self.lock:
            for row in rows:
                self.decided["hidden"][row["key"]] = {"title": (row["title"] or row["release"])[:200], "at": now}
            self._keep()
        self.desk.records.note(count=len(rows), title=self.told(rows[0].get("server"), rows[0].get("n"), rows[0]["title"] or rows[0]["release"]) if len(rows) == 1 else "", section=sections.OF.get(rows[0].get("server"), "") if len({r.get("server") for r in rows}) == 1 else "")

    def _keep(self):
        store.write_json(self.desk._path("decided.json"), self.decided)
        self.turn += 1

    # ---- the plan of the day

    def steps(self, day, choices, how, sure=True) -> list:
        """What was planned for this day stays in the plan until it is over, done or not. `choices` are the lists of what
        could be done now, and `how` tells of a step that is in none of them any more by what it was settled, or None when
        that cannot be known just now. One that nobody settled is no step any more, and another one takes its place. While it is
        not `sure` what has arrived, the plan is shown and not kept."""
        there, out = {}, []
        for one in (one for rows in choices for one in rows):
            there.setdefault(one["name"], one)
        settled = {step["name"]: how(step) for step in self.plan["steps"] if self.plan["day"] == day and (step["name"] not in there or step["done"] == "coming")}   # without the lock: it asks the desk
        with self.lock:
            many, kept = (self.plan["many"], self.plan["steps"]) if self.plan["day"] == day else (STEPS, [])
            for step in kept:
                now, done = there.get(step["name"]), settled.get(step["name"])
                if now and step["done"] == "coming" and done is None:   # nobody knows yet whether it still is
                    now = None
                if now or done != "":
                    out.append({**now, "done": ""} if now else {**step, "done": step["done"] if done is None else done})
            out += [{**one, "done": ""} for one in insights.pick(choices, many - len(out), {s["name"] for s in out}, {s["about"]["title"] for s in out})]
            before = self.plan["day"], [_mark(s) for s in self.plan["steps"]]
            if sure:
                self.plan.update(day=day, many=many, steps=out)
            if sure and (day, [_mark(s) for s in out]) != before:
                self._keep_plan()
            return out

    def more_today(self, day):
        with self.lock:
            if self.plan["day"] == day and self.plan["many"] < 40:
                self.plan["many"] += STEPS
                self._keep_plan()

    def _keep_plan(self):
        try:
            store.write_json(self.desk._path("plan.json"), self.plan)
        except OSError as error:   # a full disk: the plan is there until the desk is started again
            self.trouble(f"plan: {store.fault(error)}")

    # ---- work in the servers

    def job(self, what, title, now, film=None, n=None, server="radarr") -> dict:
        """`film` is its number at TMDb and `n` the download of a server. What was said about the same film or the same
        download before is settled by it."""
        with self.lock:
            for number, job in list(self.work.items()):
                same = film is not None and (job["what"], job["film"]) == (what, film) or n is not None and (job["server"], job["n"]) == (server, n)
                if job["state"] != "runs" and (self._old(job, now) or job["state"] != "done" and same):
                    del self.work[number]
            job = {"id": next(self.numbers), "what": what, "title": title, "state": "runs", "code": "", "detail": "", "at": now, "film": film, "server": server, "n": n, "part": None, "rest": False, "read": False, "told": self.told(server, n, title)}
            self.work[job["id"]] = job
        self.desk.origins.yields(server)
        return job

    @staticmethod
    def _old(job, now) -> bool:
        return job["state"] != "runs" and now - job["at"] > (LEAVING if job["state"] == "done" else 86400)

    def told(self, server, n, title) -> str:
        """A title as the book of the desk may have it: what somebody chose to leave out of the pages is not named there."""
        item = next((i for i in self.rows if i["server"] == server and i["n"] == n), None) if n is not None else None
        row = self.desk.torrents.of(item["download"]) if item and item["download"] else None
        if row:
            return title if self.desk.torrents.shows(row) else ""
        return "" if item and item["protocol"] == "torrent" and self.desk.settings["veil"] else title   # Transmission has not told of it yet, so nobody knows

    def jobs(self) -> list:
        """For the pages, with the title as it may be told."""
        with self.lock:
            return [{**{k: v for k, v in job.items() if k != "told"}, "title": job["title"] and job["told"]} for job in self.work.values() if not self._old(job, self.desk.clock())]

    def clear(self, of):
        """What somebody has read about works that ended badly is not shown again. Of a section in `of`: that of another one
        was not on the page."""
        with self.lock:
            for job in self.work.values():
                job["read"] = job["read"] or job["state"] != "runs" and sections.OF.get(job["server"], "") in of

    def under_way(self) -> dict:
        """{(server, number of a download): (what is being done with it, how much of that in percent)}, and "gone" for one
        that was taken in or deleted a moment ago. One that was unpacked, or of which only a part went in, stays."""
        out = {}
        for job in self.jobs():
            if job["n"] is not None and job["state"] == "runs":
                out[job["server"], job["n"]] = job["what"], job["part"]
            elif job["n"] is not None and job["what"] != "unpack" and not job["rest"] and job["state"] in ("done", "odd") and self.desk.clock() - job["at"] < LEAVING:
                out.setdefault((job["server"], job["n"]), ("gone", None))
        return out

    def in_vain(self) -> set:
        """Downloads that were tried and hold no single film: what their files are was seen only then."""
        return {(job["server"], job["n"]) for job in self.jobs() if job["what"] == "bring" and job["code"] in ("halves", "several", "disc", "no_file")}

    def busy(self, server, n) -> str:
        """What is being done with a download at this moment."""
        with self.lock:
            return next((job["what"] for job in self.work.values() if (job["server"], job["n"], job["state"]) == (server, n, "runs")), "")

    def go(self, jobs) -> list:
        """Runs the works one after the other, away from the request that asked for them."""
        def run():
            for job, act in jobs:
                fault = told = None
                try:
                    code, detail = act() or ("", "")
                    end = {"state": "odd" if code else "done", "code": code, "detail": detail}
                except (arr.Silent, self.refused) as error:
                    end, told = {"state": "failed", "code": error.code, "detail": error.detail}, undone(error)
                except Exception as error:   # a line that would run for ever helps nobody
                    fault, end = error, {"state": "failed", "code": "inside", "detail": type(error).__name__}
                job.update(end, at=self.desk.clock())
                self.desk.records.worked(job["id"], job["told"], *(told or (job["state"], job["code"], job["detail"])), sections.OF.get(job["server"], ""))
                self.asked = 0
                if fault:
                    self.trouble(f"{job['what']}: {store.fault(fault)}")
        threading.Thread(target=run, daemon=True).start()
        return [job["id"] for job, _ in jobs]

    def item(self, server, number):
        found = next((i for i in self.rows if i["server"] == server and i["n"] == number), None)
        if not found:
            raise self.refused("gone")
        return found

    def bring(self, wanted, now) -> list:
        """`wanted`: for each a download of Radarr, the film it is taken for, by its number here or at TMDb, and the file
        that somebody agreed to replace with it, or 0. One that has left the queue meanwhile does not keep the others
        from their films, and one that is being taken for the same film already is not begun again."""
        books, items = self.books(), {i["n"]: i for i in self.rows if i["server"] == "radarr"}
        wanted = [(number, tmdb or (books.all.get(film) or {}).get("tmdb"), file) for number, film, tmdb, file in wanted]
        if not any(number in items and tmdb for number, tmdb, _ in wanted):
            raise self.refused("gone")
        jobs, numbers = [], []
        with self.lock:
            begun, busy = {(job["n"], job["film"]): number for number, job in self.work.items() if job["what"] == "bring" and ("radarr", job["n"]) in self.under_way()}, {number for number, _, _ in wanted if self.busy("radarr", number) not in ("", "bring")}
            for number, tmdb, file in dict.fromkeys(wanted):
                item, known = items.get(number), books.by_tmdb.get(tmdb)
                if (number, tmdb) in begun:
                    numbers.append(begun[number, tmdb])
                    continue
                title = known["title"] if known else item["release"] if item else str(number)
                jobs.append((self.job("bring", title, now, tmdb, number), lambda item=item, tmdb=tmdb, file=file, busy=number in busy: self._take(item, tmdb, file, busy)))
        self.desk.records.note(server="radarr", count=len(jobs) + len(numbers), title=jobs[0][0]["told"] if len(jobs) == 1 and not numbers else "")
        return numbers + self.go(jobs)

    def _take(self, item, tmdb, file, busy=False):
        """Of two downloads for one film, the second waits until the first has ended: only then the file that is there is
        the one it would replace. Nothing is taken from a download that is being unpacked or deleted."""
        if busy:
            raise self.refused("already")
        if not item or not tmdb:
            raise self.refused("gone")
        with self.films[tmdb]:
            known = self.books().by_tmdb.get(tmdb)
            return self._bring(item, known["id"] if known else self._add(tmdb, search=False)["id"], file)

    def _bring(self, item, film, file):
        server = self.server("radarr")
        about = server.ask(f"movie/{film}")
        before = (about.get("movieFile") or {}).get("id")
        if before and before != file:   # it came after the page was read, and nobody was asked about it
            self._patch(about)
            raise arr.Silent("another_file")
        stuck.spare(self.desk, item, [(about.get("movieFile") or {}).get("path")])
        titles, trouble = {insights.plain(about.get(t)) for t in ("title", "originalTitle")}, None

        def fits(name):
            title, year = insights.named(name)
            return title in titles and abs(year - (about.get("year") or 0)) <= 1 if title else None
        command, path = server.bring(item, film, fits, about.get("title") or "")
        try:
            self.until_done(server, command)
        except arr.Silent as error:   # what the film has now decides, not what was said about the way there
            trouble = error
        about = server.ask(f"movie/{film}")
        if not about.get("hasFile") or about["movieFile"]["id"] == before:
            raise trouble or arr.Silent("not_taken")
        self._patch(about)
        stuck.tidy(self.desk, item, [path])
        return self._odd(about)

    @staticmethod
    def until_done(server, command):
        """Asks until the end. A server that is busy with a large file may miss an answer or two."""
        end, heard = time.monotonic() + PATIENCE, time.monotonic()
        while True:
            try:
                state, heard = server.done(command), time.monotonic()
            except arr.Silent as error:
                if error.code == "key_refused" or time.monotonic() - heard > FAINT:
                    error.sent = True   # the command itself was taken
                    raise
                state = ""
            if state:
                break
            if time.monotonic() > end:
                raise arr.Silent("server_slow", arr.NAMES[server.name], True)
            time.sleep(PAUSE)
        if state != "completed":
            raise arr.Silent("not_taken")

    @staticmethod
    def _odd(about):
        """What does not fit in the file that came in, by the same measures as the check: its length and its languages."""
        f = look.film(about)
        spoken = insights.spoken(f["file"])
        if f["min"] >= 40 and f["file"]["min"] and f["file"]["min"] < f["min"] * .85:
            return "odd_short", f"{f['file']['min']} / {f['min']}"
        if spoken and f["language"] not in spoken and f["language"] in insights.LANGUAGES:
            return "odd_language", ", ".join(spoken)
        return None

    def _patch(self, about):
        """One film as it is now goes into what was read, so that the pages agree before the next reading. While that
        goes on, only the program that reads writes the file, and the film is put into it afterwards."""
        one = look.film(about)
        with self.lock:
            table = {**self.books().table}
            table["films"] = [f for f in table.get("films", ()) if f["id"] != one["id"]] + [one]
            self.library = insights.Library(table)
            self.turn += 1
            if self.process:
                self.patched[one["id"]] = one
                return
            try:
                store.write_json(self.path, table)
                self.stamp = None
                return
            except OSError as error:   # a full disk: the pages have it until the desk is started again
                fault = error
        self.trouble(f"library: {store.fault(fault)}")

    # ---- another copy

    def candidates(self, name, of, file) -> tuple:
        """What the indexers have for a film, or for the episode of a file, as the server puts them in order, and a word
        for this search. The address of each stays here: with some trackers a key of the account is part of it."""
        server = self.server(name)
        if name == "radarr":
            rows, one = server.ask("release", movieId=int(of), timeout=280), self.books().all.get(of) or {}
        else:
            episode = next((e["id"] for e in server.ask("episode", seriesId=int(of)) if str(e.get("episodeFileId")) == str(file)), None)
            if not episode:
                raise self.refused("gone")
            rows, one = server.ask("release", episodeId=episode, timeout=280), self.books().series.get(of) or {}
        rows = [r for r in rows if not any(w in str(r.get("rejections", "")).lower() for w in WRONG_ONE)]
        out = []
        for r in sorted(rows, key=lambda r: r.get("releaseWeight") or 0):
            quality = (r.get("quality") or {}).get("quality") or {}
            said = [x["name"] for x in r.get("languages") or [] if x.get("name") and x["name"] not in ("Unknown", "Original")]
            peers = r.get("seeders")
            right = not said or not one.get("language") or one["language"] in said
            out.append({"release": r.get("title") or "", "sharp": insights.sharp({"resolution": quality.get("resolution"), "quality": quality.get("name") or ""}), "quality": quality.get("name") or "", "size": r.get("size") or 0,
                        "peers": peers, "from": r.get("indexer") or "", "languages": said, "right": right, "fits": right and (peers is None or peers >= 5), "why": str((r.get("rejections") or [""])[0])[:160],
                        "address": (r.get("guid"), r.get("indexerId")), "season": r.get("seasonNumber"), "parts": None if r.get("fullSeason") else r.get("mappedEpisodeNumbers") or r.get("episodeNumbers") or []})
        out.sort(key=lambda r: (not r["fits"], not r["right"]))
        search = secrets.token_urlsafe(9)
        with self.lock:
            self.found[search] = {"server": name, "of": int(of), "file": str(file), "rows": out, "has": name == "sonarr" or "file" in one}
            for old in list(self.found)[:-30]:
                del self.found[old]
        return search, [{**{k: v for k, v in r.items() if k not in ("address", "season", "parts")}, "n": n} for n, r in enumerate(out[:40])]

    def grab(self, search, number, agreed):
        """Has one of them downloaded. When it has come, the server puts it in the place of the file that is there."""
        try:
            found = self.found[search]
            one = found["rows"][number]
        except (KeyError, IndexError):
            raise self.refused("gone") from None
        if found["has"] and not agreed:
            raise self.refused("confirm")
        self.desk.records.note(server=found["server"], title=one["release"])
        server = self.server(found["server"])
        if found["server"] == "radarr":
            old = [server.ask(f"movie/{found['of']}").get("movieFile") or {}]
        else:   # a release can have more than the one episode, and takes the place of the files of all of them
            going = {e.get("episodeFileId") for e in server.ask("episode", seriesId=found["of"]) if str(e.get("episodeFileId")) == found["file"] or e.get("seasonNumber") == one["season"] and (one["parts"] is None or e.get("episodeNumber") in one["parts"])}
            old = server.several("episodefile", "episodeFileIds", going - {0, None})
        stuck.spare(self.desk, None, [f.get("path") for f in old])
        server.ask("release", {"guid": one["address"][0], "indexerId": one["address"][1]}, timeout=120)
        self.asked = 0

    # ---- a missing part, and a film nobody recognised

    def want(self, saga, parts, now) -> list:
        """Adds the missing parts of a series of films, with the settings Radarr has for that series, and looks for them."""
        table = next((c for c in self.books().table.get("sagas", ()) if c["id"] == saga), None)
        titles = {p["tmdb"]: p["title"] for p in table["parts"]} if table else {}
        if not table or not parts or not set(parts) <= set(titles):
            raise self.refused("gone")
        self.desk.records.note(server="radarr", count=len(parts), title=titles[parts[0]] if len(parts) == 1 else "")
        return self.go([(self.job("want", titles[tmdb], now, tmdb), lambda tmdb=tmdb: self._want(tmdb, table)) for tmdb in parts])

    def _want(self, tmdb, table):
        server, known = self.server("radarr"), self.books().by_tmdb.get(tmdb)
        if known:
            server.ask("movie/editor", {"movieIds": [known["id"]], "monitored": True}, "PUT")
            server.command("MoviesSearch", movieIds=[known["id"]])
            self._patch(server.ask(f"movie/{known['id']}"))
        else:
            self._add(tmdb, table, search=True)

    def _add(self, tmdb, table=None, search=False) -> dict:
        server, table = self.server("radarr"), table or {}
        most = Counter((c["profile"], c["root"]) for c in self.books().table.get("sagas", ()) if c.get("profile") and c.get("root")).most_common(1)
        profile, root = table.get("profile") or (most[0][0][0] if most else None), table.get("root") or (most[0][0][1] if most else None)
        profile, root = profile or server.ask("qualityprofile")[0]["id"], root or server.ask("rootfolder")[0]["path"]
        about = server.ask("movie/lookup/tmdb", tmdbId=int(tmdb))
        made = server.ask("movie", {**about, "qualityProfileId": profile, "rootFolderPath": root, "monitored": True, "minimumAvailability": "released", "addOptions": {"searchForMovie": search}})
        self._patch(made)
        return made

    def recognise(self, number, words="") -> list:
        """The films a download may be: what Radarr finds for the title and year of its release, or for the words that
        somebody typed."""
        item = self.item("radarr", number)
        title, year = insights.named(item["release"])
        if not title and not words:
            return []
        rows = self.server("radarr").ask("movie/lookup", term=words or f"{title} {year}")
        near = [m for m in rows if m.get("tmdbId") and (words or abs((m.get("year") or 0) - year) <= 1)][:6]
        out = []
        for m in near:
            one = self.books().by_tmdb.get(m["tmdbId"]) or {}
            has = insights.beside(item, one["file"]) if "file" in one else {"file": 0, "has": "", "better": True}
            out.append({"tmdb": m["tmdbId"], "title": m["title"], "year": m.get("year") or 0, "min": m.get("runtime") or 0, "same": insights.plain(m["title"]) == title, **has,
                        "right": not one or insights.answers(item, one), "languages": insights.told(item), "language": one.get("language", "")})
        return out


__all__ = ["Shelf"]
