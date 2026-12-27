# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Descriptions of tools: what is taken, what is refused, and what is made of one."""
import json
import time
import unittest

from mediacontrol import addons
from mediacontrol.addons import Wrong

GOOD = {"name": "Sweeper", "about": "Sweeps.", "changes": "It moves dust.", "run": {"in": "container", "image": "example/sweeper:1"},
        "actions": [{"id": "run", "label": "Sweep", "command": "python3 /app/sweep.py --all", "effect": "changes"}, {"id": "wipe", "label": "Wipe", "command": "python3 /app/wipe.py", "effect": "deletes"}],
        "settings": [{"key": "SWEEP_ROOMS", "type": "number", "min": 1, "max": 9}, {"key": "SWEEP_MODE", "type": "choice", "choices": ["slow", "fast"]}, {"key": "SWEEP_WET", "type": "switch"}]}


class Descriptions(unittest.TestCase):
    def wrong(self, words, **change):
        with self.assertRaises(Wrong) as caught:
            addons.check({**GOOD, **change})
        self.assertIn(words, str(caught.exception))

    def test_a_good_one_is_taken(self):
        out = addons.check(GOOD)
        self.assertEqual((out["kind"], out["image"], out["alone"], out["shipped"]), ("container", "example/sweeper:1", True, False))
        self.assertEqual(out["schedule"]["action"], "run")

    def test_only_what_ships_may_be_a_program(self):
        self.wrong("only what ships", run={"in": "program"})
        self.wrong('"in" is', run={"in": "host"})

    def test_a_command_is_words_and_nothing_a_shell_would_act_on(self):
        for command in ("sh -c 'x'", "a | b", "a && b", "a > b", "a $HOME", "a `b`", "a *", "a\nb"):
            with self.assertRaises(Wrong) as caught:
                addons.check({**GOOD, "actions": [{"id": "run", "command": command, "effect": "none"}]})
            self.assertEqual(caught.exception.code, "wrong" if "\n" in command else "quotes")

    def test_an_action_says_what_it_does(self):
        self.wrong("effect", actions=[{"id": "run", "command": "a"}])
        self.wrong("id is small", actions=[{"id": "Run it", "command": "a", "effect": "none"}])
        self.wrong("twice", actions=[GOOD["actions"][0]] * 2)
        self.wrong("at least one", actions=[])

    def test_no_secret_and_no_name_the_system_uses_as_a_setting(self):
        for key in ("PLEX_TOKEN", "API_KEY", "PASSWORD"):
            self.wrong("a secret stays", settings=[{"key": key}])
        for key in ("PATH", "LD_PRELOAD", "DESK_TOKEN", "RUN_X", "PYTHONPATH"):
            self.wrong("not for a setting", settings=[{"key": key}])

    def test_nothing_unknown_and_no_second_line(self):
        self.wrong("unknown: extra", extra=1)
        self.wrong("name", name="a\nb")
        self.wrong("image", run={"in": "container", "image": "a b"})
        self.wrong("home", home="javascript:alert(1)")
        self.wrong("page", page="http://user:word@example.com")

    def test_what_deletes_is_never_on_a_schedule(self):
        actions = addons.check(GOOD)["actions"]
        with self.assertRaises(Wrong):
            addons.schedule({"action": "wipe", "time": "03:00"}, actions)
        for clock in ("3:00", "24:00", "03:60", ""):
            with self.assertRaises(Wrong):
                addons.schedule({"action": "run", "time": clock}, actions)
        self.assertEqual(addons.schedule({"action": "run", "time": "03:00", "days": [6, 0, 0]}, actions)["days"], [0, 6])

    def test_settings_are_checked_against_the_description(self):
        tool = addons.check(GOOD)
        self.assertEqual(addons.settings(tool, {"SWEEP_ROOMS": "3", "SWEEP_MODE": "fast", "SWEEP_WET": True}), {"SWEEP_ROOMS": "3", "SWEEP_MODE": "fast", "SWEEP_WET": "true"})
        self.assertEqual(addons.settings(tool, {"SWEEP_ROOMS": ""}), {})
        for values in ({"SWEEP_ROOMS": "0"}, {"SWEEP_ROOMS": "x"}, {"SWEEP_MODE": "other"}, {"OTHER": "1"}, {"SWEEP_MODE": "fast\nid=2"}):
            with self.assertRaises(Wrong):
                addons.settings(tool, values)

    def test_the_lines_for_compose_cannot_be_added_to(self):
        text = addons.compose("sweeper", addons.check({**GOOD, "actions": [{"id": "run", "command": "a: b # c {d}", "effect": "none"}]}), "http://192.168.1.10:8780", 'x"y$z')
        self.assertIn('      RUN_run: "a: b # c {d}"\n', text)
        self.assertIn('DESK_TOKEN: "x\\"y$$z"', text)
        self.assertEqual(len(text.splitlines()), 13)

    def test_no_letter_ends_a_line_of_its_own(self):
        for letter in "\x85\u2028\u2029\x0b\ufeff\u202e\ud800":
            with self.assertRaises(Wrong, msg=repr(letter)):
                addons.check({**GOOD, "actions": [{"id": "run", "command": f"a{letter}    privileged: true", "effect": "none"}]})
        text = addons.compose("sweeper", addons.check({**GOOD, "actions": [{"id": "run", "command": "a é", "effect": "none"}]}), "http://192.168.1.10:8780", "x")
        self.assertIn('      RUN_run: "a \\U000000e9"\n', text)
        self.assertTrue(text.isascii())

    def test_a_switch_is_on_when_its_description_says_so(self):
        for given, kept in ((True, "true"), (False, "false"), ("true", "true"), ("", "")):
            self.assertEqual(addons.check({**GOOD, "settings": [{"key": "DRY_RUN", "type": "switch", "default": given}]})["settings"][0]["default"], kept)
        self.wrong("true or false", settings=[{"key": "DRY_RUN", "type": "switch", "default": "yes"}])

    def test_null_is_the_same_as_nothing(self):
        for kind in ("number", "text", "switch"):
            self.assertEqual(addons.check({**GOOD, "settings": [{"key": "DEPTH", "type": kind, "default": None, "label": None}]})["settings"][0]["default"], "")

    def test_a_default_is_a_value_the_setting_takes(self):
        for setting in ({"type": "number", "min": 1, "max": 9, "default": 30}, {"type": "number", "default": "abc"}, {"type": "choice", "choices": ["x", "y"], "default": "z"}):
            self.wrong("DEPTH: default", settings=[{"key": "DEPTH", **setting}])

    def test_a_log_without_a_last_line_is_quiet_sooner(self):
        self.assertEqual([addons.check({"name": "a", "about": "b", "watch": {"file": "log"}, "result": r})["watch"]["quiet_minutes"] for r in ({}, {"finished": "x"})], [10, 60])

    def test_what_is_published_is_taken_again(self):
        first = addons.check({**GOOD, "alone": False, "result": {"finished": "done (all)", "facts": [{"label": "Rooms", "find": "rooms"}]}, "watch": {"file": "log"}})
        again = addons.check(json.loads(addons.published(first)))
        self.assertEqual({k: v for k, v in again.items() if k != "schedule"}, {k: v for k, v in first.items() if k != "schedule"})

    def test_what_ships_is_whole_in_every_language(self):
        for name, tool in addons.shipped().items():
            of = lambda t: [s[k] for s in t["settings"] for k in ("label", "help") if s[k]] + [f["label"] for f in t["result"]["facts"]] + [a["label"] for a in t["actions"]] + [t[k] for k in ("changes",) if t.get(k)]
            texts = [tool[k] for k in ("name", "about", "changes", "stop_warning") if tool.get(k)] + [a["label"] for a in tool["actions"]]
            texts += [s[k] for s in tool["settings"] for k in ("label", "help") if s[k]] + [f["label"] for f in tool["result"]["facts"]]
            texts += of(addons.inside(tool, {"path": "x", "version": "1"})) if tool.get("install") else []
            for language, table in tool["words"].items():
                self.assertEqual([t for t in texts if t not in table and t != tool["name"]], [], f"{name}, {language}")
                self.assertEqual([t for t in table if t not in texts], [], f"{name}, {language}: a translation nothing uses")


class Repositories(unittest.TestCase):
    def read(self, files, address="https://github.com/someone/Some.Tool", **more):
        self.asked = []

        def get(url):
            self.asked.append(url)
            return next((text for end, text in files.items() if url.endswith(end)), None)
        return addons.repository(address, get, **more)

    def test_with_a_description(self):
        found = self.read({"/addon.json": json.dumps(GOOD)})
        self.assertTrue(found["ready"])
        self.assertEqual((found["id"], found["description"]["home"]), ("some-tool", "https://github.com/someone/Some.Tool"))
        addons.check(found["table"])

    def test_translations_in_it_and_beside_it(self):
        table = json.dumps({**GOOD, "words": {"ar": {"Run": "one", "Wipe": "two"}, "fr": {"Run": "three"}}})
        self.assertEqual(self.read({"/addon.json": table})["description"]["words"]["ar"], {"Run": "one", "Wipe": "two"})
        found = self.read({"/addon.json": table, "/addon.ar.json": '{"Wipe": "other"}'})
        self.assertEqual((found["table"]["words"]["ar"], found["table"]["words"]["fr"]), ({"Run": "one", "Wipe": "other"}, {"Run": "three"}))
        found = self.read({"/addon.json": table, "/addon.de.json": '{"Run": "four"}', "/addon.fr.json": '{"Wipe": "five"}'}, languages=["ar", "de", "fr"])
        self.assertEqual(found["description"]["words"], {"ar": {"Run": "one", "Wipe": "two"}, "de": {"Run": "four"}, "fr": {"Run": "three", "Wipe": "five"}})
        for beside in ("{", "[1]", "null", '{"Run": '):   # a damaged one leaves the English, and the others stay
            found = self.read({"/addon.json": json.dumps(GOOD), "/addon.de.json": beside, "/addon.fr.json": '{"Run": "five"}'}, languages=["de", "fr"])
            self.assertEqual(found["description"]["words"], {"fr": {"Run": "five"}}, beside)

        def silent(url):
            if url.endswith("/addon.de.json"):
                raise Wrong("", "github_silent")
            return {"addon.json": json.dumps(GOOD), "addon.fr.json": '{"Run": "five"}'}.get(url.rsplit("/", 1)[1])
        self.assertEqual(addons.repository("https://github.com/someone/Some.Tool", silent, languages=["de", "fr"])["description"]["words"], {"fr": {"Run": "five"}})
        for wrong in ('{"words": ["a"]}', '{"words": {"ar": 1}}'):
            with self.assertRaises(Wrong):
                self.read({"/addon.json": json.dumps({**GOOD, **json.loads(wrong)}), "/addon.ar.json": '{"a": "b"}'})

    def test_without_one_the_files_give_a_guess(self):
        found = self.read({"/repos/someone/Some.Tool": '{"description": "Does\\u2028things"}', "/Dockerfile": 'FROM x\nENTRYPOINT ["/tini", "-s", "python3", "tool.py", "--"]\n', "/compose.yaml": "services:\n  a:\n    image: some/tool:2 # c\n"})
        self.assertFalse(found["ready"])
        self.assertEqual({k: found["description"][k] for k in ("about", "image", "command", "awkward")}, {"about": "Does things", "image": "some/tool:2", "command": "python3 tool.py", "awkward": False})

    def test_wrong_addresses(self):
        for address in ("https://example.com/a/b", "https://github.com/a", "https://github.com/a/..", "https://github.com.example.com/a/b", ""):
            with self.assertRaises(Wrong):
                self.read({}, address)
            self.assertEqual(self.asked, [])
        with self.assertRaises(Wrong) as caught:
            self.read({})
        self.assertEqual(caught.exception.code, "no_repository")

    def test_a_file_made_to_keep_it_busy_does_not(self):
        begun = time.monotonic()
        self.assertEqual(addons.start_command("CMD a" + " " * 199_000 + "b")[1], False)
        self.read({"/repos/someone/Some.Tool": "{}", "/compose.yaml": "\n" * 200_000 + "image: a b", "/Dockerfile": "\\\n" * 60_000})
        self.assertLess(time.monotonic() - begun, 2)

    def test_a_broken_description_is_named(self):
        with self.assertRaisesRegex(Wrong, "addon.json"):
            self.read({"/addon.json": "{"})
        with self.assertRaisesRegex(Wrong, "only what ships"):
            self.read({"/addon.json": json.dumps({**GOOD, "run": {"in": "program"}})})

    def test_start_commands(self):
        for text, line, awkward in (('CMD ["node", "a.js"]', "node a.js", False), ("ENTRYPOINT python3 \\\n  a.py", "python3 a.py", False), ('CMD ["old"]\nENTRYPOINT ["new"]', "new", False),
                                    ('ENTRYPOINT ["dumb-init", "--", "run"]\nCMD ["-v"]', "run -v", False), ('CMD ["sh", "-c", "a && b"]', "sh -c a && b", True), ("FROM x", "", False)):
            self.assertEqual(addons.start_command(text), (line, awkward))


if __name__ == "__main__":
    unittest.main()
