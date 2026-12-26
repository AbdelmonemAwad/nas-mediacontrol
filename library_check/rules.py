# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The checks. Pure functions: they take plain dicts and return findings, and never touch a file or a server.

Three levels. HIGH is a file to replace: something measured says so. MEDIUM is a file to look at: another
cut of the film gives the same figure. INFO changes nothing about whether the file is the right one."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from statistics import median

HIGH, MEDIUM, INFO = "high", "medium", "info"
RANK = {HIGH: 0, MEDIUM: 1, INFO: 2}

# The language names Radarr and Sonarr use -> the ISO 639 codes their audio tracks carry.
LANGUAGES = {
    "Arabic": "ara ar", "Bengali": "ben bn", "Bulgarian": "bul bg", "Catalan": "cat ca",
    "Chinese": "chi zho cmn yue nan zh", "Croatian": "hrv scr hr", "Czech": "cze ces cs", "Danish": "dan da",
    "Dutch": "dut nld nl", "English": "eng en", "Estonian": "est et", "Finnish": "fin fi",
    "Flemish": "dut nld vls nl", "French": "fre fra fr", "German": "ger deu gsw de", "Greek": "gre ell el",
    "Hebrew": "heb he", "Hindi": "hin hi", "Hungarian": "hun hu", "Icelandic": "ice isl is", "Indonesian": "ind id",
    "Italian": "ita it", "Japanese": "jpn ja", "Korean": "kor ko", "Latvian": "lav lv", "Lithuanian": "lit lt",
    "Macedonian": "mac mkd mk", "Malayalam": "mal ml", "Marathi": "mar mr", "Norwegian": "nor nob nno no nb nn",
    "Persian": "per fas fa", "Polish": "pol pl", "Portuguese": "por pt", "Portuguese (Brazil)": "por pt",
    "Romanian": "rum ron ro", "Russian": "rus ru", "Serbian": "srp scc sr", "Slovak": "slo slk sk",
    "Slovenian": "slv sl", "Spanish": "spa es", "Spanish (Latino)": "spa es", "Swedish": "swe sv",
    "Tagalog": "tgl fil tl", "Tamil": "tam ta", "Telugu": "tel te", "Thai": "tha th", "Turkish": "tur tr",
    "Ukrainian": "ukr uk", "Urdu": "urd ur", "Vietnamese": "vie vi",
}
LANGUAGES = {name: frozenset(codes.split()) for name, codes in LANGUAGES.items()}
LANGUAGE_OF = {}
for _name, _codes in LANGUAGES.items():
    for _code in _codes:
        LANGUAGE_OF.setdefault(_code, _name)
CODE_OF_NAME = {_name.lower(): min(_codes, key=lambda c: (-len(c), c)) for _name, _codes in LANGUAGES.items()}


@dataclass
class Finding:
    code: str
    level: str
    detail: dict

    def as_dict(self) -> dict:
        return asdict(self)


def seconds(text) -> float | None:
    """'1:30:11' or '43:00' -> seconds; None when there is no usable length."""
    if not text:
        return None
    try:
        total = 0.0
        for part in str(text).split(":"):
            total = total * 60 + float(part)
    except ValueError:
        return None
    return total or None


def when(text) -> datetime | None:
    if not text:
        return None
    try:
        value = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def track_language(tag) -> str | None:
    """'eng', 'en', 'en-GB' and 'English' -> a code of LANGUAGES; None for a tag that names no language known here."""
    word = re.split(r"[-_ (]", tag.strip().lower(), maxsplit=1)[0]
    return word if word in LANGUAGE_OF else CODE_OF_NAME.get(word)


def check_audio(original, audio, count=None) -> Finding | None:
    """Only speaks when every audio track names its language: an unnamed track may be the original. The servers
    leave unnamed tracks out of the list, so the list is held against the number of tracks."""
    codes = LANGUAGES.get(original or "")
    named = [part for part in str(audio or "").split("/") if part.strip()]
    tracks = [track_language(part) for part in named]
    if not codes or not tracks or None in tracks or (count or 0) > len(tracks):
        return None
    if not codes.intersection(tracks):
        return Finding("dub_only", HIGH, {"original": original, "audio": sorted(set(tracks))})
    if tracks[0] not in codes:
        return Finding("dub_first", INFO, {"original": original, "audio": list(dict.fromkeys(tracks))})
    return None


def check_film(film: dict) -> list[Finding]:
    found: list[Finding] = []
    length, expected = seconds(film.get("length")), (film.get("runtime") or 0) * 60
    if length is None:
        found.append(Finding("unreadable", MEDIUM, {}))
    elif expected >= 40 * 60:
        ratio, missing = length / expected, (expected - length) / 60
        facts = {"minutes": round(length / 60), "expected": round(expected / 60)}
        if ratio < 0.70 and missing >= 15:
            found.append(Finding("short", HIGH, facts))
        elif ratio < 0.86 and missing >= 12:
            found.append(Finding("short", MEDIUM, facts))
        elif ratio > 1.7 and -missing >= 40:
            found.append(Finding("long", MEDIUM, facts))
    released = min((d for d in (when(film.get("cinema")), when(film.get("release"))) if d), default=None)
    added = when(film.get("added"))
    if released and added and released - added > timedelta(days=2) and (film.get("year") or 0) >= released.year - 1:
        found.append(Finding("before_release", MEDIUM, {"added": added.date().isoformat(), "released": released.date().isoformat()}))
    audio = check_audio(film.get("original_language"), film.get("audio"), film.get("tracks"))
    if audio:
        found.append(audio)
    return sorted(found, key=lambda f: RANK[f.level])


def check_series(series: dict, ignore: dict | None = None) -> list[dict]:
    """Returns one entry per suspicious file: {season, episodes, title, path, findings}. `ignore` holds, by the
    number of the file, the codes a person has looked at: they are left out before anything is built on them."""
    by_file: dict[int, list[dict]] = {}
    for episode in series["episodes"]:
        if episode.get("file_id"):
            by_file.setdefault(episode["file_id"], []).append(episode)
    rows = []
    for file in series["files"]:
        episodes = sorted(by_file.get(file["id"], []), key=lambda e: (e["season"], e["episode"]))
        if episodes:
            rows.append((file, episodes, seconds(file.get("length"))))
    longer, named = _longer_seasons(rows), _other_titles(rows, _distinct_titles(series), series.get("title"))
    out = []
    for file, episodes, length in rows:
        season, found, skip = episodes[0]["season"], [], (ignore or {}).get(str(file["id"]), ())
        if length is None:
            found.append(Finding("unreadable", MEDIUM, {}))
        elif season > 0:
            found += _episode_length(length, file, episodes, rows)
            if season in longer and len(episodes) == 1:
                found.append(Finding("other_series", MEDIUM, longer[season]))
        found += named.get(file["id"], [])
        audio = check_audio(series.get("original_language"), file.get("audio"), file.get("tracks"))
        if audio:
            found.append(audio)
        found = [f for f in found if f.code not in skip]
        if "before_release" not in skip:
            found += _too_early(file, episodes, certain=any(f.level != INFO for f in found))
        if found:
            out.append({"season": season, "episodes": [e["episode"] for e in episodes], "title": episodes[0].get("title"),
                        "path": file.get("path"), "file_id": file["id"], "findings": sorted(found, key=lambda f: RANK[f.level])})
    return sorted(out, key=lambda r: (r["season"], r["episodes"]))


def _episode_length(length, file, episodes, rows) -> list[Finding]:
    """HIGH only when it is short against the listing AND against the other files of the season - of the whole
    series while the season has fewer than three others. Listings often give one round number for a whole
    series, so with one of the two missing it is MEDIUM at most."""
    expected = sum(e.get("runtime") or 0 for e in episodes) * 60
    season = episodes[0]["season"]
    known = [(eps[0]["season"], n / len(eps)) for f, eps, n in rows if n and f["id"] != file["id"] and eps[0]["season"] > 0]
    others = [n for s, n in known if s == season]
    if len(others) < 3:
        others = [n for _, n in known]
    usual = median(others) * len(episodes) if len(others) >= 3 else None
    facts = {"minutes": round(length / 60), "expected": round(expected / 60) or None, "usual": round(usual / 60) if usual else None}
    marks = [m for m in (expected or None, usual) if m]
    if not marks:
        return []
    ratio = max(length / m for m in marks)
    missing = min(m - length for m in marks) / 60
    if ratio < 0.6 and missing >= 6:
        return [Finding("short", HIGH if len(marks) == 2 else MEDIUM, facts)]
    if ratio < 0.8 and missing >= 8:
        return [Finding("short", MEDIUM, facts)]
    if len(episodes) == 1 and usual and expected and min(length / usual, length / expected) > 1.75 and length > 35 * 60:
        return [Finding("two_in_one", INFO, facts)]
    return []


def _longer_seasons(rows) -> dict[int, dict]:
    """Seasons where every file runs longer than listed, all by about as much: often the files of another series
    of the same name. Shorter ones prove nothing, since many listings count the advertisements, and close to
    double is two episodes in one file."""
    seasons: dict[int, list] = {}
    for _, episodes, length in rows:
        listed = (episodes[0].get("runtime") or 0) * 60
        if length and listed and len(episodes) == 1 and episodes[0]["season"] > 0:
            seasons.setdefault(episodes[0]["season"], []).append((length, listed))
    out = {}
    for number, pairs in seasons.items():
        ratios = [length / listed for length, listed in pairs]
        if len(pairs) >= 5 and min(ratios) >= 1.15 and median(ratios) >= 1.2 and max(ratios) <= 1.6 and max(ratios) - min(ratios) <= 0.15:
            out[number] = {"minutes": round(median(length for length, _ in pairs) / 60), "expected": round(median(listed for _, listed in pairs) / 60)}
    return out


def plain(text) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text.replace("'", "").replace("&", " and ")).strip()


def _distinct_titles(series) -> dict[str, list[dict]]:
    """Episode titles that can be recognised in a file name. 'Pilot', 'Part 2' or 'Episodio 10' prove nothing,
    and neither does a title made of the series' own name."""
    titles: dict[str, list[dict]] = {}
    own = plain(series.get("title"))
    for episode in series["episodes"]:
        title = plain(episode.get("title"))
        if (len(title) >= 8 and " " in title and title not in own and not re.fullmatch(r"\w+ \d+", title)
                and not re.fullmatch(r"(episode|part|chapter|day|week|pilot)\b.{0,12}", title)):
            titles.setdefault(title, []).append(episode)
    return titles


def _other_titles(rows, titles, series_title) -> dict[int, list[Finding]]:
    """What the file names say, by file. Two files that carry each other's title are both there: they were
    swapped, or the listing changed its order after they were named. Neither needs replacing."""
    named = {file["id"]: _other_title(file, episodes, titles, series_title) for file, episodes, _ in rows}
    says = {(episodes[0]["season"], episodes[0]["episode"]): (found[0].detail["season"], found[0].detail["episode"])
            for file, episodes, _ in rows if len(episodes) == 1 and (found := named[file["id"]])}
    for file, episodes, _ in rows:
        own = (episodes[0]["season"], episodes[0]["episode"])
        if own in says and says.get(says[own]) == own:
            named[file["id"]] = [Finding("swapped", MEDIUM, named[file["id"]][0].detail)]
    return named


def _other_title(file, episodes, titles, series_title) -> list[Finding]:
    """The file name carries the title of a different episode of the same series."""
    name = plain(re.split(r"[\\/]", file.get("path") or "")[-1]).replace(plain(series_title), "", 1)
    own = [t for t in (plain(e.get("title")) for e in episodes) if t]
    if any(t in name for t in own):
        return []
    for title, owners in titles.items():
        if f" {title} " in f" {name} " and not any(title in t for t in own) and not any(o["id"] == e["id"] for o in owners for e in episodes):
            other = owners[0]
            return [Finding("other_episode", HIGH, {"season": other["season"], "episode": other["episode"], "title": other["title"]})]
    return []


def _too_early(file, episodes, certain) -> list[Finding]:
    """The file arrived well before the first broadcast. Alone that can be an early release, so it is a strong
    sign only when another check of the same file failed too."""
    aired, added = when(episodes[0].get("aired")), when(file.get("added"))
    if not aired or not added or aired - added < timedelta(hours=30):
        return []
    return [Finding("before_release", HIGH if certain else MEDIUM, {"added": added.date().isoformat(), "released": aired.date().isoformat()})]


def season_gaps(series: dict, now: datetime | None = None) -> list[dict]:
    """Aired episodes missing from a season that is otherwise mostly there: under half, and a third or two at most.
    An episode is not missing when the file before it is long enough to hold both."""
    now = now or datetime.now(timezone.utc)
    held = {(row["season"], row["episodes"][-1] + 1) for row in check_series(series) if any(f.code == "two_in_one" for f in row["findings"])}
    seasons: dict[int, list[dict]] = {}
    for episode in series["episodes"]:
        aired = when(episode.get("aired"))
        if episode["season"] > 0 and aired and aired < now - timedelta(days=2):
            seasons.setdefault(episode["season"], []).append(episode)
    out = []
    for number, episodes in sorted(seasons.items()):
        missing = [e["episode"] for e in episodes if not e.get("file_id") and (number, e["episode"]) not in held]
        if missing and len(missing) <= max(2, len(episodes) // 3) and len(missing) * 2 < len(episodes):
            out.append({"season": number, "missing": sorted(missing), "of": len(episodes)})
    return out
