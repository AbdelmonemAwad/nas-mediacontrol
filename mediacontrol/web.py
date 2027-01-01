# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The web side: the page and its files, the requests of the page, and those of the tools. Every request is checked
for the name it was sent to; all but a few need a session, which the page keeps itself and sends in a header, since a
cookie would also go to every other program at the same address."""
from __future__ import annotations

import html
import http.client
import http.server
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from library_check.words import Words, available

from . import __version__, addons, apps, arr, insights, judge, notify, records, rooms, sections, store, stuck, threats, title, torrents, views, wire
from .access import host_name, known_host
from .desk import SERVERS, Refused

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, "i18n")
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"), **{f"/{n}.js": (f"{n}.js", "text/javascript; charset=utf-8") for n in ("base", "library", "sections", "down", "torrents", "threats", "bin", "copies", "title", "origins", "apps", "tools", "log", "app")},
         **{f"/font-{n}.woff2": (f"font-{n}.woff2", "font/woff2") for n in ("400", "500", "600", "700")},
         "/icon.svg": ("icon.svg", "image/svg+xml"), "/icon-small.svg": ("icon-small.svg", "image/svg+xml"), "/icon-180.png": ("icon-180.png", "image/png"), "/icon-192.png": ("icon-192.png", "image/png"),
         "/icon-512.png": ("icon-512.png", "image/png")}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; "
          "frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'")
OPEN = {("GET", "health"), ("GET", "session"), ("POST", "setup"), ("POST", "login")}
SMALL, USUAL, LARGE = 20_000, 1_000_000, 20_000_000   # what a request may bring, before and after it said who it is
BIG = {"torrent-add"}   # a file of a torrent with many pieces is larger than what a page usually sends
CROWD, ONE = 150, 50   # connections at a time, of all visitors and of one: each takes a thread and an open file


PICTURES = {"poster": "poster-250.jpg", "large": "poster-500.jpg", "wide": "fanart-360.jpg", "fan": "fanart.jpg"}


class Answer(Exception):
    """Ends the handling of a request with a status and a code the page has a sentence for."""

    def __init__(self, status, code, detail=""):
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def late(asked="") -> bytes:
    """A sentence for a page of which a part did not arrive, in English and in the first languages the browser asks for: it is
    written by none of the page's scripts, and shows itself only after some seconds."""
    wanted = [re.split("[-;]", part.strip())[0].strip().lower() for part in str(asked or "").split(",")[:20]]
    tables = {language: Words(language, WORDS).table for language in [*dict.fromkeys(["en", *(w for w in wanted if w in available(WORDS))])][:4]}
    return "".join(f'<p class="late" lang="{language}" dir="{t["dir"]}">{html.escape(t["late"])} <a href="">{html.escape(t["late_go"])}</a></p>' for language, t in tables.items()).encode()


def test_server(server, url, key, user="") -> dict:
    """Whether this program answers there and lets us in, by a question that reads no library."""
    if server == "plex":
        return test_plex(url, key)
    if server not in ("radarr", "sonarr"):   # Lidarr has other addresses for the same
        return torrents.test(url, user, key) if server == "transmission" else apps.test(server, url, key)
    try:
        request = urllib.request.Request(judge.web_address(url).rstrip("/") + "/api/v3/system/status", headers={"X-Api-Key": key})
        with urllib.request.build_opener(_Stay).open(request, timeout=wire.TRIAL) as answer:
            about = wire.read(wire.whole(answer, wire.TRIAL, 100_000))
        if str(about.get("appName", "")).lower() != server:
            return {"code": "not_this_server", "detail": str(about.get("appName", ""))[:40]}
        return {"code": "ok", "detail": str(about.get("version", ""))[:40]}
    except urllib.error.HTTPError as error:
        return {"code": "key_refused" if error.code in (401, 403) else "redirects" if 300 <= error.code < 400 else "not_this_server", "detail": str(error.code)}
    except TimeoutError:
        return {"code": "slow", "detail": ""}
    except (OSError, http.client.HTTPException):
        return {"code": "no_answer", "detail": ""}
    except (ValueError, AttributeError, RecursionError):
        return {"code": "not_this_server", "detail": ""}


def test_plex(url, key) -> dict:
    """The same for Plex, with the names of its libraries: which of them the desk may read is chosen on the page."""
    def ask(path):
        request = urllib.request.Request(judge.web_address(url).rstrip("/") + path, headers={"X-Plex-Token": key, "Accept": "application/json"})
        with urllib.request.build_opener(_Stay).open(request, timeout=wire.TRIAL) as answer:
            return wire.read(wire.whole(answer, wire.TRIAL, 2_000_000))["MediaContainer"]
    try:
        version = str(ask("/identity").get("version", ""))[:20]
        return {"code": "ok", "detail": version.split("-")[0], "libraries": [{"id": str(d["key"]), "name": str(d["title"])[:80], "kind": sections.kind_of(d)} for d in ask("/library/sections").get("Directory", ()) if d.get("type") in apps.Plex.COUNTS]}
    except urllib.error.HTTPError as error:
        return {"code": "key_refused" if error.code in (401, 403) else "redirects" if 300 <= error.code < 400 else "not_this_server", "detail": str(error.code)}
    except TimeoutError:
        return {"code": "slow", "detail": ""}
    except (OSError, http.client.HTTPException):
        return {"code": "no_answer", "detail": ""}
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return {"code": "not_this_server", "detail": ""}


# What somebody asks for is written into the book of the desk, with what came of it. The number in a request that names a
# tool, for those that are about one; what is only a question, or has a book entry of its own (a run), is not among them.
TOOLS = {"give_back": "id", "uninstall": "id", "stop": "id", "configure": "id", "token": "id", "remove": "id", "add": "id", "aside": "tool", "back": "tool", "import": "tool", "held": "tool", "run": "id", "install": "id"}
PLAIN = {"password", "grab", "bring", "want", "unpack", "take", "drop", "hide", "torrent_add", "test_message", "bin_move", "bin_back", "bin_delete"}
LATER = {"run", "install"}   # written down where they are begun, since most of them are begun by the clock


def deed_of(name, given):
    """(how the book calls what is asked for, what the request itself tells of it), or None for what is not written down."""
    def word(key):
        return found[0] if (found := re.match(r"[a-z][a-z0-9_-]{0,40}", str(given.get(key) or ""))) else ""
    if name == "add" and given.get("try"):
        return None
    if name in TOOLS:
        return f"held_{'yes' if given.get('accept') else 'no'}" if name == "held" else name, {"tool": word(TOOLS[name]), **({"act": word("action")} if name == "run" else {})}
    if name in PLAIN:
        return name, {}
    if name == "logout":
        return "logout_all" if given.get("everyone") else "logout", {}
    if name == "decide":
        section = sections.OF.get(str(given.get("key")).partition(":")[0], "") if given.get("what") == "hidden" else "films"
        return "decide_back" if given.get("back") else f"decide_{word('what')}", {"title": str(given.get("title") or ""), "section": section}
    if name == "torrents":
        value = given.get("value")
        return f"torrents_{word('what')}" + ("_files" if given.get("what") == "remove" and isinstance(value, dict) and value.get("files") else ""), {"server": "transmission"}
    if name == "torrent_settings":
        values = given.get("values")
        return "torrent_settings" if "act" not in given else f"torrent_{word('act').replace('-', '_')}", {"server": "transmission", **({"count": len(values)} if isinstance(values, dict) else {})}
    if name == "app":
        return "app", {"server": word("app"), "act": ("switch_on" if given.get("value") else "switch_off") if given.get("act") == "switch" else word("act")}
    if name == "test":
        return "test", {"server": word("server")}
    if name == "threats_trust":
        return "threats_trust" if given.get("on") is True else "threats_trust_back", {}
    if name == "threats_again":
        return "threats_again" if given.get("all") is not True else "threats_again_all", {}
    if name == "copies_decided":
        return f"copies_{word('what') or 'back'}", {}
    if name == "settings":
        servers = [s for s in SERVERS if isinstance(given.get(s), dict)]
        return (("server_set" if given[servers[0]].get("url") else "server_removed"), {"server": servers[0], "title": ", ".join(servers[1:])}) if servers else ("settings", {"parts": sorted(k for k in given if re.fullmatch("[a-z_]{1,30}", k))[:10]})
    return None


def asks(name, answer) -> bool:
    """Whether nothing was done since the page has to ask once more: what it wanted to delete is the only copy of something."""
    return name in ("drop", "torrents") and not answer.get("work") and not answer.get("done") and [k["why"] for k in answer["kept"]] == ["only_copy"]


def outcome(name, answer, called, whose=lambda number: "") -> dict:
    """How something ended that is over with its answer, for the book. `called` gives the name of a torrent, as far as it is
    to be told, and `whose` its section."""
    kept = [{"title": called(k["id"]), "state": "refused", "code": k["why"], "detail": "", "section": whose(k["id"])} for k in (answer["kept"] if name == "torrents" else ())]
    if name == "torrents" and kept:
        return {"state": "part" if answer["done"] else "refused", "code": kept[0]["code"], "rows": kept}
    if name == "torrent_add":
        name, section = called(answer["hash"]), whose(answer["hash"])
        return {**({"title": name} if name else {}), **({"section": section} if section else {}), **({"state": "odd", "code": answer["held"] or "there_already"} if answer["held"] or answer["twice"] else {})}
    if name == "test":
        return {"detail": answer["detail"]} if answer["code"] == "ok" else {"state": "failed", "code": f"test_{answer['code']}", "detail": answer["detail"]}
    if name == "test_message" and not answer["sent"]:
        return {"state": "failed", "code": "message_not_sent"}
    if name == "app":
        return {"state": "odd" if answer["said"] == "some_fail" else "done", "code": answer["said"] if answer["said"] != "begun" else ""}
    if name == "torrent_settings" and answer.get("said") == "closed":
        return {"state": "odd", "code": "port_closed"}
    return {}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 40
    server_version, sys_version = "nas-mediacontrol", ""

    # ---- in and out

    def log_message(self, *args):
        pass   # addresses hold the names of tools and runs; what was done is in the book of the desk

    def _send(self, status, body=b"", kind="application/json; charset=utf-8", more=(), keep="no-store"):
        if not self.body_read and (self.command == "POST" or self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding")):
            self._leave_body()
        body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8", "replace") if not isinstance(body, bytes) else body
        self.send_response(status)
        for name, value in [("Content-Type", kind), ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Content-Security-Policy", POLICY), ("Cross-Origin-Opener-Policy", "same-origin"), ("Cache-Control", keep),
                            *([("Connection", "close")] if self.close_connection else []), *more]:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _length(self) -> int:
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,12}", length) or self.headers.get("Transfer-Encoding"):
            raise Answer(411, "no_length")
        return int(length)

    def _pieces(self, left, seconds):
        """The body as it comes, with one time for all of it, however slowly its pieces arrive."""
        end = time.monotonic() + seconds
        while left:
            self.connection.settimeout(max(0.01, end - time.monotonic()))
            part = self.rfile.read1(min(left, 65536))
            if not part or time.monotonic() > end:
                raise TimeoutError
            left -= len(part)
            yield part
        self.connection.settimeout(self.timeout)

    def _body(self, limit, seconds=30) -> bytes:
        length = self._length()
        if length > limit:
            raise Answer(413, "too_large")
        data = b"".join(self._pieces(length, seconds))
        self.body_read = True
        return data

    def _leave_body(self):
        """Before an answer to a request whose body nobody wanted. A connection that is closed with something unread in
        it can lose the answer as well, so what comes within a few seconds is taken in, and nothing of it is kept."""
        self.close_connection = self.body_read = True
        try:
            for _ in self._pieces(self._length(), 4):
                pass
        except (Answer, OSError):
            pass

    def _handle(self):
        self.body_read, self.told = False, 0
        try:
            if not known_host(self.headers.get("Host"), self.server.desk.settings["names"]):
                self.close_connection = True
                self._send(421, b"NAS MediaControl is opened by the address of its machine, for example http://192.168.1.10:8780. Another name has to be entered in its settings first.\n",
                           "text/plain; charset=utf-8")
                return
            self._route()
        except Answer as answer:
            self._refuse(answer.status, answer.code, answer.detail)
        except Refused as refused:
            self._refuse(409, refused.code, refused.detail)
        except arr.Silent as silent:
            if not self.told and silent.code not in records.AWAY:   # a question that a server answered with an error; that one is out of reach is known by itself
                self.server.desk.records.fault(silent.code, silent.detail, place=f"{self.command} {self.path.split('?')[0][:100]}")
            self._refuse(502, silent.code, silent.detail)
        except addons.Wrong as wrong:
            self._refuse(400, wrong.code, str(wrong))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as error:   # the page gets a sentence, the log of the package the place
            self.close_connection = True
            self.server.trouble(f"{self.command} {self.path.split('?')[0][:100]}: {store.fault(error)}", self.told)
            self._refuse(500, "inside", type(error).__name__)

    def _refuse(self, status, code, detail):
        """An error, with the number under which the book of the desk has it."""
        self._send(status, {"error": code, "detail": detail, **({"log": self.told} if self.told and self.server.desk.records.has(self.told) else {})})

    do_GET = do_POST = _handle

    def _route(self):
        try:
            address = urllib.parse.urlsplit(self.path)
        except ValueError:   # a visitor can write anything there, and it is no fault of the desk
            raise Answer(404, "no_page") from None
        path, query = address.path, dict(urllib.parse.parse_qsl(address.query))
        desk = self.server.desk
        if self.command == "GET":
            if path in FILES:
                name, kind = FILES[path]
                with open(os.path.join(HERE, "static", name), "rb") as f:
                    data = f.read()
                return self._send(200, data.replace(b"<!-- late -->", late(self.headers.get("Accept-Language"))) if path == "/" else data, kind)
            if found := re.fullmatch(r"/art/([A-Za-z0-9_-]+)/([rslv])([0-9]{1,9})/([a-z]+)", path):
                return self._picture(*found.groups())
            if path == "/app.webmanifest":
                return self._send(200, self._manifest(), "application/manifest+json")
            if path == "/runner.sh":
                with open(os.path.join(HERE, "runner.sh"), "rb") as f:
                    return self._send(200, f.read(), "text/x-shellscript; charset=utf-8", [("Content-Disposition", 'attachment; filename="runner.sh"')])
            if found := re.fullmatch(r"/api/words/([a-z-]{2,12})", path):
                if found.group(1) not in available(WORDS):
                    raise Answer(404, "no_page")
                return self._send(200, Words(found.group(1), WORDS).table)
            if found := re.fullmatch(r"/out/([A-Za-z0-9_-]+)/([a-z0-9-]+)/([A-Za-z0-9_.-]+)", path):
                with desk.lock:
                    data = desk.published(*found.groups())
                if data is None:
                    raise Answer(404, "no_page")
                return self._send(200, data, "text/yaml; charset=utf-8")
        if found := re.fullmatch(r"/runner/([a-z0-9-]+)/(hello|output|result|done)", path):
            if self.command != "POST":
                raise Answer(405, "no_page")
            return self._tool(*found.groups(), query)
        if found := re.fullmatch(r"/api/threats/([0-9a-f]{12})", path):
            path, query = "/api/threat", {"key": found.group(1)}
        elif found := re.fullmatch(r"/api/(threats|bin)/(trust|again|move|back|delete)", path):
            path = f"/api/{found.group(1)}-{found.group(2)}"
        elif found := re.fullmatch(r"/api/copies/([0-9a-f]{12}|decided)", path):
            path, query = ("/api/copies-decided", query) if found.group(1) == "decided" else ("/api/copy", {"key": found.group(1)})
        found = re.fullmatch(r"/api/([a-z-]+)", path)
        act = getattr(self, f"{self.command.lower()}_{found.group(1).replace('-', '_')}", None) if found else None
        if not act:
            raise Answer(404, "no_page")
        now, anyone = desk.clock(), (self.command, found.group(1)) in OPEN
        if not anyone and not self.server.access.signed_in(self.headers.get("X-Desk-Session", ""), now):
            raise Answer(401, "sign_in")
        if self.command == "POST":
            given, name = self._given(SMALL if anyone else LARGE if found.group(1) in BIG else USUAL), found.group(1).replace("-", "_")
            return self._send(200, self._recorded(name, act, given, now))
        self._send(200, act(query, now))

    def _recorded(self, name, act, given, now) -> dict:
        """Does what was asked for, and writes down what came of it, whatever that is."""
        about, book = deed_of(name, given), self.server.desk.records
        if not about:
            return act(given, now)
        self.told = n = 0 if name in LATER else book.begin(about[0], **about[1])

        def end(state, code, detail=""):
            if code == "confirm":   # the page asks somebody first
                return book.forget(n) if n else None
            self.told = n or book.begin(about[0], **about[1])
            book.end(self.told, state, code, detail)
        try:
            with book.of(n):
                answer = act(given, now)
        except (Answer, Refused) as error:
            end("refused", error.code, error.detail)
            raise
        except addons.Wrong as error:
            end("refused", error.code, str(error))
            raise
        except arr.Silent as error:
            end(*records.undone(error))
            raise
        except Exception as error:
            end("failed", "inside", type(error).__name__)
            raise
        try:
            if n and asks(name, answer):
                book.forget(n)
            elif n and "work" in answer:
                works, kept = answer["work"], answer.get("kept") or ()
                book.follow(n, works if isinstance(works, list) else [works], [{"title": self.desk.shelf.told(k["server"], k["n"], k["title"]), "state": "refused", "code": k["why"], "detail": k["detail"], "section": sections.OF.get(k["server"], "")} for k in kept])
            elif n and not book.stays(n):
                book.end(n, **outcome(name, answer, self.desk.torrents.called, self.desk.torrents.whose))
        except Exception as error:   # it is done: a fault in writing it down must not make it look as if it was not
            book.end(n)
            self.server.trouble(f"{name}, written down: {type(error).__name__}: {error}", n)
        return answer

    def _given(self, limit) -> dict:
        origin = self.headers.get("Origin")
        try:
            other = origin and urllib.parse.urlsplit(origin).netloc.lower() != self.headers.get("Host", "").lower()
        except ValueError:
            other = True
        if other:
            raise Answer(403, "other_site")
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise Answer(415, "not_json")
        try:
            given = json.loads(self._body(limit).decode("utf-8"))
        except (ValueError, RecursionError):
            raise Answer(400, "not_json") from None
        if not isinstance(given, dict) or not addons.whole(given):
            raise Answer(400, "not_json")
        return given

    def _manifest(self):
        say = Words(self.server.desk.settings["language"], WORDS)
        return {"name": say("name"), "short_name": say("name"), "lang": self.server.desk.settings["language"], "dir": say("dir"), "start_url": "./", "display": "standalone",
                "background_color": "#eef1ef", "theme_color": "#0d5f52",
                "icons": [{"src": f"icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png"} for n in (192, 512)]}

    def _picture(self, word, server, number, kind):
        """A poster as Radarr or Sonarr keeps it, or the picture of a video in Plex. An <img> cannot say who asks, so its
        address holds a word that only the page was told, and the browser keeps the picture."""
        desk = self.server.desk
        if kind not in PICTURES or not secrets.compare_digest(word.encode(), desk.settings["art"].encode()) or not sections.shown(desk, sections.LETTERS[server]):
            raise Answer(404, "no_page")
        try:
            data = desk.apps.picture(number) if server == "v" else desk.shelf.server({"r": "radarr", "s": "sonarr", "l": "lidarr"}[server]).picture(number, PICTURES[kind])
        except (arr.Silent, Refused):
            raise Answer(404, "no_page") from None
        self._send(200, data, "image/jpeg", keep="private, max-age=604800")

    # ---- the tools

    def _tool(self, name, what, query):
        desk = self.server.desk
        with desk.lock:
            self._known_tool(name)
        data = self._body(*((LARGE, 300) if what == "result" else (USUAL, 60)))
        with desk.lock:
            self._known_tool(name)   # it may have been removed while it spoke
            now, run = desk.clock(), query.get("run", "")
            if what == "hello":
                lines = dict(line.split("=", 1) for line in data[:20_000].decode("utf-8", "replace").splitlines() if "=" in line)
                answer = desk.hello(name, lines.get("actions", "").split(), bool(lines.get("fresh")), now)
            elif what == "output":
                answer = desk.output(name, run, int(query["at"]) if re.fullmatch(r"[0-9]{1,15}", query.get("at", "")) else 0, data, now)
            elif what == "result":
                answer = desk.keep_result(name, run, data, now) or ""
            else:
                answer = desk.done(name, run, query.get("exit", ""), now) or ""
        self._send(200, answer.encode("utf-8"), "text/plain; charset=utf-8")

    def _known_tool(self, name):
        desk = self.server.desk
        known = name in desk.tools and desk.tools[name]["kind"] == "container" and desk.own(name)["on"]
        if not known or not secrets.compare_digest(self.headers.get("X-Desk-Tool", "").encode(), desk.token(name).encode()):
            raise Answer(403, "tool_refused")

    # ---- the page; each returns what is sent

    @property
    def desk(self):
        return self.server.desk

    def _language(self, given):
        return given["l"] if given.get("l") in available(WORDS) else self.desk.settings["language"]

    def _name(self, given, key="id"):
        if given.get(key) not in self.desk.tools:
            raise Answer(404, "no_tool")
        return given[key]

    def _here(self):
        return f"http://{self.headers.get('Host')}"

    def get_health(self, given, now):
        return {"ok": True}

    def get_session(self, given, now):
        inside = self.server.access.signed_in(self.headers.get("X-Desk-Session", ""), now)
        return {"set_up": self.server.access.set_up(), "signed_in": inside, **({"art": self.desk.settings["art"], "sections": sections.chosen(self.desk)} if inside else {}),
                "language": self.desk.settings["language"], "languages": {n: Words(n, WORDS)("language_name") for n in available(WORDS)}, "version": __version__}

    def _let_in(self, now) -> dict:
        return {"session": self.server.access.open(now), "art": self.desk.settings["art"], "sections": sections.chosen(self.desk)}

    def post_setup(self, given, now):
        if self.server.access.set_up():
            raise Answer(409, "set_up_already")
        language = given.get("language") if given.get("language") in available(WORDS) else "en"
        try:
            self.server.access.choose(given.get("password"), now)
        except ValueError as error:
            raise Answer(400, str(error)) from None
        with self.desk.lock:
            self.desk.settings["language"] = language
            self.desk.settings["collection_language"] = self.desk.settings["collection_language"] or language
            self.desk.other_art()   # it saves the settings
        self.desk.records.deed("setup")   # only this one is told: whoever comes by could fill the book with those that are refused
        return self._let_in(now)

    def _check(self, password, now, who):
        try:
            return self.server.access.right(password, now, who)
        except PermissionError as wait:
            raise Answer(429, "wait", str(wait)) from None
        except ValueError as error:
            raise Answer(500, str(error)) from None

    def post_login(self, given, now):
        if not self.server.access.set_up():
            raise Answer(409, "not_set_up")
        if not self._check(given.get("password", ""), now, self.client_address[0]):
            self.desk.records.fault("wrong_password", place=self.client_address[0])
            raise Answer(403, "wrong_password")
        self.desk.records.deed("login", place=self.client_address[0])
        return self._let_in(now)

    def post_logout(self, given, now):
        self.server.access.close(self.headers.get("X-Desk-Session", ""), now, bool(given.get("everyone")))
        if given.get("everyone"):
            with self.desk.lock:
                self.desk.other_art()
        return {}

    def post_password(self, given, now):
        if not self._check(given.get("old", ""), now, "signed in"):
            raise Answer(403, "wrong_password")
        try:
            self.server.access.choose(given.get("new"), now)
        except ValueError as error:
            raise Answer(400, str(error)) from None
        with self.desk.lock:
            self.desk.other_art()
        return self._let_in(now)

    def get_home(self, given, now):
        with self.desk.lock:
            return views.home(self.desk, self._language(given), now)

    # ---- the library; its servers are asked outside the lock, since they take their time. A route that is about several
    # sections takes the name of one as `section`, and tells of all that are shown without it

    def _shown(self, server):
        """What belongs to a section that is switched off is not opened by an address that somebody typed either."""
        if not sections.holds(self.desk, server):
            raise Refused("section_off")

    def get_frame(self, given, now):
        self.desk.shelf.refresh(now)
        return rooms.frame(self.desk, now)

    def get_today(self, given, now):
        self.desk.shelf.refresh(now)
        return rooms.today(self.desk, self._language(given), now, given.get("section", ""))

    def post_plan_more(self, given, now):
        """Whoever is done with the plan of the day may have a few more."""
        self.desk.shelf.more_today(rooms.day_of(self.desk, now))
        return {}

    def get_repair(self, given, now):
        return rooms.repair(self.desk, self._language(given), now, given.get("levels", "high").split(","), given.get("aside") == "1", given.get("poor") == "1", given.get("section", ""))

    def get_sagas(self, given, now):
        return rooms.sagas(self.desk, given.get("kind", "one"), now)

    def get_downloads(self, given, now):
        return rooms.downloads(self.desk, now, given.get("site", ""), given.get("section", ""))

    def get_tonight(self, given, now):
        minutes = int(given["minutes"]) if re.fullmatch(r"[0-9]{2,3}", given.get("minutes", "")) else 130
        return rooms.tonight(self.desk, now, minutes, given.get("mood", "any") if given.get("mood") in insights.MOODS else "any", given.get("family") == "1", given.get("unseen") != "0")

    def get_space(self, given, now):
        return rooms.space(self.desk, now, given.get("section", ""))

    def get_origins(self, given, now):
        """What each site brought. No server is asked for it but for its queue, as on the page of the downloads."""
        self.desk.shelf.refresh(now)
        return rooms.origins(self.desk, now, given.get("section", ""))

    def get_copies(self, given, now):
        """What there is more than one copy of. It is only told of: what takes one away is `post_bin_move`."""
        self.desk.shelf.refresh(now)
        return rooms.copies(self.desk, now, given.get("section", ""), given.get("verdict", ""), self._leaf(given))

    def get_copy(self, given, now):
        return rooms.copy(self.desk, str(given.get("key")), now)

    def post_copies_decided(self, given, now):
        if given.get("what") not in ("both", "later", "") or not isinstance(given.get("key"), str):
            raise Answer(400, "not_json")
        return rooms.decide_copy(self.desk, given["key"], given["what"], now)

    def get_bin(self, given, now):
        return rooms.bin_page(self.desk, given.get("section", ""))

    def post_bin_move(self, given, now):
        """Takes one copy out of the library, by what it is a copy of and by its file. It can be put back, so nobody is asked
        once more."""
        if not all(isinstance(given.get(k), str) for k in ("key", "path")):
            raise Answer(400, "not_json")
        return rooms.bin_move(self.desk, given["key"], given["path"], now)

    def post_bin_back(self, given, now):
        return rooms.bin_act(self.desk, "back", self._one(given))

    def post_bin_delete(self, given, now):
        """For good, so it is confirmed, and the size is the one that was spoken of."""
        n = self._one(given)
        if type(given.get("size")) is not int:
            raise Answer(400, "not_json")
        if given.get("confirm") is not True:
            raise Answer(409, "confirm")
        return rooms.bin_act(self.desk, "delete", n, given["size"])

    @staticmethod
    def _one(given) -> str:
        """One of those in the bin, by its number there."""
        if not isinstance(given.get("id"), str) or not re.fullmatch(r"[0-9]{1,9}", given["id"]):
            raise Answer(400, "not_json")
        return given["id"]

    def get_title(self, given, now):
        """All about one film or one series. Its server is asked now, and what it does not answer is named."""
        if not re.fullmatch(r"[0-9]{1,9}", given.get("n", "")) or not re.fullmatch(r"(?:[0-9]{1,4})?", given.get("season", "")):
            raise Answer(400, "not_json")
        return title.page(self.desk, self._language(given), given.get("server", ""), int(given["n"]), now, int(given["season"]) if given.get("season") else None, self._start(given))

    @staticmethod
    def _leaf(given) -> int:
        """The page of a list that is asked for, counted from 0."""
        return int(given["page"]) if re.fullmatch(r"[0-9]{1,6}", given.get("page", "")) else 0

    @staticmethod
    def _start(given) -> int:
        return int(given["start"]) if re.fullmatch(r"[0-9]{1,6}", given.get("start", "")) else 0

    def get_titles(self, given, now):
        self.desk.shelf.refresh(now)
        return rooms.titles(self.desk, now, given.get("section", ""), given.get("words", "")[:200], given.get("sort", "title"), given.get("quality", ""), self._start(given))

    def get_videos(self, given, now):
        return {**self.desk.apps.videos(given.get("library", ""), given.get("words", ""), given.get("sort", "title"), self._start(given)), "hidden": sections.hidden(self.desk)}

    def get_work(self, given, now):
        return {"work": [job for job in self.desk.shelf.jobs() if sections.holds(self.desk, job["server"])]}

    def post_clear(self, given, now):
        """Of one section, or of all that are shown: what was not on the page was not read either."""
        self.desk.shelf.clear(sections.choice(self.desk, str(given.get("section") or "")))
        return {}

    def post_look(self, given, now):
        """Reads the library anew, whatever its age."""
        self.desk.shelf.refresh(now, 0)
        return {}

    def _number(self, given, key):
        if type(given.get(key)) is not int or given[key] < 0:
            raise Answer(400, "not_json")
        return given[key]

    def post_candidates(self, given, now):
        self._shown(str(given.get("server")))
        search, rows = self.desk.shelf.candidates(str(given.get("server")), self._number(given, "of"), str(given.get("file", "")))
        return {"search": search, "rows": rows}

    def post_grab(self, given, now):
        self._shown((self.desk.shelf.found.get(str(given.get("search"))) or {}).get("server"))
        self.desk.shelf.grab(str(given.get("search")), self._number(given, "n"), given.get("confirm") is True)
        return {}

    def post_bring(self, given, now):
        """Takes finished downloads for the films they are said to be. A file that is there is replaced, so it is confirmed,
        and each row names the file that was spoken of: one that came meanwhile is left alone."""
        self._shown("radarr")
        rows = given.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= rooms.LISTED or not all(isinstance(r, dict) and type(r.get("n")) is int and type(r.get("of") or r.get("tmdb")) is int for r in rows):
            raise Answer(400, "not_json")
        for r in rows:
            self._there("radarr", r["n"])
        if given.get("confirm") is not True:
            raise Answer(409, "confirm")
        return {"work": self.desk.shelf.bring([(r["n"], r.get("of"), r.get("tmdb"), r["file"] if type(r.get("file")) is int else 0) for r in rows], now)}

    def post_want(self, given, now):
        self._shown("radarr")
        parts = given.get("parts")
        if not isinstance(parts, list) or not 1 <= len(parts) <= 40 or not all(type(p) is int for p in parts):
            raise Answer(400, "not_json")
        return {"work": self.desk.shelf.want(self._number(given, "saga"), parts, now)}

    def post_recognise(self, given, now):
        self._there("radarr", self._number(given, "n"))
        return {"rows": self.desk.shelf.recognise(given["n"])}

    # ---- what came and is not in the library

    def _there(self, server, n):
        """A download that no page shows is not there: one of a section that is switched off, or one that somebody left out."""
        keeper = self.desk.shelf.keeper
        self._shown(server)
        if keeper and self.desk.settings["veil"] and next((i["download"].upper() for i in self.desk.shelf.rows if (i["server"], i["n"]) == (server, n)), "") in keeper.veiled(self.desk.clock()):
            raise Refused("gone")

    def _row(self, given):
        """The download a request speaks of. In an address a number comes as text."""
        n, series = given.get("n"), given.get("series")
        n, series = (int(x) if isinstance(x, str) and re.fullmatch(r"[0-9]{1,12}", x) else x for x in (n, series))
        if type(n) is not int or series is not None and type(series) is not int:
            raise Answer(400, "not_json")
        server = str(given.get("server"))
        self._there(server, n)
        return server, n, series

    def get_examine(self, given, now):
        server, n, series = self._row(given)
        return stuck.examine(self.desk, server, n, now, **({"series": series} if series else {}))

    def post_unpack(self, given, now):
        server, n, _ = self._row(given)
        return {"work": stuck.unpack(self.desk, server, n, now)}

    def post_who(self, given, now):
        server, n, _ = self._row(given)
        return {"rows": stuck.who(self.desk, server, n, str(given.get("words", ""))[:200])}

    def post_take(self, given, now):
        """Which file is which episode or song, with the files of the library that somebody agreed to give up for them."""
        server, n, series = self._row(given)
        files = given.get("files")
        if not isinstance(files, list) or not 1 <= len(files) <= 500 or not all(isinstance(f, dict) and isinstance(f.get("path"), str) and all(isinstance(f.get(k), list) and all(type(x) is int for x in f[k]) for k in ("ids", "has")) for f in files):
            raise Answer(400, "not_json")
        if given.get("confirm") is not True:
            raise Answer(409, "confirm")
        return {"work": stuck.take(self.desk, server, n, files, now, **({"series": series} if series else {}))}

    def post_drop(self, given, now):
        rows = given.get("rows")
        if not isinstance(rows, list) or not 1 <= len(rows) <= rooms.LISTED or not all(isinstance(r, dict) for r in rows):
            raise Answer(400, "not_json")
        rows = [{"server": server, "n": n} for server, n, *_ in map(self._row, rows)]
        if given.get("confirm") is not True:
            raise Answer(409, "confirm")
        return stuck.drop(self.desk, rows, given.get("block") is True, given.get("again") is True, now, given.get("only") is True)

    # ---- Transmission

    def _kept(self):
        if not self.desk.torrents.ready():
            raise Refused("setup")
        return self.desk.torrents

    def _queue(self, now):
        """Whose a torrent is, the servers that wait for it know best. What they said a minute ago is good enough for that."""
        if any(self.desk.has(s) for s in arr.NAMES):
            self.desk.shelf.queue(now, 60)

    def get_torrents(self, given, now):
        keeper = self.desk.torrents
        if not keeper.ready():
            return {"set": False}
        self._queue(now)
        state, site = given.get("state", ""), given.get("site", "")
        page = keeper.page(now, state="" if state == "all" else state, site=site, label=given.get("label", ""), words=given.get("words", "")[:200], sort=given.get("sort", "added"), back=given.get("back") != "0", start=self._start(given), section=given.get("section", ""))
        return {**page, "set": True, "folders": keeper.folders()}

    def get_pulse(self, given, now):
        ids = given.get("ids", "")
        if not re.fullmatch(r"(?:[0-9]{1,12}(?:,[0-9]{1,12}){0,99})?", ids):
            raise Answer(400, "not_json")
        return self._kept().pulse([int(i) for i in ids.split(",") if i])

    def get_torrent(self, given, now):
        if not re.fullmatch(r"[0-9]{1,12}", given.get("id", "")):
            raise Answer(404, "no_page")
        self._queue(now)
        return self._kept().one(int(given["id"]))

    def post_torrents(self, given, now):
        ids = given.get("ids")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 500 or not all(type(i) is int or isinstance(i, str) and re.fullmatch("[0-9A-Fa-f]{40}", i) for i in ids):
            raise Answer(400, "not_json")
        self._queue(now)
        return self._kept().act(str(given.get("what")), ids, given.get("value"), given.get("confirm") is True, given.get("only") is True)

    def get_threats(self, given, now):
        """Files that are not what somebody waits for, by their names. Nobody is asked anything for it."""
        return self.desk.threats.page(given.get("state") or "open", given.get("level", ""), given.get("section", ""), given.get("site", ""), self._leaf(given))

    def get_threat(self, given, now):
        return self.desk.threats.one(str(given.get("key")), now)

    def post_threats_trust(self, given, now):
        keys = given.get("keys")
        if not isinstance(keys, list) or not 1 <= len(keys) <= threats.CHOSEN or not all(isinstance(k, str) for k in keys) or type(given.get("on")) is not bool:
            raise Answer(400, "not_json")
        return self.desk.threats.trust(keys, given["on"], now)

    def post_threats_again(self, given, now):
        key = given.get("key")
        if (given.get("all") is True) == (isinstance(key, str) and bool(key)):   # exactly one of the two
            raise Answer(400, "not_json")
        return self.desk.threats.again(key or "", now)

    def post_torrent_add(self, given, now):
        return self._kept().add(given, now)

    def get_torrent_settings(self, given, now):
        keeper = self.desk.torrents
        return self._torrent_settings(keeper.session(), now) if keeper.ready() else {"set": False}

    def _torrent_settings(self, session, now):
        with self.desk.lock:
            own = {k: self.desk.settings[k] for k in ("guard", "veil", "share_hours")}
        return {**session, **own, "set": True, "guarded": self.desk.torrents.guarded_sites(now)}

    def post_torrent_settings(self, given, now):
        keeper = self._kept()
        if "act" in given:
            return {"said": keeper.act_session(str(given["act"]))}
        if not isinstance(given.get("values"), dict):
            raise Answer(400, "not_json")
        return self._torrent_settings(keeper.set_session(given["values"]), now)

    # ---- the other programs

    def get_apps(self, given, now):
        return {"apps": self.desk.apps.cards(now)}

    def _app(self, given):
        if str(given.get("app")) not in SERVERS:
            raise Answer(404, "no_page")
        return given["app"]

    def get_board(self, given, now):
        if self._app(given) == "sabnzbd":
            self._queue(now)
        return self.desk.apps.board(self._app(given), now, list=given.get("list", ""), start=self._start(given), words=given.get("words", "")[:200])

    def post_app(self, given, now):
        return self.desk.apps.act(self._app(given), str(given.get("act")), str(given.get("id", "")), given.get("value"), given.get("confirm") is True, str(given.get("list") or "")[:40])

    def post_hide(self, given, now):
        rooms.hide(self.desk, str(given.get("cause")), now, str(given.get("section") or ""))
        return {}

    def post_decide(self, given, now):
        key = str(given.get("key", ""))
        if given.get("what") not in ("fine", "parts", "hidden") or not 1 <= len(key) <= 200:
            raise Answer(400, "not_json")
        self.desk.shelf.decide(given["what"], key, given.get("title", ""), now, bool(given.get("back")))
        return {}

    # ---- projects inside the desk

    def post_install(self, given, now):
        """What ships with the desk was looked at. Anything else is somebody's program, so whoever sets it up says again who they are."""
        name = self._name(given)
        if not self.desk.tools[name]["shipped"] and not self._check(given.get("password", ""), now, "signed in"):
            raise Answer(403, "wrong_password")
        with self.desk.lock:
            return {"run": self.desk.install(name, bool(given.get("newest")), now)["id"]}

    def post_give_back(self, given, now):
        with self.desk.lock:
            self.desk.give_back(self._name(given))
        return {}

    def post_uninstall(self, given, now):
        with self.desk.lock:
            self.desk.uninstall(self._name(given), bool(given.get("everything")))
        return {}

    def get_tool(self, given, now):
        with self.desk.lock:
            return views.tool(self.desk, self._name(given), self._language(given), now, self._here())

    def get_output(self, given, now):
        with self.desk.lock:
            name = self._name(given)
            return views.output(self.desk, name, self.desk.hidden(name))

    def post_run(self, given, now):
        with self.desk.lock:
            name = self._name(given)
            action = next((a for a in self.desk.tools[name]["actions"] if a["id"] == given.get("action")), None)
            if action and action["effect"] == "deletes" and given.get("confirm") != name or action and action["effect"] == "changes" and not given.get("confirm"):
                raise Answer(409, "confirm")
            return {"run": self.desk.ask(name, given.get("action"), "you", now)["id"]}

    def post_stop(self, given, now):
        with self.desk.lock:
            self.desk.stop(self._name(given), now)
        return {}

    def post_configure(self, given, now):
        with self.desk.lock:
            self.desk.configure(self._name(given), now, given.get("on"), given.get("schedule"), given.get("values"), given.get("log"))
        return {}

    def post_token(self, given, now):
        with self.desk.lock:
            self.desk.new_token(self._name(given))
        return {}

    def get_findings(self, given, now):
        with self.desk.lock:
            return views.findings(self.desk, self._language(given), now, given.get("tool", ""), given.get("levels", "high,medium").split(","), given.get("aside") == "1", given.get("section", ""))

    def post_aside(self, given, now):
        days = given.get("days")
        if days is not None and (not isinstance(days, int) or not 1 <= days <= 3650):
            raise Answer(400, "not_json")
        with self.desk.lock:
            return {"before": self.desk.set_aside(self._name(given, "tool"), str(given.get("group")), str(given.get("id")), days, now)}

    def post_back(self, given, now):
        before = given.get("before") or {}
        if not isinstance(before, dict) or not all(until is None or type(until) in (int, float) and math.isfinite(until) for until in before.values()):
            raise Answer(400, "not_json")
        with self.desk.lock:
            self.desk.put_back(self._name(given, "tool"), str(given.get("group")), str(given.get("id")), now, before)
        return {}

    def post_seen(self, given, now):
        with self.desk.lock:
            self.desk.all_seen()
        return {}

    def post_import(self, given, now):
        with self.desk.lock:
            return {"count": self.desk.import_aside(self._name(given, "tool"), given.get("table"), now)}

    def post_held(self, given, now):
        with self.desk.lock:
            self.desk.accept(self._name(given, "tool"), bool(given.get("accept")))
        return {}

    def post_read(self, given, now):
        address = str(given.get("address", ""))
        for name, tool in self.desk.shipped.items():
            if tool.get("home") and address.lower().rstrip("/").removesuffix(".git").endswith(tool["home"].lower().removeprefix("https://")):
                return {"id": name, "here": True}
        return addons.repository(address, languages=[language for language in available(WORDS) if language != "en"])

    def post_add(self, given, now):
        with self.desk.lock:
            name = str(given.get("id", ""))
            if given.get("try"):
                if not addons.number_of(name) or name in self.desk.tools:
                    raise Refused("name_taken")
                description = addons.check(given.get("description"))
                return {"kind": description["kind"], "actions": description["actions"], "published": addons.published(description)}
            self.desk.add(name, given.get("description"))
        return {"id": name}

    def post_remove(self, given, now):
        with self.desk.lock:
            self.desk.remove(self._name(given))
        return {}

    def get_settings(self, given, now):
        rights, shelves, holds = stuck.rights(self.desk, now), rooms.shelves(self.desk), rooms.holds(self.desk)   # they ask the shelf, so not inside the lock
        with self.desk.lock:
            return {**views.settings(self.desk), "rights": rights, "shelves": shelves, "holds": holds}

    def post_settings(self, given, now):
        desk, guard = self.desk, given.get("guard") if isinstance(given.get("guard"), dict) else {}
        guard = {k: guard[k] for k in ("more", "free") if k in guard}   # one that is not named stays as it is
        hours = given.get("share_hours", {})
        if not all(isinstance(sites, list) for sites in guard.values()) or not isinstance(hours, dict):
            raise Answer(400, "not_json")
        if not all(type(n) is int and 0 <= n <= 10_000 for n in hours.values()):
            raise Answer(400, "out_of_range", "0–10000")
        shown = given.get("sections", {})
        if not isinstance(shown, dict) or not all(s in sections.NAMES and type(on) is bool for s, on in shown.items()):
            raise Answer(400, "not_json")
        with desk.lock:
            chosen = {}
            for key in ("language", "collection_language"):
                if given.get(key) in available(WORDS):
                    chosen[key] = given[key]
            if type(given.get("limit")) is int and 50 <= given["limit"] <= 99:
                chosen["limit"] = given["limit"]
            if "share_hours" in given:
                chosen["share_hours"] = {site: n for site, n in ((torrents.site_of(s), n) for s, n in list(hours.items())[:100]) if site and n}
            if isinstance(given.get("veil"), list):
                chosen["veil"] = [str(v).strip()[:300] for v in given["veil"] if str(v).strip()][:50]
            if isinstance(given.get("folders"), list):
                pairs = [[str(x).strip() for x in f] for f in given["folders"][:20] if isinstance(f, list) and len(f) == 2]
                if not all(x.startswith("/") or re.match(r"[A-Za-z]:[\\/]", x) for f in pairs for x in f):
                    raise Answer(400, "folder")
                chosen["folders"] = pairs
            if isinstance(given.get("names"), list):
                names = [str(n).strip().lower() for n in given["names"][:20] if str(n).strip()]
                if any(host_name(n) != n for n in names):
                    raise Answer(400, "host_names")
                chosen["names"] = names
            try:
                if "address" in given:
                    chosen["address"] = judge.web_address(given["address"]).rstrip("/") if given["address"] else ""
                if isinstance(part := given.get("message"), dict):
                    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(part.get("time", ""))):
                        raise ValueError
                    if part.get("on") and not part.get("url"):
                        raise ValueError
                    chosen["message"] = {"on": bool(part.get("on")), "url": judge.web_address(part["url"]) if part.get("url") else "", "time": part["time"]}
            except ValueError:
                raise Answer(400, "address") from None
            known = {site for sites in desk.settings["guard"].values() for site in sites}.union(*(r["sites"] for r in desk.torrents.rows.values()))
            for line in (str(s).strip() for sites in guard.values() for s in sites):   # a name without a dot is one of the own network, or half a name: then only an address or a torrent can tell
                if line and (re.search(r"[\s,;]", line) or not re.fullmatch(r"[a-z0-9_-]+(\.[a-z0-9_-]+)+|[0-9a-f:.]*:[0-9a-f:.]*", site := torrents.site_of(line)) and not (re.fullmatch(r"[a-z0-9_-]+", site) and (site in known or "://" in line))):
                    raise Answer(400, "tracker_odd", line[:100])
            if guard:
                chosen["guard"] = {**desk.settings["guard"], **{k: [torrents.site_of(str(s).strip()) for s in sites if str(s).strip()][:100] for k, sites in guard.items()}}
            for server in SERVERS:   # once nothing of the rest was refused
                if isinstance(part := given.get(server), dict):
                    try:
                        desk.set_server(server, str(part.get("url", "")).strip(), str(part.get("key", "")).strip(), str(part.get("page", "")).strip(), part.get("films") if isinstance(part.get("films"), list) else None, str(part.get("user", "")).strip(), *(part.get(k) if isinstance(part.get(k), list) else None for k in ("more", "videos")))
                    except ValueError:
                        raise Answer(400, "address") from None
            before, chosen["sections"] = sections.chosen(desk), {**sections.chosen(desk), **shown}
            desk.settings.update(chosen)
            turned = [s for s in sections.NAMES if before[s] != chosen["sections"][s]]
            if turned:
                desk.other_art()   # what was told of the pictures of a section that is hidden now opens none of them any more
                desk.records.note(on=[s for s in turned if not before[s]], off=[s for s in turned if before[s]])
                desk.apps.turned()
            if "music" in turned and not before["music"]:   # its numbers were not read until now
                desk.shelf.outdated()
            if guard:
                desk.torrents.seen += 1
            desk.save_settings()
            return {**views.settings(desk), "art": desk.settings["art"]}

    def post_test(self, given, now):
        """The kept key goes only to the address it was kept for."""
        server, url, key, user = given.get("server"), str(given.get("url", "")).strip().rstrip("/"), str(given.get("key", "")).strip(), str(given.get("user") or "").strip()
        if str(server) not in SERVERS:
            raise Answer(400, "not_json")
        if not key and (SERVERS[server] != "login" or user):
            with self.desk.lock:   # both are of one moment
                kept = self.desk.settings["servers"].get(server, {})
                if kept.get("url") != url or kept.get("user", "") != user:
                    raise Answer(409, "key_needed")
                key = self.desk.key(server)
        try:   # whether anything is there at all is known soon; only what is there is given its time
            if re.match(r"https?://[^/]", url):
                wire.reach(url)
        except (OSError, ValueError):
            return {"code": "no_answer", "detail": ""}
        return test_server(server, url, key, user)

    def get_plex_libraries(self, given, now):
        """The names of the libraries, for whoever is about to choose among them."""
        with self.desk.lock:
            about, key = dict(self.desk.settings["servers"].get("plex", {})), self.desk.key("plex")
        found = test_server("plex", about["url"], key) if about.get("url") and key else {}
        return {"libraries": found.get("libraries")}

    def post_test_message(self, given, now):
        url = self.desk.settings["message"]["url"]
        return {"sent": bool(url) and notify.send(url, Words(self.desk.settings["language"], WORDS)("message_test"))}

    # ---- the two books

    def get_log(self, given, now):
        number = {k: int(given[k]) if re.fullmatch(r"[0-9]{1,10}", given.get(k, "")) else 0 for k in ("start", "one", "since")}
        return views.log(self.desk, self._language(given), "faults" if given.get("book") == "faults" else "deeds", state=given.get("state", ""), program=given.get("program", ""), words=given.get("words", "")[:200],
                         most=records.KEPT if given.get("all") == "1" else records.MANY, **number)

    def post_log_seen(self, given, now):
        self.desk.records.looked()
        return {}

    def post_log_clear(self, given, now):
        if given.get("confirm") is not True:
            raise Answer(409, "confirm")
        self.desk.records.clear("faults" if given.get("book") == "faults" else "deeds")
        return {}

    def post_page_fault(self, given, now):
        """What went wrong in the page itself, which nobody would see otherwise."""
        self.desk.records.fault("page", str(given.get("words") or "")[:300], place=str(given.get("place") or "")[:120])
        return {}


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    allow_reuse_address = os.name == "posix"   # on Windows it would let two programs have one port

    def __init__(self, address, desk, access, say=print):
        self.desk, self.access, self.say = desk, access, say
        self.counting, self.guests, self.hour, self.told = threading.Lock(), {}, 0, set()
        desk.shelf.trouble = desk.torrents.trouble = desk.threats.trouble = desk.origins.trouble = desk.copies.trouble = self.trouble
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        who = client_address[0]
        with self.counting:
            full = sum(self.guests.values()) >= CROWD or self.guests.get(who, 0) >= ONE
            if not full:
                self.guests[who] = self.guests.get(who, 0) + 1
        if full:
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:   # no thread was to be had for it
            self._gone(who)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._gone(client_address[0])

    def _gone(self, who):
        with self.counting:
            self.guests[who] -= 1
            if not self.guests[who]:
                del self.guests[who]

    def trouble(self, words, deed=0):
        """Into the book of the desk, and into the log of the package: there each only once an hour and not without end, since
        a visitor can bring them about."""
        words = re.sub(r"[\x00-\x1f]", " ", words)[:400]
        self.desk.records.fault("inside", words, deed=deed)
        with self.counting:
            if self.hour != time.time() // 3600:
                self.hour, self.told = time.time() // 3600, set()
            if words in self.told or len(self.told) >= 50:
                return
            self.told.add(words)
        try:
            self.say(words)
        except OSError:
            pass   # the disk of the log is full: what goes on here has to go on all the same

    def handle_error(self, request, client_address):
        pass   # a visitor who went away in the middle


def beat(desk, stop, say):
    """The clock of the desk, once a second, and in threads of their own the look at the pages of links, at the servers, and at
    the names of what is downloaded and the histories it is written down in."""
    def links():
        while not stop.wait(5 if not desk.up else 300):
            desk.look_at_links()

    def rounds():
        while not stop.wait(30):
            for ask in (desk.torrents.sample, desk.apps.rounds):
                try:
                    ask()
                except Exception as error:   # half a minute later may be better
                    say(store.fault(error))

    def watch():
        while not stop.wait(5):   # it knows itself when it has something to do
            for look in (desk.threats.round, desk.origins.round, desk.copies.round):
                try:
                    look()
                except Exception as error:
                    say(store.fault(error))
    for work in (links, rounds, watch):
        threading.Thread(target=work, daemon=True).start()
    while not stop.wait(1):
        try:
            desk.tick(time.time())
        except Exception as error:   # the next second may be better
            say(store.fault(error))


__all__ = ["Server", "beat", "store", "test_server"]
