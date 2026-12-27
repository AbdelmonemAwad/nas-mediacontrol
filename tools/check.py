#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What every file here has to pass before it is published.

    tools/check.py            report what is wrong; exit status 1 when something is
    tools/check.py --write    put the licence and copyright lines into source files that lack them

  * a source file opens with the licence and copyright lines, as at the top of this one;
  * no address but those kept for examples, no hardware address, no key or token;
  * Arabic only in the translation files and the Arabic README, so that the code can be read, and changed, by everyone;
  * a page builds no markup out of text, since the text comes from file names and from other programs.
"""
import ipaddress
import pathlib
import re
import subprocess
import sys

SOURCE = {".py", ".yml", ".yaml", ".sh"}
PAGES = {".js", ".css"}   # the same lines in a comment of their own kind
TRANSLATIONS = re.compile(r"/i18n/|/addon\.ar\.json$|^README\.ar\.md$")
EXAMPLES = [ipaddress.ip_network(n) for n in ("0.0.0.0/8", "127.0.0.0/8", "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "192.168.1.0/24", "10.0.0.0/24")]
ADDRESS = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
SECRETS = {
    "a hardware address": re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I),
    "a private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "a token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "a key as Radarr and Sonarr make them": re.compile(r"\b[0-9a-f]{32}\b", re.I),
}
MARKUP = re.compile(r"\b(innerHTML|outerHTML|insertAdjacentHTML|createContextualFragment|document\.write|DOMParser|srcdoc|eval|new Function|setHTMLUnsafe)\b")
ARABIC = ((0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFE))


def files():
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], capture_output=True, check=True).stdout
    return [p for p in (pathlib.Path(n.decode()) for n in names.split(b"\0") if n) if p.is_file()]


def lines_at_the_top():
    lines = pathlib.Path(__file__).read_text(encoding="utf-8").split("\n")
    return "\n".join(lines[1:lines.index("#", 5) + 1]) + "\n"


def in_a_comment(lines):
    return "/*\n" + "\n".join(" *" + line[1:] for line in lines.splitlines()[:-1]) + "\n */\n"


def private(line):
    for found in ADDRESS.findall(line):
        try:
            if not any(ipaddress.ip_address(found) in network for network in EXAMPLES):
                yield "an address that is not one kept for examples"
        except ValueError:
            pass
    yield from (what for what, pattern in SECRETS.items() if pattern.search(line))


def main(argv):
    top, wrong, checked = lines_at_the_top(), [], 0
    for path in files():
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        checked += 1
        name = path.as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            wrong += [f"{name}:{number}: {what}" for what in private(line)]
            if not TRANSLATIONS.search(name) and any(low <= ord(c) <= high for c in line for low, high in ARABIC):
                wrong.append(f"{name}:{number}: Arabic outside the translation files")
        if path.suffix in PAGES:
            wrong += [f"{name}:{number}: markup made from text" for number, line in enumerate(text.splitlines(), 1) if MARKUP.search(line)]
        if path.suffix in SOURCE | PAGES:
            lead = top if path.suffix in SOURCE else in_a_comment(top)
            first, body = text.split("\n", 1) if text.startswith("#!") else ("", text)
            if not body.startswith(lead):
                if "--write" in argv:
                    path.write_text((first + "\n" if first else "") + lead + body, encoding="utf-8", newline="\n")
                    print(f"{name}: the lines are in")
                else:
                    wrong.append(f"{name}: no licence and copyright lines at the top")
    print("\n".join(wrong + [f"{checked} files checked, {len(wrong)} problems"]))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
