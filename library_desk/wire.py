# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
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
import time
import urllib.error
import urllib.parse
import urllib.request

from library_check.sources import read

LARGEST = 400_000_000   # the list of 20,000 films is 80 of these


def whole(answer, seconds, limit=LARGEST) -> bytes:
    """An answer to its end. The time that is given to a connection counts for each piece of it, and a server that sends a
    little at a time would never be done."""
    end, parts = time.monotonic() + seconds, []
    while limit > 0 and (part := answer.read1(min(limit, 2**20))):
        if time.monotonic() > end:
            raise TimeoutError
        parts.append(part)
        limit -= len(part)
    return b"".join(parts)


class Silent(Exception):
    """A server that did not do what it was asked. `code` is a word the page has a sentence for."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, detail


class Stay(urllib.request.HTTPRedirectHandler):
    """urllib would send the key on to the new address, whatever server that is."""

    def redirect_request(self, *args):
        return None


class Wire:
    """A server at one address. `label` is how it is called in a sentence, `headers` go with every question."""

    def __init__(self, label, url, headers=None, start=""):
        self.label, self.url, self.headers, self.start = label, url.rstrip("/"), headers or {}, start

    def open(self, path, body=None, method=None, timeout=60, kind="application/json", data=None, headers=None):
        """The answer while it comes. `body` is sent as JSON, `data` as it is."""
        data = json.dumps(body).encode("utf-8") if body is not None else data
        given = {**self.headers, "Accept": kind, **({"Content-Type": "application/json"} if body is not None else {}), **(headers or {})}
        try:
            return urllib.request.build_opener(Stay).open(urllib.request.Request(self.url + self.start + path, data, given, method=method), timeout=timeout)
        except urllib.error.HTTPError as error:
            with error:   # its connection is given back at once
                raise self.fault(error) from None
        except TimeoutError:
            raise Silent("server_slow", self.label) from None
        except (OSError, ValueError, http.client.HTTPException):
            raise Silent("server_silent", self.label) from None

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

    def ask(self, call, body=None, method=None, timeout=60, **query):
        """What the server answers, read as JSON."""
        call += "?" + urllib.parse.urlencode(query) if query else ""
        try:
            with self.open(call, body, method, timeout) as answer:
                data = whole(answer, timeout)
            return read(data) if data.strip() else {}
        except TimeoutError:
            raise Silent("server_slow", self.label) from None
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            raise Silent("server_silent", self.label) from None


def spoken(answer) -> str:
    """The sentence in an answer that is an error."""
    one = answer[0] if isinstance(answer, list) and answer else answer
    return clean((one or {}).get("errorMessage") or (one or {}).get("message") or "") if isinstance(one, dict) else ""


def clean(text, limit=200) -> str:
    """A sentence of a server without the addresses in it: one can have a key of an account as a part of it, and a magnet
    link has those of its trackers in another writing."""
    return re.sub(r"(?:magnet:|(?:https?|udp|wss?)(?::|%3a)(?:/|%2f){2})\S+", "…", str(text or ""), flags=re.I)[:limit]


__all__ = ["LARGEST", "Silent", "Stay", "Wire", "clean", "read", "spoken", "whole"]
