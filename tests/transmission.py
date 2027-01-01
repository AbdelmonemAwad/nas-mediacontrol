# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""A made-up Transmission with a few torrents, which it keeps in memory and does with what it is told. It is as careless as
the real one: a call without `ids` is about all torrents, and an empty list of files is all files. Nothing in it is anybody's."""
import base64
import gzip
import http.server
import json
import re
import threading

from mediacontrol.wire import Silent

USER, PASSWORD, WORD = "desk", "stand-in", "session-word"
GB = 2**30
KEY = "HIDDENKEYOFSOMEBODY0123456789abc"   # what stands in the addresses of private trackers, and may never leave the desk
PRIVATE, OPEN = "private.example.org", "tracker.example.com"
LOOSE = re.compile(rb"(?<!\\ud[89ab][0-9a-f]{2})\\udc([89a-f][0-9a-f])")   # half a letter in a name here is a byte that is no letter in the answer, as the real one sends it
ANSWERS = {"torrent-start": 4, "torrent-start-now": 4, "torrent-stop": 0, "torrent-verify": 2}   # the status a torrent has afterwards


def torrent(number, name, host=OPEN, folder="/downloads", private=False, size=8 * GB, left=0, status=6, **more):
    """A torrent as Transmission tells it, with names as in its classic form: "peer-limit" comes as peer_limit."""
    hosts = [host] if isinstance(host, str) else host
    files = [("film.mkv", size - 1000), ("film.nfo", 1000)]
    out = {"id": number, "hashString": f"{number:02x}" * 20, "name": name, "status": status, "percentDone": 1 - left / size if size else 0, "totalSize": size, "leftUntilDone": left, "rateDownload": 0, "rateUpload": 0, "eta": -1, "uploadRatio": 1.5,
           "uploadedEver": size * 3 // 2, "addedDate": 1_767_000_000 + number, "doneDate": 0 if left else 1_767_100_000, "activityDate": 1_767_200_000, "isPrivate": private, "labels": [], "downloadDir": folder, "error": 0, "errorString": "",
           "trackers": [{"announce": f"https://{h}:443/{KEY}/announce", "scrape": f"https://{h}:443/{KEY}/scrape", "sitename": h.split(".")[-2], "tier": n, "id": n} for n, h in enumerate(hosts) if h], "peersConnected": 3, "peersSendingToUs": 0,
           "peersGettingFromUs": 1, "isStalled": False, "queuePosition": number, "bandwidthPriority": 0, "downloadLimit": 100, "downloadLimited": False, "uploadLimit": 100, "uploadLimited": False, "seedRatioLimit": 2.0, "seedRatioMode": 0, "seedIdleLimit": 30,
           "seedIdleMode": 0, "peer-limit": 50, "comment": f"https://{(*hosts, OPEN)[0]}/torrents/{number}", "dateCreated": 1_766_000_000, "pieceCount": 800, "pieceSize": 2**20, "corruptEver": 0, "secondsDownloading": 600, "secondsSeeding": 7200,
           "haveValid": size - left, "haveUnchecked": 0, "files": [{"name": f"{name}/{f}", "length": n, "bytesCompleted": n if not left else 0} for f, n in files], "fileStats": [{"bytesCompleted": 0, "wanted": True, "priority": 0} for _ in files],
           "trackerStats": [{"announce": f"https://{h}:443/{KEY}/announce", "host": f"https://{h}:443", "tier": n, "seederCount": 12, "leecherCount": -1, "lastAnnounceTime": 1_767_200_000, "nextAnnounceTime": 1_767_203_600, "lastAnnounceSucceeded": True,
                             "lastAnnounceResult": "Success"} for n, h in enumerate(hosts) if h],
           "peers": [{"address": "203.0.113.9", "port": 51413, "clientName": "Other 1.0", "flagStr": "TUE", "progress": .5, "rateToClient": 0, "rateToPeer": 2000, "isEncrypted": True}]}
    return {**out, "sequential_download": False, **{k.replace("_", "-"): v for k, v in more.items()}}   # the one name of the real one that is written so


def torrents() -> list:
    """Of a private tracker, of open ones, and some of them with the same data."""
    return [torrent(1, "Kept.Film.2010", PRIVATE, private=True), torrent(2, "Free.Film.2011"), torrent(3, "Loading.Film.2012", left=4 * GB, status=4, rateDownload=5_000_000, eta=900),
            torrent(4, "Kept.Film.2010"), torrent(5, "Film.One.2013", folder="/downloads/Pack"), torrent(6, "Pack", private=True, host=PRIVATE), torrent(7, "Twin.2014", labels=["music"]), torrent(8, "Twin.2014", host="open.example.net", status=0),
            torrent(9, "Broken.2015", status=0, error=3, errorString=f"No data found at https://{OPEN}/{KEY}/announce for {KEY}"), torrent(10, "Lonely.2016", host=())]


SETTINGS = {"version": "4.1.0 (0123456789)", "rpc-version": 19, "rpc-version-minimum": 14, "download-dir": "/downloads", "incomplete-dir": "/downloads/incomplete", "incomplete-dir-enabled": False, "speed-limit-down": 5000, "speed-limit-down-enabled": False,
            "speed-limit-up": 100, "speed-limit-up-enabled": False, "alt-speed-down": 500, "alt-speed-up": 50, "alt-speed-enabled": False, "alt-speed-time-enabled": False, "alt-speed-time-begin": 540, "alt-speed-time-end": 1020, "alt-speed-time-day": 127,
            "download-queue-enabled": True, "download-queue-size": 5, "seed-queue-enabled": False, "seed-queue-size": 10, "queue-stalled-enabled": True, "queue-stalled-minutes": 30, "seedRatioLimited": False, "seedRatioLimit": 2.0,
            "idle-seeding-limit-enabled": False, "idle-seeding-limit": 30, "peer-limit-global": 200, "peer-limit-per-torrent": 50, "peer-port": 51413, "peer-port-random-on-start": False, "port-forwarding-enabled": True, "encryption": "preferred",
            "dht-enabled": True, "pex-enabled": True, "lpd-enabled": False, "utp-enabled": True, "tcp-enabled": True, "start-added-torrents": True, "rename-partial-files": True, "trash-original-torrent-files": False, "blocklist-enabled": False,
            "blocklist-url": f"https://lists.example.org/{KEY}", "script-torrent-done-enabled": True, "script-torrent-done-filename": "/scripts/done.sh", "default-trackers": f"https://{PRIVATE}/{KEY}/announce"}


class House:
    """What a Transmission knows. `asked` has every call as (method, arguments)."""

    def __init__(self, rows=None):
        self.torrents, self.settings, self.asked, self.lock = {t["id"]: t for t in (torrents() if rows is None else rows)}, dict(SETTINGS), [], threading.RLock()
        self.packed = 0   # answers that went out packed
        self.word, self.mute, self.hold = WORD, 0, None   # the word of the session; answers with nothing but this error; an event that an answer waits for
        self.free, self.port, self.brings, self.says = 900 * GB, True, {}, None
        self.there = {self.settings["download-dir"]}   # the only paths at which there is something, as far as it is asked
        # room on the disk; whether the port is open; {link or file: a torrent it stands for}; the result instead of "success"

    def calls(self, *methods) -> list:
        return [(m, a) for m, a in self.asked if m in methods or not methods]

    def changes(self) -> list:
        """The calls that were more than a question."""
        return [(m, a) for m, a in self.asked if not re.search("-get$|-stats$|^free-space$", m)]

    def ask(self, body) -> dict:
        """An answer without the way through the network, for a test with many questions."""
        if self.mute:
            raise Silent("server_said", str(self.mute))
        call = json.loads(json.dumps(body))
        answer = json.loads(json.dumps(self.answer(call["method"], call["arguments"])))
        return {"result": answer.pop("result", "success"), "arguments": answer}

    def meant(self, arguments) -> list:
        ids = arguments.get("ids")
        if ids is None:
            return list(self.torrents.values())
        return [t for t in self.torrents.values() if t["id"] in ids or t["hashString"] in [str(i).lower() for i in ids]]

    def answer(self, method, given) -> dict:
        with self.lock:
            self.asked.append((method, given))
            if self.says:
                return {"result": self.says}
            made = getattr(self, "_" + method.replace("-", "_"), None)
            if made:
                return made(given)
            if method in ANSWERS or method in ("torrent-reannounce", "queue-move-top", "queue-move-up", "queue-move-down", "queue-move-bottom"):
                for t in self.meant(given):
                    status = ANSWERS.get(method, t["status"])
                    t["status"] = 6 if status == 4 and not t["leftUntilDone"] else status
                return {}
            return {"result": "method name not recognized"}

    def _torrent_get(self, given):
        return {"torrents": [{k: [int(f["wanted"]) for f in t["fileStats"]] if k == "wanted" else t[k] for k in given["fields"] if k in t or k == "wanted"} for t in self.meant(given)]}

    def _torrent_set(self, given):
        for t in self.meant(given):
            for name, value in given.items():
                files = t["fileStats"] if value == [] else [t["fileStats"][n] for n in value] if name.startswith(("files-", "priority-")) else ()
                for f in files:
                    f.update({"wanted": name == "files-wanted"} if name.startswith("files-") else {"priority": {"high": 1, "normal": 0, "low": -1}[name[9:]]})
                if name in t:
                    t[name] = value
        return {}

    def _torrent_remove(self, given):
        for t in self.meant(given):
            del self.torrents[t["id"]]
        return {}

    def _torrent_set_location(self, given):
        for t in self.meant(given):
            t["downloadDir"] = given["location"]
        return {}

    def _torrent_add(self, given):
        source = given.get("filename") or given.get("metainfo")
        if source not in self.brings:
            return {"result": "invalid or corrupt torrent file"}
        new = self.brings[source]
        old = next((t for t in self.torrents.values() if t["hashString"] == new["hashString"]), None)
        t = old or {**new, "status": 0 if given.get("paused") else 4, "downloadDir": given.get("download-dir", self.settings["download-dir"]), "labels": given.get("labels", [])}
        self.torrents[t["id"]] = t
        return {"torrent-duplicate" if old else "torrent-added": {k: t[k] for k in ("id", "name", "hashString")}}

    def _session_get(self, given):
        return {k: v for k, v in self.settings.items() if k in given.get("fields", self.settings)}

    def _session_set(self, given):
        self.settings.update(given)
        return {}

    def _session_stats(self, given):
        return {"downloadSpeed": sum(t["rateDownload"] for t in self.torrents.values()), "uploadSpeed": sum(t["rateUpload"] for t in self.torrents.values()), "torrentCount": len(self.torrents)}

    def _free_space(self, given):
        if given["path"] not in self.there:
            return {"result": "No such file or directory", "path": given["path"], "size-bytes": -1, "total_size": -1}
        return {"path": given["path"], "size-bytes": self.free, "total_size": 1000 * GB}

    def _port_test(self, given):
        return {"port-is-open": self.port}

    def _blocklist_update(self, given):
        return {"blocklist-size": 1000}


def start(house, port=0):
    """The server and its address. Close it with shutdown() and server_close()."""
    login = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()

    class Door(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            self.send(301 if self.path == "/transmission/web" else 404, b"", Location="/transmission/web/")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if house.hold:
                house.hold.wait(20)
            if self.path == "/moved/rpc":
                return self.send(302, b"", Location="/transmission/rpc")
            if self.path != "/transmission/rpc":
                return self.send(404, b"<h1>404: Not Found</h1>")
            if house.mute:
                return self.send(house.mute, b"")
            if self.headers.get("Authorization") != login:
                return self.send(401, b"<h1>401: Unauthorized</h1>")
            if self.headers.get("X-Transmission-Session-Id") != house.word:
                return self.send(409, b"<h1>409: Conflict</h1>", **{"X-Transmission-Session-Id": house.word})
            call = json.loads(body)
            answer = house.answer(call["method"], call.get("arguments") or {})
            self.send(200, LOOSE.sub(lambda m: bytes.fromhex(m[1].decode()), json.dumps({"result": answer.pop("result", "success"), "arguments": answer}).encode()))

        def send(self, status, body, **more):
            if status == 200 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
                body, more = gzip.compress(body, 1), {**more, "Content-Encoding": "gzip"}
                house.packed += 1
            self.send_response(status)
            for name, value in {"Content-Type": "application/json", "Content-Length": str(len(body)), **more}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Door)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"
