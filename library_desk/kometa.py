# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Kometa's config.yml, made from the form on its page, and the badges with the two genres of each film.

Keys are not written into the file: Kometa puts the values of KOMETA_PLEXURL, KOMETA_PLEXKEY and KOMETA_TMDBKEY where
their names stand between << and >>. A file somebody wrote by hand is left alone; its name is own.yml."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import store
from .wire import Stay
from .start import begin

FEWEST = .95                          # a list from Plex in which more films than this lack a genre is not used
SLOTS = {"top": 132, "bottom": 30}    # how far above the lower edge of the poster each badge stands
SETTINGS = {"cache": True, "cache_expiration": 60, "sync_mode": "append", "minimum_items": 1, "delete_below_minimum": False, "delete_not_scheduled": False, "run_again_delay": 0, "missing_only_released": False,
            "show_unmanaged": False, "show_unconfigured": False, "show_missing": False, "save_report": False, "run_order": ["overlays", "operations", "metadata", "collections"],
            "overlay_artwork_filetype": "webp_lossy", "overlay_artwork_quality": 90}


class Unusable(Exception):
    pass


def on(env, name) -> bool:
    return env.get(name) == "true"


def config(env, folder) -> dict:
    """What config.yml says. JSON is YAML too, and leaves no doubt about a name with a colon in it."""
    films, series, libraries = env.get("FILMS_LIBRARY", "").strip(), env.get("SERIES_LIBRARY", "").strip(), {}
    if films:
        overlays, one = [], {}
        if on(env, "RATING"):
            overlays.append({"default": "ratings", "template_variables": {"rating1": "audience", "rating1_image": "imdb", "horizontal_position": "left", "vertical_position": "bottom"}})
        if on(env, "GENRES") and os.path.exists(os.path.join(folder, "genre.yml")):
            overlays.append({"file": os.path.join(folder, "genre.yml")})
        if on(env, "RESOLUTION"):
            overlays.append({"default": "resolution"})
        if overlays:
            one["overlay_files"] = overlays
        libraries[films] = {**one, **_review(env, "DESK_FILMS")}
    if series:
        libraries[series] = _review(env, "DESK_SHOWS")
    libraries = {name: one for name, one in libraries.items() if one}
    if not libraries:
        raise Unusable("nothing is switched on for a library, so there is nothing to do")
    return {"libraries": libraries, "settings": SETTINGS, "plex": {"url": "<<plexurl>>", "token": "<<plexkey>>", "timeout": 60, "clean_bundles": False, "empty_trash": False, "optimize": False},
            "tmdb": {"apikey": "<<tmdbkey>>", "language": "en"}}


def _review(env, name) -> dict:
    path = env.get(name, "")
    return {"collection_files": [{"file": path}]} if on(env, "REVIEW") and path and os.path.exists(path) else {}


# ---- the genres

def films_of(env, get=None):
    """[(the film as Plex names it, its genres in the order Plex shows them)] of one library."""
    get = get or _plex(env)
    name = env["FILMS_LIBRARY"].strip()
    section = next((d.get("key") for d in get("/library/sections").findall("Directory") if d.get("title") == name and d.get("type") == "movie"), None)
    if section is None:
        raise Unusable(f"Plex has no film library with the name {name}")
    rows = {v.get("ratingKey"): v for v in get(f"/library/sections/{int(section)}/all?type=1&includeGuids=1").findall("Video")}
    # The long list leaves out the genres of a few films that do have them, so those are asked for by themselves.
    bare = [key for key, v in rows.items() if not v.findall("Genre")]
    for start in range(0, min(len(bare), 400), 100):
        for v in get("/library/metadata/" + ",".join(bare[start:start + 100])).findall("Video"):
            rows[v.get("ratingKey")] = v
    out = []
    for v in rows.values():
        number = next((g.get("id")[7:] for g in v.findall("Guid") if g.get("id", "").startswith("tmdb://")), "")
        named = v.get("guid", "") if v.get("guid", "").startswith("plex://movie/") else f"tmdb:{number}" if number.isdigit() else ""
        if named:
            out.append((named, [g.get("tag") for g in v.findall("Genre")]))
    return out


def _plex(env):
    def get(path):
        request = urllib.request.Request(env["KOMETA_PLEXURL"].rstrip("/") + path, headers={"X-Plex-Token": env["KOMETA_PLEXKEY"], "Accept": "application/xml"})
        try:
            with urllib.request.build_opener(Stay).open(request, timeout=300) as answer:
                return ET.fromstring(answer.read())
        except (OSError, ET.ParseError) as error:   # an address in the text of an error could hold the key
            raise Unusable(f"Plex gave no usable answer: {type(error).__name__}") from None
    return get


def genres(rows, folder) -> int:
    """The badges: two for a film with more than one genre, the first above the second. How many films have one."""
    if not rows or sum(bool(g) for _, g in rows) < len(rows) * FEWEST:
        raise Unusable("too many films came without a genre; the badges stay as they were")
    lists = {}
    for named, tags in rows:
        for slot, tag in ([("top", tags[0]), ("bottom", tags[1])] if len(tags) > 1 else [("bottom", tags[0])] if tags else []):
            lists.setdefault((slot, tag), []).append(named)

    def short(tag):   # an unusual name gets a number, so that two genres never share a file
        plain = re.sub(r"[^A-Za-z0-9 _-]", "_", tag)
        return plain if plain == tag else f"{plain}_{hashlib.sha1(tag.encode()).hexdigest()[:6]}"
    templates = {f"genre_{slot}": {"text_file": os.path.join(folder, "genre_lists", f"{slot}_<<list>>.txt"), "ignore_blank_results": True, "overlay": {
        "name": "text(<<words>>)", "group": f"genre_{slot}", "weight": 10, "horizontal_align": "right", "horizontal_offset": 30, "vertical_align": "bottom", "vertical_offset": above,
        "font": "fonts/Inter-Bold.ttf", "font_size": 50, "font_color": "#FFFFFF", "back_color": "#00000099", "back_height": 60, "back_padding": 15, "back_radius": 30}} for slot, above in SLOTS.items()}
    for (slot, tag), names in lists.items():
        store.write(os.path.join(folder, "genre_lists", f"{slot}_{short(tag)}.txt"), "\n".join(sorted(names)) + "\n")
    store.write_json(os.path.join(folder, "genre.yml"), {"templates": templates, "overlays": {f"Genre {slot} {short(tag)}": {"template": {"name": f"genre_{slot}", "list": short(tag), "words": tag}} for slot, tag in sorted(lists)}})
    kept = {f"{slot}_{short(tag)}.txt" for slot, tag in lists}
    for name in os.listdir(os.path.join(folder, "genre_lists")):
        if name not in kept:
            os.remove(os.path.join(folder, "genre_lists", name))
    return sum(bool(g) for _, g in rows)


def main(argv) -> int:
    env, folder = os.environ, os.path.join(os.environ["DESK_DATA"], "config")
    os.makedirs(folder, exist_ok=True)
    own = os.path.join(folder, "own.yml")
    if os.path.exists(own):
        print("its settings: own.yml, as it was written by hand", flush=True)
        return begin([*argv, "--config", own])
    try:
        if on(env, "GENRES") and env.get("FILMS_LIBRARY", "").strip():
            try:
                print(f"genres of {genres(films_of(env), folder)} films", flush=True)
            except Unusable as error:   # the rest of the night does not wait for it
                print(f"[WARNING] {error}", flush=True)
        path = os.path.join(folder, "config.yml")
        store.write(path, json.dumps(config(env, folder), ensure_ascii=False, indent=2) + "\n")
    except (Unusable, OSError) as error:
        print(f"Config Error: {error}", flush=True)
        return 1
    print("its settings: made from the form", flush=True)
    return begin([*argv, "--config", path, "--read-only-config"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
