# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""How the desk speaks to another server: one address, one way to say who asks, and an answer within a time. What a server
is asked for goes to its own address and nowhere else, and whatever goes wrong becomes one word the page has a sentence for."""
from __future__ import annotations

import http.client
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from library_check.sources import read

LARGEST = 400_000_000   # the list of 20,000 films is 80 of these
USUAL = 60               # what a question is given when nobody says how long
LARGE = 40               # what is given so many seconds or more is no small question, and may be answered slowly
TRIAL = 45               # a test of an address waits so long: a busy program answers a small question late, and is there all the same


def whole(answer, seconds, limit=LARGEST) -> bytes:
    """An answer to its end. The time that is given to a connection counts for each piece of it, and a server that sends a
    little at a time would never be done. One that comes packed is opened on the way, and is no longer than `limit` then."""
    end, parts = time.monotonic() + seconds, []
    packed = zlib.decompressobj(31) if (answer.headers.get("Content-Encoding") or "").lower() == "gzip" else None
    while limit > 0 and (part := answer.read1(min(limit, 2**20))):
        if time.monotonic() > end:
            raise TimeoutError
        if packed:
            try:
                part = packed.decompress(part, limit)
            except zlib.error as error:
                raise http.client.HTTPException("damaged") from error
        parts.append(part)
        limit -= len(part)
    if packed and limit > 0 and not packed.eof:
        raise http.client.HTTPException("cut off")
    return b"".join(parts)


class Silent(Exception):
    """A server that did not do what it was asked. `code` is a word the page has a sentence for. `sent`: an order went out,
    and only the answer to it is missing, so it may well have been carried out."""

    def __init__(self, code, detail="", sent=False):
        super().__init__(code)
        self.code, self.detail, self.sent = code, detail, sent


class Stay(urllib.request.HTTPRedirectHandler):
    """urllib would send the key on to the new address, whatever server that is."""

    def redirect_request(self, *args):
        return None


class Wire:
    """A server at one address. `label` is how it is called in a sentence, `headers` go with every question."""

    def __init__(self, label, url, headers=None, start=""):
        self.label, self.name, self.url, self.headers, self.start = label, label.lower(), url.rstrip("/"), headers or {}, start
        self.heard = lambda server, code="", detail="", seconds=0.0, large=False: None   # who wants to know how it answers

    def open(self, path, body=None, method=None, timeout=None, kind="application/json", data=None, headers=None, order=None):
        """The answer while it comes. `body` is sent as JSON, `data` as it is. `order` says whether this changes anything
        there, for a server that does not tell so by its methods."""
        data = json.dumps(body).encode("utf-8") if body is not None else data
        order = (method or ("GET" if data is None else "POST")) != "GET" if order is None else order
        given, began = {**self.headers, "Accept": kind, **({"Content-Type": "application/json"} if body is not None else {}), **(headers or {})}, time.monotonic()
        try:
            answer = urllib.request.build_opener(Stay).open(urllib.request.Request(self.url + self.start + path, data, given, method=method), timeout=timeout or USUAL)
        except urllib.error.HTTPError as error:
            with error:   # its connection is given back at once
                silent = self.fault(error)
        except TimeoutError:
            silent = Silent("server_slow", self.label, order)
        except (OSError, ValueError, http.client.HTTPException) as error:   # a URLError says that it did not get as far as that
            silent = Silent("server_silent", self.label, order and not isinstance(error, (urllib.error.URLError, ValueError)))
        else:
            self.heard(self.name, seconds=time.monotonic() - began, large=(timeout or 0) >= LARGE and not self.small(body))
            return answer
        self.heard(self.name, silent.code, silent.detail, time.monotonic() - began)
        raise silent

    def small(self, body) -> bool:
        """Whether a question is a small one although it is given much time."""
        return False

    def broke(self, code, order=False) -> Silent:
        """An answer that began and did not come to its end."""
        self.heard(self.name, code, self.label)
        return Silent(code, self.label, order)

    def fault(self, error) -> Silent:
        """What is told of an answer that is an error."""
        if error.code in (401, 403):
            return Silent("key_refused", self.label)
        said = ""
        if error.code in (400, 404, 409, 500):
            try:
                said = spoken(read(whole(error, 5, 20_000)))
            except (OSError, ValueError, RecursionError, http.client.HTTPException):
                pass
        return Silent("server_said", said or str(error.code))

    def ask(self, call, body=None, method=None, timeout=None, order=None, **query):
        """What the server answers, read as JSON."""
        call += "?" + urllib.parse.urlencode(query) if query else ""
        order = (method or ("GET" if body is None else "POST")) != "GET" if order is None else order
        try:
            with self.open(call, body, method, timeout, order=order) as answer:
                data = whole(answer, timeout or USUAL)
            return read(data) if data.strip() else {}
        except TimeoutError:
            raise self.broke("server_slow", order) from None
        except (OSError, http.client.HTTPException):
            raise self.broke("server_silent", order) from None
        except (ValueError, RecursionError):   # something else answers there
            raise Silent("server_silent", self.label) from None


def spoken(answer) -> str:
    """The sentence in an answer that is an error."""
    one = answer[0] if isinstance(answer, list) and answer else answer
    return clean((one or {}).get("errorMessage") or (one or {}).get("message") or "") if isinstance(one, dict) else ""


def reach(url, seconds=10):
    """Whether anything takes a call at an address. A program can be there and need long for its answer; where nothing is
    there, nobody has to wait that long to know."""
    about = urllib.parse.urlsplit(url)
    with socket.create_connection((about.hostname or "", about.port or (443 if about.scheme == "https" else 80)), seconds):
        pass


def clean(text, limit=200) -> str:
    """A sentence of a server without the addresses in it: one can have a key of an account as a part of it, and a magnet
    link has those of its trackers in another writing."""
    return re.sub(r"(?:magnet:|(?:https?|udp|wss?)(?::|%3a)(?:/|%2f){2})\S+", "…", str(text or ""), flags=re.I)[:limit]


__all__ = ["LARGEST", "Silent", "Stay", "TRIAL", "Wire", "clean", "reach", "read", "spoken", "whole"]
