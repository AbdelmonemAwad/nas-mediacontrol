# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the head of a film file says of itself: what it is, how long and how large its picture is, and in which languages
it can be heard and read. The servers go by the name of a download, and the desk has no outside program to ask. Such a
file came from anywhere, may be cut off or made to do harm, and is believed in nothing: at most MOST bytes of it are read
in at most TURNS steps, and what was understood until something did not fit is what is told."""
from __future__ import annotations

import os
import re
import stat
import struct

from library_check.rules import LANGUAGE_OF, track_language

from .wire import clean

MOST = 8 * 2**20      # read of one file, all together
PIECE = 2**15         # and at once
TURNS = 40_000
LEAF = 2**16          # of a single field
TRACKS = 150          # that are looked at
FILMS = {"mkv", "webm", "mp4", "m4v", "mov", "avi", "divx", "wmv", "asf", "ts", "m2ts", "mts", "mpg", "mpeg", "vob", "flv", "rmvb", "ogm", "3gp"}
ASF = {"wmv", "asf"}   # any other name on such a file is a trick: its player is asked to fetch a "missing codec"
ENDING = re.compile(r"\.(\w+)$")
# How a file begins that is something else, and the bytes of which a text is made.
OTHERS = {"program": (b"MZ", b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"), "archive": (b"PK\3\4", b"PK\5\6", b"Rar!", b"7z\xbc\xaf", b"\x1f\x8b", b"BZh", b"\xfd7zXZ", b"MSCF"),
          "picture": (b"\xff\xd8\xff", b"\x89PNG", b"GIF8"), "paper": (b"%PDF", b"\xd0\xcf\x11\xe0", b"d8:announce")}
WRITTEN = bytes([*b"\t\n\r\f\x1b", *range(32, 127), *range(128, 256)])

# The codecs by the four letters that AVI and MP4 have for them, and by the names Matroska gives them where its own is not plain.
VIDEO = {"h264": "AVC1 AVC3 H264 X264 DAVC DVA1 DVAV", "hevc": "HVC1 HEV1 HEVC H265 X265 DVH1 DVHE", "av1": "AV01 DAV1", "vp9": "VP09 VP90", "vp8": "VP08 VP80", "vvc": "VVC1 VVI1", "vc1": "VC-1 WVC1 WMVA WMV3",
         "mpeg4": "MP4V XVID DIVX DX50 FMP4 DIV3 DIV4 MP43 3IV2", "mpeg2": "MPG2 MP2V MPEG", "mjpeg": "MJPG JPEG MJPA", "png": "PNG MPNG", "prores": "APCH APCN APCS APCO AP4H AP4X", "h263": "S263 H263"}
SOUND = {"aac": "MP4A", "ac3": "AC-3", "eac3": "EC-3", "ac4": "AC-4", "dts": "DTSC DTSH DTSL DTSE DTSX", "truehd": "MLPA", "flac": "FLAC", "opus": "OPUS", "alac": "ALAC", "mp3": ".MP3 MS\0\x55", "pcm": "LPCM SOWT TWOS IN24 IN32 FL32 FL64 IPCM FPCM RAW"}
TEXT = {"srt": "TX3G", "webvtt": "WVTT", "ttml": "STPP", "vobsub": "MP4S"}
VIDEO, SOUND, TEXT = ({letters: name for name, all_ in table.items() for letters in all_.split()} for table in (VIDEO, SOUND, TEXT))
WAVES = {1: "pcm", 3: "pcm", 0x50: "mp2", 0x55: "mp3", 0xFF: "aac", 0x160: "wma", 0x161: "wma", 0x162: "wmapro", 0x2000: "ac3", 0x2001: "dts"}   # in a WAVEFORMATEX
STREAMS = {0x20: "mpeg4", 0x40: "aac", 0x66: "aac", 0x67: "aac", 0x68: "aac", 0x69: "mp3", 0x6B: "mp3", 0x6A: "mpeg1", 0x6C: "mjpeg", 0x6D: "png", **dict.fromkeys(range(0x60, 0x66), "mpeg2"), 0xA5: "ac3", 0xA6: "eac3", 0xA9: "dts", 0xAA: "dts", 0xAB: "dts", 0xAC: "dts", 0xAD: "opus", 0xDD: "vorbis"}   # in an esds
MATROSKA = (("V_MPEG4/ISO/AVC", "h264"), ("V_MPEGH", "hevc"), ("V_MPEGI", "vvc"), ("V_MPEG4", "mpeg4"), ("A_MPEG/L3", "mp3"), ("A_MPEG/L2", "mp2"), ("A_MPEG", "mp1"), ("S_TEXT/UTF8", "srt"), ("S_TEXT/ASCII", "srt"), ("S_TEXT/WEBVTT", "webvtt"),
            ("S_TEXT/ASS", "ass"), ("S_TEXT/SSA", "ssa"), ("S_HDMV/PGS", "pgs"), ("S_HDMV/TEXTST", "textst"), ("S_DVBSUB", "dvb"))
SEATS = (2, 1, 2, 3, 3, 4, 4, 5)   # channels in the modes of AC-3
APPLE = ("en", "fr", "de", "it", "nl", "sv", "es", "da", "pt", "no", "he", "ja", "ar", "fi", "el", "is", None, "tr", "hr", "zh", "ur", "hi", "th", "ko")   # QuickTime counted the languages once


class Short(ValueError):
    """The file ends here, or more was asked of it than anybody reads of one."""


class Head:
    """A file that is read in pieces and in a few steps, whatever it says about the size of what is in it."""

    def __init__(self, file, size, most=MOST, piece=PIECE):
        self.file, self.size, self.left, self.piece, self.turns, self.start, self.held = file, size, most, piece, TURNS, 0, b""

    def some(self, at, many) -> bytes:
        """What is there from `at` on, `many` bytes or as many as the file has."""
        self.turns -= 1
        many = min(many, self.size - at)
        if many <= 0:
            return b""
        if at < self.start or at + many > self.start + len(self.held):
            wish = max(many, self.piece)
            if self.left < wish or self.turns < 0:
                raise Short
            self.file.seek(at)
            self.left, self.start, self.held = self.left - wish, at, self.file.read(wish)
        elif self.turns < 0:
            raise Short
        return self.held[at - self.start:at - self.start + many]

    def get(self, at, many) -> bytes:
        data = self.some(at, many)
        if len(data) < many:
            raise Short
        return data


def opened(path) -> tuple:
    """An ordinary file and its size. A pipe would keep the reader waiting for ever, so it is opened without waiting and
    looked at before anything is read."""
    handle = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    about = os.fstat(handle)
    if not stat.S_ISREG(about.st_mode):
        os.close(handle)
        raise OSError(f"{path}: not an ordinary file")
    return os.fdopen(handle, "rb"), about.st_size


def facts(path):
    """What can be known of a film without playing it, or None when there is no such file or no right to read it. A width
    of 0, no minutes and an empty word mean that the file does not say. `real` is false for a file with the name of a
    film that begins like none, and for a trap with the name of another kind."""
    try:
        file, size = opened(path)
        with file:
            head = Head(file, size)
            kind, film = _kind(head)
            minutes, tracks = READERS[kind](head) if kind in READERS else (None, [])
    except (OSError, ValueError):
        return None
    ending = ENDING.search(os.path.basename(path).lower())
    ending = ending[1] if ending else ""
    films = [t for t in tracks if t["type"] == "video"]
    shown = max(films, key=lambda t: (t["codec"] not in ("mjpeg", "png"), t["width"] * t["height"]), default={"codec": "", "width": 0, "height": 0, "hdr": ""})   # a cover is a picture too
    return {"kind": kind, "real": ending not in FILMS or film and (kind != "asf" or ending in ASF), "minutes": minutes, "width": shown["width"], "height": shown["height"], "video": shown["codec"], "hdr": shown["hdr"],
            "sound": [{k: t[k] for k in ("language", "codec", "channels", "name")} for t in tracks if t["type"] == "sound"], "texts": [{k: t[k] for k in ("language", "codec", "forced")} for t in tracks if t["type"] == "text"]}


def other(path) -> str:
    """What a file is that begins like no film: "program", "archive", "picture", "paper", or "empty" when there is nothing but
    zeros in it. An empty word when nobody can tell: there are more kinds of films than anybody knows."""
    try:
        file, size = opened(path)
        with file:
            head = Head(file, size, 2**16, 2**12)
            data = head.some(0, 2**12)
            for what, begins in OTHERS.items():
                if data.startswith(begins):
                    return what
            if data and not data.translate(None, WRITTEN) or data[:2] == b"\xff\xfe" and data[3:4] == b"\0":
                return "paper"
            return "" if any(head.some(at, 2**12).strip(b"\0") for at in (0, size // 2, max(0, size - 2**12))) else "empty"
    except (OSError, ValueError):
        return ""


def language(code) -> str:
    """The English name of the language of a track, by the table of the check. Empty for one that nobody named, and for one
    the table does not have."""
    return LANGUAGE_OF.get(track_language(str(code or "")), "")


def _kind(head) -> tuple:
    """(what the first bytes are, whether that is a film)"""
    data = head.some(0, 2**12)
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "mkv", True
    if data[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"pnot"):
        return "mp4", True
    if data[:4] == b"RIFF" and data[8:12] == b"AVI ":
        return "avi", True
    if data[:8] == b"\x30\x26\xb2\x75\x8e\x66\xcf\x11":
        return "asf", True
    if any(data[at:at + 5 * step:step] == b"GGGGG" for step in (188, 192, 204) for at in range(step + 4)):   # packets of one length, with a mark on each
        return "ts", True
    if head.some(0x8001, 5) in (b"CD001", b"BEA01", b"NSR02", b"NSR03"):
        return "iso", True
    return "other", data[:3] in (b"\0\0\1", b"FLV") or data[:4] in (b"\0\0\0\1", b".RMF", b"OggS")


# ---- what is made of the fields

def _whole(data) -> int:
    return int.from_bytes(data[:8], "big")


def _minutes(seconds):
    return round(seconds / 60, 2) if 0 < seconds < 6e6 else None   # and nothing of a length that is no number


def _words(data, limit=80) -> str:
    return clean("".join(c for c in data[:500].decode("utf-8", "replace") if c.isprintable()).strip(), limit)


def _tag(text) -> str:
    """The language of a track as the file has it."""
    text = text[:40].strip("\0 ").lower()
    return text if re.fullmatch(r"[a-z]{2,8}(-[a-z0-9]{1,8}){0,4}", text) else "und"


def _track(what, codec="", language="und", name="", channels=0, size=(0, 0), hdr="", forced=False) -> dict:
    wide, high = (n if n < 2**16 else 0 for n in size)
    return {"type": what, "codec": re.sub(r"[^a-z0-9]", "", codec.lower())[:16], "language": language, "name": name, "channels": channels if channels < 256 else 0, "width": wide, "height": high, "hdr": hdr, "forced": forced}


def _light(dolby, transfer, codec, private) -> str:
    """The kind of high dynamic range. Many files say it nowhere but in the picture itself."""
    if codec == "hevc" and transfer in (0, 2) and not dolby:
        transfer = _transfer(private)
    return "dv" if dolby else {16: "hdr10", 18: "hlg"}.get(transfer, "")


class Bits:
    def __init__(self, data):
        self.value, self.left = int.from_bytes(data, "big"), len(data) * 8

    def take(self, many=1) -> int:
        if many > self.left:
            raise Short
        self.left -= many
        return self.value >> self.left & (1 << many) - 1

    def count(self) -> int:
        """A number as H.265 writes most of them: as many zeros as there are bits after its first one."""
        zeros = 0
        while not self.take():
            zeros += 1
        return (1 << zeros) - 1 + self.take(zeros)


def _transfer(data) -> int:
    """The curve of the light in a picture of HEVC, out of the parameters that lie beside it. It stands near their end, so
    everything before it has to be stepped over."""
    try:
        at = 23
        for _ in range(data[22] if len(data) > 22 else 0):
            what, many, at = data[at] & 63, _whole(data[at + 1:at + 3]), at + 3
            for _ in range(many):
                size = _whole(data[at:at + 2])
                if what == 33:
                    return _curve(Bits(data[at + 4:at + 2 + size].replace(b"\0\0\3", b"\0\0")[:2000]))
                at += 2 + size
                if at >= len(data):
                    return 0
    except (Short, IndexError):
        pass
    return 0


def _curve(bits) -> int:
    bits.take(4)
    layers = bits.take(3)
    bits.take(97)   # the profile and the level, and those of each layer
    if layers:
        there = [(bits.take(), bits.take()) for _ in range(layers)]
        bits.take(2 * (8 - layers) + sum(88 * profile + 8 * level for profile, level in there))
    bits.count()
    if bits.count() == 3:
        bits.take()
    _skip(bits, 2)   # the size of the picture, and what of it is not shown
    if bits.take():
        _skip(bits, 4)
    _skip(bits, 2)
    order = bits.count() + 4
    _skip(bits, 3 * (layers + 1 if bits.take() else 1) + 6)
    if bits.take() and bits.take():   # lists of scales
        for size in range(4):
            for _ in range(2 if size == 3 else 6):
                _skip(bits, min(64, 16 << 2 * size) + (size > 1) if bits.take() else 1)
    bits.take(2)
    if bits.take():
        bits.take(8)
        _skip(bits, 2)
        bits.take()
    last = 0   # sets of pictures that others refer to; one can be told by the difference to the one before it
    for n in range(bits.count()):
        if n and bits.take():
            bits.take()
            bits.count()
            last = sum(bits.take() or bits.take() for _ in range(last + 1))
        else:
            last = bits.count() + bits.count()
            for _ in range(last):
                bits.count()
                bits.take()
    if bits.take():
        for _ in range(bits.count()):
            bits.take(order + 1)
    bits.take(2)
    if not bits.take():
        return 0
    if bits.take() and bits.take(8) == 255:
        bits.take(32)
    if bits.take():
        bits.take()
    if bits.take():
        bits.take(4)
        if bits.take():
            return bits.take(16) & 255
    return 0


def _skip(bits, many):
    for _ in range(many):
        bits.count()


def _four(table, letters) -> str:
    name = letters.decode("latin-1").strip(" \0").upper()
    return table.get(name, name)


# ---- Matroska: every field has a number and a size, and some hold others

CLUSTER = 0x1F43B675
HOLD = {0x18538067, 0x1549A966, 0x1654AE6B, 0xAE, 0xE0, 0xE1, 0x55B0, 0x41E4}   # Segment, Info, Tracks, TrackEntry, Video, Audio, Colour, BlockAdditionMapping
FIELDS = {0x2AD7B1: "scale", 0x4489: "length", 0x83: "type", 0x86: "codec", 0x63A2: "private", 0x22B59C: "language", 0x22B59D: "tongue", 0x536E: "name", 0x55AA: "forced", 0xB0: "width", 0xBA: "height", 0x55BA: "transfer", 0x9F: "channels", 0x41E7: "adds"}


def _vint(data, whole=False) -> tuple:
    """A number of EBML, whose first bits say how long it is, and its length. `whole` keeps those bits."""
    many = 9 - (data[0] if data else 0).bit_length()
    if many > 8 or len(data) < many:
        raise Short
    value = int.from_bytes(data[:many], "big")
    return value if whole else value & (1 << 7 * many) - 1, many


def _mkv(head) -> tuple:
    """Fields that hold others are walked into and never jumped over, so that it does not matter how large they say they
    are, or that they do not know it."""
    about, tracks, at = {}, [], 0
    try:
        while at < head.size:
            data = head.some(at, 12)
            number, one = _vint(data, True)
            size, two = _vint(data[one:])
            at += one + two
            if number == CLUSTER:   # from here on there is only the film
                break
            if number == 0xAE:
                tracks.append({})
            if number in HOLD or size == (1 << 7 * two) - 1:
                continue
            if number in FIELDS:
                name, value = FIELDS[number], head.get(at, min(size, LEAF))
                if name in ("scale", "length"):
                    about[name] = value
                elif tracks and (name != "adds" or value.lstrip(b"\0") in (b"dvcC", b"dvvC")):
                    tracks[-1][name] = value
            at += size
    except Short:
        pass
    length = about.get("length", b"")
    length = struct.unpack(">f" if len(length) == 4 else ">d", length)[0] if len(length) in (4, 8) else 0
    return _minutes(length * (_whole(about["scale"]) if "scale" in about else 1_000_000) / 1e9), [t for t in map(_of_matroska, tracks[:TRACKS]) if t]


def _of_matroska(t):
    what = {1: "video", 2: "sound", 17: "text"}.get(_whole(t.get("type", b"")))
    if not what:
        return None
    name, private = t.get("codec", b"")[:60].decode("latin-1").strip("\0"), t.get("private", b"")
    codec = _four(VIDEO, private[16:20]) if name.startswith("V_MS/VFW") else _wave(private) if name.startswith("A_MS/ACM") else next((c for start, c in MATROSKA if name.startswith(start)), name[2:].split("/")[0])
    return _track(what, codec, _tag((t.get("tongue") or t.get("language") or b"eng").decode("latin-1")),   # a track without the field is an English one
                  _words(t.get("name", b"")), _whole(t.get("channels", b"\1")), (_whole(t.get("width", b"")), _whole(t.get("height", b""))),
                  _light("adds" in t, _whole(t.get("transfer", b"")), codec, private) if what == "video" else "", bool(_whole(t.get("forced", b""))))


# ---- MP4: boxes in boxes, with the table of what is in it at the start or at the end

BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"mvex", b"udta"}
KEPT = {b"mvhd", b"mehd", b"mdhd", b"hdlr", b"stsd", b"elng", b"name"}


def _mp4(head) -> tuple:
    about, tracks, at, end, close = {}, [], 0, 0, 0   # where the track and the table end
    try:
        while at < head.size and not (close and at >= close):
            size, kind = struct.unpack(">I4s", head.get(at, 8))
            start = at + 8
            if size == 1:
                size, start = _whole(head.get(start, 8)), start + 8
            elif size == 0 and at < close:   # QuickTime ends some lists with an empty one
                at += 4
                continue
            size = size or head.size - at
            if size < start - at:
                break
            if kind == b"moov":
                close = at + size
            elif kind == b"trak":
                tracks.append({})
                end = at + size
            if kind in BOXES:
                at = start
                continue
            if kind == b"kind" and at < end:   # what a track is for
                tracks[-1]["forced"] = b"forced" in head.get(start, min(size - (start - at), LEAF)) or tracks[-1].get("forced", False)
            elif kind in KEPT and close:
                (tracks[-1] if at < end else about).setdefault(kind, head.get(start, min(size - (start - at), LEAF)))
            at += size
    except Short:
        pass
    scale, length = _time(about.get(b"mvhd", b""))
    if not length and b"mehd" in about:   # a film in fragments
        data = about[b"mehd"]
        length = _whole(data[4:12] if data[:1] == b"\1" else data[4:8])
    lengths = [length / scale if scale else 0] if length else [n / s for s, n in (_time(t.get(b"mdhd", b"")) for t in tracks) if s]
    return _minutes(max(lengths, default=0)), [t for t in map(_of_mp4, tracks[:TRACKS]) if t]


def _time(data) -> tuple:
    """(steps in a second, steps) of a header, and no steps where it does not know them."""
    scale, length, none = (_whole(data[20:24]), _whole(data[24:32]), 2**64 - 1) if data[:1] == b"\1" else (_whole(data[12:16]), _whole(data[16:20]), 2**32 - 1)
    return scale, 0 if length == none else length


def _of_mp4(t):
    entry, handler, mdhd = t.get(b"stsd", b"")[8:], t.get(b"hdlr", b"")[8:12], t.get(b"mdhd", b"")
    size, letters = _whole(entry[:4]), entry[4:8]
    entry = entry[:size]
    code = _whole(mdhd[32:34] if mdhd[:1] == b"\1" else mdhd[20:22])
    tongue = t[b"elng"][4:].decode("latin-1") if b"elng" in t else "".join(chr((code >> n & 31) + 96) for n in (10, 5, 0)) if code >= 0x400 else (APPLE[code] if code < len(APPLE) else None) or ""
    about = {"language": _tag(tongue), "name": _words(t.get(b"name", b""))}
    if handler == b"vide":
        inside, codec = _boxes(entry[86:]), _four(VIDEO, letters)
        codec = STREAMS.get(_stream(inside[b"esds"])[0], codec) if b"esds" in inside else codec
        dolby = letters in (b"dvh1", b"dvhe", b"dva1", b"dvav", b"dav1") or b"dvcC" in inside or b"dvvC" in inside
        curve = _whole(inside[b"colr"][6:8]) if inside.get(b"colr", b"")[:4] in (b"nclx", b"nclc") else 0
        return _track("video", codec, size=(_whole(entry[32:34]), _whole(entry[34:36])), hdr=_light(dolby, curve, codec, inside.get(b"hvcC", b"")), **about)
    if handler == b"soun":
        version = _whole(entry[16:18]) if t.get(b"stsd", b"")[:1] == b"\0" else 0   # QuickTime put more in front of what is inside
        inside, codec = _boxes(entry[{1: 52, 2: 72}.get(version, 36):]), _four(SOUND, letters)
        codec, channels = _seats(inside, codec, _whole(entry[48:52] if version == 2 else entry[24:26]))
        return _track("sound", codec, channels=channels, **about)
    if handler in (b"sbtl", b"subt", b"subp", b"clcp") or handler == b"text" and letters == b"tx3g":   # another text is the list of the chapters
        return _track("text", _four(TEXT, letters), forced=t.get("forced", False) or letters == b"tx3g" and entry[16:17] >= b"\x80", **about)
    return None


def _boxes(data) -> dict:
    """The boxes in the description of a track, the first of each kind."""
    out, at = {}, 0
    while at + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        if kind == b"wave":
            at += 8
            continue
        if size < 8:
            break
        out.setdefault(kind, data[at + 8:at + size])
        at += size
    return out


def _stream(data) -> tuple:
    """(what an esds says is in the stream, the first bytes of its decoder)"""
    at, what = 4, 0
    while at < len(data):
        tag, size, at = data[at], 0, at + 1
        for _ in range(4):
            byte = data[at] if at < len(data) else 0
            size, at = size << 7 | byte & 127, at + 1
            if byte < 128:
                break
        if tag == 3:
            at += 3
        elif tag == 4:
            what, at = data[at] if at < len(data) else 0, at + 13
        elif tag == 5:
            return what, data[at:at + size]
        else:
            at += size
    return what, b""


def _seats(inside, codec, channels) -> tuple:
    """(codec, channels) of a sound in MP4. Most programs write that there are two of them, however many there are, so
    that is believed only of a sound that cannot say it better itself."""
    if b"esds" in inside:
        what, setup = _stream(inside[b"esds"])
        codec = STREAMS.get(what, codec)
        if codec == "aac" and len(setup) > 1:
            bits = Bits(setup[:8])
            try:
                if bits.take(5) == 31:
                    bits.take(6)
                if bits.take(4) == 15:
                    bits.take(24)
                return codec, {7: 8, 11: 7, 12: 8, 14: 8}.get(n := bits.take(4), n if n < 7 else 0)
            except Short:
                pass
    if len(inside.get(b"dac3", b"")) > 2:
        how = _whole(inside[b"dac3"][:3])
        return codec, SEATS[how >> 11 & 7] + (how >> 10 & 1)
    if len(inside.get(b"dec3", b"")) > 4:
        how = inside[b"dec3"]
        return codec, SEATS[how[3] >> 1 & 7] + (how[3] & 1) + (2 if how[4] >> 1 & 15 else 0)   # a second stream has the two at the back
    return codec, 0 if channels == 2 and codec in ("aac", "ac3", "eac3", "dts", "truehd") else channels


# ---- AVI

def _avi(head) -> tuple:
    about, tracks, at = {}, [], 12
    try:
        while at < head.size:
            kind, size = struct.unpack("<4sI", head.get(at, 8))
            if kind == b"LIST":
                what = head.get(at + 8, 4)
                if what == b"movi":
                    break
                if what == b"strl":
                    tracks.append({})
                at += 12
                continue
            if kind in (b"avih", b"dmlh", b"strh", b"strf", b"strn"):
                (tracks[-1] if kind[:3] == b"str" and tracks else about).setdefault(kind, head.get(at + 8, min(size, LEAF)))
            at += 8 + size + (size & 1)
    except Short:
        pass
    pace, frames = _little(about.get(b"avih", b""), 0), max(_little(about.get(b"avih", b""), 16), _little(about.get(b"dmlh", b""), 0))   # the first part of a large file counts only itself
    lengths = [pace * frames / 1e6] + [_little(t[b"strh"], 32) * _little(t[b"strh"], 20) / (_little(t[b"strh"], 24) or 1) for t in tracks if t.get(b"strh", b"")[:4] == b"vids"]
    return _minutes(max(lengths)), [t for t in map(_of_avi, tracks[:TRACKS]) if t]


def _little(data, at, many=4) -> int:
    return int.from_bytes(data[at:at + many], "little")


def _wave(how) -> str:
    """The codec of a sound as Windows describes it: with more than two channels its number stands further back."""
    return WAVES.get(_little(how, 24 if how[:2] == b"\xfe\xff" else 0, 2), "")


def _of_avi(t):
    what, how, name = t.get(b"strh", b"")[:4], t.get(b"strf", b""), _words(t.get(b"strn", b""))
    if what == b"vids":
        high = _little(how, 8)
        return _track("video", _four(VIDEO, how[16:20]), name=name, size=(_little(how, 4), min(high, 2**32 - high)))   # a picture from top to bottom has a height below nothing
    return _track("sound", _wave(how), name=name, channels=_little(how, 2, 2)) if what == b"auds" else None


READERS = {"mkv": _mkv, "mp4": _mp4, "avi": _avi}

__all__ = ["Head", "Short", "facts", "language", "opened", "other"]
