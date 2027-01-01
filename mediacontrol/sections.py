# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The four parts of the library, films, series, music and other videos, and which of them the pages show. What is switched
off here is only not told: everything that protects the library still knows all of it."""
NAMES = ("films", "series", "music", "other")
DEFAULT = {"films": True, "series": True, "music": False, "other": False}
OF = {"radarr": "films", "sonarr": "series", "lidarr": "music"}
PROGRAMS = {**OF, "slskd": "music"}   # those that have one section only
SERVER = {"films": "radarr", "series": "sonarr", "music": "lidarr", "other": "plex"}   # where the titles of a section come from
GROUPS = {"films": "films", "film_files": "films", "files": "series", "gaps": "series"}   # as the check of the library sorts what it finds
COUNTED = {"films": "films", "episodes": "series"}   # and what it counts
LETTERS = {"r": "films", "s": "series", "l": "music", "v": "other"}   # what the name of a picture begins with
PLEX = {"movie": "films", "show": "series", "artist": "music", "video": "other"}
# How each program calls the category of its downloads in the settings of the program that loads them.
CATEGORIES = {"radarr": ("movieCategory", "movieImportedCategory"), "sonarr": ("tvCategory", "tvImportedCategory"), "lidarr": ("musicCategory", "musicImportedCategory")}


def chosen(desk) -> dict:
    """{section: whether the pages show it}"""
    kept = desk.settings.get("sections")
    return {**DEFAULT, **{s: on for s, on in (kept if isinstance(kept, dict) else {}).items() if s in DEFAULT and type(on) is bool}}


def shown(desk, section) -> bool:
    """Whether it may be told; what belongs to no section always is."""
    return chosen(desk).get(section, True)


def off(desk) -> set:
    return {s for s, on in chosen(desk).items() if not on}


def holds(desk, server) -> bool:
    """Whether what this program has may be told."""
    return shown(desk, PROGRAMS.get(server, ""))


def hidden(desk) -> list:
    """The sections that are switched off although there is something in them, for the one sentence about them on a page."""
    return [s for s in NAMES if s in off(desk) and desk.has(SERVER[s]) and (s != "other" or desk.settings["servers"]["plex"].get("videos"))]


def choice(desk, section="") -> set:
    """The sections an answer is about: the one that is asked for, or all that are shown, and then also what belongs to none."""
    if section not in ("", *NAMES):
        raise desk.shelf.refused("no_page")
    if section and not shown(desk, section):
        raise desk.shelf.refused("section_off")
    return {section} if section else {"", *(s for s, on in chosen(desk).items() if on)}


def of_row(row, ours) -> str:
    """The section of a finding: that of the program it leads to, or of its group when our own check found it."""
    return OF.get((row.get("link") or {}).get("server", "")) or (GROUPS.get(row.get("group"), "") if ours else "")


def told(desk, facts, ours) -> list:
    """The counts of a result without those of a section that is switched off. Only what our own check counts can be assigned."""
    hidden = off(desk) if ours else ()
    return [f for f in facts if COUNTED.get(f["code"]) not in hidden]


def of_words(words, known) -> str:
    """The section that one of these words stands for: a category of a program, or a word with its name in it."""
    return next((known[w] for w in words if w in known), "") or next((s for w in words for server, s in OF.items() if server in w), "")


def of_torrent(row, whose, known) -> str:
    """Whose a torrent is: of the program that waits or waited for it, of its label, or of the last parts of its folder."""
    return whose.get((row.get("hash") or "").upper()) or of_words([w.casefold() for w in (*row["labels"], *reversed(row["folder"].replace("\\", "/").rstrip("/").split("/")[-2:]))], known)


def kind_of(library) -> str:
    """What a library of Plex holds. One of videos that no catalogue knows says of itself that it is one of films."""
    kind = library.get("type") or ""
    return "video" if kind == "movie" and (str(library.get("agent") or "").endswith(".none") or str(library.get("scanner") or "").startswith("Plex Video Files")) else kind
