#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Looks through a finished package as DSM would, and starts what is in it. On Linux:

    packaging/synology/check.py dist/NAS-MediaControl-0.10.0-0010-x86_64.spk

It does what DSM does with the scripts, in a folder of its own and as whoever calls it: not as root. What only DSM
can show - the notice about an unknown publisher, the icon on its desktop, the firewall - is not seen here."""
import hashlib
import io
import json
import os
import pathlib
import random
import re
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tests import standin   # noqa: E402

LICENCES = {"python", "python-parts", "openssl-3", "sqlite", "zlib", "bzip2", "liblzma", "libffi", "expat", "mpdecimal", "libuuid", "ibm-plex"}
# The languages of the page, and the letters under which DSM looks for them in INFO.
DSM = {"en": "", "ar": "_ara", "de": "_ger", "es": "_spn", "fr": "_fre", "it": "_ita", "nl": "_nld", "pl": "_plk", "pt": "_ptb", "ru": "_rus", "tr": "_trk", "zh": "_chs"}
SCRIPTS = {"start-stop-status", "preinst", "postinst", "preuninst", "postuninst", "preupgrade", "postupgrade"}


def picture(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    return struct.unpack(">II", data[16:24])


def layout(path):
    """What is in the archive, and the unpacked INFO."""
    with tarfile.open(path, "r:") as spk:
        members = {m.name: m for m in spk}
        files = {n: spk.extractfile(m).read() for n, m in members.items() if m.isfile()}
    assert next(iter(members)) == "INFO", "INFO comes first"
    info = dict(re.findall(r'^(\w+)="(.*)"$', files["INFO"].decode("utf-8"), re.M))
    assert len(info) == len(files["INFO"].decode("utf-8").splitlines()), "a line of INFO is not one"
    assert re.fullmatch(r"\d+\.\d+\.\d+-\d{4}", info["version"]), info["version"]
    assert info["package"] == "LibraryDesk" and info["arch"] == "x86_64" and info["os_min_ver"].startswith("7.2-")
    assert info["checksum"] == hashlib.md5(files["package.tgz"]).hexdigest(), "the checksum in INFO"
    assert {n.split("/")[1] for n in files if n.startswith("scripts/")} == SCRIPTS
    for name in SCRIPTS:
        assert members[f"scripts/{name}"].mode & 0o111 and b"\r" not in files[f"scripts/{name}"] and files[f"scripts/{name}"].startswith(b"#!/bin/sh\n"), name
    assert json.loads(files["conf/privilege"])["defaults"] == {"run-as": "package"}, "it must not ask for root"
    assert (picture(files["PACKAGE_ICON.PNG"]), picture(files["PACKAGE_ICON_256.PNG"])) == ((64, 64), (256, 256))
    with tarfile.open(fileobj=io.BytesIO(files["package.tgz"]), mode="r:gz") as target:
        inside = {m.name.removeprefix("./"): m for m in target}
        read = {n: target.extractfile(inside[n]).read() for n in inside if inside[n].isfile() and n.startswith(("ui/", "conf/"))}
        scripts = re.findall(r'<script src="([\w.]+)"', target.extractfile(inside["app/mediacontrol/static/index.html"]).read().decode("utf-8"))
        called = {found[1]: json.loads(target.extractfile(inside[name]).read())["name"] for name in inside if (found := re.fullmatch(r"app/mediacontrol/i18n/(\w+)\.json", name))}
    assert len(scripts) > 5, "the scripts of the page"
    for needed in ("app/mediacontrol/__main__.py", *(f"app/mediacontrol/static/{n}" for n in (*scripts, "font-400.woff2")), "app/mediacontrol/addons/kometa/addon.ar.json", "app/library_check/i18n/ar.json", "python/bin/python3",
                   "doc/LICENSE", "doc/THIRD-PARTY.txt", *(f"doc/licences/{n}.txt" for n in LICENCES), json.loads(files["conf/resource"])["port-config"]["protocol-file"]):
        assert needed in inside, needed
    for name, member in inside.items():
        assert not name.startswith(("/", "..")) and "__pycache__" not in name and member.uid == 0, name
        assert not member.issym() or not member.linkname.startswith(("/", "..")), f"{name} leads out"
    assert len([n for n in inside if re.search(r"/ensurepip/_bundled/pip-[^/]+\.whl$", n)]) == 1, "the pip that sets up a project"
    assert not [n for n in inside if re.search(r"/lib-dynload/(_dbm|_gdbm|_curses|readline|_tkinter)|/lib(ncurses|tcl|tk|gdbm|db)[^/]*\.so", n)], "a library whose licence is not here"
    (app, tile), = json.loads(read["ui/config"])[".url"].items()
    assert app == info["dsmappname"] and tile["port"] == info["adminport"]
    assert tile["title"] == called["en"], "one name in DSM and on the page"
    assert set(called) == set(DSM), "a language of the page that DSM is not told of"
    for language, code in DSM.items():
        assert info.get("displayname" + code, info["displayname"]) == called[language], f"one name in DSM and on the page, {language}"
        assert info["description" + code].strip() and (language == "en" or info["description" + code] != info["description"]), f"the description, {language}"
        for folder in ("mediacontrol", "library_check"):
            assert f"app/{folder}/i18n/{language}.json" in inside, f"{folder}, {language}"
    assert f'dst.ports="{info["adminport"]}/tcp"'.encode() in read["conf/library-desk.sc"]
    for size in (16, 24, 32, 48, 64, 72, 256):
        assert picture(read["ui/" + tile["icon"].format(size)]) == (size, size)
    return info


def ask(port, path, body=None, session=""):
    request = urllib.request.Request(f"http://127.0.0.1:{port}/{path}", None if body is None else json.dumps(body).encode(), {"X-Desk-Session": session, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.loads(answer.read())


def free_port():
    """One below those the system hands out by itself: the port is free for a moment between two starts, and another
    test that asks for any port could be given it."""
    for port in random.sample(range(20000, 30000), 50):
        with socket.socket() as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                pass
    raise SystemExit("no free port between 20000 and 30000")


def life(path, info):
    """Installed, started, used, upgraded, stopped."""
    port = free_port()
    with tempfile.TemporaryDirectory() as place:
        place = pathlib.Path(place)
        for folder in ("spk", "target", "var"):
            (place / folder).mkdir()
        subprocess.run(["tar", "-xf", path, "-C", place / "spk"], check=True)
        subprocess.run(["tar", "-xzf", place / "spk/package.tgz", "-C", place / "target"], check=True)
        env = {"PATH": os.environ["PATH"], "SYNOPKG_PKGNAME": info["package"], "SYNOPKG_PKGDEST": str(place / "target"), "SYNOPKG_PKGVAR": str(place / "var"), "SYNOPKG_TEMP_LOGFILE": str(place / "told"),
               "MEDIACONTROL_PORT": str(port)}

        (place / "link").symlink_to(place / "target")

        def script(name, *words, **other):
            return subprocess.run([place / "spk/scripts" / name, *words], env={**env, **other}, stdout=subprocess.DEVNULL, timeout=60).returncode

        def left():
            mine = []
            for folder in pathlib.Path("/proc").glob("[0-9]*"):
                try:
                    if str(place).encode() in (folder / "cmdline").read_bytes():
                        mine.append(folder.name)
                except OSError:
                    pass
            return mine
        pip = subprocess.run([place / "target/python/bin/python3", "-B", "-c", "from mediacontrol import engine; import subprocess, sys; sys.exit(subprocess.run([*engine.pip(), '--version']).returncode)"], cwd=place / "target/app", env={**env, "PYTHONDONTWRITEBYTECODE": "1"}, stdout=subprocess.PIPE, timeout=60)
        assert pip.returncode == 0 and str(place / "target").encode() in pip.stdout, "pip answers from where it lies"
        assert [script(n) for n in ("preinst", "postinst")] == [0, 0]
        assert (script("start-stop-status", "prestart"), script("start-stop-status", "status")) == (0, 3)
        assert script("start-stop-status", "start") == 0, (place / "var/desk.log").read_text()
        try:
            assert (script("start-stop-status", "status"), script("start-stop-status", "start"), len(left())) == (0, 0, 1)
            assert script("start-stop-status", "status", SYNOPKG_PKGDEST=str(place / "link")) == 0, "it is the same desk by the link DSM has for it"
            assert (place / "var/data").stat().st_mode & 0o777 == 0o700
            session = ask(port, "api/setup", {"password": "correct horse", "language": "ar"})["session"]
            server, url = standin.start()
            ask(port, "api/settings", {name: {"url": url, "key": standin.KEY} for name in ("radarr", "sonarr")}, session)
            ask(port, "api/run", {"id": "library-check", "action": "check"}, session)
            for _ in range(40):
                time.sleep(0.5)
                card = ask(port, "api/home", session=session)["tools"][0]
                if card["state"] not in ("waiting", "starting", "running"):
                    break
            server.shutdown()
            assert (card["state"], card["open"]) == ("finished", 2), card
            assert script("start-stop-status", "stop", SYNOPKG_PKGDEST=str(place / "link")) == 0 and script("start-stop-status", "status") == 3 and left() == []
            assert script("start-stop-status", "start") == 0
            assert ask(port, "api/home", session=session)["tools"][0]["open"] == 2, "what was found is there after a restart"
            os.kill(int((place / "var/desk.pid").read_text()), 9)
            time.sleep(0.5)
            assert script("start-stop-status", "status") == 3, "a desk that died is not called running"
            with socket.socket() as taken:
                taken.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)   # the last desk left its connections behind
                taken.bind(("0.0.0.0", port))
                taken.listen()
                assert script("start-stop-status", "start") == 1
            assert "cannot be used" in (place / "told").read_text(), "why it did not start is told"
        finally:
            script("start-stop-status", "stop")
        assert left() == []
        assert not list((place / "target").rglob("__pycache__")), "nothing is written beside the program"
        assert script("postuninst", SYNOPKG_PKG_STATUS="UPGRADE") == 0 and (place / "var/data/keys/password.json").is_file(), "an upgrade keeps the password"
        assert script("postuninst", SYNOPKG_PKG_STATUS="UNINSTALL") == 0 and not (place / "var/data/keys").exists(), "no key stays behind"
        assert (place / "var/data/settings.json").is_file()


if __name__ == "__main__":
    known = layout(sys.argv[1])
    print(f"{known['package']} {known['version']}: everything is in its place")
    life(sys.argv[1], known)
    print("it starts, checks, keeps what it found, stops, and leaves nothing running")
