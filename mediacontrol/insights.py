# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the library, the queue and the findings say together. Pure functions over plain tables: `Library` is what look.py
wrote, a queue is what arr.py reads. Titles go out as they are; everything else is a number or a word the page has a
sentence for."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from library_check.rules import LANGUAGE_OF, LANGUAGES

from .arr import extra
from .origins import Sources
from .sections import NAMES, OF
from .torrents import mostly

LOVED, LOVED_VOTES = 7.2, 60_000     # a film many people like, by its rating at IMDb
GOOD, GOOD_VOTES = 6.8, 20_000       # one that is worth an evening
HEAVY = 70 * 2**30
# Parts of a series of films that are the same film once more, or nothing anybody misses.
AGAIN = re.compile(r"\b(coda|recut|redux|fan edit|sing-?along|black (?:&|and) (?:white|chrome)|making of|behind the scenes|special|short)\b", re.I)
MOODS = {"any": None, "light": ({"Comedy", "Romance", "Music", "Family", "Animation"}, {"Horror", "War", "Crime", "Thriller"}), "tense": ({"Thriller", "Crime", "Mystery", "Horror"}, set()),
         "big": ({"Action", "Adventure", "Science Fiction", "Fantasy", "War"}, set()), "deep": ({"Drama", "History", "Documentary"}, {"Comedy"})}
FAMILY = {"G", "PG", "TV-G", "TV-PG", "TV-Y", "TV-Y7", "U"}


def sharp(f) -> str:
    """The resolution as people say it."""
    n = f.get("resolution") or 0
    return "4K" if n >= 2160 else "1080p" if n >= 1080 else "720p" if n >= 720 else "DVD" if "DVD" in f.get("quality", "") else "SD"


def plain(title) -> str:
    """A title without accents, signs and case, to compare two of them. The letters of every script stay: without them a
    second part in Russian or Chinese would be nothing but its number."""
    text = "".join(c for c in unicodedata.normalize("NFKD", title or "").casefold() if not unicodedata.combining(c) and c not in "'’`")
    return " ".join(re.sub(r"[\W_]+", " ", text.replace("&", " and ")).split())


class Library:
    def __init__(self, table):
        self.table = table or {}
        self.all = {f["id"]: f for f in self.table.get("films", ())}
        self.films = [f for f in self.all.values() if "file" in f]
        self.by_tmdb = {f["tmdb"]: f for f in self.all.values()}
        self.series = {s["id"]: s for s in self.table.get("series", ())}
        self.shows = {**{s["id"]: s for s in self.table.get("awaited", ())}, **self.series}   # those without a file too
        self.by_slug = {s["slug"]: s for s in self.series.values()}
        self.by_name = defaultdict(list)
        for f in self.all.values():
            self.by_name[plain(f["title"])].append(f)
        self.taken = self.table.get("taken") or 0
        self.music = self.table.get("music") or None   # only how much there is of it

    def of(self, link):
        """The film or the series a finding speaks of: ("radarr", film), ("sonarr", series), or (server, None)."""
        server, value = (link or {}).get("server", ""), (link or {}).get("path", "").rsplit("/", 1)[-1]
        if server == "radarr":
            return server, self.by_tmdb.get(int(value)) if value.isdigit() else None
        return server, self.by_slug.get(value) if server == "sonarr" else None

    def seen(self, f) -> bool:
        return bool(((self.table.get("plex") or {}).get("films") or {}).get(str(f["tmdb"]), (0, 0))[1])

    def in_plex(self, f):
        plex = self.table.get("plex") or {}
        found = (plex.get("films") or {}).get(str(f["tmdb"]))
        return plex_page(plex.get("machine", ""), found[0]) if found else ""


def plex_page(machine, number) -> str:
    """The address at which Plex shows one of its titles, and plays it."""
    return f"https://app.plex.tv/desktop/#!/server/{machine}/details?key=%2Flibrary%2Fmetadata%2F{int(number)}" if number and re.fullmatch(r"[0-9a-f]{20,64}", machine) else ""


def card(f) -> dict:
    """A film as the pages show it."""
    out = {"art": f"r{f['id']}", "id": f["id"], "title": f["title"], "year": f["year"], "min": f["min"], "genres": f["genres"][:2], "rating": f["rating"]}
    return {**out, "sharp": sharp(f["file"]), "size": f["file"]["size"]} if "file" in f else out


def small(s) -> dict:
    return {"art": f"s{s['id']}", "id": s["id"], "title": s["title"], "year": s["year"], "rating": s["rating"]}


# ---- what is to be replaced, and what has come for it already

def spoken(f) -> list:
    """The languages of a file by their names, in the order of its tracks."""
    names = (LANGUAGE_OF.get(part.strip().lower()) for part in f.get("audio", "").split("/"))
    return list(dict.fromkeys(n for n in names if n))


NO_FILM = ("sample", "packed", "disc", "done")   # what has come, and has no file that could be taken in as it is


def told(item) -> list:
    """The languages a download is said to have."""
    return [n for n in item["languages"] if n not in ("Unknown", "Original")]


def answers(item, f) -> bool:
    """Whether a download can be what a dubbed film waits for: its name does not say that it is only in other languages."""
    return not told(item) or f["language"] in told(item) or not LANGUAGES.get(f["language"])


def key_of(item) -> str:
    return f"{item['server']}:{item['download']}"


def come(library, queue, hidden=(), sharper=False) -> dict:
    """{film number: the best download for it that is in the queue, arrived before on its way}. One of which the server
    says that it may be another film counts only when its own name says that it is this one, and one without a film in it
    not at all. `sharper` asks only for those with a better picture than the file that is there."""
    out = {}
    for item in queue:
        f = library.all.get(item["of"]) if item["server"] == "radarr" else None
        if not f or "file" not in f or not answers(item, f) or key_of(item) in hidden or item["cause"] in NO_FILM or extra(item["release"], f["title"]) or item["cause"] == "title" and known(library, item["release"]) is not f:
            continue
        if sharper and not beside(item, f["file"])["better"]:
            continue
        rank = (item["state"] == "stuck" and item["cause"] != "soon", item["resolution"], item["size"])
        if f["id"] not in out or rank > out[f["id"]][0]:
            out[f["id"]] = (rank, item)
    return {n: {**brief(item), "here": bool(rank[0]), "languages": told(item), **beside(item, library.all[n]["file"])} for n, (rank, item) in out.items()}


def beside(item, file) -> dict:
    """A download beside the file that is there: which one it would replace, and whether it is the sharper one."""
    return {"file": file["id"], "has": sharp(file), "better": item["resolution"] > file["resolution"]}


def brief(item) -> dict:
    size, left = item["size"], item["left"]
    return {"server": item["server"], "n": item["n"], "release": item["release"], "size": size, "sharp": item["quality"] if item["server"] == "lidarr" else sharp(item), "quality": item["quality"], "part": round(100 * (1 - left / size), 1) if size else 0,
            "rest": item["rest"]}


def newer(library, r) -> int:
    """Of a finding about the file of a film: 1 when the library has a newer one by now, -1 when the finding speaks of one
    that came after the library was read, and otherwise 0. Radarr counts its files up."""
    server, one = library.of(r["link"])
    if not one or server != "radarr" or r["group"] != "film_files" or "file" not in one or not str(r["id"]).isdigit():
        return 0
    return (one["file"]["id"] > int(r["id"])) - (one["file"]["id"] < int(r["id"]))


def stands(library, r) -> bool:
    """Whether a finding is still about the file that is there, which may have been replaced since the check."""
    return newer(library, r) <= 0


def repairs(library, rows, arrived) -> list:
    """The findings with the film each is about, the ones people love most first."""
    out = []
    for r in filter(lambda r: stands(library, r), rows):
        server, one = library.of(r["link"])
        codes = [n["code"] for n in r["notes"]]
        kind = "gap" if r["group"] == "gaps" else next((c for c in codes if c in ("dub_only", "short")), codes[0] if codes else "")
        ahead = newer(library, r) < 0   # of the file it speaks of nothing is known here yet but what the finding says
        file, about = one["file"] if one and "file" in one and not ahead else None, card(one) if one and server == "radarr" and "file" in one else small(one) if one and server == "sonarr" else None
        out.append({**r, "server": server, "kind": kind, "votes": one["votes"] if one and "votes" in one else 0, "art": f"{'r' if server == 'radarr' else 's'}{one['id']}" if one else "",
                    "of": one["id"] if one else None, "about": {**about, "sharp": "", "size": 0} if ahead else about, "ahead": ahead,
                    "language": one.get("language", "") if one else "", "spoken": spoken(file) if file else [], "length": file["min"] if file else 0,
                    "come": arrived.get(one["id"]) if one and server == "radarr" and not ahead else None})
    return sorted(out, key=lambda r: ({"high": 0, "medium": 1}.get(r["level"], 2), not (r["come"] or {}).get("here"), -r["votes"]))


# ---- series of films

def sagas(library, without=()) -> dict:
    """Every series of films with a part here, by how many of its parts are missing. Only what is out counts."""
    out = {"one": [], "more": [], "complete": []}
    for c in library.table.get("sagas", ()):
        parts, love = [], 0
        for p in c["parts"]:
            f = library.by_tmdb.get(p["tmdb"])
            here = bool(f and "file" in f)
            if not here and (p["tmdb"] in without or AGAIN.search(p["title"])):
                continue
            love += p["votes"] if here else 0
            parts.append({"tmdb": p["tmdb"], "title": p["title"], "year": p["year"], "art": f"r{f['id']}" if f else "", "state": "here" if here else "missing" if p["out"] else "soon",
                          "asked": bool(f and f["wanted"] and not here), "sharp": sharp(f["file"]) if here else ""})
        have, gone = sum(p["state"] == "here" for p in parts), sum(p["state"] == "missing" for p in parts)
        if have and len(parts) > 1:
            out["complete" if not gone else "one" if gone == 1 else "more"].append({"id": c["id"], "title": re.sub(r"\s+Collection$", "", c["title"]), "have": have, "gone": gone, "parts": parts,
                                                                                     "love": round(love / (have + gone))})
    for rows in out.values():
        rows.sort(key=lambda s: -s["love"])
    return out


# ---- downloads

# Some sites put their address before the name, and a server that names the file anew may leave nothing of it but the words.
SITE = re.compile(r"\s*\[?\s*www(?:\.[\w.-]+\.\w{2,6}\s*\]?\s*-|[. _]+[\w-]{2,}[. _]+(?:com|org|net|info|to|cc|ws|me|tv|io|xyz|site)(?![^\W_])\s*\]?)[\s._-]*", re.I)
YEAR = re.compile(r"(?<!\d)(19[2-9]\d|20[0-4]\d)(?!\d)")


def unsigned(name) -> str:
    """A name without the address of a site before it. There is a film that is called like one."""
    rest = name[found.end():] if (found := SITE.match(name)) else name
    return rest if re.match(r"[\W_]*[^\W\d_]", rest) or any(m.start() > 1 for m in YEAR.finditer(rest)) else name


def named(release) -> tuple:
    """(title, year) as the name of a release has them, ("", 0) when it has no year behind a title."""
    text = unsigned(release or "")
    years = [m for m in YEAR.finditer(text) if m.start() > 1]
    if not years:
        return "", 0
    last = next((m for m in reversed(years) if not re.search(r"(?:1080|2160|720|480)[pi]", text[:m.start()], re.I)), years[0])
    return plain(text[:last.start()]), int(last.group())


def known(library, release):
    """The film of this library that a release is by its name, or None. A year may differ by one between two sources."""
    title, year = named(release)
    if not title:
        return None
    rows = sorted((f for f in library.by_name.get(title, ()) if abs(f["year"] - year) <= 1), key=lambda f: abs(f["year"] - year))
    return rows[0] if len(rows) == 1 or rows and rows[0]["year"] != rows[1]["year"] else None


def face(library, item) -> tuple:
    """(the film or series of this library that a download is for, and how the pages show it). An album comes with its
    names. Of a film that the server did not recognise, the name of the release is held against the films of the library."""
    server = item["server"]
    if server == "lidarr":
        return None, {"art": f"l{item['of']}" if item["of"] else "", "title": item["album"], "sub": item["artist"], "year": 0, "season": None, "of": item["of"] or None}
    one = library.all.get(item["of"]) or item["state"] == "stuck" and known(library, item["release"]) or None if server == "radarr" else library.shows.get(item["of"])
    return one, {"art": f"{server[0]}{one['id']}" if one else "", "title": one["title"] if one else "", "sub": "", "year": one["year"] if one else 0, "season": item["season"], "of": one["id"] if one else None}


def source(item, torrents, origins=Sources()) -> dict:
    """Where a download is from, as every page tells it: `origins.Sources.line` decides."""
    return origins.line(item["server"], item["download"], torrents.get(item["download"].upper()), item["indexer"], item["protocol"] if item["protocol"] in ("torrent", "usenet") else "", item["release"])


def moving(torrent) -> dict:
    """How fast a download comes, and since when nothing has, as far as its torrent tells that."""
    if not torrent or torrent["state"] != "loading":
        return {"speed": None, "still": None}
    return {"speed": torrent["down"], "still": torrent.get("came") or torrent["active"] or torrent["added"] if not torrent["down"] else None}


ORDER = ("better", "title", "worse", "unread", "packed", "disc", "sample", "done", "other")


def downloads(library, queue, hidden=(), begun={}, faulty=(), torrents={}, unpacked=(), in_vain=(), origins=Sources()) -> dict:
    """What comes now, what waits, and what has come and was not taken, by its reason. `begun` says of a download what is
    being done with it, or that it is done: such a one leaves the page before it leaves the queue. A server calls a copy no
    upgrade by its picture alone. One that is sharper all the same, or in the original language where the film is only
    dubbed, or for one of the `faulty` films, stands by itself, so that it is not put away with the others. What was tried
    `in_vain` is not offered again as one that can go in without a question."""
    active, waiting, stuck, best = [], [], [], {}
    for item in queue:
        films, (busy, part) = item["server"] == "radarr", begun.get((item["server"], item["n"]), ("", None))
        if busy == "gone":
            continue
        one, about = face(library, item)
        row = {**brief(item), "key": key_of(item), **about, "busy": busy, "source": source(item, torrents, origins)}
        if item["state"] == "stuck":
            if key_of(item) in hidden or item["cause"] == "soon":
                continue
            sure = films and bool(one) and known(library, item["release"]) is one
            has = one["file"] if films and one and "file" in one else None
            row.update(sure=sure, ready=False, unpacked=(item["server"], item["download"]) in unpacked, doubt=item["cause"] == "title" and bool(one) and not sure, said=item["said"][0] if item["said"] else "", languages=told(item),
                       language=one["language"] if films and one else "", right=not films or not one or answers(item, one), **(beside(item, has) if has else {"file": 0, "has": "", "better": True}), **({"part": part} if busy else {}))
            row["better"] = row["better"] and row["right"] and not row["doubt"]   # a sharper picture in another language, or of another film, is no better copy
            row["helps"] = "" if not has or not row["right"] or row["doubt"] else "sharper" if row["better"] else "language" if spoken(has) and one["language"] in LANGUAGES and one["language"] not in spoken(has) else "fault" if one["id"] in faulty else ""
            cause = "sample" if films and one and extra(item["release"], one["title"]) else "better" if item["cause"] == "worse" and row["helps"] else item["cause"]
            stuck.append((cause, row))
            if sure and not has and row["right"] and cause not in NO_FILM and (item["server"], item["n"]) not in in_vain:
                rank = (item["resolution"], item["size"])
                if one["id"] not in best or rank > best[one["id"]][0]:
                    best[one["id"]] = (rank, row)
        elif item["rest"] or (torrents.get(item["download"].upper()) or {}).get("state") == "loading":   # one that stands still has no time left to tell
            active.append({**row, **moving(torrents.get(item["download"].upper()))})
        else:
            waiting.append((item["server"], key_of(item)))
    active.sort(key=lambda r: (r["still"] is not None, not r["rest"], r["rest"] or 0, -(r["still"] or 0)))   # what stopped last comes before what stands still for weeks
    for _, row in best.values():   # what may go in without a question: the best download of a film that has no file
        row["ready"] = not row["busy"]
    return {"active": active, "waits": len(waiting), "waiting": waiting, "sites": sites(r for _, r in stuck), "stuck": grouped(stuck)}


def sites(rows) -> list:
    rows = list(rows)
    many, own = Counter(r["source"]["site"] for r in rows), Counter(r["source"]["site"] for r in rows if r["source"]["guarded"])
    return [[site, count, mostly(own[site], count)] for site, count in many.most_common()]


def only(found, fits) -> dict:
    """The same without the downloads that are not to be told of. `fits` is asked with the server and the key of each."""
    stuck = [(g["cause"], r) for g in found["stuck"] for r in g["rows"] if fits(r["server"], r["key"])]
    waiting, known = [w for w in found["waiting"] if fits(*w)], {site: n for n, (site, *_) in enumerate(found["sites"])}   # of two sites with as many, the order stays
    return {"active": [r for r in found["active"] if fits(r["server"], r["key"])], "waits": len(waiting), "waiting": waiting, "sites": sorted(sites(r for _, r in stuck), key=lambda s: (-s[1], known[s[0]])), "stuck": grouped(stuck)}


def grouped(rows) -> list:
    """Downloads as (reason, row), by their reason."""
    groups = defaultdict(list)
    for cause, row in rows:
        groups[cause].append(row)
    return [{"cause": c, "count": len(groups[c]), "size": sum(r["size"] for r in groups[c]), "ready": sum(r["ready"] for r in groups[c]), "rows": sorted(groups[c], key=lambda r: (not r["ready"], not r["of"], -r["size"]))} for c in ORDER if groups.get(c)]


def of_site(groups, site) -> list:
    """The same for the downloads of one site. "-" stands for those of which nobody knows where they are from."""
    return grouped((g["cause"], r) for g in groups for r in g["rows"] if r["source"]["site"] == ("" if site == "-" else site))


# ---- an evening, and the space

def loved(library, without=()) -> list:
    """Films many people like of which the copy here is a poor one, the best known first."""
    rows = [f for f in library.films if f["rating"] >= LOVED and f["votes"] >= LOVED_VOTES and f["file"]["resolution"] < 1080 and str(f["id"]) not in without]
    return sorted(rows, key=lambda f: -f["votes"])


def poor(library, f, arrived) -> dict:
    """A loved film with a poor copy, in the shape of a finding. `arrived` has only downloads that are sharper."""
    return {"kind": "poor", "of": f["id"], "server": "radarr", "title": f["title"], "art": f"r{f['id']}", "about": card(f), "language": f["language"], "spoken": spoken(f["file"]), "length": f["file"]["min"], "notes": [],
            "come": arrived.get(f["id"]), "plex": library.in_plex(f)}


def evening(library, minutes=130, mood="any", family=False, unseen=True, without=()) -> list:
    """Films for one evening. They come in the order of how well they are liked; the page takes a few by chance."""
    likes, dislikes = MOODS.get(mood) or (None, set())
    out = [f for f in library.films if 60 < f["min"] <= minutes and f["rating"] >= GOOD and f["votes"] >= GOOD_VOTES and f["file"]["resolution"] >= 1080 and f["id"] not in without
           and (not likes or likes & set(f["genres"]) and not dislikes & set(f["genres"])) and (not family or f["cert"] in FAMILY and "Horror" not in f["genres"]) and not (unseen and library.seen(f))]
    return sorted(out, key=lambda f: -f["rating"] * min(1, f["votes"] / 200_000))


def space(library, queue, now, limit=90, of=NAMES) -> dict:
    """What a section that is not in `of` takes is counted with the rest of the disk. How fast the disk fills is told by all
    that came."""
    films, series = library.films if "films" in of else [], list(library.series.values()) if "series" in of else []
    kinds = {k: [0, 0] for k in ("4K", "1080p", "less", "series")}
    for f in films:
        kind = kinds[s if (s := sharp(f["file"])) in kinds else "less"]
        kind[0], kind[1] = kind[0] + 1, kind[1] + f["file"]["size"]
    kinds["series"] = [len(series), sum(s["size"] for s in series)]
    music = library.music if "music" in of else None
    if music:
        kinds["music"] = [music["artists"], music["size"]]
    disk = next(iter(library.table.get("disks") or ()), None)
    today = datetime.fromtimestamp(now, timezone.utc).date()
    days, every = _came(films, series), _came(library.films, library.series.values())
    heavy, large = [f for f in films if f["file"]["size"] >= HEAVY], [s for s in series if s["large"]]
    waiting = [i for i in queue if i["state"] == "stuck" and i["cause"] != "soon" and OF[i["server"]] in of]
    out = {"kinds": kinds, "disk": None, "days": [[d, days.get(d, 0)] for d in ((today - timedelta(days=n)).isoformat() for n in range(13, -1, -1))],
           "stuck": [len(waiting), sum(i["size"] for i in waiting)], "heavy": [len(heavy), sum(f["file"]["size"] for f in heavy)],
           "large": [len(large), sum(s["large"] for s in large), sum(s["large_size"] for s in large)],
           "largest": [card(f) for f in sorted(films, key=lambda f: -f["file"]["size"])[:14]], "series": [{**small(s), "files": s["large"], "size": s["large_size"]} for s in sorted(large, key=lambda s: -s["large_size"])[:14]], **({"music": music} if music else {})}
    if disk:
        used = disk["total"] - disk["free"]
        pace = sum(every.get((today - timedelta(days=n)).isoformat(), 0) for n in range(1, 15)) / 14
        until = max(0, round(disk["total"] * limit / 100) - used)
        out["disk"] = {**disk, "used": used, "other": max(0, used - sum(k[1] for k in kinds.values())), "limit": limit, "until": until, "pace": round(pace), "days": round(until / pace) if pace > 0 else None}
    return out


def _came(films, series) -> Counter:
    """How much came on each day."""
    days = Counter()
    for f in films:
        days[f["file"]["added"][:10]] += f["file"]["size"]
    for s in series:
        days.update(s["days"])
    return days


def newest(library, many=16) -> list:
    return [{**card(f), "added": f["file"]["added"]} for f in sorted(library.films, key=lambda f: f["file"]["added"], reverse=True)[:many]]


# ---- the plan of the day

def choices(library, fixes, series, poor, sharper={}) -> list:
    """Every decision that could be taken today, in a list for each kind, the best loved first. Of a poor copy whose better
    one is on its way there is nothing to decide. The name of one stays, whatever becomes of its film."""
    kinds = [[{"kind": "arrived", "fault": r["kind"], **_of(r)} for r in fixes if r["about"] and (r["come"] or {}).get("here")],
             [{"kind": "poor", "about": card(f), "of": f["id"], "server": "radarr", "language": f["language"], "come": sharper.get(f["id"])} for f in poor if sharper.get(f["id"], {"here": True})["here"]],
             [{"kind": r["kind"], **_of(r)} for r in fixes if r["about"] and r["level"] == "high" and r["server"] == "radarr" and not r["come"] and not r["ahead"] and r["kind"] in ("short", "dub_only")],
             [{"kind": "part", "saga": s["title"], "saga_id": s["id"], "have": s["have"], "part": part, "about": {"art": part["art"] or next(p["art"] for p in s["parts"] if p["state"] == "here"), "title": part["title"], "year": part["year"]}}
              for s in series["one"] for part in s["parts"] if part["state"] == "missing" and not part["asked"] and s["have"] > 1]]
    def file(of):
        return (library.all.get(of) or {}).get("file", {}).get("id", 0)
    return [[{**one, "name": f"p{one['saga_id']}.{one['part']['tmdb']}"} if one["kind"] == "part" else {**one, "name": f"{one['server'][0]}{one['of']}", "file": file(one["of"])} for one in rows] for rows in kinds]


def pick(kinds, many, names=(), titles=()) -> list:
    """The few that are worth most: what has arrived already comes first, then one of each kind, and again from the start
    until there are enough. Those of `names`, and those with one of these titles, are there already."""
    out, names, titles, kinds = [], set(names), set(titles), [iter(rows) for rows in kinds]
    while len(out) < many and kinds:
        for rows in list(kinds):
            one = next((one for one in rows if one["name"] not in names and one["about"]["title"] not in titles), None)
            if one:
                names.add(one["name"])
                titles.add(one["about"]["title"])
                out.append(one)
            else:
                kinds.remove(rows)
    return out[:max(0, many)]


def _of(r) -> dict:
    return {k: r[k] for k in ("about", "of", "server", "group", "id", "come", "language", "spoken", "length", "tool", "notes")}
