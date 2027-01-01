# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Where the files of the library came from, out of the histories of Radarr and Sonarr.

    python -m mediacontrol.origins FOLDER radarr [-]      with RADARR_URL, RADARR_KEY_FILE and the same for SONARR

reads the history of one server into `origins.json` in FOLDER, beside `library.json`. The first time it goes through all of
it, a thousand entries at once and the newest first, and every part is on the disk before the next one is asked for; after
that only what came since is asked for. It is a program of its own, as look.py is, and may be ended at any moment: it goes on
where it stopped. With "-" it is told on its input what the torrents say of where they are from, since a download that was
handed over by another program has no entry with its site, and which downloads are left out of the pages.

An entry of a history can have the key of an account in it: in the address a download was loaded from, in the number its site
gave it, and behind the address of its page. `fact` takes the few fields that are needed by their names and never looks at the
first two, and nothing that an error says goes further than its kind.

What is not in the history is not known. Nothing here guesses, and nothing here changes anything anywhere."""
from __future__ import annotations

import calendar
import contextlib
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from collections import Counter, defaultdict

from library_check.sources import get, settled

from . import judge, store
from .arr import group_of
from .torrents import is_guarded, mostly, site_of
from .wire import Silent, clean

FORMAT = 3           # another number whenever something else is kept: what an older version wrote is then read anew
SERVERS = ("radarr", "sonarr")
SIZE = 1000          # entries of one answer
PAUSE = 1.5          # seconds after each of them, in which the server has time for somebody else
HOUR = 3600          # the library is read for some minutes, and what came meanwhile may be missing in it
OPEN = 90 * 86400    # a download of which nothing was heard for so long, and that has no file any more, is only counted from then on
LEAST = 3            # with fewer downloads than this nothing can be said about a site
CALM = 180           # seconds after a start in which nothing is asked: everything starts then
AGAIN, LATER = 60, 600   # so long after one reading comes the next, and so long after one that failed
TOO_LONG = 3600      # for one reading. What it has by then is not lost
DAY = 86400
SHARE, PATIENCE = 3, 20   # how many times as long as the last answer of Transmission took nobody asks it here, and the seconds it is at most
ASKED, TURNS = 100, 5    # torrents whose comment is asked for at once, and how often before one reading

WHAT = {"grabbed": "asked", "downloadFolderImported": "came", "movieFolderImported": "came", "seriesFolderImported": "came", "movieFileDeleted": "left", "episodeFileDeleted": "left", "downloadFailed": "failed", "downloadIgnored": "failed"}
WHY = {"upgrade": "better", "manual": "hand", "missingfromdisk": "missing"}   # why a file left, as the servers call it and as it is called here; anything else is "other"

# One download and one file, as they lie in the book: a list each, since there are ten thousands of them.
LOAD = ("site", "by", "page", "kind", "group", "client", "first", "last", "came", "failed", "files", "replaced", "removed", "tracker", "private", "labels", "spot")   # `site` by its page and `tracker` by its torrent, `by` is the name of the indexer; `private` and `labels` are None until its torrent was seen, and `spot` is where that lies
FILE = ("load", "at", "of", "release", "group", "size", "pieces", "old", "gone", "over")   # `of` its film or series, `size` as it was taken in, `pieces` the film or the episodes in it, `old` what was there before; `gone` why it left, and `over` when
OLD = ("name", "why", "site", "when", "load")   # a file that was there before: why it left and when, and the download it came with
COUNT = {"loads": 0, "came": 0, "failed": 0, "files": 0, "replaced": 0, "removed": 0, "last": 0, "private": 0, "open": 0, "kind": ""}   # what stays of the downloads of a site once they are forgotten
BLANK = {**dict.fromkeys(("site", "by", "page", "kind", "group", "client", "tracker", "spot"), ""), **dict.fromkeys(("first", "last", "came", "failed", "files", "replaced", "removed"), 0), "private": None, "labels": None}

# What a path can have in it that is a key, or that leads to a file and to no page.
SECRET = re.compile(r"[;=&]|(?:^|/)(?:rss|dl|download|api|token|secret|key|pass)(?:/|$)|(?:pass|api|auth)[_-]?key|torrent[_-]?pass|[0-9a-f]{8}-[0-9a-f]{4}-|(?=[A-Za-z]*[0-9])(?=[0-9]*[A-Za-z])[A-Za-z0-9]{16,}|[A-Za-z0-9]{20,}", re.I)
TURN = re.compile(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[A-Z])(?=[a-z0-9])|(?<=[0-9])(?=[A-Za-z])")   # from small letters to capitals to digits, and back
PLAIN = re.compile(r"\d{3,4}[pi]|[xh]26[456]|\d+bit|e?ac3|mp[34]|ddp?\d*|aac\d*|dts\d*|av1|vp9|hdr\d*|\dk|\d+(?:ch|fps|mb|gb)|(?:cd|dvd|bd|v|e|ep|s)\d+|\d+(?:st|nd|rd|th)", re.I)   # short words with a digit that stand in the name of many a release
AT_HOME = (".local", ".lan", ".home", ".internal", ".localhost", ".home.arpa")


# ---- an entry of a history

def when(text) -> int:
    with contextlib.suppress(ValueError, TypeError, OverflowError):
        return max(0, calendar.timegm(time.strptime(text[:19], "%Y-%m-%dT%H:%M:%S")))   # a date that was never set is that of the year 1
    return 0


def words(text, longest=300) -> str:
    """A name in one line, without an address in it."""
    return " ".join(clean(text, longest).split())


def named(indexer) -> str:
    """A site is the same one whoever passed it on."""
    return re.sub(r"\s*\((?:Prowlarr|Jackett)\)$", "", words(indexer, 80))


def _parts(address) -> tuple:
    """(scheme, name of the server with its port, path), or nothing when it is no address that is good outside this house."""
    with contextlib.suppress(ValueError):
        parts = urllib.parse.urlsplit(str(address or "").strip()[:2000])
        host, port = (parts.hostname or "").strip("."), parts.port
        if parts.scheme in ("http", "https") and "." in host and not re.fullmatch(r"[0-9.]+", host) and ":" not in host and not host.endswith(AT_HOME) and not re.search(r"[\s\\<>\"'%\x00-\x1f\x7f]", host):
            return parts.scheme, f"{host}:{port}" if port else host, parts.path
    return ()


def _keyed(text) -> bool:
    """Whether there may be a key in a path or in the name of a server. One that was made by chance can have a "-" in it at any
    place, and goes back and forth between small letters, capitals and digits; no word in the name of a release does so often. It
    can also be written in small groups."""
    words_, odd = re.split(r"[^A-Za-z0-9]+", re.sub(r"(?i)s\d+(?:e\d+)+", "", text)), 0
    for word in words_:
        if not 3 <= len(word) <= 5 or PLAIN.fullmatch(word):
            odd = 0
        elif len(TURN.findall(word)) > 1 or not word.isalpha() and not word.isdigit():
            odd += 1
        if odd > 2:
            return True
    return bool(SECRET.search(text)) or any(len(word) > 5 and len(TURN.findall(word)) > 3 for word in words_)


def page_of(address) -> str:
    """The page of a release without what stands behind it and without a login, or "" when its path, or what stands before the
    name of its site, may have a key in it."""
    parts = _parts(address)
    with contextlib.suppress(ValueError):
        if parts and "%" not in (path := urllib.parse.unquote(parts[2])) and not _keyed(path) and not _keyed(parts[1].partition(":")[0].removesuffix(site_of(parts[1]))):
            return judge.web_address(f"{parts[0]}://{parts[1]}{parts[2]}")
    return ""


def site_in(address) -> str:
    parts = _parts(address)
    return site_of(parts[1]) if parts else ""


def number_of(download) -> str:
    """What a program that loads calls a download. Some call it by its name, and that is kept as it is written here."""
    return words(download, 120).upper()


def fact(entry) -> dict | None:
    """What is kept of one entry, or None. Only what is named here is taken out of it; whatever else it has is let go with it."""
    what, data = WHAT.get(str(entry.get("eventType"))), entry.get("data")
    if not what or type(entry.get("id")) is not int:
        return None
    data = data if isinstance(data, dict) else {}

    def number(value):
        return int(value) if str(value or "").isascii() and str(value or "").isdigit() else 0
    out = {"id": entry["id"], "at": when(entry.get("date")), "what": what}
    if what == "left":
        out.update(piece=number(entry.get("movieId") or entry.get("episodeId")), name=re.split(r"[/\\]", words(entry.get("sourceTitle"), 2000))[-1][:300], why=WHY.get(str(data.get("reason") or "").lower(), "other"))
        return out
    out["load"] = number_of(entry.get("downloadId"))
    if what == "asked":
        address = data.get("nzbInfoUrl")
        out.update(by=named(data.get("indexer")), page=page_of(address), site=site_in(address), group=words(data.get("releaseGroup"), 40), kind={"1": "usenet", "2": "torrent"}.get(str(data.get("protocol")), str(data.get("protocol")).lower()))
        out["kind"] = out["kind"] if out["kind"] in ("usenet", "torrent") else "torrent" if data.get("torrentInfoHash") else ""
    elif what == "came":
        out.update(file=number(data.get("fileId")), of=number(entry.get("movieId") or entry.get("seriesId")), piece=number(entry.get("movieId") or entry.get("episodeId")), name=words(entry.get("sourceTitle")), size=number(data.get("size")), group=words(data.get("releaseGroup"), 40), client=words(data.get("downloadClientName") or data.get("downloadClient"), 80))
    return {k: v for k, v in out.items() if v != "" or k == "load"}


# ---- one server, while its history is gone through

def _right(name, value) -> bool:
    if name == "private":
        return value in (None, 0, 1)
    if name == "labels":
        return value is None or isinstance(value, list) and all(isinstance(v, str) for v in value)
    if name == "old":
        return value is None or isinstance(value, list) and len(value) == len(OLD) and all(map(_right, OLD, value))
    if name == "pieces":
        return isinstance(value, list) and all(type(v) is int for v in value)
    if name == "page":   # it goes out as a link
        return isinstance(value, str) and bool(re.fullmatch(r"(?:https?://[^\s\\<>\"']+)?", value))
    return isinstance(value, str) if name in ("site", "by", "kind", "group", "client", "tracker", "spot", "load", "release", "gone", "name", "why") else type(value) is int and 0 <= value < 10**15


def _sound(one) -> dict:
    """What was kept of one server, or ValueError when something in it is no such thing as it is compared and counted with:
    somebody may have edited the file, and an error that came later would come again with each reading."""
    fits = (len(one["last"]) == 2 and all(_right("", n) for n in (*one["last"], one["first"], one["there"])) and isinstance(one["url"], str) and all(type(one[k]) in (int, float) and 0 <= one[k] < 10**12 for k in ("at", "library"))
            and all(len(x) == len(LOAD) and all(map(_right, LOAD, x)) for x in one["loads"].values()) and all(number.isdigit() and len(x) == len(FILE) and all(map(_right, FILE, x)) for number, x in one["files"].items())
            and all(piece.isdigit() and x and _right("old", x) for piece, x in one["before"].items()) and all(k in COUNT and _right("many" if k in ("private", "open") else k, v) for count in one["counts"].values() for k, v in count.items())
            and all(type(n) is int for sites in one["indexers"].values() for n in sites.values()))
    if not fits:
        raise ValueError("another shape")
    return one


class Memory:
    """What is known of the files of one server. `take` is given the facts from the oldest to the newest."""

    def __init__(self, table=None):
        table = _sound(table) if table else {}
        self.loads = {number: dict(zip(LOAD, row)) for number, row in table.get("loads", {}).items()}
        self.files = {int(number): {**dict(zip(FILE, row)), "pieces": list(row[FILE.index("pieces")])} for number, row in table.get("files", {}).items()}
        self.before = {int(piece): row for piece, row in table.get("before", {}).items()}   # {film or episode: what was there last}, until something else comes
        self.counts = defaultdict(lambda: dict(COUNT), {site: {**COUNT, **one} for site, one in table.get("counts", {}).items()})
        self.indexers = {by: dict(sites) for by, sites in table.get("indexers", {}).items()}   # {indexer: {site that its pages lead to: how many of its downloads did}}
        self.last, self.first = tuple(table.get("last", (0, 0))), table.get("first", 0)   # when the newest entry was written and its number, and when the oldest was
        self.at = {piece: number for number, f in self.files.items() for piece in f["pieces"]}

    def take(self, f):
        self.first = min(self.first or f["at"], f["at"] or self.first)
        if f["what"] == "left":
            return self._left(f)
        load = None
        if f["load"]:   # a file that somebody brought in by hand belongs to no download
            load = self.loads.setdefault(f["load"], {**BLANK, "first": f["at"]})
            load["last"] = max(load["last"], f["at"])
        if f["what"] == "came":
            self._came(f, load)
        elif load and f["what"] == "failed":
            load["failed"] = 1
        elif load:
            was = load["site"]
            load.update({k: f[k] for k in ("site", "by", "page", "kind", "group") if f.get(k)})
            if load["site"] != was:   # a whole season is asked for with an entry for each episode, and is one download
                self._leads(load["by"], load["site"])

    def _leads(self, by, site):
        """One that passes on what it found at many sites leads to several, and its name alone says nothing then: three are as good as all."""
        sites = self.indexers.get(by, {})
        if by and site and (site in sites or len(sites) < 3):
            self.indexers[by] = {**sites, site: sites.get(site, 0) + 1}

    def _came(self, f, load):
        number, piece = f["file"], f["piece"]
        if load:
            load["came"], load["client"], load["group"] = 1, f.get("client") or load["client"], load["group"] or f.get("group", "")
        if not number:   # which file it became was not written down in those days
            return
        if number not in self.files:
            self.files[number] = {"load": f["load"], "at": f["at"], "of": f["of"], "release": f.get("name", ""), "group": f.get("group", ""), "size": f.get("size", 0), "pieces": [], "old": None, "gone": "", "over": 0}
            if load:
                load["files"] += 1
        file, was = self.files[number], self.at.get(piece)
        if was not in (None, number) and was in self.files:   # that the other one left was not written down, and there is one file for each
            self._left({"piece": piece, "name": self.files[was]["release"], "why": "better", "at": f["at"]})
        if piece and piece not in file["pieces"]:
            file["pieces"].append(piece)
        file["old"] = self.before.pop(piece, None) if not file["old"] else file["old"]
        self.before.pop(piece, None)   # of a file with several episodes that took the place of several files, the first is told
        self.at[piece] = number

    def _left(self, f):
        if not f["piece"]:
            return
        file = self.files.get(self.at.pop(f["piece"], None))
        if file and not file["gone"]:
            file["gone"], file["over"] = f["why"], f["at"]
        self.before[f["piece"]] = [f.get("name", ""), f["why"], self.site(self.loads.get(file["load"])) if file else "", f["at"], file["load"] if file else ""]

    def site(self, load) -> str:
        """The name under which a download is counted, by the same rule as `Sources.site`."""
        return load and _site(load, *alias(self.indexers, load["by"])) or ""

    def learn(self, torrents):
        """What the torrents say of themselves, {hash: [site, private, page, labels, where it lies]}, as long as they are there.
        By the last two somebody can leave one out of the pages, also when it is gone."""
        for number, (site, private, page, labels, spot) in torrents.items():
            if load := self.loads.get(number):
                new = site and site != load["tracker"]
                load["tracker"], load["private"], load["kind"], load["labels"], load["spot"] = site or load["tracker"], int(private), "torrent", labels, spot
                if page and not load["page"]:
                    load["page"], load["site"] = page, load["site"] or site_in(page)
                if private and new and not load["site"]:   # only a private site has a tracker of its own
                    self._leads(load["by"], site)

    def settle(self, there, taken, now, veiled=()):
        """Forgets what is no longer in the library, and keeps the count of it by its site. `there` are the numbers of the
        files as the library had them when it was `taken`. Downloads in `veiled` are left out of the pages, and a count would
        tell of their site once nobody knows any more that they were."""
        for number, f in list(self.files.items()):
            if number in there:
                if f["gone"] and f["over"] < taken - HOUR:   # it is there all the same
                    f["gone"], f["over"] = "", 0
            elif f["at"] < taken - HOUR:
                if load := self.loads.get(f["load"]):
                    load["replaced" if f["gone"] == "better" else "removed"] += 1
                del self.files[number]
        used = {f["load"] for f in self.files.values()}
        for number, load in list(self.loads.items()):
            if number not in used and number not in veiled and now - load["last"] > OPEN:
                count = self.counts[self.site(load)]
                for name in ("came", "failed", "files", "replaced", "removed"):
                    count[name] += load[name]
                count.update(loads=count["loads"] + 1, last=max(count["last"], load["last"]), private=count["private"] + (load["private"] == 1), open=count["open"] + (load["private"] == 0), kind=load["kind"] or count["kind"])
                del self.loads[number]
        self.before = {piece: row for piece, row in self.before.items() if now - row[3] <= OPEN}

    def table(self) -> dict:
        return {"last": self.last, "first": self.first, "loads": {number: [x[k] for k in LOAD] for number, x in self.loads.items()}, "files": {number: [x[k] for k in FILE] for number, x in self.files.items()}, "before": self.before, "counts": dict(self.counts), "indexers": self.indexers}


def alias(indexers, by) -> tuple:
    """(the site an indexer stands for when its pages all lead to one, whether enough of them did to go by that)."""
    sites = indexers.get(by) or {}
    return next(((site, many >= LEAST) for site, many in sites.items() if len(sites) == 1), ("", False))


def _site(load, leads, sure, tracker="") -> str:
    """The one name of a site, everywhere: that of the page the release was found on, that of its indexer, that of its tracker,
    and where nobody knows more the name of the indexer. An indexer of which one or two pages were seen may pass on what it
    finds at many sites, so what the torrent says goes before that."""
    return load["site"] or sure and leads or tracker or load["tracker"] or leads or load["by"]


# ---- the program

def _entries(answer, name) -> list:
    if not isinstance(answer, list) or not all(isinstance(e, dict) for e in answer):
        raise SystemExit(f"{name}_URL gave no usable answer: its history has another shape")
    return [e for e in answer if type(e.get("id")) is int]


def _parts_of(folder, server) -> list:
    """The files with the parts of a first reading, in the order in which they were written."""
    return sorted(glob.glob(os.path.join(glob.escape(folder), "origins", f"{server}-*.json")))


def _part(path, url):
    try:
        table = store.read_json(path, {})
        fits = table["format"] == FORMAT and table["url"] == url and isinstance(table["facts"], list) and len(table["top"]) == 2 and all(type(n) is int for n in (*table["top"], table["page"], table["total"], table["size"]))
        return table if fits else None
    except (store.Damaged, KeyError, TypeError):
        return None


def _tidy(folder, server):
    for path in _parts_of(folder, server):
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
    with contextlib.suppress(OSError):   # the other server may have its own there
        os.rmdir(os.path.join(folder, "origins"))


def _first(env, name, folder, server, url, say) -> Memory:
    """The whole history, once. Each part is a file of its own until all are there, so that nothing is asked for twice when
    this ends in between, and a large history is never in the memory as a whole."""
    parts = _parts_of(folder, server)
    last = _part(parts[-1], url) if parts else None
    if parts and not last:
        _tidy(folder, server)
        parts = []
    page, total, size = (last["page"] + 1, last["total"], last["size"]) if last else (1, 0, 1)
    done = bool(last) and last["page"] * size >= total
    while not done:
        answer = get(env, name, f"history?page={page}&pageSize={SIZE}&sortKey=date&sortDirection=descending")
        entries, now = _entries(answer.get("records") if isinstance(answer, dict) else None, name), answer.get("totalRecords") or 0
        size = max(size, len(entries))   # a server may give fewer at once than it was asked for
        if now < total and page > 1:   # so many were deleted, and what stood behind them moved up: some of it would be passed over
            page, total = max(1, page + (now - total) // size), now
            continue
        total = max(now, 0)
        parts.append(os.path.join(folder, "origins", f"{server}-{len(parts) + 1:06}.json"))
        store.write(parts[-1], json.dumps({"format": FORMAT, "url": url, "page": page, "total": total, "size": size, "top": [max((when(e.get("date")) for e in entries), default=0), max((e["id"] for e in entries), default=0)], "facts": [f for f in map(fact, entries) if f]}, ensure_ascii=False, separators=(",", ":")))
        done = not entries or page * size >= total
        say(f"at {server} {page} {max(page, -(-total // size))}")
        page += 1
        if not done:
            time.sleep(PAUSE)
    memory, seen = Memory(), set()
    memory.last = tuple(_read(parts[0], folder, server, url)["top"])
    for path in reversed(parts):
        for f in sorted(_read(path, folder, server, url)["facts"], key=lambda f: f["id"]):
            if f["id"] not in seen and f["id"] <= memory.last[1]:   # an entry moves on while newer ones come, and these are asked for after this
                seen.add(f["id"])
                memory.take(f)
    return memory


def _read(path, folder, server, url) -> dict:
    table = _part(path, url)
    if not table:
        _tidy(folder, server)
        raise SystemExit("a part of what was read is damaged, and all of it is read again")
    return table


def _new(env, name, last, now):
    """What was written since, the oldest first, or None when the history is another one than it was: an entry that is newer
    than the last one and has a lower number comes from a copy of the database that was put back."""
    start = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(max(0, min(last[0], now) - HOUR)))
    entries = [(when(e.get("date")), e["id"], fact(e)) for e in _entries(get(env, name, f"history/since?date={start}"), name)]
    if any(at > last[0] and number <= last[1] for at, number, _ in entries):
        return None
    return sorted((e for e in entries if e[1] > last[1]), key=lambda e: e[1])


def there(library, server):
    """The numbers of the files that the library has, or None when it was read by a version that did not keep them."""
    if server == "radarr":
        return {f["file"]["id"] for f in library.get("films", ()) if "file" in f}
    series = library.get("series", ())
    return {number for s in series for number in s["ids"]} if all("ids" in s for s in series) else None


def read_on(env, folder, server, torrents=None, say=print, now=None, veiled=()):
    """Reads what is new in the history of one server, and all of it the first time. `torrents` and `veiled` are for `learn`
    and `settle`."""
    env, name, now = settled(env), server.upper(), now or time.time()
    url, library = env[f"{name}_URL"], store.read_json(os.path.join(folder, "library.json"), {})
    have, path = there(library, server), os.path.join(folder, "origins.json")
    if have is None or not library.get("taken"):
        raise SystemExit("the library has to be read before its history")
    try:
        book = store.read_json(path, {})
        mine = book["servers"].get(server) if book["format"] == FORMAT else {}
        book["servers"] = book["servers"] if book["format"] == FORMAT else {}
        memory = Memory(mine) if mine and mine["url"] == url else None
    except (store.Damaged, LookupError, TypeError, ValueError, AttributeError):   # the first time, and when somebody edited it badly
        book, memory = {"servers": {}}, None
    new = _new(env, name, memory.last, now) if memory else None
    if new is None:
        memory = _first(env, name, folder, server, url, say)
        new = _new(env, name, memory.last, now) or []
    for at, number, f in new:
        memory.last = max(memory.last[0], at), number
        if f:
            memory.take(f)
    memory.learn(torrents or {})
    memory.settle(have, library["taken"], now, frozenset(veiled))
    book = {"format": FORMAT, "servers": {**book["servers"], server: {**memory.table(), "url": url, "library": library["taken"], "at": now, "there": len(have)}}}
    store.write(path, json.dumps(book, ensure_ascii=False, separators=(",", ":")))
    _tidy(folder, server)
    say(f"{server}: {len(memory.files)} of {len(have)} files, {len(memory.loads)} downloads")


def main(argv) -> int:
    try:
        given = json.loads(sys.stdin.buffer.read()) if "-" in argv[2:] else {}
        read_on(os.environ, argv[0], argv[1], given.get("torrents"), lambda line: print(line, flush=True), veiled=given.get("veiled") or ())
    except Exception as error:   # what it says itself can be a piece of an answer
        print(store.fault(error, False))
        return 1
    return 0


# ---- what the desk knows of it

class Sources:
    """What was kept, for the desk to answer from. It stays as short as it lies on the disk, and one row at a time is looked
    at by its names. `rules` are the sites that somebody guards besides the private ones, and those that are not guarded."""

    def __init__(self, table=None, urls=None):
        table, same, pieces = table or {}, {}, FILE.index("pieces")
        if table and table["format"] != FORMAT:
            raise ValueError("another format")
        self.rules, self.names, self.private = (frozenset(), frozenset()), {}, set()
        self.servers, self.loads, self.files, self.counts = {}, {}, {}, {}

        def row(columns, values):   # a word that comes again and again is there once
            if len(values) != len(columns):
                raise ValueError("another shape")
            return tuple(same.setdefault(v, v) if isinstance(v, str) else tuple(v) if isinstance(v, list) else v for v in values)
        for server, one in table.get("servers", {}).items():
            if server not in SERVERS or urls is not None and one["url"] != urls.get(server):   # what one at another address said is not known of this one
                continue
            _sound(one)
            self.servers[server] = {k: one[k] for k in ("at", "first", "there", "library")}
            self.loads[server] = {same.setdefault(number, number): row(LOAD, x) for number, x in one["loads"].items()}
            self.files[server] = {int(number): row(FILE, [*x[:pieces], None, *x[pieces + 1:]]) for number, x in one["files"].items()}   # which episodes are in it only the next reading has to know
            self.counts[server] = {site: {**COUNT, **count} for site, count in one["counts"].items()}
            self.names[server] = {by: alias(one["indexers"], by) for by in one["indexers"]}
        marked, many = Counter(), Counter()
        for server, loads in self.loads.items():
            for load in (dict(zip(LOAD, x)) for x in loads.values()):
                if load["private"] is not None and (site := self.site(load, server=server)):
                    marked[site] += load["private"]
                    many[site] += 1
            for site, count in self.counts[server].items():
                marked[site] += count["private"]
                many[site] += count["private"] + count["open"]
        self.private = {site for site, n in many.items() if site and mostly(marked[site], n)}

    def site(self, load, torrent=None, server="") -> str:
        """See `_site`. What an indexer leads to is what the history of its own server says: another server can have another
        one by the same name, and may be one that is not shown. For a download of nobody knows which, all have to agree."""
        found = {names[load["by"]] for s, names in self.names.items() if server in ("", s) and load["by"] in names}
        sites = {site for site, _ in found}
        return _site(load, *((sites.pop(), all(sure for _, sure in found)) if len(sites) == 1 else ("", False)), (torrent or {}).get("site", ""))

    def load(self, server, number) -> dict | None:
        """What is known of a download by its number, whichever server asked for it when `server` is ""."""
        found = next((x for s in ((server,) if server else SERVERS) if (x := self.loads.get(s, {}).get((number or "").upper()))), None)
        return dict(zip(LOAD, found)) if found else None

    def asked_by(self, number) -> str:
        """The server that a download was for, or ""."""
        return next((s for s in SERVERS if (number or "").upper() in self.loads.get(s, {})), "")

    def line(self, server="", number="", torrent=None, indexer="", kind="", release="") -> dict:
        """Where something came from, as every page tells it: a download, what was found in one, and a file of the library.
        `torrent` is its row when it is there, and `indexer` what its server calls the site. `known` says that nobody has to
        guess whether it is guarded: its torrent is there or was seen, or it is none. `why` says why the site is not known."""
        server = server or self.asked_by(number)
        load, kind = self.load(server, number) or BLANK, "torrent" if torrent else kind
        load = {**load, "by": load["by"] or named(indexer)}
        site, kind, own = self.site(load, torrent, server), kind or load["kind"], load["private"]
        private = bool(torrent["private"]) if torrent else kind != "usenet" and bool(site in self.private if own is None else own)
        guarded = bool(torrent["guarded"]) if torrent else kind != "usenet" and bool(site) and is_guarded(private, [load["tracker"] or site], self.rules)
        return {"site": site, "private": private, "guarded": guarded, "kind": kind, "known": bool(torrent) or kind == "usenet" or own is not None, "group": group_of(release) or load["group"], "when": load["first"] or (torrent or {}).get("added") or 0, "page": load["page"], "why": "" if site else "no_site"}

    def of_file(self, server, number, of=None, torrents=None, size=0) -> dict:
        """The same for a file of the library, with the release it was, the program that loaded it, the number of its download,
        and what was there `before`. `why` is "unread" while nobody has read the history, "before" when there is nothing in it
        about this file, "by_hand" when somebody brought it in without a download, and "no_site" when nobody wrote down where
        the download was from. `of` is the film or the series it has to be of, and `size` what it has now: when that is another
        one than it came with, somebody put another file in its place, and nobody knows from where ("other_file")."""
        nothing = {**self.line(), "release": "", "client": "", "download": "", "before": None}
        if server not in self.servers:
            return {**nothing, "why": "unread"}
        found = self.files[server].get(number)
        file = dict(zip(FILE, found)) if found else None
        if not file or of is not None and file["of"] != of:
            return {**nothing, "why": "before"}
        if size and file["size"] and size != file["size"]:
            return {**nothing, "why": "other_file"}
        known, old = {"when": file["at"], "release": file["release"], "before": dict(zip(OLD, file["old"])) if file["old"] else None}, file["load"]
        if not old:
            return {**nothing, **known, "group": file["group"] or group_of(file["release"]), "why": "by_hand"}
        line = self.line(server, old, (torrents or {}).get(old), release=file["release"])
        return {**line, **known, "group": file["group"] or line["group"], "client": (self.load(server, old) or BLANK)["client"], "download": old}

    def tally(self, servers, veiled=frozenset()) -> tuple:
        """({site: what came from it}, {why the site of a file is not known: how many}). What came without a site stands under
        "", and downloads in `veiled` are left out. Of a site `all` are its downloads, and `came` those that were taken in;
        `files` are those it brought, of which the library `has` some still and others were `replaced` or `removed`."""
        rows, lacks = {}, Counter()

        def add(site, x, many, tracker=""):
            row = self.row(rows, site)
            for name in ("came", "failed", "files", "replaced", "removed"):
                row[name] += x[name]
            row.update(all=row["all"] + many, last=max(row["last"], x["last"]), kind=x["kind"] or row["kind"], private=site in self.private)
            if site and x["kind"] != "usenet" and is_guarded(site in self.private, [tracker or site], self.rules):
                row["guarded"] = True
        for server in servers:
            sites = {}
            for site, count in self.counts.get(server, {}).items():
                add(site, count, count["loads"])
            for number, x in self.loads.get(server, {}).items():
                if number not in veiled:
                    load = dict(zip(LOAD, x))
                    sites[number] = self.site(load, server=server)
                    add(sites[number], load, 1, load["tracker"])
            for x in self.files.get(server, {}).values():
                load, gone = x[FILE.index("load")], x[FILE.index("gone")]
                if gone or load in veiled:
                    continue
                if not sites.get(load):
                    lacks["by_hand" if not load else "no_site"] += 1
                if load:
                    self.row(rows, sites.get(load, ""))["has"] += 1
        return rows, lacks

    @staticmethod
    def row(rows, site) -> dict:
        """What is told of one site. What `hangs` and what is a `danger` or `suspect` is put in by those who know it."""
        return rows.setdefault(site, {"site": site, "kind": "", "private": False, "guarded": False, **dict.fromkeys(("all", "came", "has", "files", "replaced", "removed", "failed", "danger", "suspect", "danger_open", "suspect_open", "last"), 0), "hangs": Counter()})

    def holds(self, server) -> int:
        """Of how many files that are in the library there is something in the history."""
        return sum(not x[FILE.index("gone")] for x in self.files.get(server, {}).values())


class Origins:
    """Has the histories read after the library was, one server after the other, and answers from what is known. Nothing waits
    for it: what was not read yet is said to be so."""

    def __init__(self, desk, refused):
        self.desk, self.refused = desk, refused
        self.lock = threading.RLock()
        self.known, self.stamp = Sources(), None
        self.process, self.server, self.ended, self.closed, self.began = None, "", False, False, None
        self.far, self.said, self.rest = {}, {}, {}   # how far the reading is; {server: why the last one failed}; {server: when the next one may be}
        self.rows, self.left = {}, {}   # the torrents as they were told last, and those that left since: {hash: (what was told of it, when it left)}
        self.pages, self.told, self.mute = {}, set(), Counter()   # {torrent: the page its comment names}, those whose comment was asked for, and how often no answer came for one
        self.trouble = lambda words: None   # the log of the package, once the pages are served

    @property
    def path(self):
        return self.desk._path("origins.json")

    def book(self) -> Sources:
        """What was read last. A program of its own writes the file, so it is looked at each time. One that is missing, damaged
        or from another version is nothing to worry about: it is made again."""
        urls, about = {s: (self.desk.settings["servers"].get(s) or {}).get("url") for s in SERVERS}, None
        with contextlib.suppress(OSError):
            about = os.stat(self.path)
        stamp = about and (about.st_mtime_ns, about.st_size), tuple(urls.values())
        with self.lock:
            if stamp != self.stamp:
                try:
                    self.known, self.stamp = Sources(store.read_json(self.path, {}) if about else {}, urls), stamp
                except OSError:   # it cannot be opened just now, and what it said before is still true
                    pass
                except (store.Damaged, LookupError, TypeError, ValueError, AttributeError):
                    self.known = Sources()
                    with contextlib.suppress(OSError):
                        os.remove(self.path)
            self.known.rules = self.desk.torrents._rules()
            return self.known

    def version(self) -> tuple:
        """Another one whenever `line` can have another answer."""
        known = self.book()
        return self.stamp, known.rules

    def of_file(self, server, number, of=None, size=0) -> dict:
        """Where a file of the library came from: see `Sources.of_file`. Of a torrent that somebody chose to leave out nothing
        is told, and nothing of a file that it brought and that was there before this one."""
        keeper = self.desk.torrents
        found = self.book().of_file(server, number, of, keeper.rows if keeper.ready() else None, size)
        before = found["before"]
        veiled = self.veiled(server, [found["download"], *([before["load"]] if before else [])])
        if found["download"] in veiled:
            return {**self.known.of_file("", 0), "why": "veiled"}
        secret = before and (before["load"] in veiled or not before["load"] and bool(self.desk.settings["veil"]))   # of one that nobody knows the download of it is not known either whether it was left out
        return {**found, "before": {k: v for k, v in before.items() if k != "load"} if before and not secret else None}

    def veiled(self, server, numbers=None) -> set:
        """Which of these downloads, or of all that are known, somebody chose to leave out of the pages. While its torrent is
        there that one says it, and later what was kept of it. Until Transmission has told which there are, nobody knows it of
        one that was not seen yet, so that is not told of either."""
        keeper, loads, spots, out, labels, spot = self.desk.torrents, self.book().loads.get(server, {}), [], set(), LOAD.index("labels"), LOAD.index("spot")
        if not self.desk.settings["veil"]:
            return out
        rows = self._seen() if keeper.ready() else {}
        for number in filter(None, loads if numbers is None else numbers):
            row, x = rows.get(number), loads.get(number)
            if row or x and x[labels] is not None:
                spots.append((number, row or {"labels": x[labels], "folder": x[spot], "name": ""}))
            elif keeper.ready() and not keeper.taken and re.fullmatch("[0-9A-F]{40}", number):   # what came by Usenet has another kind of number
                out.add(number)
        bare = {id(row) for row in keeper._bare([row for _, row in spots])}
        return out | {number for number, row in spots if id(row) not in bare}

    def state(self, servers) -> list:
        """What is known of each history, from when it is and how far back it goes, and what is being read."""
        known, out = self.book().servers, []
        for server in servers:
            one, now = known.get(server), bool(self.process) and self.server == server
            out.append({"server": server, "read": bool(one), "at": one["at"] if one else None, "since": one["first"] or None if one else None, "reading": now, **({k: self.far.get(k) for k in ("done", "all")} if now else {"done": None, "all": None}), "said": self.said.get(server, "")})
        return out

    def _seen(self) -> dict:
        """The torrents that are there, and those that left since yesterday: how they were labelled gets into the book only with
        the next reading."""
        rows, now = self.desk.torrents.rows, self.desk.clock()
        with self.lock:
            if rows is not self.rows:
                self.left = {h: x for h, x in {**self.left, **{h: (r, now) for h, r in self.rows.items() if h not in rows}}.items() if h not in rows and 0 <= now - x[1] < DAY}
                self.rows = rows
            return {**{h: r for h, (r, _) in self.left.items()}, **rows}

    # ---- the reading

    def round(self):
        """Every few seconds, and nearly always there is nothing to do. An act that waits for a server comes first: a reading
        of it is ended, and goes on where it was."""
        now, shelf = self.desk.clock(), self.desk.shelf
        self.began = now if self.began is None or self.began > now else self.began   # the clock can be set back
        if self.desk.torrents.ready():
            self._seen()
        with self.lock:
            if self.process:
                if self._awaited(self.server):
                    self._end()
                return
        if self.closed or now - self.began < CALM or shelf.process:
            return
        library = shelf.books()
        for server in SERVERS:
            if library.taken and self.desk.has(server) and not 0 < self.rest.get(server, 0) - now <= LATER and not self._awaited(server) and self._due(server, library):
                return self._start(server, now)

    def yields(self, server):
        """An act with this server begins: the reading of its history ends at that moment, not with the next round, which comes
        only after Transmission has answered whatever it is asked there."""
        with self.lock:
            if self.process and self.server == server:
                self._end()

    def _awaited(self, server) -> bool:
        return any(job["server"] == server and job["state"] == "runs" for job in list(self.desk.shelf.work.values()))

    def _due(self, server, library) -> bool:
        """Once for each reading of the library, and not with one that does not tell which files there are."""
        one = self.book().servers.get(server)
        return (not one or one["library"] != library.taken) and (server != "sonarr" or all("ids" in s for s in library.series.values()))

    def _start(self, server, now):
        env = self.desk.surroundings((server,))
        with self.lock:
            if self.process or self.closed or self._awaited(server):   # an act can have begun since it was looked
                return
            self.server, self.ended, self.far, self.rest[server] = server, False, {}, now + LATER
            self.process = subprocess.Popen([sys.executable, "-m", "mediacontrol.origins", self.desk.data, server, "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=env["PYTHONPATH"], env=env)
        threading.Thread(target=self._wait, args=(self.process, server), daemon=True).start()

    def _wait(self, process, server):
        said, late = "", threading.Timer(TOO_LONG, process.kill)
        late.daemon = True
        late.start()
        try:
            given = {"torrents": self._torrents(server), "veiled": sorted(self.veiled(server))}
        except Exception as error:   # the history is there without them
            given = {}
            self.trouble(f"origins: {store.fault(error, False)}")
        with contextlib.suppress(OSError):   # it has ended already, and says why
            with process.stdin:
                process.stdin.write(json.dumps(given).encode())
        for line in process.stdout:
            line = line.decode("utf-8", "replace").strip()
            if found := re.fullmatch(r"at [a-z]+ (\d+) (\d+)", line):
                self.far = {"done": int(found[1]), "all": int(found[2])}
            elif line:
                said = clean(line)
        process.stdout.close()
        process.wait()
        late.cancel()
        with self.lock:
            failed, known = bool(process.returncode) and not self.ended and not self.closed, self.said.get(server)
            self.process, self.rest[server] = None, self.desk.clock() + (LATER if failed else AGAIN)
            if failed:
                self.said[server] = said
            elif not self.ended:
                self.said.pop(server, None)
        if failed and said != known:   # one that lasts is one line, and the page says that it does
            self.desk.records.fault("origins", said, server=server, place=str(process.returncode))

    def _torrents(self, server) -> dict:
        """{hash: [site, private, page, labels, where it lies]} of the torrents that are there. Nothing else says where a download came from that was
        handed over by another program. The page stands in the comment of a torrent, which is asked for once, and only of those
        that have none yet."""
        keeper = self.desk.torrents
        if not keeper.ready():
            return {}
        keeper.all(self.desk.clock(), HOUR)
        rows, known = keeper.rows, self.book().loads.get(server, {})
        lacks = sorted((h for h, x in known.items() if h in rows and h not in self.told and not x[LOAD.index("page")]), key=lambda h: self.mute[h])
        took = 0
        for turn in range(TURNS):
            some = [h for h in lacks[:max(1, ASKED >> self.mute[lacks[0]])] if self.mute[h] == self.mute[lacks[0]]] if lacks else []
            if turn and some:   # it answers one after the other, and others shall have their turn
                time.sleep(min(SHARE * took, PATIENCE))
            if not some or self.ended or self.closed:
                break
            began = time.monotonic()
            try:
                self.pages.update({h: page_of(page) for h, page in keeper.pages_of(some).items()})
            except Silent:   # it may be one of these that it cannot answer for: the next time others come first, and these in smaller parts
                self.mute.update(some)
                break
            self.told.update(some)
            lacks, took = lacks[len(some):], time.monotonic() - began
        return {h: [r["site"], bool(r["private"]), self.pages.get(h, ""), list(r["labels"]), f"{r['folder']}/{r['name']}"] for h, r in self._seen().items()}

    def _end(self):
        """With the lock held. Whatever it is at is done again, or was written down already."""
        self.ended = True
        self.process.terminate()

    def anew(self):
        """A server has another address or key."""
        with self.lock:
            self.rest, self.said = {}, {}
            if self.process:
                self._end()

    def close(self):
        with self.lock:
            self.closed = True
            if self.process:
                self._end()


__all__ = ["Memory", "Origins", "Sources", "fact", "page_of", "read_on"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
