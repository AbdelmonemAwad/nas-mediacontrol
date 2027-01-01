# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Files that are not what somebody waits for: a program behind the name of a film, a page that asks for a password. They are
judged by their names alone, so what is found here is a sign and no proof, and where nothing is found nobody can say that
all is well. The first half of this is the rules, which know nothing but names. The second is the watch, which has each
download looked at once, a few at a time and slowly, since Transmission does nothing else while it tells of its files. It
only reads: whatever is deleted or left out is so because somebody pressed a button, by the ways there were before."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import Counter, defaultdict

from . import arr, crates, insights, sections, store
from .torrents import LONG, SHORT, kept, mostly, owner, place
from .wire import Silent

LEVELS = ("danger", "suspect", "odd")
SIGNS = ("turned", "disguised", "program", "macro", "key", "lure", "link", "stub", "disc")

# ---- what the rules go by

# What a computer carries out when somebody opens it. Of .inf only the one that a disc is started with.
PROGRAMS = set("exe scr com bat cmd msi msp msix appx pif cpl dll sys ps1 psm1 vbs vbe js jse wsf wsh hta jar apk reg scf lnk msc gadget application app dmg pkg command deb rpm run sh appimage appxbundle msixbundle jnlp sct ws wsc mpkg scpt appinstaller diagcab settingcontent-ms library-ms search-ms appref-ms".split())
SOURCES = {"py", "pyw"}   # programs too, and a lesson has hundreds of them: they count only where a film was to come, or when they pass for something else
AUTORUN = "autorun.inf"
# Papers that can carry a program in them, and help files, which are little web pages that may do anything.
MACROS = set("docm xlsm xlsb xla pptm dotm xltm xlam potm ppsm ppam sldm slk xll chm iqy".split())
RARE = {"zipx", "arj", "lzh", "lha", "cab", "ace", "wim"}   # archives in which no film comes, and into which the desk cannot look
IMAGES = {"iso", "img", "vhd", "vhdx"}
IMAGE = 50 * 2**20   # no film fits in a disc this small, and a program does
STUB = 256           # bytes; the smallest program Windows can start has about as many
NOTE = 1024          # an advert that is named like a site is a line or two. A program that was sent round as "www.….com" had thirty thousand, and what loads another one is small too
FEW = 20             # a download with no more files than this is a film when one is in it, whatever lies beside it

SOUNDS = set("flac mp3 mp2 m4a m4b ogg oga opus wav aif aiff ape wv dsf dff aac alac wma mka ac3 eac3 dts thd tta tak mpc shn aob".split())
PICTURES = set("jpg jpeg png gif bmp webp tif tiff heic avif".split())
PAPERS = set("txt pdf doc docx xls xlsx ppt pptx rtf odt nfo epub mobi azw3 htm html torrent".split())
SUBTITLES = set("srt sub idx ass ssa sup vtt smi".split())
ARCHIVES = set("rar zip 7z tar gz tgz bz2 xz cbr cbz".split())
HARMLESS = SOUNDS | PICTURES | PAPERS | SUBTITLES | ARCHIVES   # films are asked of arr.VIDEO
# The parts of a program are called after what they are for: "Ionic.Zip.dll", "commons.zip.jar", "viewer.html.js", "pack.tar.sh".
# Behind these a second ending is no disguise, but the file is a program all the same.
HONEST = {"dll": None, "sys": None, "jar": ARCHIVES, "apk": ARCHIVES, "js": {"html", "htm", "ts"}, "sh": ARCHIVES, "run": ARCHIVES, "pkg": ARCHIVES, "dmg": ARCHIVES, "deb": ARCHIVES, "rpm": ARCHIVES}
CONVERTS = {"to", "for", "into"}   # "YouTube.to.MP3.exe" says what it does
MAKES = set("player ripper copy copier creator converter cutter burner encoder decoder editor maker downloader recorder studio tool tools setup install installer codec codecs extension extensions".split())   # and so do "player.mp3.apk" and "Blu-ray.Ripper.exe"
# What only the name of a film or of an episode says: which episode it is, or a year and then how it was made. Where it only
# says how, it can be a program that makes such films, and by a codec alone programs are called often.
TRAIT = r"(?<![^\W_])(?:(?:480|576|720|1080|2160)[pi]|web[ ._-]?(?:dl|rip)|blu[ ._-]?ray|(?:bd|br|hd|dvd)[ ._-]?rip|hdtv|remux%s)(?![^\W_])"
MADE, FILMED = re.compile(TRAIT % "", re.I), re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d).*?" + TRAIT % "|[xh][ ._]?26[45]|hevc|xvid|divx", re.I | re.S)
EPISODE = re.compile(r"(?<![^\W_])s\d{1,2}[ ._-]?e\d{1,3}(?![^\W_])", re.I)

# A folder on a disc, the endings of the films and songs in it, and what may lie in it and beside it. Blu-ray discs have menus written in Java, those of old days a player for the computer, and some a page about the film.
DISCS = {"bdmv", "video_ts", "hvdvd_ts", "audio_ts"}
STREAMS = {"m2ts", "mts", "ssif", "vob", "evo", "aob"}
ON_DISC = {"jar", "exe", "inf", "dll", "js", "msi", "cab", "chm"}
MENUS = re.compile(r"(?:^|/)bdmv/(?:backup/)?jar/[^/]+\.jar$", re.I)   # each Blu-ray disc has some, up to a hundred of them, and a list of these would hide the rest

LOADING = (".part", ".!qb", ".!ut", ".crdownload")   # what is not whole yet has an ending of its own behind the true one
ROW = 4              # so many blanks in a row are not there by chance
BLANKS = str.maketrans(dict.fromkeys("\t\u00a0\u00ad\u115f\u1160\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u200b\u202f\u205f\u2800\u3000\u3164\uffa0", " "))   # letters that show as nothing
ROWS = re.compile(r"[ ._]{%d,}" % ROW)
TURNS = ("\u202e", "\u202d")   # from here on the letters are written the other way round. Names in Arabic and Hebrew carry other marks (200E, 200F, 202A to 202C, 2066 to 2069), and these turn no Latin letter

LINKS = {"url", "webloc", "website", "desktop", "html", "htm", "mht", "mhtml", "svg"}
READS = set("txt rtf doc docx pdf md".split()) | LINKS - {"svg"}   # an .nfo is left out: it belongs to each release, and says which codec it has
PASSWORDS = {"password", "passwords", "passwort", "kennwort", "passwd", "pwd", "contrase\u00f1a", "contrasena", "clave", "senha", "wachtwoord", "has\u0142o", "haslo", "\u015fifre", "sifre", "parola", "\u043f\u0430\u0440\u043e\u043b\u044c",   # the last in Russian
             "\u0628\u0627\u0633\u0648\u0631\u062f", "\u0627\u0644\u0628\u0627\u0633\u0648\u0631\u062f", "\u05e1\u05d9\u05e1\u05de\u05d4", "\u05e1\u05d9\u05e1\u05de\u05d0"}   # in Arabic and in Hebrew
PASSPHRASES = [("mot", "de", "passe"), ("\u0643\u0644\u0645\u0629", "\u0627\u0644\u0633\u0631"), ("\u0643\u0644\u0645\u0629", "\u0627\u0644\u0645\u0631\u0648\u0631")]   # in French, and the two ways to say it in Arabic
BRIEF = {"pass", "pw"}   # these mean much else. They count as the whole name, or beside one of the next
BOXES = {"rar", "zip", "archive"}
WITHIN = ("\u5bc6\u7801", "\u5bc6\u78bc", "\u89e3\u538b", "\u89e3\u58d3", "\u30d1\u30b9\u30ef\u30fc\u30c9")   # Chinese and Japanese put no blank between words: "password", "unpack"
CODECS = {"codec", "codecs", "player", "players"}
ASKS = {"how", "read", "readme", "me", "click", "need", "must", "guide", "instructions", "first"}   # "how to play", "READ ME TO OPEN"
OPENS = {"open", "extract", "unpack", "unrar", "unzip", "unlock"}
PLAYS = OPENS | {"play", "watch", "view"}
LESSONS = 3          # more films than this in a download that nobody knows are a course as often as a series, and its papers tell of players and of passwords
# A program can end in .com as well, and a name of nothing but these is none of a site.
SITE = re.compile(r"[\w-]{2,63}(?:\.[\w-]{1,63})?\.com")
AFTER = re.compile(r"(?<![^\W_])(?:from|by|at|via|visit)[\W_]+(?=[\w-]{2,63}(?:\.[\w-]{1,63})?\.com$)")   # "Downloaded from hd-movie.com"
RUNS = set("setup install installer uninstall codec codecs player play run start open autorun crack keygen patch patcher update updater command config format edit boot loader launcher activator video movie film episode".split())


# ---- the rules

def _last(name) -> str:
    return name.replace("\\", "/").rsplit("/", 1)[-1]


def _whole(base) -> str:
    """The name of a file as a computer takes it: Windows looks past dots and blanks at the end."""
    base = base.rstrip(" .")
    for end in LOADING:
        if base.lower().endswith(end):
            return base[:-len(end)].rstrip(" .")
    return base


def _parts(base) -> tuple:
    """(what stands before the ending, the ending in small letters)"""
    stem, dot, end = _whole(base).rpartition(".")
    end = end.strip().lower()
    return (stem, end) if dot and end.isascii() and end.removesuffix("-ms").isalnum() else (base, "")


def _words(text) -> list:
    return [w for w in re.split(r"[\W_]+", text.casefold().replace("i\u0307", "i")) if w]   # a large I of a Turkish name leaves its dot behind


def _films(files) -> list:
    """The films and episodes of a download by their names, as (name, size). A disc in one file is as often a program, and a small
    .ts is a piece of the source of one. A trailer is none beside a larger film, in a folder of its own, or when it is called that
    and nothing more. Otherwise it is a film that has such a word in its title."""
    rows = [(name, size or 0) for name, size in files if (end := _parts(_last(name))[1]) != "iso" and arr.VIDEO.fullmatch(f".{end}") and not (end == "ts" and size is not None and size < 2**20)]
    largest = max((size for name, size in rows if not arr.extra(_last(name))), default=-1)

    def spare(name, size):
        folder, called = name[:1000].split("/")[-2:-1], _words(_parts(_last(name))[0][:1000])
        return arr.extra(_last(name)) and (size <= largest or any(arr.EXTRA.fullmatch(f.rstrip("sS")) for f in folder) or all(w.isdigit() or arr.EXTRA.fullmatch(w) for w in called))
    return [(name, size) for name, size in rows if not spare(name, size)]


def disc(name):
    """The folder that the folders of a disc lie in, for one of its films or songs: "Film" for "Film/BDMV/STREAM/00001.m2ts".
    None for everything else. The name of a folder alone makes no disc."""
    if _parts(_last(name))[1] not in STREAMS:
        return None
    folders = name[:400].split("/")[:20]
    return next(("/".join(folders[:n]) for n, folder in enumerate(folders[:-1]) if folder.lower() in DISCS), None)


def _second(stem, end) -> str:
    """The ending that stands right before the true one, or "". What a second "Film.mkv" was called by the computer, "Film.mkv
    (1)", has one as well."""
    before, dot, second = stem.rstrip(" ._-").rpartition(".")
    lead = re.match(r"[a-z0-9]*", second.lower())[0]
    if not dot or any(c.isalpha() for c in second[len(lead):]) or end == "com" and before.strip(" .").lower() == "www":   # "www.mkv.com"
        return ""
    return "" if CONVERTS.intersection(_words(before[-12:])[-1:]) or end == "apk" and lead in SOUNDS and MAKES.intersection(_words(before[-1000:])) else lead


def _poses(stem, end) -> bool:
    """Whether a program has the ending of something harmless right before its own."""
    lead = _second(stem, end)
    return bool(lead) and lead not in HONEST.get(end, ()) and (lead in HARMLESS or bool(arr.VIDEO.fullmatch(f".{lead}")))


def _titled(stem) -> bool:
    """Whether something is called like a certain film or episode that somebody released."""
    return bool(EPISODE.search(stem[:1000]) or FILMED.search(stem[:1000]))


def _released(stem) -> bool:
    """The same, or only like something that was released."""
    return _titled(stem) or bool(MADE.search(stem[:1000])) and not MAKES.intersection(_words(stem[:1000]))


def _hides(stem, end, part=False) -> bool:
    """Whether a program passes for something else: by a second ending, by the name of a film, or by blanks that push the true
    ending out of sight. `part`: it is a piece of a large program, and these are called after what they are for."""
    if end in HONEST and HONEST[end] is None:
        return False
    text = stem.translate(BLANKS)
    return len(text) - len(text.rstrip(" ._")) >= ROW or not part and (_poses(text, end) or _released(text)) or any(_poses(text[:row.start()], end) for _, row in zip(range(20), ROWS.finditer(text)))


def _site(base, size) -> bool:
    """Whether a name that ends in .com is the address of a site. Some releases have a file "Downloaded from www.….com", or one
    that is called like the site and nothing more, with an advert in it and no ending."""
    if size is None or size > NOTE:   # what nobody knows the size of is not small
        return False
    text = _whole(base).casefold()
    at = (text.split() or [""])[-1]
    www = at.rfind("www.")
    if www >= 0 and not at[max(0, www - 1):www].isalnum() or AFTER.search(text[-400:]):
        return True
    words = _words(text[:-4])
    return bool(SITE.fullmatch(text)) and not _titled(text) and not (RUNS.intersection(words) and all(w in RUNS or w.isdigit() for w in words))   # "hd-movie.com" is one, and "play-movie.com" is not


def _asks(words, whole):
    """Each group of words by which a text tells of a password, or of something that is needed to play or to open what lies
    beside it."""
    yield from ((one,) for one in words if one in PASSWORDS or one in BRIEF and (len(words) == 1 or BOXES.intersection(words)))
    yield from (phrase for phrase in PASSPHRASES if any(tuple(words[n:n + len(phrase)]) == phrase for n, one in enumerate(words) if one == phrase[0]))
    yield from ((one,) for one in WITHIN if one in whole)
    yield from ((one,) for one in words if one in CODECS)
    asked = ""
    for one, two, three in zip(words, words[1:], words[2:]):
        asked = asked or (one if one in ASKS else "")
        if asked and two == "to" and three in PLAYS:
            yield asked, two, three


class _About:
    """What lies in a download as a whole, which decides about each file of it."""

    def __init__(self, files, kind):
        files = list(files)
        films, ends = _films(files), [_parts(_last(name))[1] for name, _ in files]
        # A game and a lesson have films in them too. Where somebody wanted one of these, they are a small part of much else.
        self.film = bool(films) and (kind == "media" or len(files) <= FEW or 2 * sum(size for _, size in films) >= sum(size or 0 for _, size in files))
        self.titles = {word for name, _ in films for word in _words(name[:1000])} if self.film else set()
        boxes = [end in ARCHIVES or bool(re.fullmatch(r"[r-z]\d\d|0\d\d", end)) for end in ends]
        self.boxed = {name.rpartition("/")[0] for (name, _), box in zip(files, boxes) if box}   # where an archive lies
        self.discs = {disc(name) for name, size in files if size is None or size >= IMAGE} - {None}
        self.many = not films and len(files) > FEW   # a program with all its parts
        self.few = len(files) <= FEW
        self.taught = kind == "open" and (not self.few or len(films) > LESSONS)   # a course as often as a series
        self.papers = sum(end in READS for end in ends)
        # Nothing in it can be what somebody waited for: no film, no song, no subtitle and no archive, nor anything large that nobody knows.
        self.bare = kind == "media" and not any(box or end in SOUNDS or end in SUBTITLES or end in IMAGES or end in RARE or arr.VIDEO.fullmatch(f".{end}") or end not in LINKS | PAPERS | PICTURES | PROGRAMS and (size is None or size >= 2**20) for (_, size), end, box in zip(files, ends, boxes))

    def on_disc(self, name) -> bool:
        """In a copy of a disc, or beside its folders. What lies higher up is not of the disc."""
        if not self.discs:
            return False
        folders = name[:400].split("/")[:20]
        return any("/".join(folders[:n]) in self.discs for n in range(len(folders)))

    def asks(self, name, stem, kind) -> str:
        """How grave it is that a text is called after a password, a codec or a player, or "" when it is not."""
        beside = name.rpartition("/")[0] in self.boxed
        due = self.film or self.bare or bool(self.boxed) and kind == "media"
        if not due and not beside:
            return ""
        words, out = _words(stem[-1000:]), ""
        for asked in _asks(words, stem):
            secret = not (asked[0] in CODECS or asked[-1] in PLAYS - OPENS)   # a game tells of its players too, and with an archive of its own only the password counts
            named = self.titles.issuperset(asked) and (asked[0] not in PASSWORDS or len(words) > 2 and self.titles.issuperset(words))   # "Ready Player One.txt" has the name of its film
            if named or not due and not secret:
                continue
            if not self.taught or secret and (beside or self.papers <= LESSONS and asked[0] not in ASKS):
                return "suspect"
            out = "odd" if self.few else out   # "Famous players.pdf" of a course
        return out


def _sign(name, size, about, kind) -> tuple:
    """(sign, level) of one file, or None. The gravest comes first, and the exceptions before what they are exceptions of."""
    base = _last(name)
    stem, end = _parts(base)
    if any(turn in name for turn in TURNS):
        return "turned", "danger"
    part = kind == "open" and about.many and "/" in name   # of a large program, and these are called after what they are for
    script = end in SOURCES and (kind == "media" or not part and _hides(stem, end))
    if end in PROGRAMS or script or _whole(base).lower() == AUTORUN or ".app/contents/macos/" in name.lower():   # the last is a program of a Mac, which is a folder
        if end in ("exe", "dll", "scr") and size is not None and size < STUB:   # a release group puts one of 99 bytes, "…DO_NOT_MIRROR.exe", into all it makes
            return "stub", "odd"
        if end == "com" and not _poses(stem.translate(BLANKS), end) and not ROWS.search(stem.translate(BLANKS)) and _site(base, size):
            return "stub", "odd"   # it ends like a program and is a line of advert
        if (end in PROGRAMS or script) and _hides(stem, end, part and end in ("jar", "js")):
            return "disguised", "danger"
        if end in ON_DISC and about.on_disc(name):   # its menus, and the player that came with it
            return None if end == "inf" or MENUS.search(name) else ("disc", "odd")
        return "program", "danger" if kind == "media" else "suspect" if about.film else "odd"   # without a film it is a program that somebody wanted
    if end in ON_DISC | {"htm", "html"} and about.on_disc(name):
        return ("disc", "odd") if end in ON_DISC - {"inf"} else None   # an .inf in the folder AACS has keys in it
    if end in MACROS:
        return "macro", "odd" if end == "chm" and kind == "open" and not about.film else "suspect"   # the help of a program, and many a book about one
    if kind == "media" and (end in RARE or end in IMAGES and size is not None and size < IMAGE):
        return "macro", "suspect"
    if end in READS:
        asked = about.asks(name, stem, kind)
        if asked:
            return "key", asked
    if end in LINKS and (not part and _poses(stem, end) or about.bare and _titled(stem)):   # a film is never a link
        return "lure", "suspect"
    if end in LINKS and (about.film or about.bare):
        return "link", "odd"
    return None


def signs(files, kind) -> list:
    """What is to be said of the files of one download, [{file, size, sign, level}], in their order and only of those with a
    sign. `files` are (name with its folders, size or None when nobody knows it), and `kind` is "media" when it came for
    films, series or music, and "open" when nobody knows what it is."""
    files = [(str(name), size) for name, size in files]
    about, out = _About(files, kind), []
    for name, size in files:
        found = _sign(name, size, about, kind)
        if found:
            out.append({"file": name, "size": size, "sign": found[0], "level": found[1]})
    return out


def grave(files) -> bool:
    """Whether one of these is a program where a film should be."""
    return any(s["level"] == "danger" for s in signs(files, "media"))


# ---- what the watch goes by

MANY, LEAST = 40, 5     # torrents that are asked for their files at once: so many at most, and fewer while Transmission is slow
SLOW, BRISK = 30, 10    # an answer that took so many seconds halves that number, and one that came so fast doubles it again. A busy one needs some seconds for every answer, however small, and is asked ten times as often when it is asked for little
PAUSE, TIMES = 20, 10   # seconds between two questions, and so many times as long as the last answer took
CALM = 180              # seconds after a start in which nothing is asked: everything starts then, Transmission as well
WAITS, HOUR, DAY = 300, 3600, 86400   # after a question without an answer nothing is asked for the first of these, then for twice as long, up to an hour
MAGNET = 600            # a torrent that does not know its files yet is asked again after so long, then after twice as long, up to a day
QUEUE = 300             # so old may be what the servers said of their downloads
APART = 600             # what is gone is missing in two lists, so many seconds apart at least: a program that was just started may not know all of its own
OPENED = 2              # hanging downloads that are opened at each turn
WRITES = 60             # the file is written once in so many seconds at most
GONE = 300              # so many of those that are gone are remembered
TOLD, ODD = 12, 4       # findings of one download that are kept, and how many of these may be harmless. The rest is only counted
LINES = 20              # what was done with one
PAGE, OTHERS, TOP = 60, 40, 8   # rows of an answer, the other files of a download, and the sites and groups that are told
MOMENT = 10             # seconds for all that is asked about one of them, side by side
LONGEST = 1000          # letters of a name; what is longer is shortened in the middle, so that its ending stays
CHOSEN = 500            # findings that are trusted at once
FILES = ["hashString", "name", "files", "wanted"]
WHOSE = ["labels", "downloadDir", "isPrivate", "trackers", "addedDate"]   # asked as well when the list of the torrents was not read yet
HASH = re.compile("[0-9A-F]{40}")
STATES = ("open", "odd", "trusted", "gone")
DONE = ("trusted", "untrusted", "dropped", "blocked", "removed", "removed_data", "left_out", "left", "back")
BOOK = {"looked": {}, "downloads": {}, "library": {}, "found": {}, "gone": [], "more": {}, "told": 0}
# A finding as the book has it. `owner` is the hash of its torrent, the download of a server, or its library; `place` says where it lies, and `in` in which archive.
# `levels` are those for a download that came for the library and for one nobody knows, since that can turn out later; `n` is the number of the file in its torrent.
FINDING = {"key": "", "owner": "", "hash": "", "server": "", "download": "", "place": "", "in": "", "file": "", "sign": "", "levels": {}, "release": "", "folder": "", "site": "", "private": False, "guarded": False, "kind": "", "group": "", "trusted": False, "whole": True, "done": []}


def _fits(book) -> bool:
    """Whether what is in the file can be worked with. A number that is none would end every look at the page."""
    def number(value):
        return type(value) in (int, float)

    def finding(f):
        return all(type(f[name]) is type(value) for name, value in FINDING.items()) and number(f["first"]) and number(f["added"]) and (f["size"] is None or number(f["size"])) and (f["n"] is None or type(f["n"]) is int) and (f["labels"] is None or all(isinstance(x, str) for x in f["labels"])) \
            and f["sign"] in SIGNS and all(f["levels"][kind] in ("", *LEVELS) for kind in ("media", "open")) and any(f["levels"].values()) and f["server"] in ("", *arr.NAMES) and all(number(d["at"]) and d["what"] in DONE for d in f["done"])
    try:
        return all(map(number, [*book["looked"].values(), *book["more"].values(), book["told"], *(at for at, _ in book["downloads"].values()), book["library"].get("at", 0), book["library"].get("count") or 0])) \
            and all(finding(f) and f["key"] == key for key, f in book["found"].items()) and all(finding(f) and number(f["gone"]) for f in book["gone"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def _sent(text) -> str:
    """A name as it can be written down and go out: not every one is in UTF-8."""
    return str(text or "").encode("utf-8", "replace").decode("utf-8")


def _short(text) -> str:
    return text if len(text) <= LONGEST else f"{text[:LONGEST // 2]}\u2026{text[-LONGEST // 2:]}"


def plainly(text) -> str:
    """A name for a line of text, with the letters in it that would turn the rest of the line."""
    return re.sub("[\u202a-\u202e\u2066-\u2069]", lambda found: f"\u27e8U+{ord(found[0]):04X}\u27e9", text)


def judged(files) -> list:
    """The signs of the files of one download, [{file, size, sign, levels}]: what they mean in one that came for the library,
    and in one that somebody may have wanted as it is. Either can have a level that the other one has not."""
    files = list(files)
    out = {}
    for kind in ("media", "open"):
        for s in signs(files, kind):
            out.setdefault((s["file"], s["size"]), {"file": s["file"], "size": s["size"], "sign": s["sign"], "levels": {"media": "", "open": ""}})["levels"][kind] = s["level"]
    return list(out.values())


def _gravity(levels) -> int:
    return min(LEVELS.index(level) for level in levels.values() if level)


# ---- the watch

class Watch:
    """What was looked at and what was found. Its lock is held for a moment only and never while anything else is asked, so
    everybody may come here, whatever they hold."""

    def __init__(self, desk, refused):
        self.desk, self.refused = desk, refused
        self.lock, self.writing = threading.RLock(), threading.Lock()
        self.book = store.kept(desk._path("threats.json"), BOOK, desk.notes, _fits)
        self.changed, self.written, self.closed, self.began = False, 0, False, None
        self.first, self.later, self.missed = [], {}, {}   # torrents that come before the others; {hash: (when it is asked again, seconds it waited)}; {who is not in the lists any more: since when}
        self.list, self.compared, self.met = (0, frozenset()), 0, frozenset()   # the hashes as they were asked for here, which list was compared last, and all there are
        self.next = self.wait = 0
        self.many, self.silent = MANY, ""
        self.told = set()
        self.trouble = lambda words: None   # the log of the package, once the pages are served

    def anew(self):
        """Another address may be another Transmission. What was looked at stays: a hash is the same everywhere."""
        with self.lock:
            self.later, self.missed, self.list, self.compared, self.met, self.next, self.wait, self.silent, self.many = {}, {}, (0, frozenset()), 0, frozenset(), 0, 0, "", MANY

    def round(self):
        """Every few seconds, and nearly always there is nothing to do. A part that goes wrong does not keep the others from
        their work, and the same fault is told once."""
        now = self.desk.clock()
        self.began = now if self.began is None or self.began > now else self.began   # the clock can be set back
        if self.closed or now - self.began < CALM:
            return
        for part in (self._library, self._downloads, self._torrents, self._leave, self._save):
            try:
                part(now)
            except (Silent, self.refused):   # whoever did not answer has that in the log already
                pass
            except Exception as error:
                words = f"threats: {store.fault(error, not isinstance(error, (OSError, UnicodeError)))}"   # these tell the name of a file, which may be one that nobody is to see
                if words not in self.told and len(self.told) < 50:
                    self.told.add(words)
                    self.trouble(words)

    # ---- where the names come from

    def _library(self, now):
        """The files of the library were judged when it was read, by the names Radarr and Sonarr told then."""
        library = self.desk.shelf.books()
        if not library.taken or library.taken == self.book["library"].get("at"):
            return
        names = library.table.get("names")
        with self.lock:   # first, so that one that cannot be read is not tried every few seconds
            self.book["library"], self.changed = {"at": library.taken, "count": None}, True
        for server in ("radarr", "sonarr") if isinstance(names, dict) else ():
            rows = [x for x in names.get("found") or () if x["server"] == server]
            self._learn(f"library:{server}", "library", [{**self._blank(server=server, release=_sent(x["title"]), group=_sent(x["group"]), added=x["added"], n=x["id"] if type(x.get("id")) is int else None), **{k: x[k] for k in ("file", "size", "sign", "levels")}} for x in rows], now)
        self.book["library"] = {"at": library.taken, "count": names["count"] if isinstance(names, dict) else None}

    def _downloads(self, now):
        """What the servers wait for, and of what hangs there the names that Transmission cannot tell: those of a download by
        Usenet, and what lies in archives."""
        shelf = self.desk.shelf
        if not any(map(self.desk.has, arr.NAMES)):
            return
        shelf.queue(now, QUEUE)
        for item in [r for r in shelf.rows if r["state"] == "stuck" and r["download"] and (key := insights.key_of(r)) not in self.book["downloads"] and self.later.get(key, (0,))[0] <= now and self._whole(r)][:OPENED]:
            self._wait(insights.key_of(item), now, WAITS)   # whatever happens, it does not keep the others from their turn
            self._open(item, now)

    def _wait(self, whose, now, least):
        waited = min(DAY, self.later[whose][1] * 2 if whose in self.later else least)
        self.later[whose] = now + waited, waited

    def _whole(self, item) -> bool:
        row = self.desk.torrents.rows.get(item["download"].upper())
        return not row or not row["left"] and row["state"] != "checking"

    def _open(self, item, now):
        from . import stuck   # it builds on this module
        shelf, usenet, files, boxes = self.desk.shelf, item["protocol"] == "usenet" or not self.desk.torrents.ready(), None, []
        there = self.desk.here(item["path"]) if item["path"] else ""
        if there and os.access(there, os.R_OK):
            try:
                boxes = crates.look(there)
                files = stuck._walk(there, crates.UNPACKED) if os.path.isdir(there) else [(os.path.basename(there), os.path.getsize(there))]
            except OSError:   # it was taken away meanwhile, or the disk does not let it be read. It gets another turn
                return
        elif usenet:
            files = [(name, size or None) for name, size in stuck._listed(self.desk, shelf.server(item["server"]), item)] or None   # a server says 0 where it does not know
        self.hear(item, files if usenet else None, boxes, now)
        with self.lock:
            self.book["downloads"][insights.key_of(item)], self.changed = [now, files is not None], True
            self.later.pop(insights.key_of(item), None)

    def hear(self, item, files, boxes, now):
        """What is known of one download: its files, or None when somebody else tells of them, and its archives."""
        row = self.desk.torrents.rows.get(item["download"].upper())
        about = insights.source(item, {row["hash"]: row} if row else {}, self.desk.origins.book())
        base = self._blank(server=item["server"], download=item["download"], hash=item["download"].upper() if about["kind"] == "torrent" and HASH.fullmatch(item["download"].upper()) else "", release=_sent(item["release"]), group=arr.group_of(item["release"]), site=about["site"], private=about["private"], guarded=about["guarded"], kind=about["kind"],
                           added=row["added"] if row else 0, folder=row["folder"] if row else re.sub(r"[/\\][^/\\]*$", "", item["path"]), labels=row["labels"] if row else None if about["kind"] != "usenet" else [])
        if files is not None:
            self._learn(self.owner(item), "download", [{**base, **s} for s in judged(files)], now)
        self._learn(self.owner(item), "archive", [{**base, "in": _sent(box["name"]), **s} for box in boxes for s in judged((f["name"], max(f["size"], f.get("packed", 0))) for f in box["files"])], now)   # an archive can say of a program that it has ninety bytes

    def meet(self, item, files, boxes, now):
        """A download that somebody opened before its turn came: what was seen of it just now is good for this as well. Where
        something is known already it is left to the watch, which knows all the files."""
        whose = self.owner(item)
        with self.lock:
            known = whose in self.book["looked"] or insights.key_of(item) in self.book["downloads"] or any(f["owner"] == whose for f in self.book["found"].values())
        if not known:
            self.hear(item, files and [(name, size or None) for name, size in files], boxes, now)

    def _torrents(self, now):
        """One question at a time, and then a pause. It answers one after the other, and whoever waits for it comes first."""
        keeper = self.desk.torrents
        if not keeper.ready() or now < max(self.next, keeper.rest):
            return
        server = keeper._server()
        if server.at:
            return
        rows = keeper.rows
        queue = [r["download"].upper() for r in sorted(self.desk.shelf.rows, key=lambda r: r["state"] != "stuck") if r["protocol"] != "usenet"]   # what was refused is the likeliest to be a fake
        there = frozenset((*rows, *self.list[1], *filter(HASH.fullmatch, queue)))
        with self.lock:
            looked, self.met = self.book["looked"], there
            new = {h for h in (*there, *self.first) if h not in looked and self.later.get(h, (0,))[0] <= now}
        if new:
            order = dict.fromkeys(h for h in (*self.first, *queue, *sorted(new, key=lambda h: -(rows[h]["added"] if h in rows else 0))) if h in new)
            self.look([*order][:self.many], server, now)
        elif now - max(keeper.taken, self.list[0]) >= HOUR:   # nobody opened a page for so long
            found = self._ask(server, {"fields": ["hashString"]})
            if found is not None:
                self.list = now, frozenset(str(t.get("hashString")).upper() for t in found)

    def _ask(self, server, question, patience=LONG):
        """The answer of Transmission, or None. How long it took decides when the next question is asked, and how large it is."""
        era, began = self.desk.torrents.era, time.monotonic()
        try:
            found = server.call("torrent-get", question, patience).get("torrents") or ()
        except Silent as error:
            self.silent, self.wait = error.code, HOUR if error.code in ("key_refused", "not_let_in") else min(HOUR, self.wait * 2 or WAITS)   # whoever comes with a wrong login too often is shut out
            self.next, self.many = self.desk.clock() + self.wait, max(LEAST, self.many // 2)
            return None
        took = time.monotonic() - began
        self.silent, self.wait, self.next = "", 0, self.desk.clock() + max(PAUSE, TIMES * took)
        if "ids" in question:
            self.many = max(LEAST, self.many // 2) if took > SLOW else min(MANY, self.many * 2) if took < BRISK else self.many
        return found if era == self.desk.torrents.era else None   # another Transmission was entered meanwhile

    def look(self, hashes, server, now, patience=LONG) -> bool:
        """Has the files of these torrents told, and judges them. A torrent that is not there, or does not know its files, is
        asked again later."""
        rows = self.desk.torrents.rows
        found = self._ask(server, {"ids": [h.lower() for h in hashes], "fields": [*FILES, *(WHOSE if any(h not in rows for h in hashes) else ())]}, patience)
        if found is None:   # it may be one of these that it cannot answer for, so they come back one after the other, and the next are others
            with self.lock:
                for n, h in enumerate(hashes):
                    self._wait(h, now + n * PAUSE, WAITS)
            return False
        with self.lock:
            self.first = [h for h in self.first if h not in hashes]
            for h in hashes:   # also one whose answer turns out to be of a shape that nobody expects
                self._wait(h, now, MAGNET)
        named = {str(t.get("hashString")).upper(): t for t in found if t.get("files")}
        fault = None
        for h in (h for h in hashes if h in named):
            try:
                self._read(h, named[h], rows.get(h), now)
            except Exception as error:
                fault = error
                continue
            with self.lock:
                self.book["looked"][h], self.changed = now, True
                self.later.pop(h, None)
        if fault:
            raise fault
        return True

    def _read(self, number, t, row, now):
        about = row or {**owner(t, self.desk.torrents._rules()), "labels": [str(x) for x in t.get("labels") or ()], "folder": t.get("downloadDir") or "", "added": t.get("addedDate") or 0}
        name, wanted = t.get("name") or "", t.get("wanted") or ()
        base = self._blank(hash=number, download=number, release=_sent(name), group=arr.group_of(name), kind="torrent", **{k: about[k] for k in ("site", "private", "guarded", "labels", "folder", "added")})
        files, of = [], {}
        for n, f in enumerate(t["files"]):
            inside = str(f.get("name") or "").removeprefix(f"{name}/")   # as the disk has it
            files.append((inside, f.get("length")))
            of[files[-1]] = n, (f.get("bytesCompleted") or 0) >= (f.get("length") or 0), not (len(wanted) > n and not wanted[n])
        out = [{**base, **s, "n": of[s["file"], s["size"]][0], "whole": of[s["file"], s["size"]][1]} for s in judged(files) if any(of[s["file"], s["size"]][1:])]   # one that was left out before it was there is no file
        self._learn(number, "download", out, now)

    # ---- the book

    @staticmethod
    def owner(item) -> str:
        """Whose a finding is: that of a torrent by its hash, whoever asked for it, and otherwise that of the download of a server."""
        number = item["download"].upper()
        return number if item["protocol"] != "usenet" and HASH.fullmatch(number) else insights.key_of(item)

    @staticmethod
    def _blank(**more) -> dict:
        return {**FINDING, "done": [], "labels": [], "size": None, "n": None, "added": 0, "first": 0, **more}

    def _learn(self, whose, where, found, now):
        """What was found in one place takes the place of what was known of it. One that was there before keeps its history,
        and that it is trusted: it is the same name, the same size and the same download."""
        new, told = {}, []
        for f in found:
            f = {**f, "owner": whose, "place": where, "file": _sent(f["file"])}
            f["key"] = hashlib.sha1("\0".join((where, whose, f["in"], f["file"], str(f["size"]))).encode()).hexdigest()[:12]
            new.setdefault(f["key"], {**f, "file": _short(f["file"]), "in": _short(f["in"]), "release": _short(f["release"])})
        with self.lock:
            book, known = self.book["found"], {f["key"]: f for f in self.book["gone"] if f["owner"] == whose}
            known.update({f["key"]: f for f in book.values() if f["owner"] == whose and f["place"] == where})
            room, odd, stay, order = TOLD, 0, {}, sorted(new.values(), key=lambda f: (_gravity(f["levels"]), SIGNS.index(f["sign"])))
            for f in order:
                harmless = _gravity(f["levels"]) == LEVELS.index("odd")
                if known.get(f["key"], {}).get("trusted"):   # it takes no room, so that the next ones are told once these are settled
                    stay[f["key"]] = f
                elif room and not (harmless and odd >= ODD):
                    stay[f["key"]], room, odd = f, room - 1, odd + harmless
            for key in [k for k, f in book.items() if f["owner"] == whose and f["place"] == where and k not in stay]:
                self._go(book.pop(key), now, "left")
            for key, f in stay.items():
                was = known.get(key)
                if not was:
                    told.append(key)
                book[key] = {**f, "first": was["first"] if was else now, "trusted": bool(was and was["trusted"]), "done": self._line(was, now, "back") if was and "gone" in was else was["done"] if was else []}
            self.book["gone"] = [f for f in self.book["gone"] if f["key"] not in stay]
            more = f"{where} {whose}"
            self.book["more"].pop(more, None)
            if len(new) > len(stay):
                self.book["more"][more] = len(new) - len(stay)
            self.changed = True
        self._announce(told)

    @staticmethod
    def _line(f, now, what) -> list:
        return [*f["done"], {"at": now, "what": what}][-LINES:]

    def _go(self, f, now, what):
        """Into the history, with the lock held."""
        last = f["done"][-1]["what"] if f["done"] else ""
        done = f["done"] if last in ("dropped", "blocked", "removed", "removed_data", "left_out") and what == "left" else self._line(f, now, what)
        self.book["gone"], self.changed = [*[g for g in self.book["gone"] if g["key"] != f["key"]], {**f, "gone": now, "done": done}][-GONE:], True

    def _announce(self, keys):
        """One line in the log for a download with something dangerous in it that was not known before."""
        new = defaultdict(list)
        with self.lock:
            found = [dict(self.book["found"][key]) for key in keys if key in self.book["found"]]
        for f in self._sorted(found):
            if f["level"] == "danger" and not f["trusted"]:
                new[f["owner"]].append(f)
        for rows in new.values():
            f = min(rows, key=lambda f: SIGNS.index(f["sign"]))
            self.desk.records.deed("threat_found", "odd", f"threat_{f['sign']}", by="desk", server=f["server"], count=len(rows), title="" if f["hidden"] else plainly(f["release"]), section=f["section"])

    def _leave(self, now):
        """What is not there any more is forgotten, and what was found in it goes into the history."""
        keeper, shelf, gone = self.desk.torrents, self.desk.shelf, []
        with self.lock:
            looked, opened, owners = dict(self.book["looked"]), dict(self.book["downloads"]), {f["owner"] for f in self.book["found"].values()}
            for f in self.book["found"].values():
                if f["hash"]:   # what is to be looked at again can have left meanwhile
                    looked.setdefault(f["hash"], 0)
                if f["server"] and f["download"]:
                    opened.setdefault(f"{f['server']}:{f['download']}", (0, True))
                row = keeper.rows.get(f["hash"])   # a torrent can get a label that hides it, and has to be hidden in the history as well
                if row and (f["labels"], f["folder"]) != (row["labels"], row["folder"]):
                    f["labels"], f["folder"], self.changed = row["labels"], row["folder"], True
        if keeper.ready():
            with keeper.lock:
                read = keeper.taken, keeper.rows
            at, there = max(read, self.list, key=lambda one: one[0])
            if at > self.compared:
                self.compared = at
                gone += [h for h in looked if self._lacks(h, h in there, looked[h], at)]
        present = {insights.key_of(r) for r in shelf.rows}
        for key, (when, _) in opened.items():
            server = key.partition(":")[0]
            if not self.desk.has(server) or server in shelf.heard and server not in shelf.silent and self._lacks(key, key in present, when, shelf.told_at):
                number = key.partition(":")[2].upper()
                gone += [key, *([number] if not keeper.ready() else [])]   # a torrent has left the queue and is shared: what lies in it lies there still
        gone += [whose for whose in owners if whose.startswith("library:") and not self.desk.has(whose.partition(":")[2])]
        for whose in gone:
            self._forget(whose, now, "left")

    def _lacks(self, whose, there, when, at) -> bool:
        """Whether something has been missing for long enough in what was told after it was looked at."""
        if there or at <= when:
            self.missed.pop(whose, None)
            return False
        return at - self.missed.setdefault(whose, at) >= APART

    def _forget(self, whose, now, what):
        with self.lock:
            self.book["looked"].pop(whose, None)
            self.book["downloads"].pop(whose, None)
            self.missed.pop(whose, None)
            self.list = self.list[0], self.list[1] - {whose}
            for more in ("download", "archive", "library"):
                self.book["more"].pop(f"{more} {whose}", None)
            for key in [k for k, f in self.book["found"].items() if f["owner"] == whose]:
                self._go(self.book["found"].pop(key), now, what)
            self.changed = True

    def _save(self, now):
        if self.changed and not 0 <= now - self.written < WRITES:
            self.written = now
            self._write()

    def _write(self):
        with self.writing:
            with self.lock:
                text, self.changed = json.dumps(self.book, ensure_ascii=False, separators=(",", ":")), False
            try:
                store.write(self.desk._path("threats.json"), text)
            except OSError:   # a full disk: it is known until the desk is started again, and tried again in a minute
                self.changed = True
                raise

    def close(self):
        self.closed = True
        if self.changed:
            try:
                self._write()
            except OSError as error:
                self.trouble(f"threats: {store.fault(error)}")

    # ---- what was done with one

    def acted(self, what, whose, files=()):
        """Something was done here by the ways there were before: with a download of a server (`dropped`, and `blocked` when
        it is not to come again), or with a torrent (`removed`, `removed_data`, `left_out` and `wanted`, these with the
        numbers of the files)."""
        now = self.desk.clock()
        if what not in ("left_out", "wanted"):
            return self._forget(whose, now, what)
        with self.lock:
            for key, f in list(self.book["found"].items()) if what == "left_out" else ():
                if f["owner"] == whose and f["place"] == "download" and f["n"] in files:
                    if f["whole"]:   # it is there, and stays there
                        f["done"] = self._line(f, now, what)
                    else:
                        self._go(self.book["found"].pop(key), now, what)
            if any(f["owner"] == whose for f in (*self.book["found"].values(), *self.book["gone"])) and self.book["looked"].pop(whose, None):   # what Transmission made of it is looked at soon
                self.first, self.changed = [*self.first, whose], True

    def trust(self, keys, on, now) -> dict:
        """"I know this file": it is counted no more, until it comes under another name, in another size or from elsewhere."""
        with self.lock:
            rows = [dict(f) for f in map(self.book["found"].get, keys) if f]
        rows = {f["key"]: f for f in self._sorted(rows)}
        why = {key: "gone" if key not in rows else "section_off" if rows[key]["hidden"] else "" for key in dict.fromkeys(keys)}
        fine = [key for key, reason in why.items() if not reason]
        if not fine:
            raise self.refused(next(iter(why.values()), "gone"))
        whose = {rows[key]["section"] for key in fine}
        self.desk.records.note(count=len(fine), title=plainly(rows[fine[0]]["release"]) if len(fine) == 1 else "", section=whose.pop() if len(whose) == 1 else "")
        with self.lock:
            for f in map(self.book["found"].get, fine):
                if f and f["trusted"] != on:
                    f["trusted"], f["done"], self.changed = on, self._line(f, now, "trusted" if on else "untrusted"), True
        return {"done": len(fine), "kept": [{"key": key, "why": reason} for key, reason in why.items() if reason]}

    def again(self, key, now) -> dict:
        """Looks at one once more, at once when Transmission has nothing else to do, or without a key at everything there is,
        as slowly as the first time. What is known stays until it was looked at."""
        keeper, done = self.desk.torrents, False
        if not key:
            with self.lock:
                self.book.update(looked={}, downloads={}, library={"at": 0, "count": self.book["library"].get("count")})
                self.later, self.missed, self.changed = {}, {}, True
            return {"looked": False, "waiting": self._waiting()}
        f = self._named(key)
        self.desk.records.note(title=plainly(f["release"]), section=f["section"])
        item = self._item(f)
        with self.lock:
            self.book["downloads"].pop(insights.key_of(item) if item else "", None)
            if f["place"] == "download" and f["hash"]:
                self.book["looked"].pop(f["hash"], None)
                self.later.pop(f["hash"], None)
                self.first = [f["hash"], *(h for h in self.first if h != f["hash"])]
            self.changed = True
        if f["place"] == "download" and f["hash"] and keeper.ready():
            server = keeper._server()
            done = not server.at and now >= keeper.rest and self.look([f["hash"]], server, now, SHORT)
        elif item and f["place"] != "library":
            self._open(item, now)
            done = True
        return {"looked": bool(done), "waiting": self._waiting()}

    # ---- what is told of it

    def _sorted(self, rows) -> list:
        """The same findings with what is known of them now: `level`, `section`, `source`, and in `hidden` why they have no name.
        One that says nothing in a download of this kind is left out."""
        shelf, keeper, off = self.desk.shelf, self.desk.torrents, sections.off(self.desk)
        sure, of, known, out, veil = shelf.sorter(True), shelf.sorter(), keeper.rows, [], bool(self.desk.settings["veil"])
        origins = self.desk.origins.book()
        for f in rows:
            row = known.get(f["hash"]) if f["hash"] else None
            spot = row or {"hash": f["hash"], "labels": f["labels"] or [], "folder": f["folder"], "name": f["release"]}
            whose = sections.OF.get(f["server"] or origins.asked_by(f["download"]), "")   # one that has left the queue is still one of this server
            level = f["levels"]["media" if whose or sure(spot) else "open"]
            if level:
                section = whose or of(spot)
                out.append({**f, **({k: row[k] for k in ("site", "private", "guarded")} if row else {}), "level": level, "section": section, "spot": spot, "hidden": "section_off" if section in off else "veil" if veil and not row and f["labels"] is None else ""})
        if veil:   # what nobody knows the label of is treated like one that was left out
            bare = {id(spot) for spot in keeper._bare([f["spot"] for f in out])}
            out = [f if f["hidden"] or id(f["spot"]) in bare else {**f, "hidden": "veil"} for f in out]
        return [self._from(f, known.get(f["hash"]), origins) for f in out]

    def _from(self, f, row, origins) -> dict:
        """With the line that every page has for where something came from, and its site is that of the finding from then on.
        Of a torrent that is gone it is known what it was, unless nobody ever saw it: then it has no `labels`. A file of the
        library has its number there in `n`."""
        if f["place"] == "library":
            line = self.desk.origins.of_file(f["server"], f["n"], size=f["size"])
        else:
            line = origins.line(f["server"], f["download"], row or (f if f["kind"] == "torrent" and f["labels"] is not None else None), f["site"], f["kind"], f["release"])
        return {**f, **{k: line[k] for k in ("site", "private", "guarded")}, "source": line}

    def brought(self, of) -> list:
        """[{site, number of its download, level, source, when it left or None}] of each download of these sections in which
        something dangerous or suspicious was found, also of those that are gone. What is trusted is none."""
        with self.lock:
            rows = [dict(f) for f in (*self.book["found"].values(), *self.book["gone"]) if not f["trusted"] and _gravity(f["levels"]) < LEVELS.index("odd")]
        out = {}
        for f in sorted(self._sorted(rows), key=lambda f: (LEVELS.index(f["level"]), f.get("gone") is not None)):
            if f["level"] != "odd" and not f["hidden"] and f["section"] in of:
                number = f["source"].get("download", "") if f["place"] == "library" else f["download"].upper()
                out.setdefault(number or f["key"], {"site": f["site"], "number": number, "level": f["level"], "source": f["source"], "gone": f.get("gone")})
        return list(out.values())

    def _named(self, key) -> dict:
        """A finding somebody asks for by its key. One without a name is not told of, whoever knows its key."""
        with self.lock:
            f = self.book["found"].get(key) or next((g for g in self.book["gone"] if g["key"] == key), None)
            f = f and dict(f)
        f = next(iter(self._sorted([f] if f else [])), None)
        if not f:
            raise self.refused("gone")
        if f["hidden"]:
            raise self.refused("section_off")
        return f

    def _item(self, f):
        """The download of a server that a finding is in, or None."""
        return next((r for r in self.desk.shelf.rows if f["download"] and r["download"].upper() == f["download"].upper() and f["server"] in ("", r["server"])), None)

    def numbers(self) -> dict:
        """How many are open, hidden ones too, for the menu and the first page. What is harmless as a rule is not counted."""
        with self.lock:
            rows = [f for f in self.book["found"].values() if not f["trusted"]]
        levels = Counter(f["level"] for f in self._sorted([f for f in rows if _gravity(f["levels"]) < LEVELS.index("odd")]))
        return {"threats": levels["danger"] + levels["suspect"], "dangers": levels["danger"]}

    def marks(self) -> dict:
        """{torrent or download: the gravest that is open in it}, for the rows of other pages."""
        with self.lock:
            rows = [f for f in self.book["found"].values() if not f["trusted"] and _gravity(f["levels"]) < LEVELS.index("odd")]
        out = {}
        for f in sorted(self._sorted(rows), key=lambda f: LEVELS.index(f["level"])):
            if f["level"] != "odd":
                out.setdefault(f["owner"], f["level"])
        return out

    def inside(self, item) -> list:
        """What is known of one download, for the page that has it open."""
        with self.lock:
            rows = [dict(f) for f in self.book["found"].values() if f["owner"] == self.owner(item)]
        return [self._told(f) for f in self._ordered(self._sorted(rows)) if not f["hidden"]]

    def of_title(self, server, files, numbers) -> list:
        """What is known of one film or series: of these files of the library, and of the downloads with these numbers."""
        with self.lock:
            rows = [dict(f) for f in self.book["found"].values() if (f["server"] == server and f["n"] in files if f["place"] == "library" else f["download"].upper() in numbers or f["hash"] in numbers)]
        return [self._told(f) for f in self._ordered(self._sorted(rows)) if not f["hidden"]]

    def of_torrent(self, number) -> list:
        return self.inside({"download": number, "protocol": "torrent", "server": ""})

    @staticmethod
    def _ordered(rows) -> list:
        return sorted(rows, key=lambda f: (-f["gone"], f["key"]) if "gone" in f else (LEVELS.index(f["level"]), -f["first"], SIGNS.index(f["sign"]), f["key"]))

    def _told(self, f) -> dict:
        """A finding for a page. Of one that is hidden nothing is told that could lead to it."""
        if f["hidden"]:
            return {"named": False, "level": f["level"], "sign": f["sign"], "section": f["section"], "hidden": f["hidden"], "state": self._state(f)}
        item, row = self._item(f), self.desk.torrents.rows.get(f["hash"])
        return {"named": True, **{k: f[k] for k in ("key", "level", "sign", "section", "place", "in", "file", "size", "release", "group", "added", "first", "done")}, "state": self._state(f), "gone": f.get("gone"), "source": f["source"], "title": self._whose(f, item),
                "download": {"server": item["server"], "n": item["n"]} if item else None, "torrent": {"id": row["id"] if row else None, "hash": f["hash"]} if f["hash"] and "gone" not in f else None, "more": self.book["more"].get(f"{f['place']} {f['owner']}", 0) if "gone" not in f else 0}

    def _whose(self, f, item) -> dict | None:
        """The film or the series it belongs to, for the way to its page, or None: as its server takes the download for, or
        the one that had this very file when the library was read."""
        library, server = self.desk.shelf.books(), item["server"] if item else f["server"]
        owners = self.desk.shelf.once("owners", lambda: {**{("radarr", one["file"]["id"]): one["id"] for one in library.films}, **{("sonarr", i): one["id"] for one in library.series.values() for i in one.get("ids", ())}})
        n = item["of"] if item else owners.get((server, f["n"])) if f["place"] == "library" else None
        return {"server": server, "n": n} if n and n in {"radarr": library.all, "sonarr": library.shows}.get(server, ()) else None

    @staticmethod
    def _state(f) -> str:
        return "gone" if "gone" in f else "trusted" if f["trusted"] else "open"

    def _waiting(self) -> int:
        with self.lock:
            looked = set(self.book["looked"])
        return len((self.met | self.desk.torrents.rows.keys()) - looked) if self.desk.torrents.ready() else 0

    def looked(self) -> dict:
        """What these findings are made of, and what was not looked at."""
        keeper, servers, waiting = self.desk.torrents, [s for s in ("radarr", "sonarr") if self.desk.has(s)], self._waiting()
        with self.lock:
            looked, downloads, library = self.book["looked"], self.book["downloads"].values(), self.book["library"]
            out = {"torrents": {"known": len(looked) + waiting, "looked": len(looked), "waiting": waiting}, "at": max(looked.values(), default=None), "downloads": len(downloads), "unseen": sum(not seen for _, seen in downloads), "library": library.get("count"), "library_at": library.get("at") or None}
        lacks = {"no_transmission": not keeper.ready(), "silent": keeper.ready() and bool(self.silent or keeper.silent), "library": bool(servers) and out["library"] is None, "music": self.desk.has("lidarr"), "content": True}
        return {**out, "transmission": keeper.ready(), "not": [name for name, it in lacks.items() if it]}

    def page(self, state="open", level="", section="", site="", number=0) -> dict:
        """One page of findings. `section` may be "-": those that nobody can assign. What has no name is told among all and of
        its section, and not under a site, since that it came from there would say something of it."""
        if state not in STATES or level not in ("", *LEVELS):
            raise self.refused("no_page")
        of = {""} if section == "-" else sections.choice(self.desk, section) if section else None
        with self.lock:
            rows = [dict(f) for f in (*self.book["found"].values(), *self.book["gone"])]
        rows, counts, whence = self._sorted(rows), {s: dict.fromkeys(LEVELS, 0) for s in ("open", "trusted", "gone")}, {"site": {}, "group": {}}
        for f in rows:
            counts[self._state(f)][f["level"]] += 1
            for name, table in whence.items() if not f["hidden"] and not f["trusted"] else ():
                if f[name]:
                    one = table.setdefault(f[name], {name: f[name], "count": 0, "odd": 0, "private": 0})
                    one["odd" if f["level"] == "odd" else "count"] += 1
                    one["private"] += bool(f["private"])
        rows = [f for f in rows if self._state(f) == ("open" if state == "odd" else state) and (state not in ("open", "odd") or (f["level"] == "odd") == (state == "odd")) and (not level or f["level"] == level) and (not site or not f["hidden"] and f["site"] == ("" if site == "-" else site))]
        parts = Counter(f["section"] for f in rows)
        rows = self._ordered(f for f in rows if of is None or f["section"] in of)
        number = number if 0 <= number * PAGE < len(rows) else 0
        known = self.desk.origins.book().private
        for site, one in whence["site"].items():
            one["private"] = site in known or mostly(one["private"], one["count"] + one["odd"])
        top = {name: sorted(table.values(), key=lambda one: (-one["count"], -one["odd"], one[name]))[:TOP] for name, table in whence.items()}
        return {"rows": [self._told(f) for f in rows[number * PAGE:(number + 1) * PAGE]], "count": len(rows), "page": number, "pages": max(1, -(-len(rows) // PAGE)), "counts": counts, "sections": dict(parts), "sites": top["site"], "groups": [{k: v for k, v in one.items() if k != "private"} for one in top["group"]],
                "looked": self.looked(), "hidden": sections.hidden(self.desk)}

    def one(self, key, now) -> dict:
        """All there is about one finding: its torrent, what else came with it, and why something cannot be done with it."""
        from . import stuck   # it builds on this module
        f = self._named(key)
        item, keeper, parts = self._item(f), self.desk.torrents, {}
        row, here = keeper.rows.get(f["hash"]) if keeper.ready() else None, "gone" not in f
        if here and f["hash"] and keeper.ready():
            parts["torrent"] = lambda: self._torrent(f["hash"], row), "server_slow", "Transmission"
        if here and f["place"] != "library":
            parts["libraries"] = lambda: stuck._libraries(self.desk), "server_slow", ""
        if here and item and item["path"] and not f["hash"]:
            parts["files"] = lambda: self._beside(item), "disk_slow", ""
        found, silent = stuck._beside(self.desk, parts, MOMENT)
        torrent = found.get("torrent")
        row = row or torrent
        files = [{"n": x["n"], "name": x["name"].removeprefix(f"{torrent['name']}/"), "size": x["size"], "have": x["have"], "wanted": x["wanted"]} for x in torrent["file_rows"]] if torrent else found.get("files") or []
        mine = next((x for x in files if f["place"] == "download" and (_short(_sent(x["name"])), x["size"]) == (f["file"], f["size"])), None)
        if not mine and torrent and f["place"] == "download" and f["n"] is not None and f["n"] >= len(files):   # so many files that this one is not among those that are told
            mine = {"n": f["n"], "size": f["size"], "have": f["size"] if f["whole"] else 0, "wanted": True}
        marks = {(s["file"], s["size"]): s for s in judged((x["name"], x["size"]) for x in files)}
        others = sorted(({**x, "name": _short(_sent(x["name"])), "sign": marks.get((x["name"], x["size"]), {}).get("sign", "")} for x in files if x is not mine), key=lambda x: (not x["sign"], -(x["size"] or 0)))
        return {**self._told(f), "at": now, "n": mine["n"] if mine else None, "torrent": {**stuck._torrent(torrent or row, torrent), **{k: row[k] for k in ("site", "private", "guarded")}, "page": (torrent or {}).get("comment_page") or "", "asks": self.desk.settings["share_hours"].get(row["site"], 0)} if row else None,
                "known": here and f["place"] != "library" and stuck.knows(self.desk)({"hash": f["download"].upper(), "name": row["name"] if row else f["release"]}), "files": {"rows": others[:OTHERS], "count": len(others)}, "can": self._can(f, item, row, mine, found.get("libraries"), "torrent" in found), "silent": silent}

    def _torrent(self, number, row):
        """All there is about a torrent, or None when there is none of this hash. Transmission counts them anew when it is
        started, so the one that answers to the number has to have the hash as well."""
        keeper = self.desk.torrents
        known = row["id"] if row else next((t["id"] for t in keeper._server().call("torrent-get", {"ids": [number.lower()], "fields": ["id"]}, SHORT).get("torrents") or ()), None)
        one = keeper.whole(known) if known else None
        return one if one and one["hash"] == number else None

    def _beside(self, item) -> list:
        from . import stuck   # it builds on this module
        there = self.desk.here(item["path"])
        try:
            files = stuck._walk(there, crates.UNPACKED) if os.path.isdir(there) else [(os.path.basename(there), os.path.getsize(there))]
        except OSError:   # it is not there any more
            files = []
        return [{"n": None, "name": name, "size": size, "have": size, "wanted": True} for name, size in files]

    def _can(self, f, item, row, mine, libraries, asked) -> dict:
        """Why something cannot be done, or "". It is told by what was read last, so that nobody waits for the whole list of the
        torrents only to look at a file. Whoever does it asks anew, and that answer counts."""
        from . import stuck   # it builds on this module
        if "gone" in f:
            return dict.fromkeys(("drop", "leave", "remove", "trust"), "gone")
        keeper, every = self.desk.torrents, {}
        if row:
            for r in {row["hash"]: row, **keeper.rows}.values():
                spot = place(r["folder"], r["name"])
                every[r["id"]] = {"id": r["id"], "name": r["name"], "downloadDir": r["folder"], "leftUntilDone": r["left"], "guarded": r["guarded"], "status": 4, "places": [spot, ("\0", *place(r["name"]))] if r["left"] else [spot]}
        found, fault = libraries if libraries else ([], Silent("server_slow"))   # whether it lies in the library nobody knows then
        at_home = bool(libraries) and stuck._whole(self.desk, {"path": item["path"] if item else f"{row['folder'].rstrip('/')}/{row['name']}"}, found) if item or row else False
        with_data = kept("remove", {"files": True}, [row["id"]], every).get(row["id"], "") if row else ""
        left = {"wanted": [], "unwanted": [0], "high": [], "normal": [], "low": []}
        away = "in_library" if f["place"] == "library" else "no_transmission" if not keeper.ready() else "gone" if asked else "source_unknown"
        unknown = item and item["protocol"] != "usenet" and not row
        return {"drop": "in_library" if f["place"] == "library" else "not_queued" if not item else "busy" if self.desk.shelf.busy(item["server"], item["n"]) else fault.code if fault else "in_library" if at_home else "source_unknown" if unknown else with_data,
                "leave": away if not row else "in_archive" if f["place"] == "archive" else kept("files", left, [row["id"]], every).get(row["id"], "") or ("loaded" if not mine or mine["have"] >= (mine["size"] or 0) else "left_out" if not mine["wanted"] else ""),
                "remove": away if not row else fault.code if fault else "in_library" if at_home else with_data, "trust": ""}

    def morning(self) -> tuple:
        """(how many are open, whether one of them came since the last message)"""
        with self.lock:
            since, rows = self.book["told"], [f for f in self.book["found"].values() if not f["trusted"]]
        rows = [f for f in self._sorted(rows) if f["level"] != "odd"]
        return len(rows), any(f["first"] > since for f in rows)

    def said(self, now):
        """The message of the morning went out."""
        with self.lock:
            self.book["told"], self.changed = now, True


__all__ = ["Watch", "grave", "judged", "plainly", "signs"]
