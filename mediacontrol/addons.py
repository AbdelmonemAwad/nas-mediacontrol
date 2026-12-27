# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""The description of a tool: what it is, how it is run and how its result is read. The format is in docs/addons.md.
A description that ships with the program is trusted; one that was typed in or read from a repository is not."""
from __future__ import annotations

import concurrent.futures
import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from .judge import web_address

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "addons")
EFFECTS = ("none", "changes", "deletes")
KINDS = ("program", "container", "desk", "watch", "link")
SERVERS = ("radarr", "sonarr", "plex")
KNOWN = {"name", "about", "changes", "home", "page", "written_for", "run", "alone", "uses", "actions", "settings", "schedule", "watch", "limit_minutes", "stop_warning",
         "result", "ignore", "files", "words", "install"}
RECIPE = {"repository", "version", "commit", "requirements", "keep", "try", "uses", "prepare", "env", "actions", "settings", "schedule", "result", "changes"}
# What can end a line for one program and not for another, what turns the order of the letters round, and half a letter.
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff\ud800-\udfff]")


class Wrong(ValueError):
    """What is wrong with a description, in words a person can act on. What can go wrong on the page itself has a code,
    for which the page has a sentence in each language; then the words are what stands in that sentence."""

    def __init__(self, what, code="wrong"):
        super().__init__(what)
        self.code = code


def _need(condition, what, code="wrong"):
    if not condition:
        raise Wrong(what, code)


def _line(value, what, limit=300, empty=False):
    _need(isinstance(value, str) and len(value) <= limit and not CONTROL.search(value) and (empty or value.strip()), f"{what}: one line of text, at most {limit} characters")
    return value.strip()


def check(table, shipped=False) -> dict:
    """A copy with only what is known, every value of its right kind. Wrong says what is not."""
    _need(isinstance(table, dict), "the description is not an object")
    _need(whole(table), "a text in it is damaged")
    _need(set(table) <= KNOWN, "unknown: " + ", ".join(sorted(map(str, set(table) - KNOWN))))
    out = {"name": _line(table.get("name"), "name", 60), "about": _line(table.get("about"), "about")}
    for key in ("changes", "stop_warning", "written_for"):
        if table.get(key):
            out[key] = _line(table[key], key)
    for key in ("home", "page"):
        if table.get(key):
            try:
                out[key] = web_address(table[key])
            except ValueError as error:
                raise Wrong(f"{key}: {error}") from None
    run = table.get("run") or {}
    _need(isinstance(run, dict), "run: not an object")
    kind = {"program": "program", "container": "container", "desk": "desk"}.get(run.get("in"), None) if run else "watch" if table.get("watch") else "link"
    _need(kind, 'run: "in" is "container" or "desk"')
    _need(kind != "program" or shipped, 'run: only what ships with NAS MediaControl may be a "program"')
    _need(kind != "link" or out.get("page"), "a tool that is not run from here needs the address of its page")
    out["kind"] = kind
    out["alone"] = table.get("alone", True) is not False
    out["uses"] = [s for s in table.get("uses", []) if s in SERVERS] if kind == "program" else []
    if kind == "container":
        image = _line(run.get("image"), "run: image", 200)
        _need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]*", image), "run: image is not the name of an image")
        out["image"] = image
    if table.get("install") or kind == "desk":
        recipe = table.get("install") or {}
        _need(isinstance(recipe, dict) and set(recipe) <= RECIPE, "install: not an object, or something unknown in it")
        if kind == "desk":   # it is run in no other way, so its actions and settings are those of the tool itself
            recipe = {**recipe, **{k: table[k] for k in ("actions", "settings", "schedule") if table.get(k)}}
            table = {k: v for k, v in table.items() if k not in ("actions", "settings", "schedule")}
        out["install"] = _recipe(recipe, shipped)
    out["actions"] = _actions(table.get("actions", []), kind, shipped)
    out["settings"] = _settings(table.get("settings", []))
    out["schedule"] = _suggested(table.get("schedule"), out["actions"])
    watch = table.get("watch")
    if watch:
        _need(isinstance(watch, dict), "watch: not an object")
        out["watch"] = {"file": _line(watch.get("file", "log"), "watch: file", 100), "quiet_minutes": _number(watch.get("quiet_minutes", 60 if (table.get("result") or {}).get("finished") else 10), "watch: quiet_minutes", 1, 1440)}
    out["limit_minutes"] = _number(table.get("limit_minutes", 240), "limit_minutes", 1, 10080)
    out["result"] = _result(table.get("result") or {}, shipped)
    if shipped:
        out["ignore"], out["files"] = bool(table.get("ignore")), list(table.get("files", []))
    out["words"] = _words(table.get("words") or {})
    out["shipped"] = shipped
    if kind in ("container", "desk") and not out.get("changes"):
        raise Wrong("changes: say in one sentence what the tool changes")
    return out


def _recipe(row, shipped) -> dict:
    """How a project is set up inside the desk. A Python project is all it can be: there is nothing else on the NAS that
    could run it without a container."""
    out = {"repository": _line(row.get("repository"), "install: repository", 140), "version": _line(row.get("version", ""), "install: version", 80, empty=True), "commit": str(row.get("commit") or "newest")}
    _need(re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}", out["repository"]), "install: repository is owner/name on GitHub")
    _need(re.fullmatch(r"newest|[0-9a-f]{40}", out["commit"]), "install: commit is the full number of one")
    out["requirements"] = _line(row.get("requirements", ""), "install: requirements", 100, empty=True)
    _need(not out["requirements"] or re.fullmatch(r"[A-Za-z0-9_-][\w.-]*(/[A-Za-z0-9_-][\w.-]*)*", out["requirements"]), "install: requirements is the place of a file in the repository")
    out["keep"] = [_line(k, "install: keep", 60) for k in row.get("keep", [])][:5]
    _need(all(re.fullmatch(r"[A-Za-z0-9_][\w.-]*", k) for k in out["keep"]), "install: keep is a list of folders")
    out["actions"], out["settings"] = _actions(row.get("actions", []), "inside", shipped), _settings(row.get("settings", []), hidden=True)
    out["schedule"] = _suggested(row.get("schedule"), out["actions"])
    out["try"] = [str(p) for p in row.get("try", [])] if shipped else []
    out["prepare"] = str(row.get("prepare", "")) if shipped else ""
    env = row.get("env") or {}
    _need(isinstance(env, dict) and len(env) <= 30, "install: env is an object")
    out["env"] = {}
    for key, value in env.items():
        _need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,60}", str(key)) and not re.match(r"(PATH|LD_|DESK|PYTHON|HOME|TMP|TEMP)", str(key), re.I), f"install: env, {key}: this name is not for it", "env")
        # Only the names of what the desk can fill in stay between braces.
        out["env"][key] = re.sub(r"[{}]", lambda b: b.group() * 2, _line(str(value), f"install: env, {key}", 300, empty=True))
        out["env"][key] = re.sub(r"\{\{((?:radarr|sonarr|plex)_(?:url|key)|data)\}\}", r"{\1}", out["env"][key])
    wanted = " ".join(out["env"].values())
    out["uses"] = [s for s in SERVERS if s in row.get("uses", []) or f"{{{s}_" in wanted]
    if row.get("result"):
        out["result"] = _result(row["result"], shipped)
    if row.get("changes"):
        out["changes"] = _line(row["changes"], "install: changes")
    return out


def inside(description, about) -> dict:
    """The same tool after it was set up in the desk: a program of the desk, with the actions and settings of its recipe."""
    recipe = description["install"]
    out = {**{k: v for k, v in description.items() if k not in ("watch", "image")}, "kind": "program", "inside": about, "ignore": False,
           **{k: recipe[k] for k in ("actions", "settings", "schedule", "uses", "env", "prepare")}}
    return {**out, **{k: recipe[k] for k in ("result", "changes") if k in recipe}}


def whole(value) -> bool:
    """Whether every text in it can be written to a file. JSON can hold half of a letter."""
    try:
        json.dumps(value, ensure_ascii=False).encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _number(value, what, low, high):
    _need(isinstance(value, int) and not isinstance(value, bool) and low <= value <= high, f"{what}: a whole number from {low} to {high}")
    return value


def _actions(rows, kind, shipped):
    _need(isinstance(rows, list) and len(rows) <= 12, "actions: a list of at most 12")
    _need(bool(rows) == (kind in ("program", "container", "inside")), "actions: at least one for a tool that is run, none for another")
    out = []
    for row in rows:
        _need(isinstance(row, dict) and re.fullmatch(r"[a-z][a-z0-9_]{0,30}", str(row.get("id", ""))), "actions: id is small letters, digits and _")
        what = f"actions, {row['id']}"
        _need(row["id"] not in [a["id"] for a in out], f"{what}: twice")
        _need(row.get("effect") in EFFECTS, f"{what}: effect is one of " + ", ".join(EFFECTS))
        command = row.get("command")
        if kind == "program" or kind == "inside" and shipped:
            _need(isinstance(command, list) and all(isinstance(c, str) for c in command), f"{what}: command is a list")
        else:
            command = _line(command, f"{what}: command", 500)
            _need(not re.search(r"[\"'`$|&;<>()\\*?]", command), command, "quotes")
            if kind == "inside":
                words = command.replace("{", "{{").replace("}", "}}").split()
                _need(re.fullmatch(r"python3?", words[0]) and len(words) > 1, command, "python")
                command = ["{python}", *words[1:]]
        out.append({"id": row["id"], "label": _line(row.get("label", row["id"]), f"{what}: label", 60), "command": command, "effect": row["effect"],
                    "judged": row.get("judged", True) is not False})
    return out


def _settings(rows, hidden=False):
    _need(isinstance(rows, list) and len(rows) <= 30, "settings: a list of at most 30")
    out = []
    for row in rows:
        _need(isinstance(row, dict) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,60}", str(row.get("key", ""))), "settings: key is the name of an environment variable, in capitals")
        what, row = f"settings, {row['key']}", {k: v for k, v in row.items() if v is not None}   # null is the same as not there
        _need(not re.match(r"(PATH|LD_|DESK|RUN_|IFS|ENV|HOME|SHELL|PYTHON)", row["key"]), f"{what}: this name is not for a setting")
        secret = bool(re.search(r"KEY|TOKEN|PASS|SECRET", row["key"]))
        _need(not secret or hidden, f"{what}: a secret stays in the tool's own container")
        _need(not secret or row.get("type") == "secret", f"{what}: its type is secret, so that it is shown nowhere")
        _need(row.get("type", "text") in ("text", "number", "choice", "switch", *(("secret",) if hidden else ())), f"{what}: type is text, number, choice or switch")
        if row.get("type") == "switch":
            _need(row.get("default", False) in (True, False, "true", "false", ""), f"{what}: default is true or false")
            row = {**row, "default": {True: "true", False: "false"}.get(row.get("default", ""), row.get("default", ""))}
        one = {"key": row["key"], "label": _line(row.get("label", row["key"]), f"{what}: label", 80), "type": row.get("type", "text"),
               "default": _line(str(row.get("default", "")), f"{what}: default", 200, empty=True), "help": _line(row.get("help", ""), f"{what}: help", 300, empty=True)}
        if one["type"] == "choice":
            _need(isinstance(row.get("choices"), list) and 1 <= len(row["choices"]) <= 30, f"{what}: choices is a list")
            one["choices"] = [_line(str(c), f"{what}: choices", 100) for c in row["choices"]]
        if one["type"] == "number":
            one["min"], one["max"] = _number(row.get("min", 0), f"{what}: min", -10**9, 10**9), _number(row.get("max", 10**9), f"{what}: max", -10**9, 10**9)
        try:
            settings({"settings": [one]}, {one["key"]: one["default"]})   # a run is given it, so it has to be a good one
        except Wrong as error:
            raise Wrong(f"{what}: default: {error}") from None
        out.append(one)
    return out


def _suggested(row, actions):
    if not row:
        return {"action": next((a["id"] for a in actions if a["effect"] != "deletes"), ""), "time": "03:30", "days": list(range(7))}
    return schedule(row, actions)


def schedule(row, actions) -> dict:
    """A time of day, the days (0 is Monday) and one action, which may not be one that deletes."""
    _need(isinstance(row, dict), "schedule: not an object")
    action = next((a for a in actions if a["id"] == row.get("action")), None)
    _need(action, "schedule: no such action")
    _need(action["effect"] != "deletes", "schedule: an action that deletes is started by hand only")
    _need(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(row.get("time", ""))), "schedule: the time is like 03:30")
    days = row.get("days", list(range(7)))
    _need(isinstance(days, list) and days and all(isinstance(d, int) and 0 <= d <= 6 for d in days), "schedule: at least one day, 0 is Monday", "no_day")
    return {"action": action["id"], "time": row["time"], "days": sorted(set(days))}


def _result(row, shipped):
    _need(isinstance(row, dict), "result: not an object")
    out = {"ok_codes": row.get("ok_codes", [0])}
    _need(isinstance(out["ok_codes"], list) and all(isinstance(c, int) and 0 <= c <= 255 for c in out["ok_codes"]), "result: ok_codes is a list of numbers")
    for key in ("started", "finished", "failed", "warning") + (("stamp",) if shipped else ()):
        if row.get(key):
            out[key] = _line(row[key], f"result: {key}", 200)
    facts = row.get("facts", [])
    _need(isinstance(facts, list) and len(facts) <= 8, "result: facts is a list of at most 8")
    out["facts"] = [{"label": _line(f.get("label"), "result: label of a fact", 60), "find": _line(f.get("find"), "result: find of a fact", 200)} for f in facts if isinstance(f, dict)]
    if shipped:
        for text in [out.get(k) for k in ("started", "finished", "failed", "warning", "stamp")] + [f["find"] for f in out["facts"]]:
            re.compile(text or "")
    return out


def _words(table):
    _need(isinstance(table, dict), "words: not an object")
    return {str(k): {str(a)[:300]: str(b)[:600] for a, b in v.items()} for k, v in table.items() if re.fullmatch(r"[a-z]{2,3}", str(k)) and isinstance(v, dict)}


def say(description, text, language) -> str:
    """A text of a description in a language, or as it was written."""
    return description["words"].get(language, {}).get(text, text)


def number_of(name) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9-]{0,40}", str(name)))


def shipped(folder=HERE) -> dict:
    """Those that come with the program: a folder each, with addon.json and its translations beside it."""
    out = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name, "addon.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                table = json.load(f)
            table["words"] = {}
            for other in os.listdir(os.path.dirname(path)):
                if found := re.fullmatch(r"addon\.([a-z]{2,3})\.json", other):
                    with open(os.path.join(folder, name, other), encoding="utf-8") as f:
                        table["words"][found.group(1)] = json.load(f)
            out[name] = check(table, shipped=True)
    return out


def settings(description, values: dict) -> dict:
    """What was filled in, as text, checked against the description. An empty one is left out, unless it says that a
    default is not wanted."""
    known = {s["key"]: s for s in description["settings"]}
    _need(isinstance(values, dict) and set(values) <= set(known), "settings: there is one the description does not have")
    out = {}
    for key, value in values.items():
        rule = known[key]
        if rule["type"] == "switch":
            _need(value in (True, False, "true", "false", ""), f"{key}: on or off")
            value = {True: "true", False: "false"}.get(value, value)
        value = _line(str(value), key, 500, empty=True)
        if not value:
            if rule["default"]:
                out[key] = ""
            continue
        if rule["type"] == "number":
            _need(re.fullmatch(r"-?\d{1,10}", value) and rule["min"] <= int(value) <= rule["max"], f"{key}: {rule['min']} – {rule['max']}", "out_of_range")
        if rule["type"] == "choice":
            _need(value in rule["choices"], f"{key}: one of " + ", ".join(rule["choices"]))
        out[key] = value
    return out


def compose(name, description, desk, token) -> str:
    """What goes into the tool's own compose file so that it is run from here. Every value is a YAML string in quotes
    of plain ASCII, so that nothing in a description can add a line of its own."""
    def quoted(text):
        return '"' + "".join(c if " " <= c <= "~" and c not in '"\\' else "\\" + c if c in '"\\' else f"\\U{ord(c):08x}" for c in str(text).replace("$", "$$")) + '"'
    lines = ["services:", f"  {name}:", f"    image: {quoted(description['image'])}", '    entrypoint: ["/bin/sh", "/runner.sh"]', "    restart: unless-stopped", "    environment:",
             f"      DESK: {quoted(desk)}", f"      DESK_TOOL: {quoted(name)}", f"      DESK_TOKEN: {quoted(token)}"]
    for action in description["actions"]:
        lines.append(f"      RUN_{action['id']}: {quoted(action['command'])}")
    if description["settings"]:
        lines.append(f"      RUN_SETTINGS: {quoted(' '.join(s['key'] for s in description['settings']))}")
    return "\n".join([*lines, "    volumes:", '      - "./runner.sh:/runner.sh:ro"']) + "\n"


def published(description) -> str:
    """The description as an addon.json for the tool's own repository."""
    table = {k: description[k] for k in ("name", "about", "changes", "home", "page", "written_for") if description.get(k)}
    if description["kind"] == "container":
        table["run"] = {"in": "container", "image": description["image"]}
        table["actions"] = [{k: a[k] for k in ("id", "label", "command", "effect")} for a in description["actions"]]
    for key in ("settings", "watch", "stop_warning"):
        if description.get(key):
            table[key] = description[key]
    if not description["alone"]:
        table["alone"] = False
    if description["kind"] != "link":
        table["limit_minutes"] = description["limit_minutes"]
        table["result"] = description["result"]
    return written(table)


def written(table) -> str:
    return json.dumps(table, ensure_ascii=False, indent=2) + "\n"


# ---- a repository on GitHub

class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def github(address, limit=200_000, accept="application/vnd.github+json, text/plain"):
    host = urllib.parse.urlsplit(address).hostname
    _need(host in ("raw.githubusercontent.com", "api.github.com"), "only GitHub is read")
    request = urllib.request.Request(address, headers={"User-Agent": "nas-mediacontrol", "Accept": accept})
    try:
        with urllib.request.build_opener(_Stay).open(request, timeout=15) as answer:
            return answer.read(limit).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        if error.code in (404, 301, 302, 307, 308):
            return None
        raise Wrong(str(error.code), "github_wait" if error.code in (403, 429) else "github_silent") from None
    except (OSError, http.client.HTTPException):
        raise Wrong("", "github_silent") from None


def _beside(get, address) -> dict:
    """The translation beside a description. One that is not to be had just now, or is damaged, leaves the English."""
    try:
        return _words({"en": json.loads((get(address) or "{}").removeprefix("\ufeff"))}).get("en", {})
    except (ValueError, TypeError, RecursionError):   # Wrong is a ValueError
        return {}


def repository(address, get=github, languages=("ar",)) -> dict:
    """What can be known about a repository without running anything of it: {"id", "ready", "description"}.
    With an addon.json the description is ready, and "table" is the file as it was read. Without one, what its Dockerfile and compose file say is a guess for a
    person to correct."""
    found = re.fullmatch(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?(?:/.*)?", str(address).strip()[:500])
    _need(found, "", "not_github")
    owner, repo = found.groups()
    _need(repo not in (".", ".."), "", "not_github")
    raw = f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/"
    name = re.sub(r"[^a-z0-9]+", "-", repo.lower()).strip("-")[:40] or "tool"
    name = name if name[0].isalpha() else f"tool-{name}"[:40]
    text = get(raw + "addon.json")
    if text is not None:
        try:
            table = json.loads(text)
            _need(isinstance(table, dict), "it is not an object")
            words = table.get("words") or {}
            _need(isinstance(words, dict), "words: an object")
            with concurrent.futures.ThreadPoolExecutor(4) as some:
                for language, beside in zip(languages, some.map(lambda x: _beside(get, f"{raw}addon.{x}.json"), languages)):
                    if beside:
                        words[language] = {**(words.get(language) or {}), **beside}
            table["words"] = words
        except (ValueError, TypeError) as error:
            raise Wrong(f"addon.json: {error}") from None
        table.setdefault("home", f"https://github.com/{owner}/{repo}")
        return {"id": name, "ready": True, "description": check(table), "table": table}
    about = get(f"https://api.github.com/repos/{owner}/{repo}")
    _need(about is not None, "", "no_repository")
    about = json.loads(about)
    draft = {"name": repo, "about": CONTROL.sub(" ", str(about.get("description") or ""))[:300], "home": f"https://github.com/{owner}/{repo}", "image": "", "command": ""}
    draft["command"], draft["awkward"] = start_command(get(raw + "Dockerfile") or get(raw + "docker/Dockerfile") or "")
    if (get(raw + "requirements.txt") or "").strip():   # a Python project can be set up in the desk, without a container
        words = draft["command"].split()
        at = next((i for i, w in enumerate(words) if re.fullmatch(r"(\S*/)?python[0-9.]*", w)), None)
        command = "" if at is None else " ".join(["python", *(re.sub(r"^/.*/", "", w) for w in words[at + 1:] if w != "-u")])
        draft["inside"] = {"repository": f"{owner}/{repo}", "requirements": "requirements.txt", "command": command if command != "python" else ""}
    for file in ("compose.yaml", "docker-compose.yml", "docker-compose.yaml", "compose.yml"):
        images = [line.strip()[6:].partition("#")[0].strip(" \t\"'") for line in (get(raw + file) or "").splitlines() if len(line) < 500 and line.strip().startswith("image:")]
        if images and re.fullmatch(r"[A-Za-z0-9][\w./:@-]*", images[0]):
            draft["image"] = images[0]
            break
    return {"id": name, "ready": False, "description": draft}


def start_command(dockerfile) -> tuple[str, bool]:
    """The command a Dockerfile starts, on one line, and whether it needs a script of its own because it would not
    survive being split at its spaces."""
    # Line by line and without a pattern: a file made for it can keep a pattern busy for minutes.
    parts, before = {}, ""
    for line in dockerfile.splitlines():
        line, before = (before + " " + line.strip())[:4000].strip(), ""
        if line.endswith("\\"):
            before = line[:-1]
            continue
        what, _, value = line.replace("\t", " ").partition(" ")
        what, value = what.upper(), value.strip()
        if what in ("ENTRYPOINT", "CMD") and value:
            try:
                value = json.loads(value)
            except ValueError:
                value = value.split()
            parts[what] = [str(v) for v in value] if isinstance(value, list) else []
            if what == "ENTRYPOINT":
                parts.pop("CMD", None)
    words = parts.get("ENTRYPOINT", []) + parts.get("CMD", [])
    while words and re.search(r"(^|/)(tini|dumb-init)$", words[0]):   # they only look after other processes
        words = words[1:]
        while words and words[0].startswith("-"):
            words = words[1:]
    if words and words[-1] == "--":   # what is given when the container is started would follow
        words = words[:-1]
    line = " ".join(words)
    return line[:500], bool(re.search(r"[\"'`$|&;<>()\\*?]", line)) or any(re.search(r"\s", w) for w in words)
