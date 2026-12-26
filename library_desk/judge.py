# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What a tool's output and its result file say. Nothing here reads a file or asks the time, and nothing here
trusts what it is given: both come from programs that are not part of this one."""
from __future__ import annotations

import json
import math
import re
from collections import deque
from urllib.parse import urlsplit

LONGEST = 2000
STATES = ("finished", "warnings", "failed", "unfinished", "stopped", "interrupted", "refused", "expired", "lost", "look")
LEVELS = ("high", "medium", "info")
# Whatever follows one of these words up to the end of the value is taken for a secret.
NAMED = re.compile(r"""((?:(?:api|access|plex|auth)[ _-]?)?(?:key|token)|authorization|password|passwd|secret)(["']?\s*[:=]\s*["']?(?:bearer\s+|basic\s+)?)([^\s"'&|,;}]{6,})""", re.I)
BEARER = re.compile(r"(bearer\s+)([A-Za-z0-9._~+/=-]{8,})", re.I)
STAMP = re.compile(r"^\W{0,3}(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)")   # a time at the start of a line, for a tool that names no other way


class Rules:
    """What to look for in the output. A description that ships with the program may use patterns. One that was
    typed in or read from a repository is plain text: a pattern can be made to take for ever, and it would stop
    the whole program while it does."""

    def __init__(self, result: dict, patterns: bool, secrets=()):
        def one(text):
            return re.compile(text if patterns else re.escape(text)) if text else None
        self.started, self.finished, self.failed, self.warning = (one(result.get(k)) for k in ("started", "finished", "failed", "warning"))
        self.facts = [(f["label"], re.compile(f["find"]) if patterns else f["find"]) for f in result.get("facts", ())]
        self.ok_codes, self.secrets = result.get("ok_codes", [0]), secrets
        self.stamp = one(result.get("stamp")) if patterns and result.get("stamp") else STAMP


def _nothing() -> dict:
    return {"started": False, "finished": False, "failed": False, "warnings": 0, "facts": {}, "first": "", "last": "", "rest": ""}


class Reader:
    """Takes the output as it arrives and keeps what it showed, so that a long run is not read again and again. `marks`
    is all of it, with the line that has no end yet, so that another reader can go on from there."""

    def __init__(self, rules: Rules, marks=None):
        self.rules, self.marks = rules, {**_nothing(), **(marks or {})}
        self.rest = self.marks["rest"].encode("latin-1")

    def feed(self, data: bytes):
        *lines, rest = (self.rest + data).split(b"\n")
        self.rest = rest[-4 * LONGEST:]
        for line in lines:
            self._line(line)
        self.marks["rest"] = self.rest.decode("latin-1")

    def end(self):
        if self.rest:
            self._line(self.rest)
            self.rest = b""
        self.marks["rest"] = ""

    @staticmethod
    def _text(raw) -> str:
        """A progress bar writes over itself with carriage returns; what stands there at the end is the line."""
        return raw.rstrip(b"\r").rsplit(b"\r", 1)[-1][:LONGEST].decode("utf-8", "replace")

    def _line(self, raw):
        self._put(self.marks, self._text(raw))

    def _put(self, marks, line):
        rules = self.rules
        marks["started"] = marks["started"] or bool(rules.started and rules.started.search(line))
        marks["finished"] = marks["finished"] or bool(rules.finished and rules.finished.search(line))
        marks["failed"] = marks["failed"] or bool(rules.failed and rules.failed.search(line))
        marks["warnings"] += bool(rules.warning and rules.warning.search(line))
        for label, find in rules.facts:
            if isinstance(find, str):
                _, found, value = line.partition(find)
                value = value.lstrip(" \t:=|").partition("|")[0]
            else:
                found = find.search(line)
                value = found.group(1) if found else ""
            if found and value.strip():
                marks["facts"][label] = blank(value.strip(), rules.secrets)[:80]
        if found := rules.stamp.search(line):
            marks["last"] = found.group(1).replace("T", " ")
            marks["first"] = marks["first"] or marks["last"]


class Log(Reader):
    """A part of a log, given whole, in which several runs may stand one behind the other. `marks` is the last of them:
    from its first line on, when the tool has one, and otherwise from the end of the one before. `ended` holds those
    before it: what each showed, the time in the log at its end, and the place in the file from where the next counts."""

    def __init__(self, rules: Rules, at=0, marks=None):
        super().__init__(rules, marks)
        self.at, self.last, self.ended = at, "", deque(maxlen=30)   # the place in the file, and the last time that stood in the log
        self.end_of, self.since = None, _nothing()   # the first end since the run began, and what came after it

    def feed(self, data: bytes):
        for raw in data.split(b"\n"):
            self._line(raw)
            self.at += len(raw) + 1

    def _line(self, raw):
        line, rules = self._text(raw), self.rules
        if rules.started and rules.started.search(line):
            if self.marks["started"] or self.marks["finished"]:
                self.ended.append({"marks": self.marks, "last": self.end_of["last"] if self.end_of else self.marks["last"], "to": self.at})
            self.marks, self.end_of = _nothing(), None
        elif self.end_of and not rules.started and rules.finished.search(line):   # what came after the first end was the next run
            self.ended.append(self.end_of)
            self.marks, self.end_of = self.since, None
        self._put(self.marks, line)
        self.last = self.marks["last"] or self.last
        if self.end_of:
            self._put(self.since, line)
        elif self.marks["finished"]:
            self.end_of = {"marks": {**self.marks, "facts": dict(self.marks["facts"])}, "last": self.marks["last"], "to": self.at + len(raw) + 1}
            self.since = _nothing()


def outcome(rules: Rules, marks: dict, end) -> str:
    """`end` is the exit code, or a word when the run did not come to one. A tool that says it failed and then ends
    with code 0 has failed: Kometa and ImageMaid both do that."""
    if end in STATES:
        return end
    if marks["failed"] or (end is not None and end not in rules.ok_codes):
        return "failed"
    if rules.finished and not marks["finished"]:
        return "unfinished"
    return "warnings" if marks["warnings"] else "finished"


def blank(text: str, secrets=()) -> str:
    for secret in sorted((s for s in secrets if len(s) >= 6), key=len, reverse=True):
        text = text.replace(secret, "[hidden]")
    return BEARER.sub(r"\1[hidden]", NAMED.sub(r"\1\2[hidden]", text))


def _text(value, limit=600):
    """One text for every language, or one for each."""
    if isinstance(value, dict):
        return {k: _text(v, limit) for k, v in list(value.items())[:20] if re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,8})?", str(k)) and isinstance(v, str)}
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ValueError("a text is not a text")
    return "".join(c for c in str(value) if (c >= " " or c == "\n") and not "\ud800" <= c <= "\udfff")[:limit]


def _code(value, limit=20_000) -> str:
    """A word for programs. It is never cut: for a gap it is the list of the episodes, and half a number is another one."""
    if not isinstance(value, (str, int)) or isinstance(value, bool) or len(str(value)) > limit or re.search(r"[\x00-\x1f\ud800-\udfff]", str(value)):
        raise ValueError("a code is not one")
    return str(value)


def _value(value):
    """A number, or a text. Python writes NaN and Infinity into JSON, and a browser cannot read them there."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not (abs(value) < 10**15 if isinstance(value, int) else math.isfinite(value)):
            raise ValueError("a number is not one")
        return value
    return _text(value, 80)


def in_language(value, language) -> str:
    if isinstance(value, dict):
        return value.get(language) or value.get("en") or next(iter(value.values()), "")
    return str(value)


def web_address(value) -> str:
    """An http or https address without a name or password in it, or ValueError."""
    value = str(value).strip()
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or "@" in parts.netloc or re.search(r"[\s\\<>\"'\x00-\x1f\x7f]", value) or len(value) > 500:
        raise ValueError("not an http or https address")
    parts.port   # raises ValueError when it is not a number
    return value


def server_path(value) -> str:
    if not isinstance(value, str) or len(value) > 300 or not re.fullmatch(r"/(?!/)[^\\@\s\x00-\x1f]*", value):
        raise ValueError("a link has a path that is not one")
    return value


def _link(value):
    if not value:
        return None
    if not isinstance(value, dict):
        raise ValueError("a link is not an object")
    if value.get("server") in ("radarr", "sonarr"):
        return {"server": value["server"], "path": server_path(value.get("path"))}
    return {"url": web_address(value.get("url", ""))}


def result(raw: bytes) -> dict:
    """The findings a tool wrote, with everything unknown left out. ValueError says what is wrong."""
    table = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(table, dict) or table.get("result") != 1:
        raise ValueError('not a result file: "result": 1 is missing')
    rows, facts = table.get("rows", []), table.get("facts", [])
    if not isinstance(rows, list) or not isinstance(facts, list) or len(rows) > 100_000 or len(facts) > 20:
        raise ValueError("rows or facts are not a list, or too long")
    out = []
    for row in rows:
        if not isinstance(row, dict) or row.get("level") not in LEVELS or not isinstance(row.get("notes", []), list):
            raise ValueError("a row is not one")
        group, number = str(row.get("group", "")), str(row.get("id", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", group):
            raise ValueError(f"the group {_text(group, 60)!r}: letters, digits, - and _, at most 40")
        if not re.fullmatch(r"[^\x00-\x1f\ud800-\udfff]{1,120}", number):
            raise ValueError(f"the id {_text(number, 60)!r}: one line of at most 120 letters")
        notes = [{"code": _code(n.get("code", "")), "name": _text(n.get("name", "")), "text": _text(n.get("text", ""))}
                 for n in row.get("notes", [])[:20] if isinstance(n, dict)]
        out.append({"group": group, "id": number, "level": row["level"], "title": _text(row.get("title", ""), 300), "where": _text(row.get("where", ""), 100),
                    "file": _text(row.get("file", ""), 500), "link": _link(row.get("link")), "notes": notes})
    return {"made": _text(table.get("made", ""), 40), "rows": out,
            "facts": [{"code": _code(f.get("code", ""), 40), "label": _text(f.get("label", ""), 80), "value": _value(f.get("value", ""))}
                      for f in facts if isinstance(f, dict)]}


def shrunk(old: dict, new: dict, part=0.2) -> list:
    """The counts that fell by more than a part of themselves. A disk that is not there makes a library look small and
    clean; such a result waits until a person has seen it."""
    before = {f["code"]: f["value"] for f in old.get("facts", ()) if f["code"] and isinstance(f["value"], (int, float))}
    return [{"code": f["code"], "label": f["label"], "was": before[f["code"]], "now": f["value"]} for f in new["facts"]
            if isinstance(f["value"], (int, float)) and before.get(f["code"], 0) >= 10 and f["value"] < before[f["code"]] * (1 - part)]
