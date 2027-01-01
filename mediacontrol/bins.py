# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The bin: where a superfluous copy goes when somebody says so. The file is renamed inside its own share, so nothing is written
again and it can be put back as it was. What is in the bin takes as much room as before; only deleting it for good, which is
asked for apart and for one at a time, gives that back.

Nothing here happens by itself, and right before something does everybody is asked anew who could object: the disk, Plex, Radarr
or Sonarr, and Transmission. One who does not answer is taken for an objection. A file leaves only while the copy that stays is
there and can be read, and it is deleted only while there is still one that can.

What is in the bin stands in a book of its own, and there first: whatever ends the desk in the middle of an act, the book says
what was meant, and the next start looks where the files are."""
from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import threading
import time

from . import copies, media, store
from .torrents import Ground, place

NAME = copies.BIN            # a folder that begins with a dot is left out by Plex and by the scans of Radarr
IGNORE = "# What lies here was taken out of the library. Plex shall not list it.\n*\n*/*\n"
YOUNG = 600                  # seconds; a file that was written to since may still be on its way
PIECE, PIECES = 65536, 16    # so much is read at so many places of the copy that stays
WAITS = 300                  # seconds; Transmission can take a minute for an answer, and another act may be before this one
ASKED = 40                   # torrents that are asked for their files on the spot; while there are more, it has to wait
SHARE = re.compile(r"/volume(?:USB|SATA)?\d+/[^/]+(?=/)")
BESIDE = re.compile(r"\.(?:srt|ass|ssa|sub|idx|sup|vtt|smi|nfo|jpe?g|png|tbn|edl)$", re.I)   # what belongs to one file, when it is called like it
FILM = re.compile(r"\.(?:mkv|mp4|m4v|avi|ts|m2ts|mov|wmv|mpe?g|webm|flv|ogm|divx|vob|iso|strm)$", re.I)
ROW = {"state": str, "at": (int, float), "title": str, "section": str, "server": str, "of": int, "season": (int, type(None)), "episode": (int, type(None)), "library": str, "plex": str, "box": str, "size": int, "files": list, "stays": dict}


def top(path, series=False) -> str:
    """The folder that the bin for a file is in. On a Synology that is the shared folder, since a file can only be renamed
    inside one. Elsewhere it is the folder that the films or the series are in, as far as it is on the same disk."""
    path = os.path.realpath(path).replace("\\", "/")
    if found := SHARE.match(path):
        return found[0]
    at = os.path.dirname(path)
    disk = os.stat(at).st_dev
    for _ in range(1 + series):
        up = os.path.dirname(at)
        if os.path.dirname(up) == up or os.stat(up).st_dev != disk or not os.access(up, os.W_OK | os.X_OK):
            break
        at = up
    return at


def beside(path) -> list:
    """What lies beside a film and belongs to it alone: what is called like it, unless another film there is called so too."""
    folder, name = os.path.split(path)
    stem, out = os.path.splitext(name)[0], []
    names = [e.name for e in os.scandir(folder) if e.is_file(follow_symlinks=False) and e.name != name]
    others = [os.path.splitext(n)[0] for n in names if FILM.search(n)]
    for n in sorted(names):
        if BESIDE.search(n) and n.startswith((stem + ".", stem + "-")) and not any(n.startswith((o + ".", o + "-")) and len(o) >= len(stem) for o in others):
            out.append(f"{folder}/{n}")
    return out


def readable(path, seconds=0) -> bool:
    """Whether a film can be read from its beginning to its end. One that a download never filled has its full size and is
    empty inside."""
    try:
        file, size = media.opened(path)
        with file:
            empty = 0
            for n in range(PIECES):
                file.seek(max(0, size - PIECE) * n // (PIECES - 1))
                piece = file.read(PIECE)
                if len(piece) < min(PIECE, size) or not piece:
                    return False
                empty += piece.count(0) == len(piece)
    except (OSError, ValueError):
        return False
    about = media.facts(path)
    if empty > 1 or not about or not about["real"]:   # one such piece can be a gap that was left on purpose
        return False
    return not (about["minutes"] and seconds) or abs(about["minutes"] - seconds / 60) <= max(2, seconds / 2000)


def sound(row) -> bool:
    """Whether a line of the book is one that this version has written."""
    return isinstance(row, dict) and all(isinstance(row.get(k), kind) and not isinstance(row.get(k), bool) for k, kind in ROW.items()) and row["state"] in ("begins", "in", "back", "goes") and bool(row["files"]) \
        and all(isinstance(f, dict) and all(isinstance(f.get(k), str) and f[k] for k in ("from", "to")) and isinstance(f.get("plex"), str) and type(f.get("size")) is int and type(f.get("ino")) is int and f["to"].startswith(row["box"] + "/") for f in row["files"]) \
        and f"/{NAME}/" in row["box"] and ".." not in row["box"].split("/") and all(".." not in f["to"].split("/") for f in row["files"]) and isinstance(row["stays"].get("path"), str) and type(row["stays"].get("size")) is int


class Bins:
    def __init__(self, desk, refused):
        self.desk, self.refused, self.lock, self.one = desk, refused, threading.RLock(), threading.Lock()
        self.rows, self.strange, self.gone, self.last, self.blind = {}, {}, {}, 0, False   # `strange`: lines that somebody else wrote, which are kept as they are; `gone`: {path: [size, when]} of what was deleted since Plex was read
        try:
            table = store.kept(self.path, {"rows": {}, "gone": {}, "last": 0}, desk.notes)
        except OSError:   # it may be in the best of health. Without it nobody knows what is in the bin, so nothing is done
            self.blind = True
            return
        for n, row in table["rows"].items():
            (self.rows if n.isdigit() and sound(row) else self.strange)[n] = row
        self.gone = {path: x for path, x in table["gone"].items() if isinstance(x, list) and len(x) == 2 and all(type(n) is int for n in x)}
        self.last = max(table["last"], 0, *map(int, self.rows))
        for n in [n for n, row in self.rows.items() if row["state"] != "in"]:   # what an end of the desk has cut off
            self._settle(n)

    @property
    def path(self):
        return self.desk._path("bin.json")

    def _save(self, must=False):
        """In plain letters: the name of a file can have bytes that are none, and with another name it could not be put back.
        What is to be done `must` stand there first. What is done is found out by the next start, when it does not."""
        try:
            store.write(self.path, json.dumps({"format": store.FORMAT, "last": self.last, "gone": self.gone, "rows": {**self.strange, **self.rows}}, separators=(",", ":")))
        except OSError:
            if must:
                raise self.refused("bin_book") from None

    def away(self, taken=0) -> frozenset:
        """What the book about the copies still tells of, {(its name in Plex, the size)}: what is in the bin, and what was
        deleted from there since Plex was read at `taken`."""
        with self.lock:
            return frozenset((f["plex"], f["size"]) for row in self.rows.values() for f in row["files"] if f["plex"]) | frozenset((path, size) for path, (size, at) in self.gone.items() if at >= taken)

    # ---- what can be done

    def can(self, g, v) -> str:
        """Why a superfluous copy cannot go, or "", as far as that is known without asking anybody. Whoever does it asks anew."""
        if v["known"] is not False:
            return "bin_known"
        if len(v["files"]) != 1:
            return "bin_parts"
        if v["others"] or v["names"] > 1:
            return "bin_names"
        if v["held"] is not False:
            return "bin_held" if v["held"] else "bin_unasked"
        return "" if v["there"] is True and v["spot"] and self.allowed(v["real"], g["section"] == "series") else "bin_rights"

    @staticmethod
    def allowed(path, series) -> bool:
        """Whether the desk may take a file out of its folder and put it into the bin. Only a try can prove it."""
        try:
            above = top(path, series)
        except OSError:
            return False
        home = f"{above}/{NAME}"
        return all(os.access(folder, os.R_OK | os.W_OK | os.X_OK) for folder in (os.path.dirname(path), home if os.path.isdir(home) else above))

    def rights(self, of) -> list:
        """The shares that copies lie in, each with what the desk may do there."""
        shares = {}
        for g in (g for g in self.desk.copies.groups() if g["section"] in of):
            for v in g["versions"]:
                folder = os.path.dirname(self.desk.here(v["path"])).replace("\\", "/")
                name = found[0] if (found := SHARE.match(folder + "/")) else folder
                shares.setdefault(name, folder)
        return [{"path": name, "read": os.access(folder, os.R_OK | os.X_OK), "write": all(os.access(f, os.W_OK | os.X_OK) for f in (folder, name))} for name, folder in sorted(shares.items())][:40]

    # ---- asking everybody

    @contextlib.contextmanager
    def _alone(self):
        """One act after the other: what the one has asked about must not change by another one meanwhile."""
        if self.blind:
            raise self.refused("bin_book")
        if not self.one.acquire(timeout=WAITS):
            raise self.refused("bin_busy")
        try:
            yield
        finally:
            self.one.release()

    def _same(self, v, alone=False) -> str:
        """Where a file lies, when it is still the one that was compared. The number of a disk changes with a start of the
        computer, that of a file does not."""
        now = {**v, "there": None, "other": False, "spot": "", "real": "", "since": 0, "names": 0}
        copies.look_at(now, self.desk.settings["folders"])
        inner = [[spot.split(":")[-1] for spot in x["spot"].split()] for x in (v, now)]
        if now["there"] is not True or not inner[1] or inner[0] and inner[0] != inner[1] or alone and now["since"] > v["since"] + 2:
            raise self.refused("bin_changed")
        if alone and now["names"] != 1:
            raise self.refused("bin_names")
        if alone and (os.path.islink(self.desk.here(v["path"])) or 0 <= time.time() - os.stat(now["real"]).st_mtime < YOUNG):
            raise self.refused("bin_changed")
        return now["real"].replace("\\", "/")

    def _server(self, g, v, stays, box):
        """Radarr or Sonarr says at this moment which file it has. It may have taken in the one that is to go."""
        name = "radarr" if g["section"] == "films" else "sonarr"
        if not self.desk.has(name):
            return
        if not g["of"]:
            raise self.refused("bin_known")
        server = self.desk.shelf.server(name)
        files = self._files(server, name, g["of"])
        alike = [f for f in files if (copies.tail(f.get("path")), f.get("size")) == (copies.tail(v["path"]), v["size"])]
        if any(f["path"] != stays["path"] or stays["path"] == v["path"] for f in alike):
            raise self.refused("bin_known")
        had = {o["file"] for o in g["rows"] if o["known"]}
        if not had <= {f.get("id") for f in files} or name == "radarr" and files and not had:
            raise self.refused("bin_changed")
        rubbish = server.ask("config/mediamanagement").get("recycleBin") or ""
        if rubbish and place(box)[:len(place(self.desk.here(rubbish)))] == place(self.desk.here(rubbish)):   # it empties itself
            raise self.refused("bin_failed", rubbish)

    @staticmethod
    def _files(server, name, of) -> list:
        if name == "radarr":
            film = server.ask(f"movie/{int(of)}")
            return [film["movieFile"]] if film.get("hasFile") and film.get("movieFile") else []
        return server.ask("episodefile", seriesId=int(of)) or []

    def _plex(self, g):
        """Plex still lists exactly these files, and nobody watches one of them."""
        plex = self.desk.apps._app("plex")
        entry = next(iter(plex.container(f"library/metadata/{int(g['plex'])}", checkFiles=1).get("Metadata") or ()), {})
        there = {(path, size) for v in copies.versions(entry) for path, size in v["files"] if os.path.lexists(self.desk.here(path))}   # one that is gone it can list for a long time
        if there != {(path, size) for v in g["rows"] for path, size in v["files"]}:
            raise self.refused("bin_changed")
        if any(str(m.get("ratingKey")) == g["plex"] for m in plex.container("status/sessions").get("Metadata") or ()):
            raise self.refused("bin_plays")

    def _torrents(self, v, real):
        """No torrent has its data at this place or has the same data at another one. It is asked for all of them at this
        moment: one can have been added since."""
        keeper = self.desk.torrents
        if not keeper.ready():
            return
        living = list(keeper._torrents(keeper._server(), ("totalSize",)).values())
        ground = Ground([{**t, "places": [place(self.desk.here(f"{(t.get('downloadDir') or '').rstrip('/')}/{t['name']}"))]} for t in living])
        if ground.beside([place(self.desk.here(v["path"])), place(real)], None):
            raise self.refused("bin_held")
        known = self.desk.copies.sizes
        new = [t["hash"] for t in living if t["hash"] not in known and (t.get("totalSize") or 0) >= v["size"]]
        told = keeper.sizes(new, copies.LEAST) if 0 < len(new) <= ASKED else {}
        if any(v["size"] in known.get(t["hash"], ()) for t in living) or any(v["size"] in sizes for sizes in told.values()):
            raise self.refused("bin_held")
        if set(new) - set(told):
            raise self.refused("bin_unasked")

    # ---- the three acts

    def move(self, g, v, every, now) -> dict:
        """Takes one superfluous copy out of the library. `g` is what it is a copy of, judged at this moment, and `every` all
        there are: a file with two episodes stands in two of them."""
        if v["mark"] != "extra" or any(o["mark"] != "extra" for other in every for o in other["rows"] if o["path"] == v["path"]):
            raise self.refused("bin_changed")
        if why := self.can(g, v):
            raise self.refused(why)
        stays = next(o for o in g["rows"] if o["n"] == v["beside"])
        with self._alone():
            real, home = self._same(v, True), self._same(stays).split("\n")
            above = top(real, g["section"] == "series")
            with self.lock:
                self.last += 1
                n = str(self.last)
            box = f"{above}/{NAME}/{time.strftime('%Y-%m-%d', time.localtime(now))}-{n}"
            self._server(g, v, stays, box)
            self._plex(g)
            self._torrents(v, real)
            if not all(readable(path, stays["seconds"] if len(home) == 1 else 0) for path in home):
                raise self.refused("bin_unread")
            self._same(v, True)   # all of that took its time
            row = {"state": "begins", "at": round(now), "title": g["title"], "section": g["section"], "server": "radarr" if g["section"] == "films" else "sonarr", "of": g["of"] or 0, "season": g["season"], "episode": g["episode"], "library": str(g["library"]), "plex": g["plex"], "box": box, "size": v["size"], "picture": copies.sharp(v),
                   "files": [{"from": path, "to": f"{box}/{path[len(above):].lstrip('/')}", "plex": v["path"] if path == real else "", "size": (about := os.stat(path)).st_size, "ino": about.st_ino} for path in (real, *beside(real))],
                   "stays": {"path": home[0], "size": stays["size"], "parts": [[path, size] for path, (_, size) in zip(home, stays["files"])], "seconds": stays["seconds"], "picture": copies.sharp(stays)}}
            with self.lock:
                self.rows[n] = row
                try:
                    self._save(True)
                except self.refused:
                    del self.rows[n]
                    raise
            try:
                self._open(f"{above}/{NAME}", box)
                self._carry(row["files"])
            except OSError as error:
                self._settle(n)
                raise self._why(error) from None
            self._set(n, "in")
        self._tell(row)
        return {"id": n, "size": row["size"], "files": len(row["files"])}

    def back(self, n) -> dict:
        """Puts it back where it was. What lies there by now is not written over."""
        with self._alone():
            row = self._row(n)
            if any(os.path.lexists(f["from"]) for f in row["files"]):
                raise self.refused("bin_taken")
            self._intact(row)
            self._set(n, "back")
            try:
                self._carry([{**f, "from": f["to"], "to": f["from"]} for f in row["files"]])
            except OSError as error:
                self._settle(n)
                raise self._why(error) from None
            self._drop(n)
        self._tell(row)
        return {"size": row["size"]}

    def delete(self, n, size) -> dict:
        """Deletes it for good, as long as there is still a copy that can be read: the one that stayed, or another one that
        Radarr or Sonarr has by now. `size` is the one that was spoken of."""
        with self._alone():
            row = self._row(n)
            if size != row["size"]:
                raise self.refused("bin_changed")
            self._intact(row)
            if not self._stays(row) and not self._follows(row):
                raise self.refused("bin_last")
            self._set(n, "goes")
            try:
                for f in reversed(row["files"]):   # the film last: as long as it is there, so is the line in the book
                    os.unlink(f["to"])
            except OSError as error:
                self._settle(n)
                raise self._why(error) from None
            taken = self.desk.copies.book().get("taken", 0)
            self.gone = {**{path: x for path, x in self.gone.items() if x[1] >= taken}, row["files"][0]["plex"]: [row["files"][0]["size"], int(self.desk.clock()) + 1]}
            self._drop(n)
        return {"size": row["size"]}

    # ---- with the disk

    def _row(self, n) -> dict:
        row = self.rows.get(str(n))
        if row and row["state"] != "in":   # its disk was not there when the desk was started
            self._settle(str(n))
            row = self.rows.get(str(n))
        if not row or row["state"] != "in":
            raise self.refused("bin_away" if row else "gone")
        return row

    def _set(self, n, state):
        with self.lock:
            before, self.rows[n] = self.rows[n], {**self.rows[n], "state": state}
            try:
                self._save(state != "in")
            except self.refused:
                self.rows[n] = before
                raise

    def _drop(self, n):
        """Forgets it, and takes away the folders that were made for it, as far as there is nothing in them."""
        with self.lock:
            row = self.rows.pop(n)
            self._save()
        for folder in sorted({os.path.dirname(f["to"]) for f in row["files"]}, key=len, reverse=True):
            while folder.startswith(row["box"]):
                with contextlib.suppress(OSError):
                    os.rmdir(folder)
                folder = os.path.dirname(folder)

    def _why(self, error):
        return self.refused("bin_rights" if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS) else "bin_taken" if error.errno == errno.EEXIST else "bin_failed", errno.errorcode.get(error.errno or 0, ""))

    @staticmethod
    def _open(home, box):
        """The bin of a share, and a folder in it that nobody else has: nothing in there can be written over."""
        if os.path.islink(home):
            raise OSError(errno.EEXIST, "a link")
        with contextlib.suppress(FileExistsError):
            os.mkdir(home)
        if not os.path.exists(f"{home}/.plexignore"):
            with open(f"{home}/.plexignore", "w", encoding="ascii", newline="\n") as f:
                f.write(IGNORE)
        os.mkdir(box)

    @staticmethod
    def _carry(files):
        """Gives each file its new name, and all of them their old one again when one cannot have it. The second name is made
        before the first is taken away, so that nothing is ever written over; where a disk knows no second names, it is
        looked at first."""
        def rename(old, new):
            os.makedirs(os.path.dirname(new), exist_ok=True)
            try:
                os.link(old, new, follow_symlinks=False) if os.link in os.supports_follow_symlinks else os.link(old, new)
            except FileExistsError:
                raise
            except (OSError, NotImplementedError) as error:
                if getattr(error, "errno", None) in (errno.EXDEV, errno.ENOENT, errno.EROFS, errno.ENOSPC):
                    raise
                if os.path.lexists(new):
                    raise FileExistsError(errno.EEXIST, "it is there") from None
                os.rename(old, new)
                return
            try:
                os.unlink(old)
            except OSError:
                with contextlib.suppress(OSError):
                    os.unlink(new)
                raise
        done = []
        try:
            for f in files:
                about = os.lstat(f["from"])
                if (about.st_size, about.st_ino) != (f["size"], f["ino"]):
                    raise OSError(errno.ESTALE, "another file")
                rename(f["from"], f["to"])
                done.append(f)
        except OSError:
            for f in reversed(done):
                with contextlib.suppress(OSError):
                    rename(f["to"], f["from"])
            raise

    def _intact(self, row):
        """What is in the bin is what was put there."""
        try:
            fine = all((about := os.lstat(f["to"])).st_size == f["size"] and about.st_ino == f["ino"] for f in row["files"])
        except OSError:
            fine = False
        if not fine:
            raise self.refused("gone")

    def _stays(self, row) -> bool:
        parts = row["stays"].get("parts") or [[row["stays"]["path"], row["stays"]["size"]]]
        try:
            return all(os.stat(path).st_size == size for path, size in parts) and all(readable(path, row["stays"].get("seconds") or 0 if len(parts) == 1 else 0) for path, _ in parts)
        except OSError:
            return False

    def _follows(self, row) -> bool:
        """Whether the server has another file for it by now that can be read."""
        if not row["of"] or not self.desk.has(row["server"]):
            return False
        server = self.desk.shelf.server(row["server"])
        files = self._files(server, row["server"], row["of"])
        if row["section"] == "series":
            mine = {e.get("episodeFileId") for e in server.ask("episode", seriesId=row["of"]) if (e.get("seasonNumber"), e.get("episodeNumber")) == (row["season"], row["episode"])}
            files = [f for f in files if f.get("id") in mine]

        def whole(path, size):   # a film that was cut off still says how long it once was
            try:
                return f"/{NAME}/" not in path and os.stat(path).st_size == size and readable(path, row["stays"].get("seconds") or 0)
            except OSError:
                return False
        return any(whole(self.desk.here(f["path"]), f.get("size")) for f in files if f.get("path"))

    def _tell(self, row):
        """Plex looks at this one folder. When it does not hear that, it finds out by itself."""
        with contextlib.suppress(Exception):
            self.desk.apps._app("plex").look_into(row["library"], os.path.dirname(row["files"][0]["plex"]))

    # ---- after a start, and for the page

    def _settle(self, n):
        """What was cut off in the middle is put right by where the files are."""
        row = self.rows[n]
        home = row["box"].rpartition("/")[0]
        if not os.path.isdir(home) and row["state"] != "begins" or not os.path.isdir(os.path.dirname(home)):   # its disk is not there, and nobody can tell
            return
        left = []
        for f in row["files"]:
            here, there = (self._is(f["to"], f), self._is(f["from"], f))
            if here and there:   # it has both names: it was cut off between them, and the library keeps its own
                with contextlib.suppress(OSError):
                    os.unlink(f["to"])
            elif here:
                left.append(f)
        with self.lock:
            if left and left[0]["plex"]:
                self.rows[n] = {**row, "state": "in", "files": left}
                self._save()
            elif left:   # the film is back or was never moved, and what lay beside it goes after it
                with contextlib.suppress(OSError):
                    self._carry([{**f, "from": f["to"], "to": f["from"]} for f in left])
                self._drop(n)
            else:
                self._drop(n)

    @staticmethod
    def _is(path, f) -> bool:
        try:
            about = os.lstat(path)
        except OSError:
            return False
        return about.st_ino == f["ino"] and about.st_size == f["size"]

    def page(self, of) -> dict:
        """What is in the bin of these sections, the newest first."""
        with self.lock:
            rows = [(n, row) for n, row in self.rows.items() if row["section"] in of]
        rows.sort(key=lambda x: -x[1]["at"])
        return {"count": len(rows), "size": sum(row["size"] for _, row in rows), "blind": self.blind, "rows": [
            {"id": n, **{k: row[k] for k in ("state", "at", "title", "section", "season", "episode", "size")}, "picture": str(row.get("picture") or ""), "art": f"{row['server'][0]}{row['of']}" if row["of"] else "", "name": os.path.basename(row["files"][0]["from"]), "from": row["files"][0]["plex"] or row["files"][0]["from"], "to": row["files"][0]["to"], "more": len(row["files"]) - 1,
             "stays": {"path": row["stays"]["path"], "name": os.path.basename(row["stays"]["path"]), "size": row["stays"]["size"], "picture": str(row["stays"].get("picture") or "")}} for n, row in rows]}

    def holds(self, of) -> list:
        """How many there are and how large they are."""
        with self.lock:
            sizes = [row["size"] for row in self.rows.values() if row["section"] in of]
        return [len(sizes), sum(sizes)]
