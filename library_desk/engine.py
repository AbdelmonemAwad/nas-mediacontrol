# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Sets up another project inside the desk: its files from GitHub, at one commit, and the Python packages it names, both
in a folder of their own. Started by the desk as a program, so that it can be watched and stopped like any run:

    python -m library_desk.engine FOLDER RECIPE.json

The new version stands beside the old one until it has answered once; only then `installed.json` names it. What the
tool keeps, its settings and its records, lies in FOLDER/data and outlives every version."""
from __future__ import annotations

import collections
import http.client
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import sysconfig
import tarfile
import time
import urllib.error
import urllib.request

from . import store
from .addons import Wrong, github

MOST_BYTES, MOST_FILES, ROOM = 3 * 2**30, 60_000, 3 * 2**30
SAID = re.compile(r"(requirements? error|no module named|traceback \(most recent)", re.I)


# How it ends when nothing was set up. The page has a sentence for each; the last line of the output has the details.
WHY = {1: "setup_other", 10: "setup_room", 11: "setup_python", 12: "setup_silent", 13: "setup_wait", 14: "setup_packages", 15: "setup_start", 16: "setup_broke"}


class Failed(Exception):
    def __init__(self, said, code=1):
        super().__init__(said)
        self.code = code


def say(line):
    print(line, flush=True)


def installed(folder):
    """What stands there: {"version", "commit", "at", "path", "size", "python", "before"}; None when nothing does."""
    try:
        about = store.read_json(os.path.join(folder, "installed.json"))
    except store.Damaged:
        return None
    return about if about and os.path.isdir(os.path.join(folder, about["path"], "code")) else None


def fits(about) -> bool:
    """Whether what was installed is for the Python of now: packages with compiled parts work with one version of it only."""
    return about["python"].split(".")[:2] == sys.version.split()[0].split(".")[:2]


def newest(repository, get=github):
    """The last release: {"version", "commit"}. A project without releases is taken at its newest commit."""
    about = json.loads(get(f"https://api.github.com/repos/{repository}/releases/latest") or "{}")
    name = about.get("tag_name") or "HEAD"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,80}", name):
        raise Failed("the release has a name that cannot be used")
    # Only the number is asked for: the whole answer has every changed line of the commit in it.
    commit = (get(f"https://api.github.com/repos/{repository}/commits/{name}", accept="application/vnd.github.sha") or "").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise Failed("GitHub does not name the commit of the last release")
    return {"version": name if name != "HEAD" else commit[:7], "commit": commit}


# ---- the steps

def download(address, path, tries=4):
    """GitHub makes the archive while it is sent: its size is not known before, and one that broke off starts again."""
    for left in range(tries - 1, -1, -1):
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "library-desk"})
            with urllib.request.urlopen(request, timeout=90) as answer, open(path, "wb") as f:
                size = told = 0
                while data := answer.read(1 << 18):
                    f.write(data)
                    size += len(data)
                    if size > MOST_BYTES:
                        raise Failed("the archive is too large")
                    if size - told > 5_000_000:
                        told = size
                        say(f"received {size / 2**20:.0f} MB")
            with tarfile.open(path, "r:gz") as archive:   # one that was cut off does not reach its end
                for _ in archive:
                    pass
            say(f"received {size / 2**20:.1f} MB, complete")
            return
        except urllib.error.HTTPError as error:
            raise Failed(f"GitHub answered {error.code} for {address}", 13 if error.code in (403, 429) else 1) from None
        except (OSError, EOFError, http.client.HTTPException, tarfile.TarError) as error:
            if not left:
                raise Failed(f"the download broke off: {type(error).__name__}", 16) from None
            say(f"the download broke off, once more ({type(error).__name__})")
            time.sleep(3)


def unpack(path, target):
    """Everything below the one folder the archive has. The filter of Python refuses what would lie outside."""
    os.makedirs(target)
    size = count = 0
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            parts = member.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            size, count = size + member.size, count + 1
            if size > MOST_BYTES or count > MOST_FILES:
                raise Failed("the archive is too large")
            member.name = parts[1]
            if member.islnk():
                member.linkname = member.linkname.split("/", 1)[-1]
            archive.extract(member, target, filter="data")
    say(f"unpacked {count} files, {size / 2**20:.0f} MB")


def requirements(text) -> str:
    """A line that needs git asks for the archive of the same commit instead, since there is no git on a NAS, and what
    would be linked to its source is installed like the rest."""
    text = re.sub(r"(?m)^[ \t]*(?:-e|--editable)[ \t=]+", "", text)
    return re.sub(r"git\+https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?@([\w./-]+)", r"https://github.com/\1/\2/archive/\3.tar.gz", text)


def pip() -> list:
    """pip as it comes with Python, started from its own archive: it is not installed anywhere."""
    try:
        import ensurepip
        folders = [os.path.join(os.path.dirname(ensurepip.__file__), "_bundled"), sysconfig.get_config_var("WHEEL_PKG_DIR") or ""]   # Debian has it in a folder for all of them
        wheel = next(os.path.join(folder, n) for folder in folders if os.path.isdir(folder) for n in sorted(os.listdir(folder)) if n.startswith("pip-") and n.endswith(".whl"))
        return [sys.executable, "-s", os.path.join(wheel, "pip")]
    except (ImportError, OSError, StopIteration):
        if not importlib.util.find_spec("pip"):   # some systems hand it out as a package of its own
            raise Failed("this Python has no pip: install python3-pip or python3-venv", 11) from None
        return [sys.executable, "-m", "pip"]


def surroundings(folder, **more) -> dict:
    """What a program of another project is given to see: nothing of the desk, and a home of its own."""
    kept = {k: v for k, v in os.environ.items() if k.upper() in ("PATH", "SYSTEMROOT", "TZ", "LANG", "LD_LIBRARY_PATH", "PYTHONHOME")}
    temporary = os.path.join(folder, "tmp")
    os.makedirs(temporary, exist_ok=True)
    return {**kept, "HOME": os.path.join(folder, "data"), "TMPDIR": temporary, "TEMP": temporary, "TMP": temporary, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "PYTHONNOUSERSITE": "1", **more}


def beside(file, code, above=()) -> str:
    """The list of packages as it can be used here, in a file beside the original: the project may read that itself. The
    lists it names are treated the same way."""
    with open(file, "rb") as f:
        raw = f.read()
    text = requirements(raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig").replace("\r\n", "\n"))   # as pip reads it: PowerShell writes UTF-16

    def other(found):
        path = os.path.normpath(os.path.join(os.path.dirname(file), found[2]))
        if path in above or not path.startswith(code + os.sep) or not os.path.isfile(path):
            return found[0]
        return found[1] + os.path.relpath(beside(path, code, (*above, file)), os.path.dirname(file)).replace(os.sep, "/")
    store.write(file + ".desk", re.sub(r"(?m)^([ \t]*(?:-r|--requirement|-c|--constraint)[ \t=]*)([^\s#=]+)", other, text))
    return file + ".desk"


def packages(file, code, target, folder):
    wanted = beside(os.path.normpath(file), os.path.normpath(code))   # -r is looked for beside the list, and . is the project
    command = [*pip(), "install", "--disable-pip-version-check", "--no-input", "--prefer-binary", "--progress-bar", "off", "--no-warn-conflicts", "--root-user-action", "ignore",
               "--timeout", "60", "--retries", "8", "--target", target, "-r", wanted]
    env = surroundings(folder, PIP_CACHE_DIR=os.path.join(folder, "cache"), PIP_CONFIG_FILE=os.devnull)
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=code, text=True, encoding="utf-8", errors="replace") as process:
        rest = collections.deque(maxlen=12)
        for line in process.stdout:
            rest.append(line.rstrip()[:300])
            if re.match(r"\s*(Collecting|Downloading|Building|Installing|Successfully|ERROR|error)", line) and ".metadata" not in line:
                say(re.sub(r" \(from .*", "", line.strip())[:200])
    if process.returncode:
        say("\n".join(rest))
        raise Failed(f"pip ended with {process.returncode}", 14)


def answers(recipe, place, folder):
    """The tool is started once in the way that only makes it speak."""
    command = [sys.executable if part == "{python}" else part for part in recipe["try"]]
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=os.path.join(place, "code"), timeout=300,
                              env=surroundings(folder, PYTHONPATH=os.path.join(place, "libs")))
    except subprocess.TimeoutExpired:
        raise Failed("it did not answer within five minutes", 15) from None
    text = done.stdout.decode("utf-8", "replace")
    if done.returncode or SAID.search(text):
        say(text[-2000:])
        raise Failed(f"it does not start here, exit code {done.returncode}", 15)
    say(f"it answers: {(text.strip().splitlines() or [''])[0][:120]}")


def link(target, path):
    """Windows lets everybody make a junction, but a symbolic link only an administrator."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(target, path)
    else:
        os.symlink(target, path, target_is_directory=True)


def weigh(folder) -> int:
    return sum(os.lstat(os.path.join(where, name)).st_size for where, _, names in os.walk(folder) for name in names)


def install(folder, recipe):
    old = installed(folder)
    if not hasattr(tarfile, "data_filter"):
        raise Failed("this needs Python 3.10.12, 3.11.4 or a newer one", 11)
    if recipe.get("requirements"):
        pip()   # said before the download, and not after it
    free = shutil.disk_usage(folder).free
    if free < ROOM:
        raise Failed(f"{ROOM / 2**30:.0f} GB have to be free where the desk keeps its data, and there are {free / 2**30:.1f}", 10)
    path = os.path.join("versions", time.strftime("%Y%m%d-%H%M%S"))
    place, archive = os.path.join(folder, path), os.path.join(folder, "archive.tar.gz")
    os.makedirs(place)
    os.makedirs(os.path.join(folder, "data"), exist_ok=True)
    try:
        say(f"step 1 of 4: {recipe['repository']} {recipe['version']}, commit {recipe['commit'][:7]}")
        download(f"https://codeload.github.com/{recipe['repository']}/tar.gz/{recipe['commit']}", archive)
        say("step 2 of 4: unpack")
        unpack(archive, os.path.join(place, "code"))
        for name in recipe.get("keep", ()):   # a folder the tool writes into lies with what outlives its versions
            inside, outside = os.path.join(place, "code", name), os.path.join(folder, "data", name)
            if os.path.isdir(inside) and not os.path.exists(outside):
                shutil.copytree(inside, outside)
            os.makedirs(outside, exist_ok=True)
            shutil.rmtree(inside, ignore_errors=True)
            link(outside, inside)
        say("step 3 of 4: the packages it needs")
        os.makedirs(os.path.join(place, "libs"))
        if recipe.get("requirements"):
            packages(os.path.join(place, "code", recipe["requirements"]), os.path.join(place, "code"), os.path.join(place, "libs"), folder)
        say("step 4 of 4: start it once")
        if recipe.get("try"):
            answers(recipe, place, folder)
        about = {"version": recipe["version"], "commit": recipe["commit"], "repository": recipe["repository"], "at": time.time(), "path": path.replace("\\", "/"), "size": weigh(place), "python": sys.version.split()[0],
                 "before": {k: v for k, v in old.items() if k != "before"} if old and fits(old) else None}
        store.write_json(os.path.join(folder, "installed.json"), about)
    finally:
        tidy(folder)
    say(f"installed: {recipe['version']}, {about['size'] / 2**20:.0f} MB")


def rests(folder) -> list:
    """What no installation speaks of: an older version, or what is left of one that was cut off."""
    about, versions = installed(folder) or {}, os.path.join(folder, "versions")
    stay = {about.get("path"), (about.get("before") or {}).get("path")}
    old = [os.path.join(versions, n) for n in os.listdir(versions) if f"versions/{n}" not in stay] if os.path.isdir(versions) else []
    return old + [path for name in ("archive.tar.gz", "tmp", "cache") if os.path.exists(path := os.path.join(folder, name))]


def tidy(folder):
    for path in rests(folder):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            os.remove(path)


def back(folder):
    """The version before takes its place again, when it is there and runs with the Python of now."""
    about = installed(folder)
    before = (about or {}).get("before")
    if not before or not fits(before) or not os.path.isdir(os.path.join(folder, before["path"], "code")):
        return False
    store.write_json(os.path.join(folder, "installed.json"), {**before, "before": None})
    shutil.rmtree(os.path.join(folder, about["path"]), ignore_errors=True)
    return True


def remove(folder, everything=False):
    """What was installed goes; what the tool kept stays unless that is to go as well."""
    if everything:
        shutil.rmtree(folder, ignore_errors=True)
        return
    if os.path.exists(os.path.join(folder, "installed.json")):
        os.remove(os.path.join(folder, "installed.json"))
    tidy(folder)
    shutil.rmtree(os.path.join(folder, "versions"), ignore_errors=True)


def main(argv) -> int:
    folder, recipe = argv
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))   # a stop cleans up like any other end
    os.makedirs(folder, exist_ok=True)
    with open(recipe, encoding="utf-8") as f:
        recipe = json.load(f)
    try:
        if recipe["commit"] == "newest":
            recipe.update(newest(recipe["repository"]))
            old = installed(os.path.abspath(folder))
            if old and old["commit"] == recipe["commit"] and fits(old):
                say(f"the newest version is there already: {old['version']}")
                return 0
        install(os.path.abspath(folder), recipe)
        return 0
    except Wrong as error:
        say(f"not installed: {'GitHub asks to wait a while before it is read again' if error.code == 'github_wait' else 'GitHub does not answer'}")
        return 13 if error.code == "github_wait" else 12
    except (Failed, OSError, tarfile.TarError, ValueError) as error:
        say(f"not installed: {error}")
        return error.code if isinstance(error, Failed) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
