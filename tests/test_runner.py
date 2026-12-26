# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""runner.sh against a running desk, as it is in the container of a tool: with each shell and each of the programs it
can talk through that are on this computer. It is a script for Linux; on Windows there is nothing to run."""
import contextlib
import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from library_desk import access, web
from library_desk.desk import Desk
from tests.test_desk import TOOL

RUNNER = os.path.join(os.path.dirname(os.path.abspath(web.__file__)), "runner.sh")
JOB = """echo "rooms ${ROOMS:-none} floor ${FLOOR:-none} token ${OTHER:-none} $1"
case $1 in
    slow) echo $$ > "$2"; exec sleep 300 ;;
    loud) i=0; while [ $i -lt 40 ]; do echo "step $i"; i=$((i + 1)); done; echo "gave up" > /dev/stderr; echo "all done"; exit 0 ;;
    late) echo ready; sleep 6; echo "all done"; printf '{"result": 1, "facts": [{"label": "Films", "value": 7}]}' > "$RESULT_FILE"; echo yes > "$2"; exit 0 ;;
    zero) printf 'one\\000two\\n'; sleep 3; echo "all done"; exit 0 ;;
    hold) sleep 20 & echo $$ > "$2"; echo ready; exec sleep 300 ;;
    tidy) trap 'sleep 2; echo tidied; echo yes > "$2"; exit 0' TERM; echo ready; while :; do sleep 1; done ;;
esac
i=0; while [ $i -lt 6000 ]; do echo "line $i of a long output, so that it is sent in more than one piece ........"; i=$((i + 1)); done
printf '{"result": 1, "rows": [], "facts": [{"code": "films", "label": "Films", "value": 5}]}' > "$RESULT_FILE"
printf 'all done'
"""
NEEDED = ("mktemp", "date", "sed", "head", "tail", "wc", "env", "tr", "sleep", "rm", "mkfifo", "cat")
TABLE = {**TOOL, "actions": [{"id": i, "command": "x", "effect": "none"} for i in ("run", "slow", "gone", "loud", "late", "tidy", "zero", "hold")], "result": {"finished": "all done", "failed": "gave up"},
         "settings": [{"key": "ROOMS", "type": "number"}, {"key": "FLOOR", "default": "2"}]}


def ways():
    """Every pair of a shell and a program to talk through that this computer has."""
    busybox = shutil.which("busybox")
    for shell in ("dash", "bash", "busybox"):
        for client in ("curl", "wget", "python3"):
            if shutil.which(shell) and (shutil.which(client) or shell == "busybox" and client == "wget"):
                yield shell, client, busybox


@unittest.skipUnless(os.name == "posix", "for Linux")
class Runner(unittest.TestCase):
    @contextlib.contextmanager
    def joined(self, way):
        """A desk, and the script as the start of a container that has this shell and this program only."""
        shell, client, busybox = way
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            tools = os.path.join(place, "bin")   # nothing else is found there, so that the client is the one meant
            os.mkdir(tools)
            for name in NEEDED:
                os.symlink(busybox if shell == "busybox" else shutil.which(name), os.path.join(tools, name))
            os.symlink(busybox if shell == "busybox" and client == "wget" else shutil.which(client), os.path.join(tools, client))
            os.symlink(shutil.which(shell), os.path.join(tools, "sh"))
            job = os.path.join(place, "job.sh")
            with open(job, "w") as f:
                f.write(JOB)
            desk = Desk(os.path.join(place, "data"), shipped={})
            desk.add("sweeper", TABLE)
            desk.configure("sweeper", time.time(), values={"ROOMS": "4"})
            self.serve(desk)
            process = subprocess.Popen([os.path.join(tools, "sh"), RUNNER], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=place,
                                       env={"PATH": tools, "DESK": f"http://127.0.0.1:{desk.server.server_port}/", "DESK_TOOL": "sweeper", "DESK_TOKEN": desk.token("sweeper"), "RUN_PAUSE": "1",
                                            **{f"RUN_{a['id']}": f"sh {job} {a['id']} {place}/told" for a in TABLE["actions"] if a["id"] != "gone"}, "RUN_SETTINGS": "ROOMS FLOOR", "TMPDIR": place})
            try:
                self.until(desk, lambda: desk.connected("sweeper", time.time()))
                yield desk, process, place
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGTERM)
                desk.said = process.communicate(timeout=20)[0].decode()
                self.away(desk)
            self.assertIn("connected to", desk.said)
            self.assertEqual([n for n in os.listdir(place) if n.startswith("library-desk")], [], "its folder goes with it")

    @staticmethod
    def serve(desk, port=0):
        desk.server = web.Server(("127.0.0.1", port), desk, access.Access(desk.data), lambda line: None)
        threading.Thread(target=desk.server.serve_forever, daemon=True).start()

    @staticmethod
    def away(desk):
        desk.server.shutdown()
        desk.server.server_close()

    def at_work(self, way):
        with self.joined(way) as (desk, process, place):
            self.assertEqual(sorted(desk.contact["sweeper"]["actions"]), ["hold", "late", "loud", "run", "slow", "tidy", "zero"])
            run = self.through(desk, "run")
            self.assertEqual((run["state"], run["exit"], desk.result("sweeper")["facts"][0]["value"]), ("finished", 0, 5))
            lines = self.printed(desk)
            self.assertEqual((lines[0], lines[-2][:9], lines[-1], len(lines)), ("rooms 4 floor 2 token none run", "line 5999", "all done", 6002))
            self.assertEqual(self.through(desk, "gone", "plan")["state"], "refused")
            self.assertEqual(self.through(desk, "loud")["state"], "failed", "what is written to /dev/stderr counts as well")
            self.assertEqual(self.printed(desk)[1:], [*(f"step {n}" for n in range(40)), "gave up", "all done", ""])
            self.assertEqual((self.through(desk, "zero")["state"], self.printed(desk)[1:]), ("finished", ["one two", "all done", ""]))
            self.tell(desk, "ask", "slow", "you")
            self.until(desk, lambda: os.path.exists(place + "/told") and "sweeper" in desk.state["running"])
            self.tell(desk, "stop")
            self.until(desk, lambda: len(desk.state["runs"]["sweeper"]) == 5)
            self.assertEqual((desk.state["runs"]["sweeper"][0]["state"], process.wait(10)), ("stopped", 0))
            with open(place + "/told") as f, self.assertRaises(ProcessLookupError):
                os.kill(int(f.read()), 0)
        self.assertNotIn("no answer", desk.said)

    def cut_off(self, way):
        with self.joined(way) as (desk, process, place):
            self.tell(desk, "ask", "late", "you")
            self.until(desk, lambda: "ready" in self.printed(desk))
            self.away(desk)
            with desk.lock:
                desk._lost(time.time() + 400)
            self.assertEqual(desk.state["runs"]["sweeper"][0]["state"], "lost")
            self.until(desk, lambda: os.path.exists(place + "/told"))
            time.sleep(4)   # it has ended, and nobody hears it
            self.serve(desk, desk.server.server_port)
            self.until(desk, lambda: desk.state["runs"].get("sweeper", [{}])[0:1] and desk.state["runs"]["sweeper"][0]["state"] != "lost")
            self.assertEqual((desk.state["runs"]["sweeper"][0]["state"], desk.result("sweeper")["facts"][0]["value"]), ("finished", 7))
            self.assertEqual(self.printed(desk)[1:], ["ready", "all done", ""])
            os.remove(place + "/told")
            self.tell(desk, "ask", "tidy", "you")
            self.until(desk, lambda: "ready" in self.printed(desk) and "sweeper" in desk.state["running"])
            process.send_signal(signal.SIGTERM)   # as docker stop does, with ten seconds before it is killed
            self.assertEqual(process.wait(9), 0)
            self.assertTrue(os.path.exists(place + "/told"), "it was given the time to put things in order")
            self.assertEqual((desk.state["runs"]["sweeper"][0]["state"], self.printed(desk)[1:]), ("interrupted", ["ready", "tidied", ""]))

    def at_the_end(self, way):
        """What can go wrong between the last word of a tool and the moment the desk has all of it."""
        for part in ("result", "done", "stop"):
            with self.joined(way) as (desk, process, place):
                self.assertEqual(self.through(desk, "loud")["state"], "failed", "so that there is an exit code from before")
                hears, tries = getattr(desk, {"result": "keep_result", "done": "done", "stop": "hello"}[part]), []

                def deaf(*given):
                    tries.append(1)
                    raise ConnectionError if part == "result" else RuntimeError
                if part == "stop":
                    self.tell(desk, "ask", "hold", "you")
                    self.until(desk, lambda: "ready" in self.printed(desk) and "sweeper" in desk.state["running"])
                    self.tell(desk, "stop")
                    with open(place + "/told") as f:
                        tool = f"/proc/{f.read().strip()}"
                    self.until(desk, lambda: not os.path.exists(tool))   # and what it left behind holds the line
                else:
                    setattr(desk, hears.__name__, deaf)
                    self.tell(desk, "ask", "run", "you")
                    self.until(desk, lambda: tries)
                if part == "result":   # nobody can take it, and the desk is there: the run still comes to its end
                    self.until(desk, lambda: len(desk.state["runs"]["sweeper"]) == 2)
                    self.assertEqual((desk.state["runs"]["sweeper"][0]["state"], len(tries), desk.result("sweeper")), ("finished", 3, {}))
                    continue
                if part == "done":
                    setattr(desk, "done", hears)
                process.send_signal(signal.SIGTERM)
                self.assertEqual(process.wait(9), 0)
                self.assertEqual((desk.state["runs"]["sweeper"][0]["state"], desk.result("sweeper").get("facts", [{}])[0].get("value")), {"done": ("finished", 5), "stop": ("stopped", None)}[part])

    def through(self, desk, action, by="you"):
        before = len(desk.state["runs"].get("sweeper", ()))
        self.tell(desk, "ask", action, by)
        self.until(desk, lambda: len(desk.state["runs"].get("sweeper", ())) > before)
        return desk.state["runs"]["sweeper"][0]

    @staticmethod
    def printed(desk):
        try:
            with open(desk.folder("sweeper", "output.log")) as f:
                return f.read().split("\n")
        except FileNotFoundError:
            return []

    @staticmethod
    def tell(desk, what, *words):
        with desk.lock:   # as the page does it: the runner speaks with the desk at the same time
            getattr(desk, what)("sweeper", *words, time.time())

    def until(self, desk, true, seconds=40):
        end = time.time() + seconds
        while not true():
            self.assertLess(time.time(), end, "it did not come to that")
            with desk.lock:
                desk.tick(time.time())
            time.sleep(0.1)

    def every(self, what):
        found = list(ways())
        self.assertTrue(found)
        with ThreadPoolExecutor(len(found)) as pool:
            results = {way[:2]: pool.submit(what, way) for way in found}
        for way, result in results.items():
            with self.subTest(way=way):
                result.result()

    def test_every_shell_and_every_client(self):
        self.every(self.at_work)

    def test_the_last_moments_of_a_run(self):
        self.every(self.at_the_end)

    def test_a_desk_that_is_away_and_a_container_that_is_stopped(self):
        self.every(self.cut_off)


if __name__ == "__main__":
    unittest.main()
