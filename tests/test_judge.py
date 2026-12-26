# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What is made of the output of a tool and of its result file."""
import json
import time
import unittest

from library_desk import addons, judge


def ended(result, text, code=0, patterns=False, size=7):
    reader = judge.Reader(judge.Rules(result, patterns))
    data = text.encode()
    for at in range(0, len(data), size):   # it arrives in pieces that end anywhere
        reader.feed(data[at:at + size])
    reader.end()
    return judge.outcome(reader.rules, reader.marks, code), reader.marks


class Outcome(unittest.TestCase):
    RULES = {"finished": "all done", "failed": "gave up", "warning": "careful"}

    def test_what_it_says_counts_before_how_it_ends(self):
        for text, code, state in (("a\nall done\n", 0, "finished"), ("all done", 0, "finished"), ("careful\nall done\n", 0, "warnings"), ("gave up\nall done\n", 0, "failed"),
                                  ("a\n", 0, "unfinished"), ("all done\n", 1, "failed"), ("all done\n", "stopped", "stopped"), ("all done\n", None, "finished")):
            self.assertEqual(ended(self.RULES, text, code)[0], state, (text, code))

    def test_without_words_the_exit_code_decides(self):
        self.assertEqual(ended({}, "x\n")[0], "finished")
        self.assertEqual(ended({}, "x\n", 3)[0], "failed")
        self.assertEqual(ended({"ok_codes": [0, 3]}, "x\n", 3)[0], "finished")

    def test_a_line_goes_on_with_another_reader(self):
        reader = judge.Reader(judge.Rules(self.RULES, False))
        reader.feed("a\n\u0639\u0645\u0644 \xe9 all ".encode())
        reader = judge.Reader(reader.rules, json.loads(json.dumps(reader.marks)))
        reader.feed(b"done\n")
        self.assertEqual((reader.marks["finished"], reader.marks["rest"]), (True, ""))

    def test_the_last_of_several_runs_in_a_log(self):
        def told(text, **more):
            log = judge.Log(judge.Rules({**self.RULES, **more}, False))
            log.feed(text.encode())
            for run in log.ended:   # from there on the next one is read by itself
                self.assertTrue(text.encode()[:run["to"]].endswith(b"\n"))
            return judge.outcome(log.rules, log.marks, None), log.marks["warnings"], len(log.ended)
        for text, more, state in (("careful\ngave up\nall done\ncareful\nall done\n", {}, ("warnings", 1, 1)), ("careful\nall done\ncareful\n", {}, ("warnings", 2, 0)),
                                  ("gave up\nall done\nbegin\nx\n", {"started": "begin"}, ("unfinished", 0, 1)), ("gave up\nbegin\nall done\n", {"started": "begin"}, ("finished", 0, 0))):
            self.assertEqual(told(text, **more), state, text)

    def test_the_runs_before_the_last_one(self):
        def runs(text, **more):
            log = judge.Log(judge.Rules({**self.RULES, **more}, False), at=100)
            log.feed(text.encode())
            return [(judge.outcome(log.rules, r["marks"], None), r["marks"]["first"][-2:], r["last"][-2:], text[r["to"] - 100:][:22]) for r in log.ended]
        text = "".join(f"2026-01-31 04:00:{n:02} {w}\n" for n, w in enumerate(("begin", "gave up", "all done", "x", "begin", "careful", "begin", "all done")))
        self.assertEqual(runs(text, started="begin"), [("failed", "00", "02", "2026-01-31 04:00:04 be"), ("unfinished", "04", "05", "2026-01-31 04:00:06 be")])
        self.assertEqual(runs(text), [("failed", "00", "02", "2026-01-31 04:00:03 x\n")])
        log = judge.Log(judge.Rules(self.RULES, False))
        log.feed(b"all done\n" * 100_000)
        self.assertEqual(len(log.ended), 30)

    def test_words_of_a_stranger_are_no_pattern(self):
        self.assertEqual(ended({"finished": "(a+)+$"}, "a" * 60 + "!\n")[0], "unfinished")
        self.assertEqual(ended({"finished": "done (a+)+$"}, "done (a+)+$\n")[0], "finished")

    def test_a_progress_bar_is_its_last_state(self):
        state, marks = ended({"finished": "100%", "facts": [{"label": "Rooms", "find": "Rooms"}]}, "1%\r50%\r100%\r\nRooms: 12 | x\n")
        self.assertEqual((state, marks["facts"]), ("finished", {"Rooms": "12"}))

    def test_kometa_as_it_writes(self):
        rules = addons.shipped()["kometa"]["result"]
        line = "[2026-01-02 04:00:0{}] [kometa.py:1] [INFO]     |{}|\n"
        good = line.format(1, " Starting Run ") + line.format(2, "                 Finished Run                 ") + line.format(3, " Finished: 04:20:00 2026-01-02 Run Time: 0:20:00 ")
        state, marks = ended(rules, good, 0, True)
        self.assertEqual((state, marks["facts"], marks["first"], marks["last"]), ("finished", {"Run time": "0:20:00"}, "2026-01-02 04:00:01", "2026-01-02 04:00:03"))
        self.assertEqual(ended(rules, good + line.format(4, "====== Error Summary ======"), 0, True)[0], "warnings")
        self.assertEqual(ended(rules, good + line.format(4, "====== Critical Summary ======"), 0, True)[0], "failed")
        self.assertEqual(ended(rules, line.format(1, " Starting Run "), 0, True)[0], "unfinished")


class Secrets(unittest.TestCase):
    def test_keys_are_taken_out_and_words_are_left(self):
        for text, shown in (("X-Plex-Token=abcdef123456", False), ('"api_key": "abcdef123456"', False), ("Authorization: Bearer abcdef123456", False), ("key frames 1234567", True), ("the password was changed", True)):
            self.assertEqual("123456" in judge.blank(text) or "changed" in judge.blank(text), shown, text)
        self.assertEqual(judge.blank("at zzzzzzzz9", ["zzzzzzzz9", ""]), "at [hidden]")


class Results(unittest.TestCase):
    ROW = {"group": "films", "id": 7, "level": "high", "title": "A", "notes": [{"code": "short", "name": {"en": "Short", "ar": "x"}, "text": "t"}], "link": {"server": "radarr", "path": "/movie/7"}}

    def take(self, **change):
        return judge.result(json.dumps({"result": 1, "rows": [{**self.ROW, **change}], "facts": [{"code": "films", "label": "Films", "value": 100}]}).encode())

    def test_a_good_one(self):
        row = self.take(more=1)["rows"][0]
        self.assertEqual((row["id"], row["link"]), ("7", {"server": "radarr", "path": "/movie/7"}))
        self.assertNotIn("more", row)
        self.assertEqual([judge.in_language(row["notes"][0]["name"], x) for x in ("ar", "fr")], ["x", "Short"])

    def test_a_link_stays_on_its_server(self):
        for path in ("//example.com", "@example.com", "/a@b", "movie/7", "/\\example.com", None):
            with self.assertRaises(ValueError):
                self.take(link={"server": "radarr", "path": path})
        for url in ("javascript:alert(1)", "data:text/html,x", "https://a:b@example.com"):
            with self.assertRaises(ValueError):
                self.take(link={"url": url})

    def test_what_is_not_a_result(self):
        for raw in (b"", b"[]", b"{}", b'{"result": 2}', b'{"result": 1, "rows": [1]}', b'{"result": 1, "rows": {}}', b"\xff\xfe"):
            with self.assertRaises(ValueError):
                judge.result(raw)
        with self.assertRaises(ValueError):
            self.take(level="severe")

    def test_a_count_that_fell_far(self):
        new = self.take()
        def old(value):
            return {"facts": [{"code": "films", "label": "Films", "value": value}]}
        self.assertEqual([f["was"] for f in judge.shrunk(old(130), new)], [130])
        self.assertEqual(judge.shrunk(old(120), new), [])
        self.assertEqual(judge.shrunk({}, new), [])


class Hostile(unittest.TestCase):
    def test_a_line_made_to_keep_it_busy_does_not(self):
        reader = judge.Reader(judge.Rules({"facts": [{"label": str(n), "find": "|"} for n in range(8)]}, False))
        begun = time.monotonic()
        reader.feed((b"|" * 1999 + b"\n") * 100)
        self.assertLess(time.monotonic() - begun, 2)
        self.assertEqual(reader.marks["facts"], {})

    def test_a_key_in_a_figure(self):
        reader = judge.Reader(judge.Rules({"facts": [{"label": "Reason", "find": "Error"}]}, False, ["plex-key-1234"]))
        reader.feed(b"Error: 500 http://192.0.2.1:32400/library?X-Plex-Token=abcdefghijklmnop and plex-key-1234\n")
        said = reader.marks["facts"]["Reason"]
        self.assertIn("500", said)
        self.assertFalse(any(key in said for key in ("abcdefghijklmnop", "plex-key-1234")), said)

    def test_what_follows_a_text(self):
        reader = judge.Reader(judge.Rules({"facts": [{"label": "Empty", "find": "empty folders"}]}, False))
        for line, value in ((b"empty folders: 12 of 40 | in 3 s\n", "12 of 40"), (b"| empty folders == 7 |\n", "7"), (b"empty folders\n", "7")):
            reader.feed(line)
            self.assertEqual(reader.marks["facts"], {"Empty": value})

    def test_numbers_a_browser_cannot_read_and_half_letters(self):
        for value in ("NaN", "Infinity", "-Infinity", "1e999", "1" + "0" * 400, "true"):
            with self.assertRaises(ValueError, msg=value):
                judge.result(('{"result": 1, "facts": [{"label": "x", "value": %s}]}' % value).encode())
        self.assertEqual(judge.result(b'{"result": 1, "facts": [{"label": "a\\ud800b", "value": 1.5}]}')["facts"][0], {"code": "", "label": "ab", "value": 1.5})
        for group, good in (("season-1", True), ("Folders", True), ("a b", False), ("", False), ("a|b", False)):
            raw = json.dumps({"result": 1, "rows": [{"group": group, "id": "1", "level": "high"}]}).encode()
            if good:
                self.assertEqual(judge.result(raw)["rows"][0]["group"], group)
            else:
                with self.assertRaisesRegex(ValueError, "letters, digits"):
                    judge.result(raw)
        for row in ({"code": {"en": "x"}}, {"code": "a\nb"}, {"code": "x" * 20_001}):
            with self.assertRaises(ValueError):
                judge.result(json.dumps({"result": 1, "rows": [{"group": "x", "id": "1", "level": "high", "notes": [row]}]}).encode())


if __name__ == "__main__":
    unittest.main()
