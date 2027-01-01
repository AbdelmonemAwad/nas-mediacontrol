# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Files on disk. What is kept has to survive a power cut, a full disk and a hand that edited it badly."""
from __future__ import annotations

import json
import os
import stat
import time
import traceback

FORMAT = 1


class Damaged(Exception):
    """A file whose content cannot be used. It is never taken for one that is missing."""


def write(path, data, private=False):
    """Beside the target, onto the disk, then swapped in: whoever reads it finds the old text or the new one."""
    data = data.encode("utf-8", "replace") if isinstance(data, str) else data   # half a letter in a name would end every writing
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    beside = f"{path}.new"
    if os.path.lexists(beside):
        os.remove(beside)
    handle = os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600 if private else 0o644)
    with os.fdopen(handle, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    for wait in (0.05, 0.2, 0.5, None):   # Windows refuses the swap while another program has the target open
        try:
            os.replace(beside, path)
            break
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)
    if os.name == "posix":
        handle = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(handle)
        except OSError:
            pass   # some file systems have no such thing for a folder
        finally:
            os.close(handle)


def write_json(path, value, private=False):
    write(path, json.dumps(value, ensure_ascii=False, indent=1), private)


def read(path, limit=20_000_000, end=False, start=0) -> bytes:
    """An ordinary file from `start` on, of at most `limit` bytes; with `end` the last `limit` bytes of a longer one. A
    pipe would keep the reader waiting for ever, so the file is opened without waiting and looked at before it is
    read."""
    handle = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(handle, "rb") as f:
        about = os.fstat(f.fileno())
        if not stat.S_ISREG(about.st_mode):
            raise OSError(f"{path}: not an ordinary file")
        if about.st_size - start > limit and not end:
            raise OSError(f"{path}: larger than {limit:,} bytes")
        f.seek(max(start, about.st_size - limit) if end else start)
        return f.read(limit)


def read_json(path, default=None):
    """The value, or `default` when there is no such file. Damaged is a file whose content is wrong. One that cannot be
    opened just now is an OSError: it may be in the best of health, and nobody may put it aside or write over it."""
    try:
        return json.loads(read(path, 100_000_000).decode("utf-8-sig"))
    except FileNotFoundError:
        return default
    except (ValueError, RecursionError) as error:
        raise Damaged(f"{os.path.basename(path)}: {error}") from None


def kept(path, default: dict, notes: list, fits=None) -> dict:
    """A file the program writes for itself. A damaged one is put aside under a dated name, its place is taken by
    `default`, and `notes` gets a line for the first page: starting empty without a word would look like a loss.
    `fits` is given for a file the desk can do without: it looks at what is inside, and one that cannot be opened counts
    as damaged then, so that no such file keeps the desk from its work."""
    try:
        try:
            table = read_json(path, {})
        except OSError as error:
            if not fits:
                raise
            raise Damaged(f"{os.path.basename(path)}: {error}") from None
        if not isinstance(table, dict):
            raise Damaged(f"{os.path.basename(path)}: not an object")
        if table and table.get("format") != FORMAT:
            raise Damaged(f"{os.path.basename(path)}: format {table.get('format')!r}, this version reads {FORMAT}")
        for key, value in default.items():
            if key in table and not isinstance(table[key], type(value)):
                raise Damaged(f"{os.path.basename(path)}: {key} is not what it should be")
        if fits and not fits({**default, **table}):
            raise Damaged(f"{os.path.basename(path)}: what is inside is not what it should be")
    except Damaged as error:
        aside = f"{path}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            os.replace(path, aside)
        except OSError:
            aside = path
        notes.append({"code": "damaged", "file": os.path.basename(aside), "detail": str(error)})
        table = {}
    return {**json.loads(json.dumps(default)), **table, "format": FORMAT}


def here(path, folders) -> str:
    """Where a folder that another program speaks of lies for the desk: one in a container has names of its own."""
    for there, mine in folders:
        if path == there or path.startswith(there.rstrip("/") + "/"):
            return mine.rstrip("/") + path[len(there.rstrip("/")):]
    return path


def fault(error, words=True) -> str:
    """An error nobody expected, with the last place of the desk's own code it came through. `words`: what it says itself may
    be told as well."""
    mine = [f for f in traceback.extract_tb(error.__traceback__) if os.path.basename(os.path.dirname(f.filename)) in ("mediacontrol", "library_check")]
    return type(error).__name__ + (f": {error}" if words else "") + (f" ({os.path.basename(mine[-1].filename)}:{mine[-1].lineno})" if mine else "")
