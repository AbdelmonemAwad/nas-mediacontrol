# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Who may come in: one password, and a session for each device that gave it."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import threading

from . import store

DAYS = 90
NEAR = (".local", ".lan", ".home", ".internal", ".home.arpa")


def _hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, maxmem=64 * 1024 * 1024)


def host_name(header) -> str:
    """The name in a Host header, without its port and brackets."""
    found = re.fullmatch(r"(\[[0-9a-fA-F:.]+\]|[A-Za-z0-9._-]+)(?::\d{1,5})?", header or "")
    return found.group(1).strip("[]").rstrip(".").lower() if found else ""


def known_host(header, names=()) -> bool:
    """Another site can give its own name the address of this machine and speak through a visitor's browser. Its name
    would stand in the Host header, so only an address, a name of the home network, or one entered in the settings is
    answered."""
    name = host_name(header)
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return bool(name) and ("." not in name or name.endswith(NEAR) or name in [n.lower() for n in names])


class Access:
    """The password's hash in keys/password.json, the sessions' in keys/sessions.json. Without the first file the next
    visitor chooses a password; a file that is there and cannot be read keeps everyone out."""

    def __init__(self, data):
        self.folder = os.path.join(data, "keys")
        self.lock, self.wrong = threading.Lock(), {}

    def _path(self, name):
        return os.path.join(self.folder, name)

    def set_up(self) -> bool:
        return os.path.lexists(self._path("password.json"))

    def choose(self, password, now):
        if not isinstance(password, str) or not 8 <= len(password) <= 200:
            raise ValueError("password_short")
        salt = secrets.token_bytes(16)
        store.write_json(self._path("password.json"), {"salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(_hash(password, salt)).decode()}, private=True)
        store.write_json(self._path("sessions.json"), {}, private=True)

    def right(self, password, now, who="") -> bool:
        """One password at a time, and after three wrong ones a pause that doubles, for whoever gave them: a stranger who
        goes on guessing does not keep the owner out. An hour without a wrong one is a new start."""
        with self.lock:
            self.wrong = {k: v for k, v in self.wrong.items() if now - v["at"] < 3600}
            tries = self.wrong.get(who, {"count": 0, "until": 0})
            if now < tries["until"]:
                raise PermissionError(int(tries["until"] - now) + 1)
            try:
                kept = store.read_json(self._path("password.json"), {})
                good = hmac.compare_digest(_hash(str(password)[:200], base64.b64decode(kept["salt"])), base64.b64decode(kept["hash"]))
            except (store.Damaged, KeyError, TypeError, ValueError):
                raise ValueError("password_damaged") from None
            self.wrong.pop(who, None)
            if not good:
                count = tries["count"] + 1
                self.wrong[who] = {"count": count, "at": now, "until": now + min(300, 2 ** min(count - 2, 20)) if count >= 3 else 0}
            return good

    def _sessions(self, now) -> dict:
        try:
            table = store.read_json(self._path("sessions.json"), {})
            return {k: v for k, v in table.items() if v > now}
        except (store.Damaged, OSError, AttributeError, TypeError):
            return {}   # everybody signs in again, which writes a new one

    def open(self, now) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            table = dict(sorted(self._sessions(now).items(), key=lambda x: x[1])[-49:])
            table[self._mark(token)] = now + DAYS * 86400
            store.write_json(self._path("sessions.json"), table, private=True)
        return token

    @staticmethod
    def _mark(token):
        return hashlib.sha256(token.encode("utf-8", "replace")).hexdigest()

    def signed_in(self, token, now) -> bool:
        if not token or not self.set_up():
            return False
        with self.lock:
            table, mark = self._sessions(now), self._mark(token)
            if mark not in table:
                return False
            if table[mark] < now + (DAYS - 7) * 86400:   # used again: it goes on for as long as it is used
                table[mark] = now + DAYS * 86400
                store.write_json(self._path("sessions.json"), table, private=True)
            return True

    def close(self, token, now, everyone=False):
        with self.lock:
            table = {} if everyone else self._sessions(now)
            table.pop(self._mark(token), None)
            store.write_json(self._path("sessions.json"), table, private=True)
