# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""One message in the morning, to one address, when something needs a person; and the look whether a page is up."""
from __future__ import annotations

import http.client
import os
import urllib.error
import urllib.request

from library_check.words import Words

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "i18n")


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def text(language, new, bad, threats=0) -> str:
    """Counts and names of tools only: the message may pass through a server that is not yours."""
    say = Words(language, HERE)
    return "\n".join(([say("message_new", count=new)] if new else []) + ([say("message_bad", tools=say("list_comma").join(bad))] if bad else []) + ([say("message_threats", count=threats)] if threats else []))


def send(url, message) -> bool:
    """Plain text by POST, as ntfy and most receivers of its kind take it."""
    request = urllib.request.Request(url, message.encode("utf-8"), {"Content-Type": "text/plain; charset=utf-8", "User-Agent": "nas-mediacontrol"})
    try:
        with urllib.request.build_opener(_Stay).open(request, timeout=15) as answer:
            return answer.status < 300
    except (OSError, ValueError, http.client.HTTPException):
        return False


def answers(url) -> bool:
    try:
        with urllib.request.build_opener(_Stay).open(urllib.request.Request(url, headers={"User-Agent": "nas-mediacontrol"}), timeout=6):
            return True
    except urllib.error.HTTPError as error:
        return error.code < 500   # it is there, and wants a sign-in or sends on
    except (OSError, ValueError, http.client.HTTPException):
        return False
