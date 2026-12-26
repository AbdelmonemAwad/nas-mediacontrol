# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Setting up a project of somebody else inside the desk, running it with nothing but what it is given, and the settings
that are written for Kometa. The project is made here, so nothing is downloaded."""
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
import zipfile
from unittest import mock

from library_desk import addons, engine, judge, kometa, store, views
from library_desk.desk import Desk, Refused
from tests.test_web import Site

MAIN = '''import json, os, sys
if "--help" in sys.argv:
    print("usage: main.py [--help]"); sys.exit(0)
import helper
print(json.dumps({"env": dict(os.environ), "args": sys.argv[1:], "helper": helper.NAME, "cwd": os.getcwd()}))
print("all done")
'''
TOOL = {"name": "Tidy", "about": "Tidies.", "changes": "Nothing.", "run": {"in": "desk"}, "result": {"finished": "all done"},
        "install": {"repository": "someone/tidy", "requirements": "requirements.txt", "env": {"PLEX_TOKEN": "{plex_key}", "PLACE": "{data}"}},
        "actions": [{"id": "run", "command": "python main.py --say {radarr_key}", "effect": "none"}], "settings": [{"key": "WORD", "label": "Word", "type": "secret"}, {"key": "ROOM", "label": "Room", "type": "text"}]}
A, B, PIP_OF = "a" * 40, "b" * 40, engine.pip
try:
    PIP = bool(engine.pip())
except engine.Failed:
    PIP = False


def wheel(folder) -> str:
    """The smallest package pip can install."""
    path = os.path.join(folder, "helper-1.0-py3-none-any.whl")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("helper.py", "NAME = 'a package'\n")
        z.writestr("helper-1.0.dist-info/METADATA", "Metadata-Version: 2.1\nName: helper\nVersion: 1.0\n")
        z.writestr("helper-1.0.dist-info/WHEEL", "Wheel-Version: 1.0\nGenerator: tests\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr("helper-1.0.dist-info/RECORD", "")
    return path


def archive(path, files, more=()):
    """An archive as GitHub makes it: everything in one folder with the name of the project."""
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            member = tarfile.TarInfo(f"tidy-1/{name}")
            member.size = len(data := text.encode())
            tar.addfile(member, io.BytesIO(data))
        for member in more:
            tar.addfile(member)


class Place(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.place, self.folder, self.said = place.name, os.path.join(place.name, "inside"), []
        self.files, self.more = {"main.py": MAIN, "requirements.txt": "helper @ file:///" + wheel(place.name).replace("\\", "/").lstrip("/") + "\n", "config/first.txt": "as it came"}, ()
        self.fetched = []

        def download(address, path, tries=4):
            self.fetched.append(address)
            archive(path, self.files, self.more)

        def packages(file, code, target, folder):   # what pip does with it, without its time; two tests take pip itself
            store.write(os.path.join(target, "helper.py"), "NAME = 'a package'\n")
        self.pip = engine.packages
        for name, other in (("download", download), ("say", self.said.append), ("packages", packages), ("pip", engine.pip if PIP else list)):
            patch = mock.patch.object(engine, name, other)
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(self.folder)

    def install(self, commit=A, version="v1", **more):
        path = os.path.join(self.place, "recipe.json")
        store.write_json(path, {"repository": "someone/tidy", "version": version, "commit": commit, "requirements": "requirements.txt", "keep": [], "try": ["{python}", "main.py", "--help"], **more})
        return engine.main([self.folder, path])


class Setting(Place):
    @unittest.skipUnless(PIP, "this Python has no pip")
    def test_a_project_with_its_packages(self):
        engine.packages = self.pip
        self.assertEqual(self.install(), 0, self.said)
        about = engine.installed(self.folder)
        self.assertEqual((about["version"], about["commit"], about["before"]), ("v1", A, None))
        self.assertEqual(self.fetched, [f"https://codeload.github.com/someone/tidy/tar.gz/{A}"])
        place = os.path.join(self.folder, about["path"])
        self.assertEqual(sorted(os.listdir(place)), ["code", "libs"])
        self.assertTrue(os.path.exists(os.path.join(place, "libs", "helper.py")))
        self.assertEqual(sorted(os.listdir(self.folder)), ["data", "installed.json", "versions"])
        self.assertEqual([line[:11] for line in self.said if line.startswith("step")], [f"step {n} of 4" for n in range(1, 5)])

    def test_the_new_version_beside_the_old_and_the_way_back(self):
        self.install()
        first = engine.installed(self.folder)["path"]
        self.assertFalse(engine.back(self.folder))
        time.sleep(1.1)   # the folders have the second in their names
        self.assertEqual(self.install(B, "v2"), 0, self.said)
        now = engine.installed(self.folder)
        self.assertEqual((now["version"], now["before"]["path"]), ("v2", first))
        self.assertTrue(engine.back(self.folder))
        self.assertEqual((engine.installed(self.folder)["version"], os.listdir(os.path.join(self.folder, "versions"))), ("v1", [os.path.basename(first)]))

    def test_one_that_does_not_start_leaves_the_old_one_in_its_place(self):
        self.install()
        before = engine.installed(self.folder)
        time.sleep(1.1)
        for text in ("raise SystemExit(3)", "print('Requirements Error: Requirements are not installed')"):
            self.files["main.py"] = text
            self.assertEqual(engine.WHY[self.install(B, "v2")], "setup_start")
            self.assertEqual((engine.installed(self.folder), len(os.listdir(os.path.join(self.folder, "versions")))), (before, 1))

    @unittest.skipUnless(PIP, "this Python has no pip")
    def test_a_package_that_cannot_be_had(self):
        engine.packages = self.pip
        self.files["requirements.txt"] = "helper @ file:///nowhere/helper-1.0-py3-none-any.whl\n"
        self.assertEqual(engine.WHY[self.install()], "setup_packages")
        self.assertIn("not installed: pip ended with 1", self.said)
        self.assertEqual((engine.installed(self.folder), os.listdir(os.path.join(self.folder, "versions"))), (None, []))

    def test_nothing_is_done_when_the_newest_is_there(self):
        answers = {"releases/latest": '{"tag_name": "v1"}', "commits/v1": A}
        with mock.patch.object(engine, "newest", lambda repository: newest(repository, lambda url, **_: answers[url.split("/repos/someone/tidy/")[1]])):
            self.assertEqual((self.install("newest"), self.install("newest"), len(self.fetched)), (0, 0, 1))
            self.assertIn("the newest version is there already: v1", self.said)
            about = engine.installed(self.folder)
            store.write_json(os.path.join(self.folder, "installed.json"), {**about, "python": "3.1.0"})   # and again for another Python
            self.assertFalse(engine.fits(engine.installed(self.folder)))
            time.sleep(1.1)
            self.assertEqual((self.install("newest"), len(self.fetched)), (0, 2))
        self.assertTrue(engine.fits(engine.installed(self.folder)))

    def test_what_the_name_of_a_release_may_be(self):
        for name in ("v1/../../x?y", "a b", "-x"):
            with self.assertRaises(engine.Failed):
                newest("someone/tidy", lambda url, **_: json.dumps({"tag_name": name}))
        asked = []

        def answer(url, accept=""):   # a commit of a thousand files is only asked for its number
            asked.append(accept)
            return B + "\n" if url.endswith("/commits/HEAD") else None
        self.assertEqual(newest("someone/tidy", answer), {"version": "bbbbbbb", "commit": B})
        self.assertEqual(asked[-1], "application/vnd.github.sha")

    def test_an_archive_cannot_reach_outside(self):
        out, link = tarfile.TarInfo("tidy-1/../../outside.txt"), tarfile.TarInfo("tidy-1/link")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        for member in (out, link):
            self.more = (member,)
            self.assertEqual(self.install(), 1, member.name)
            self.assertEqual((engine.installed(self.folder), os.listdir(os.path.join(self.folder, "versions"))), (None, []))
        self.assertFalse(os.path.exists(os.path.join(self.place, "outside.txt")))

    def test_a_line_that_needs_git(self):
        self.assertEqual(engine.requirements("a==1\nb @ git+https://github.com/O/r.git@1b34\n"), "a==1\nb @ https://github.com/O/r/archive/1b34.tar.gz\n")
        self.assertEqual(engine.requirements("-e .\n--editable ./x\na-e==1\n"), ".\n./x\na-e==1\n")

    def test_lists_that_name_other_lists(self):
        code = os.path.join(self.place, "code")
        for name, text in (("requirements.txt", "-r requirements/base.txt\n-c limits.txt\n-r ../outside.txt\na==1\n"), ("requirements/base.txt", "-r ../requirements.txt\nb @ git+https://github.com/O/r.git@1b34\n"), ("limits.txt", "c<2\n")):
            store.write(os.path.join(code, name), text)
        store.write(os.path.join(self.place, "outside.txt"), "x")
        made = engine.beside(os.path.join(code, "requirements.txt"), code)
        with open(made) as f:
            self.assertEqual(f.read(), "-r requirements/base.txt.desk\n-c limits.txt.desk\n-r ../outside.txt\na==1\n")
        with open(os.path.join(code, "requirements", "base.txt.desk")) as f:
            self.assertIn("https://github.com/O/r/archive/1b34.tar.gz", f.read())
        with open(os.path.join(code, "requirements.txt")) as f:   # the project may read its own list
            self.assertTrue(f.read().startswith("-r requirements/base.txt\n"))

    def test_what_stands_in_the_way_is_said_before_anything_is_fetched(self):
        with mock.patch.object(engine.shutil, "disk_usage", return_value=mock.Mock(free=2 * 2**30)):
            self.assertEqual(engine.WHY[self.install()], "setup_room")
        self.assertIn("3 GB have to be free where the desk keeps its data, and there are 2.0", self.said[-1])
        with mock.patch.object(engine, "tarfile", mock.Mock(spec=["TarError"], TarError=tarfile.TarError)):
            self.assertEqual(engine.WHY[self.install()], "setup_python")
        self.assertIn("3.11.4", self.said[-1])
        with mock.patch.object(engine, "pip", side_effect=engine.Failed("this Python has no pip", 11)):
            self.assertEqual(engine.WHY[self.install()], "setup_python")
        for code, why in (("github_wait", "setup_wait"), ("github_silent", "setup_silent")):
            with mock.patch.object(engine, "newest", side_effect=addons.Wrong("", code)):
                self.assertEqual(engine.WHY[self.install("newest")], why)
            self.assertRegex(self.said[-1], "^not installed: GitHub [a-z ]+$")
        self.assertEqual(self.fetched, [])

    def test_where_a_system_keeps_its_pip(self):
        folder = os.path.join(self.place, "wheels")
        store.write(os.path.join(folder, "pip-30.0-py3-none-any.whl"), "")
        bare = mock.Mock(__file__=os.path.join(self.place, "ensurepip", "__init__.py"))
        with mock.patch.dict(sys.modules, ensurepip=bare), mock.patch.object(engine.sysconfig, "get_config_var", return_value=folder):
            self.assertEqual(PIP_OF()[-1], os.path.join(folder, "pip-30.0-py3-none-any.whl", "pip"))

    def test_a_list_as_powershell_writes_it(self):
        path = os.path.join(self.place, "list.txt")
        for raw in ("one==1\r\ntwo==2\r\n".encode("utf-16"), "one==1\ntwo==2\n".encode("utf-8-sig")):
            with open(path, "wb") as f:
                f.write(raw)
            with open(engine.beside(path, self.place), encoding="utf-8") as f:
                self.assertEqual(f.read(), "one==1\ntwo==2\n")

    def test_no_way_back_to_one_for_another_python(self):
        self.install()
        about = engine.installed(self.folder)
        store.write_json(os.path.join(self.folder, "installed.json"), {**about, "python": "3.1.0"})
        time.sleep(1.1)
        self.install(B, "v2")
        now = engine.installed(self.folder)
        self.assertEqual((now["before"], len(os.listdir(os.path.join(self.folder, "versions")))), (None, 1))
        store.write_json(os.path.join(self.folder, "installed.json"), {**now, "before": {**now, "python": "3.1.0"}})
        self.assertFalse(engine.back(self.folder))

    def test_a_folder_that_outlives_its_versions(self):
        self.install(keep=["config"])
        kept = os.path.join(self.folder, "data", "config", "first.txt")
        with open(kept, "w") as f:
            f.write("mine")
        time.sleep(1.1)
        self.assertEqual(self.install(B, "v2", keep=["config"]), 0, self.said)
        with open(os.path.join(self.folder, engine.installed(self.folder)["path"], "code", "config", "first.txt")) as f:
            self.assertEqual(f.read(), "mine")
        engine.remove(self.folder)
        self.assertTrue(os.path.exists(kept))


newest = engine.newest


class Inside(Place):
    """The same in the desk: from the description to a run and back."""

    def setUp(self):
        super().setUp()
        self.desk = Desk(os.path.join(self.place, "data"), shipped={})
        self.desk.add("tidy", TOOL)
        self.folder = self.desk.folder("tidy", "inside")
        self.desk.set_server("plex", "http://192.0.2.1:32400", "plex-key-1234")
        self.desk.set_server("radarr", "http://192.0.2.1:7878", "radarr-key-1234")

    def through(self):
        for _ in range(400):
            self.desk.tick(time.time())
            if "tidy" not in self.desk.state["running"] and not self.desk.state["queue"]:
                return self.desk.state["runs"]["tidy"][0]
            time.sleep(.05)
        self.fail("the run never ended")

    def ready(self):
        os.makedirs(self.folder, exist_ok=True)
        self.assertEqual(self.install(), 0, self.said)
        self.desk._again("tidy")

    def test_before_it_is_set_up(self):
        self.assertEqual(views.card(self.desk, "tidy", "en", time.time())["state"], "not_installed")
        with self.assertRaises(Refused):
            self.desk.ask("tidy", "run", "you", time.time())

    def test_it_is_given_what_was_said_and_nothing_else(self):
        self.ready()
        self.desk.configure("tidy", time.time(), values={"WORD": "a word nobody sees"})
        self.desk.ask("tidy", "run", "you", time.time())
        self.assertEqual(self.through()["state"], "finished")
        with open(self.desk.folder("tidy", "output.log"), encoding="utf-8") as f:
            told = json.loads(f.readline())
        self.assertEqual((told["helper"], told["args"]), ("a package", ["--say", "{radarr_key}"]))
        self.assertEqual((told["env"]["PLEX_TOKEN"], told["env"]["WORD"]), ("plex-key-1234", "a word nobody sees"))
        self.assertTrue(os.path.samefile(told["env"]["PLACE"], os.path.join(self.folder, "data")))
        self.assertNotIn("radarr-key-1234", json.dumps(told))
        self.assertEqual([k for k in told["env"] if re.match("DESK|RADARR|SONARR", k)], [])
        self.assertTrue(told["env"]["RESULT_FILE"].endswith("result.json"))
        shown = json.dumps(views.tool(self.desk, "tidy", "en", time.time(), "http://desk"))
        self.assertNotIn("a word nobody sees", shown)
        self.assertEqual(addons.check(json.loads(json.loads(shown)["published"]))["install"]["repository"], "someone/tidy")   # what can be put into the project

    def test_it_goes_on_past_its_time_but_not_for_ever(self):
        self.files["main.py"] = MAIN.replace("import helper\n", "import time\ntime.sleep(30)\n")
        self.ready()
        self.desk.ask("tidy", "run", "you", time.time())
        self.desk.tick(time.time())
        limit = self.desk.tools["tidy"]["limit_minutes"] * 60
        self.desk.tick(time.time() + limit + 60)
        self.assertFalse(self.desk.state["running"]["tidy"]["stop"])
        self.desk.tick(time.time() + max(3 * limit, 86400) + 60)
        self.assertEqual((self.through()["state"], self.desk.state["runs"]["tidy"][0]["why"]), ("failed", "too_long"))

    def test_a_stop_reaches_what_a_program_started(self):
        beat = os.path.join(self.place, "beat.txt")
        child = f"import time\\nwhile True:\\n    open({beat.replace(os.sep, '/')!r}, 'a').write('x')\\n    time.sleep(.05)"
        self.files["main.py"] = MAIN.replace("import helper\n", f'import subprocess, time\nsubprocess.Popen([sys.executable, "-c", "{child}"])\ntime.sleep(60)\n')
        self.ready()
        self.desk.ask("tidy", "run", "you", time.time())
        for _ in range(200):
            self.desk.tick(time.time())
            if os.path.exists(beat) and os.path.getsize(beat):
                break
            time.sleep(.05)
        self.assertTrue(os.path.getsize(beat))
        self.stopped(beat)

    def stopped(self, beat):
        self.desk.stop("tidy", time.time())
        self.assertEqual(self.through()["state"], "stopped")
        for _ in range(20):
            size = os.path.getsize(beat)
            time.sleep(.3)
            if os.path.getsize(beat) == size:
                return
        self.fail("it goes on")

    @unittest.skipUnless(PIP, "this Python has no pip")
    def test_a_stop_reaches_what_pip_is_building(self):
        beat, slow = os.path.join(self.place, "beat.txt"), os.path.join(self.place, "slow")
        store.write(os.path.join(slow, "pyproject.toml"), '[build-system]\nrequires = []\nbuild-backend = "maker"\nbackend-path = ["."]\n[project]\nname = "slow"\nversion = "1.0"\n')
        store.write(os.path.join(slow, "maker.py"), f"import time\ndef build_wheel(folder, *more):\n    while True:\n        open({beat!r}, 'a').write('x')\n        time.sleep(.05)\n")
        store.write(os.path.join(self.place, "list.txt"), slow + "\n")
        words = [self.place, os.path.join(self.place, "list.txt"), os.path.join(self.place, "libs")]
        start, text = subprocess.Popen, "import sys; from library_desk import engine; engine.packages(sys.argv[2], sys.argv[1], sys.argv[3], sys.argv[1])"
        with mock.patch("library_desk.desk.subprocess.Popen", side_effect=lambda command, **more: start([sys.executable, "-c", text, *words], **more)):
            self.desk.install("tidy", False, time.time())
            self.desk.tick(time.time())
        for _ in range(600):
            if os.path.exists(beat) and os.path.getsize(beat):
                break
            self.assertIsNone(self.desk.children["tidy"]["process"].poll())
            time.sleep(.05)
        self.assertTrue(os.path.exists(beat))
        self.stopped(beat)

    def test_one_that_could_not_be_set_up_says_why(self):
        desk = Desk(os.path.join(self.place, "other"))
        self.assertEqual(views.card(desk, "kometa", "en", time.time())["state"], "off")
        start = subprocess.Popen
        with mock.patch("library_desk.desk.subprocess.Popen", side_effect=lambda command, **more: start([sys.executable, "-c", "print('not installed: 3 GB have to be free'); raise SystemExit(10)"], **more)):
            desk.install("kometa", False, time.time())
            for _ in range(200):
                desk.tick(time.time())
                if desk.state["runs"].get("kometa"):
                    break
                time.sleep(.05)
        shown = views.card(desk, "kometa", "en", time.time())
        self.assertEqual((shown["on"], shown["state"], shown["last"]["why"], desk.troubles()), (False, "failed", "setup_room", ["kometa"]))
        self.assertEqual([t["id"] for t in views.home(desk, "en", time.time())["troubles"]], ["kometa"])
        desk.state["runs"]["kometa"][0]["ended"] -= 90_000
        self.assertEqual(desk.troubles(), [])   # the first page has said it for a day; that of the tool goes on

    def test_what_a_description_suggests_is_there_after_setting_it_up(self):
        self.desk.add("weekly", {**TOOL, "schedule": {"action": "run", "time": "05:00", "days": [6]}})
        folder = self.folder = self.desk.folder("weekly", "inside")
        os.makedirs(folder, exist_ok=True)
        self.assertEqual(self.install(), 0, self.said)
        self.desk._again("weekly")
        self.assertEqual({k: self.desk.own("weekly")["schedule"][k] for k in ("action", "time", "days")}, {"action": "run", "time": "05:00", "days": [6]})

    def test_a_container_keeps_its_choices_while_it_is_set_up_here(self):
        table = {**TOOL, "run": {"in": "container", "image": "someone/tidy"}, "install": {**TOOL["install"], "actions": [{"id": "all", "label": "All", "command": "python main.py", "effect": "none"}]},
                 "actions": [{"id": "deep", "label": "Deep", "command": "tidy --deep", "effect": "none"}], "settings": [{"key": "DEPTH", "label": "Depth", "type": "number", "min": 1, "max": 9}]}
        self.desk.add("both", table)
        self.desk.configure("both", time.time(), values={"DEPTH": 7}, schedule={"on": True, "action": "deep", "time": "04:00", "days": [1]})
        self.folder = self.desk.folder("both", "inside")
        os.makedirs(self.folder, exist_ok=True)
        self.assertEqual(self.install(), 0, self.said)
        self.desk._again("both")
        self.assertEqual((self.desk.tools["both"]["kind"], self.desk.own("both")["schedule"]["on"], self.desk.own("both")["settings"]), ("program", False, {}))
        self.desk.uninstall("both", False)
        own = self.desk.own("both")
        self.assertEqual((str(own["settings"]["DEPTH"]), own["schedule"]["on"], own["schedule"]["action"]), ("7", True, "deep"))

    def test_what_a_cut_off_installation_left_is_taken_away(self):
        self.ready()
        good = os.path.basename(engine.installed(self.folder)["path"])
        for name in ("versions/20200101-000000/code", "tmp", "cache"):
            os.makedirs(os.path.join(self.folder, name))
        store.write(os.path.join(self.folder, "archive.tar.gz"), "half")
        self.desk.ask("tidy", "run", "you", time.time())
        self.desk.tick(time.time())
        self.desk.close(time.time())
        Desk(self.desk.data, shipped={}).cleaning.join(20)   # whether or not anybody knows of an installation
        self.assertEqual((os.listdir(os.path.join(self.folder, "versions")), sorted(os.listdir(self.folder))), ([good], ["data", "installed.json", "versions"]))

    def test_what_was_kept_goes_only_when_that_is_said(self):
        self.ready()
        when = {"on": True, "action": "run", "time": "05:15"}
        self.desk.configure("tidy", time.time(), values={"WORD": "a word", "ROOM": "Attic"}, schedule=when)
        store.write(os.path.join(self.folder, "data", "mine.txt"), "x")
        self.desk.uninstall("tidy", False)
        self.assertEqual((self.desk.tools["tidy"]["kind"], os.listdir(self.folder), self.desk.secrets_of("tidy")), ("desk", ["data"], {"WORD": "a word"}))
        self.ready()
        own = self.desk.own("tidy")
        self.assertEqual((own["settings"], own["schedule"]["on"], own["schedule"]["time"], own["schedule"]["since"] > time.time() - 60), ({"ROOM": "Attic"}, True, "05:15", True))
        self.assertEqual(Desk(self.desk.data, shipped={}).own("tidy")["settings"], {"ROOM": "Attic"})   # and once more after a start
        self.desk.uninstall("tidy", True)
        self.assertEqual((os.path.exists(self.folder), self.desk.secrets_of("tidy")), (False, {}))
        self.ready()
        self.assertEqual((self.desk.own("tidy")["settings"], self.desk.own("tidy")["schedule"]["on"]), ({}, False))

    def test_one_for_another_python_does_not_run(self):
        self.ready()
        about = engine.installed(self.folder)
        store.write_json(os.path.join(self.folder, "installed.json"), {**about, "python": "3.1.0"})
        self.desk._again("tidy")
        self.assertFalse(self.desk.ready("tidy"))
        self.assertFalse(views.card(self.desk, "tidy", "en", time.time())["inside"]["fits"])
        with self.assertRaises(Refused):
            self.desk.ask("tidy", "run", "you", time.time())


class Doors(Site):
    def test_a_strangers_project_needs_the_password_again(self):
        self.sign_in()
        self.desk.add("tidy", TOOL)
        with mock.patch.object(self.desk, "install", return_value={"id": "run"}) as install:
            self.assertEqual(self.ask("POST", "/api/install", {"id": "tidy"})[0], 403)
            self.assertEqual(self.ask("POST", "/api/install", {"id": "tidy", "password": "wrong horse"})[0], 403)
            install.assert_not_called()
            self.assertEqual(self.ask("POST", "/api/install", {"id": "tidy", "password": "correct horse"})[0], 200, self.said)
            self.assertEqual(self.ask("POST", "/api/install", {"id": "kometa"})[0], 200)   # this one ships with the desk
        self.assertEqual(self.ask("POST", "/api/give-back", {"id": "tidy"})[1]["error"], "no_before")
        self.assertEqual(self.ask("POST", "/api/uninstall", {"id": "tidy"})[0], 200)


class ForKometa(unittest.TestCase):
    ENV = {"FILMS_LIBRARY": "Films: all", "SERIES_LIBRARY": "", "RATING": "true", "GENRES": "true", "RESOLUTION": "false", "REVIEW": "false"}

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = place.name

    def test_its_settings_hold_no_key(self):
        text = json.dumps(kometa.config({**self.ENV, "KOMETA_PLEXKEY": "secret-1", "KOMETA_TMDBKEY": "secret-2"}, self.folder))
        self.assertNotIn("secret", text)
        self.assertIn("<<plexkey>>", text)
        self.assertEqual(list(json.loads(text)["libraries"]), ["Films: all"])
        self.assertFalse(any(word in text for word in ("reset_overlays", "reapply_overlays", "remove_overlays")))

    def test_nothing_switched_on(self):
        with self.assertRaises(kometa.Unusable):
            kometa.config({**self.ENV, "RATING": "false"}, self.folder)

    def test_the_findings_as_a_collection(self):
        path = os.path.join(self.folder, "films.yml")
        env = {**self.ENV, "REVIEW": "true", "DESK_FILMS": path, "SERIES_LIBRARY": "Shows", "DESK_SHOWS": path}
        self.assertNotIn("collection_files", json.dumps(kometa.config(env, self.folder)))   # there is none yet
        store.write(path, "x")
        self.assertEqual(kometa.config(env, self.folder)["libraries"]["Shows"], {"collection_files": [{"file": path}]})

    def test_two_genres_on_each_film(self):
        rows = [(f"plex://movie/{i}", ["Drama", "Science Fiction"]) for i in range(30)] + [("tmdb:5", ["Drama"]), ("tmdb:6", [])]
        self.assertEqual(kometa.genres(rows, self.folder), 31)
        made = store.read_json(os.path.join(self.folder, "genre.yml"))
        self.assertEqual(sorted(made["overlays"]), ["Genre bottom Drama", "Genre bottom Science Fiction", "Genre top Drama"])
        with open(os.path.join(self.folder, "genre_lists", "bottom_Drama.txt")) as f:
            self.assertEqual(f.read(), "tmdb:5\n")
        self.assertIn("overlay_files", kometa.config(self.ENV, self.folder)["libraries"]["Films: all"])
        with self.assertRaises(kometa.Unusable):   # a list with holes would take badges away
            kometa.genres(rows[:5] + [("tmdb:6", [])] * 5, self.folder)
        kometa.genres([("tmdb:5", ["Crime"])], self.folder)
        self.assertEqual(os.listdir(os.path.join(self.folder, "genre_lists")), ["bottom_Crime.txt"])

    def test_films_the_long_list_tells_without_a_genre(self):
        pages = {"/library/sections": '<M><Directory key="1" type="movie" title="Films: all"/></M>', "/library/sections/1/all?type=1&includeGuids=1": '<M><Video ratingKey="7" guid="plex://movie/a"/><Video ratingKey="8" guid="x"><Genre tag="War"/><Guid id="tmdb://9"/></Video></M>',
                 "/library/metadata/7": '<M><Video ratingKey="7" guid="plex://movie/a"><Genre tag="Drama"/></Video></M>'}
        self.assertEqual(kometa.films_of(self.ENV, lambda path: ET.fromstring(pages[path])), [("plex://movie/a", ["Drama"]), ("tmdb:9", ["War"])])
        with self.assertRaises(kometa.Unusable):
            kometa.films_of({"FILMS_LIBRARY": "Other"}, lambda path: ET.fromstring(pages[path]))


class Beside(Place):
    """A tool whose container is connected, and that is set up in the desk as well."""

    def test_the_container_goes_on_asking_while_it_is_set_up(self):
        desk = Desk(os.path.join(self.place, "data"))
        desk.configure("kometa", time.time(), on=True)
        now = time.time()
        desk.hello("kometa", ["run"], True, now)
        desk.state["running"]["kometa"] = {"id": "x", "addon": "kometa", "action": "install", "state": "running", "started": now, "stop": False}
        self.assertEqual(desk.hello("kometa", ["run"], False, now + 5), "")
        self.assertEqual(desk.state["running"]["kometa"]["state"], "running")

    def test_choices_of_the_container_are_there_again(self):
        desk = Desk(os.path.join(self.place, "data"))
        kind = desk.tools["kometa"]["kind"]
        desk.configure("kometa", time.time(), on=True)
        desk.settings["addons"]["kometa"]["settings"] = {"KOMETA_RUN_LIBRARIES": "Films"}
        with mock.patch.object(desk, "_here", side_effect=lambda name, table: addons.inside(table, {"version": "v1", "path": "versions/x"})):
            desk._again("kometa")
        self.assertEqual((desk.settings["addons"]["kometa"].get("settings"), desk._values("kometa")["RATING"]), (None, "true"))
        desk._again("kometa")
        self.assertEqual((desk.tools["kometa"]["kind"], desk.own("kometa")["settings"]), (kind, {"KOMETA_RUN_LIBRARIES": "Films"}))


class Recipes(unittest.TestCase):
    def test_what_a_recipe_may_not_say(self):
        good = addons.check(TOOL)
        self.assertEqual((good["kind"], good["install"]["uses"]), ("desk", ["plex"]))
        for more in ({"env": {"PATH": "x"}}, {"env": {"LD_PRELOAD": "x"}}, {"env": {"PYTHONPATH": "x"}}, {"commit": "main"}, {"repository": "https://example.com/x"}, {"requirements": "../../x"}, {"keep": ["../x"]}, {"prepared": "x"}):
            with self.assertRaises(addons.Wrong, msg=more):
                addons.check({**TOOL, "install": {**TOOL["install"], **more}})
        kept = addons.check({**TOOL, "install": {**TOOL["install"], "try": ["rm"], "prepare": "library_desk.kometa"}})["install"]
        self.assertEqual((kept["try"], kept["prepare"]), ([], ""))   # those are for what ships with the desk

    def test_why_kometa_ended_early(self):
        result = addons.shipped()["kometa"]["install"]["result"]
        for words, reason in (("TMDb Error: Invalid API key: You must be granted a valid key.", True), ("Plex Error: Plex token is invalid", True), ("Plex Error: No Items found in Plex", False)):
            reader = judge.Reader(judge.Rules(result, True))
            reader.feed(f"| {'Critical Summary' if reason else 'Error Summary':=^60} |\n|     1 | {words}      |\n|{'Finished Run':^60}|\n| Finished: 00:13:08 2026-12-27     Run Time: 0:00:03   |\n".encode())
            self.assertEqual((judge.outcome(reader.rules, reader.marks, 0), reader.marks["facts"].get("Reason")), ("failed", words) if reason else ("warnings", None))

    def test_what_ships_is_pinned(self):
        for name in ("kometa", "imagemaid"):
            recipe = addons.shipped()[name]["install"]
            self.assertRegex(recipe["commit"], "^[0-9a-f]{40}$")
            self.assertTrue(recipe["try"])


if __name__ == "__main__":
    sys.exit(unittest.main())
