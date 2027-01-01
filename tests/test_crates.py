# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Archives made here byte by byte, as RAR 4, RAR 5 and zip write them, and what the desk makes of whole, broken and
malicious ones. That RAR itself reads them was tried with the real program, which is not here when the tests run."""
import errno
import os
import random
import struct
import tempfile
import time
import tracemalloc
import unittest
import zipfile
import zlib
from collections import namedtuple
from unittest import mock

from mediacontrol import crates

FILM = bytes(random.Random(1).randbytes(5000))
FILES = [("film.mkv", FILM), ("Subs/film.srt", b"words " * 40), ("empty.txt", b"")]


def number(n) -> bytes:
    """A number as RAR 5 writes it."""
    out = b""
    while n > 127:
        out, n = out + bytes([n & 127 | 128]), n >> 7
    return out + bytes([n])


def five(kind, body=b"", data=None, extra=b"", flags=0) -> bytes:
    flags |= bool(extra) | (data is not None) << 1
    head = number(kind) + number(flags) + (number(len(extra)) if extra else b"") + (number(len(data)) if data is not None else b"") + body + extra
    head = number(len(head)) + head
    return struct.pack("<I", zlib.crc32(head)) + head + (data or b"")


def four(kind, flags=0, body=b"", data=b"") -> bytes:
    head = struct.pack("<BHH", kind, flags, 7 + len(body)) + body
    return struct.pack("<H", zlib.crc32(head) & 0xFFFF) + head + data


def file5(name, data, size, crc, before, after, method=0, extra=b"") -> bytes:
    name = name.encode()
    return five(2, number(4) + number(size) + number(32) + struct.pack("<I", crc) + number(method << 7) + number(1) + number(len(name)) + name, data, extra, before << 3 | after << 4)


def file4(name, data, size, crc, before, after, method=0, flags=0, mode=0o100644, large=False) -> bytes:
    name = name if isinstance(name, bytes) else name.replace("/", "\\").encode()
    high = struct.pack("<II", len(data) >> 32, size >> 32) if large else b""
    return four(0x74, 0x8000 | before | after << 1 | flags | (0x100 if large else 0), struct.pack("<IIBIIBBHI", len(data), size & 0xFFFFFFFF, 3, crc, 0x5C210000, 29, 0x30 + method, len(name), mode) + high + name, data)


Way = namedtuple("Way", "marker main file end")
WAYS = {5: Way(crates.RAR5, lambda n, many: five(1, number(many | (n > 0) << 1) + (number(n) if n else b"")), file5, lambda more: five(5, number(more))),
        4: Way(crates.RAR4, lambda n, many: four(0x73, many | 0x100 * (many and not n), b"\0" * 6), file4, lambda more: four(0x7B, 0x4000 | more))}


def both(name) -> bytes:
    """A name of RAR 4 in the letters of an old system, and once more as the difference to it."""
    name = name.replace("/", "\\")
    ways = [0 if ord(c) < 256 else 1 if ord(c) >> 8 == 4 else 2 for c in name]
    out = "".join(c if ord(c) < 128 else "_" for c in name).encode() + b"\0\4"
    for n in range(0, len(name), 4):
        out += bytes([sum(way << 6 - 2 * k for k, way in enumerate(ways[n:n + 4]))]) + b"".join(ord(c).to_bytes(2, "little")[:2 if way == 2 else 1] for c, way in zip(name[n:n + 4], ways[n:]))
    return out


def rar(version, files, size=1 << 40, **how) -> list:
    """The volumes of an archive, each with at most `size` bytes of what is in it."""
    way, volumes, now, room = WAYS[version], [], b"", size
    for name, data in files:
        at, before = 0, False
        while True:
            piece = data[at:at + room]
            at, room = at + len(piece), room - len(piece)
            after = at < len(data)
            now += way.file(name, piece, len(data), zlib.crc32(piece if after else data), before, after, **how)   # a volume has the sum of its piece, and the last one that of the whole
            if not after:
                break
            volumes, now, room, before = volumes + [now], b"", size, True
    volumes.append(now)
    return [way.marker + way.main(n, len(volumes) > 1) + v + way.end(n + 1 < len(volumes)) for n, v in enumerate(volumes)]


def new(n):
    return f"film.part{n + 1:02}.rar"


def old(n):
    return f"film.r{n - 1:02}" if n else "film.rar"


class Folder(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.top = place.name
        self.place = os.path.join(place.name, "download")
        self.target = os.path.join(self.place, crates.UNPACKED)
        os.mkdir(self.place)

    def put(self, name, data):
        path = os.path.join(self.place, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def pack(self, volumes, names=new):
        return [self.put(names(n), data) for n, data in enumerate(volumes)]

    def one(self, folder=None):
        found = crates.look(folder or self.place)
        self.assertEqual(len(found), 1, found)
        return found[0]

    def everything(self):
        return sorted(os.path.relpath(os.path.join(folder, name), self.top) for folder, folders, files in os.walk(self.top) for name in folders + files)

    def refused(self, code, crate=None, **how):
        """It is not unpacked, for this reason, and nothing of the attempt is left."""
        before, crate = self.everything(), crate or self.one()
        with self.assertRaises(crates.Packed) as caught:
            crates.unpack(crate, self.target, **how)
        self.assertEqual((caught.exception.code, self.everything()), (code, before))
        return crate

    def out(self, crate=None, files=FILES, name="film", **how):
        paths = crates.unpack(crate or self.one(), self.target, **how)
        self.assertEqual(paths, [os.path.join(self.target, name, *n.split("/")) for n, _ in files])
        for path, (_, data) in zip(paths, files):
            with open(path, "rb") as f:
                self.assertEqual(f.read(), data)
        self.assertFalse([n for n in self.everything() if n.endswith(".part")])


class Rar(Folder):
    def test_one_volume_and_many_with_both_kinds_of_names(self):
        for version in WAYS:
            for size, names in ((1 << 40, old), (700, new), (700, old), (5000, new), (1, old)):
                with self.subTest(version=version, size=size, names=names.__name__):
                    volumes = rar(version, FILES if size > 1 else [("a", b"xyz")], size)
                    paths = self.pack(volumes, names)
                    crate = self.one()
                    files = FILES if size > 1 else [("a", b"xyz")]
                    self.assertEqual(crate, {"name": names(0), "kind": "rar", "parts": len(volumes), "files": [{"name": n, "size": len(d)} for n, d in files], "size": sum(len(d) for _, d in files),
                                             "stored": True, "whole": True, "locked": False, "first": paths[0]})
                    heard = []
                    self.out(crate, files, told=lambda done, all_: heard.append((done, all_)))
                    self.assertEqual((heard[-1], heard), ((crate["size"], crate["size"]), sorted(heard)))
                    self.assertTrue(crates.away(self.place))
                    for path in paths:
                        os.remove(path)
                    self.assertEqual(os.listdir(self.place), [])

    def test_the_order_of_the_names(self):
        self.assertEqual([crates._place(f"Film.{end}") for end in ("rar", "r00", "R99", "s00", "t07", "part002.rar", "zip", "sfv", "mkv")],
                         [("film", "old", 0), ("film", "old", 1), ("film", "old", 100), ("film", "old", 101), ("film", "old", 208), ("film", "part", 2), ("film", "zip", 0), ("", "", 0), ("", "", 0)])

    def test_a_volume_that_is_missing_or_cut_off(self):
        for version in WAYS:
            volumes = rar(version, FILES, 1000)
            for names in (new, old):
                for gone in range(len(volumes)):
                    with self.subTest(version=version, names=names.__name__, gone=gone):
                        paths = self.pack(volumes, names)
                        os.remove(paths.pop(gone))
                        crate = self.refused("packed_gap")
                        self.assertEqual((crate["whole"], crate["parts"], crate["first"]), (False, len(volumes) - 1, paths[0]))
                        for path in paths:
                            os.remove(path)
            for cut in (40, len(volumes[2]) - 12):
                paths = self.pack(volumes[:2] + [volumes[2][:cut]] + volumes[3:])
                self.assertFalse(self.refused("packed_damaged")["whole"])
                for path in paths:
                    os.remove(path)

    def test_archives_without_a_block_at_the_end(self):
        way = WAYS[4]
        self.pack([v[:-len(way.end(0))] for v in rar(4, FILES, 1000)], old)   # as the first versions wrote them
        self.out()

    def test_folders_are_no_files(self):
        folders = {4: file4("Subs", b"", 0, 0, 0, 0, flags=0xE0, mode=0o40755), 5: five(2, number(1) + number(0) + number(0o40755) + number(0) + number(1) + number(4) + b"Subs")}
        for version, folder in folders.items():
            way = WAYS[version]
            self.pack([way.marker + way.main(0, 0) + b"".join(way.file(n, d, len(d), zlib.crc32(d), 0, 0) for n, d in FILES) + folder + way.end(0)])
            self.assertEqual(len(self.one()["files"]), 3)
            self.out()
            crates.away(self.place)

    def test_a_password_and_what_is_compressed(self):
        for version, code, how in ((5, "packed_tight", {"method": 3}), (4, "packed_tight", {"method": 3}), (4, "packed_locked", {"flags": 4}), (5, "packed_locked", {"extra": number(3) + number(1) + b"\0\0"})):
            for size in (1 << 40, 1000):
                paths = self.pack(rar(version, FILES, size, **how))
                crate = self.refused(code)
                self.assertEqual((crate["stored"], crate["locked"], crate["whole"], len(crate["files"])), (code != "packed_tight", code == "packed_locked", True, 3))
                for path in paths:
                    os.remove(path)
        for data in (crates.RAR5 + five(4, number(0) * 3) + os.urandom(300), crates.RAR4 + four(0x73, 0x80, b"\0" * 6) + os.urandom(300)):   # not even the names can be read
            self.pack([data, data, data])
            crate = self.refused("packed_locked")
            self.assertEqual((crate["parts"], crate["files"], crate["stored"], crate["whole"]), (3, [], True, True))

    def test_what_changed_on_the_way(self):
        for version in WAYS:
            volumes = rar(version, FILES, 1000)
            whole = b"".join(volumes[2:3])
            at = whole.index(FILM[2000:2100])
            self.pack(volumes)
            self.put(new(2), whole[:at] + bytes([whole[at] ^ 1]) + whole[at + 1:])   # in the film
            crate = self.one()
            self.assertTrue(crate["whole"])
            self.refused("packed_damaged", crate)
            self.put(new(2), whole[:at - 30] + bytes([whole[at - 30] ^ 1]) + whole[at - 29:])   # in a header
            self.assertFalse(self.refused("packed_damaged")["whole"])
            self.put(new(2), whole)
            self.put(new(3), volumes[4])   # a volume with the name of another one
            self.refused("packed_gap", crate)
        self.pack(rar(5, [("film.mkv", FILM)]))
        with open(self.put(new(0), b""), "wb") as f:   # one whose sum in the header is another one
            f.write(crates.RAR5 + five(1, number(0)) + file5("film.mkv", FILM, len(FILM), 7, 0, 0) + five(5, number(0)))
        for n in range(1, 10):
            if os.path.exists(os.path.join(self.place, new(n))):
                os.remove(os.path.join(self.place, new(n)))
        self.refused("packed_damaged")

    def test_names_that_lead_out(self):
        for version in WAYS:
            for name in ("../out.mkv", "a/../../out.mkv", "/out.mkv", "C:/out.mkv", "C:out.mkv", "..", ".. /out.mkv", "a/.../out.mkv", "a\nb.mkv", "", "/".join("a" * 40), "\\\\server\\share\\out.mkv"):
                with self.subTest(version=version, name=name[:20]):
                    self.pack(rar(version, [("good.mkv", FILM), (name, b"bad")]))
                    self.refused("packed_damaged")
        for data in (rar(4, [("good.mkv", b"/etc/passwd")], mode=0o120777), rar(5, [("good.mkv", b"")], extra=number(8) + number(5) + number(1) + number(0) + number(3) + b"/tm")):   # links
            self.pack(data)
            self.refused("packed_damaged")
        self.pack(rar(5, [("a/b", b"1"), ("a", b"2")]))
        self.refused("packed_damaged")
        self.pack(rar(5, [("a", b"1"), ("a", b"2")]))
        self.refused("packed_damaged")

    def test_large_sizes_and_names_in_other_letters(self):
        name = "\u0424\u0438\u043b\u044c\u043c \u5929 film.mkv"
        for told in (both(name), both("ab/\u00e9.mkv")):
            self.assertIn(crates._name(told, True), (name, "ab\\\u00e9.mkv"))
        self.assertEqual(crates._name(b"abcd.mkv\0\4" + bytes([0b11_00_11_00, 0x80 | 1, 0xF0, 0x78, 1]), True), "\u0451\u0452\u0453x.mk")   # a run of letters that are the same but for a number, and one of those that are the same
        self.assertEqual(crates._name("F\u00edlm.mkv".encode(), True), "F\u00edlm.mkv")
        self.assertEqual(crates._name(b"abc\0", True), "abc")
        self.pack(rar(4, [(both(name), FILM)], 1000, large=True, flags=0x200))
        self.out(files=[(name, FILM)])


class Zip(Folder):
    def zip(self, files=FILES, how=zipfile.ZIP_STORED, name="film.zip"):
        with zipfile.ZipFile(os.path.join(self.place, name), "w", how) as archive:
            for one, data in files:
                archive.writestr(one, data)
        return os.path.join(self.place, name)

    def test_a_size_that_is_a_lie(self):
        """The one it has in the archive is told as well, when there is far more of it than the archive says."""
        path = os.path.join(self.place, "film.zip")
        with zipfile.ZipFile(path, "w") as box:
            box.writestr("setup.exe", bytes(30_000))
            box.writestr("small.exe", bytes(99))
        with open(path, "rb") as file:
            data = file.read()
        with open(path, "wb") as file:   # in the list at the end, which is the one that is read
            at = data.index(b"PK\1\2")
            file.write(data[:at + 24] + (99).to_bytes(4, "little") + data[at + 28:])
        self.assertEqual([(f["name"], f["size"], f.get("packed")) for f in self.one()["files"]], [("setup.exe", 99, 30_000), ("small.exe", 99, None)])

    def test_what_is_stored_or_deflated_comes_out(self):
        for how in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            path = self.zip(how=how)
            crate = self.one()
            self.assertEqual(crate, {"name": "film.zip", "kind": "zip", "parts": 1, "files": [{"name": n, "size": len(d)} for n, d in FILES], "size": sum(len(d) for _, d in FILES), "stored": True, "whole": True, "locked": False, "first": path})
            self.out(crate)
            self.assertTrue(crates.away(self.place))
        self.zip(how=zipfile.ZIP_LZMA)
        self.assertFalse(self.refused("packed_tight")["stored"])

    def test_a_damaged_locked_or_malicious_one(self):
        path = self.zip()
        with open(path, "rb") as f:
            good = f.read()
        self.put("film.zip", good.replace(FILM[:50], b"x" * 50))
        self.refused("packed_damaged")
        self.put("film.zip", good[:-30])
        self.assertFalse(self.refused("packed_damaged")["whole"])
        self.put("film.zip", good.replace(b"PK\1\2\x14\x03\x14\0\0", b"PK\1\2\x14\x03\x14\0\1").replace(b"PK\1\2\x14\0\x14\0\0", b"PK\1\2\x14\0\x14\0\1"))
        self.assertTrue(self.refused("packed_locked")["locked"])
        for name in ("../out.mkv", "/out.mkv", "C:/out.mkv"):
            self.zip([("good.mkv", FILM), (name, b"bad")])
            self.refused("packed_damaged")
        link = zipfile.ZipInfo("good.mkv")
        link.create_system, link.external_attr = 3, 0o120777 << 16
        self.zip([(link, "/etc/passwd")])
        self.refused("packed_damaged")

    def test_a_table_that_is_said_to_be_huge(self):
        many = 30 * 2**20
        self.put("film.zip", b"\0" * many + struct.pack("<4s4H2LH", b"PK\5\6", 0, 0, 9999, 9999, many, 0, 0))
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        self.assertFalse(self.one()["whole"])
        self.assertLess(tracemalloc.get_traced_memory()[1], 10 * 2**20)


class Around(Folder):
    """What is the same for every archive."""

    def test_where_it_looks(self):
        for name, data in (("CD1/film.rar", rar(4, FILES)[0]), ("CD2/film.rar", rar(5, FILES)[0]), ("CD2/deep/film.rar", rar(5, FILES)[0]), ("other.rar", b"no archive"), ("game.r00", b"something else"), ("film.mkv", FILM), (crates.UNPACKED + "/x.rar", rar(5, FILES)[0])):
            self.put(name, data)
        self.pack(rar(5, FILES, 1000))
        self.put("single.part1.rar", rar(4, FILES)[0])   # each is an archive by itself, whatever the names say
        self.put("single.part2.rar", rar(4, FILES)[0])
        self.assertEqual([(c["name"], c["parts"], c["whole"]) for c in crates.look(self.place)], [("film.part01.rar", 6, True), ("other.rar", 1, False), ("single.part1.rar", 1, True), ("single.part2.rar", 1, True), ("CD1/film.rar", 1, True), ("CD2/film.rar", 1, True)])
        self.assertEqual([c["name"] for c in crates.look(self.place, 0)], ["film.part01.rar", "other.rar", "single.part1.rar", "single.part2.rar"])
        self.assertEqual([(c["name"], c["parts"]) for c in crates.look(os.path.join(self.place, new(3)))], [("film.part01.rar", 6)])   # a file stands for its archive
        for nothing in (os.path.join(self.place, "film.mkv"), os.path.join(self.place, "not", "there"), self.target, os.path.join(self.target, "x.rar")):
            self.assertEqual(crates.look(nothing), [])

    def test_each_time_a_folder_of_its_own(self):
        self.put("CD1/film.rar", rar(4, FILES)[0])
        self.put("CD2/film.rar", rar(5, FILES)[0])
        self.put(crates.UNPACKED + "/film-2/mine.txt", b"was here before")
        one, two = crates.look(self.place)
        self.out(one)
        self.out(two, name="film-3")
        with open(os.path.join(self.target, "film-2", "mine.txt"), "rb") as f:
            self.assertEqual(f.read(), b"was here before")
        self.assertTrue(crates.away(os.path.join(self.target, "film")))   # one of them
        self.assertEqual(sorted(os.listdir(self.target)), ["film-2", "film-3"])
        self.assertTrue(crates.away(self.place))
        self.assertEqual(sorted(os.listdir(self.place)), ["CD1", "CD2"])
        self.assertTrue(crates.away(self.place))

    def test_the_folder_of_what_is_not_done(self):
        self.put("film.part.rar", rar(5, FILES)[0])   # what ends in .part is taken for something that is not done
        seen, crate = set(), self.one()
        self.out(crate, told=lambda done, all_: seen.update(os.listdir(self.target)))
        self.assertEqual(seen, {"_UNPACK_film.part"})   # the servers take no film from a folder that begins like this, and would take half of one from any other

        def mkdir(path, *mode, real=os.mkdir):
            if path.endswith("film-2.part"):   # another one of this name is done just now
                real(os.path.join(self.target, "film-2"))
            real(path, *mode)
        with mock.patch("mediacontrol.crates.os.mkdir", mkdir):
            self.out(crate, name="film-3")
        self.assertEqual(sorted(os.listdir(self.target)), ["film", "film-2", "film-3"])

    def test_nothing_is_left_of_an_attempt_that_ended_early(self):
        self.pack(rar(5, FILES, 1000))
        crate = self.one()
        full = mock.Mock(free=crates.ROOM + crate["size"] - 1)
        with mock.patch("mediacontrol.crates.shutil.disk_usage", return_value=full):
            self.refused("packed_room", crate)
            full.free += 1
            self.out(crate)
            crates.away(self.place)
        for what, code in ((OSError(errno.ENOSPC, "full"), "packed_room"), (PermissionError(errno.EACCES, "no"), "packed_right"), (OSError(errno.EROFS, "no"), "packed_right"), (OSError(errno.EIO, "?"), "packed_damaged")):
            with mock.patch("mediacontrol.crates.os.fsync", side_effect=what):
                self.refused(code, crate)
        asked = []
        self.refused("stopped", crate, stop=lambda: asked.append(1) or len(asked) > 3)
        self.assertEqual(len(asked), 4)
        with self.assertRaises(KeyError):   # and when whoever listens fails
            crates.unpack(crate, self.target, told=lambda done, all_: {}["x"])
        self.assertFalse(os.path.exists(self.target))
        for path in list(self.everything()):
            if path.endswith(".rar"):
                os.remove(os.path.join(self.top, path))
        self.refused("packed_gap", crate)   # it went away meanwhile

    def test_a_link_is_no_folder_of_the_desk(self):
        self.pack(rar(5, FILES))
        self.put("../elsewhere/film/dear.txt", b"dear")
        try:
            os.symlink(os.path.join(self.top, "elsewhere"), self.target, target_is_directory=True)
        except OSError:
            self.skipTest("no right to make a link")
        self.refused("packed_right")
        self.assertFalse(crates.away(self.place))
        self.assertFalse(crates.away(os.path.join(self.target, "film")))
        self.assertTrue(os.path.exists(os.path.join(self.top, "elsewhere", "film", "dear.txt")))

    def test_whatever_is_in_the_file_it_ends_and_stays_inside(self):
        chance, codes, began = random.Random(4), set(), time.monotonic()
        for _ in range(60):
            volumes = [bytearray(v) for v in rar(chance.choice((4, 5)), FILES, chance.choice((1 << 40, 2500)))]
            for _ in range(chance.choice((1, 3, 20))):
                one = chance.choice(volumes)
                at = chance.randrange(chance.choice((60, len(one))))
                one[at:at + 1] = chance.choice((b"\0", b"\xff", b"\x80", b"", b"\xff" * 9, bytes([chance.randrange(256)])))
            for sums in (False, True):   # the second time with headers that are believed
                if sums:
                    volumes = [believed(v) for v in volumes]
                paths = self.pack(volumes)
                for crate in crates.look(self.place):
                    try:
                        crates.unpack(crate, self.target)
                        codes.add("")
                    except crates.Packed as error:
                        codes.add(error.code)
                        self.assertFalse(os.path.exists(self.target))
                    self.assertTrue(crates.away(self.place))
                self.assertEqual(os.listdir(self.top), ["download"])
                for path in paths:
                    os.remove(path)
        self.assertLessEqual({"", "packed_damaged", "packed_gap"}, codes)
        self.assertLess(time.monotonic() - began, 30)


def believed(data) -> bytes:
    """The volume with the right sum in each header that can still be found."""
    data = bytearray(data)
    at = 8 if data[:8] == crates.RAR5 else 7
    while at + 12 < len(data):
        try:
            if data[:8] == crates.RAR5:
                size, start = crates._vint(data, at + 4)
                head = data[at + 4:start + size]
                data[at:at + 4] = struct.pack("<I", zlib.crc32(head))
                flags, now = crates._vint(head, crates._vint(head, start - at - 4)[1])
                at += 4 + len(head) + (crates._vint(head, crates._vint(head, now)[1] if flags & 1 else now)[0] if flags & 2 else 0)
            else:
                flags, size = struct.unpack("<HH", data[at + 3:at + 7])
                data[at:at + 2] = struct.pack("<H", zlib.crc32(data[at + 2:at + size]) & 0xFFFF)
                at += size + (int.from_bytes(data[at + 7:at + 11], "little") if flags & 0x8000 else 0)
                if size < 7:
                    break
        except crates.Short:
            break
    return bytes(data)


if __name__ == "__main__":
    unittest.main()
