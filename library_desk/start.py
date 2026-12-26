# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""Writes the settings of a project that was set up in the desk from what was filled in on its page, then starts it. The
desk calls it as `python -m library_desk.kometa COMMAND…`; the part for each project is a module of its own."""
from __future__ import annotations

import os
import subprocess
import sys


def begin(command) -> int:
    """The project takes the place of this program, so that a stop reaches it and nothing stands in between."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("DESK_")}
    env["PYTHONPATH"] = os.environ["DESK_LIBS"]
    os.chdir(os.environ["DESK_CODE"])
    sys.stdout.flush()
    if os.name == "posix":
        os.execve(command[0], command, env)
    return subprocess.run(command, env=env).returncode   # Windows has nothing that is the same
