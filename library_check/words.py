# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Every word on the page and in the collections, from i18n/<language>.json. A key missing there is shown in
English. What the command line prints is English only."""
from __future__ import annotations

import json
import os

from .rules import LANGUAGE_OF

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "i18n")


def available(folder=HERE) -> list[str]:
    return sorted(name[:-5] for name in os.listdir(folder) if name.endswith(".json"))


def _read(language, folder):
    if language not in available(folder):   # it becomes a file name, and may have come from outside
        raise ValueError("no such language")
    with open(os.path.join(folder, language + ".json"), encoding="utf-8") as f:
        return json.load(f)


def in_order(text) -> str:
    """Kept left to right and apart from the sentence around it, which may run the other way (Unicode isolates)."""
    return f"\u2066{text}\u2069"


class Words:
    def __init__(self, language="en", folder=HERE):
        self.language = language
        self.table = _read("en", folder)
        if language != "en":
            for key, value in _read(language, folder).items():
                self.table[key] = {**self.table[key], **value} if isinstance(value, dict) else value

    def __call__(self, key, **values) -> str:
        return self.table[key].format(**values) if values else self.table[key]

    def number(self, n) -> str:
        return f"{n:,}".replace(",", self("thousands"))

    def kind(self, code) -> str:
        return self.table["kinds"][code]

    def tongue(self, name) -> str:
        return self.table["languages"].get(name, name)

    def explain(self, finding: dict) -> str:
        d, code = finding["detail"], finding["code"]
        if code in ("short", "long", "two_in_one"):
            text = self("length", minutes=d["minutes"], expected=d["expected"] or d.get("usual"))
            return text + (self("usual", usual=d["usual"]) if d.get("usual") else "")
        if code in ("dub_only", "dub_first"):
            tracks = self("comma").join(self.tongue(LANGUAGE_OF.get(c, c)) for c in d["audio"])
            return self("audio", original=self.tongue(d["original"]), tracks=tracks)
        if code == "before_release":
            return self("early", added=in_order(d["added"]), released=in_order(d["released"]))
        if code == "other_series":
            return self("whole_season", minutes=d["minutes"], expected=d["expected"])
        if code == "swapped":
            return self("swapped", season=d["season"], episode=d["episode"])
        if code == "other_episode":
            return self("other", season=d["season"], episode=d["episode"], title=f"\u2068{d['title']}\u2069")
        return self("unreadable")
