# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""More than one copy of one film or episode, side by side: what each of them has that no other one has, and which of them
nobody would miss.

The program that reads the library finds them in Plex and writes them into `copies.json`; `found` and the functions around it
take out of the answers what is needed. What is said of them is decided by `judge`, which asks nobody and knows nothing but
what it is given. A copy is called superfluous only when another one that stays has everything that it has, and only when
each fact that is needed for this is known. Whatever is not certain is said to be so. By these words somebody takes files out
of the library, which `bins` does after it has asked everybody anew. Nothing here changes anything."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import threading
import time
from bisect import bisect_right
from collections import Counter, defaultdict

from library_check.rules import LANGUAGE_OF, LANGUAGES, track_language

from . import arr, insights, store
from .origins import CALM, words
from .wire import Silent

FORMAT = 2           # another number whenever something else is kept: what an older version wrote is then read anew
APART = .10          # lengths that differ by more than this are two cuts, two films, or one of them breaks off
FITS = .05           # so near to the length a catalogue tells counts as that length
EVEN = .015          # and so near to each other two files have the same
PAL, FAST = 25 / (24000 / 1001), ("pal", "25p")   # a film that was made faster for television is shorter by this, and nothing is missing in it; and what Plex calls the pictures in a second of such a one
MORE = 1.1           # a picture that gets this much more data than another one of its size is the better one
SURELY = 1.25        # and this much is beyond doubt
TWICE = 2            # with so many times as much data one is the best, whatever colours the other one has
FINER = 1.15         # a picture that is so much wider and higher is the sharper one, also when both go by the same name
FILLED, PAUSE, TIMES, LATER = 40, 5, 10, 600   # torrents that are asked for their files at once, the seconds between two questions and how many times as long as the last answer took, and when one that knows none is asked again
PADDED = 2           # a large picture with less than half of the data of a smaller one may be that one, blown up
SLIM = 2             # an episode that needs less than half of the space is worth having for that
LOUD, FAINT = 1.2e6, 1e5   # bits a second of sound without loss, for each channel, at most and at least
NOISY, QUIET = 1.6e6, 3e4  # and of any other track as a whole at most, and for each channel at least
LEAST = 20 * 2**20   # bytes; smaller files of a torrent are no films
HOUR, DAY = 3600, 86400
SAVED = 300          # seconds after which what the torrents told is written down again: a start in between shall not ask for all of it once more
# How far the same data goes beside H.264, at least and at most. Nobody knows it better than that, and where it matters which
# of the two is true, nobody can say which picture is the better one.
WEIGHT = {"hevc": (1.3, 2), "h265": (1.3, 2), "av1": (1.5, 2.4), "vp9": (1.2, 1.8), "vc1": (.8, 1), "mpeg4": (.6, .9), "msmpeg4v3": (.6, .9), "mpeg2video": (.4, .6)}
CODEC = {"h264": "H.264", "hevc": "HEVC", "h265": "HEVC", "av1": "AV1", "vp9": "VP9", "vc1": "VC-1", "mpeg4": "MPEG-4", "msmpeg4v3": "MPEG-4", "mpeg2video": "MPEG-2"}
LOSSLESS = ("truehd", "mlp", "flac", "alac")
HEARD = {"truehd": "TrueHD", "dca": "DTS", "opus": "Opus", "vorbis": "Vorbis"}   # the others are written in capitals
VERDICTS = ("one", "doubt", "both", "same")
BIN = ".mediacontrol-bin"    # the folder that `bins` puts superfluous copies into, one on each disk
MADE = "/plex versions/"   # copies that Plex made for small devices, in a folder of its own. It looks after them itself
# What a name says of the cut that is in the file. A copy with another cut is another film to whoever loves it.
CUTS = {"extended": r"extended", "director": r"director'?s?[ ._-]*(?:cut|edition)|dc", "theatrical": r"theatrical", "unrated": r"unrated|uncut|uncensored", "final": r"final[ ._-]*cut", "ultimate": r"ultimate", "special": r"special[ ._-]*edition", "imax": r"imax", "open": r"open[ ._-]*matte",
        "3d": r"3d|h?-?sbs|h-?ou", "fan": r"fan[ ._-]*edit", "colour": r"black[ ._-]*(?:and|&)[ ._-]*(?:white|chrome)|colou?ri[sz]ed", "other": r"[a-z]+[ ._-]+cut"}
CUT = re.compile("|".join(rf"(?P<c{n}>(?<![^\W_])(?:{pattern})(?![^\W_]))" for n, pattern in enumerate(CUTS.values())), re.I)
# What stands behind a title that has no year: what a file is made of, and no word of a title.
MADE_OF = re.compile(r"\d{3,4}[pi]|4k|uhd|hdr\w*|dv|sdr|blu|bluray|bdrip|brrip|bdremux|remux|web|webdl|webrip|hdtv|hdrip|dvd\w*|xvid|divx|[xh]26[45]|hevc|avc|av1|aac|ac3|dts|multi|dual|proper|repack|cd\d?|part")
# Words that can stand between a title and its year, and make no other title of it.
MEANT = {"extended", "directors", "director", "s", "cut", "edition", "theatrical", "unrated", "uncut", "uncensored", "final", "ultimate", "special", "imax", "open", "matte", "3d", "remastered", "restored", "remaster", "criterion", "anniversary", "limited", "the", "in", "4k", "uhd", "version", "dc", "international", "producers", "alternate"}
# In a name without a year a title ends at the latest where one of these stands, or the name of a language.
ENDS = re.compile(r"internal|dubbed|subbed|dl|complete|retail|hybrid|10bit|ddp?\d*|nf|amzn|dsnp|hmax|itunes|season|sample|ts|cam|hdcam|\w*rip|ws|fs|pal|ntsc|vostfr|truefrench|ita|eng|ger|fre|spa|rus|\w*subs?")
NOTHING = {"film", "movie", "video", "feature", "main", "title", "disc", "disk", "stream"}   # names that say nothing
EPISODE = re.compile(r"(?<![^\W_])s(\d{1,4})[ ._-]*e(\d{1,4})((?:[ ._]?-?[ ._]?e\d{1,4}|-\d{1,3}(?![\dpi]))*)|(?<![^\W_])(\d{1,2})x(\d{2,3})(?![^\W_])|(?<![^\W_])cap[. _]*(\d{1,2})(\d{2})(?:_\6(\d{2}))?(?![^\W])", re.I)   # the last one is how some in Spain count: 314 is the fourteenth of the third
SEASON = re.compile(r"(?:season|series|staffel|saison|temporada|s)[ ._-]*\d+|specials?", re.I)
# Somebody who talks about the film, or who tells what is to be seen, is not its sound, and neither is the music alone.
DESCRIBED = re.compile(r"descri|deskri|beschreib|h\u00f6rfilm|impaired|\u043e\u043f\u0438\u0441\u0430\u043d|\u0442\u0438\u0444\u043b\u043e|\u89e3\u8bf4|\u89e3\u8aaa|\u0648\u0635\u0641", re.I)
SPOKEN = re.compile(r"com+ent|kom+ent|\bscore\b|isolated|music only|yorum|\u043a\u043e\u043c\u043c\u0435\u043d\u0442|\u8bc4\u8bba|\u8a55\u8ad6|\u89e3\u8aac|\u30b3\u30e1\u30f3\u30bf\u30ea\u30fc|\u062a\u0639\u0644\u064a\u0642|" + DESCRIBED.pattern, re.I)
# Languages that go by the name of a larger one in most tables, and are another one to whoever listens; and such as no table here has.
OWN = {"yue": "Cantonese", "nan": "Min Nan Chinese", "bos": "Bosnian", "bs": "Bosnian", "kan": "Kannada", "kn": "Kannada", "may": "Malay", "msa": "Malay", "ms": "Malay", "geo": "Georgian", "kat": "Georgian", "ka": "Georgian", "alb": "Albanian", "sqi": "Albanian", "sq": "Albanian"}
CANTON = re.compile(r"canton|\u7ca4|\u7cb5|\u5ee3\u6771|\u5e7f\u4e1c", re.I)


# ---- out of the answers of Plex and of the servers

def tail(path) -> str:
    """The folder and the name of a file. Each program has another name for what stands before them."""
    return "/".join(re.split(r"[/\\]+", str(path))[-2:]).casefold()


def tongue(stream) -> str:
    """The language of a track by its name, its code when it has none here, or "" when it tells none."""
    tag = str(stream.get("languageCode") or stream.get("languageTag") or stream.get("language") or "").strip().lower()
    if tag in ("", "und", "unknown", "zxx", "mis", "mul", "qaa"):
        return ""
    name = OWN.get(re.split(r"[-_ (]", tag, maxsplit=1)[0]) or LANGUAGE_OF.get(track_language(tag) or "") or words(tag, 20)
    return OWN["yue"] if name == "Chinese" and CANTON.search(f"{stream.get('title') or ''} {stream.get('languageTag') or ''}".replace("yue", "canton")) else name


def _numbered(name) -> tuple:
    """(what is left of a name without the numbers of a part, these numbers). "DVD5" and "DVD9" are the kinds of a disc."""
    found = [m for m in arr.PART.finditer(name) if not re.fullmatch(r"dvd[ ._-]*[59]", m[0])]
    for m in reversed(found):
        name = name[:m.start()] + name[m.end():]
    return name, tuple(int(m[1]) if m[1].isdigit() else ("i", "ii", "iii", "iv", "v").index(m[1]) + 1 for m in found)


def _parted(numbers) -> bool:
    """Whether these are the parts of one film: they begin with the first one and none is missing. "Part 2" and "Part 3" are
    two films."""
    columns = [sorted(set(c)) for c in zip(*numbers)]
    return len(numbers) > 1 and any(len(c) > 1 for c in columns) and all(len(c) == 1 or c == list(range(1, len(numbers) + 1)) for c in columns)


def versions(entry) -> list:
    """The versions of a film or an episode as Plex lists them. One that lies in several files is one version, whether Plex
    knows that or took each file for a version of its own."""
    rows, sets = [], []   # `sets`: (what the names of all parts of one film have alike, {the numbers of a part: its place in `rows`})
    for m in entry.get("Media") or ():
        parts = [p for p in m.get("Part") or () if p.get("file")]
        if not parts or MADE in (path := parts[0]["file"].replace("\\", "/").casefold()) or f"/{BIN}/" in path:
            continue
        length = m.get("duration") or sum(p.get("duration") or 0 for p in parts)
        one = {"path": parts[0]["file"], "files": [[p["file"], p.get("size") or 0] for p in parts], "size": sum(p.get("size") or 0 for p in parts), "seconds": round(length / 1000), "width": m.get("width") or 0, "height": m.get("height") or 0, "video": str(m.get("videoCodec") or "").lower()[:20], "frames": str(m.get("videoFrameRate") or "").lower()[:10],
               "media": [m.get("id")], "hdr": [], "rate": 0, "sound": [], "talk": 0, "described": 0, "subs": [], "forced": [], "uneven": False, "told": False, "there": None, "other": False, "spot": "", "real": "", "since": 0, "names": 0, "holds": []}
        rest, numbers = _numbered(re.sub(r"\.\w+$", "", tail(one["path"])))
        if numbers:
            rest = re.split(r"[/\\]+", one["path"])[:-2], rest, len(numbers)
            mine = next((parts for known, parts in sets if known == rest and numbers not in parts), None)
            if mine is None:
                sets.append((rest, mine := {}))
            mine[numbers] = len(rows)
        rows.append(one)
    for first, *more in ([rows[parts[n]] for n in sorted(parts)] for _, parts in sets if _parted(parts)):
        for one in more:
            first.update({k: first[k] + one[k] for k in ("files", "size", "seconds", "media")})
            rows[next(n for n, v in enumerate(rows) if v is one)] = None
    return list(filter(None, rows))


def detailed(version, entry):
    """Puts in what only the page of one title in Plex tells: the picture, the sound and the subtitles of each file, and
    whether the file is still there. One that lies in several files has only what each of them has."""
    parts = [p for m in entry.get("Media") or () if m.get("id") in version["media"] for p in m.get("Part") or [{}]]
    there = [p.get("exists") for p in parts]
    version["there"] = False if any(x in (False, 0, "0") for x in there if x is not None) else True if there and None not in there else None
    told = [_told(p) for p in parts]
    if not told or None in told:
        return
    first, every = told[0], version["size"] * 8 / version["seconds"] if version["seconds"] else 0
    uneven = any({*map(str, t[k])} != {*map(str, first[k])} for t in told for k in ("hdr", "subs", "forced")) or any((t["talk"], t["described"], {s[0] for s in t["sound"]}) != (first["talk"], first["described"], {s[0] for s in first["sound"]}) for t in told)
    if len(told) > 1:   # of each language the best track in the file that has the poorest one
        names = dict.fromkeys(s[0] for s in first["sound"] if all(any(s[0] == o[0] for o in t["sound"]) for t in told))
        first = {**first, **{k: [x for x in first[k] if all(x in t[k] for t in told)] for k in ("hdr", "subs", "forced")}, **{k: min(t[k] for t in told) for k in ("talk", "described")}, "rate": min(t["rate"] for t in told),
                 "sound": [min((max((s for s in t["sound"] if s[0] == name), key=_good) for t in told), key=_good) for name in names]}
    version.update(first, told=True, uneven=uneven, rate=first["rate"] if 0 < first["rate"] <= 1.05 * every else 0)


def _told(part) -> dict | None:
    """What is in one file, or None when Plex did not look into it."""
    streams = part.get("Stream") or ()
    picture = next((s for s in streams if s.get("streamType") == 1), None)
    if not picture:
        return None
    bright = {"smpte2084": ["hdr10"], "arib-std-b67": ["hlg"]}.get(str(picture.get("colorTrc")), [])
    if picture.get("DOVIPresent"):   # some of these show wrong colours on a device that does not know them, and some are HDR10 as well. Where nobody told which, it is none
        bright = ["dv", *(bright if picture.get("DOVIBLCompatID") not in (None, 0, "0") else [])]
    sound, subs = ([s for s in streams if s.get("streamType") == n] for n in (2, 3))
    called = {id(s): f"{s.get('title') or ''} {s.get('extendedDisplayTitle') or ''}" for s in sound}
    spoken = [s for s in sound if SPOKEN.search(called[id(s)])]
    seen = sum(bool(DESCRIBED.search(called[id(s)])) for s in spoken)
    return {"hdr": bright, "rate": int(picture.get("bitrate") or 0) * 1000, "sound": [[tongue(s), str(s.get("codec") or "").lower()[:20], s.get("channels") or 0, _lossless(s)] for s in sound if s not in spoken], "talk": len(spoken) - seen, "described": seen,
            "subs": list(dict.fromkeys(tongue(s) for s in subs if not s.get("forced"))), "forced": list(dict.fromkeys(tongue(s) for s in subs if s.get("forced")))}


def _lossless(stream) -> bool:
    codec = str(stream.get("codec") or "").lower()
    return codec in LOSSLESS or codec.startswith("pcm") or codec.startswith("dca") and str(stream.get("profile") or "").lower().startswith("ma")


def key_of(kind, season, episode, rows) -> str:
    """The name of a group. It is made of its files, so that one of which a file has changed is another group, and what
    somebody decided about the old one is no word about it."""
    return hashlib.sha256("\n".join((kind, str(season), str(episode), *sorted(f"{path}\t{size}" for v in rows for path, size in v["files"]))).encode("utf-8", "replace")).hexdigest()[:12]


def look_at(version, folders):
    """Whether the files are still there, and which place on the disk they have: two names of one place are one file."""
    spots, real, ties, since = [], [], 0, 0
    for path, size in version["files"]:
        here = store.here(path, folders)
        try:
            about = os.stat(here)
        except FileNotFoundError:
            if os.path.isdir(os.path.dirname(os.path.dirname(here))):   # its share can be seen, and the file is not in it. When Plex says that it is, nobody knows
                version["there"] = None if version["there"] else False
            return
        except (OSError, ValueError):
            return
        if about.st_size != size:   # it was replaced since Plex looked at it, and what Plex told is about the one that was there
            version.update(there=None, other=True)
            return
        spots.append(f"{about.st_dev}:{about.st_ino}" if about.st_ino else "")   # some shares number nothing
        real.append(os.path.realpath(here))
        ties, since = max(ties, about.st_nlink), max(since, round(about.st_ctime))
    version.update(there=True, spot=" ".join(spots) if all(spots) else "", real="\n".join(real), since=since, names=ties)


class Index:
    """The files that Radarr and Sonarr have, by the end of their path and their size."""

    def __init__(self):
        self.files, self.films, self.by_number, self.series = defaultdict(list), {}, {}, {}
        self.paths = {}   # {its server and its number: where that says it is}

    def film(self, m):
        file = m.get("movieFile") if m.get("hasFile") else None
        self.films[str(m.get("tmdbId"))] = self.by_number[m["id"]] = {"of": m["id"], "title": m["title"], "titles": [m["title"], m.get("originalTitle")], "year": m.get("year") or 0, "language": (m.get("originalLanguage") or {}).get("name") or "", "min": m.get("runtime") or 0, "file": bool(file)}
        self._file("radarr", m["id"], file or {})

    def show(self, s, files):
        self.series[s["id"]] = {"of": s["id"], "title": s["title"], "titles": [s["title"], *(words(t.get("title")) for t in s.get("alternateTitles") or ())], "year": s.get("year") or 0, "language": (s.get("originalLanguage") or {}).get("name") or "", "min": s.get("runtime") or 0}
        for f in files:
            self._file("sonarr", s["id"], f)

    def _file(self, server, of, f):
        if f.get("path") and f.get("size") and f.get("id"):
            self.files[server, tail(f["path"]), f["size"]].append((of, f["id"]))
            self.paths[server, f["id"]] = f["path"]

    def of(self, server, version):
        """(its film or series, its number) of a version that the server has, or None. One that could be two files is none."""
        found = self.files.get((server, tail(version["path"]), version["size"]), ())
        return found[0] if len(found) == 1 else None

    def named(self, title, year):
        """The only series with this title."""
        plain = insights.plain(title)
        rows = [s for s in self.series.values() if insights.plain(s["title"]) == plain and (not year or not s["year"] or abs(s["year"] - year) <= 1)]
        return rows[0] if len(rows) == 1 else None


def group(entry, library, rows) -> dict:
    """One film or episode with its versions, as Plex calls it."""
    show = entry.get("type") == "episode"
    number = next((str(g["id"])[7:] for g in entry.get("Guid") or () if str(g.get("id", "")).startswith("tmdb://")), "") if not show else ""
    season, episode = (entry.get("parentIndex"), entry.get("index")) if show else (None, None)
    titles = [entry.get("grandparentTitle")] if show else [entry.get("title"), entry.get("originalTitle")]
    return {"key": key_of("series" if show else "films", season, episode, rows), "section": "series" if show else "films", "library": str(library), "plex": str(entry.get("ratingKey") or ""), "tmdb": number, "show": str(entry.get("grandparentRatingKey") or ""), "of": None, "title": words(titles[0]), "titles": [words(t) for t in titles if t],
            "year": (0 if show else entry.get("year") or 0), "season": season, "episode": episode, "name": words(entry.get("title")) if show else "", "language": "", "min": 0, "versions": rows}


def assign(groups, index, served):
    """Tells for each version whether its server has this file, and for each group what the server knows of the film or the
    series. `served` are the servers that there are. What cannot be told is None."""
    met, alike = {}, Counter()
    for g in groups:
        server = "radarr" if g["section"] == "films" else "sonarr"
        g["doubles"] = Counter((tail(v["path"]), v["size"]) for v in g["versions"])
        for v in g["versions"]:
            if g["doubles"][tail(v["path"]), v["size"]] == 1 and (f := index.of(server, v)):
                alike[server] += 1 if index.paths[server, f[1]] == v["path"] else -1
    for g in groups:
        films, rows, doubles = g["section"] == "films", g["versions"], g.pop("doubles")
        server = "radarr" if films else "sonarr"
        # Two that are called alike are told apart by their whole path, where most of the other files show that the server and
        # Plex call the places by the same names.
        found = [f if (f := index.of(server, v)) and (doubles[tail(v["path"]), v["size"]] == 1 or alike[server] > 0 and index.paths[server, f[1]] == v["path"]) else None for v in rows]
        first = next((f for f in found if f), None)
        about = index.films.get(g["tmdb"]) if films and g["tmdb"] else (index.by_number if films else index.series).get(first[0]) if first else None
        if first:   # it has one file for each film, and the others are not that one
            rest = False if not films or about and about["of"] == first[0] else None
        else:
            rest = False if server not in served or films and g["tmdb"] and not (about and about["file"]) else None
        for v, f in zip(rows, found):
            v["known"], v["file"] = True if f else rest, f[1] if f else 0
        if first and not films:
            met[g["library"], g["show"]] = about
        g["about"] = about
    for g in groups:
        about = g.pop("about") or met.get((g["library"], g["show"])) or (index.named(g["title"], g["year"]) if g["section"] == "series" else None)
        if about:
            g.update(of=about["of"], title=about["title"], titles=list(dict.fromkeys(t for t in (*about["titles"], *g["titles"]) if t)), year=about["year"] or g["year"], language=about["language"], min=about["min"])


# ---- what the name of a file says

def _bare(path) -> tuple:
    """(the name of a file without its ending, the folder whose name says what is in it)"""
    *above, name = re.split(r"[/\\]+", str(path))
    folder = next((f for f in reversed(above) if f and not SEASON.fullmatch(f)), "")
    return insights.unsigned(re.sub(r"\.\w{2,4}$", "", name)), insights.unsigned(folder)


def _plain(title) -> str:
    return re.sub(r"^(?:the|an?) (?=.)", "", insights.plain(title))


def _fits(title, known) -> bool:
    """Whether a name is one of the titles of a film, with nothing but a word about the cut behind it."""
    return any(title == k or title.startswith(k + " ") and all(w in MEANT or re.fullmatch(r"\d+(?:th|st|nd|rd)", w) for w in title[len(k):].split()) for k in known)


def episodes_in(name):
    """(season, its episodes) as the name of a file tells them, or None."""
    found = EPISODE.search(name)
    if not found:
        return None
    if found[4]:
        return int(found[4]), frozenset([int(found[5])])
    if found[6]:
        return int(found[6]), frozenset(range(int(found[7]), int(found[8] or found[7]) + 1)) or frozenset([int(found[7])])
    first, more = int(found[2]), [(mark, int(n)) for mark, n in re.findall(r"(e|-)(\d{1,4})", re.sub(r"-[ ._]?e", "-", found[3].lower()))]
    out = {first}
    for mark, n in more:
        out |= set(range(max(out), n + 1)) if mark == "-" and 0 < n - max(out) < 50 else {n}
    return int(found[1]), frozenset(out)


def _loose(name, known) -> str:
    """The title in the name of a file that has no year, when it is another one than that of the film: the second part can lie
    in the folder of the first. Short names, which groups make up for their files, say nothing."""
    out, end = [], 0
    for m in re.finditer(r"[^\W_]+", name):
        low = m[0].casefold()
        if MADE_OF.fullmatch(low) or ENDS.fullmatch(low) or m[0].title() in LANGUAGES:
            break
        out.append(m[0])
        end = m.end()
    title, words_ = _plain(" ".join(out)), {w for k in known for w in k.split()}
    if not title or _fits(title, known) or title in NOTHING or title.isdigit() or re.fullmatch(r"[^\s._-]+(?:-[^\s._-]+)+", name[:end]):
        return ""
    return "" if len(out) == 1 and (title in words_ or not out[0][0].isupper()) else title


def _named(version, about, known) -> tuple:
    """(what its name calls it, the year in it or 0, the season and the episodes in it or None). The name of the file goes
    before that of its folder."""
    name, folder = _bare(version["path"])
    if about["season"] is None:
        title, year = next((found for text in (name, folder) if (found := insights.named(text))[0]), ("", 0))
        if title and not insights.named(name)[0] and (other := _loose(name, known)):
            return other, year, None
        if not title and any(text == k or text.startswith(k + " ") and ((word := text[len(k):].split()[0]) in MEANT or MADE_OF.fullmatch(word)) for k in known for text in (_plain(name), _plain(folder))):
            title = known[0]
        return _plain(title), year, None
    found, mark = episodes_in(name), EPISODE.search(name)
    before = name[:mark.start()] if mark else ""
    before = before.partition("[")[0] if mark and mark[6] else before   # there the quality stands in brackets before the number
    text = before if re.search(r"[^\W_]", before) else folder
    year = next((int(y[0]) for y in reversed(list(insights.YEAR.finditer(text))) if y.start() > 1), 0)
    return _plain(re.sub(rf"(?<!\d){year}(?!\d)", " ", text) if year else text), year, found


def strangers(rows, about) -> tuple:
    """({why it may be something else: what is told of it}, for each version whether its name says that it is this film or
    episode). Plex puts two films together when it takes one for the other, and then none of them is a copy. Names in
    another language prove nothing as long as all of them say the same."""
    known = list(dict.fromkeys(filter(None, map(_plain, (*about["titles"], *(re.sub(r"\s*\(\d{4}\)$", "", t) for t in about["titles"]))))))
    names, doubts, sure = [_named(v, about, known) for v in rows], {}, []
    place, since = (about["season"], about["episode"]), about["year"] or min((n[1] for n in names if n[1]), default=0)
    for v, (title, year, found) in zip(rows, names):
        fits = bool(title) and _fits(title, known)
        if year and abs(year - since) > 1:
            doubts["other_year"], fits = {"year": str(year)}, False
        if title and not fits and "other_year" not in doubts and len({n[0] for n in names}) > 1:
            doubts["other_title"] = {"title": title}
        if place[0] is not None:
            right = bool(found) and place[0] == found[0] and place[1] in found[1]
            if found and not right and len({n[2] and (n[2][0], *sorted(n[2][1])) for n in names}) > 1:
                doubts["other_episode"] = {"episode": f"S{found[0]:02}" + "".join(f"E{e:02}" for e in sorted(found[1])[:4])}
            if not found and not v["known"]:
                doubts["nameless"] = {}
            fits = fits and right
        elif not title and not v["known"]:
            doubts["nameless"] = {}
        sure.append(fits)
    return doubts, sure


def cuts_in(version, about) -> set:
    """Which cut of a film its names tell, apart from what belongs to its title."""
    def told(text):
        return {name for m in CUT.finditer(text) for n, name in enumerate(CUTS) if m[f"c{n}"]}
    return told(" ".join(_bare(version["path"]))) - {c for t in about["titles"] for c in told(t)}


# ---- one version beside another one

def lines(v) -> int:
    """The resolution of a picture by its width, since a wide film has fewer lines than its name says. Only one that is
    narrow, as the films of old are, is known by its height."""
    return next((n for n, wide, high in ((2160, 3200, 2000), (1080, 1800, 1000), (720, 1200, 700)) if v["width"] >= wide or v["height"] >= high), 480)


def sharp(v) -> str:
    return insights.sharp({"resolution": lines(v)})


def _every(v) -> float:
    """Bits a second of the whole file, with the sound."""
    return v["size"] * 8 / v["seconds"] if v["seconds"] else 0


def flow(v) -> tuple:
    """Bits a second of the picture alone, at least and at most. Plex tells them of most files. Of another one only the data
    of everything together is known, and what its sound needs of that is between what such tracks have at least and at most."""
    if v["rate"]:
        return v["rate"], v["rate"]
    loud, faint = (sum(n) for n in zip((0, 0), *((LOUD * max(s[2], 1), FAINT * s[2]) if s[3] else (NOISY, QUIET * s[2]) for s in v["sound"]), (NOISY * (v["talk"] + v["described"]), 0)))
    return max(0, _every(v) - loud), max(0, _every(v) - faint)


def rate(v) -> float:
    """How much data the picture has, counted as if each were made the same way."""
    return sum(flow(v)) / 2 * sum(WEIGHT.get(v["video"], (1, 1))) / 2


def richer(a, b) -> tuple:
    """How many times as much data as that of `b` the picture of `a` has, at least and at most, counted as if both were made the
    same way. With the same sound in both the whole files say it."""
    if not a["seconds"] or not b["seconds"] or not b["size"]:
        return 0, float("inf")
    alike = not (a["rate"] and b["rate"]) and a["talk"] + a["described"] == b["talk"] + b["described"] and sorted(s[1:] for s in a["sound"]) == sorted(s[1:] for s in b["sound"])
    (least, most), (fewest, highest) = [(_every(v), _every(v)) if alike else flow(v) for v in (a, b)]
    (low, high), (few, many) = [WEIGHT.get(v["video"], (1, 1)) if a["video"] != b["video"] else (1, 1) for v in (a, b)]
    return least * low / (highest * many) if highest else 0, most * high / (fewest * few) if fewest else float("inf")


def _finer(b, a) -> bool:
    """Whether its picture has more in it although both go by the same name, as 1440 lines beside 1080."""
    return lines(b) == lines(a) and b["width"] > FINER * a["width"] and b["height"] > FINER * a["height"]


def speaks(v, language):
    """Whether it has the sound of the original: True, False, or None when nobody can tell. A track without a language may
    be just that one."""
    codes, heard = LANGUAGES.get(language), [s[0] for s in v["sound"]]
    if not codes or not v["told"] or not heard:
        return None
    if any(LANGUAGES.get(name, frozenset()) & codes for name in heard):
        return True
    near = {OWN["yue"], OWN["nan"]} if language == "Chinese" else set()   # the catalogues call the original of a film in one of these by the larger name as well
    return False if all(name in LANGUAGES or name in OWN.values() and name not in near for name in heard) else None


def even(a, b) -> bool:
    """Whether two of them have the same length. A film that was made for television runs a little faster, and then the shorter
    one has the pictures in a second that it has there, and the other one has not."""
    short, long = sorted((a, b), key=lambda v: v["seconds"])
    less_, most = short["seconds"], long["seconds"]
    return most - less_ <= max(EVEN * most, min(60, 2 * EVEN * most)) or bool(less_) and abs(most / less_ - PAL) < .003 and short["frames"] in FAST and long["frames"] not in ("", *FAST)


def apart(a, b) -> bool:
    short, long = sorted((a["seconds"], b["seconds"]))
    return long - short > APART * long


def whole(v, about) -> bool:
    """Whether it is as long as the catalogue says. Of a series that has one number for all its episodes, and it proves nothing."""
    return about["season"] is None and bool(about["min"]) and abs(v["seconds"] / 60 - about["min"]) <= FITS * about["min"]


def _alike(one, other) -> bool:
    """Whether two names stand for one language."""
    return one == other or bool(LANGUAGES.get(one, frozenset()) & LANGUAGES.get(other, frozenset()))


def _good(track) -> tuple:
    return bool(track[3]), track[2]


def _best(v, language):
    """Its best track, of those in the original language when there are any, or None."""
    return max([s for s in v["sound"] if s[0] and _alike(s[0], language)] or v["sound"], key=_good, default=None)


def _called(track) -> str:
    channels = {1: "1.0", 2: "2.0", 3: "2.1", 6: "5.1", 7: "6.1", 8: "7.1"}.get(track[2], track[2] or "")
    return f"{'DTS-HD MA' if track[3] and track[1].startswith('dca') else 'PCM' if track[1].startswith('pcm') else HEARD.get(track[1], track[1].upper())} {channels}".strip()


def heard(v, language) -> str:
    """Its best track in words, "TrueHD 7.1", or "" when nobody told of any."""
    best = _best(v, language)
    return _called(best) if best else ""


def _unmatched(b, a):
    """(a track of `b` that no track of `a` in the same language is as good as, the best of those), or None. A language that `a`
    has not at all is another matter, and one that is not named can be any of them. Of a sound that comes from all sides one
    channel more or less makes no better one."""
    for track in sorted(b["sound"], key=_good, reverse=True):
        beside = [s for s in a["sound"] if not track[0] or _alike(s[0], track[0])]
        if beside and not any((s[2] >= track[2] or track[2] > 5 and s[2] + 1 >= track[2]) and (s[3] or not track[3]) for s in beside):
            return track, max(beside, key=_good)
    return None


def data(v) -> dict:
    """What a page shows of it: how it was made, and its data in Mbit/s, which is that of the `whole` file with the sound when
    nobody told that of the picture."""
    return {"codec": CODEC.get(v["video"], v["video"].upper()), "rate": round((v["rate"] or _every(v)) / 1e6, 1), "whole": not v["rate"]}


def _places(pairs) -> list:
    return [f"S{season:02}E{episode:02}" for season, episode in sorted(pairs)][:6]


def beyond(b, a, about) -> tuple:
    """What the version `b` has that `a` has not, and what it may have: ({why: details}, {why: details}). Only when both are
    empty is `b` superfluous beside `a`. In the details `has` is about `b`, and `other` about `a`."""
    sure, maybe, language = {}, {}, about["language"]
    if b["guarded"] and b["held"]:
        sure["private_keeps"] = {}
    elif b["guarded"]:   # its torrent is gone, so nobody counts on it any more, and it stays all the same
        sure["private_once"] = {}
    elif b["guarded"] is None:
        maybe["torrent_unsure"] = {}
    if a["damaged"]:
        sure["other_damaged"] = {}
    if a["there"] is not True:
        maybe["unseen"] = {}
    if more := b["holds"] - a["holds"]:   # not how many there are: two files with two episodes each need not have the same ones
        sure["several"] = {"episodes": _places(more)}
    elif b["holds"] != a["holds"]:
        sure["alone"] = {"episodes": _places(b["holds"])}
    original, other = speaks(b, language), speaks(a, language)
    mine, theirs = [list(dict.fromkeys(filter(None, (s[0] for s in v["sound"])))) for v in (b, a)]
    twins = _twins(a, b)
    unnamed = any(not s[0] for s in b["sound"]) and not twins
    if b["uneven"]:
        maybe["parts_differ"] = {}
    if original and not other:
        sure["original"] = {"language": language}
    elif original is None and not other and not twins and (unnamed or not b["sound"] or language and not set(mine) <= set(theirs)):
        if language:
            maybe["maybe_original"] = {"language": language}
        else:
            maybe["sound_unsure"] = {}
    more = [name for name in mine if name not in theirs and not (original and LANGUAGES.get(name, frozenset()) & LANGUAGES[language])]
    if more:
        sure["more_sound"] = {"languages": more}
    elif unnamed and not maybe.keys() & {"maybe_original", "sound_unsure"}:   # also the only one: it can be a dub, and that is a language of its own
        maybe["unnamed_sound"] = {}
    if found := _unmatched(b, a):
        sure["better_sound"] = {"has": _called(found[0]), "other": _called(found[1])}
    if b["talk"] > a["talk"] or b["described"] > a["described"]:
        sure["commentary"] = {}
    if lines(b) > lines(a):
        sure["sharper"] = {"has": sharp(b), "other": sharp(a)}
    elif _finer(b, a):
        sure["sharper"] = {"has": f"{b['width']}\u00d7{b['height']}", "other": f"{a['width']}\u00d7{a['height']}"}
    least, most = richer(b, a) if lines(b) <= lines(a) else (0, 0)
    if most > (enough := MORE if lines(b) == lines(a) else PADDED):
        if least > enough:
            sure["denser"] = {"has": data(b), "other": data(a)}
        else:
            maybe["codec_unsure" if b["video"] != a["video"] else "data_unsure"] = {"has": data(b), "other": data(a)}
    if bright := [h for h in b["hdr"] if h not in a["hdr"]]:
        sure["hdr"] = {"hdr": bright}
    elif a["hdr"] == ["dv"] != b["hdr"]:
        sure["plain_picture"] = {}
    if about["season"] is not None and lines(b) == 1080 and b["holds"] == a["holds"]:
        if a["size"] > (MORE if lines(a) > 1080 else SLIM) * b["size"]:
            sure["slim"] = {"bytes": a["size"] - b["size"]}
        elif lines(a) > 1080:
            sure["wished"] = {}
    read = [name for name in b["reads"] if name and name not in a["reads"]]
    if read or b["reads"] and not a["reads"]:
        sure["subtitles"] = {"languages": read}
    elif "" in b["reads"] and not (twins and a["reads"] == b["reads"]):   # also when the other one has such as well: nobody knows that they are the same
        maybe["unnamed_subtitles"] = {}
    if signs := [name for name in b["signs"] if name and name not in (*a["signs"], *a["reads"])]:
        sure["forced"] = {"languages": signs}
    elif "" in b["signs"] and not (twins and a["signs"] == b["signs"]):
        maybe["unnamed_subtitles"] = {}
    if b["holds"] == a["holds"]:   # one episode and a file with two of them have two lengths, and that says nothing
        if apart(a, b):
            full, rest = whole(b, about), whole(a, about)
            if full and b["seconds"] > a["seconds"]:
                sure["full"] = {"minutes": _minutes(b, a)}
            elif full or rest and b["seconds"] > a["seconds"]:
                sure["cut"] = {"minutes": _minutes(b, a)}
            elif not rest:
                maybe["lengths"] = {"minutes": _minutes(b, a)}
        elif not even(a, b):
            sure["cut"] = {"minutes": _minutes(b, a)}
    if b["cuts"] != a["cuts"]:
        sure["edition"] = {"cuts": sorted(b["cuts"] ^ a["cuts"])}
    if b["known"] is not False and not _proven(a, b, about):
        maybe["server_knows" if b["known"] else "server_unsure"] = {}
    return sure, maybe


def _twins(a, b) -> bool:
    """Whether two files are one and the same, copied to another place: what one of them does not say of its sound is the same
    in the other one."""
    return bool(b["size"]) and all(a[k] == b[k] for k in ("size", "seconds", "width", "height", "video", "frames", "sound", "talk", "described"))


def _minutes(a, b) -> int:
    return max(1, round(abs(a["seconds"] - b["seconds"]) / 60))


def _proven(a, b, about) -> bool:
    """Whether `a` is so surely the better one that even the file which Radarr or Sonarr knows is not needed beside it."""
    language = about["language"]
    better = lines(a) > lines(b) or lines(a) == lines(b) and richer(a, b)[0] >= SURELY or speaks(b, language) is False or b["damaged"] or whole(a, about) and apart(a, b) and b["seconds"] < a["seconds"]
    return bool(a["told"] and a["there"] and not a["damaged"] and a["named"] and speaks(a, language) and (whole(a, about) or even(a, b)) and better)


# Why one is the lesser of two, by what the other one has beyond it.
LESS = {"original": "dub", "more_sound": "lacks_sound", "better_sound": "poorer_sound", "sharper": "lower", "denser": "thinner", "hdr": "no_hdr", "subtitles": "lacks_subtitles", "full": "short", "several": "fewer", "slim": "larger", "other_damaged": "damaged"}


def less(b, a, about) -> dict:
    """What of `a` is missing in `b`."""
    out = {}
    for code, more in beyond(a, b, about)[0].items():
        if code in LESS:
            name, told = LESS[code], {**{k: v for k, v in more.items() if k not in ("has", "other")}, **({"has": more["other"], "other": more["has"]} if "has" in more else {})}
            if code == "original" and speaks(b, about["language"]) is not False:   # either it does not say what it speaks, or it does, and that is next to the original
                name, told = ("lacks_sound", {"languages": [about["language"]]}) if b["sound"] and all(s[0] for s in b["sound"]) else ("language_unsure", told)
            if "languages" in told and name in out:
                told["languages"] = [*out[name]["languages"], *told["languages"]]
            out[name] = told
    return out


# ---- the verdict

def _rank(v, about) -> tuple:
    """The better one of two is the one to watch. That one of a private tracker stays as well has nothing to do with it. An
    episode is wished for in 1080p."""
    return (not v["damaged"], {True: 2, None: 1, False: 0}[speaks(v, about["language"])], v["full"], lines(v) if about["season"] is None or lines(v) != 1080 else 9999, len(v["hdr"]), round(rate(v) / 1e5), bool(v["guarded"]), bool(v["known"]), v["size"], -v["n"])


def _first(rows, about) -> dict:
    """The best of them. More colours do not make up for a picture with less than half of the data."""
    best = max(rows, key=lambda v: _rank(v, about))
    return max((v for v in rows if _rank(v, about)[:4] == _rank(best, about)[:4] and richer(v, best)[0] > TWICE), key=rate, default=best)


def _one_place(a, b):
    """Whether two versions are one file: True, False, or None when nobody can see that. Files of another size are two. One
    that is reached over two shares has another number on each, but it changed last at the same moment."""
    if a["spot"] and a["spot"] == b["spot"]:
        return True
    if a["size"] != b["size"]:
        return False
    disks = [[place.split(":")[0] for place in v["spot"].split()] for v in (a, b)]
    return False if all(disks) and (disks[0] == disks[1] or abs(a["since"] - b["since"]) > 2) else None


def judge(about, rows) -> dict:
    """What can be said of the versions of one film or episode. `about` has its `titles`, `year`, `season`, `episode`,
    `language` and its length in `min`; each version has, besides what Plex tells, whether its server knows it (`known`),
    whether it is of a private tracker (`guarded`), whether a torrent has the same data (`held`), and whether it is `damaged`.
    `holds` are the episodes in it, [season, number], as Plex tells them; what its name says is put to that here.

    The verdict is "one" when one of them is superfluous, "both" when each has something the others have not, "same" when they
    are one file, and "doubt" when something is not certain, with the reasons in `why`. A version has a `mark`: "best",
    "stays", "extra" for a superfluous one, "same" for another name of one that is there, and "doubt". Its `why` are reasons
    for it (`good`), against it (not `good`), and such as leave it open (None). `beside` is the number of the one that has all
    that a superfluous one has. `frees` is what the disk would have more without it, None when nobody knows."""
    doubts, named = strangers(rows, about)
    doubts.update({"changed": {}} if about.get("changed") else {})
    rows = [{**v, "n": n, "named": sure, "cuts": cuts_in(v, about), "reads": v["subs"], "signs": v["forced"], "why": [], "mark": "", "frees": 0, "beside": None} for n, (v, sure) in enumerate(zip(rows, named))]
    for v in rows:
        found = episodes_in(_bare(v["path"])[0]) if about["season"] is not None else None
        v["holds"] = frozenset() if about["season"] is None else frozenset((s, e) for s, e in ((about["season"], about["episode"]), *v["holds"], *(((found[0], e) for e in found[1]) if found else ())) if e is not None)   # a show that goes by the day has no numbers
        v["several"] = max(1, len(v["holds"]))
        v["full"] = not any(apart(v, o) and v["seconds"] < o["seconds"] and whole(o, about) for o in rows)
        doubts.update({"no_length": {}} if not v["seconds"] else {}, **({"untold": {}} if not (v["told"] and v["width"] and v["height"] and v["video"] and all(s[2] for s in v["sound"])) else {}))
        if v["other"]:   # all that is known is about a file that is not there any more
            doubts["other_file"] = {}
    files, heads = [], []
    for v in sorted(rows, key=lambda v: _rank(v, about), reverse=True):
        same = [_one_place(v, f[0]) for f in files]
        if True in same:
            files[same.index(True)].append(v)
            continue
        if None in same:
            doubts["one_place"] = {}
        files.append([v])
    for names in files:   # one file is guarded and held whichever of its names that is known by, and the name that its server knows stands for it
        head, *others = sorted(names, key=lambda v: v["known"] is not True)
        for fact in ("guarded", "held"):
            one = next((x for x in (True, None) if x in [v[fact] for v in names]), False)
            for v in names:
                v[fact] = one
        head.update({k: frozenset().union(*(v[k] for v in names)) for k in ("holds", "cuts")}, others=len({v["real"] or v["path"] for v in names}) - 1)
        head.update({k: list(dict.fromkeys(x for v in names for x in v[k])) for k in ("reads", "signs")})   # subtitles can lie beside one of the names alone
        heads.append(head)
        for v in others:
            v.update(mark="same", why=[{"code": "same", "good": None}])
    if len(heads) == 1:
        heads[0].update(mark="best")
        return _verdict("same", {}, rows, about)
    pairs = {(b["n"], a["n"]): beyond(b, a, about) for b in heads for a in heads if a is not b}
    far = [maybe["lengths"] for _, maybe in pairs.values() if "lengths" in maybe]
    if far:
        doubts["lengths"] = max(far, key=lambda d: d["minutes"])
    gone, stays = {}, list(heads)
    for b in reversed(heads) if not doubts else ():
        over = next((a for a in stays if a is not b and not any(pairs[b["n"], a["n"]])), None)
        if over:
            gone[b["n"]] = over
            stays.remove(b)
    for b in [h for h in heads if h["n"] in gone]:   # the one it was held against may have gone after it
        over = next((a for a in stays if not any(pairs[b["n"], a["n"]])), None)
        if over:
            gone[b["n"]] = over
        else:
            stays.append(b)
            del gone[b["n"]]
    best, left = _first(stays, about), {}
    for v in heads:
        beside, sure, maybe, lacks = gone.get(v["n"], best), {}, {}, {}
        if v is best:   # what it has beyond all others, and what it lacks or nobody knows beside those that stay as well
            for o in (o for o in heads if o is not v):
                sure = {**pairs[v["n"], o["n"]][0], **sure}
                if o["n"] not in gone:
                    maybe, lacks = {**pairs[v["n"], o["n"]][1], **maybe}, {**less(v, o, about), **lacks}
        else:
            (sure, maybe), lacks = pairs[v["n"], beside["n"]], less(v, beside, about)
        v["mark"] = "doubt" if doubts else "best" if v is best else "extra" if v["n"] in gone else "stays"
        v["why"] = [{"code": code, "good": good, **more} for table, good in ((sure, True), (maybe, None), (lacks, False)) for code, more in table.items() if code not in doubts]
        if v["mark"] == "extra":
            v["beside"] = beside["n"]
            v["frees"] = 0 if v["held"] or v["names"] > v["others"] + 1 else None if v["held"] is None or not v["names"] else v["size"]   # `names` is 0 when nobody could see the file
            v["why"] = (v["why"] or [{"code": "equal", "good": False}]) + ([{"code": "held" if v["held"] else "linked", "good": None}] if v["frees"] == 0 else [{"code": "both_names", "good": None}] if v["others"] else [])
        elif v["mark"] == "stays" and not sure:
            left[v["n"]] = maybe
    for v in heads:   # only what nobody knows keeps it from being superfluous
        v["mark"] = "doubt" if v["n"] in left else v["mark"]
    if left and not gone:
        doubts = {code: more for maybe in left.values() for code, more in maybe.items()}
    return _verdict("doubt" if doubts else "one" if gone else "both", doubts, rows, about)


WAITS = {"untold", "unseen", "torrent_unsure", "server_unsure", "no_length", "changed", "other_file"}   # what the next reading may tell
SPLIT = {"other_title", "other_year", "other_episode"}


def _verdict(verdict, doubts, rows, about) -> dict:
    advice = "" if verdict != "doubt" else "split" if SPLIT & doubts.keys() else "compare" if "lengths" in doubts else "wait" if doubts.keys() <= WAITS else "look"
    gone = [v for v in rows if v["mark"] == "extra"]
    return {"verdict": verdict, "why": [{"code": code, **more} for code, more in doubts.items()], "advice": advice, "better": better(rows, about), "frees": sum(v["frees"] or 0 for v in gone), "unknown": sum(v["frees"] is None for v in gone), "rows": rows}


def better(rows, about) -> dict:
    """{what is compared: the versions that have the best of it}, without what all of them have alike. The data is that which the
    page shows, and is compared only where it says something: with one codec, and not of one with the sound and one without.
    "full" are those that are as long as the catalogue says, and where none is, the longest have "length"."""
    longest, full = max(rows, key=lambda v: v["seconds"]), [whole(v, about) for v in rows]
    told = [data(v)["rate"] if len({(o["video"], bool(o["rate"])) for o in rows}) == 1 else 0 for v in rows]
    values = {"picture": [lines(v) for v in rows], "hdr": [len(v["hdr"]) for v in rows], "data": [n * MORE >= max(told) for n in told], "language": [speaks(v, about["language"]) is True for v in rows],
              "sound": [_good(_best(v, about["language"]) or ("", "", 0, False)) for v in rows], "subtitles": [len([s for s in v["subs"] if s]) for v in rows], **({"full": full} if any(full) else {"length": [even(v, longest) for v in rows]})}
    return {name: [n for n, x in enumerate(row) if x == max(row)] for name, row in values.items() if min(row) != max(row)}


# ---- what the desk knows of it

def sound(table) -> dict:
    """The book as it was written, or an error when it is none. Every group is judged once for that: one that somebody edited
    badly would otherwise break each page that has a number of it."""
    if table["format"] != FORMAT or not isinstance(table["url"] + table["machine"], str) or not 0 < table["taken"]:
        raise ValueError("another format")
    for g in table["groups"]:
        if not re.fullmatch(r"[0-9a-f]{12} \d* (?:films|series) \d+", f"{g['key']} {g['plex']} {g['section']} {g['library']}") or len(g["versions"]) < 2 or not all(type(v["file"]) is int and v["size"] == sum(size for _, size in v["files"]) for v in g["versions"]):
            raise ValueError("a group that is none")
        judge(g, [{**v, "guarded": None, "held": None, "damaged": False} for v in g["versions"]])
    return table


class Copies:
    """Answers from what was found in Plex last. What belongs to a torrent and where a file came from is put to it here,
    since both can change at any moment; the verdicts are made anew only when something of it did."""

    def __init__(self, desk, refused):
        self.desk, self.refused = desk, refused
        self.lock = threading.RLock()
        self.table, self.stamp, self.made, self.looked, self.library, self.turn = {}, None, (None, []), None, None, 0
        self.sizes, self.changed, self.next, self.later, self.closed = self._kept(), False, 0, {}, False   # `sizes`: {hash of a torrent: the sizes of its larger files}
        self.began, self.saved, self.failed, self.mute = None, 0, 0, Counter()   # how often in a row no answer came, and how often for a torrent
        self.trouble = lambda words: None   # the log of the package, once the pages are served

    @property
    def path(self):
        return self.desk._path("copies.json")

    def book(self) -> dict:
        """What was written last. A program of its own writes the file, so it is looked at each time. One that is missing,
        damaged, from another version or from another Plex is nothing to worry about: it is made again."""
        about, plex = None, self.desk.settings["servers"].get("plex") or {}
        with contextlib.suppress(OSError):
            about = os.stat(self.path)
        stamp = about and (about.st_mtime_ns, about.st_size)
        with self.lock:
            if stamp != self.stamp:
                try:
                    self.table, self.stamp = sound(store.read_json(self.path, {})) if about else {}, stamp
                except OSError:   # it cannot be opened just now, and what it said before is still true
                    pass
                except (store.Damaged, LookupError, TypeError, ValueError, AttributeError, ArithmeticError):
                    self.table = {}
                    with contextlib.suppress(OSError):
                        os.remove(self.path)
            return self.table if self.table and plex.get("url") == self.table["url"] and self.desk.has("plex") else {}

    def groups(self) -> list:
        """Those of the libraries that are chosen now. What lies in two of them is one all the same, and what was put into the
        bin since Plex was read is none."""
        plex, table = self.desk.settings["servers"].get("plex") or {}, self.book()
        mine = {"films": set(plex.get("films", ())) - set(plex.get("videos", ())), "series": set(plex.get("more", ()))}
        groups, away = [g for g in table.get("groups", ()) if g["library"] in mine[g["section"]]], self.desk.bins.away(table.get("taken", 0))
        if away:
            groups = [g if len(left) == len(g["versions"]) else {**g, "versions": left, "key": key_of(g["section"], g["season"], g["episode"], left)} for g in groups
                      if len(left := [v for v in g["versions"] if not all((path, size) in away for path, size in v["files"])]) > 1]
        return list({g["key"]: g for g in reversed(groups)}.values())[::-1]

    def judged(self, faulty=frozenset()) -> list:
        """Every group with its verdict. `faulty` are the files, (server, number), that a check could not read. Nobody is
        asked anything: the torrents are those that were told last."""
        groups, library, keeper = self.groups(), self.desk.shelf.books(), self.desk.torrents
        if keeper.ready():
            keeper._known()   # which of them are guarded may have been chosen anew
        looked = self.stamp, self.turn, library.taken, len(library.films), keeper.ready(), keeper.era, keeper.seen, keeper.taken, keeper.silent, self.desk.origins.version(), faulty, tuple(g["key"] for g in groups)
        with self.lock:
            if self.looked == looked and library is self.library:
                return self.made[1]
        facts, changed = tuple(self._facts(groups, faulty)), frozenset(g["key"] for g in groups if self._moved(g, library))
        version = looked[0], facts, changed, looked[-1]
        with self.lock:
            if self.made[0] == version:
                self.looked, self.library = looked, library
                return self.made[1]
        out, at = [], 0
        for g in groups:
            rows = [{**v, **dict(zip(("guarded", "held", "torrents", "sure", "whose", "damaged"), f))} for v, f in zip(g["versions"], facts[at:])]
            at += len(rows)
            out.append({**{k: v for k, v in g.items() if k != "versions"}, **judge({**g, "changed": g["key"] in changed}, rows)})
        with self.lock:
            self.made, self.looked, self.library = (version, out), looked, library
        return out

    @staticmethod
    def _moved(g, library) -> bool:
        """Whether the server has another file by now than the one that Plex was compared with."""
        mine, known = {v["file"] for v in g["versions"] if v["known"]}, [v["known"] for v in g["versions"]]
        if g["section"] == "series":
            return not mine <= set((library.series.get(g["of"]) or {}).get("ids", mine))
        file = ((library.all.get(g["of"]) or {}).get("file") or {}).get("id") if g["of"] in library.all else next(iter(mine), None)
        return file not in mine if mine else file is not None and not any(k is None for k in known)

    def _facts(self, groups, faulty):
        """Of each version: whether it is of a private tracker, whether a torrent has the same data, which torrents these are,
        of which of them that is certain, which are guarded, and whether it is damaged. A torrent has a file when one of its
        files has the same size to the byte or when the history says so, and as long as it has not told its files also when it
        has its name. While there is one of those that is large enough, or nobody knows the torrents at all, nothing is certain,
        also of a file that came by Usenet: a torrent can share it since. Only without a Transmission there is nobody to ask."""
        keeper, origins = self.desk.torrents, self.desk.origins.book()
        known = keeper.ready() and bool(keeper.taken) and not keeper.silent
        rows = keeper._known() if keeper.ready() else {}
        by_size, by_name, dark, dim = defaultdict(list), defaultdict(list), 0, 0
        for number, row in rows.items():
            sizes = self.sizes.get(number)
            for size in sizes or ():
                by_size[size].append(number)
            if sizes is None:
                by_name[row["name"].casefold()].append(number)
                dim, dark = max(dim, row["size"]), max(dark, row["size"] if row["guarded"] else 0)
        for g in groups:
            server = "sonarr" if g["section"] == "series" else "radarr"
            for v in g["versions"]:
                found = {n for _, size in v["files"] for n in by_size.get(size, ())}
                line = origins.of_file(server, v["file"], g["of"], size=v["size"]) if v["file"] else None
                if line and line["download"] in rows:
                    found.add(line["download"])
                sure = tuple(sorted(found))
                for path, _ in v["files"]:
                    name = re.split(r"[/\\]+", path.casefold())[-1]
                    found.update(n for word in (name, *map(str.casefold, _bare(path))) for n in by_name.get(word, ()))
                least = min(size for _, size in v["files"])
                whose, usenet = tuple(sorted(n for n in found if rows[n]["guarded"])), bool(line) and line["kind"] == "usenet"
                told = known and least >= LEAST   # of a smaller file no torrent is asked
                private = bool(line) and (line["guarded"] or line["private"] and not line["site"])   # it was seen that it is a private one, and nobody wrote down which
                guarded = True if whose or private else False if told and dark < least or usenet and not keeper.ready() else None
                held = True if found else False if told and dim < least or usenet and not keeper.ready() else None
                yield guarded, held, tuple(sorted(found)), sure, whose + (("",) if private else ()), (server, v["file"]) in faulty

    # ---- which files a torrent has

    def _kept(self) -> dict:
        try:
            table = store.read_json(self.desk._path("torrent-files.json"), {})
            return {str(n): tuple(int(size) for size in sizes) for n, sizes in table["sizes"].items()} if table.get("format") == FORMAT else {}
        except (store.Damaged, OSError, LookupError, TypeError, ValueError, AttributeError, ArithmeticError):   # they are asked again, a few at a time
            return {}

    def round(self):
        """Every few seconds, and nearly always there is nothing to do: what is in a torrent never changes, so each is asked
        for its files once, some at a time and with a pause, since Transmission does nothing else meanwhile. Nobody is asked
        as long as there are no copies that it would matter for."""
        keeper, now = self.desk.torrents, self.desk.clock()
        self.began = now if self.began is None or self.began > now else self.began   # the clock can be set back
        if self.closed or now - self.began < CALM or not keeper.ready() or now < max(self.next, keeper.rest) and self.next - now <= HOUR or not self.groups():
            return
        rows, era = keeper.rows, keeper.era
        wanted = sorted({v["size"] for g in self.groups() for v in g["versions"]})

        def far(size):   # one that is hardly larger than a copy is most likely the torrent of it, and whoever looks wants to know that first
            near = bisect_right(wanted, size)
            return not near or size - wanted[near - 1] > size / 50
        new = sorted((n for n in rows if n not in self.sizes and not 0 < self.later.get(n, 0) - now <= 2 * DAY), key=lambda n: (self.mute[n], far(rows[n]["size"])))
        new = [n for n in new if self.mute[n] == self.mute[new[0]]][:max(1, FILLED >> self.mute[new[0]])] if new else []
        if not new:
            return self._save(rows)
        if keeper._server().at:   # somebody waits for a long answer of it
            return
        began = time.monotonic()
        try:
            found = keeper.sizes(new, LEAST)
        except Silent:   # it may be one of these that it cannot answer for, so the next are others, and these come back later and in smaller parts
            now = self.desk.clock()   # it can have taken minutes
            self.next, self.failed = now + min(HOUR, LATER / 10 * 2**min(self.failed, 9)), self.failed + 1
            for h in new:
                self.later[h] = now + min(DAY, LATER / 2 * 2**min(self.mute[h], 9))
            self.mute.update(new)
            return
        self.failed, now = 0, self.desk.clock()
        self.next = now + min(LATER, max(PAUSE, TIMES * (time.monotonic() - began)))
        if era == keeper.era:
            with self.lock:
                self.sizes = {**self.sizes, **{n: tuple(sizes) for n, sizes in found.items() if n in rows}}
                self.changed, self.turn = self.changed or bool(found), self.turn + 1
                self.later.update({n: now + LATER for n in new if n not in found})
            if not 0 <= now - self.saved < SAVED:
                self._save(rows)

    def _save(self, rows):
        """What is told of torrents that are gone is forgotten with the next writing."""
        if not self.changed or not rows:
            return
        with self.lock:
            self.sizes, self.changed, self.saved = {n: sizes for n, sizes in self.sizes.items() if n in rows}, False, self.desk.clock()
            self.mute = Counter({n: many for n, many in self.mute.items() if n in rows and n not in self.sizes})
            self.later = {n: at for n, at in self.later.items() if n in rows and n not in self.sizes}
        store.write(self.desk._path("torrent-files.json"), json.dumps({"format": FORMAT, "sizes": self.sizes}, separators=(",", ":")))

    def unread(self) -> int:
        """Of how many torrents nobody knows yet what is in them."""
        rows = self.desk.torrents.rows if self.desk.torrents.ready() and self.book().get("groups") else {}
        return sum(n not in self.sizes and bool(r["size"]) for n, r in rows.items())

    def close(self):
        self.closed = True
        with contextlib.suppress(OSError):   # whoever closes has more to write after this, and what is missing here is asked for again
            self._save(self.desk.torrents.rows)
