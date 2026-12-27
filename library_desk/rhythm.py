# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""How each server answered in the hours before this one, for a page that shows a day at a glance. A question is asked now
and then also while nobody looks, so that a night in which a server was gone can be seen in the morning."""
from __future__ import annotations

import copy
import threading

from . import store

HOURS = 24
SLOW = 3        # seconds; an answer to a small question that takes longer is a slow one
KEEP = 600      # so often what is known is put on the disk
ROUND = 300     # a server that said nothing for so long is asked something small
REFUSED = 3600  # and one that refused the key only so often: some shut whoever comes with a wrong one out


def _fits(table) -> bool:
    """Whether each server has what `heard` and `of` count with. An error there would be taken for one of the server."""
    try:
        return all(type(about["first"]) is int and all(h.isdecimal() and [type(n) for n in marks] == [int] * 3 for h, marks in about["hours"].items()) for about in table["servers"].values())
    except (AttributeError, KeyError, TypeError):
        return False


class Rhythm:
    def __init__(self, path, clock, notes):
        self.path, self.clock, self.lock, self.writing = path, clock, threading.Lock(), threading.Lock()
        self.table, self.kept, self.last = store.kept(path, {"servers": {}}, notes, _fits), clock(), {}

    def heard(self, server, away, seconds=0.0, large=False):
        """`large`: the answer was one that may take its time, and says only that somebody is there."""
        now = self.clock()
        with self.lock:
            self.last[server] = now
            about = self.table["servers"].setdefault(server, {"first": int(now), "hours": {}})
            hour = about["hours"].setdefault(str(int(now // 3600)), [0, 0, 0])   # quick answers, slow ones, and those that did not come
            if away or not large:
                hour[2 if away else 1 if seconds >= SLOW else 0] += 1
            for old in [h for h in about["hours"] if int(h) <= now // 3600 - HOURS]:
                del about["hours"][old]
        if not 0 <= now - self.kept < KEEP:
            self.keep()

    def keep(self):
        """A full disk keeps nobody from anything: it is tried again after a while."""
        self.kept = self.clock()
        with self.writing:
            with self.lock:   # not while it is written: the disk can take its time, and every answer comes by here
                table = copy.deepcopy(self.table)
            try:
                store.write_json(self.path, table)
            except OSError:
                pass

    def quiet(self, server) -> float:
        """How long nothing was asked of it, or as good as for ever."""
        with self.lock:
            quiet = self.clock() - self.last.get(server, 0)
        return quiet if quiet >= 0 else float("inf")   # the clock was set back

    def forget(self, server):
        with self.lock:
            self.last.pop(server, None)
            self.table["servers"].pop(server, None)

    def of(self, server) -> dict:
        """The last 24 hours, the one that goes on being the last: "away" for one in which it was gone at least once,
        "slow" when most of its answers were, "ok", and "" for one in which nobody asked."""
        now = int(self.clock() // 3600)
        with self.lock:
            about = self.table["servers"].get(server) or {"first": 0, "hours": {}}
            hours = [about["hours"].get(str(now - n)) for n in range(HOURS - 1, -1, -1)]
        return {"first": about["first"], "hours": ["" if hour is None else "away" if hour[2] else "slow" if hour[1] > hour[0] else "ok" for hour in hours]}


__all__ = ["REFUSED", "ROUND", "Rhythm"]
