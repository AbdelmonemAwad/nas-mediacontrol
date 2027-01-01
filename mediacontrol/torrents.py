# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Transmission as the desk speaks to it, and what the desk knows of its torrents. A private tracker counts what is shared
and shuts out whoever ends that too early, so its torrents are guarded: nothing here stops, removes, moves, verifies or
slows one of them or takes files from it, whatever is asked and however. `kept` decides that for an act and `chokes` for a
setting, from what Transmission says at that moment and not from what a page was shown. Of a tracker only its site goes out."""
from __future__ import annotations

import base64
import functools
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
from collections import Counter, defaultdict, deque

from . import judge, sections, store
from .records import AWAY
from .rhythm import REFUSED
from .wire import TRIAL, Silent, Wire, clean

SESSION = "X-Transmission-Session-Id"
OLD = 60             # a full reading is large, so it is made once in so many seconds at most, and only while somebody looks
MOMENT = 4           # a page waits so long for it; what takes longer is there at its next look
QUIET = 60           # a server that did not answer is left alone for so long
SHARE = 12           # a reading that took long is made again after so many times its length at the earliest: Transmission does nothing else meanwhile
REST = 600           # and after so many seconds at the latest
LONG = 150           # so long the list of a few thousand torrents may take when it is busy
SHORT = 25           # and a small question
MOST = 500           # torrents that are changed at once
LIVELY = 100         # and those whose moving parts are asked for at once
FILLED = 40          # and those whose files are: one can have thousands of them
LINE, APART = 600, 8  # so far back the speeds are kept, one for every so many seconds
BLINK, LEARNS = 1, 7200   # a link is looked at so often, and for so long, until Transmission knows the files it brings
FAST = 4_000_000     # KB/s; Transmission counts bytes in 32 bits
SLOWEST = 50         # KB/s; less than this for everything together is as good as no sharing. Transmission's own slow speed is the same
STATES = dict(enumerate(("stopped", "checking", "checking", "waits", "loading", "waits", "sharing")))
SORTS = ("added", "name", "size", "part", "down", "up", "ratio", "active", "queue", "site")
METHODS = {"start": "torrent-start", "start_now": "torrent-start-now", "stop": "torrent-stop", "verify": "torrent-verify", "announce": "torrent-reannounce", "top": "queue-move-top", "up": "queue-move-up", "down": "queue-move-down",
           "bottom": "queue-move-bottom", "move": "torrent-set-location", "remove": "torrent-remove", "priority": "torrent-set", "labels": "torrent-set", "limits": "torrent-set", "files": "torrent-set", "in_order": "torrent-set"}

# What is asked of each torrent: to know whose it is and where its data lies, what moves, a whole row, its limits, and everything.
GROUND = ["id", "hashString", "status", "name", "downloadDir", "leftUntilDone", "metadataPercentComplete", "isPrivate", "trackers"]
LIVE = ["id", "hashString", "status", "percentDone", "leftUntilDone", "rateDownload", "rateUpload", "eta", "uploadRatio", "uploadedEver", "activityDate", "error", "errorString", "peersConnected", "peersSendingToUs", "peersGettingFromUs",
        "isStalled", "queuePosition", "recheckProgress"]
ROW = [*LIVE, "name", "totalSize", "addedDate", "doneDate", "trackers", "isPrivate", "labels", "downloadDir", "bandwidthPriority", "secondsSeeding"]
LIMITS = ["downloadLimit", "downloadLimited", "uploadLimit", "uploadLimited", "seedRatioLimit", "seedRatioMode", "seedIdleLimit", "seedIdleMode", "peer-limit"]
ONE = [*ROW, *LIMITS, "comment", "dateCreated", "pieceCount", "pieceSize", "corruptEver", "secondsDownloading", "sequential_download", "haveValid", "haveUnchecked", "files", "fileStats", "trackerStats", "peers"]

# The settings of Transmission that are shown and may be changed: group, name, kind, unit, least, most, the switch that turns it on.
# Scripts, logins and the addresses of lists are not among them, and are not even asked for.
SETTINGS = [
    ("speed", "speed-limit-down-enabled", "switch"), ("speed", "speed-limit-down", "number", "speed", 1, FAST, "speed-limit-down-enabled"), ("speed", "speed-limit-up-enabled", "switch"), ("speed", "speed-limit-up", "number", "speed", 1, FAST, "speed-limit-up-enabled"),
    ("speed", "alt-speed-enabled", "switch"), ("speed", "alt-speed-down", "number", "speed", 1, FAST), ("speed", "alt-speed-up", "number", "speed", 1, FAST), ("speed", "alt-speed-time-enabled", "switch"),
    ("speed", "alt-speed-time-begin", "time", "", 0, 1439, "alt-speed-time-enabled"), ("speed", "alt-speed-time-end", "time", "", 0, 1439, "alt-speed-time-enabled"), ("speed", "alt-speed-time-day", "days", "", 1, 127, "alt-speed-time-enabled"),
    ("queue", "download-queue-enabled", "switch"), ("queue", "download-queue-size", "number", "count", 1, 1000, "download-queue-enabled"), ("queue", "seed-queue-enabled", "switch"), ("queue", "seed-queue-size", "number", "count", 1, 10_000, "seed-queue-enabled"),
    ("queue", "queue-stalled-enabled", "switch"), ("queue", "queue-stalled-minutes", "number", "minutes", 1, 65535, "queue-stalled-enabled"),
    ("sharing", "seedRatioLimited", "switch"), ("sharing", "seedRatioLimit", "number", "ratio", 0, 1000, "seedRatioLimited"), ("sharing", "idle-seeding-limit-enabled", "switch"), ("sharing", "idle-seeding-limit", "number", "minutes", 1, 65535, "idle-seeding-limit-enabled"),
    ("network", "peer-limit-global", "number", "count", 1, 65535), ("network", "peer-limit-per-torrent", "number", "count", 1, 65535), ("network", "peer-port", "number", "", 1, 65535), ("network", "peer-port-random-on-start", "switch"),
    ("network", "port-forwarding-enabled", "switch"), ("network", "encryption", "choice"), ("network", "dht-enabled", "switch"), ("network", "pex-enabled", "switch"), ("network", "lpd-enabled", "switch"), ("network", "utp-enabled", "switch"), ("network", "tcp-enabled", "switch"),
    ("folders", "download-dir", "text"), ("folders", "incomplete-dir-enabled", "switch"), ("folders", "incomplete-dir", "text", "", None, None, "incomplete-dir-enabled"), ("folders", "start-added-torrents", "switch"), ("folders", "rename-partial-files", "switch"),
    ("folders", "trash-original-torrent-files", "switch"), ("blocklist", "blocklist-enabled", "switch")]
ENCRYPTION = ["required", "preferred", "tolerated"]
# A setting for all torrents is one for the guarded ones too. These would end their sharing, or leave next to nothing of it, below the number at the end:
# the switches that make it count (none: it always does), the setting, and how much of it is enough.
CHOKES = [(("seedRatioLimited",), "seedRatioLimit", float("inf")), (("idle-seeding-limit-enabled",), "idle-seeding-limit", float("inf")), (("seed-queue-enabled",), "seed-queue-size", float("inf")),
          (("speed-limit-up-enabled",), "speed-limit-up", SLOWEST), (("alt-speed-enabled", "alt-speed-time-enabled"), "alt-speed-up", SLOWEST), ((), "peer-limit-global", 50), ((), "peer-limit-per-torrent", 10)]

# Below these a site has a name of three parts.
SECOND = {"ac", "co", "com", "edu", "go", "gob", "gov", "mil", "ne", "net", "or", "org"}
SHARED = {"eu.org", "duckdns.org", "ddns.net", "dyndns.org", "no-ip.org"}


# What only asks. Everything goes to one address in the same way, so nothing else tells an order from a question.
ASKS = {"torrent-get", "session-get", "session-stats", "free-space", "port-test"}


class Again(Silent):
    """The session has another word now. Nothing was done, so the same can be asked once more."""


class Transmission(Wire):
    def __init__(self, url, user="", password=""):
        parts = urllib.parse.urlsplit(url)
        path = re.sub(r"/web(/index\.html)?$", "/rpc", parts.path.rstrip("/")) or "/transmission/rpc"
        login = base64.b64encode(f"{user}:{password}".encode()).decode()
        # A busy one hands out its answer in small pieces, one for each of its rounds. Packed, the list of all is an eighth as long.
        super().__init__("Transmission", f"{parts.scheme}://{parts.netloc}{path + '/rpc' if path == '/transmission' else path}", {"Accept-Encoding": "gzip", **({"Authorization": f"Basic {login}"} if user or password else {})})
        self.status = 0   # of the last answer, or 0 when there was none
        self.at = []      # what it was asked for that takes long, and has not answered yet

    def open(self, *args, **more):
        self.status = 0
        answer = super().open(*args, **more)
        self.status = answer.status
        return answer

    def fault(self, error) -> Silent:
        self.status, word = error.code, error.headers.get(SESSION)
        with error:
            if error.code == 409 and word:
                self.headers = {**self.headers, SESSION: word}
                return Again("server_said", "409")
            return Silent("not_let_in", self.label) if error.code in (403, 421) else super().fault(error)   # its lists of addresses and of names; a wrong login is a 401

    def small(self, body) -> bool:
        return body["method"] == "session-stats"   # it may stand behind the whole list that Radarr or Sonarr asked for

    def call(self, method, arguments=None, timeout=60) -> dict:
        body, order = {"method": method, "arguments": arguments or {}}, method not in ASKS
        self.at += [body] if timeout >= LONG else []
        try:
            answer = self.ask("", body, timeout=timeout, order=order)
        except Again:
            answer = self.ask("", body, timeout=timeout, order=order)
        finally:
            self.at = [one for one in self.at if one is not body]
        if not isinstance(answer, dict) or answer.get("result") != "success":
            raise Silent("server_said", said(answer.get("result")) if isinstance(answer, dict) else "")
        return answer.get("arguments") or {}


def test(url, user, password) -> dict:
    """Whether a Transmission answers there and lets us in, by a question about nothing but its version."""
    try:
        server = Transmission(judge.web_address(url), user, password)
        return {"code": "ok", "detail": version(server.call("session-get", {"fields": ["version"]}, TRIAL)["version"])}
    except Silent as error:
        status = server.status
        return {"code": "slow" if error.code == "server_slow" else "no_answer" if not status else "key_refused" if status in (401, 403, 421) else "redirects" if 300 <= status < 400 else "not_this_server", "detail": str(status) if status > 200 else ""}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"code": "not_this_server", "detail": ""}


def version(text) -> str:
    return str(text or "").split(" ")[0][:40]


def said(text) -> str:
    """What a tracker or Transmission says, without addresses and without a word that is long enough to be somebody's key."""
    return clean(re.sub(r"(?=[A-Za-z_%=-]*[0-9])[A-Za-z0-9_%=-]{16,}|[A-Za-z0-9_%=-]{24,}", "…", str(text or "")[:2000]))


@functools.lru_cache(4096)
def site_of(host) -> str:
    """The site a tracker belongs to: "tracker.example.org" is example.org. The whole address of one will do as well."""
    host = re.split(r"[/\\?#]", re.sub(r"^[a-z][a-z0-9+.-]*://", "", str(host).strip().lower()))[0].rpartition("@")[2]
    if found := re.match(r"\[([^\]]+)\]", host):
        return found[1]
    host = (host.split(":")[0] if host.count(":") == 1 else host).strip(".")
    if not host.isascii():   # somebody types the name as it is read, and a torrent has it as it is sent
        try:
            host = host.encode("idna").decode()
        except UnicodeError:
            pass
    if ":" in host or re.fullmatch(r"[0-9.]+", host):
        return host
    parts = host.split(".")
    return ".".join(parts[-3 if len(parts) > 2 and (len(parts[-1]) == 2 and parts[-2] in SECOND or ".".join(parts[-2:]) in SHARED) else -2:])


# ---- whose a torrent is, and where its data lies

def is_guarded(private, sites, rules) -> bool:
    """`rules`: the sites that are guarded besides the private ones, and those that are not. A torrent that has another
    tracker beside a free one is free only when that is free too."""
    more, free = rules
    return not (sites and free.issuperset(sites)) and (private or not more.isdisjoint(sites))


def mostly(marked, many) -> bool:
    """Whether a whole site is called private or guarded, by how many of its torrents are. One that comes from a private
    tracker and was put up again at a free one can still have the mark, and that says nothing of the others there."""
    return bool(marked) and 2 * marked >= many


def owner(t, rules) -> dict:
    """What decides about a torrent. When Transmission does not say whether it is private, it may well be."""
    sites = list(dict.fromkeys(filter(None, (site_of(x.get("announce") or "") for x in t.get("trackers") or ()))))
    private = bool(t.get("isPrivate", True))
    return {"site": sites[0] if sites else "", "sites": sites, "private": private, "guarded": is_guarded(private, sites, rules)}


def place(*parts) -> tuple:
    """A path in the one form in which two can be compared. Two that differ only in how they are written are the same, and
    so are two that some disks take for the same: rather a torrent too many is left alone than one too few."""
    out = []
    for word in unicodedata.normalize("NFC", "/".join(parts).casefold()).split("/"):
        if word == "..":
            del out[-1:]
        elif word not in ("", "."):
            out.append(word)
    return tuple(piece for word in out for piece in word.split("\\") if piece)


def _path(t) -> str:
    return f"{(t.get('downloadDir') or '').rstrip('/')}/{t['name']}"


class Ground:
    """Which torrents have their data at a place, inside of it, or around it."""

    def __init__(self, torrents):
        self.at, self.below = defaultdict(list), defaultdict(list)
        for t in torrents:
            for spot in t["places"]:
                self.at[spot].append(t)
                for n in range(len(spot)):
                    self.below[spot[:n]].append(t)

    def beside(self, places, but) -> list:
        """Those that share something of these places, without the torrent `but`."""
        found = [t for spot in places for part in (self.below.get(spot, ()), *(self.at.get(spot[:n], ()) for n in range(len(spot) + 1))) for t in part]
        return list({t["id"]: t for t in found if t is not but}.values())


def risky(what, value) -> bool:
    """Whether an act can take something from what a torrent shares. One that is started writes what it still lacks."""
    return what in ("start", "start_now", "stop", "verify", "move", "remove") or what == "priority" and value < 0 or what == "files" and bool(value["unwanted"] or value["wanted"]) or what == "limits" and bool(value.keys() - {"down"})


def tighter(new, now) -> bool:
    """Whether new limits would slow the sharing or end it sooner than those a torrent has. To follow the limit for all
    is tighter than one of its own, since that one can change."""
    slower = new.get("up") is not None and (now["up"] is None or new["up"] < now["up"]) or "peers" in new and (now["peers"] is None or new["peers"] < now["peers"])
    ratio, idle = new.get("ratio", now["ratio"]), new.get("idle")
    sooner = ratio not in ("none", now["ratio"]) and (ratio is None or now["ratio"] in (None, "none") or ratio < now["ratio"])
    return slower or sooner or idle is not None and (now["idle"] is None or idle < now["idle"])


def able(what, value, t) -> bool:
    """Whether this act could take something from what this torrent or another one with the same files shares. One that is
    whole writes nothing when it starts, and a guarded one writes its own. One that is not may always be stopped, and
    what is stopped already only reads when it is looked through."""
    if what in ("start", "start_now"):
        return bool(t.get("leftUntilDone")) and not t["guarded"]
    if what in ("stop", "verify") and not t["guarded"]:
        return not (t.get("leftUntilDone") or t.get("metadataPercentComplete", 1) < 1 if what == "stop" else t.get("status") == 0)
    if what == "files":   # what one that runs wants from now on it writes as well
        return bool(value["unwanted"]) or not t["guarded"] and t.get("status") != 0
    return risky(what, value) and (what != "limits" or tighter(value, limits(t)))


def kept(what, value, ids, torrents, lies=lambda path: False, living=lambda places: {}, sole=lambda going, near: {}) -> dict:
    """{id: why} for those of `ids` that an act has to leave alone. `torrents` is {id: torrent} of every one there is, as
    `Keeper._torrents` reads them; `lies` tells whether there is something at a path already, `living` which of these
    {id: path} the library lives from, and `sole` which of those that could go have the only copy of something. That one
    comes last: it is the only reason that somebody can overrule, and no yes to it may hide another one."""
    hurt = [torrents[i] for i in ids if able(what, value, torrents[i])]
    if not hurt:
        return {}
    ground, why = Ground(torrents.values()), {}
    near = {t["id"]: ground.beside(t["places"], t) for t in hurt}
    for t in hurt:
        if t["guarded"]:
            why[t["id"]] = "guarded"
        elif any(o["guarded"] for o in near[t["id"]]):
            why[t["id"]] = "shared_guarded"
    if what == "move":   # nor does it come to lie on the data of another one
        landed = {}
        for t in (t for t in hurt if t["id"] not in why):
            spot = place(value["folder"], t["name"])
            others = ground.beside([spot], t)
            if any(o["guarded"] for o in others + ground.beside([("\0", *place(t["name"]))], t)):   # the folder may be the one for what is not complete
                why[t["id"]] = "shared_guarded"
            elif value["data"] and (any(o not in near[t["id"]] for o in others) or landed.setdefault(spot, t["places"][0]) != t["places"][0]):
                why[t["id"]] = "shared"
            elif value["data"] and spot != t["places"][0] and lies(f"{value['folder'].rstrip('/')}/{t['name']}"):
                why[t["id"]] = "name_taken"   # by a file of the library perhaps, and Transmission would write over it
    if what == "remove" and value["files"] or what == "move" and value["data"]:
        why.update(living({t["id"]: _path(t) for t in hurt if t["id"] not in why}))
        going = {t["id"] for t in hurt} - why.keys()

        def untie():
            while tied := [i for i in going if any(o["id"] not in going for o in near[i])]:   # one that stays may keep the next one
                why.update(dict.fromkeys(tied, "shared"))
                going.difference_update(tied)
        untie()
        if what == "remove" and going:
            why.update(sole([t for t in hurt if t["id"] in going], near))
            going.difference_update(why)
            untie()   # what has its files in common with an only copy would take them along
    return why


# ---- what Transmission says, in the words of the desk

def lively(t) -> dict:
    """The part of a row that changes while one looks at it."""
    left, part = t.get("leftUntilDone") or 0, round((t.get("percentDone") or 0) * 100, 1)
    return {"id": t["id"], "hash": t["hashString"].upper(), "state": STATES.get(t.get("status"), "waits"), "part": min(part, 99.9) if left else part, "left": left, "down": t.get("rateDownload") or 0, "up": t.get("rateUpload") or 0,
            "eta": t["eta"] if (t.get("eta") or -1) >= 0 else None, "ratio": max(0, round(t.get("uploadRatio") or 0, 3)), "uploaded": t.get("uploadedEver") or 0, "active": t.get("activityDate") or 0, "error": (said(t.get("errorString")) or "…") if t.get("error") else "",
            "peers": t.get("peersConnected") or 0, "from": t.get("peersSendingToUs") or 0, "to": t.get("peersGettingFromUs") or 0, "stalled": bool(t.get("isStalled")), "queue": t.get("queuePosition") or 0,
            "checked": round((t.get("recheckProgress") or 0) * 100, 1) if t.get("status") == 2 else None}


def full(t, rules) -> dict:
    return {**lively(t), **owner(t, rules), "name": t.get("name") or "", "size": t.get("totalSize") or 0, "added": t.get("addedDate") or 0, "done": t.get("doneDate") or 0, "labels": [str(x) for x in t.get("labels") or ()], "folder": t.get("downloadDir") or "",
            "priority": t.get("bandwidthPriority") or 0, "shared": t.get("secondsSeeding") or 0}


def limits(t) -> dict:
    """None is a torrent without a limit of its own, which follows the one for all; a ratio of "none" is one that is shared without end."""
    return {"down": t.get("downloadLimit") if t.get("downloadLimited") else None, "up": t.get("uploadLimit") if t.get("uploadLimited") else None, "ratio": {1: t.get("seedRatioLimit"), 2: "none"}.get(t.get("seedRatioMode")),
            "idle": t.get("seedIdleLimit") if t.get("seedIdleMode") == 1 else None, "peers": t.get("peer-limit")}


def limited(value, t) -> dict:
    """New limits as Transmission wants them. One that a guarded torrent loses does not put it under that for all."""
    out = {}
    for name, limit in (("down", "downloadLimit"), ("up", "uploadLimit")):
        if name in value:
            out.update({limit + "ed": value[name] is not None}, **({limit: value[name]} if value[name] is not None else {}))
    if "ratio" in value:
        out.update({"seedRatioMode": {None: 0, "none": 2}.get(value["ratio"], 1)}, **({"seedRatioLimit": value["ratio"]} if value["ratio"] not in (None, "none") else {}))
    if value.get("idle") is not None:
        out.update(seedIdleMode=1, seedIdleLimit=value["idle"])
    elif "idle" in value and t.get("seedIdleMode") == 1:
        out["seedIdleMode"] = 2 if t["guarded"] else 0
    return {**out, **({"peer-limit": value["peers"]} if "peers" in value else {})}


def page_in(comment) -> str:
    """The page of a torrent, when its comment has one that says nothing of whoever downloaded it: some sites put a key there."""
    from .origins import page_of   # it builds on this module
    for link in re.findall(r"https?://[^\s<>\"']+", str(comment or ""), re.I):
        link = link.rstrip(".,;:)]")
        if not re.search(r"[?#;@]|[A-Za-z0-9_]{25,}", link) and (page := page_of(link)):
            return page
    return ""


def by_clock(s) -> int:
    """The minutes of a week with the slow speed. A day whose end is not after its beginning goes on into the next."""
    return bin(s["alt-speed-time-day"]).count("1") * ((s["alt-speed-time-end"] - s["alt-speed-time-begin"]) % 1440 or 1440) if s.get("alt-speed-time-enabled") else 0


def chokes(before, after) -> str:
    """The setting that would end or choke the sharing of everything, if it is tighter than it was."""
    for switches, name, enough in CHOKES:
        on = [x for x in switches if after.get(x)]
        if (on or not switches) and after.get(name, enough) < enough and not (all(before.get(x) for x in on) and before.get(name, 0) <= after[name]):
            return name
    if after.get("alt-speed-up", SLOWEST) < SLOWEST and by_clock(after) > by_clock(before):
        return "alt-speed-time-enabled"
    passes = [s.get("queue-stalled-minutes", 0) if s.get("queue-stalled-enabled", True) else float("inf") for s in (before, after)]
    if after.get("seed-queue-enabled") and passes[1] > passes[0]:   # those that nobody asks anything of would keep the others from being shared after the next start
        return "queue-stalled-enabled"
    closed = [not (s.get("tcp-enabled", True) or s.get("utp-enabled", True)) for s in (before, after)]
    return "tcp-enabled" if closed == [False, True] else ""


def fields(now) -> list:
    """The settings with their values. One that this version of Transmission does not have is left out."""
    out = []
    for group, name, kind, *more in SETTINGS:
        if name in now:
            unit, least, most, switch = (*more, *("", None, None, "")[len(more):])
            value = bool(now[name]) if kind == "switch" else round(now[name], 3) if isinstance(now[name], float) else now[name]
            out.append({"group": group, "id": name, "kind": kind, "value": value, "unit": unit, "least": least, "most": most, "of": list(dict.fromkeys([*ENCRYPTION, value])) if kind == "choice" else [], "with": switch})
    return out


class Keeper:
    """What the desk knows of the torrents, and all it does with them. Each change is made because somebody asked for it."""

    def __init__(self, desk, refused):
        self.desk, self.refused = desk, refused
        self.lock, self.asking, self.began, self.era, self.turn = threading.RLock(), None, 0, 0, 0
        self.rows, self.rules, self.seen, self.silent = {}, None, 0, ""
        self.asked = self.taken = self.rest = self.took = 0
        self.server, self.room = None, (0, None)
        self.line, self.nap = deque(), 0   # (when, down, up) of the last minutes, and until when nobody asks for the next
        self.setting, self.unnamed, self.watching = threading.Lock(), {}, False   # links that do not know their files yet, each with the end of the watch
        self.trouble = lambda words: None   # the log of the package, once the pages are served

    def ready(self) -> bool:
        return self.desk.has("transmission")

    def anew(self):
        """Another address may be another Transmission: what was known is forgotten, and an answer that is still to come does not count."""
        with self.lock:
            self.rows, self.silent, self.server, self.asking, self.room, self.line, self.nap = {}, "", None, None, (0, None), deque(), 0
            self.asked = self.taken = self.rest = self.took = 0
            self.era, self.seen = self.era + 1, self.seen + 1

    def _server(self) -> Transmission:
        """The same one each time, since it keeps the word of its session."""
        if not self.ready():
            raise self.refused("setup")
        with self.desk.lock, self.lock:   # an address and its key are changed together, and are read together
            if not self.server:
                about = self.desk.settings["servers"]["transmission"]
                self.server = Transmission(about["url"], about.get("user", ""), self.desk.key("transmission"))
                self.server.heard = self.desk.records.heard
            return self.server

    def _rules(self) -> tuple:
        return tuple(frozenset(filter(None, map(site_of, self.desk.settings["guard"].get(part) or ()))) for part in ("more", "free"))

    # ---- reading

    def all(self, now, old=OLD) -> dict:
        """{hash: row} as Transmission told it last. It is asked beside the request, so that one that takes a call and
        then says nothing keeps a page waiting for a moment and not for minutes. It answers one question after the other, so
        the longer it needed for all of them, the less often it is asked."""
        if not self.ready():
            return {}
        with self.lock:
            if not self.asking and now - self.asked >= (max(old, min(REST, self.took * SHARE)) if self.asked else 0) and self.desk.clock() >= self.rest:
                asking = threading.Thread(target=self._read, args=(now, self.era, self.turn), daemon=True)
                asking.start()   # one that was not to be had is not waited for, and is tried again
                self.asking, self.asked, self.began = asking, now, time.monotonic()
            asking, left = self.asking, self.began + MOMENT - time.monotonic()
        if asking and left > 0:
            asking.join(left)
        return self._known()

    def _read(self, now, era, turn):
        """What was read before a change is older than the change, and is read again at the next look."""
        rows, error, began = {}, None, time.monotonic()
        try:
            rules = self._rules()
            rows = self._rows(self._server().call("torrent-get", {"fields": ROW}, LONG), rules)
        except Exception as fault:
            error = fault
            if not isinstance(error, (Silent, self.refused)):
                self.trouble(f"torrents: {store.fault(error)}")
        with self.lock:
            if era != self.era:
                return
            self.asking = None
            if error:   # how long a whole list takes says nothing about how soon this one is back, so only the short rest counts
                self._fell(error)
                self.asked = 0
                return
            self.took = time.monotonic() - began
            if turn != self.turn:
                self.asked = 0
            else:
                self._since(rows)
                self.seen += rows != self.rows
                self.rows, self.rules, self.taken, self.silent, self.rest, self.nap = rows, rules, now, "", 0, 0

    def _since(self, rows):
        """Since when nothing came. The time of activity moves with what is given to others as well: that something came is told by what is left."""
        for number, r in rows.items():
            was = self.rows.get(number) or {}
            r["came"] = was["came"] if was.get("came") and not r["down"] and r["left"] >= was["left"] else r["active"] or r["added"]

    def _fell(self, error):
        self.silent, self.rest = getattr(error, "code", "server_said"), self.desk.clock() + QUIET

    @staticmethod
    def _rows(answer, rules) -> dict:
        return {t["hashString"].upper(): full(t, rules) for t in answer.get("torrents") or () if t.get("id") and t.get("hashString")}

    def _known(self) -> dict:
        """The rows, guarded as it is chosen now: that may have changed since they were read."""
        rules = self._rules()
        with self.lock:
            if self.rows and rules != self.rules:
                self.rows, self.rules, self.seen = {h: {**r, "guarded": is_guarded(r["private"], r["sites"], rules)} for h, r in self.rows.items()}, rules, self.seen + 1
            return self.rows

    def of(self, number):
        """The row of one torrent by its hash, from what was read last."""
        return self._known().get(str(number).upper()) if self.ready() else None

    def _bare(self, rows) -> list:
        """Those that have neither a label nor a folder that somebody chose to leave out."""
        veil = [str(v) for v in self.desk.settings["veil"]]
        labels, folders = {v.casefold() for v in veil}, [place(v) for v in veil if re.match(r"/|[A-Za-z]:[\\/]", v)]

        def hidden(row):
            spot = place(row["folder"], row["name"]) if folders else ()
            return any(x.casefold() in labels for x in row["labels"]) or any(spot[:len(f)] == f for f in folders)
        return [r for r in rows if not hidden(r)] if veil else list(rows)

    def _shown(self, rows) -> list:
        """Those that the page may show: of these also none of a section that is switched off."""
        rows, off = self._bare(rows), sections.off(self.desk)
        if not off:
            return rows
        of = self.desk.shelf.sorter()
        return [r for r in rows if of(r) not in off]

    def shows(self, row) -> bool:
        """Whether the book may name it. An entry says of which section it is, and is left out with it."""
        return bool(self._bare([row]))

    def veiled(self, now) -> set:
        """The hashes of those that somebody chose to leave out."""
        rows = self.all(now)
        return set(rows) - {r["hash"] for r in self._bare(rows.values())} if self.desk.settings["veil"] else set()

    def whose(self, number) -> str:
        """The section of a torrent by its number or its hash, for the book."""
        number = number.upper() if isinstance(number, str) else number
        row = next((r for r in self.rows.values() if number in (r["id"], r["hash"])), None)
        return self.desk.shelf.sorter()(row) if row else ""

    def page(self, now, state="", site="", label="", words="", sort="added", back=True, start=0, many=100, section="") -> dict:
        """One page of the list. `site` may be "-": those without a tracker. So may `section`: those that nobody can assign,
        which are shown whatever is switched off. All other numbers are those of the section."""
        of = {""} if section == "-" else sections.choice(self.desk, section)
        rows, sort_of = list(self.all(now).values()), self.desk.shelf.sorter()
        shown, wanted, sort = [{**r, "section": sort_of(r)} for r in self._shown(rows)], words.casefold().split(), sort if sort in SORTS else "added"
        parts, veiled = Counter({s: 0 for s in ("", *set(sections.OF.values()) - sections.off(self.desk))}), len(rows) - len(shown)
        parts.update(r["section"] for r in shown)
        shown = [r for r in shown if r["section"] in of]
        states, sites, labels, own, fits = Counter(dict.fromkeys(("all", "loading", "sharing", "waits", "stopped", "checking", "trouble", "active"), 0)), Counter(), Counter(), Counter(), []
        for r in shown:
            marks = {"", "all", r["state"], *(["trouble"] if r["error"] else []), *(["active"] if r["down"] or r["up"] else [])}
            states.update(marks - {""})
            sites[r["site"]] += 1
            labels.update(r["labels"])
            own.update([r["site"]] if r["guarded"] else [])
            if state in marks and (not site or r["site"] == ("" if site == "-" else site)) and (not label or label in r["labels"]) and all(w in r["name"].casefold() for w in wanted):
                fits.append(r)
        fits.sort(key=lambda r: (r["name"].casefold() if sort == "name" else r[sort], r["id"]), reverse=bool(back))
        from . import stuck   # it builds on this module
        marks, known = self.desk.threats.marks(), stuck.knows(self.desk)
        start = max(0, start) if start < len(fits) else 0
        hours = self.desk.settings["share_hours"]
        return {"rows": [{**r, "asks": hours.get(r["site"], 0), "threat": marks.get(r["hash"], ""), "known": known(r)} for r in fits[start:start + max(1, min(many, MOST))]], "to_come": sum(r["left"] for r in shown if r["state"] != "stopped"), "count": len(fits), "start": start, "states": dict(states), "sites": [[s, n, mostly(own[s], n)] for s, n in sites.most_common()], "labels": [[x, n] for x, n in labels.most_common()],
                "sections": dict(parts), "veiled": veiled, "size": sum(r["size"] for r in fits), "silent": self.silent, "taken": self.taken}

    def folders(self) -> list:
        """The folders that are in use, the usual ones first, to choose from."""
        return [f for f, _ in Counter(r["folder"] for r in self._shown(self._known().values())).most_common(40)]

    def guarded_sites(self, now) -> list:
        return [[site, n] for site, n in Counter(r["site"] for r in self.all(now).values() if r["guarded"]).most_common()]

    def pulse(self, ids) -> dict:
        """What moves, for the rows that are on the page. It is asked every few seconds, so it is little."""
        server, now, ids = self._server(), self.desk.clock(), [i for i in ids if type(i) is int and i > 0][:LIVELY]
        if self.desk.settings["veil"] or sections.off(self.desk):   # a number that is not known yet may be that of one that is left out
            wanted = set(ids)
            told = {r["id"] for r in self._shown([r for r in list(self.rows.values()) if r["id"] in wanted])}
            ids = [i for i in ids if i in told]
        if now < self.rest:
            raise Silent(self.silent, server.label)
        if server.at:   # it answers one question after the other, and is at one of ours: that this one would come late says nothing
            return {"busy": True}
        try:
            rows = server.call("torrent-get", {"ids": ids, "fields": LIVE}, SHORT).get("torrents") or () if ids else ()   # without ids it would tell of all
            speeds, about = server.call("session-stats", timeout=SHORT), server.call("session-get", {"fields": ["alt-speed-enabled", "download-dir"]}, SHORT)
            if now - self.room[0] >= OLD:
                self.room = now, self._free(server, about.get("download-dir"))
        except Silent as error:
            if server is self.server:
                self._fell(error)
            raise
        with self.lock:
            if server is self.server and self.silent in AWAY:   # it answers, whatever became of the question before
                self.silent = ""
        self._drawn(server, speeds)
        return {"rows": [lively(t) for t in rows], "down": speeds.get("downloadSpeed") or 0, "up": speeds.get("uploadSpeed") or 0, "line": self.drawn(), "free": self.room[1], "slow": bool(about.get("alt-speed-enabled"))}

    def _drawn(self, server, speeds):
        now = self.desk.clock()
        with self.lock:
            while self.line and self.line[-1][0] > now:   # the clock was set back
                self.line.pop()
            self.nap = 0 if server is self.server else self.nap
            if server is self.server and (not self.line or now - self.line[-1][0] >= APART):
                self.line.append((now, speeds.get("downloadSpeed") or 0, speeds.get("uploadSpeed") or 0))
            while self.line and self.line[0][0] < now - LINE:
                self.line.popleft()

    def drawn(self) -> list:
        """[seconds ago, down, up] for the last ten minutes, the oldest first."""
        now = self.desk.clock()
        with self.lock:
            return [[round(now - at), down, up] for at, down, up in self.line if 0 <= now - at <= LINE]

    def speeds(self) -> dict | None:
        """How fast everything went a moment ago, or None when nobody asked since."""
        line = self.drawn()
        return {"down": line[-1][1], "up": line[-1][2]} if line and line[-1][0] <= 90 else None

    def sample(self):
        """The small question that is asked also while nobody looks: it keeps the line of the speeds, and the books learn from
        it whether Transmission is there. While it is at a large one, or rests, it is left alone. When this one is not
        answered the pages go on asking for themselves; only the next of these waits."""
        now = self.desk.clock()
        if not self.ready() or now < max(self.rest, self.nap):
            return
        server = self._server()
        if server.at:
            return
        try:
            self._drawn(server, server.call("session-stats", timeout=LONG))   # another program can have asked for a long list, and this one waits behind it
        except Silent as error:
            with self.lock:
                if server is self.server:
                    self.nap = now + (REFUSED if error.code in ("key_refused", "not_let_in") else QUIET)   # whoever comes with a wrong login too often is shut out

    @staticmethod
    def _free(server, folder):
        try:
            free = server.call("free-space", {"path": folder}, SHORT).get("size-bytes") if folder else None
        except Silent as error:
            if error.code != "server_said":
                raise
            return None   # the folder is not there
        return free if free is not None and free >= 0 else None

    def one(self, number) -> dict:
        """The same for a page: one that is not shown is answered like one that is not there."""
        row = self.whole(number)
        if not self._shown([row]):
            raise self.refused("gone")
        from . import stuck   # it builds on this module
        return {**row, "section": self.desk.shelf.sorter()(row), "threats": self.desk.threats.of_torrent(row["hash"]), "known": stuck.knows(self.desk)(row)}

    def whole(self, number) -> dict:
        """Everything about one torrent. The addresses of its trackers and of its peers stay here."""
        found = self._server().call("torrent-get", {"ids": [int(number)], "fields": ONE}).get("torrents") if int(number) > 0 else None
        if not found:
            raise self.refused("gone")
        t = found[0]
        stats = [*(t.get("fileStats") or ()), *[{}] * len(t.get("files") or ())]
        row = full(t, self._rules())
        return {**row, "asks": self.desk.settings["share_hours"].get(row["site"], 0), "comment_page": page_in(t.get("comment")), "made": t.get("dateCreated") or 0, "pieces": [t.get("pieceCount") or 0, t.get("pieceSize") or 0], "corrupt": t.get("corruptEver") or 0,
                "secs": {"loading": t.get("secondsDownloading") or 0, "sharing": t.get("secondsSeeding") or 0}, "limits": limits(t), "in_order": bool(t.get("sequential_download")), "have": (t.get("haveValid") or 0) + (t.get("haveUnchecked") or 0),
                "file_rows": [{"n": n, "name": f.get("name") or "", "size": f.get("length") or 0, "have": f.get("bytesCompleted") or 0, "wanted": bool(s.get("wanted", True)), "priority": s.get("priority") or 0} for n, (f, s) in enumerate(zip(t.get("files") or (), stats))][:2000],
                "tracker_rows": [{"site": site_of(x.get("announce") or x.get("host") or ""), "tier": x.get("tier") or 0, "seeds": x.get("seederCount", -1), "leeches": x.get("leecherCount", -1), "last": x.get("lastAnnounceTime") or 0, "next": x.get("nextAnnounceTime") or 0,
                                  "ok": bool(x.get("lastAnnounceSucceeded")), "said": said(x.get("lastAnnounceResult"))} for x in t.get("trackerStats") or ()],
                "peer_rows": [{"client": str(p.get("clientName") or "")[:80], "flags": str(p.get("flagStr") or "")[:20], "part": round((p.get("progress") or 0) * 100, 1), "down": p.get("rateToClient") or 0, "up": p.get("rateToPeer") or 0, "secure": bool(p.get("isEncrypted"))}
                              for p in t.get("peers") or ()]}

    # ---- changing

    def _torrents(self, server, more=(), ids=None) -> dict:
        """{id: torrent} as it is at this moment, with what decides about it and the places of its data. While it loads that
        may lie in the folder for what is not complete, where two of one name meet."""
        rules, out = self._rules(), {}
        for t in server.call("torrent-get", {"fields": [*GROUND, *more], **({"ids": ids} if ids else {})}, LONG).get("torrents") or ():
            if t.get("id") and t.get("hashString"):
                spot = place(t.get("downloadDir") or "", t.get("name") or "")
                out[t["id"]] = {**t, "name": t.get("name") or "", "hash": t["hashString"].upper(), "guarded": owner(t, rules)["guarded"], "places": [spot, ("\0", *place(t.get("name") or ""))] if t.get("leftUntilDone") or t.get("metadataPercentComplete", 1) < 1 else [spot]}
        return out

    def act(self, what, ids, value=None, confirm=False, only=False) -> dict:
        """Does one thing with many torrents, and says which were left alone and why. They are looked at right before, and
        named by their hash: a Transmission that was started again meanwhile has given the numbers to others. `ids` may be
        hashes too, and from a page that was open for long they should be: its numbers can be older than what is known here.
        `only`: somebody was told that this one is the only copy of what is in it, and wants it gone all the same. Of many
        nobody can have been asked that for each, so for these it says nothing."""
        if what not in [*METHODS]:
            raise self.refused("no_action")
        if not isinstance(ids, (list, tuple)) or not 1 <= len(ids) <= (1 if what == "files" else MOST) or not all(type(i) is int and i > 0 or isinstance(i, str) and re.fullmatch("[0-9A-Fa-f]{40}", i) for i in ids):
            raise self.refused("not_json")
        ids, value = list(dict.fromkeys(i.upper() if isinstance(i, str) else i for i in ids)), self._fit(what, value)
        if what == "remove" and value["files"] and confirm is not True:
            raise self.refused("confirm")
        from . import stuck   # it builds on this module
        only = only is True and len(ids) == 1
        self.desk.records.note(server="transmission", count=len(ids), title=self.called(ids[0]) if len(ids) == 1 else "", section=self.whose(ids[0]) if len(ids) == 1 else "", **({"only": True} if only and what == "remove" and value["files"] else {}))
        server, names = self._server(), {key: (h, r["name"]) for h, r in self.rows.items() for key in (h, r["id"])}
        now = self._torrents(server, [*(LIMITS if what == "limits" else ()), "labels"], None if risky(what, value) else ids)
        found = {**now, **{t["hash"]: t for t in now.values()}}
        about = {i: {"hash": t["hash"], "name": t["name"], "folder": t.get("downloadDir") or "", "labels": [str(x) for x in t.get("labels") or ()]} if (t := found.get(i)) else self.rows[names[i][0]] for i in ids if i in found or i in names and names[i][0] in self.rows}
        shown = {r["hash"] for r in self._shown(about.values())}
        away = {i for i, r in about.items() if r["hash"] not in shown}   # one that the pages do not show is for them not there
        meant = {i: found[i] for i in ids if i in found and i not in away and (i not in names or names[i][0] == found[i]["hash"])}
        if len(ids) == 1 and ids[0] in meant:   # one that came after the last reading has a name only now
            self.desk.records.note(title=about[ids[0]]["name"], section=self.desk.shelf.sorter()(about[ids[0]]))
        left = kept(what, value, list(dict.fromkeys(t["id"] for t in meant.values())), now, lambda path: self._lies(server, path), lambda places: stuck.living(self.desk, places),
                    lambda going, near: {} if only else stuck.only_copies(self.desk, going, len(ids) == 1))
        why = {i: left[meant[i]["id"]] if i in meant else "gone" for i in ids if i not in meant or meant[i]["id"] in left}
        if (what == "remove" and value["files"] or what == "move" and value["data"]) and len(why) < len(ids):
            meant, late = self._still(server, what, value, {i: t for i, t in meant.items() if i not in why})
            why.update(late)
        if "gone" in why.values():
            self.asked = 0
        going = list({t["id"]: t for i, t in meant.items() if i not in why}.values())
        orders = defaultdict(list)
        for t in going:
            orders[json.dumps(self._order(what, value, t))].append(t["hashString"])
        if what in ("start", "start_now"):
            self._watch(going)   # before it is started: the answer to that may come too late
        try:
            for order, hashes in orders.items():
                if order != "{}" or METHODS[what] != "torrent-set":
                    server.call(METHODS[what], {"ids": hashes, **json.loads(order)}, LONG)
        finally:   # whatever came of it, what is known is older now
            self._changed(server, going, what == "remove")
        for t in going if what in ("remove", "files") else ():   # what was found in it has that in its history
            for word in (["removed_data" if value["files"] else "removed"] if what == "remove" else [w for w, k in (("left_out", "unwanted"), ("wanted", "wanted")) if value[k]]):
                self.desk.threats.acted(word, t["hash"], value["unwanted"] if what == "files" else ())
        return {"done": len(going), "kept": [{"id": found[i]["id"] if i in found and i not in away else i, "name": "" if i in away else names[i][1] if i in names else found[i]["name"] if i in found else "", "why": why[i]} for i in ids if i in why]}

    def _still(self, server, what, value, meant) -> tuple:
        """(those of these torrents that are as they were, {the others and those that have to stay after all: why}). The servers
        were asked about them, which takes its time, and meanwhile somebody may have added a torrent of a private tracker to
        their files. So the guards look once more, right before it is done."""
        now, why = self._torrents(server), {}
        anew = {t["hash"]: t for t in now.values()}
        for i, was in meant.items():
            t = anew.get(was["hash"])
            if not t or (_path(t), bool(t.get("leftUntilDone"))) != (_path(was), bool(was.get("leftUntilDone"))):   # nobody was asked about what it is now
                why[i] = "busy" if t else "gone"
        meant = {i: anew[was["hash"]] for i, was in meant.items() if i not in why}
        left = kept(what, value, list(dict.fromkeys(t["id"] for t in meant.values())), now, lambda path: self._lies(server, path))
        return meant, {**why, **{i: left[t["id"]] for i, t in meant.items() if t["id"] in left}}

    def called(self, number) -> str:
        """The name of a torrent for the book of the desk. One that somebody chose to leave out of the pages is not named there."""
        rows = [r for r in self.rows.values() if number in (r["id"], r["hash"])]
        return rows[0]["name"] if rows and self.shows(rows[0]) else ""

    @staticmethod
    def _order(what, value, t) -> dict:
        """What Transmission is given besides the torrents. An empty list of files would be all of them, so there is none."""
        if what == "files":
            names = {"wanted": "files-wanted", "unwanted": "files-unwanted", "high": "priority-high", "normal": "priority-normal", "low": "priority-low"}
            return {names[k]: v for k, v in value.items() if v}
        return {"priority": lambda: {"bandwidthPriority": value}, "labels": lambda: {"labels": value}, "in_order": lambda: {"sequential_download": value}, "limits": lambda: limited(value, t), "remove": lambda: {"delete-local-data": value["files"]},
                "move": lambda: {"location": value["folder"], "move": value["data"]}}.get(what, dict)()

    def _changed(self, server, torrents, gone=False, last=False):
        """Only these are read again. When that comes late, it is tried once more beside everything else, and after that
        they are read with all."""
        if not torrents:
            return
        with self.lock:
            self.turn += 1
        try:
            rows = self._rows(server.call("torrent-get", {"ids": [t["hashString"] for t in torrents], "fields": ROW}, LONG if last else SHORT), self._rules())
        except Silent as error:
            rows = {}
            if last or error.code != "server_slow":
                self.asked = 0
            else:
                threading.Thread(target=self._changed, args=(server, torrents, gone, True), daemon=True).start()
        with self.lock:
            if server is not self.server:   # another address was entered meanwhile, and these are not of that one
                return
            self._since(rows)
            left = {t["hash"] for t in torrents} if gone else set()
            self.rows, self.seen = {**{h: r for h, r in self.rows.items() if h not in left}, **rows}, self.seen + 1

    def _lies(self, server, path) -> bool:
        """Whether something is at a path. Where the desk has no right to look, or knows no such folder, Transmission does:
        it tells how much room there is only for what exists."""
        here = self.desk.here(path)
        try:
            os.lstat(here)
            return True
        except FileNotFoundError:
            if os.path.isdir(os.path.dirname(here)):
                return False
        except OSError:
            pass
        return self._free(server, path) is not None

    def ground(self) -> Ground:
        """Where the data of every torrent lies at this moment, by the names the desk has for the folders."""
        return Ground([{**t, "places": [place(self.desk.here(_path(t)))]} for t in self._torrents(self._server()).values()])

    def guards(self, paths) -> bool:
        """Whether a guarded torrent shares something of what is at these paths."""
        ground = self.ground()
        return any(t["guarded"] for path in paths for t in ground.beside([place(self.desk.here(path))], None))

    def brings(self, number, folder) -> bool:
        """Whether a torrent has a folder of this name of its own, by its hash. One that is not there any more has nothing."""
        found = self._torrents(self._server(), ("files",), [str(number).lower()])
        return any(f["name"].startswith(f"{t['name']}/{folder}/") for t in found.values() for f in t.get("files") or ())

    def contents(self, hashes) -> dict:
        """{hash: [(name, size)]} of the files that are there whole, for a desk that does not see their folder. Of one that is
        being looked through all of them count: it does not know yet what it has. One that tells no files is left out."""
        out, server, hashes = {}, self._server(), [str(h).lower() for h in hashes]
        for at in range(0, len(hashes), FILLED):
            for t in server.call("torrent-get", {"ids": hashes[at:at + FILLED], "fields": ["hashString", "name", "status", "files"]}, LONG).get("torrents") or ():
                if t.get("files"):
                    out[t["hashString"].upper()] = [(str(f.get("name") or "").removeprefix(f"{t.get('name')}/"), f.get("length") or 0) for f in t["files"] if t.get("status") in (1, 2) or (f.get("bytesCompleted") or 0) >= (f.get("length") or 0)]
        return out

    def sizes(self, hashes, least) -> dict:
        """{hash: the sizes of its files of at least so many bytes}, whether they are there already or not. One that does not
        know its files is left out."""
        found = self._server().call("torrent-get", {"ids": [h.lower() for h in hashes], "fields": ["hashString", "files"]}, LONG).get("torrents") or ()
        return {str(t.get("hashString")).upper(): [n for f in t["files"] if (n := f.get("length") or 0) >= least] for t in found if t.get("files")}

    def pages_of(self, hashes) -> dict:
        """{hash: the page that its comment names, or ""}. Nothing else of a comment goes any further."""
        found = self._server().call("torrent-get", {"ids": [h.lower() for h in hashes], "fields": ["hashString", "comment"]}, LONG).get("torrents") or ()   # whoever waits behind it shall know that it is busy
        return {str(t.get("hashString")).upper(): page_in(t.get("comment")) for t in found}

    def _watch(self, torrents):
        """A link learns the names of its files only while it runs. They are looked at as soon as it does."""
        new = {t["hashString"]: time.monotonic() + LEARNS for t in torrents if t.get("metadataPercentComplete", 1) < 1}
        with self.lock:
            self.unnamed.update(new)
            begin, self.watching = bool(new) and not self.watching, self.watching or bool(new)
        if begin:
            threading.Thread(target=self._names, daemon=True).start()

    def _names(self):
        """Those whose files turn out to be those of a guarded torrent are stopped again: Transmission looks through what is
        there before it writes. All that wait are asked for at once."""
        while True:
            time.sleep(BLINK)
            with self.lock:
                self.unnamed = {h: end for h, end in self.unnamed.items() if end > time.monotonic() and self.ready()}
                if not self.unnamed:
                    self.watching = False
                    return
                waiting = list(self.unnamed)
            try:
                server = self._server()   # the one that is entered now; another one does not know them
                found = {t["hashString"]: t for t in self._torrents(server, ids=waiting).values()}
                named = [t["id"] for t in found.values() if t.get("metadataPercentComplete", 1) >= 1]
                if named:
                    now = self._torrents(server)
                    ground = Ground(now.values())
                    stop = [now[i] for i in named if i in now and any(o["guarded"] for o in ground.beside(now[i]["places"], now[i]))]
                    if stop:
                        server.call("torrent-stop", {"ids": [t["hashString"] for t in stop]})
                        self.desk.records.deed("torrents_stop", "odd", "shared_guarded", by="desk", server="transmission", count=len(stop), title=self.called(stop[0]["hash"]) if len(stop) == 1 else "", section=self.whose(stop[0]["hash"]) if len(stop) == 1 else "")
                        self._changed(server, stop)
            except (Silent, self.refused):
                continue
            with self.lock:
                for h in waiting:
                    if h not in found or found[h]["id"] in named:
                        self.unnamed.pop(h, None)

    def may_go(self, hashes, sole=lambda going, near: {}) -> dict:
        """{hash: "" or why not} for torrents that another program is about to remove with their files. It asks anew, since
        that program does not know what is guarded. `sole` as in `kept`."""
        now = self._torrents(self._server())
        ids = {t["hash"]: i for i, t in now.items()}
        wanted = [str(h).upper() for h in hashes]
        why = kept("remove", {"files": True}, list(dict.fromkeys(ids[h] for h in wanted if h in ids)), now, sole=sole)
        return {h: why.get(ids[h], "") if h in ids else "gone" for h in wanted}

    # ---- what may be asked for

    def _fit(self, what, value):
        """The value of an act in its one right form. Whatever is not exactly that is refused: a word where yes or no belongs could mean either."""
        wrong = self.refused("not_json")
        if what in ("move", "remove", "limits", "files") and not isinstance(value, dict):
            raise wrong
        if what == "priority" and (type(value) is not int or value not in (-1, 0, 1)) or what == "in_order" and type(value) is not bool:
            raise wrong
        if what == "labels":
            return self._labels(value)
        if what == "remove":
            if value.keys() != {"files"} or type(value["files"]) is not bool:
                raise wrong
        if what == "move":
            if value.keys() != {"folder", "data"} or type(value["data"]) is not bool:
                raise wrong
            return {**value, "folder": self._folder(value["folder"])}
        if what == "limits":
            value = {k: v for k, v in value.items() if k != "peers" or v is not None}
            if not value or value.keys() - {"down", "up", "ratio", "idle", "peers"}:
                raise wrong
            for name, number in value.items():
                if number is not None and not (name == "ratio" and number == "none"):
                    self._number(number, *{"ratio": (0, 1000, True), "idle": (1, 65535), "peers": (1, 65535)}.get(name, (1, FAST)))
        if what == "files":
            if value.keys() - {"wanted", "unwanted", "high", "normal", "low"} or not any(value.values()) or not all(isinstance(v, list) and len(v) <= 100_000 and all(type(n) is int and n >= 0 for n in v) for v in value.values()):
                raise wrong
            value = {k: set(value.get(k, ())) for k in ("wanted", "unwanted", "high", "normal", "low")}
            value["wanted"] = value["wanted"].union(value["high"], value["normal"], value["low"]) - value["unwanted"]   # a file that is put first is a file that is wanted
            return {k: sorted(v) for k, v in value.items()}
        return value

    def _number(self, value, least, most, broken=False):
        if type(value) is not int and not (broken and type(value) is float) or not least <= value <= most:
            raise self.refused("out_of_range", f"{least}–{most}")

    def _folder(self, value) -> str:
        value = value.strip() if isinstance(value, str) else ""
        if not re.match(r"/|[A-Za-z]:[\\/]", value) or len(value) > 1000 or re.search(r"[\x00-\x1f\x7f]", value) or ".." in re.split(r"[/\\]", value):
            raise self.refused("folder")
        return value

    def _labels(self, value) -> list:
        if not isinstance(value, (list, tuple)) or len(value) > 20 or not all(isinstance(x, str) for x in value):
            raise self.refused("not_json")
        value = list(dict.fromkeys(x.strip() for x in value))
        if not all(re.fullmatch(r"[^,\x00-\x1f\x7f]{1,60}", x) for x in value):
            raise self.refused("label")
        return value

    # ---- a new torrent

    def add(self, given, now) -> dict:
        """It comes in paused and is started when its files are neither those of a guarded torrent nor there already: one that
        brings something else would be written over them. `held` says so then. Transmission looks through what is there, and
        when it is the same copy nothing is missing and it can be started."""
        order = {"paused": True, **self._source(given)}
        if given.get("folder"):
            order["download-dir"] = self._folder(given["folder"])
        if given.get("labels"):
            order["labels"] = self._labels(given["labels"])
        if given.get("priority"):
            order["bandwidthPriority"] = self._fit("priority", given["priority"])
        server = self._server()
        try:
            answer = server.call("torrent-add", order)
        except Silent as error:
            if error.code == "server_said" and re.search("corrupt|invalid|unrecogni", error.detail, re.I):
                raise self.refused("not_a_torrent") from None
            raise
        new = answer.get("torrent-added")
        about = new or answer.get("torrent-duplicate") or {}
        if not about.get("hashString"):
            raise Silent("server_said")
        held = ""
        row = {"hash": about["hashString"].upper(), "labels": order.get("labels") or [], "folder": order.get("download-dir") or "/", "name": about.get("name") or ""}
        if self.shows(row):
            self.desk.records.note(title=row["name"], section=self.desk.shelf.sorter()(row))
        if new:
            try:
                held = self._begin(server, new, bool(given.get("paused")))
            except Silent:   # it is there, whatever became of the questions after that
                held, self.asked = "not_looked", 0
        return {"id": about.get("id"), "name": about.get("name") or "", "hash": about["hashString"].upper(), "twice": not new, "held": held}

    def _begin(self, server, new, paused) -> str:
        """Starts a torrent that was added, unless there is a reason not to, which is given back."""
        held, self.asked, known = "", 0, self._torrents(server)
        t = known.get(new["id"])
        if not t or any(o["guarded"] for o in Ground(known.values()).beside(t["places"], t)):
            held = "shared_guarded"
        elif t.get("leftUntilDone") and self._lies(server, _path(t)):
            held = "name_taken"
        elif not paused:
            self._watch([t])
            server.call("torrent-start", {"ids": [new["hashString"]]})
        self._changed(server, [t] if t else [])
        return held

    def _source(self, given) -> dict:
        """Transmission would also take the path of a file on its own machine for a link, so nothing but these two is let through."""
        link, file = given.get("link"), given.get("file")
        if isinstance(link, str) and link.strip():
            link = link.strip()
            magnet = re.fullmatch(r"magnet:\?[\x21-\x7e]{1,8000}", link, re.I) and re.search(r"[?&]xt(?:\.\d+)?=urn:bt(?:ih:(?:[0-9a-f]{40}|[a-z2-7]{32})|mh:[0-9a-f]{68})(?=&|$)", urllib.parse.unquote(link), re.I)
            try:
                return {"filename": link if magnet else judge.web_address(link)}
            except ValueError:
                raise self.refused("not_a_torrent") from None
        try:
            raw = base64.b64decode(file, validate=True)
        except (ValueError, TypeError):
            raw = b""
        if raw[:1] != b"d" or raw[-1:] != b"e" or b"4:info" not in raw:
            raise self.refused("not_a_torrent")
        return {"metainfo": file}

    # ---- the settings of Transmission

    def _settings(self, server) -> dict:
        return server.call("session-get", {"fields": ["version", *(name for _, name, *_ in SETTINGS)]})

    def session(self, now=None) -> dict:
        """The settings with what may be put in them. `now`: what is known of them already, so that it is not asked again."""
        server = self._server()
        free = self._free(server, (now := self._settings(server)).get("download-dir")) if now is None else None
        groups = {}
        for field in fields(now):
            groups.setdefault(field.pop("group"), []).append(field)
        return {"version": version(now.get("version")), "free": free, "groups": [{"id": group, "fields": rows} for group, rows in groups.items()], "acts": ["blocklist-update", "port-test"]}

    def set_session(self, values) -> dict:
        """Changes all of them or none. One that would end or choke all sharing is refused while there is anything guarded:
        the other torrents can have limits of their own."""
        if not isinstance(values, dict):
            raise self.refused("not_json")
        server = self._server()
        with self.setting:   # two changes at the same moment, each harmless by itself, could be too much together
            now = self._settings(server)
            known = {f["id"]: f for f in fields(now)}
            values = {name: self._setting(known.get(name), value) for name, value in values.items()}
            name = chokes(now, {**now, **values})
            if name and any(t["guarded"] for t in self._torrents(server).values()):
                raise self.refused("guarded_limits", name)
            if values:
                server.call("session-set", values)
        if values:
            self.room = 0, None
        return self.session({**now, **values})   # it said that they are changed, so nothing that is asked after that can make it look as if they were not

    def _setting(self, field, value):
        kind = field["kind"] if field else ""
        if kind == "text":
            return self._folder(value)
        if kind == "days" and value == 0 and type(value) is int:
            raise self.refused("no_day")
        if kind in ("number", "time", "days"):
            self._number(value, field["least"], field["most"], field["unit"] == "ratio")
        elif not (kind == "switch" and type(value) is bool or kind == "choice" and value in field["of"]):
            raise self.refused("not_json")
        return value

    def act_session(self, what) -> str:
        """Has Transmission do something for itself, and gives the word for what came of it."""
        if what == "port-test":
            return "open" if self._server().call("port-test").get("port-is-open") else "closed"
        if what != "blocklist-update":
            raise self.refused("no_action")
        self._server().call("blocklist-update", timeout=120)
        return "updated"


__all__ = ["Keeper", "Transmission", "site_of", "test"]
