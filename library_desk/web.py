# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The web side: the page and its files, the requests of the page, and those of the tools. Every request is checked
for the name it was sent to; all but a few need a session, which the page keeps itself and sends in a header, since a
cookie would also go to every other program at the same address."""
from __future__ import annotations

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

from . import __version__, addons, judge, notify, store, views
from .access import host_name, known_host
from .desk import Refused

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = os.path.join(HERE, "i18n")
FILES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"), "/style.css": ("style.css", "text/css; charset=utf-8"),
         "/icon.svg": ("icon.svg", "image/svg+xml"), "/icon-180.png": ("icon-180.png", "image/png"), "/icon-192.png": ("icon-192.png", "image/png"),
         "/icon-512.png": ("icon-512.png", "image/png")}
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; "
          "frame-ancestors 'none'; require-trusted-types-for 'script'; trusted-types 'none'")
OPEN = {("GET", "health"), ("GET", "session"), ("POST", "setup"), ("POST", "login")}
SMALL, USUAL, LARGE = 20_000, 1_000_000, 20_000_000   # what a request may bring, before and after it said who it is
CROWD, ONE = 150, 50   # connections at a time, of all visitors and of one: each takes a thread and an open file


class Answer(Exception):
    """Ends the handling of a request with a status and a code the page has a sentence for."""

    def __init__(self, status, code, detail=""):
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def test_server(server, url, key) -> dict:
    """Whether a Radarr or Sonarr answers there with this key, by a question that reads no library."""
    try:
        request = urllib.request.Request(judge.web_address(url).rstrip("/") + "/api/v3/system/status", headers={"X-Api-Key": key})
        with urllib.request.build_opener(_Stay).open(request, timeout=10) as answer:
            about = json.loads(answer.read(100_000))
        if str(about.get("appName", "")).lower() != server:
            return {"code": "not_this_server", "detail": str(about.get("appName", ""))[:40]}
        return {"code": "ok", "detail": str(about.get("version", ""))[:40]}
    except urllib.error.HTTPError as error:
        return {"code": "key_refused" if error.code in (401, 403) else "redirects" if 300 <= error.code < 400 else "not_this_server", "detail": str(error.code)}
    except (OSError, http.client.HTTPException):
        return {"code": "no_answer", "detail": ""}
    except (ValueError, AttributeError):
        return {"code": "not_this_server", "detail": ""}


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 40
    server_version, sys_version = "library-desk", ""

    # ---- in and out

    def log_message(self, *args):
        pass   # addresses hold the names of tools and runs; what was done is in the journal

    def _send(self, status, body=b"", kind="application/json; charset=utf-8", more=()):
        if not self.body_read and (self.command == "POST" or self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding")):
            self._leave_body()
        body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8") if not isinstance(body, bytes) else body
        self.send_response(status)
        for name, value in [("Content-Type", kind), ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Content-Security-Policy", POLICY), ("Cross-Origin-Opener-Policy", "same-origin"), ("Cache-Control", "no-store"),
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
        self.body_read = False
        try:
            if not known_host(self.headers.get("Host"), self.server.desk.settings["names"]):
                self.close_connection = True
                self._send(421, b"Library Desk is opened by the address of its machine, for example http://192.168.1.10:8780. Another name has to be entered in its settings first.\n",
                           "text/plain; charset=utf-8")
                return
            self._route()
        except Answer as answer:
            self._send(answer.status, {"error": answer.code, "detail": answer.detail})
        except Refused as refused:
            self._send(409, {"error": refused.code, "detail": refused.detail})
        except addons.Wrong as wrong:
            self._send(400, {"error": wrong.code, "detail": str(wrong)})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as error:   # the page gets a sentence, the log of the package the place
            self.close_connection = True
            self.server.trouble(f"{self.command} {self.path.split('?')[0][:100]}: {type(error).__name__}: {error}")
            self._send(500, {"error": "inside", "detail": type(error).__name__})

    do_GET = do_POST = _handle

    def _route(self):
        address = urllib.parse.urlsplit(self.path)
        path, query = address.path, dict(urllib.parse.parse_qsl(address.query))
        desk = self.server.desk
        if self.command == "GET":
            if path in FILES:
                name, kind = FILES[path]
                with open(os.path.join(HERE, "static", name), "rb") as f:
                    return self._send(200, f.read(), kind)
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
        found = re.fullmatch(r"/api/([a-z-]+)", path)
        act = getattr(self, f"{self.command.lower()}_{found.group(1).replace('-', '_')}", None) if found else None
        if not act:
            raise Answer(404, "no_page")
        now, anyone = desk.clock(), (self.command, found.group(1)) in OPEN
        if not anyone and not self.server.access.signed_in(self.headers.get("X-Desk-Session", ""), now):
            raise Answer(401, "sign_in")
        self._send(200, act(self._given(SMALL if anyone else USUAL) if self.command == "POST" else query, now))

    def _given(self, limit) -> dict:
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlsplit(origin).netloc.lower() != self.headers.get("Host", "").lower():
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
        return {"set_up": self.server.access.set_up(), "signed_in": self.server.access.signed_in(self.headers.get("X-Desk-Session", ""), now),
                "language": self.desk.settings["language"], "languages": {n: Words(n, WORDS)("language_name") for n in available(WORDS)}, "version": __version__}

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
            self.desk.save_settings()
            self.desk.journal("password")
        return {"session": self.server.access.open(now)}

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
            self.desk.journal("wrong_password")
            raise Answer(403, "wrong_password")
        self.desk.journal("signed_in")
        return {"session": self.server.access.open(now)}

    def post_logout(self, given, now):
        self.server.access.close(self.headers.get("X-Desk-Session", ""), now, bool(given.get("everyone")))
        return {}

    def post_password(self, given, now):
        if not self._check(given.get("old", ""), now, "signed in"):
            raise Answer(403, "wrong_password")
        try:
            self.server.access.choose(given.get("new"), now)
        except ValueError as error:
            raise Answer(400, str(error)) from None
        self.desk.journal("password")
        return {"session": self.server.access.open(now)}

    def get_home(self, given, now):
        with self.desk.lock:
            return views.home(self.desk, self._language(given), now)

    def get_tool(self, given, now):
        with self.desk.lock:
            return views.tool(self.desk, self._name(given), self._language(given), now, self._here())

    def get_output(self, given, now):
        with self.desk.lock:
            known = [self.desk.key("radarr"), self.desk.key("sonarr"), self.desk.settings["out"]]
            return views.output(self.desk, self._name(given), known)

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
            return views.findings(self.desk, self._language(given), now, given.get("tool", ""), given.get("levels", "high,medium").split(","), given.get("aside") == "1")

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
        return addons.repository(address)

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
        with self.desk.lock:
            return views.settings(self.desk)

    def post_settings(self, given, now):
        desk = self.desk
        with desk.lock:
            for server in ("radarr", "sonarr"):
                if isinstance(part := given.get(server), dict):
                    try:
                        desk.set_server(server, str(part.get("url", "")).strip(), str(part.get("key", "")).strip(), str(part.get("page", "")).strip())
                    except ValueError:
                        raise Answer(400, "address") from None
            for key in ("language", "collection_language"):
                if given.get(key) in available(WORDS):
                    desk.settings[key] = given[key]
            if isinstance(given.get("names"), list):
                names = [str(n).strip().lower() for n in given["names"][:20] if str(n).strip()]
                if any(host_name(n) != n for n in names):
                    raise Answer(400, "host_names")
                desk.settings["names"] = names
            try:
                if "address" in given:
                    desk.settings["address"] = judge.web_address(given["address"]).rstrip("/") if given["address"] else ""
                if isinstance(part := given.get("message"), dict):
                    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(part.get("time", ""))):
                        raise ValueError
                    desk.settings["message"] = {"on": bool(part.get("on")), "url": judge.web_address(part["url"]) if part.get("url") else "", "time": part["time"]}
            except ValueError:
                raise Answer(400, "address") from None
            desk.save_settings()
            desk.journal("settings")
            return views.settings(desk)

    def post_test(self, given, now):
        """The kept key goes only to the address it was kept for."""
        server, url, key = given.get("server"), str(given.get("url", "")).strip().rstrip("/"), str(given.get("key", "")).strip()
        if server not in ("radarr", "sonarr"):
            raise Answer(400, "not_json")
        if not key:
            if self.desk.settings["servers"].get(server, {}).get("url") != url:
                raise Answer(409, "key_needed")
            key = self.desk.key(server)
        return test_server(server, url, key)

    def post_test_message(self, given, now):
        url = self.desk.settings["message"]["url"]
        return {"sent": bool(url) and notify.send(url, Words(self.desk.settings["language"], WORDS)("message_test"))}

    def get_journal(self, given, now):
        return {"rows": views.journal(self.desk)}


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64
    allow_reuse_address = os.name == "posix"   # on Windows it would let two programs have one port

    def __init__(self, address, desk, access, say=print):
        self.desk, self.access, self.say = desk, access, say
        self.counting, self.guests, self.hour, self.told = threading.Lock(), {}, 0, set()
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

    def trouble(self, words):
        """Into the log of the package, each only once an hour and not without end: a visitor can bring them about."""
        words = re.sub(r"[\x00-\x1f]", " ", words)[:400]
        with self.counting:
            if self.hour != time.time() // 3600:
                self.hour, self.told = time.time() // 3600, set()
            if words in self.told or len(self.told) >= 50:
                return
            self.told.add(words)
        self.say(words)

    def handle_error(self, request, client_address):
        pass   # a visitor who went away in the middle


def beat(desk, stop, say):
    """The clock of the desk, once a second, and in a thread of its own the look at the pages of links."""
    def links():
        while not stop.wait(5 if not desk.up else 300):
            desk.look_at_links()
    threading.Thread(target=links, daemon=True).start()
    while not stop.wait(1):
        try:
            desk.tick(time.time())
        except Exception as error:   # the next second may be better
            say(f"{type(error).__name__}: {error}")


__all__ = ["Server", "beat", "store", "test_server"]
