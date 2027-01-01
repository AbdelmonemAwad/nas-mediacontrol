# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The two books of the desk. In `deeds` stands whatever was asked of it, by whom, and what came of that; in `faults` what
went wrong, since when and for how long. Whoever presses a button and sees nothing happen finds the reason here.

A book is a file of lines, and a line is never changed: what is learned later about an entry is a line of its own with
the same number. So an entry that has a beginning and no end tells that the desk was cut off in the middle of it."""
from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from collections import Counter, deque

from . import store
from .rhythm import Rhythm
from .sections import PROGRAMS
from .wire import clean

BOOKS = {"deeds": "deeds.log", "faults": "faults.log"}
LONG = 3_000_000     # bytes; a book that is longer becomes the one before it, and the one before that is gone
KEPT = 4000          # entries of each book that the page can show
MANY = 50            # of them at a time
ROWS = 60            # things that one deed was done with, as far as they are told one by one
AGAIN = 600          # the same fault within so many seconds is one entry, with a number
FLUSH = 60           # and how often it came is written down no more often than this
FLOOD = 300          # new faults in one hour: a visitor can bring some of them about
SURE = ("done", "odd", "stopped", "part", "refused", "failed", "broken")   # how a deed can end; until then it "runs". One that is "odd" was done, and there is something to know about it
BAD = ("part", "refused", "failed", "broken")
AWAY = ("server_silent", "server_slow", "key_refused", "not_let_in")   # the server itself is out of reach, whatever it was asked
PLAIN = ("server_set", "server_removed", "settings", "test")   # what was done to the desk itself is told whichever sections are shown
OLDER = {"signed_in": "login", "torrent_added": "torrent_add", "tool_added": "add", "tool_removed": "remove", "tool_back": "give_back", "imported": "import", "put_back": "back", "decided": "decide"}   # as versions before this one called them


# How the end of a run is told here; the tools have more words for it.
ENDS = {"finished": "done", "warnings": "odd", "look": "odd", "stopped": "stopped", "interrupted": "broken", "lost": "broken", "missed": "refused", "skipped": "refused", "refused": "refused"}


def _short(value, limit=300) -> str:
    """One line, without addresses: one can have a key of an account in it."""
    return clean(re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", str(value or "")), limit).encode("utf-8", "replace").decode("utf-8")


def undone(error) -> tuple:
    """(state, code, detail) for something that ended with an error. When an order went out and only its answer is missing,
    nobody knows whether it was carried out: that is not a failure, and to give it once more could be one."""
    return ("broken", "sent_unheard", error.detail) if getattr(error, "sent", False) else ("failed", error.code, error.detail)


class Records:
    def __init__(self, folder, clock=time.time, shut=lambda value: value, notes=None, asked=lambda server: True):
        """`shut` takes the keys of the desk out of what is written down."""
        self.rhythm = Rhythm(os.path.join(folder, "rhythm.json"), clock, [] if notes is None else notes)
        self.folder, self.clock, self.shut, self.asked = folder, clock, shut, asked
        self.lock = threading.RLock()
        self.books, self.last = {book: {} for book in BOOKS}, 0
        self.jobs, self.early = {}, {}     # {work of the desk: the deeds that wait for it}, and what was heard of works nobody has named yet
        self.mine = threading.local()      # the deed that this thread is at
        self.flushed, self.hour, self.news = {}, 0, 0
        self.servers = {}                  # {name: how it answered last}
        self.seen = self.sign = 0          # the number of the entry up to which somebody has read, and when the last desk wrote something
        self.late, self.torn = {book: [] for book in BOOKS}, set()   # lines the disk did not take, and books whose last line is no whole one
        self._load()

    # ---- the files

    def _path(self, name):
        return os.path.join(self.folder, name)

    def _load(self):
        for book, name in BOOKS.items():
            for path in (self._path(name + ".1"), self._path(name)):
                for line in self._lines(path):
                    self._fold(book, line)
            with contextlib.suppress(OSError):
                if store.read(self._path(name), 1, end=True) not in (b"", b"\n"):
                    self.torn.add(book)   # it was cut off in the middle of a line, and what comes next begins a new one
        if not self.books["deeds"]:
            lines = [line for old in ("journal.log.1", "journal.log") for line in map(self._older, self._lines(self._path(old))) if line]
            self._put("deeds", lines)
            for line in lines:
                self._fold("deeds", line)
        self.seen = next((e["n"] for e in reversed(self.books["deeds"].values()) if e["what"] == "log_read"), 0)
        self.sign = max((at for entries in self.books.values() for e in entries.values() for at in (e["at"], e.get("end") or 0, e.get("last") or 0, e.get("over") or 0)), default=0)

    @staticmethod
    def _lines(path):
        try:
            text = store.read(path, 2 * LONG, end=True).decode("utf-8", "replace")
        except OSError:
            return
        for line in text.split("\n"):   # and at nothing else: a name can have a sign in it that also ends a line
            try:
                line = json.loads(line)
            except (ValueError, RecursionError):
                continue   # the first may be cut, and the last of a desk that was cut off as well
            if isinstance(line, dict):
                yield line

    def _older(self, line):
        """An entry of the journal that versions before this one kept. That a run was asked for stands there beside its end."""
        what, at = line.get("what"), line.get("at")
        if not isinstance(what, str) or type(at) is not int or what == "asked":
            return None
        self.last += 1
        state = "refused" if what == "wrong_password" else "done"
        if what == "ended":
            what, state = "run", ENDS.get(line.get("state"), "failed")
        elif what == "torrents":
            what = f"torrents_{line.get('act')}"
        elif what == "server":
            what = "server_set" if line.get("set") else "server_removed"
        elif what == "settings" and line.get("tool"):
            what = "configure"
        elif what == "wrong_password":
            what = "login"
        more = {k: line[k] for k in ("server", "tool", "act", "count") if line.get(k)} | ({"outcome": str(line["state"])} if line.get("state") else {}) | ({"code": "wrong_password"} if state == "refused" else {})
        return {"n": self.last, "at": at, "end": at, "what": OLDER.get(what, what), "state": state, **more}

    @staticmethod
    def _entry(line) -> dict:
        return {"rows": [], "server": "", "tool": "", "title": "", "count": 0, "code": "", "detail": "", "by": "you", "end": None, "state": "runs", **line}

    def _fold(self, book, line):
        n, entries = line.get("n"), self.books[book]
        if type(n) is not int or n < 1:
            return
        self.last = max(self.last, n)
        if line.get("gone"):
            entries.pop(n, None)
        elif isinstance(line.get("at"), (int, float)) and isinstance(line.get("what" if book == "deeds" else "code"), str):
            entries[n] = self._entry(line)
        elif n in entries:
            if isinstance(row := line.get("row"), dict):
                entries[n]["rows"].append({"title": "", "state": "done", "code": "", "detail": "", **row})
            entries[n].update({k: v for k, v in line.items() if k != "row"})
        while len(entries) > KEPT:
            del entries[next(iter(entries))]

    def _write(self, book, line):
        """Into the book and into its file."""
        line = self.shut(line)
        self._fold(book, line)
        self._put(book, [line])

    def _put(self, book, lines):
        """A full disk is told by the runs themselves, and keeps nobody from anything. What it did not take is written as
        soon as it has room again: a deed without its end would look as if it had been cut off."""
        path, lines = self._path(BOOKS[book]), [*self.late[book], *lines]
        if not lines:
            return
        text = ("\n" if book in self.torn else "") + "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines)
        try:
            if os.path.exists(path) and os.path.getsize(path) > LONG:
                os.replace(path, path + ".1")
            with open(path, "ab", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
                size = f.tell()
                try:
                    f.write(text.encode("utf-8"))
                    f.flush()
                except OSError:
                    os.truncate(path, size)   # no half of a line stays
                    raise
        except OSError:
            self.late[book] = lines[-KEPT:]
        else:
            self.late[book] = []
            self.torn.discard(book)

    # ---- what was asked for

    def begin(self, what, by="you", server="", title="", count=0, at=None, **more) -> int:
        """Something is about to be done. The number of its entry is given back, for whatever is learned of it later."""
        with self.lock:
            self.last += 1
            line = {"by": by, "server": server, "title": _short(title), "count": count, **more}
            self._write("deeds", {"n": self.last, "at": int(at if at is not None else self.clock()), "what": what, **{k: v for k, v in line.items() if v not in ("", 0, None)}})
            return self.last

    @contextlib.contextmanager
    def of(self, n):
        """While this lasts, whoever knows more of the deed can tell it with `note`, and need not know its number."""
        before, self.mine.n = getattr(self.mine, "n", 0), n
        try:
            yield n
        finally:
            self.mine.n = before

    def at_it(self) -> int:
        return getattr(self.mine, "n", 0)

    def keep(self) -> int:
        """The deed of this thread goes on after its answer, and whoever calls this will tell how it ended. What it is about
        is written down now: that can take hours, and the desk may be cut off meanwhile."""
        with self.lock:
            if entry := self.books["deeds"].get(self.at_it()):
                self._write("deeds", {"n": self.at_it(), "stays": True, **entry.pop("noted", {})})
            return self.at_it()

    def again(self, n) -> int:
        """A deed that was given up goes on after all, and has no end again."""
        with self.lock:
            if n in self.books["deeds"]:
                self._write("deeds", {"n": n, "state": "runs", "end": None, "code": "", "detail": "", "outcome": ""})
                return n
            return 0

    def has(self, n) -> bool:
        with self.lock:
            return n in self.books["deeds"]

    def stays(self, n) -> bool:
        with self.lock:
            return bool(self.books["deeds"].get(n, {}).get("stays"))

    def note(self, **about):
        """What the deed of this thread is about. It is written down with its end, or before when that is far away."""
        with self.lock:
            entry = self.books["deeds"].get(self.at_it())
            if entry and entry["state"] not in SURE:
                about = self.shut({k: _short(v) if isinstance(v, str) else v for k, v in about.items()})
                entry.update(about)
                entry.setdefault("noted", {}).update(about)

    def forget(self, n):
        """It was only a question, or the page asks somebody first."""
        with self.lock:
            self._write("deeds", {"n": n, "gone": True})

    def end(self, n, state="done", code="", detail="", rows=(), at=None, **more):
        """`at` is when it ended, for one that is learned of later."""
        with self.lock:
            entry = self.books["deeds"].get(n)
            if not entry or entry["state"] in SURE:
                return
            for row in list(rows)[:ROWS]:
                self._row(n, row)
            self._write("deeds", {"n": n, "end": int(at if at is not None else self.clock()), "state": state if state in SURE else "failed", **entry.pop("noted", {}), **({"code": code} if code else {}), **({"detail": _short(detail)} if detail else {}), **more})

    def deed(self, what, state="done", code="", detail="", rows=(), **about) -> int:
        """Something that is over already."""
        with self.lock:
            n = self.begin(what, **about)
            self.end(n, state, code, detail, rows)
            return n

    def _row(self, n, row):
        """One of the things a deed was done with, and what came of it."""
        self._write("deeds", {"n": n, "row": {"title": _short(row.get("title"), 200), "state": row.get("state") or "done", "code": str(row.get("code") or ""), "detail": _short(row.get("detail")), **({"section": row["section"]} if row.get("section") else {})}})

    # ---- works that go on after the answer

    def follow(self, n, works, rows=()):
        """`works` are named by whoever does them. The deed ends with the last of them."""
        with self.lock:
            entry = self.books["deeds"].get(n)
            if not entry:
                return
            for row in list(rows)[:ROWS]:
                self._row(n, row)
            if "noted" in entry:   # the works may take hours, and the desk may be cut off meanwhile
                self._write("deeds", {"n": n, **entry.pop("noted")})
            entry["left"] = set(works)
            for work in works:
                self.jobs.setdefault(work, []).append(n)
            for work in [w for w in works if w in self.early]:
                self.worked(work, *self.early[work])
            if not works:
                self._close(n)

    def worked(self, work, title, state, code="", detail="", section=""):
        """One of them is over. That can be before its deed was told of it, and another deed may ask for the same work."""
        state = "stopped" if code == "stopped" else state   # somebody wanted that
        with self.lock:
            self.early[work] = title, state, code, detail, section
            for old in list(self.early)[:-200]:
                del self.early[old]
            for n in self.jobs.pop(work, ()):
                entry = self.books["deeds"].get(n)
                if not entry or entry["state"] in SURE or work not in entry.get("left", ()):
                    continue
                self._row(n, {"title": title, "state": state, "code": code, "detail": detail, "section": section})
                entry["left"].discard(work)
                if not entry["left"]:
                    self._close(n)

    def _close(self, n):
        """How a deed ended is told by what came of its parts, and the reason by the first that was not done."""
        rows = self.books["deeds"][n]["rows"]
        told = next((r for state in ("failed", "broken", "refused", "part", "stopped", "odd") for r in rows if r["state"] == state), {"state": "done", "code": "", "detail": ""})
        some = told["state"] in BAD and any(r["state"] in ("done", "odd", "part") for r in rows)
        self.end(n, "part" if some else told["state"], told["code"], told["detail"])

    # ---- what went wrong

    def fault(self, code, detail="", server="", place="", deed=0, lasts=False) -> int:
        """The same within a few minutes is one entry: how often it came is told with it."""
        detail, place, now = _short(detail), _short(place, 120), int(self.clock())
        with self.lock:
            for entry in reversed(self.books["faults"].values()):
                last = max(entry["at"], entry.get("last") or 0, entry.get("over") or 0)
                if now - last > AGAIN and not (entry.get("lasts") and not entry.get("over")):
                    continue   # and on to the older ones: one that lasts can have begun days ago
                if (entry["code"], entry["server"], entry.get("place", "")) == (code, server, place) and (lasts or entry["detail"] == detail):
                    entry.update(times=(entry.get("times") or 1) + 1, last=now)
                    if entry.get("over") or now - self.flushed.get(entry["n"], 0) >= FLUSH:
                        self.flushed[entry["n"]] = now
                        self._write("faults", {"n": entry["n"], "times": entry["times"], "last": now, "over": None})
                    return entry["n"]
            if self.hour != now // 3600:
                self.hour, self.news, self.flushed = now // 3600, 0, {}
            self.news += 1
            if self.news > FLOOD and not lasts:   # that a server is away is always told: there are ten of them, and no visitor can bring it about
                return 0
            self.last += 1
            line = {"n": self.last, "at": now, "code": code, "detail": detail, "server": server, "place": place, "deed": deed, "lasts": lasts, "times": 1}
            self._write("faults", {k: v for k, v in line.items() if v not in ("", 0, False)} | {"n": self.last, "at": now, "code": code})
            return self.last

    def heard(self, server, code="", detail="", seconds=0.0, large=False):
        """Each answer of a server, and each that did not come. While it is out of reach that is one entry, which ends when
        it answers again. An error in an answer is an answer: whoever asked has to tell of it."""
        if not self.asked(server):   # it was taken out of the settings while a question was on its way, and nobody would ever ask it again
            return
        now = self.clock()
        late = code == "server_slow"   # it took the call, so it is there
        self.rhythm.heard(server, code in AWAY and not late, float("inf") if late else seconds, large)
        with self.lock:
            about = self.servers.setdefault(server, {"at": 0, "times": deque(maxlen=200), "code": "", "since": 0, "n": 0})
            if code in AWAY:
                if about["code"] != code:
                    self._over(about, now)
                    about.update(code=code, since=now)
                about["n"] = self.fault(code, detail, server, lasts=True)
                return
            self._over(about, now)
            about["at"] = now
            about["times"].append((now, seconds))

    def _over(self, about, now):
        if about["code"] and about["n"]:
            self._write("faults", {"n": about["n"], "over": int(now), "times": self.books["faults"].get(about["n"], {}).get("times", 1)})
        about.update(code="", since=0, n=0)

    def anew(self, server):
        """It has another address or key, or is gone: what was known of it does not count any more."""
        self.rhythm.forget(server)
        with self.lock:
            if server in self.servers:
                self._over(self.servers.pop(server), self.clock())

    # ---- the desk itself

    def wake(self, version, alive=()):
        """Called once at the start. What the last desk had begun and not ended was cut off with it, except for the runs
        that go on elsewhere (`alive`)."""
        with self.lock:
            entries = self.books["deeds"]
            before = next((e for e in reversed(entries.values()) if e["what"] in ("desk_started", "desk_updated", "desk_ended", "log_cleared")), None)
            if before and before["what"] != "desk_ended":
                self.fault("desk_broke", time.strftime("%Y-%m-%d %H:%M", time.localtime(self.sign)))
            for entry in list(entries.values()):
                if entry["state"] == "runs" and (not entry.get("run") or entry["run"] not in alive):
                    self.end(entry["n"], "broken", "desk_stopped")
            for entry in list(self.books["faults"].values()):
                if entry.get("lasts") and not entry.get("over"):   # whether it still is will be seen at the first question
                    self._write("faults", {"n": entry["n"], "over": max(entry["at"], entry.get("last") or 0)})
            known = next((e["title"] for e in reversed(entries.values()) if e["what"] in ("desk_started", "desk_updated")), "")
            self.deed("desk_updated" if known and known != version else "desk_started", by="desk", title=version, **({"before": known} if known and known != version else {}))

    def sleep(self):
        self.rhythm.keep()
        with self.lock:
            now = self.clock()
            for about in self.servers.values():
                self._over(about, now)
            self.deed("desk_ended", by="desk")

    # ---- the page

    def looked(self):
        """Somebody has the book of the faults open: from here on only what is new is counted beside its name."""
        with self.lock:
            if self.unread():
                self.seen = self.deed("log_read")

    @staticmethod
    def _told(entry, off):
        """A deed without what belongs to the sections in `off`, or None when nothing is left of it. The title of a film must
        not stand in the book while the films are hidden; that something was done to a program as a whole may."""
        if not off or "what" not in entry or entry["what"] in PLAIN:
            return entry
        rows, own = [r for r in entry["rows"] if r.get("section") not in off], entry.get("section") or PROGRAMS.get(entry["server"], "") or ("films" if entry["what"] in ("decide_fine", "decide_parts") else "")
        less = len(entry["rows"]) - len(rows)
        if own in off and (entry["title"] or entry["rows"]) or less and not rows:
            return None
        if own in off:   # the program is named, and not what it said: that can be the path of a film
            return {**entry, "detail": ""}
        return {**entry, "rows": rows, "count": max(entry["count"] - less, 0), "title": "", "detail": ""} if less else entry   # both can be of one that is left out

    def unread(self, off=()) -> int:
        """Faults, and deeds that ended badly after the page had its answer, since somebody looked last."""
        with self.lock:
            looked = self.books["deeds"].get(self.seen, {}).get("at", 0)   # what was still going on then can have ended since
            late = [e for e in self.books["deeds"].values() if e["state"] in ("part", "failed", "broken") and (e["rows"] or "run" in e or e.get("stays")) and self._told(e, off)]
            return sum(n > self.seen for n in self.books["faults"]) + sum(e["n"] > self.seen or (e["end"] or 0) > looked > 0 for e in late)

    def refuses(self, server) -> bool:
        with self.lock:
            return self.servers.get(server, {}).get("code") in ("key_refused", "not_let_in")

    def ongoing(self) -> int:
        """How many of the things that went wrong are still so."""
        with self.lock:
            return sum(bool(about["code"]) for about in self.servers.values())

    def of_run(self, run) -> int:
        """The deed that a run of a tool has in the book, or 0."""
        with self.lock:
            return next((e["n"] for e in reversed(self.books["deeds"].values()) if e.get("run") == run), 0)

    def page(self, book, state="", program="", words="", start=0, one=0, most=MANY, since=0, off=()) -> dict:
        """The newest first. Among the faults stand also the deeds that were not done, or not wholly. `one` is the number of
        the entry that should be on the page that is given, and `since` leaves out what was over before that time. Of the
        sections in `off` nothing is told but how many entries were left out."""
        with self.lock:
            wiped = next((e for e in reversed(self.books["deeds"].values()) if e["what"] == "log_cleared" and e["title"] == "faults"), {"n": 0, "at": 0})   # what was cleared there stays among the operations
            deeds = [e for e in self.books["deeds"].values() if e["what"] != "log_read" and (book == "deeds" or e["state"] in BAD and (e["n"] > wiped["n"] or (e["end"] or e["at"]) > wiped["at"]))]
            rows = sorted([*deeds, *(self.books["faults"].values() if book == "faults" else ())], key=lambda e: (max(e["at"], e.get("last") or 0), e["n"]), reverse=True)
            told = [t for t in (self._told(e, off) for e in rows) if t]
            left, rows = len(rows) - len(told), [{k: v for k, v in e.items() if k not in ("left", "noted", "stays")} | {"rows": list(e["rows"])} for e in told]
        wanted, rows = words.casefold().split(), [r for r in rows if self._kind(book, r) in ("runs", "now") or max(r["at"], r["end"] or 0, r.get("last") or 0, r.get("over") or 0) >= since]
        fits = [r for r in rows if (not program or program in (r["server"], r["tool"])) and all(w == f"#{r['n']}" or w in " ".join([r["title"], r["detail"], r.get("place", ""), r["server"], *(x["title"] for x in r["rows"])]).casefold() for w in wanted)]
        states = Counter(self._kind(book, r) for r in fits)
        fits = [r for r in fits if not state or self._kind(book, r) == state]
        if one:
            start = next((at for at, r in enumerate(fits) if r["n"] == one), 0) // most * most
        start = start if 0 <= start < len(fits) else 0
        return {"rows": fits[start:start + most], "start": start, "count": len(fits), "states": {"all": sum(states.values()), **states}, "programs": sorted({x for r in rows for x in (r["server"], r["tool"])} - {""}), "left_out": left}

    @staticmethod
    def _kind(book, entry) -> str:
        """What the page sorts by: how a deed ended, and of a fault whether it is still there."""
        return entry["state"] if book == "deeds" else "order" if "what" in entry else "now" if entry.get("lasts") and not entry.get("over") else "over"

    def answers(self) -> dict:
        """{server: when it answered last, how long that takes it usually and at worst within the last hour, what is wrong with
        it, and the hours of the last day}"""
        now = self.clock()
        with self.lock:
            out = {}
            for name, about in self.servers.items():
                took = sorted(s for at, s in about["times"] if now - at < 3600)
                broke = next((e for e in reversed(self.books["faults"].values()) if e["server"] == name and e.get("lasts")), None)
                out[name] = {"at": about["at"], "usual": round(took[len(took) // 2], 2) if took else None, "worst": round(took[-1], 2) if took else None, "code": about["code"], "since": about["since"],
                             "broke": {"n": broke["n"], "at": broke["at"], "over": broke.get("over"), "code": broke["code"]} if broke else None, **self.rhythm.of(name)}
            return out

    def clear(self, book):
        """What is still going on stays, so that it can be told how it ends, and so does the mark of what somebody has read."""
        with self.lock:
            stay = {n: e for n, e in self.books[book].items() if book == "deeds" and (e["state"] == "runs" or n == self.seen)}
            self.books[book], self.late[book] = stay, []
            self.torn.discard(book)
            for name in (BOOKS[book], BOOKS[book] + ".1", *(["journal.log", "journal.log.1"] if book == "deeds" else [])):
                try:
                    os.remove(self._path(name))
                except OSError:
                    pass   # it is not there, or stays: what was read of it is gone from the page
            for about in self.servers.values():
                about["n"] = 0 if book == "faults" else about["n"]
            self._put(book, [{k: v for k, v in e.items() if k not in ("left", "noted")} for e in stay.values()])
            self.deed("log_cleared", title=book)


__all__ = ["AWAY", "ENDS", "MANY", "Records", "undone"]
