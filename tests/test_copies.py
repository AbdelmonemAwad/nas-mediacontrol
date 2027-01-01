# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""More than one copy of one film: what is said of them, and that nothing that somebody would miss is ever called superfluous.
The table of the verdicts has each rule twice, once where it holds and once just beside it."""
import contextlib
import copy
import io
import itertools
import json
import os
import re
import tempfile
import time
import unittest
from unittest import mock

from mediacontrol import copies, look, store
from mediacontrol.desk import Desk, Refused
from mediacontrol.wire import Silent
from tests import apps, library, test_control
from tests.apps import copied, titled
from tests.transmission import PRIVATE, torrent

GB, MB = 2**30, 2**20
FILM = {"titles": ["Great Voyage"], "year": 2010, "season": None, "episode": None, "language": "English", "min": 110}
PART = {**FILM, "titles": ["A Show"], "year": 2020, "season": 1, "episode": 2, "min": 50}
ENGLISH, RUSSIAN, FRENCH, NAMELESS = ["English", "ac3", 6, False], ["Russian", "ac3", 6, False], ["French", "ac3", 6, False], ["", "ac3", 6, False]


def made(number, name="Great.Voyage.2010.1080p.BluRay-GRP", folder="Great Voyage (2010)", **more) -> dict:
    """One version, as the book has it and with what is found out about it: a good one, of which everything is known."""
    one = {"path": f"/films{number}/{folder}/{name}.mkv", "size": 8 * GB, "seconds": 6600, "width": 1920, "height": 800, "video": "h264", "frames": "24p", "hdr": [], "rate": 0, "sound": [ENGLISH], "talk": 0, "described": 0, "subs": ["English"], "forced": [], "uneven": False, "told": True, "there": True, "other": False, "spot": f"1:{number}", "since": 1000 * number, "real": "", "names": 1, "holds": [], "known": False, "file": 0,
           "guarded": False, "held": False, "damaged": False, **more}
    return {"files": [[one["path"], one["size"]]], **one}


def part(number, name="A.Show.S01E02.1080p-GRP", folder="A Show/Season 1", **more) -> dict:
    return made(number, name, folder, **{"seconds": 3000, "size": 3 * GB, "file": 0, **more})


SMALL = {"size": 2 * GB, "width": 1280, "height": 536}   # the lesser one of two, as it is found most often
LARGE = {"size": 40 * GB, "width": 3840, "height": 1600}


class Verdicts(unittest.TestCase):
    def judge(self, *changes, about=FILM):
        """The verdict, the mark of each version and the words about each as (+, -, ?)."""
        found = copies.judge(about, [(part if about["season"] is not None else made)(n, **c) for n, c in enumerate(changes, 1)])
        sides = {True: "+", False: "-", None: "?"}
        return found, [v["mark"] for v in sorted(found["rows"], key=lambda v: v["n"])], [{sides[w["good"]] + w["code"] for w in v["why"]} for v in sorted(found["rows"], key=lambda v: v["n"])]

    def table(self, rows, about=FILM):
        for what, changes, verdict, marks, *words in rows:
            with self.subTest(what):
                found, got, said = self.judge(*changes, about=about)
                self.assertEqual((found["verdict"], got), (verdict, marks), [w["code"] for w in found["why"]] + said)
                for some, has in zip(words, said):
                    self.assertLessEqual(set(some.split()), has)
                self.assertEqual(found["verdict"] == "one", "extra" in got)
                self.assertEqual(found["verdict"] == "doubt", bool(found["why"]) and bool(found["advice"]))
                if verdict != "one":
                    self.assertEqual((found["frees"], found["unknown"]), (0, 0))

    def test_what_is_superfluous(self):
        self.table((
            ("a smaller picture", ({}, SMALL), "one", ["best", "extra"], "", "-lower"),
            ("the order says nothing", (SMALL, {}), "one", ["extra", "best"], "-lower", "+sharper"),
            ("two alike: the larger one is kept", ({}, {"size": 8 * GB + 1}), "one", ["extra", "best"], "-equal", ""),
            ("less data for the same picture", ({}, {"size": 3 * GB}), "one", ["best", "extra"], "+denser", "-thinner"),
            ("an old codec with the same data", ({}, {"video": "mpeg4"}), "one", ["best", "extra"], "", "-thinner"),
            ("a dub beside the original", ({}, {"sound": [RUSSIAN]}), "both", ["best", "stays"], "+original", "+more_sound -dub"),
            ("three of them, and only one is worth it", (LARGE, {}, SMALL), "one", ["best", "extra", "extra"], "", "-lower", "-lower"),
            ("one of three is superfluous, and of another one it is not certain", (LARGE, {}, {**SMALL, "guarded": None}), "one", ["best", "extra", "doubt"], "", "-lower", "?torrent_unsure"),
            ("no subtitles where the other has some", ({}, {**SMALL, "subs": []}), "one", ["best", "extra"], "", "-lower -lacks_subtitles"),
            ("fewer channels", ({"sound": [["English", "dts", 6, False]]}, {**SMALL, "sound": [["English", "aac", 2, False]]}), "one", ["best", "extra"], "", "-poorer_sound"),
            ("no HDR", ({"hdr": ["hdr10"]}, SMALL), "one", ["best", "extra"], "", "-no_hdr")))

    def test_what_is_never_superfluous(self):
        """What the other one lacks keeps it, however small it is otherwise. Beside each stands the same without that."""
        self.table((
            ("of a private tracker", ({}, {**SMALL, "guarded": True, "held": True}), "both", ["best", "stays"], "", "+private_keeps -lower"),
            ("of one whose torrent is gone", ({}, {**SMALL, "guarded": True}), "both", ["best", "stays"], "", "+private_once -lower"),
            ("nobody knows whether it is", ({}, {**SMALL, "guarded": None}), "doubt", ["best", "doubt"], "", "-lower"),
            ("that the good one is private does not help the other", ({"guarded": True}, SMALL), "one", ["best", "extra"], "", "-lower"),
            ("nor does it matter what the good one is", ({"guarded": None}, SMALL), "one", ["best", "extra"], "", "-lower"),
            ("the only one in the original language", ({**LARGE, "sound": [RUSSIAN]}, SMALL), "both", ["stays", "best"], "+sharper -dub", "+original"),
            ("the larger one has it as well", ({**LARGE, "sound": [RUSSIAN, ENGLISH]}, SMALL), "one", ["best", "extra"], "", "-lower -lacks_sound"),
            ("a language that only this one has", ({}, {**SMALL, "sound": [ENGLISH, FRENCH]}), "both", ["best", "stays"], "", "+more_sound"),
            ("a language that the good one has too", ({"sound": [ENGLISH, FRENCH]}, {**SMALL, "sound": [FRENCH, ENGLISH]}), "one", ["best", "extra"], "", "-lower"),
            ("better sound", (LARGE, {"sound": [["English", "truehd", 8, True]]}), "both", ["best", "stays"], "+sharper", "+better_sound"),
            ("as good sound", ({**LARGE, "sound": [["English", "truehd", 8, True]]}, {"sound": [["English", "dca", 8, True]]}), "one", ["best", "extra"]),
            ("subtitles in a language that only this one has", (LARGE, {"subs": ["English", "Arabic"]}), "both", ["best", "stays"], "", "+subtitles"),
            ("subtitles of which nobody knows the language", ({**LARGE, "subs": []}, {"subs": [""]}), "both", ["best", "stays"], "", "+subtitles"),
            ("subtitles that the good one has too", ({**LARGE, "subs": ["Arabic", "English"]}, {"subs": ["English", "Arabic"]}), "one", ["best", "extra"]),
            ("HDR that only this one has", (LARGE, {"hdr": ["hdr10"]}), "both", ["best", "stays"], "", "+hdr"),
            ("Dolby Vision without HDR10 is not the same", ({**LARGE, "hdr": ["dv"]}, {"hdr": ["hdr10"]}), "both", ["best", "stays"], "", "+hdr"),
            ("nor is it that for a device that does not know it", ({**LARGE, "hdr": ["dv"]}, {}), "both", ["best", "stays"], "", "+plain_picture"),
            ("the same two colours that few devices know", ({**LARGE, "hdr": ["dv"]}, {"hdr": ["dv"]}), "one", ["best", "extra"]),
            ("somebody talks about the film", (LARGE, {"talk": 1}), "both", ["best", "stays"], "", "+commentary"),
            ("and in the good one too", ({**LARGE, "talk": 2}, {"talk": 1}), "one", ["best", "extra"]),
            ("more of them than in the good one", ({**LARGE, "talk": 1}, {"talk": 2}), "both", ["best", "stays"], "", "+commentary"),
            ("somebody tells what is to be seen, and in the good one somebody talks about the film", ({**LARGE, "talk": 1}, {"described": 1}), "both", ["best", "stays"], "", "+commentary"),
            ("its parts are not alike", (LARGE, {"uneven": True}), "doubt", ["best", "doubt"], "", "?parts_differ"),
            ("those of the good one are not, and what all of them have is enough", ({**LARGE, "uneven": True}, {}), "one", ["best", "extra"]),
            ("two channels are no more than one", ({**LARGE, "sound": [["English", "aac", 1, False]]}, {"sound": [["English", "aac", 2, False]]}), "both", ["best", "stays"], "", "+better_sound"),
            ("six of them are as good as seven", ({**LARGE, "sound": [["English", "dca", 6, False]]}, {"sound": [["English", "dca", 7, False]]}), "one", ["best", "extra"]),
            ("nobody told how the picture is made", ({}, {**SMALL, "video": ""}), "doubt", ["doubt", "doubt"]),
            ("nor how many channels it has", ({}, {**SMALL, "sound": [["English", "ac3", 0, False]]}), "doubt", ["doubt", "doubt"]),
            ("subtitles for the signs in a language that the other one has not", (LARGE, {"forced": ["French"]}), "both", ["best", "stays"], "", "+forced"),
            ("for these the other ones do as well", (LARGE, {"forced": ["English"]}), "one", ["best", "extra"]),
            ("and when nobody knows their language", (LARGE, {"forced": [""]}), "doubt", ["best", "doubt"], "", "?unnamed_subtitles"),
            ("a picture with more lines by the same name", ({}, {"width": 2560, "height": 1440, "size": 5 * GB}), "both", ["best", "stays"], "+denser", "+sharper"),
            ("a picture that is cut at the edges is no smaller one", ({}, {"height": 1080, "size": 5 * GB}), "one", ["best", "extra"]),
            ("HDR that the good one has too", ({**LARGE, "hdr": ["dv", "hdr10"]}, {"hdr": ["hdr10"]}), "one", ["best", "extra"]),
            ("a large picture with the data of a small one", ({**LARGE, "size": 3 * GB}, {}), "both", ["best", "stays"], "+sharper", "+denser"),
            ("the other one is damaged", ({**LARGE, "damaged": True}, {}), "both", ["stays", "best"], "-damaged", "+other_damaged"),
            ("this one is damaged", ({}, {**LARGE, "damaged": True}), "both", ["best", "stays"], "+other_damaged", "+sharper -damaged"),
            ("this one is damaged and has nothing of its own", ({}, {"damaged": True}), "one", ["best", "extra"], "", "-damaged"),
            ("the good one may be gone", ({"there": None}, SMALL), "doubt", ["best", "doubt"]),
            ("the superfluous one may be gone", ({}, {**SMALL, "there": None}), "one", ["best", "extra"])))

    def test_the_length(self):
        short, long = {"seconds": 3300}, {"seconds": 7300}
        self.table((
            ("the other one breaks off", ({**LARGE, **short}, {}), "both", ["stays", "best"], "+sharper -short", "+full"),
            ("the small one breaks off", ({}, {**SMALL, **short}), "one", ["best", "extra"], "+full", "-short -lower"),
            ("a longer cut", ({}, {**SMALL, **long}), "both", ["best", "stays"], "+cut", "+cut"),
            ("ten minutes more, which nobody can name", ({}, {**SMALL, "seconds": 7000}), "both", ["best", "stays"], "", "+cut"),
            ("the same but for the titles at the end", ({}, {**SMALL, "seconds": 6650}), "one", ["best", "extra"]),
            ("made faster for television", ({}, {**SMALL, "seconds": round(6600 / copies.PAL), "frames": "pal"}), "one", ["best", "extra"]),
            ("shorter by as much, and made like the other one", ({}, {**SMALL, "seconds": round(6600 / copies.PAL)}), "both", ["best", "stays"], "", "+cut"),
            ("the faster one is the longer one", ({"seconds": round(6600 / copies.PAL)}, {**SMALL, "frames": "pal"}), "both", ["best", "stays"], "", "+cut"),
            ("nobody knows how the other one was made", ({"frames": ""}, {**SMALL, "seconds": round(6600 / copies.PAL), "frames": "pal"}), "both", ["best", "stays"], "", "+cut"),
            ("far apart, and neither is as long as it should be", ({"seconds": 5000}, {**SMALL, "seconds": 3000}), "doubt", ["doubt", "doubt"]),
            ("no length at all", ({}, {**SMALL, "seconds": 0}), "doubt", ["doubt", "doubt"])))
        unknown = {**FILM, "min": 0}
        self.table((("the catalogue knows no length", ({}, {**SMALL, **short}), "doubt", ["doubt", "doubt"]), ("and it is not needed", ({}, SMALL), "one", ["best", "extra"])), unknown)
        self.assertEqual(self.judge({"seconds": 5000}, {"seconds": 3000})[0]["why"], [{"code": "lengths", "minutes": 33}])
        self.assertEqual(self.judge({"seconds": 5000}, {"seconds": 3000})[0]["advice"], "compare")

    def test_the_sound_that_nobody_named(self):
        """It can be the original just as well."""
        self.table((
            ("it may be the only original", ({**LARGE, "sound": [RUSSIAN]}, {"sound": [NAMELESS]}), "both", ["stays", "best"], "+sharper +more_sound", "?maybe_original"),
            ("both are nameless", (LARGE | {"sound": [NAMELESS]}, {"sound": [NAMELESS]}), "doubt", ["best", "doubt"]),
            ("the other one has the original, and this one can be a dub", (LARGE, {"sound": [NAMELESS]}), "doubt", ["best", "doubt"], "", "?unnamed_sound"),
            ("the same file in two places", ({"sound": [NAMELESS], "subs": [""]}, {"sound": [NAMELESS], "subs": [""]}), "one", ["best", "extra"]),
            ("the same file in two places, and subtitles beside one of them", ({"sound": [NAMELESS], "subs": [""]}, {"sound": [NAMELESS], "subs": ["", "Arabic"]}), "both", ["best", "stays"], "", "+subtitles"),
            ("one more track than the other one has", (LARGE, {"sound": [ENGLISH, NAMELESS]}), "doubt", ["best", "doubt"]),
            ("as many tracks, and one of them has no name", ({**LARGE, "sound": [ENGLISH, FRENCH]}, {"sound": [ENGLISH, NAMELESS]}), "doubt", ["best", "doubt"], "", "?unnamed_sound"),
            ("subtitles without a language beside others", (LARGE, {"subs": ["English", ""]}), "doubt", ["best", "doubt"], "", "?unnamed_subtitles"),
            ("and the other one has such as well", ({**LARGE, "subs": ["English", ""]}, {"subs": ["English", ""]}), "doubt", ["best", "doubt"], "", "?unnamed_subtitles"),
            ("the original, beside one that may have it", ({**LARGE, "sound": [NAMELESS]}, {}), "both", ["stays", "best"], "-language_unsure", "+original"),
            ("no sound at all was told", ({**LARGE, "sound": [NAMELESS]}, {"sound": []}), "doubt", ["best", "doubt"]),
            ("nobody looked into it yet", ({}, {**SMALL, "told": False}), "doubt", ["doubt", "doubt"])))
        nowhere = {**FILM, "language": ""}
        self.table((("nobody knows the original, and both speak the same", ({}, SMALL), "one", ["best", "extra"]), ("and they speak differently", ({}, {**SMALL, "sound": [RUSSIAN]}), "both", ["best", "stays"], "+more_sound", "+more_sound"), ("and one does not say what", ({}, {**SMALL, "sound": [NAMELESS]}), "doubt", ["best", "doubt"], "", "?sound_unsure")), nowhere)
        self.assertEqual(self.judge({}, {**SMALL, "sound": [NAMELESS]}, about=nowhere)[0]["why"], [{"code": "sound_unsure"}])   # no sentence has a hole where the language should be

    def test_languages_that_go_by_the_name_of_another_one(self):
        """Cantonese is no dub that can be done without where the other one speaks Mandarin, and the same the other way round."""
        about, here = {**FILM, "language": "Chinese"}, lambda name: [[name, "ac3", 6, False]]   # noqa: E731
        self.assertEqual([copies.tongue(s) for s in ({"languageCode": "yue"}, {"languageTag": "yue-HK"}, {"languageCode": "chi", "title": "Cantonese 5.1"}, {"languageCode": "zho", "title": "\u7ca4\u8bed"}, {"languageCode": "chi", "title": "Mandarin"}, {"languageTag": "zh-Hant"}, {"languageCode": "nan"}, {"languageCode": "bos"}, {"languageTag": "pt-BR"}, {"languageCode": "und", "title": "Cantonese"})],
                         ["Cantonese", "Cantonese", "Cantonese", "Cantonese", "Chinese", "Chinese", "Min Nan Chinese", "Bosnian", "Portuguese", ""])
        self.table((
            ("Cantonese beside Mandarin", ({**LARGE, "sound": here("Chinese")}, {"sound": here("Cantonese")}), "both", ["best", "stays"], "", "+more_sound"),
            ("Mandarin beside Cantonese", ({**LARGE, "sound": here("Cantonese")}, {"sound": here("Chinese")}), "both", ["stays", "best"], "+more_sound -lacks_sound", "+original"),
            ("both of them have both", ({**LARGE, "sound": here("Chinese") + here("Cantonese")}, {"sound": here("Cantonese") + here("Chinese")}), "one", ["best", "extra"])), about)
        for name, language, wished in (("Cantonese", "Chinese", None), ("Chinese", "Chinese", True), ("Cantonese", "English", False), ("Bosnian", "English", False), ("", "English", None), ("qad", "English", None)):
            self.assertIs(copies.speaks(made(1, sound=here(name)), language), wished, (name, language))
        less = lambda sound, other: {w["code"]: w.get("languages") for w in self.judge({**LARGE, "sound": sound}, {"sound": other}, about=about)[0]["rows"][0]["why"] if w["good"] is False}   # noqa: E731
        self.assertEqual(less(here("Cantonese"), here("Chinese")), {"lacks_sound": ["Chinese"]})   # it does say what it speaks
        self.assertEqual(less(here("Cantonese"), here("Chinese") + [FRENCH]), {"lacks_sound": ["Chinese", "French"]})
        self.assertEqual(less(here(""), here("Chinese")), {"language_unsure": None})

    def test_who_talks_about_a_film(self):
        """In whatever language that is written, and no track that is called otherwise."""
        for title, talk in (("Commentary with the director", 1), ("Kommentar", 1), ("Audiokommentar", 1), ("Commentaire audio", 1), ("Comentario del director", 1), ("Commento", 1), ("Komentarz", 1), ("\u041a\u043e\u043c\u043c\u0435\u043d\u0442\u0430\u0440\u0438\u0438", 1), ("\u30b3\u30e1\u30f3\u30bf\u30ea\u30fc", 1), ("Isolated Score", 1),
                            ("Audio Description", 2), ("Audiodeskription", 2), ("H\u00f6rfilmfassung", 2), ("Descriptive Video Service", 2), ("English for the visually impaired", 2), ("Surround 5.1", 0), ("DTS-HD MA 7.1", 0), ("Original", 0)):
            found = copies.versions(voyage(FIRST))[0]
            copies.detailed(found, {"Media": [{"id": 1, "Part": [{"Stream": [{"streamType": 1}, {"streamType": 2, "languageCode": "eng", "codec": "ac3", "channels": 6, "title": title}]}]}]})
            self.assertEqual((found["talk"], found["described"], len(found["sound"])), (talk == 1, talk == 2, not talk), title)

    def test_the_parts_of_one_version(self):
        """Only what each of them has is said of the whole, and that they differ is said as well."""
        picture = {"streamType": 1, "bitrate": 2000, "colorTrc": "smpte2084"}

        def told(*parts):
            found = copies.versions(voyage(FIRST))[0]
            copies.detailed(found, {"Media": [{"id": 1, "Part": [{"exists": True, "Stream": [{**picture, **more}, *({"streamType": 2, "codec": "ac3", "channels": n, "languageCode": s} for s, n in sound), *({"streamType": 3, "languageCode": s} for s in subs)]} if sound is not None else {"exists": True} for more, sound, subs in parts]}]})
            return [found[k] for k in ("told", "uneven", "hdr", "rate", "sound", "subs")]
        good = ({}, [("eng", 6), ("fre", 2)], ["eng", "ara"])
        self.assertEqual(told(good), [True, False, ["hdr10"], 2_000_000, [ENGLISH, ["French", "ac3", 2, False]], ["English", "Arabic"]])
        self.assertEqual(told(good, good), told(good))
        self.assertEqual(told(good, ({}, [("rus", 6)], ["eng"])), [True, True, ["hdr10"], 2_000_000, [], ["English"]])
        self.assertEqual(told(good, ({"colorTrc": "bt709", "bitrate": 900}, [("fre", 6), ("eng", 2)], ["ara", "eng"])), [True, True, [], 900_000, [["English", "ac3", 2, False], ["French", "ac3", 2, False]], ["English", "Arabic"]])
        self.assertEqual(told(good, ({}, None, []))[0], False)   # one of them was not looked into

    def test_the_best_track_is_one_that_exists(self):
        """Each track is held against those in its own language, and not two of them together against one."""
        flat, wide, both = ["English", "flac", 2, True], ["English", "ac3", 6, False], ["English", "truehd", 6, True]
        self.table((
            ("without loss in two channels, and a lossy one in six", ({**LARGE, "sound": [both]}, {"sound": [flat, wide]}), "one", ["best", "extra"], "", "-poorer_sound"),
            ("two tracks are not one that has the good of both", ({**LARGE, "sound": [flat, wide]}, {"sound": [both]}), "both", ["best", "stays"], "", "+better_sound"),
            ("one without loss beside one with more channels", ({**LARGE, "sound": [wide]}, {"sound": [flat]}), "both", ["best", "stays"], "", "+better_sound"),
            ("a dub that is better than that of the other one", ({**LARGE, "sound": [["Japanese", "aac", 2, False], ["English", "aac", 2, False]]}, {"sound": [["Japanese", "aac", 2, False], ["English", "truehd", 8, True]]}), "both", ["best", "stays"], "-poorer_sound", "+better_sound")), {**FILM, "language": "Japanese"})
        found = self.judge({**LARGE, "sound": [flat, wide]}, {"sound": [both]})[0]
        self.assertEqual(next({k: w[k] for k in ("has", "other")} for w in found["rows"][1]["why"] if w["code"] == "better_sound"), {"has": "TrueHD 5.1", "other": "FLAC 2.0"})
        self.assertEqual([copies.heard({"sound": some}, "English") for some in ([flat, wide], [["French", "truehd", 8, True], wide], [["", "pcm_s16le", 2, True]], [])], ["FLAC 2.0", "AC3 5.1", "PCM 2.0", ""])

    def test_the_data_of_the_picture(self):
        """That of the sound is none of it: three tracks without loss make no better picture."""
        size, loud = lambda rate: round(rate * 1e6 * 6600 / 8), ["English", "truehd", 6, True]   # noqa: E731
        full, lean = {"size": size(22), "sound": [loud] * 3}, {"size": size(18), "sound": [loud]}
        self.table((
            ("as Plex tells it", ({**full, "rate": 10_000_000}, {**lean, "rate": 14_000_000}), "one", ["extra", "best"], "-thinner", "+denser"),
            ("nobody told it, and the sound is another one", (full, lean), "doubt", ["doubt", "best"], "?data_unsure"),
            ("nobody told it of one of them, and the other one has more with any sound", ({**full, "rate": 10_000_000}, lean), "one", ["extra", "best"]),
            ("nobody told it, and the sound is the same", ({"size": size(22)}, {"size": size(18)}), "one", ["best", "extra"], "+denser", "-thinner"),
            ("so much more that the sound cannot be all of it", ({"size": size(40), "sound": [loud]}, {"size": size(8)}), "one", ["best", "extra"], "+denser", "-thinner -poorer_sound")))
        why = self.judge({**full, "rate": 10_000_000}, {**lean, "rate": 14_000_000})[0]["rows"][0]["why"]
        self.assertIn({"code": "thinner", "good": False, "has": {"codec": "H.264", "rate": 10.0, "whole": False}, "other": {"codec": "H.264", "rate": 14.0, "whole": False}}, why)
        self.assertEqual([copies.data(made(1, **more)) for more in ({"size": size(18)}, {"rate": 5_000_000, "video": "hevc"}, {"seconds": 0})], [{"codec": "H.264", "rate": 18.0, "whole": True}, {"codec": "HEVC", "rate": 5.0, "whole": False}, {"codec": "H.264", "rate": 0, "whole": True}])

    def test_which_one_is_the_best(self):
        """More colours do not make up for a picture with a fraction of the data, and an episode is wished for in 1080p."""
        web, disc = {**LARGE, "size": 15 * GB, "hdr": ["dv", "hdr10"]}, {**LARGE, "size": 60 * GB}
        self.table((("a disc beside a small one with more colours", (web, disc), "both", ["stays", "best"], "+hdr -thinner", "+denser -no_hdr"), ("and beside one with nearly as much", ({**web, "size": 35 * GB}, disc), "both", ["best", "stays"])))

    def test_a_file_that_is_another_one_by_now(self):
        """What Plex told is about the one that was there before, so none of them is superfluous, neither this one nor the other."""
        other = {"there": None, "other": True, "spot": "", "names": 0}
        for changes in (({}, {**SMALL, **other}), ({**SMALL, **other}, {}), (other, SMALL), (LARGE, {}, {**SMALL, **other})):
            found, marks, _ = self.judge(*changes)
            self.assertEqual((found["verdict"], found["advice"], [w["code"] for w in found["why"]], set(marks)), ("doubt", "wait", ["other_file"], {"doubt"}))

    def test_which_one_the_server_knows(self):
        """It stays unless the other one is the better one beyond doubt."""
        known = {**SMALL, "known": True, "file": 30}
        self.table((
            ("the other one is better in all", ({}, known), "one", ["best", "extra"]),
            ("the other one is a little better", ({}, {"size": 7 * GB, "known": True}), "doubt", ["best", "doubt"]),
            ("the other one is as good", ({}, {"size": 7 * GB + 600 * MB, "known": True}), "one", ["extra", "best"], "-equal"),
            ("nobody can tell whether the other one is in the original language", ({"sound": [NAMELESS]}, {**known, "sound": [NAMELESS]}), "doubt", ["best", "doubt"]),
            ("its name does not say that it is this film", ({"name": "00001", "folder": "stream", "known": False}, known), "doubt", ["doubt", "doubt"]),
            ("nobody knows which one it knows", ({}, {"size": 7 * GB, "known": None}), "doubt", ["best", "doubt"]),
            ("it knows the good one", ({"known": True}, {"size": 7 * GB + 600 * MB}), "one", ["best", "extra"])))
        self.assertEqual(self.judge({}, {**known, "known": None})[0]["verdict"], "one")

    def test_two_codecs(self):
        """How far the data of a newer codec goes nobody knows exactly, so only what is true for every guess is said."""
        self.table((
            ("far less", ({}, {"size": 2 * GB, "video": "hevc"}), "one", ["best", "extra"], "+denser", "-thinner"),
            ("a little less", ({}, {"size": 5 * GB + 400 * MB, "video": "hevc"}), "doubt", ["doubt", "best"]),
            ("as much", ({}, {"video": "hevc"}), "one", ["extra", "best"], "-thinner", "+denser"),
            ("the same codec is compared by its data", ({"video": "hevc"}, {"video": "hevc", "size": 7 * GB}), "one", ["best", "extra"], "", "-thinner")))

    def test_another_cut(self):
        self.table((
            ("the name says so", ({}, {**SMALL, "name": "Great.Voyage.2010.Extended.720p-GRP"}), "both", ["best", "stays"], "", "+edition"),
            ("both names say so", ({"name": "Great.Voyage.2010.EXTENDED.1080p-GRP"}, {**SMALL, "name": "Great.Voyage.2010.Extended.720p-GRP"}), "one", ["best", "extra"]),
            ("in two letters", ({"name": "Great.Voyage.2010.Directors.Cut.1080p-GRP"}, {**SMALL, "name": "Great.Voyage.2010.DC.720p-GRP"}), "one", ["best", "extra"]),
            ("one that nobody here has heard of", ({}, {**SMALL, "name": "Great.Voyage.2010.Rogue.Cut.720p-GRP"}), "both", ["best", "stays"], "", "+edition"),
            ("a picture with depth is another one", ({}, {**LARGE, "name": "Great.Voyage.2010.3D.SBS-GRP"}), "both", ["stays", "best"], "+edition", "+edition")))
        about = {**FILM, "titles": ["The Final Cut"], "year": 2004}
        self.table((("a word of the title is no cut", ({"name": "The.Final.Cut.2004.1080p-GRP"}, {**SMALL, "name": "Cut.720p", "folder": "The Final Cut (2004)"}), "one", ["best", "extra"]),), about)

    def test_films_that_plex_took_for_one(self):
        """Whatever the pictures are: as long as one may be another film nothing is superfluous, and the advice is to split them."""
        for what, other, code in (("another year", {"name": "Great.Voyage.1988.720p-GRP"}, "other_year"), ("another title", {"name": "Great.Voyage.Home.2010.720p-GRP"}, "other_title"), ("the second part", {"name": "Great.Voyage.2.2010.720p-GRP"}, "other_title")):
            found, marks, _ = self.judge({}, {**SMALL, **other})
            self.assertEqual((found["verdict"], [w["code"] for w in found["why"]], found["advice"], marks, found["frees"]), ("doubt", [code], "split", ["doubt", "doubt"], 0), what)
        self.table((
            ("a year beside it", ({}, {**SMALL, "name": "Great.Voyage.2011.720p-GRP"}), "one", ["best", "extra"]),
            ("an article", ({}, {**SMALL, "name": "The.Great.Voyage.2010.720p-GRP"}), "one", ["best", "extra"]),
            ("a word about the cut in both", ({"name": "Great.Voyage.Remastered.2010.1080p-GRP"}, {**SMALL}), "one", ["best", "extra"]),
            ("only the folder says it", ({}, {**SMALL, "name": "film"}), "one", ["best", "extra"]),
            ("a short name that a group made up", ({}, {**SMALL, "name": "grp-greatvoyage"}), "one", ["best", "extra"]),
            ("the same without a year", ({}, {**SMALL, "name": "Great Voyage 720p"}), "one", ["best", "extra"]),
            ("the second part in the folder of the first, without a year", ({}, {**SMALL, "name": "Great Voyage 2 720p"}), "doubt", ["doubt", "doubt"]),
            ("another film in this folder, without a year", ({}, {**SMALL, "name": "Night.Fear.German.DL.720p-GRP"}), "doubt", ["doubt", "doubt"]),
            ("nothing says it", ({}, {**SMALL, "name": "00001", "folder": "stream"}), "doubt", ["doubt", "doubt"]),
            ("nothing says it, but the server knows it", ({}, {**SMALL, "name": "00001", "folder": "stream", "known": True}), "one", ["best", "extra"])))
        strange = {"name": "Die.Grosse.Reise.2010.1080p-GRP", "folder": "Die grosse Reise (2010)"}
        self.assertEqual(self.judge(strange, {**SMALL, **strange})[0]["verdict"], "one")   # both are called the same, in a language that nobody here knows
        self.assertEqual(self.judge(strange, SMALL)[0]["verdict"], "doubt")
        self.assertEqual(self.judge(strange, SMALL, about={**FILM, "titles": ["Great Voyage", "Die grosse Reise"]})[0]["verdict"], "one")
        self.assertEqual(self.judge({"name": "Great.Voyage.1990.1080p-GRP"}, {**SMALL, "name": "Great.Voyage.2010.720p-GRP"}, about={**FILM, "year": 0})[0]["why"][0]["code"], "other_year")

    def test_two_names_of_one_file(self):
        """Nothing is freed then, and neither is superfluous. What nobody can see is not claimed."""
        one = {"spot": "1:7", "since": 5}
        self.table((
            ("one place on the disk", (one, {**one, "name": "x"}), "same", ["best", "same"], "", "?same"),
            ("the same size, and nobody saw them", ({"spot": "", "since": 0}, {"spot": "", "since": 0}), "doubt", ["doubt", "doubt"]),
            ("the same size, and nobody saw one of them", ({}, {"spot": "", "since": 0}), "doubt", ["doubt", "doubt"]),
            ("the same size on one disk, in two places", ({"spot": "1:7"}, {"spot": "1:8"}), "one", ["best", "extra"]),
            ("two disks, and it changed at the same moment: it may be one share", ({"spot": "1:7", "since": 5}, {"spot": "2:7", "since": 5}), "doubt", ["doubt", "doubt"]),
            ("two disks and two moments", ({"spot": "1:7", "since": 5}, {"spot": "2:7", "since": 500}), "one", ["best", "extra"]),
            ("another size, and nobody saw them", ({"spot": "", "since": 0}, {**SMALL, "spot": "", "since": 0}), "one", ["best", "extra"]),
            ("one file twice beside a better one", (LARGE, one, one), "one", ["best", "extra", "same"])))
        self.assertEqual(self.judge(one, {**one, "guarded": True})[0]["rows"][0]["guarded"], True)   # it is, by whichever of its names
        found, marks, _ = self.judge(LARGE, one, {**one, "guarded": True, "known": None})
        self.assertEqual((found["verdict"], sorted(marks)), ("both", ["best", "same", "stays"]))
        for more, code in (({"subs": ["English", "Arabic"]}, "+subtitles"), ({"name": "Great.Voyage.2010.Extended.1080p-GRP"}, "+edition")):   # what only one of its names says is true of the file
            for names in ((one, {**one, **more}), ({**one, **more}, one)):
                found, marks, said = self.judge(LARGE, *names)
                self.assertEqual((found["verdict"], sorted(marks)), ("both", ["best", "same", "stays"]))
                self.assertIn(code, said[marks.index("stays")])
        one = {**SMALL, "spot": "1:7", "names": 2}
        self.assertEqual([self.judge({}, {**one, "real": "/a/x.mkv"}, {**one, "real": other})[0]["frees"] for other in ("/b/x.mkv", "/a/x.mkv")], [2 * GB, 0])   # one way to it through two folders is one name, and then another one is somewhere else

    def test_what_would_be_free(self):
        for what, more, frees, unknown in (("nothing else has it", {}, 2 * GB, 0), ("a torrent has it", {"held": True}, 0, 0), ("nobody knows whether one has", {"held": None}, 0, 1), ("it has another name somewhere", {"names": 2}, 0, 0), ("nobody saw how many names it has", {"names": 0, "spot": ""}, 0, 1), ("nobody saw it, and a torrent has it", {"names": 0, "held": True}, 0, 0)):
            found = self.judge({}, {**SMALL, **more})[0]
            self.assertEqual((found["verdict"], found["frees"], found["unknown"]), ("one", frees, unknown), what)
        one = {**SMALL, "spot": "1:7", "names": 2}
        found, marks, said = self.judge({}, one, one)
        self.assertEqual((found["frees"], marks), (2 * GB, ["best", "extra", "same"]))   # both names are here, and with both the file goes
        self.assertIn("?both_names", said[1])   # which is said, since without one of them nothing does
        self.assertEqual([v["beside"] for v in found["rows"]], [None, 0, None])
        self.assertEqual([v["beside"] for v in self.judge(SMALL, {"sound": [RUSSIAN], "width": 3840, "height": 1600}, {})[0]["rows"]], [2, None, None])   # of three it is not always the best one that has it all
        self.assertEqual(self.judge({}, {**one, "names": 3}, {**one, "names": 3})[0]["frees"], 0)

    def test_episodes(self):
        """1080p at a moderate size is what is wished for, so neither of these two is offered."""
        two = {"name": "A.Show.S01E02-E03.1080p-GRP", "seconds": 6000, "size": 6 * GB}
        self.table((
            ("a smaller picture", ({}, {"size": 900 * MB, "width": 1280, "height": 720}), "one", ["best", "extra"]),
            ("4K beside 1080p", ({**LARGE, "size": 9 * GB}, {}), "both", ["stays", "best"], "+sharper -larger", "+slim"),
            ("4K that is smaller than 1080p", ({**LARGE, "size": 5 * GB}, {"size": 11 * GB}), "both", ["stays", "best"], "+sharper", "+wished"),
            ("4K beside 1080p in another language", (LARGE, {"sound": [RUSSIAN]}), "both", ["best", "stays"], "+original"),
            ("1080p of twice the size", ({"size": 9 * GB}, {}), "both", ["best", "stays"], "+denser -larger", "+slim"),
            ("1080p of nearly the same size", ({"size": 5 * GB}, {}), "one", ["best", "extra"]),
            ("two episodes in one file", (two, {}), "both", ["best", "stays"], "+several", "+alone -fewer"),
            ("two files with two episodes each, which are not the same", ({"name": "A.Show.S01E01-E02.1080p-GRP", "seconds": 6000, "size": 6 * GB}, {**two, "width": 1280, "height": 720, "size": 2 * GB}), "both", ["best", "stays"], "+several", "+several -fewer -lower"),
            ("two files with the same two", (two, {**two, "width": 1280, "height": 720, "size": 2 * GB}), "one", ["best", "extra"]),
            ("only Plex knows that there is another one in it", ({"holds": [[1, 2]]}, {"holds": [[1, 2], [1, 3]], "width": 1280, "height": 720, "size": GB}), "both", ["best", "stays"], "", "+several"),
            ("the folder of the season says nothing of the film", ({}, {"size": 900 * MB, "width": 1280, "name": "S01E02"}), "one", ["best", "extra"]),
            ("another way to write it", ({}, {"size": 900 * MB, "width": 1280, "name": "a show - 1x02 - a title"}), "one", ["best", "extra"]),
            ("the address of a site before it", ({}, {"size": 900 * MB, "width": 1280, "name": "www.Site.org    -    A.Show.S01E02.720p-GRP"}), "one", ["best", "extra"]),
            ("what a server left of such an address", ({}, {"size": 900 * MB, "width": 1280, "name": "www Site org A Show S01E02 720p"}), "one", ["best", "extra"]),
            ("as some in Spain count", ({}, {"size": 900 * MB, "width": 1280, "name": "A Show [HDTV 720p][Cap.102]"}), "one", ["best", "extra"]),
            ("no number in the name", ({}, {"size": 900 * MB, "name": "episode"}), "doubt", ["doubt", "doubt"])), PART)
        why = self.judge(two, {}, about=PART)[0]["rows"]
        self.assertEqual([next(w["episodes"] for w in v["why"] if "episodes" in w) for v in why], [["S01E03"], ["S01E02"]])
        for name, code in (("A.Show.S01E03.720p-GRP", "other_episode"), ("A.Show.S02E02.720p-GRP", "other_episode"), ("Another.Show.S01E02.720p-GRP", "other_title")):
            found = self.judge({}, {"name": name, "size": 900 * MB}, about=PART)[0]
            self.assertEqual((found["verdict"], found["advice"], found["why"][0]["code"]), ("doubt", "split", code))
        self.assertEqual(self.judge({}, {"seconds": 1500, "size": GB}, about=PART)[0]["why"], [{"code": "lengths", "minutes": 25}])   # one length for the whole series proves nothing about this episode
        self.assertEqual([copies.episodes_in(n) for n in ("A Show [HDTV 720p][Cap.314]", "A Show [Cap.1002_1003]", "A Show Cap 1080p", "Nightcap 314")], [(3, {14}), (10, {2, 3}), None, None])   # as some in Spain count
        self.assertEqual([copies.episodes_in(n) for n in ("A.Show.S01E02E03", "a s01e02-e04 x", "A S01E02-04", "1x02", "A.Show.S01E02-720p", "a 2x1080", "nothing")], [(1, {2, 3}), (1, {2, 3, 4}), (1, {2, 3, 4}), (1, {2}), (1, {2}), None, None])

    def test_the_server_has_another_file_by_now(self):
        found, marks, _ = self.judge({}, SMALL, about={**FILM, "changed": True})
        self.assertEqual((found["verdict"], found["advice"], marks), ("doubt", "wait", ["doubt", "doubt"]))

    def test_every_reason_has_its_words(self):
        table = store.read_json(os.path.join(os.path.dirname(copies.__file__), "i18n", "en.json"), {})
        with open(copies.__file__, encoding="utf-8") as f:
            source = f.read()
        sure, maybe = (set(re.findall(pattern, source)) for pattern in (r'sure\["([a-z_]+)"\] = ', r'maybe\["([a-z_]+)"\] = '))
        maybe |= {"codec_unsure", "data_unsure", "server_knows", "server_unsure"}
        self.assertEqual(set(table["copy_why"]), sure | maybe | set(copies.LESS.values()) | {"language_unsure", "equal", "same", "held", "linked", "both_names", "veiled_keeps"})
        self.assertEqual(set(table["copy_doubt"]), maybe | set(re.findall(r'doubts\["([a-z_]+)"\]', source)) | {"no_length", "untold", "changed"})
        self.assertEqual((set(table["copy_verdict"]), set(table["twice_list"]), set(table["copy_mark"]), set(table["copy_advice"]), set(table["copy_cut"])), (set(copies.VERDICTS), {"open", "decided", *copies.VERDICTS}, {"best", "stays", "extra", "same", "doubt"}, {"split", "compare", "wait", "look"}, set(copies.CUTS)))
        self.assertEqual(copies.LESS.keys() - sure, set())

    def test_what_is_better_in_which(self):
        found = self.judge({**LARGE, "sound": [RUSSIAN], "hdr": ["hdr10"]}, {"subs": ["English", "Arabic"]})[0]
        rows = {v["n"]: v for v in found["rows"]}
        self.assertEqual({k: [found["rows"][n]["n"] for n in some] for k, some in found["better"].items()}, {"picture": [0], "hdr": [0], "data": [0], "language": [1], "subtitles": [1]})
        self.assertEqual(len(rows), 2)
        self.assertEqual(self.judge({}, {})[0]["better"], {})
        for what, a, b, data in (("the larger number that is shown", {**LARGE, "rate": 11_700_000}, {"size": 40 * GB, "rate": 32_500_000}, [1]), ("two codecs", {**LARGE, "video": "hevc"}, {}, None), ("nearly the same", {"size": 8 * GB}, {"size": 7 * GB + 600 * MB}, None), ("one with the sound and one without", {"rate": 9_000_000}, {}, None)):
            self.assertEqual(self.judge(a, b)[0]["better"].get("data"), data, what)
        for what, a, b, better in (("a longer one than it should be", {}, {"seconds": 7300}, {"full": [0]}), ("both are as it should be", {}, {"seconds": 6500}, {}), ("none is", {"seconds": 5000}, {"seconds": 3000}, {"length": [0]})):
            self.assertEqual({k: v for k, v in self.judge(a, b)[0]["better"].items() if k in ("length", "full")}, better, what)
        self.assertEqual(set(self.judge({**LARGE, "sound": [RUSSIAN], "hdr": ["hdr10"], "subs": []}, {"seconds": 7300, "sound": [["English", "flac", 2, True]]})[0]["better"]) - set(store.read_json(os.path.join(os.path.dirname(copies.__file__), "i18n", "en.json"), {})["copy_gains"]), set())

    def test_every_pair_from_both_sides(self):
        """Whatever two or three of them are: one always stays that is there, and for each that is superfluous one that stays has
        its language or is the very same file, its length and its picture, and none of them is guarded or was not looked into."""
        changes = [{}, SMALL, LARGE, {"sound": [RUSSIAN]}, {"sound": [NAMELESS]}, {"guarded": True}, {"guarded": None}, {"seconds": 3300}, {"known": True}, {"known": None}, {"damaged": True}, {"there": None}, {"told": False}, {"subs": []}, {"video": "hevc", "size": 5 * GB}, {"held": None}, {"name": "Great.Voyage.2.2010-GRP"}]
        both = [{**a, **b} for a in changes for b in (changes[0], SMALL, LARGE)]
        for a in both:
            for b in both:
                found, marks, _ = self.judge(a, b, {"size": 7 * GB, "sound": [ENGLISH]})
                left = [v for v in found["rows"] if v["mark"] not in ("extra", "same")]
                self.assertTrue(left)
                for v in (v for v in found["rows"] if v["mark"] == "extra"):
                    self.assertTrue(v["guarded"] is False and v["told"] and found["verdict"] == "one" and not found["why"])
                    self.assertTrue(any(o["there"] and (o["sound"] == [ENGLISH] or v["sound"] == [RUSSIAN] == o["sound"] or o["sound"] == v["sound"] and o["size"] == v["size"]) and o["seconds"] >= v["seconds"] and not (o["damaged"] and not v["damaged"]) and copies.lines(o) >= copies.lines(v) for o in left), (a, b))
                    self.assertTrue(v["known"] is False or any(o["sound"] == [ENGLISH] and (copies.lines(o) > copies.lines(v) or o["size"] > 1.2 * v["size"] or v["damaged"] or v["seconds"] < 6000 or o["video"] == "hevc" or v["sound"] == [RUSSIAN]) for o in left), (a, b))
                self.assertEqual(sum(v["frees"] or 0 for v in found["rows"]), found["frees"])


def voyage(*media, number=101, **more):
    return titled(number, "Great Voyage", 2010, *media, tmdb=1003, **more)


def episode(*media, number=301, show="A Show", season=1, n=2, **more):
    return titled(number, "The Second", 2020, *media, grandparentTitle=show, grandparentRatingKey="300", parentIndex=season, index=n, **more)


FIRST = copied(1, "/data/films/Great Voyage/film.mkv", 80 * GB, width=3840, height=1600)   # the one that Radarr knows
SECOND = copied(2, "/data/films/Great Voyage/Great.Voyage.2010.720p-GRP.mkv", 3 * GB, width=1280, height=536)
PLAYED = copied(3, "/data/series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv", 3 * GB, 50, height=1080)
PLAYED_TOO = copied(4, "/data/series/A Show/Season 1/A.Show.S01E02.720p-GRP.mkv", 900 * MB, 50, width=1280, height=720)


def left(book):
    """Of how many nobody told yet what is in them."""
    return sum(not all(v["told"] for v in g["versions"]) for g in book["groups"])


class Plexed:
    """What both groups of tests below share: a Plex that somebody made up."""

    def plex(self):
        self.rest = apps.House()
        server, self.door = apps.start(self.rest)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.rest.shelves, self.rest.machine = [{"key": "3", "title": "Series", "type": "show"}, {"key": "4", "title": "Songs", "type": "artist"}, apps.HOME_VIDEOS], "0123456789abcdef0123"
        self.rest.movies, self.rest.episodes = [voyage(FIRST, SECOND), titled(102, "Night Fear", 2015, copied(5, "/data/films/Night Fear/film.mkv"), tmdb=1005)], [episode(PLAYED, PLAYED_TOO), episode(copied(6, "/data/series/A Show/Season 1/A.Show.S01E03.mkv", GB, 50), number=302, n=3)]
        self.desk.set_server("plex", f"{self.door}/plex", apps.KEYS["plex"], films=["1"], more=["3", "4"])

    def seek(self):
        """The library is read as the program of its own reads it."""
        env = self.desk.surroundings(("radarr", "sonarr", "plex"))
        look.run(self.shelf.path, env, self.lines.append)
        return store.read_json(self.desk.copies.path, {})

    def questions(self, start="/library/"):
        return [a[2] for a in self.rest.asked if a[0] == "plex" and a[2].startswith(start)]


class Reading(Plexed, unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.place, self.lines = place.name.replace("\\", "/"), []
        self.house, self.desk = library.House(), Desk(f"{self.place}/desk")
        self.shelf = self.desk.shelf
        server, url = library.start(self.house)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for name in ("radarr", "sonarr"):
            self.desk.set_server(name, url, library.KEY)
        self.plex()

    def test_what_is_read(self):
        """Every film is in the one answer that was asked for before, the episodes cost one question for each library of series,
        and only what has more than one version is looked at closely and kept."""
        book = self.seek()
        self.assertEqual(sorted(self.questions()), ["/library/metadata/101", "/library/metadata/301", "/library/sections", "/library/sections/1/all", "/library/sections/3/all"])   # the music and the other videos are never read
        self.assertEqual([(g["section"], g["library"], g["plex"], g["of"], g["title"], g["year"], g["season"], g["episode"], g["language"], g["min"], len(g["versions"])) for g in book["groups"]],
                         [("films", "1", "101", 3, "Great Voyage", 2010, None, None, "English", 110, 2), ("series", "3", "301", 3, "A Show", 2020, 1, 2, "English", 0, 2)])
        first, second = book["groups"][0]["versions"]
        self.assertEqual((first["known"], first["file"], first["width"], first["sound"], first["subs"], first["told"], first["there"]), (True, 30, 3840, [["English", "ac3", 6, False]], ["English"], True, True))
        self.assertEqual((second["known"], second["file"], second["size"], second["seconds"]), (False, 0, 3 * GB, 6600))
        self.assertEqual([v["known"] for v in book["groups"][1]["versions"]], [None, None])   # Sonarr tells no path of its file here, so nobody knows which one it has
        self.assertEqual((book["machine"], left(book), book["lacks"]), ("0123456789abcdef0123", 0, []))
        text = json.dumps(book) + json.dumps(store.read_json(self.shelf.path, {})) + "".join(self.lines)
        for key in (library.KEY, apps.KEYS["plex"], "Night Fear/film"):
            self.assertNotIn(key, json.dumps(book))
        self.assertNotIn(apps.KEYS["plex"], text)
        self.assertNotIn("copies", store.read_json(self.shelf.path, {}))

    def test_nothing_is_read_that_was_not_chosen(self):
        self.desk.set_server("plex", f"{self.door}/plex", apps.KEYS["plex"], films=["1"], more=["4"])
        self.assertEqual([g["section"] for g in self.seek()["groups"]], ["films"])
        self.assertNotIn("/library/sections/3/all", self.questions())
        self.desk.set_server("plex", "", "")
        os.remove(self.desk.copies.path)
        look.run(self.shelf.path, self.desk.surroundings(("radarr", "sonarr", "plex")), self.lines.append)
        self.assertFalse(os.path.exists(self.desk.copies.path))

    def test_the_file_of_sonarr(self):
        self.house.files["episodefile"][77].update(path="/series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv")
        group = self.seek()["groups"][1]
        self.assertEqual((group["of"], group["language"], [(v["known"], v["file"]) for v in group["versions"]]), (3, "English", [(True, 77), (False, 0)]))

    def test_which_file_the_server_has(self):
        """By the last folder, the name and the size. Two that look alike by these are not told apart."""
        twin = copied(7, "/more/films/Great Voyage/film.mkv", 80 * GB, width=3840, height=1600)
        for media, wished in (((FIRST, twin), [None, None]), ((FIRST, {**SECOND, "Part": [{**SECOND["Part"][0], "file": "C:\\films\\Great Voyage\\x.mkv"}]}), [True, False]), ((copied(1, "/data/films/Great Voyage/film.mkv", 79 * GB), SECOND), [None, None]), ((copied(1, "/data/films/Elsewhere/film.mkv", 80 * GB), SECOND), [None, None])):
            self.rest.movies[0] = voyage(*media)
            self.assertEqual([v["known"] for v in self.seek()["groups"][0]["versions"]], wished)
        self.house.films[3].update(hasFile=False)
        self.assertEqual([v["known"] for v in self.seek()["groups"][0]["versions"]], [False, False])   # it says itself that it has none

    def test_which_of_two_that_are_called_alike_the_server_has(self):
        """One that lies at the very place the server tells is the one. That says something only where both call the places alike,
        and that is known from the others."""
        twin = copied(8, "/old/series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv", 3 * GB, 50, height=1080)
        file, self.rest.episodes = self.house.files["episodefile"], [episode(PLAYED, twin)]
        file[77].update(path="/data/series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv")
        self.assertEqual([v["known"] for v in self.seek()["groups"][1]["versions"]], [None, None])
        for place, wished in (("/data", [True, False]), ("/elsewhere", [None, None])):
            file[78] = {**copy.deepcopy(file[77]), "id": 78, "path": f"{place}/series/A Show/Season 1/A.Show.S01E03.1080p-GRP.mkv"}
            more = {**episode(copied(6, "/data/series/A Show/Season 1/A.Show.S01E03.1080p-GRP.mkv", 3 * GB, 50, height=1080), copied(7, "/data/series/A Show/Season 1/A.Show.S01E03.720p-GRP.mkv", GB, 50, width=1280, height=720)), "ratingKey": "302", "index": 3}
            self.rest.episodes = [episode(PLAYED, twin), more]
            shows = {g["episode"]: [v["known"] for v in g["versions"]] for g in self.seek()["groups"] if g["section"] == "series"}
            self.assertEqual(shows, {2: wished, 3: [True, False]}, place)

    def test_what_is_one_version(self):
        small = copied(8, "/data/films/Great Voyage/Plex Versions/Small/film.mp4", GB)
        halves = [copied(n, f"/data/films/Great Voyage/Great.Voyage.2010.CD{n}.avi", GB, 55, width=720, height=300) for n in (1, 2)]
        for media, sizes in (((FIRST, small), None), (halves, None), ((FIRST, *halves), [80 * GB, 2 * GB]), ((copied(1, ("/data/films/A/a.cd1.avi", "/data/films/A/a.cd2.avi"), GB), FIRST), [2 * GB, 80 * GB]),
                             ([copied(n, f"/data/{share}/A/a.cd{part}.avi", n * GB, 55) for n, (share, part) in enumerate((("x", 1), ("y", 1), ("y", 2), ("x", 2)), 1)], [5 * GB, 5 * GB])):   # two sets of two halves, one on each share
            self.rest.movies[0] = voyage(*media)
            found = [g for g in self.seek()["groups"] if g["section"] == "films"]
            self.assertEqual([v["size"] for v in found[0]["versions"]] if found else None, sizes)
        self.assertEqual(found[0]["versions"][0]["files"], [["/data/x/A/a.cd1.avi", GB], ["/data/x/A/a.cd2.avi", 4 * GB]])
        self.assertEqual(found[0]["versions"][0]["seconds"], 6600)
        for names, parts in ((("Voyage.Part.1", "Voyage.Part.2"), [2]), (("Voyage.Part.2", "Voyage.Part.3"), [1, 1]), (("Voyage.Part.1", "Voyage.Part.3"), [1, 1]), (("Voyage.DVD5", "Voyage.DVD9"), [1, 1]), (("Voyage.DVD9.CD1", "Voyage.DVD9.CD2"), [2]), (("Voyage.Part.II", "Voyage.Part.I"), [2]), (("Voyage.Part.1.CD1", "Voyage.Part.1.CD2", "Voyage.Part.2"), [2, 1])):   # a second and a third part are two films, and the kinds of a disc are no parts
            found = copies.versions(voyage(*(copied(n, f"/data/films/Great Voyage/{name}.mkv", GB) for n, name in enumerate(names))))
            self.assertEqual([len(v["files"]) for v in found], parts, names)
        self.assertEqual([path[-9:] for path, _ in copies.versions(voyage(*(copied(n, f"/data/A/a.cd{n}.avi", GB) for n in (3, 1, 2))))[0]["files"]], ["a.cd1.avi", "a.cd2.avi", "a.cd3.avi"])

    def test_what_its_page_tells(self):
        streams = lambda *s: {**SECOND, "Part": [{**SECOND["Part"][0], "Stream": [{"streamType": 1, "bitrate": 2500, "colorTrc": "smpte2084", "DOVIPresent": True, "DOVIBLCompatID": 1}, *s]}]}   # noqa: E731
        loud = {**FIRST, "videoFrameRate": "PAL", "Part": [{**FIRST["Part"][0], "Stream": [{"streamType": 1, "bitrate": 900_000}]}]}   # more than the whole file has, which cannot be
        self.rest.movies[0] = voyage(loud, streams({"streamType": 2, "codec": "dca", "profile": "ma", "channels": 8, "languageTag": "en"}, {"streamType": 2, "codec": "truehd", "channels": 8, "languageCode": "und"}, {"streamType": 2, "codec": "aac", "channels": 2, "languageCode": "eng", "title": "Commentary by nobody"},
                                                    {"streamType": 3, "languageCode": "ara"}, {"streamType": 3, "languageCode": "eng", "forced": True}, {"streamType": 3}))
        first, one = self.seek()["groups"][0]["versions"]
        self.assertEqual((one["rate"], one["talk"], one["forced"], first["rate"], first["frames"]), (2_500_000, 1, ["English"], 0, "pal"))
        self.assertEqual((one["hdr"], one["sound"], one["subs"]), (["dv", "hdr10"], [["English", "dca", 8, True], ["", "truehd", 8, True]], ["Arabic", ""]))   # who talks about a film is not its sound, and what is there for some signs is not its subtitles

    def test_plex_without_an_answer(self):
        """What was found before stays true, whatever fails; and the library is there without any of it."""
        before = self.seek()
        for start, status, body in (("/library/sections/1/all", 500, b"no"), ("/library/sections/1/all", 0, b""), ("/library/sections/1/all", 200, b"<html>"), ("/identity", 503, b"")):
            self.rest.fails = {("plex", start): (status, body)}
            self.assertEqual(self.seek(), before, (start, status))
            self.assertEqual(len(store.read_json(self.shelf.path, {})["films"]), 5)
        self.rest.fails = {("plex", "/library/sections/3/all"): (500, b"no")}
        book = self.seek()
        self.assertEqual(([g["section"] for g in book["groups"]], book["lacks"]), (["films"], ["series"]))
        self.rest.fails = {("plex", "/library/metadata/"): (500, b"no")}
        os.remove(self.desk.copies.path)
        book = self.seek()
        self.assertEqual((left(book), {v["told"] for g in book["groups"] for v in g["versions"]}, {v["there"] for g in book["groups"] for v in g["versions"]}), (2, {False}, {None}))
        self.rest.fails = {}
        self.seek()
        self.rest.fails = {("plex", "/library/metadata/"): (500, b"no")}
        book = self.seek()
        self.assertEqual((left(book), {v["told"] for g in book["groups"] for v in g["versions"]}), (0, {True}))   # of the same files it is still true

    def test_an_answer_of_another_shape(self):
        odd = [{"type": "movie", "Media": [{}, {}]}, {"type": "movie", "title": None, "ratingKey": None, "Media": [{"id": 1, "Part": [{"file": "/a/b.mkv"}]}, {"id": 2, "Part": [{"file": "/a/c.mkv", "size": None}]}]}, {"type": "movie", "Media": "x"}, {"type": "movie", "ratingKey": "1", "Media": [{"id": 1, "duration": "x", "Part": [{"file": "/a/b.mkv"}]}, {"id": 2, "Part": [{"file": 7}]}]}]
        self.rest.movies += [titled(900, "x", 0)]
        with mock.patch.object(apps, "listed", side_effect=lambda r: odd.pop() if odd and r["ratingKey"] == "900" else r):
            self.rest.movies += [titled(900, "x", 0)] * 3
            book = self.seek()
        self.assertIn("Great Voyage", [g["title"] for g in book["groups"]])
        copies.sound(json.loads(json.dumps(book)))

    def test_plex_without_versions(self):
        self.rest.movies, self.rest.episodes = self.rest.movies[1:], self.rest.episodes[1:]
        self.assertEqual(self.seek()["groups"], [])
        self.assertEqual([q for q in self.questions() if "metadata" in q], [])

    def test_other_names_of_a_series(self):
        """Sonarr knows by what else a series goes."""
        self.rest.episodes = [episode(PLAYED, copied(4, "/data/series/A Show/Season 1/Jemands.Serie.S01E02.720p-GRP.mkv", 900 * MB, 50, width=1280, height=720))]
        for also in ([], [{"title": "Jemands Serie"}]):
            with mock.patch.dict(library.SERIES[0], alternateTitles=also):
                group = next(g for g in self.seek()["groups"] if g["section"] == "series")
            found = copies.judge(group, [{**v, "guarded": False, "held": False, "damaged": False, "known": v["size"] > GB} for v in group["versions"]])
            self.assertEqual((found["verdict"], "other_title" in json.dumps(found, default=list)), ("one", False) if also else ("doubt", True), also)

    def test_names_in_another_language(self):
        """Plex may call the same film by another name than Radarr, and the files may have either."""
        self.rest.movies[0] = {**voyage(FIRST, copied(2, "/data/films/Gro\u00dfe Reise (2010)/Grosse.Reise.2010.720p-GRP.mkv", 3 * GB, width=1280)), "title": "Gro\u00dfe Reise", "originalTitle": "Le Voyage"}
        group = self.seek()["groups"][0]
        self.assertEqual((group["title"], group["titles"], group["of"]), ("Great Voyage", ["Great Voyage", "Gro\u00dfe Reise", "Le Voyage"], 3))
        found = copies.judge(group, [{**v, "guarded": False, "held": False, "damaged": False} for v in group["versions"]])
        self.assertEqual(found["verdict"], "one", found["why"])

    def test_where_the_files_lie(self):
        """Two names of one place are one file. A file that is gone is no version, and one that nobody can see is not said to be there."""
        folder = f"{self.place}/films/Great Voyage"
        os.makedirs(folder)
        for name in ("a.mkv", "c.mkv"):
            with open(f"{folder}/{name}", "wb") as f:
                f.write(b"x" * 1000)
        os.link(f"{folder}/a.mkv", f"{folder}/b.mkv")
        self.desk.settings["folders"] = [["/data", self.place]]

        def found(*names, exists=True, size=1000):
            self.rest.movies[0] = voyage(*(copied(n, f"/data/films/Great Voyage/{name}", size, exists=exists) for n, name in enumerate(names, 1)))
            return [g["versions"] for g in self.seek()["groups"] if g["section"] == "films"]
        (a, b), = found("a.mkv", "b.mkv")
        self.assertEqual((a["spot"] == b["spot"], bool(a["spot"]), a["names"], a["real"] == b["real"]), (True, True, 2, False))
        (a, c), = found("a.mkv", "c.mkv")
        self.assertEqual((a["spot"] == c["spot"], c["names"], a["there"]), (False, 1, True))
        self.assertEqual(found("a.mkv", "gone.mkv", exists=None), [])
        (_, gone), = found("a.mkv", "gone.mkv")   # Plex says that it is there, and here it is not
        self.assertIsNone(gone["there"])
        self.assertEqual(found("a.mkv", "c.mkv", exists=False), [found("a.mkv", "c.mkv")[0]])   # what can be seen goes before what Plex says
        (a, _), = found("a.mkv", "c.mkv", size=999)
        self.assertEqual((a["there"], a["spot"], a["other"]), (None, "", True))   # it was replaced since
        self.desk.settings["folders"] = []
        (a, _), = found("a.mkv", "c.mkv", exists=None)
        self.assertEqual((a["there"], a["spot"], a["names"]), (None, "", 0))
        self.assertEqual(found("a.mkv", "c.mkv", exists=False), [])

    def test_not_more_than_so_many_in_one_reading(self):
        """What is left out is counted, and has its turn the next time."""
        self.rest.movies = [titled(n, f"Film {n}", 2000, copied(n * 2, f"/data/films/Film {n}/a.mkv"), copied(n * 2 + 1, f"/data/films/Film {n}/b.mkv", 3 * GB), tmdb=n) for n in range(200, 205)]
        self.rest.episodes = []
        with mock.patch.object(look, "CLOSER", 2), mock.patch.object(look.time, "time", side_effect=itertools.count(1_767_000_000, 1000).__next__):
            for rest, asked in ((3, 2), (1, 4), (0, 6), (0, 8)):
                self.assertEqual(left(self.seek()), rest)
                self.assertEqual(sum("metadata" in q for q in self.questions()), asked)
        self.assertEqual(len({q for q in self.questions() if "metadata" in q}), 5)

    def test_the_program(self):
        """It writes both files, tells how far it is in the words that the desk knows, and no key."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.desk.surroundings(("radarr", "sonarr", "plex"))), contextlib.redirect_stdout(out):
            self.assertEqual(look.main([self.shelf.path]), 0)
        self.assertEqual(len(store.read_json(self.desk.copies.path, {})["groups"]), 2)
        self.assertIn("at plex 0 2", out.getvalue())
        self.assertNotIn(apps.KEYS["plex"], out.getvalue())
        store.write(self.desk.copies.path, "{]")
        self.assertEqual(len(self.seek()["groups"]), 2)   # a damaged one is made anew

    def test_what_goes_wrong_costs_the_library_nothing(self):
        before = self.seek()
        taken = store.read_json(self.shelf.path, {})["taken"]
        with mock.patch.object(copies, "assign", side_effect=TypeError("odd")):
            self.assertEqual(self.seek(), before)
        self.assertGreater(store.read_json(self.shelf.path, {})["taken"], taken)
        self.assertIn("TypeError", self.lines[-1])

    def test_which_episodes_are_in_a_file(self):
        """Plex lists a file with two episodes with each of them, and there is one answer for both."""
        both = copied(3, "/data/series/A Show/Season 1/A.Show.first.mkv", 3 * GB, 100)
        self.rest.episodes = [episode(both, PLAYED_TOO), episode(both, number=302, n=3)]
        self.assertEqual([v["holds"] for v in self.seek()["groups"][1]["versions"]], [[[1, 2], [1, 3]], [[1, 2]]])
        self.rest.episodes = [episode(both, PLAYED_TOO, n=None)]   # a show that goes by the day
        group = self.seek()["groups"][1]
        self.assertEqual(([v["holds"] for v in group["versions"]], group["episode"]), ([[], []], None))

    def test_it_does_not_take_for_ever(self):
        """Each title has a moment, all together have some minutes, and what the desk can see itself is not asked for again so soon."""
        self.rest.hold = {}
        with mock.patch.object(look, "SPENT", -1):
            self.assertEqual(left(self.seek()), 2)
        self.assertEqual([q for q in self.questions() if "metadata" in q], [])
        folder = f"{self.place}/films/Great Voyage"
        os.makedirs(folder)
        for name in ("film", "Great.Voyage.2010.720p-GRP"):
            with open(f"{folder}/{name}.mkv", "wb") as f:
                f.write(b"x")
        self.desk.settings["folders"] = [["/data", self.place]]
        self.rest.movies[0] = voyage(copied(1, FIRST["Part"][0]["file"], 1), copied(2, SECOND["Part"][0]["file"], 1))
        for day, asked in ((0, 2), (0, 3), (2, 5)):   # the episode cannot be seen from here, so Plex is asked each time
            with mock.patch.object(look.time, "time", return_value=2_000_000_000 + 86400 * day):
                self.seek()
            self.assertEqual(sum("metadata" in q for q in self.questions()), asked)

    def test_a_large_library(self):
        """Nine thousand films and thirteen thousand episodes: one question for each list, no more than six hundred others, and
        what is kept is as large as what there is twice, not as the library."""
        twice, asked = look.Twice(), []

        def ask(path, patience):
            asked.append(path)
            number = int(path.split("/")[-1].split("?")[0])
            return {"Metadata": [entries[number]]}
        films = (titled(n, f"Film {n}", 2000, *(copied(n * 10 + k, f"/data/films/Film {n}/{k}.mkv", (8 - k) * GB) for k in range(2 if n % 10 == 0 else 1)), tmdb=n) for n in range(9000))
        shows = (episode(*(copied(n * 10 + k, f"/data/series/Show {n // 50}/S01E{n % 50}.{k}.mkv", (3 - k) * GB, 50) for k in range(2 if n % 50 == 0 else 1)), number=n, show=f"Show {n // 50}", n=n % 50) for n in range(9000, 22000))
        entries = {}
        for one in films:
            twice.index.film({"id": int(one["ratingKey"]) + 1, "title": one["title"], "year": 2000, "tmdbId": int(one["ratingKey"]), "hasFile": True, "movieFile": {"id": 5, "path": one["Media"][0]["Part"][0]["file"], "size": 8 * GB}})
        for one in (*(titled(n, f"Film {n}", 2000, *(copied(n * 10 + k, f"/data/films/Film {n}/{k}.mkv", (8 - k) * GB) for k in range(2 if n % 10 == 0 else 1)), tmdb=n) for n in range(9000)), *shows):
            if len(one["Media"]) > 1:
                entries[int(one["ratingKey"])] = one
            twice.add("1" if one["type"] == "movie" else "3", apps.listed(one))
        self.assertEqual(len(twice.groups), 900 + 260)
        twice.env, twice.ask, twice.machine = {"PLEX_URL": "x"}, ask, "m"
        book = twice.table(None, lambda line: None)
        self.assertEqual((len(asked), left(book)), (look.CLOSER, 1160 - look.CLOSER))
        self.assertLess(len(json.dumps(book)), 1300 * 1160)
        began = time.perf_counter()
        copies.sound(book)
        self.assertLess(time.perf_counter() - began, 30)   # a tenth of a second on a fast machine, and nobody waits for it on a slow one


class Pages(Plexed, test_control.Control):
    def setUp(self):
        super().setUp()
        self.lines = []
        self.plex()
        self.house.files["episodefile"][77].update(path="/series/A Show/Season 1/A.Show.S01E02.1080p-GRP.mkv")
        self.seek()
        self.desk.copies.began = 0   # the first minutes after a start are over

    def seek(self):
        """Nobody can see the files of this house, and then nobody knows how many names each has. Here it is one."""
        book = super().seek()
        for v in (v for g in book["groups"] for v in g["versions"]):
            v["names"] = 1
        store.write_json(self.desk.copies.path, book)
        return book

    def share(self, number, name, size=8 * GB, **more):
        self.client.torrents[number] = torrent(number, name, size=size, **more)
        self.know()

    def know(self):
        """Transmission has told of its torrents, and of the files in each."""
        self.fresh()
        for _ in range(20):
            self.desk.copies.next = self.desk.torrents.rest = 0
            self.desk.copies.round()
            if not self.desk.copies.unread():
                return
        self.fail("nobody told what is in the torrents")

    def groups(self, **given):
        return self.get("copies?" + "&".join(f"{k}={v}" for k, v in given.items()))["rows"]

    def marks(self, **given):
        return {(g["title"], g["episode"]): (g["verdict"], [v["mark"] for v in g["versions"]]) for g in self.groups(**given)}

    def test_the_list(self):
        self.share(9, "Something.Else")
        answer = self.get("copies")
        self.assertEqual((answer["counts"], answer["count"], answer["pages"], answer["plex"], answer["transmission"], answer["unread"], answer["left"], answer["lacks"]), ({"open": 2, "one": 2, "doubt": 0, "both": 0, "same": 0, "decided": 0}, 2, 1, True, True, 0, 0, []))
        self.assertEqual(answer["frees"], {"count": 2, "size": 3 * GB + 900 * MB, "unknown": 0})
        film = answer["rows"][0]
        self.assertEqual({k: film[k] for k in ("section", "server", "of", "title", "year", "art", "verdict", "decided", "advice", "why", "frees")}, {"section": "films", "server": "radarr", "of": 3, "title": "Great Voyage", "year": 2010, "art": "r3", "verdict": "one", "decided": "", "advice": "", "why": [], "frees": 3 * GB})
        self.assertIn("/movie/1003", film["link"])
        self.assertIn("metadata%2F101", film["plex"])
        best, extra = film["versions"]
        self.assertEqual((best["mark"], best["picture"], best["known"], best["minutes"], best["original"], best["sound"], best["frees"]), ("best", "4K", True, 110, True, [{"language": "English", "codec": "ac3", "channels": 6, "lossless": False}], 0))
        self.assertEqual(best["heard"], "AC3 5.1")
        self.assertEqual((extra["mark"], extra["why"][0]["code"], extra["name"], extra["file"], extra["source"]["why"], extra["frees"]), ("extra", "lower", "Great.Voyage.2010.720p-GRP.mkv", None, "stranger", 3 * GB))
        self.assertEqual(self.get(f"copies/{film['key']}")["copy"], film)
        self.assertEqual(([g["section"] for g in self.groups(section="series")], [g["section"] for g in self.groups(section="films")], self.groups(verdict="both")), (["series"], ["films"], []))
        for path, code in (("copies?section=music", "no_page"), ("copies?section=nothing", "no_page"), ("copies?verdict=best", "no_page"), ("copies/" + "0" * 12, "gone")):
            self.assertEqual(self.get(path, 409)["error"], code, path)
        self.assertEqual(self.get("copies/xyz", 404)["error"], "no_page")

    def test_pages_of_the_list(self):
        self.share(9, "Something.Else")
        with mock.patch("mediacontrol.rooms.BESIDE", 1):
            told = [self.get(f"copies?page={n}") for n in (0, 1, 2)]
        self.assertEqual([(a["page"], a["pages"], a["count"], a["rows"][0]["section"]) for a in told], [(0, 2, 2, "films"), (1, 2, 2, "series"), (0, 2, 2, "films")])

    def test_what_belongs_to_a_torrent(self):
        """By the size of one of its files. Nothing is superfluous before every torrent has told what is in it."""
        self.fresh()
        self.assertEqual(self.marks()["Great Voyage", None], ("one", ["best", "extra"]))   # there is no torrent at all
        self.client.torrents[1] = torrent(1, "Any.Name-GRP", PRIVATE, private=True, size=3 * GB + 1000)
        self.fresh()
        answer = self.get("copies")
        self.assertEqual((answer["unread"], self.marks()["Great Voyage", None]), (1, ("doubt", ["best", "doubt"])))
        self.assertEqual((answer["rows"][0]["why"], answer["rows"][0]["advice"]), ([{"code": "torrent_unsure"}], "wait"))
        self.know()
        film = next(g for g in self.groups() if g["section"] == "films")
        self.assertEqual((film["verdict"], film["versions"][1]["why"][0], [t["id"] for t in film["versions"][1]["torrents"]], film["versions"][1]["guarded"]), ("both", {"code": "private_keeps", "good": True}, [1], True))
        self.client.torrents[1] = torrent(1, "Any.Name-GRP", size=3 * GB + 1000)
        self.know()
        film = next(g for g in self.groups() if g["section"] == "films")
        self.assertEqual((film["verdict"], film["versions"][1]["held"], film["versions"][1]["frees"], [w["code"] for w in film["versions"][1]["why"]], film["frees"]), ("one", True, 0, ["lower", "held"], 0))   # an open one may go, but its data would still be there
        self.assertEqual(self.get("frame")["copies_of"], {"films": 1, "series": 1})
        self.client.torrents[2] = torrent(2, "Great.Voyage.2010.720p-GRP", PRIVATE, private=True, size=20 * GB)
        self.fresh()
        film = next(g for g in self.groups() if g["section"] == "films")
        self.assertEqual((film["verdict"], [t["id"] for t in film["versions"][1]["torrents"]], film["versions"][1]["source"]["site"]), ("both", [1, 2], next(r["site"] for r in self.desk.torrents.rows.values() if r["id"] == 1)))   # by its name, as long as nobody told what is in it, and where the file came from that does not say
        self.know()
        film = next(g for g in self.groups() if g["section"] == "films")
        self.assertEqual((film["verdict"], [t["id"] for t in film["versions"][1]["torrents"]]), ("one", [1]))   # none of its files has this size
        self.assertEqual(self.marks()["A Show", 2][0], "one")
        self.client.torrents[3] = torrent(3, "Season 1", PRIVATE, private=True, size=GB)   # the folder of every season is called that
        self.fresh()
        self.assertNotIn(3, [t["id"] for g in self.groups(section="series") for v in g["versions"] for t in v["torrents"]])

    def test_a_file_is_counted_once(self):
        """One with two episodes stands with each of them, and a film may lie in two libraries of Plex."""
        self.share(9, "Something.Else")
        two, name = copied(7, "/data/series/A Show/Season 1/A.Show.S01E02-E03.720p-GRP.mkv", GB, 100, width=1280, height=720), "/data/series/A Show/Season 1/A.Show.S01E{}.1080p-GRP.mkv"
        large = copied(8, "/data/series/A Show/Season 1/A.Show.S01E02-E03.1080p-GRP.mkv", 6 * GB, 100, height=1080)
        self.rest.episodes = [episode(large, two), episode(large, two, number=302, n=3)]
        self.seek()
        answer = self.get("copies?section=series")
        self.assertEqual(([[v["mark"] for v in g["versions"]] for g in answer["rows"]], answer["frees"]), ([["best", "extra"]] * 2, {"count": 1, "size": GB, "unknown": 0}))
        self.assertEqual(self.get("today")["copies"], {"open": 3, "count": 2, "size": 4 * GB, "unknown": 0})
        self.rest.episodes = [episode(large, two), episode(copied(6, name.format("03"), 10 * MB, 50, width=720, height=400), two, number=302, n=3)]   # and here it is the only good one of the second episode
        self.seek()
        answer = self.get("copies?section=series")
        self.assertEqual((sorted(v["mark"] for g in answer["rows"] for v in g["versions"] if "E02-E03.720p" in v["name"]), answer["frees"]["size"]), (["best", "extra"], 0))
        self.rest.movies.append({**voyage(FIRST, SECOND), "ratingKey": "901"})
        with mock.patch.object(self.desk.copies, "book", return_value={**(book := self.desk.copies.book()), "groups": [g for g in book["groups"] if g["section"] == "films"] * 2}):
            answer = self.get("copies?section=films")
        self.assertEqual((answer["counts"]["open"], answer["frees"]), (1, {"count": 1, "size": 3 * GB, "unknown": 0}))

    def test_nobody_can_see_the_files(self):
        """Another name of the same file would keep the space, so nothing is said about how much would be free."""
        self.share(9, "Something.Else")
        Plexed.seek(self)
        answer = self.get("copies")
        self.assertEqual((answer["frees"], [v["frees"] for v in answer["rows"][0]["versions"]], answer["rows"][0]["unknown"]), ({"count": 2, "size": 0, "unknown": 2}, [0, None], 1))

    def test_a_file_that_came_by_usenet(self):
        """Also such a one can be shared by a torrent since, so it is only free when all of them were asked or there is no Transmission."""
        history = {**self.desk.origins.book().of_file("", 0), "site": "News", "kind": "usenet", "known": True, "why": ""}
        self.house.films[3]["movieFile"]["size"] = 3 * GB   # where a file came from is only known of the one that Radarr has, and here that is the lesser one
        self.rest.movies[0] = voyage(copied(1, FIRST["Part"][0]["file"], 3 * GB, width=1280, height=536), copied(2, "/data/films/Great Voyage/Great.Voyage.2010.2160p-GRP.mkv", 80 * GB, width=3840, height=1600))
        self.seek()
        with mock.patch.object(type(self.desk.origins.book()), "of_file", return_value=history):
            self.share(9, "Something.Else")
            self.assertEqual(self.marks()["Great Voyage", None], ("one", ["extra", "best"]))
            self.client.mute = 500
            self.desk.torrents.asked = 0
            self.desk.torrents.all(time.time(), 0)
            self.assertEqual(self.marks()["Great Voyage", None], ("doubt", ["doubt", "best"]))
            self.desk.set_server("transmission", "", "")
            self.assertEqual(self.marks(), {("Great Voyage", None): ("one", ["extra", "best"]), ("A Show", 2): ("doubt", ["best", "doubt"])})   # and of one that came in another way nobody knows it

    def test_the_torrents_are_asked_once(self):
        for n in range(1, 91):
            self.client.torrents[n] = torrent(n, f"T{n}", size=GB)
        self.fresh()
        self.client.asked.clear()
        self.know()

        def asked():
            return [a for a in self.client.asked if a[0] == "torrent-get" and "files" in a[1].get("fields", ())]
        self.assertEqual(sorted(len(a[1]["ids"]) for a in asked()), [10, 40, 40])
        self.desk.copies.next = 0
        self.desk.copies.round()   # and now they are written down
        self.assertEqual(len(asked()), 3)
        kept = copies.Copies(self.desk, Refused)
        kept.round()
        self.assertEqual(len(asked()), 3)
        kept.began = 0
        self.assertEqual((len(kept.sizes), set(map(len, kept.sizes))), (90, {40}))
        kept.round()
        self.assertEqual(len(asked()), 3)
        del self.client.torrents[1]
        self.client.torrents[100] = torrent(100, "New", size=GB)
        self.know()
        self.desk.copies.next = 0
        self.desk.copies.round()
        self.assertEqual((len(asked()), len(copies.Copies(self.desk, Refused).sizes)), (4, 90))
        for bad in ("{]", '{"format":2,"sizes":{"a":[1e999]}}', '{"format":2,"sizes":{"a":[Infinity,NaN]}}', '{"format":2,"sizes":[1]}', '{"format":2,"sizes":{"a":7}}'):
            store.write(self.desk._path("torrent-files.json"), bad)
            self.assertEqual(copies.Copies(self.desk, Refused).sizes, {}, bad)

    def test_the_torrents_of_the_copies_come_first(self):
        """With thousands of them the files of all take hours, and what somebody waits for is known by its size."""
        for n in range(1, 91):
            self.client.torrents[n] = torrent(n, f"T{n}", size=GB)
        self.client.torrents[91] = torrent(91, "A.Show.S01E02.1080p-GRP", size=3 * GB + MB)   # hardly more than one of the copies has
        self.fresh()
        self.client.asked.clear()
        self.know()
        first = next(a for a in self.client.asked if a[0] == "torrent-get" and "files" in a[1].get("fields", ()))
        self.assertIn(self.client.torrents[91]["hashString"].lower(), [str(h).lower() for h in first[1]["ids"]])

    def test_one_that_cannot_be_told_does_not_keep_the_others(self):
        """Whatever it is about one torrent that Transmission gives no answer for: the next question is about others."""
        for n in range(1, 91):
            self.client.torrents[n] = torrent(n, f"T{n}", size=GB)
        self.fresh()
        keeper, now, tried = self.desk.torrents, [time.time()], []
        bad, sizes = next(iter(keeper.rows)), keeper.sizes

        def ask(hashes, least):
            tried.append(hashes)
            if bad in hashes:
                raise Silent("server_silent", "Transmission")
            return sizes(hashes, least)
        with mock.patch.object(keeper, "sizes", side_effect=ask), mock.patch.object(self.desk, "clock", side_effect=lambda: now[0]), mock.patch.object(keeper, "rest", 0):
            for _ in range(900):
                self.desk.copies.round()
                now[0] += 60
        self.assertEqual((self.desk.copies.unread(), set(keeper.rows) - set(self.desk.copies.sizes)), (1, {bad}))
        self.assertEqual(tried[-1], [bad])   # in the end it stands alone
        self.assertLess(len(tried), 20)   # those that came back are halved again and again, and it is not asked every few minutes for the one that is left

    def test_it_is_left_alone_while_it_is_silent(self):
        """Each question that nobody answers keeps it busy for minutes, and doubles the time until the next one."""
        for n in range(1, 91):
            self.client.torrents[n] = torrent(n, f"T{n}", size=GB)
        self.fresh()
        keeper, now, tried = self.desk.torrents, [time.time()], []

        def ask(hashes, least):
            now[0] += 150
            tried.append((now[0], len(hashes)))
            raise Silent("server_slow", "Transmission")
        with mock.patch.object(keeper, "sizes", side_effect=ask), mock.patch.object(self.desk, "clock", side_effect=lambda: now[0]), mock.patch.object(keeper, "rest", 0):
            end = now[0] + 86400
            while now[0] < end:
                self.desk.copies.round()
                now[0] += 5
        waits = [round(b - a - 150) for (a, _), (b, _) in itertools.pairwise(tried)]
        self.assertEqual([w // 60 for w in waits[:6]], [1, 2, 4, 8, 16, 32])
        self.assertTrue(all(3600 <= w < 3610 for w in waits[6:]), waits)
        self.assertLess(len(tried), 32)
        self.desk.copies.next = self.desk.torrents.rest = 0
        now[0] += 86400 * 3
        with mock.patch.object(self.desk, "clock", side_effect=lambda: now[0]):
            self.desk.copies.round()
            self.assertEqual(self.desk.copies.failed, 0)   # and the first answer ends that

    def test_what_the_torrents_told_outlives_a_start(self):
        """With hundreds of them it takes hours until all were asked, and a start in between does not begin anew."""
        for n in range(1, 91):
            self.client.torrents[n] = torrent(n, f"T{n}", size=GB)
        self.fresh()

        def told():
            return len(copies.Copies(self.desk, Refused).sizes)
        for kept in (40, 40):   # the first answer is written down at once, and the next one waits some minutes
            self.desk.copies.next = self.desk.torrents.rest = 0
            self.desk.copies.round()
            self.assertEqual(told(), kept)
        self.desk.copies.close()
        self.assertEqual(told(), 80)

    def test_nobody_is_asked_right_after_a_start(self):
        self.client.torrents[1] = torrent(1, "T", size=GB)
        self.fresh()
        self.client.asked.clear()
        self.desk.copies.began, now = None, time.time()
        for later, asked in ((0, 0), (copies.CALM - 1, 0), (copies.CALM + 1, 1)):
            self.desk.copies.next = self.desk.torrents.rest = 0
            with mock.patch.object(self.desk, "clock", return_value=now + later):
                self.desk.copies.round()
            self.assertEqual(sum("files" in a[1].get("fields", ()) for a in self.client.asked), asked, later)

    def test_nobody_is_asked_where_there_are_no_copies(self):
        self.rest.movies, self.rest.episodes = [], []
        self.seek()
        self.client.torrents[1] = torrent(1, "T")
        self.fresh()
        self.client.asked.clear()
        self.desk.copies.round()
        self.assertEqual(self.client.asked, [])
        self.assertEqual((self.get("copies")["count"], self.get("today")["copies"], self.get("frame")["copies_of"]), (0, None, {"films": 0, "series": 0}))

    def test_transmission_is_silent(self):
        """Then nobody knows what it holds, and the page says who did not answer."""
        self.share(1, "T")
        self.assertEqual(self.marks()["Great Voyage", None][0], "one")
        self.client.mute = 500
        self.desk.torrents.asked = 0
        self.desk.torrents.all(time.time(), 0)
        answer = self.get("copies")
        self.assertEqual(({g["verdict"] for g in answer["rows"]}, "transmission" in answer["silent"], answer["frees"]["count"]), ({"doubt"}, True, 0))
        self.desk.set_server("transmission", "", "")
        answer = self.get("copies")
        self.assertEqual(({g["verdict"] for g in answer["rows"]}, answer["transmission"]), ({"doubt"}, False))

    def test_a_decision(self):
        self.share(9, "Something.Else")
        key = self.groups(section="films")[0]["key"]
        self.assertEqual(self.get("frame")["copies_of"], {"films": 1, "series": 1})
        self.assertEqual(self.get("today")["copies"], {"open": 2, "count": 2, "size": 3 * GB + 900 * MB, "unknown": 0})
        self.assertEqual(self.post("copies/decided", {"key": key, "what": "both"}), {"key": key, "what": "both"})
        answer = self.get("copies")
        self.assertEqual(([g["section"] for g in answer["rows"]], answer["counts"]["decided"], answer["counts"]["open"], self.get("frame")["copies_of"]), (["series"], 1, 1, {"films": 0, "series": 1}))
        self.assertEqual([(g["key"], g["decided"]) for g in self.groups(verdict="decided")], [(key, "both")])
        self.assertEqual(self.get("today")["copies"]["open"], 1)
        told = self.get("log?book=deeds")["rows"][0]
        self.assertEqual((told["what"], told["title"], told["section"], told["state"]), ("copies_both", "Great Voyage", "films", "done"))
        self.post("copies/decided", {"key": key, "what": "later"})
        self.assertEqual(self.groups(verdict="decided")[0]["decided"], "later")
        self.assertEqual(Desk(self.desk.data).shelf.decided["copies"][key]["what"], "later")   # it is there after a restart
        self.post("copies/decided", {"key": key, "what": ""})
        self.assertEqual((self.get("copies")["counts"]["open"], self.get("log?book=deeds")["rows"][0]["what"]), (2, "copies_back"))
        for given, status, code in (({"key": key}, 400, "not_json"), ({"key": key, "what": "delete"}, 400, "not_json"), ({"what": "both"}, 400, "not_json"), ({"key": "0" * 12, "what": "both"}, 409, "gone")):
            self.assertEqual(self.post("copies/decided", given, status)["error"], code)

    def test_a_decision_counts_for_these_files(self):
        self.share(9, "Something.Else")
        key = self.groups(section="films")[0]["key"]
        self.post("copies/decided", {"key": key, "what": "both"})
        self.seek()
        self.assertEqual(self.get("copies")["counts"]["decided"], 1)   # the library was read again, and the files are the same
        self.rest.movies[0] = voyage(FIRST, copied(2, SECOND["Part"][0]["file"], 2 * GB, width=1280, height=536))
        self.seek()
        answer = self.get("copies?section=films")
        self.assertEqual((answer["counts"]["decided"], answer["counts"]["open"], answer["rows"][0]["key"] == key), (0, 1, False))

    def test_two_names_of_one_file_wait_for_nobody(self):
        self.share(9, "Something.Else")
        book = store.read_json(self.desk.copies.path, {})
        for v in book["groups"][0]["versions"]:
            v.update(size=GB, files=[[v["path"], GB]], spot="1:5", names=2)
        store.write_json(self.desk.copies.path, book)
        answer = self.get("copies")
        self.assertEqual((answer["counts"]["same"], answer["counts"]["open"], answer["frees"]["size"], self.get("frame")["copies_of"]["films"]), (1, 1, 900 * MB, 0))
        self.assertEqual(self.marks(verdict="same"), {("Great Voyage", None): ("same", ["best", "same"])})

    def test_a_damaged_book(self):
        """It is no error: nothing was read yet, and the next reading makes it anew."""
        good = store.read_json(self.desk.copies.path, {})
        for bad in ("{]", "[]", json.dumps({**good, "format": 99}), json.dumps({**good, "groups": [{}]}), json.dumps({**good, "groups": [{**good["groups"][0], "versions": good["groups"][0]["versions"][:1]}]}), json.dumps({**good, "groups": [{**good["groups"][0], "versions": [{**v, "size": "x"} for v in good["groups"][0]["versions"]]}]}), json.dumps({**good, "groups": [{**good["groups"][0], "versions": [{**v, "seconds": float("inf")} for v in good["groups"][0]["versions"]]}]})):
            store.write(self.desk.copies.path, bad)
            answer = self.get("copies")
            self.assertEqual((answer["count"], answer["compared"], os.path.exists(self.desk.copies.path)), (0, None, False), bad[:60])
        self.assertEqual(self.get("frame")["copies_of"], {"films": 0, "series": 0})
        store.write_json(self.desk.copies.path, {**good, "url": "http://127.0.0.1:1/other"})   # what another Plex said is not known of this one
        self.assertEqual(self.get("copies")["compared"], None)
        store.write_json(self.desk.copies.path, good)
        self.assertEqual(self.get("copies")["count"], 2)

    def test_a_library_that_is_not_chosen_any_more(self):
        self.desk.settings["servers"]["plex"]["more"] = []
        self.assertEqual([g["section"] for g in self.groups()], ["films"])
        self.desk.settings["servers"]["plex"]["films"] = []
        self.assertEqual(self.groups(), [])
        self.desk.set_server("plex", "", "")
        answer = self.get("copies")
        self.assertEqual((answer["plex"], answer["count"], self.get("frame")["copies_of"], self.get("today")["copies"]), (False, 0, {}, None))

    def test_a_torrent_that_is_left_out(self):
        """It still keeps its copy, and nothing else is told of it."""
        self.share(1, "Secret.Name-GRP", size=3 * GB + 1000, host=PRIVATE, private=True, labels=["secret"])
        self.desk.settings["veil"] = ["secret"]
        film = self.groups(section="films")[0]
        second = film["versions"][1]
        self.assertEqual((film["verdict"], [w["code"] for w in second["why"]][:1], second["torrents"], second["guarded"], second["held"]), ("both", ["veiled_keeps"], [], None, None))
        self.assertNotIn("Secret", json.dumps(self.get("copies")))

    def test_what_a_check_could_not_read(self):
        row = {"group": "film_files", "id": "30", "level": "high", "title": "Great Voyage", "where": "", "file": "", "link": {"server": "radarr", "path": "/movie/1003"}, "notes": [{"code": "unreadable", "name": "Name", "text": "Text"}]}
        self.share(9, "Something.Else")
        self.desk._take("library-check", json.dumps({"result": 1, "rows": [row], "facts": []}).encode(), time.time())
        film = self.groups(section="films")[0]
        self.assertEqual((film["verdict"], [v["mark"] for v in film["versions"]], [v["damaged"] for v in film["versions"]]), ("both", ["stays", "best"], [True, False]))

    def test_the_server_has_another_file_by_now(self):
        """What was found in Plex is older than what Radarr took in since."""
        self.share(9, "Something.Else")
        table = store.read_json(self.shelf.path, {})
        next(f for f in table["films"] if f["id"] == 3)["file"]["id"] = 31
        store.write_json(self.shelf.path, table)
        film = self.groups(section="films")[0]
        self.assertEqual((film["verdict"], film["why"], film["advice"]), ("doubt", [{"code": "changed"}], "wait"))
        self.assertEqual(self.marks()["A Show", 2][0], "one")
        table["series"][0]["ids"] = [99]
        store.write_json(self.shelf.path, table)
        self.assertEqual(self.groups(section="series")[0]["why"], [{"code": "changed"}])

    def test_nothing_is_judged_twice(self):
        self.share(9, "Something.Else")
        self.get("copies")
        with mock.patch.object(copies, "judge", side_effect=AssertionError("again")):
            self.get("copies")
            self.get("frame")
            self.get("today")
        with mock.patch.object(copies, "judge", wraps=copies.judge) as judged:
            self.share(10, "Another", size=3 * GB + 1000)
            self.get("copies")
        self.assertEqual(judged.call_count, 2)

    def test_these_addresses_remove_nothing(self):
        """What takes a copy away has an address of its own, and is looked at in test_bins."""
        key = self.groups()[0]["key"]
        for path in (f"copies/{key}", "copies", "copies/remove", "copies/delete", f"copies/{key}/remove", "copy", "title"):
            self.assertEqual(self.ask("POST", "/api/" + path, {"key": key, "what": "remove", "confirm": True})[0], 404, path)
        self.assertEqual([c for c in self.client.asked if c[0] in ("torrent-remove", "torrent-set-location", "torrent-rename-path")], [])
        self.assertEqual((self.house.asked, [a for a in self.rest.asked if a[1] != "GET"]), ([], []))


if __name__ == "__main__":
    unittest.main()
