# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Heads of films made here field by field, as Matroska, MP4 and AVI have them, and what the desk reads in good, damaged
and malicious ones. The reader was held against ffprobe with real films; no such program is here when the tests run."""
import os
import random
import struct
import tempfile
import time
import unittest
from unittest import mock

from mediacontrol import media

UNKNOWN = -1


def el(number, data=b"", wide=8, size=None) -> bytes:
    """A field of Matroska with a size written in `wide` bytes, or one that does not know its size."""
    size = len(data) if size is None else size
    size = (1 << 7 * wide) - 1 if size == UNKNOWN else size
    return number.to_bytes((number.bit_length() + 7) // 8, "big") + (size | 1 << 7 * wide).to_bytes(wide, "big") + data


def box(kind, data=b"", wide=False) -> bytes:
    return struct.pack(">I4sQ", 1, kind, 16 + len(data)) + data if wide else struct.pack(">I4s", 8 + len(data), kind) + data


def chunk(kind, data=b"") -> bytes:
    return struct.pack("<4sI", kind, len(data)) + data + b"\0" * (len(data) & 1)


def light(curve, layers=0, full=False) -> bytes:
    """What lies beside a picture of HEVC with this curve. `full` has every part that may stand in front of it, and there
    can be 2 more layers."""
    bits = []

    def u(n, many):
        bits.append(f"{n:0{many}b}")

    def ue(*numbers):
        bits.extend("0" * ((n + 1).bit_length() - 1) + f"{n + 1:b}" for n in numbers)
    u(layers << 1 | 1, 8)
    u(0, 96)
    if layers:
        u(0b11_01_00_00_00_00_00_00, 16)   # a profile and a level for the first, and a level for the second
        u(0, 88 + 8 + 8)
    ue(0, 3 if full else 1)
    if full:
        u(0, 1)
    ue(3840, 2160)
    u(1, 1)
    ue(0, 0, 0, 4)
    ue(2, 2, 4)
    u(1, 1)
    ue(*[4, 2, 0] * (layers + 1))
    ue(0, 3, 0, 3, 0, 0)
    if full:
        u(3, 2)   # lists of scales, each written out or as another one
        for size in range(4):
            for n in range(2 if size == 3 else 6):
                u(n & 1, 1)
                ue(*[1] * (min(64, 16 << 2 * size) + (size > 1)) if n & 1 else [0])
    else:
        u(0, 1)
    u(3, 2)
    if full:
        u(1, 1)
        u(0x77, 8)
        ue(0, 1)
        u(0, 1)
        ue(3, 2, 1, 0)   # three sets: 2 before and 1 behind, then two that are told by the one before
        u(1, 1)
        ue(0)
        u(1, 1)
        ue(0)
        u(1, 1)
        u(0b11, 2)
        ue(0)
        u(0b1_01_00_1, 6)   # three of its four are used
        u(0b11, 2)
        ue(0)
        u(0b1111, 4)
        u(1, 1)
        ue(1)
        u(5, 9)
    else:
        u(0, 1)
        ue(0)
        u(0, 1)
    u(3, 2)
    u(1, 1)
    if full:
        u(0x1FF << 32 | 0x10001, 41)
        u(3, 2)
    else:
        u(0, 2)
    u(0b1_101_0_1, 6)
    u(9 << 16 | curve << 8 | 9, 24)
    text = "".join(bits) + "1"
    data = int(text.ljust(-(-len(text) // 8) * 8, "0"), 2).to_bytes(-(-len(text) // 8), "big")
    out = b""
    for byte in data:   # three zeros in a row never stand in a stream
        out += b"\3" * (out[-2:] == b"\0\0" and byte < 4) + bytes([byte])
    return b"\1" + b"\0" * 21 + b"\2" + b"\x20\0\1\0\2\x40\1" + b"\x21\0\1" + struct.pack(">H", len(out) + 2) + b"\x42\1" + out


class Case(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.place = place.name

    def put(self, data, name="film.mkv"):
        path = os.path.join(self.place, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def of(self, data, name="film.mkv"):
        return media.facts(self.put(data, name))


EBML = el(0x1A45DFA3, el(0x4282, b"matroska"))
SEGMENT, INFO, TRACKS, ENTRY, CLUSTER, VOID = 0x18538067, 0x1549A966, 0x1654AE6B, 0xAE, 0x1F43B675, 0xEC
LENGTH = el(INFO, el(0x2AD7B1, (1_000_000).to_bytes(3, "big")) + el(0x4489, struct.pack(">d", 7_530_000.0)))   # 125.5 minutes


def film(codec=b"V_MPEGH/ISO/HEVC", *more, wide=3840, high=2160, **how):
    return el(ENTRY, el(0x83, b"\1") + el(0x86, codec) + b"".join(more) + el(0xE0, el(0xB0, wide.to_bytes(2, "big")) + el(0xBA, high.to_bytes(2, "big")) + how.get("inside", b"")))


def track(kind, codec, *more, channels=0):
    return el(ENTRY, el(0x83, bytes([kind])) + el(0x86, codec) + b"".join(more) + (el(0xE1, el(0x9F, bytes([channels]))) if channels else b""))


def mkv(*tracks, info=LENGTH):
    return EBML + el(SEGMENT, info + el(TRACKS, b"".join(tracks)) + el(CLUSTER, b"\0" * 99))


class Matroska(Case):
    def test_what_is_in_it(self):
        found = self.of(mkv(film(b"V_MPEG4/ISO/AVC", wide=1920, high=1080), track(2, b"A_EAC3", channels=6), track(2, b"A_DTS", el(0x22B59C, b"fre"), el(0x22B59D, b"ar-EG"), el(0x536E, "Stéréo\n of https://example.org/key".encode()), channels=8),
                            track(17, b"S_TEXT/UTF8", el(0x22B59C, b"und"), el(0x55AA, b"\1")), track(17, b"S_HDMV/PGS", el(0x22B59C, b"ger\0")), track(3, b"complex"), track(16, b"logo")))
        self.assertEqual(found, {"kind": "mkv", "real": True, "minutes": 125.5, "width": 1920, "height": 1080, "video": "h264", "hdr": "",
                                 "sound": [{"language": "eng", "codec": "eac3", "channels": 6, "name": ""}, {"language": "ar-eg", "codec": "dts", "channels": 8, "name": "Stéréo of …"}],
                                 "texts": [{"language": "und", "codec": "srt", "forced": True}, {"language": "ger", "codec": "pgs", "forced": False}]})
        self.assertEqual([media.language(s["language"]) for s in found["sound"] + found["texts"]], ["English", "Arabic", "", "German"])

    def test_sizes_of_every_length_and_of_none(self):
        info, entry = el(0x4489, struct.pack(">f", 60_000.0), 1), el(0x83, b"\1", 2) + el(0x86, b"V_AV1", 3) + el(0xE0, el(0xB0, b"\x07\x80", 1), 4)
        for wide in range(1, 9):
            data = EBML + el(VOID, b"\0" * 5, wide) + el(SEGMENT, size=UNKNOWN, wide=wide) + el(0xBF, b"sums", wide) + el(VOID, b"\0" * 100, wide) if wide > 1 else EBML + el(SEGMENT, size=UNKNOWN, wide=1)
            sized = data + el(INFO, info, max(wide, 2)) + el(TRACKS, el(ENTRY, entry, max(wide, 2)), max(wide, 2)) + el(CLUSTER, size=UNKNOWN)
            endless = data + el(INFO, info, wide, UNKNOWN) + el(TRACKS, el(ENTRY, entry, wide, UNKNOWN) + el(ENTRY, el(0x83, b"\2"), wide, UNKNOWN), wide, UNKNOWN) + el(CLUSTER, size=UNKNOWN)
            for data, sounds in ((sized, 0), (endless, 1)):
                found = self.of(data)
                self.assertEqual((found["minutes"], found["video"], found["width"], len(found["sound"])), (1.0, "av1", 1920, sounds), wide)

    def test_the_film_itself_is_not_read(self):
        found = self.of(EBML + el(SEGMENT, LENGTH + el(CLUSTER, b"\0" * 9) + el(TRACKS, film())))
        self.assertEqual((found["minutes"], found["video"]), (125.5, ""))
        tracks = el(TRACKS, film())
        found = self.of(EBML + el(SEGMENT, tracks + el(0x1941A469, b"x" * 9_000_000) + LENGTH))   # and what is large is stepped over
        self.assertEqual((found["minutes"], found["video"]), (125.5, "hevc"))

    def test_the_light(self):
        def colour(curve):
            return el(0x55B0, el(0x55BA, bytes([curve])))
        dolby = el(0x41E4, el(0x41E7, b"dvcC") + el(0x41ED, b"x" * 24)) + el(0x41E4, el(0x41E7, b"\4"))
        for data, wished in ((film(inside=colour(16)), "hdr10"), (film(inside=colour(18)), "hlg"), (film(inside=colour(1)), ""), (film(), ""), (film(b"V_MPEGH/ISO/HEVC", dolby, inside=colour(16)), "dv"), (film(b"V_AV1", inside=colour(16)), "hdr10"),
                             (film(b"V_MPEGH/ISO/HEVC", el(0x63A2, light(16))), "hdr10"), (film(b"V_MPEGH/ISO/HEVC", el(0x63A2, light(18, 2, True))), "hlg"), (film(b"V_MPEGH/ISO/HEVC", el(0x63A2, light(1, 0, True))), ""),
                             (film(b"V_MPEGH/ISO/HEVC", el(0x63A2, light(16, 2)[:60])), "")):
            self.assertEqual(self.of(mkv(data))["hdr"], wished)

    def test_codecs_with_a_name_from_elsewhere(self):
        picture, sound = b"\0" * 16 + b"XVID" + b"\0" * 20, struct.pack("<HH", 0x2000, 6)
        found = self.of(mkv(film(b"V_MS/VFW/FOURCC", el(0x63A2, picture)), track(2, b"A_MS/ACM", el(0x63A2, sound)), track(2, b"A_MPEG/L3"), track(2, b"A_FLAC"), track(2, b"A_\xff<b>/x")))
        self.assertEqual((found["video"], [s["codec"] for s in found["sound"]], found["sound"][1]["channels"]), ("mpeg4", ["ac3", "mp3", "flac", "b"], 1))


def header(kind, scale, length, more=b"", version=0) -> bytes:
    return box(kind, bytes([version, 0, 0, 0]) + (struct.pack(">QQIQ", 0, 0, scale, length) if version else struct.pack(">IIII", 0, 0, scale, length)) + more)


def trak(handler, entry, tongue="eng", more=b"", version=0) -> bytes:
    code = tongue if isinstance(tongue, int) else sum(ord(c) - 96 << n for c, n in zip(tongue, (10, 5, 0)))
    table = box(b"stbl", box(b"stsd", struct.pack(">II", 0, 1) + entry) + box(b"stts", b"\0" * 9000) + box(b"co64", b"\0" * 90_000))
    return box(b"trak", box(b"tkhd", b"\0" * 84) + box(b"mdia", header(b"mdhd", 48000, 48000 * 90, struct.pack(">HH", code, 0), version) + box(b"hdlr", b"\0" * 8 + handler + b"\0" * 13) + box(b"minf", box(b"hdlr", b"\0" * 8 + b"url ") + table)) + more)


def seen(letters, wide=1920, high=1080, inside=b"") -> bytes:
    return box(letters, b"\0" * 6 + b"\0\1" + b"\0" * 16 + struct.pack(">HH", wide, high) + b"\0" * 50 + inside)


def heard(letters, channels=2, inside=b"", version=0) -> bytes:
    return box(letters, b"\0" * 6 + b"\0\1" + struct.pack(">HHI", version, 0, 0) + struct.pack(">HHII", channels, 16, 0, 48000 << 16) + b"\0" * (16 if version else 0) + inside)


def aac(what, setup) -> bytes:
    inner = b"\5\x80\x80\x80" + bytes([len(setup)]) + setup
    middle = b"\4" + bytes([13 + len(inner)]) + bytes([what]) + b"\0" * 12 + inner
    return box(b"esds", b"\0" * 4 + b"\3" + bytes([3 + len(middle)]) + b"\0\1\0" + middle)


def mp4(*tracks, length=90 * 1000, version=0, more=b""):
    return box(b"moov", header(b"mvhd", 1000, length, b"\0" * 80, version) + b"".join(tracks) + more)


class Mp4(Case):
    START = box(b"ftyp", b"isom\0\0\0\0")

    def test_what_is_in_it_wherever_its_table_lies(self):
        table = mp4(trak(b"vide", seen(b"avc1")), trak(b"soun", heard(b"mp4a", inside=aac(0x40, b"\x11\xb0"))), trak(b"soun", heard(b"ac-3", inside=box(b"dac3", bytes([0x10, 0x3D, 0xE0]))), "ara", box(b"udta", box(b"name", b"Second"))),
                    trak(b"soun", heard(b"ec-3", inside=box(b"dec3", b"\x0c\0\x20\x0f\2")), "fre"), trak(b"soun", heard(b"dtsc"), 0x7FFF), trak(b"soun", heard(b"alac", 6), 12), trak(b"sbtl", box(b"tx3g", b"\0" * 7 + b"\1\xc0" + b"\0" * 30), "spa"),
                    trak(b"sbtl", box(b"tx3g", b"\0" * 40), more=box(b"udta", box(b"kind", b"\0" * 4 + b"urn\0forced-subtitle\0"))), trak(b"text", box(b"text", b"\0" * 40)), more=box(b"udta", box(b"name", b"The film") + b"\0" * 4))
        for data in (self.START + table + box(b"mdat", b"\0" * 999), self.START + box(b"free") + box(b"mdat", b"\0" * 999, wide=True) + table, self.START + box(b"mdat", b"\0" * 9_000_000) + table):
            found = self.of(data, "film.mp4")
            self.assertEqual(found, {"kind": "mp4", "real": True, "minutes": 1.5, "width": 1920, "height": 1080, "video": "h264", "hdr": "",
                                     "sound": [{"language": "eng", "codec": "aac", "channels": 6, "name": ""}, {"language": "ara", "codec": "ac3", "channels": 6, "name": "Second"}, {"language": "fre", "codec": "eac3", "channels": 8, "name": ""},
                                               {"language": "und", "codec": "dts", "channels": 0, "name": ""}, {"language": "ar", "codec": "alac", "channels": 6, "name": ""}],
                                     "texts": [{"language": "spa", "codec": "srt", "forced": True}, {"language": "eng", "codec": "srt", "forced": True}]})

    def test_headers_of_the_other_kind(self):
        found = self.of(self.START + mp4(trak(b"vide", seen(b"mp4v", inside=aac(0x61, b""))), trak(b"soun", heard(b"mp4a", 2, box(b"wave", box(b"frma", b"mp4a") + aac(0x6B, b"")), version=1), "deu", version=1), trak(b"soun", heard(b"sowt"), more=box(b"udta") + box(b"elng", b"\0" * 4 + b"pt-BR\0")),
                                         version=1), "film.mov")
        self.assertEqual((found["minutes"], found["video"], found["sound"]), (1.5, "mpeg2", [{"language": "deu", "codec": "mp3", "channels": 2, "name": ""}, {"language": "pt-br", "codec": "pcm", "channels": 2, "name": ""}]))
        for length, more, wished in ((0, box(b"mvex", box(b"mehd", b"\0" * 4 + struct.pack(">I", 120_000))), 2.0), (0, box(b"mvex", box(b"mehd", b"\1" + b"\0" * 3 + struct.pack(">Q", 120_000))), 2.0), (2**32 - 1, b"", 1.5)):
            self.assertEqual(self.of(self.START + mp4(trak(b"vide", seen(b"avc1")), length=length, more=more) + box(b"moof", b"x"), "film.mp4")["minutes"], wished)

    def test_the_light(self):
        def colour(curve):
            return box(b"colr", b"nclx" + struct.pack(">HHHB", 9, curve, 9, 0))
        for entry, wished in ((seen(b"hvc1", inside=box(b"hvcC", light(16, 2, True))), ("hevc", "hdr10")), (seen(b"hev1", inside=colour(18)), ("hevc", "hlg")), (seen(b"hvc1", inside=box(b"dvvC", b"x" * 24) + colour(16)), ("hevc", "dv")), (seen(b"dvh1"), ("hevc", "dv")),
                              (seen(b"av01", inside=colour(16)), ("av1", "hdr10")), (seen(b"hvc1"), ("hevc", ""))):
            found = self.of(self.START + mp4(trak(b"vide", box(b"jpeg", b"\0" * 24 + b"\xff\xff\xff\xff" + b"\0" * 50)), trak(b"vide", entry)), "film.mp4")   # a cover comes first
            self.assertEqual((found["video"], found["hdr"], found["width"]), (*wished, 1920))

    def test_a_cover_larger_than_the_film(self):
        for cover in (seen(b"png ", 2000, 3000), seen(b"jpeg", 2000, 3000), seen(b"mp4v", 2000, 3000, aac(0x6C, b"")), seen(b"mp4v", 2000, 3000, aac(0x6D, b""))):
            found = self.of(self.START + mp4(trak(b"vide", cover), trak(b"vide", seen(b"avc1", 720, 400))), "film.mp4")
            self.assertEqual((found["video"], found["width"]), ("h264", 720))
        found = self.of(mkv(film(b"V_MS/VFW/FOURCC", el(0x63A2, b"\0" * 16 + b"MPNG" + b"\0" * 20), wide=2000, high=3000), film(b"V_MPEG4/ISO/AVC", wide=720, high=400)))
        self.assertEqual((found["video"], found["width"]), ("h264", 720))


class Others(Case):
    def test_avi(self):
        def stream(kind, scale, rate, length, form):
            return chunk(b"LIST", b"strl" + chunk(b"strh", kind + b"\0" * 16 + struct.pack("<IIII", scale, rate, 0, length) + b"\0" * 20) + chunk(b"strf", form))
        picture = struct.pack("<IIiHH4sI", 40, 720, -400, 1, 24, b"DX50", 0) + b"\0" * 16
        wave = struct.pack("<HHIIHHHHI", 0xFFFE, 6, 48000, 0, 0, 0, 22, 0, 0) + struct.pack("<H", 0x2000) + b"\0" * 14
        main = chunk(b"avih", struct.pack("<I", 40_000) + b"\0" * 12 + struct.pack("<I", 100) + b"\0" * 36)
        streams = stream(b"vids", 1, 25, 25 * 60 * 95, picture) + stream(b"auds", 1, 1, 1, wave) + stream(b"auds", 1, 1, 1, struct.pack("<HH", 0x55, 2)) + chunk(b"LIST", b"odml" + chunk(b"dmlh", struct.pack("<I", 25 * 60 * 90)))
        data = b"RIFF\0\0\0\0AVI " + chunk(b"JUNK", b"odd") + chunk(b"LIST", b"hdrl" + main + streams) + chunk(b"LIST", b"movi" + b"\0" * 99)
        self.assertEqual(self.of(data, "film.avi"), {"kind": "avi", "real": True, "minutes": 95.0, "width": 720, "height": 400, "video": "mpeg4", "hdr": "",
                                                     "sound": [{"language": "und", "codec": "ac3", "channels": 6, "name": ""}, {"language": "und", "codec": "mp3", "channels": 2, "name": ""}], "texts": []})

    def test_what_is_only_recognised_and_what_is_no_film(self):
        asf, packet = bytes.fromhex("3026b2758e66cf11") + b"\1" * 99, b"G" + b"\1" * 187
        for name, data, kind, real in (("a.ts", packet * 9, "ts", True), ("a.ts", b"rest" + packet * 9, "ts", True), ("a.m2ts", (b"\0\0\0\0" + packet) * 9, "ts", True), ("a.iso", b"\0" * 0x8001 + b"CD001" + b"\0" * 99, "iso", True), ("a.iso", b"\0" * 0x8001 + b"BEA01" + b"\0" * 99, "iso", True),
                                       ("a.wmv", asf, "asf", True), ("a.mkv", asf, "asf", False), ("A.MP4", asf, "asf", False), ("a.avi", asf, "asf", False), ("a.mpg", b"\0\0\1\xba" + b"\1" * 99, "other", True), ("a.mkv", b"MZ\x90\0" + b"\0" * 999, "other", False), ("a.mp4", b"PK\3\4" + b"\0" * 99, "other", False),
                                       ("a.avi", b"Rar!\x1a\7\0", "other", False), ("a.mkv", b"<!DOCTYPE html><html>", "other", False), ("a.mkv", b"\0" * 99_999, "other", False), ("a.mkv", b"", "other", False), ("a.nfo", b"hello", "other", True), ("a.mkv", self.nested(), "mp4", True)):
            found = self.of(data, name)
            self.assertEqual((found["kind"], found["real"]), (kind, real), (name, data[:20]))
            self.assertEqual((found["minutes"], found["width"], found["video"], found["sound"], found["texts"]), (None, 0, "", [], []))

    def nested(self):
        return box(b"ftyp", b"isom") + box(b"mdat", b"\0" * 99)   # a table that never came

    def test_what_cannot_be_read(self):
        self.assertIsNone(media.facts(os.path.join(self.place, "none.mkv")))
        self.assertIsNone(media.facts(self.place))
        self.assertIsNone(media.facts("a\0b"))
        path = self.put(mkv(film()))
        with mock.patch("mediacontrol.media.os.open", side_effect=PermissionError):
            self.assertIsNone(media.facts(path))
        if hasattr(os, "mkfifo"):
            os.mkfifo(os.path.join(self.place, "pipe.mkv"))
            self.assertIsNone(media.facts(os.path.join(self.place, "pipe.mkv")))

    def test_the_names_of_languages(self):
        self.assertEqual([media.language(c) for c in ("eng", "en", "ara", "ar-SA", "fre", "zh", "und", "", None, "xx", "German")], ["English", "English", "Arabic", "Arabic", "French", "Chinese", "", "", "", "", "German"])


class Malice(Case):
    def test_little_is_read_and_it_ends(self):
        read = []

        class Counting:
            def __init__(self, file):
                self.file, self.seek = file, file.seek

            def __enter__(self):
                return self

            def __exit__(self, *_):
                self.file.close()

            def read(self, many):
                read.append(many)
                return self.file.read(many)

        def opened(path, real=media.opened):
            file, size = real(path)
            return Counting(file), size
        heavy = el(ENTRY, el(0x83, b"\1") + el(0x86, b"V_MPEGH/ISO/HEVC") + el(0x63A2, b"\0" * 22 + b"\1\x21\0\1" + struct.pack(">H", 2002) + b"\x42\1" + b"\xff" * 2000))
        start = box(b"ftyp")
        for name, data in {"empty fields": EBML + b"\xec\x80" * 8_000_000, "tracks": EBML + heavy * 5000, "empty tracks": EBML + b"\xae\x80" * 200_000, "boxes": start + box(b"free") * 100_000, "far apart": start + box(b"free", b"\0" * 40_000) * 300,
                           "zeros in a table": start + struct.pack(">I4s", 0, b"moov") + b"\0" * 400_000, "lists": b"RIFF\0\0\0\0AVI " + chunk(b"LIST", b"strl")[:12] * 100_000, "a size of everything": EBML + el(0x63A2, b"x" * 50, size=2**56 - 2),
                           "a box of everything": start + struct.pack(">I4sQ", 1, b"moov", 2**64 - 1) + struct.pack(">I4sQ", 1, b"trak", 2**63) + struct.pack(">I4s", 2**31, b"stsd"), "marks": b"G" * 100_000}.items():
            with self.subTest(name), mock.patch("mediacontrol.media.opened", opened):
                began = time.monotonic()
                read.clear()
                self.assertTrue(self.of(data)["kind"])
                self.assertLess(time.monotonic() - began, 5)
                self.assertLessEqual(sum(read), media.MOST)

    def test_what_is_known_to_be_something_else(self):
        """Only what begins like something known is no film. Of the rest nobody can tell, and a film can begin with zeros."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "film.mkv")
            for data, what in ((b"MZ" + bytes(900), "program"), (b"\x7fELF" + bytes(900), "program"), (b"PK\3\4" + bytes(900), "archive"), (b"Rar!\x1a\7" + bytes(900), "archive"), (b"\xff\xd8\xff" + bytes(900), "picture"), (b"%PDF-1.7", "paper"), (b"<html>Get it here</html>" * 900, "paper"), ("\u0641\u064a\u0644\u0645".encode(), "paper"),
                               ("text".encode("utf-16"), "paper"), (bytes(90_000), "empty"), (b"", "empty"), (bytes(45_000) + b"\1" * 9000 + bytes(36_000), ""), (bytes(90_000) + b"\1", ""), (b"\0\0\0\x18stypmsdh" + bytes(900), ""), (b"ID3\3\0" + bytes(900), ""), (b"\x1f\7\0" + bytes(900), ""), (b"nut/multimedia" + bytes(900), "")):
                with open(path, "wb") as file:
                    file.write(data)
                self.assertEqual(media.other(path), what, data[:12])
            self.assertEqual(media.other(os.path.join(folder, "gone.mkv")), "")

    def test_damage_is_no_error(self):
        chance = random.Random(7)
        films = [mkv(film(b"V_MPEGH/ISO/HEVC", el(0x63A2, light(16, 2, True))), track(2, b"A_AC3", channels=6), track(17, b"S_VOBSUB")), Mp4.START + mp4(trak(b"vide", seen(b"hvc1", inside=box(b"hvcC", light(16)))), trak(b"soun", heard(b"mp4a", inside=aac(0x40, b"\x11\xb0")))).replace(b"\0" * 9000, b"")]
        for good in films:
            for cut in range(0, len(good), max(1, len(good) // 60)):
                self.assertTrue(self.of(good[:cut]))
            for _ in range(150):
                data = bytearray(good)
                for _ in range(chance.choice((1, 4, 30))):
                    at = chance.randrange(12, min(len(data), 2500))
                    data[at:at + 1] = chance.choice((b"\0", b"\xff", b"\1", b"", b"\xff" * 8, bytes([chance.randrange(256)])))
                found = self.of(data)
                self.assertTrue(found["minutes"] is None or 0 <= found["minutes"] <= 100_000)


if __name__ == "__main__":
    unittest.main()
