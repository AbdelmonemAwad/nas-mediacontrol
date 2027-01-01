# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Films that came in archives. Release groups pack a film into volumes of rar without compressing it, so it can be taken
out by copying: what is read here are the headers of RAR 4 and RAR 5, and never anything that RAR made smaller. An archive
came from anywhere: its names may lead out of the folder, its sizes may be lies and its volumes may be cut off. So it is
unpacked into a folder of its own, which has its name only when every size and every sum was right, and which is the only
thing that is ever taken away again."""
from __future__ import annotations

import contextlib
import errno
import itertools
import os
import re
import shutil
import stat
import struct
import time
import zipfile
import zlib

from .media import Head, Short, opened

UNPACKED = "mediacontrol-unpacked"
UNDONE = "_UNPACK_"   # Radarr, Sonarr and Lidarr look into a waiting download every minute, and take nothing from a folder whose name begins like this
ROOM = 2**30          # that has to stay free on the disk
CHUNK = 2**20
MEMBERS = 5000        # of one archive, and four times as many of all in a folder
FOLDERS = 20          # of a member, one in the other
ENTRIES = 20_000      # of a folder that is looked at
MANY = 1000           # folders in it
TABLE = 4 * 2**20     # of a zip
NEW = re.compile(r"(.+)\.part(\d{1,5})\.rar", re.I)
OLD = re.compile(r"(.+)\.(?:rar|([r-z])(\d\d))", re.I)   # .rar, .r00 to .r99, .s00 and so on
ZIP = re.compile(r"(.+)\.zip", re.I)
RAR4, RAR5 = b"Rar!\x1a\x07\0", b"Rar!\x1a\x07\1\0"
FULL, BARRED = {errno.ENOSPC, errno.EFBIG, getattr(errno, "EDQUOT", errno.ENOSPC)}, {errno.EACCES, errno.EPERM, errno.EROFS}
WRONG = (OSError, ValueError, RuntimeError, EOFError, ArithmeticError, LookupError, struct.error, zlib.error, zipfile.BadZipFile, zipfile.LargeZipFile)   # what zipfile says of a damaged one


class Packed(Exception):
    """An archive that cannot be unpacked. `code` is a word the page has a sentence for, `detail` the volume or the member
    it is about, where there is one."""

    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code, self.detail = code, detail


class Crate:
    """An archive with all its volumes, as their headers tell it."""

    def __init__(self, kind, first, title):
        self.kind, self.first, self.title, self.parts, self.members = kind, first, title, 0, []
        self.whole, self.sound, self.locked, self.barred = True, True, False, False

    def fault(self) -> str:
        """Why it cannot be unpacked, before anything is tried."""
        return "packed_right" if self.barred else "packed_locked" if self.locked else "packed_tight" if any(m["tight"] for m in self.members) else "packed_damaged" if not self.sound else "packed_gap" if not self.whole else ""

    def told(self, root) -> dict:
        return {"name": os.path.relpath(self.first, root).replace("\\", "/").encode("utf-8", "replace").decode("utf-8"), "kind": self.kind, "parts": self.parts, "files": [_member(m) for m in self.members],
                "size": sum(m["size"] for m in self.members), "stored": not any(m["tight"] for m in self.members), "whole": self.whole and self.sound, "locked": self.locked, "first": self.first}

    def add(self, volume):
        """The next volume. A member that was cut goes on in it."""
        self.parts += 1
        self.locked, self.barred, self.sound = self.locked or volume.locked, self.barred or volume.barred, self.sound and volume.sound
        for m in volume.members:
            last = self.members[-1] if self.members else None
            if last and last["after"] and m["before"] and last["name"] == m["name"]:
                last["crc"], last["after"] = m["crc"], m["after"]   # the last volume has the sum of the whole
                last["pieces"] += m["pieces"]
                continue
            if m["before"] or last and last["after"]:   # its beginning is not here, or its end
                self.whole = False
            self.members.append(m)
            self.locked = self.locked or m["locked"]
            if len(self.members) > MEMBERS:
                self.sound = False
                break

    def end(self):
        if self.sound and self.members and self.members[-1]["after"]:
            self.whole = False
        if self.whole and any(m["size"] != sum(p[2] for p in m["pieces"]) for m in self.members if not m["tight"] and not m["locked"]):
            self.sound = False


def _member(m) -> dict:
    """What is told of a member. `packed` is there only when far more bytes lie in the archive than its size says: that is no
    true word then. A few more there are where nothing could be made smaller, or where it has a password."""
    packed = m.get("packed", sum(p[2] for p in m.get("pieces", ())))
    return {"name": m["name"].replace("\\", "/"), "size": m["size"], **({"packed": packed} if packed > m["size"] * 1.01 + 64 else {})}


class Volume:
    def __init__(self, path):
        self.path, self.members, self.more, self.many, self.number = path, [], False, False, None
        self.sound, self.locked, self.barred, self.rar = False, False, False, False
        try:
            file, size = opened(path)
            with file:
                head = Head(file, size, 2**24, 2**12)
                start = head.some(0, 8)
                self.rar = start == RAR5 or start[:7] == RAR4
                if self.rar:
                    (self._new if start == RAR5 else self._old)(head)
                    self.sound = True
        except PermissionError:
            self.barred = self.rar = True
        except (OSError, Short):
            pass

    def _piece(self, head, start, length, name, size, crc, part, before, after, **more):
        """`part` is whether the sum of a member that goes on is that of its piece here."""
        self.members.append({"name": name, "size": size, "crc": crc, "before": before, "after": after, "pieces": [(self.path, start, length, crc if after and part else None)], **more})
        if start + length > head.size or len(self.members) > MEMBERS:   # the volume was cut off
            raise Short

    def _old(self, head):
        """RAR 4: blocks with a sum, a kind, flags and a size of two bytes."""
        at = 7
        while at < head.size:
            check, kind, flags, size = struct.unpack("<HBHH", head.get(at, 7))
            if size < 7 or not 0x72 <= kind <= 0x7B:
                raise Short
            block = head.get(at, size)
            length = _little(block, 7) if flags & 0x8000 else 0
            if kind == 0x73:
                self.many = bool(flags & 1)
                if flags & 0x80:   # everything behind it is encrypted
                    self.locked = True
                    return
            elif kind == 0x7B:
                self.more = bool(flags & 1)
                return
            elif kind in (0x74, 0x7A):
                if size < 32 or kind == 0x74 and not flags & 8 and zlib.crc32(block[2:]) & 0xFFFF != check:
                    raise Short
                large = 8 if flags & 0x100 else 0
                length += _little(block, 32) << 32 if large else 0
                if kind == 0x74 and flags & 0xE0 != 0xE0:   # and not a folder
                    crc, mode = _little(block, 16), _little(block, 28)
                    self._piece(head, at + size, length, _name(block[32 + large:32 + large + _little(block, 26, 2)], flags & 0x200), _little(block, 11) + (_little(block, 36) << 32 if large else 0), crc,
                                block[24] >= 20 and crc != 0xFFFFFFFF, bool(flags & 1), bool(flags & 2), tight=block[25] != 0x30, locked=bool(flags & 4), link=block[15] == 3 and stat.S_ISLNK(mode & 0xFFFF))
            at += size + length
        self.more = bool(self.members and self.members[-1]["after"])   # the oldest have no block at the end

    def _new(self, head):
        """RAR 5: the same with numbers that are as long as they need to be."""
        at = 8
        while at < head.size:
            size, wide = _vint(head.some(at + 4, 3), 0)
            if not 0 < size <= 2**16:
                raise Short
            block = head.get(at + 4, wide + size)
            if zlib.crc32(block) != _little(head.get(at, 4), 0):
                raise Short
            kind, now = _vint(block, wide)
            flags, now = _vint(block, now)
            extra, now = _vint(block, now) if flags & 1 else (0, now)
            length, now = _vint(block, now) if flags & 2 else (0, now)
            at += 4 + len(block)
            if kind == 1:
                about, now = _vint(block, now)
                self.many, self.number = bool(about & 1), _vint(block, now)[0] if about & 2 else 0
            elif kind == 4:
                self.locked = True
                return
            elif kind == 5:
                self.more = bool(_vint(block, now)[0] & 1)
                return
            elif kind == 2:
                self._file(head, at, length, block, now, max(0, len(block) - extra) if extra else len(block), flags)
            at += length
        self.more = bool(self.members and self.members[-1]["after"])

    def _file(self, head, at, length, block, now, extra, flags):
        about, now = _vint(block, now)
        size, now = _vint(block, now)
        now = _vint(block, now)[1] + (4 if about & 2 else 0)
        crc, now = (_little(block, now), now + 4) if about & 4 else (None, now)   # another sum is asked for by hand, and by nobody who packs films
        how, now = _vint(block, now)
        now = _vint(block, now)[1]
        many, now = _vint(block, now)
        if about & 1:
            return
        locked, link = False, False
        while extra < len(block):
            step, extra = _vint(block, extra)
            what = _vint(block, extra)[0]
            locked, link, extra = locked or what == 1, link or what == 5, extra + step
        self._piece(head, at, length, block[now:now + many].decode("utf-8", "replace"), size, crc, True, bool(flags & 8), bool(flags & 16), tight=bool(how >> 7 & 7), locked=locked, link=link)


def _little(data, at, many=4) -> int:
    return int.from_bytes(data[at:at + many], "little")


def _vint(data, at) -> tuple:
    """A number of RAR 5, seven bits in each byte, and where it ends."""
    value = 0
    for n in range(10):
        if at + n >= len(data):
            break
        value |= (data[at + n] & 127) << 7 * n
        if data[at + n] < 128:
            return value, at + n + 1
    raise Short


def _name(data, both) -> str:
    """The name of a member of RAR 4. With `both` it stands there twice: in the letters of the system it was packed on, and
    behind a zero as the difference to it, where two bits say for each letter how it is written."""
    plain, zero, told = data.partition(b"\0")
    if not both or not zero or not told:
        return plain.decode("utf-8", "replace")
    out, high, at, bits, left = [], told[0] << 8, 1, 0, 0
    while at < len(told):
        if not left:
            bits, left, at = told[at], 8, at + 1
            continue
        left -= 2
        way = bits >> left & 3
        if way < 2:
            out.append(told[at] + high * way)
        elif way == 2:
            out.append(_little(told, at, 2))
        else:
            many, add = told[at], None
            if many & 128:
                at += 1
                add = told[at] if at < len(told) else 0
            for old in plain[len(out):len(out) + (many & 127) + 2]:
                out.append(old if add is None else (old + add & 255) + high)
        at += 2 if way == 2 else 1
    return struct.pack(f"<{len(out)}H", *out).decode("utf-16-le", "replace")


# ---- what lies in a folder

def look(folder, depth=1) -> list:
    """The archives in a folder and in the folders in it, or the one that a file belongs to. `size` is that of what is in
    it, `stored` says that it can be taken out here, and `whole` that no volume is missing or damaged."""
    root = folder if os.path.isdir(folder) else os.path.dirname(folder)
    return [crate.told(root) for crate in _crates(folder, depth)]


def _crates(folder, depth=1) -> list:
    if UNPACKED in re.split(r"[/\\]", folder):
        return []
    only, sets, folders = None, {}, [(folder, 0)]
    if not os.path.isdir(folder):
        only, folders = _place(os.path.basename(folder))[:2], [(os.path.dirname(folder), depth)]
    for place, level in folders:
        try:
            with os.scandir(place or ".") as rows:
                rows = sorted(itertools.islice(rows, ENTRIES), key=lambda e: e.name)
        except OSError:
            continue
        for entry in rows:
            title, kind, number = _place(entry.name)
            if kind and only in (None, (title, kind)) and os.path.isfile(entry.path):
                sets.setdefault((place, title, kind), {}).setdefault(number, os.path.join(place, entry.name))
            elif level < depth and len(folders) <= MANY and entry.is_dir(follow_symlinks=False) and entry.name != UNPACKED:
                folders.append((entry.path, level + 1))
    out = []
    for (_, _, kind), rows in sets.items():
        out += [_zip(rows[0])] if kind == "zip" else _rars(rows, 1 if kind == "part" else 0)
        if sum(len(c.members) for c in out) > 4 * MEMBERS:
            break
    return out


def _place(name) -> tuple:
    """(the archive a file belongs to by its name, the kind of its names, the place in it)"""
    if found := NEW.fullmatch(name):
        return found[1].casefold(), "part", int(found[2])
    if found := OLD.fullmatch(name):
        return found[1].casefold(), "old", 1 + (ord(found[2].lower()) - ord("r")) * 100 + int(found[3]) if found[2] else 0
    found = ZIP.fullmatch(name)
    return (found[1].casefold(), "zip", 0) if found else ("", "", 0)


def _rars(rows, start) -> list:
    """The archives among volumes whose names go together: mostly one, and several where each file is one by itself."""
    out, left = [], sorted(rows)
    while left:
        path = rows[left[0]]
        crate, begin = Crate("rar", path, (NEW.fullmatch(os.path.basename(path)) or OLD.fullmatch(os.path.basename(path)))[1]), left[0]
        while left:
            number = left.pop(0)
            volume = Volume(rows[number])
            if number == begin and not volume.rar and not path.lower().endswith(".rar"):   # a name that means something else
                break
            crate.add(volume)
            if volume.many and (volume.number if volume.number is not None else number - start) != number - begin:
                crate.whole = False
            if crate.sound and not volume.more and not volume.locked:
                break
            if not crate.sound or volume.locked or not left or left[0] != number + 1:   # what is left belongs to it all the same
                crate.whole, crate.parts, left = crate.whole and not volume.more, crate.parts + len(left), []
        if crate.parts:
            crate.end()
            out.append(crate)
    return out


class Sips:
    """zipfile reads the table of an archive into the memory at once, however large the archive says that it is."""

    def __init__(self, file):
        self.file, self.seek, self.tell, self.seekable = file, file.seek, file.tell, file.seekable

    def read(self, many=-1) -> bytes:
        data = self.file.read(TABLE + 1 if many is None or many < 0 else many) if (many or 0) <= TABLE else None
        if data is None or len(data) > TABLE:
            raise zipfile.BadZipFile
        return data


@contextlib.contextmanager
def _zipped(path):
    file, _ = opened(path)
    with file, zipfile.ZipFile(Sips(file)) as archive:
        yield archive


def _zip(path) -> Crate:
    crate = Crate("zip", path, ZIP.fullmatch(os.path.basename(path))[1])
    crate.parts = 1
    try:
        with _zipped(path) as archive:
            crate.members = [{"name": i.filename, "size": i.file_size, "packed": i.compress_size, "crc": i.CRC, "tight": i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED), "locked": bool(i.flag_bits & 1), "link": stat.S_ISLNK(i.external_attr >> 16)}
                             for i in archive.infolist() if not i.is_dir()]
        crate.locked, crate.sound = any(m["locked"] for m in crate.members), len(crate.members) <= MEMBERS
    except PermissionError:
        crate.barred = True
    except WRONG:
        crate.sound = False
    return crate


# ---- taking it out

def unpack(crate, target, told=lambda done, all: None, stop=lambda: False) -> list:
    """The files of an archive that `look` found, as paths, in a folder of their own below `target`. `told` hears how many
    bytes are done, and `stop` is asked again and again whether to go on."""
    one = next((c for c in _crates(crate["first"]) if os.path.basename(c.first) == os.path.basename(crate["first"])), None)   # it may have changed since
    fault = one.fault() if one else "packed_gap"
    if fault:
        raise Packed(fault)
    places, size, done, made, part = [_inside(m) for m in one.members], sum(m["size"] for m in one.members), 0, False, ""
    if not places or len(set(places) - {p[:n] for p in places for n in range(1, len(p))}) < len(places):   # nothing in it, two of one name, or a file that is a folder as well
        raise Packed("packed_damaged")
    try:
        if os.path.islink(target):
            raise Packed("packed_right")
        if not os.path.isdir(target):
            os.mkdir(target)
            made = True
        if shutil.disk_usage(target).free < size + ROOM:
            raise Packed("packed_room")
        part, name = _beside(target, one.title)
        with _zipped(one.first) if one.kind == "zip" else contextlib.nullcontext() as archive:
            for member, place in zip(one.members, places):
                path = os.path.join(part, *place)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "xb") as out:
                    here = crc = 0
                    for data in _inflated(archive, member) if archive else _pieces(member):
                        if stop():
                            raise Packed("stopped")
                        here, crc = here + len(data), zlib.crc32(data, crc)
                        if here > member["size"]:
                            break
                        out.write(data)
                        told(done + here, size)
                    out.flush()
                    os.fsync(out.fileno())   # the name of the folder says that all of it is on the disk
                if here != member["size"] or member["crc"] not in (None, crc):
                    raise Packed("packed_damaged", member["name"])
                done += here
        _rename(part, name)
    except BaseException as error:
        if part:
            shutil.rmtree(part, ignore_errors=True)
        if made:
            with contextlib.suppress(OSError):
                os.rmdir(target)
        if isinstance(error, (OSError, zipfile.BadZipFile)):
            code = getattr(error, "errno", None)
            raise Packed("packed_room" if code in FULL else "packed_right" if code in BARRED else "packed_damaged") from None
        raise
    return [os.path.join(name, *place) for place in places]


def _inside(member) -> tuple:
    """The folders and the name of a member. None of them may lead out of the folder it is unpacked into."""
    name = member["name"]
    parts = tuple(p for p in re.split(r"[/\\]", name) if p not in ("", "."))
    if member["link"] or not 0 < len(parts) <= FOLDERS or name[0] in "/\\" or re.match(r"[A-Za-z]:", name) or any(not p.strip(". ") for p in parts) or any(ord(c) < 32 for c in name) or os.name == "nt" and ":" in name:
        raise Packed("packed_damaged", name)
    return parts


def _beside(target, title) -> tuple:
    """A new folder for what is not done yet, and the name it gets in the end."""
    title = title.encode("utf-8", "ignore")[:200].decode("utf-8", "ignore").removesuffix(".part").strip(". ") or "film"
    for n in itertools.count(1):
        name = title if n == 1 else f"{title}-{n}"
        part, name = os.path.join(target, f"{UNDONE}{name}.part"), os.path.join(target, name)
        with contextlib.suppress(FileExistsError):
            os.mkdir(part)   # from here on nobody else gives a folder this name
            if not os.path.lexists(name):
                return part, name
            os.rmdir(part)


def _rename(part, name):
    for wait in (0.05, 0.2, 0.5, None):   # Windows refuses it while another program looks into a new file
        try:
            return os.rename(part, name)
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)


def _pieces(member):
    """A member of a rar, out of one volume after the other."""
    for path, start, left, wished in member["pieces"]:
        crc = 0
        try:
            file, _ = opened(path)
            with file:
                file.seek(start)
                while data := file.read(min(CHUNK, left)):
                    left, crc = left - len(data), zlib.crc32(data, crc)
                    yield data
        except OSError:
            left = -1
        if left or wished not in (None, crc):
            raise Packed("packed_damaged", os.path.basename(path))


def _inflated(archive, member):
    try:
        with archive.open(member["name"]) as file:
            while data := file.read(CHUNK):
                yield data
    except WRONG:
        raise Packed("packed_damaged", member["name"]) from None


def away(folder) -> bool:
    """Takes away what was unpacked, and nothing else: `folder` is the one in which the archives lie, or a folder that was
    made by `unpack`. Whether it is gone."""
    parts = os.path.abspath(folder).split(os.sep)
    if UNPACKED not in parts:
        parts.append(UNPACKED)
    made = [os.sep.join(parts[:n]) for n in range(parts.index(UNPACKED) + 1, len(parts) + 1)]   # from the folder of the desk down to the one that goes
    if not any(map(os.path.islink, made)):
        shutil.rmtree(made[-1], ignore_errors=True)
        if len(made) > 1:
            with contextlib.suppress(OSError):   # another archive may still be in it
                os.rmdir(made[0])
    return not os.path.lexists(made[-1])


__all__ = ["Packed", "ROOM", "UNPACKED", "away", "look", "unpack"]
