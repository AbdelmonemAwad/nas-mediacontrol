# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Starts the desk: python -m mediacontrol --data DIR [--port 8780]"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import time

from . import __version__, web
from .access import Access
from .desk import Desk


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="mediacontrol", description="NAS MediaControl: one page for the films, series and music on a NAS and for the programs that look after them.")
    parser.add_argument("--data", required=True, metavar="DIR", help="where everything it keeps goes, the keys of Radarr and Sonarr included; nobody else should be able to read it")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--host", default="0.0.0.0", help="the address to listen at; 127.0.0.1 is this computer only")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    def say(line):
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}", flush=True)
    try:
        desk = Desk(args.data)
        probe = os.path.join(desk.data, ".write")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
    except OSError as error:
        say(f"The data folder cannot be used: {error}")
        return 1
    try:
        server = web.Server((args.host, args.port), desk, Access(desk.data), say)
    except OSError as error:
        say(f"Port {args.port} cannot be used: {error}")
        return 1
    stop = threading.Event()
    for name in ("SIGTERM", "SIGINT", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    threading.Thread(target=server.serve_forever, daemon=True).start()
    say(f"NAS MediaControl {__version__} on port {args.port}, data in {desk.data}")
    web.beat(desk, stop, server.trouble)
    server.shutdown()
    desk.close(time.time())
    say("ended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
