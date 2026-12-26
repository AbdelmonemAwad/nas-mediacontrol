# Describing a tool: addon.json

Library Desk runs, watches or links other tools. What it needs to know about one stands in a short file, `addon.json`.
Put it into the repository of the tool, and the repository's address is enough to add it. For a tool of somebody else,
fill in the same things on the page *Add a tool*; the page then shows the file, for its author.

A repository cannot be run by its address alone. Nothing in it says for certain which command does the work, what that
command changes, and how it says that it failed; and running unknown code from the internet on the machine that holds
your library is not something a page should do because somebody pasted a link. So the desk never downloads or runs
code. The tool has its own container, which you make, and the desk tells it when to start.

## Three ways to join

| | What it needs | What you get |
|---|---|---|
| **Run from here** (`"run": {"in": "container", ...}`) | its own container, and a few lines in its compose.yaml | start, stop, schedule, output, history, findings |
| **Watched** (`"watch": {...}` and no `run`) | a log file the account `librarydesk` may read | when it ran, how it ended, its output |
| **Link** (`"page"` alone) | the address of its page | whether it is up, and the way to it |

## An example

```json
{
  "name": "Sweeper",
  "about": "Finds folders with nothing in them.",
  "changes": "With Remove, it deletes empty folders.",
  "home": "https://github.com/someone/sweeper",
  "run": {"in": "container", "image": "someone/sweeper:2"},
  "actions": [
    {"id": "look", "label": "Look", "command": "python3 /app/sweep.py --dry-run", "effect": "none"},
    {"id": "remove", "label": "Remove", "command": "python3 /app/sweep.py", "effect": "deletes"}
  ],
  "settings": [{"key": "SWEEP_DEPTH", "label": "How deep", "type": "number", "min": 1, "max": 9, "default": 3}],
  "schedule": {"action": "look", "time": "05:00", "days": [6]},
  "result": {"finished": "folders looked at", "failed": "cannot continue", "facts": [{"label": "Empty", "find": "empty folders:"}]}
}
```

| Key | Meaning |
|---|---|
| `name`, `about` | One line each. |
| `changes` | What it changes, in one sentence. It is shown before a start; needed for a tool that is run from here. |
| `home`, `page` | The project's address; the address of the tool's own page. |
| `actions` | Up to 12. `id`: small letters, digits, `_`. `command`: split at its spaces and started without a shell, so quotes, pipes and `$` are refused; put those into a script in the tool's folder. `effect`: `none`, `changes` or `deletes`. |
| `settings` | Environment variables the page may set for a run. `type`: `text`, `number`, `choice` (with `choices`) or `switch`. A `default` (`true` or `false` for a switch) is what the page shows and what a run is given until something else is saved; without one, or when the field is emptied, the variable is not set and the tool uses its own. A name with KEY, TOKEN, PASS or SECRET in it is refused: secrets stay in the tool's own container. |
| `schedule` | What is suggested: `action`, `time`, `days` (0 is Monday). Nothing starts by itself until it is switched on. |
| `alone` | `false` when it may run beside another tool. Otherwise it waits: two tools that change posters in Plex at once undo each other. |
| `limit_minutes` | After this long the page says that it takes longer than usual. |
| `stop_warning` | One line shown before it is stopped. |
| `watch` | `file`: where its log is, inside its own folder. `quiet_minutes`: after so long without a new line a run is over; 60 when `finished` is given in `result`, otherwise 10. |
| `result` | See below. |
| `words` | Translations: `{"ar": {"English text": "..."}}`. In a repository they may stand beside the file as `addon.ar.json`. |

A text is one line. One with a character that ends a line, turns the direction of the text or cannot be written to a file is
refused, and so is a number that is not one (`NaN`, `Infinity`).

Three rules hold whatever a description says: an action that deletes is never on a schedule, and is started by typing
the tool's name; one that changes something asks first; and what a description says of its own effect is shown as the
word of its author.

## How a run is judged

Many tools end with exit code 0 although they failed. So what a tool prints counts before its exit code:

1. `failed` was printed, or the exit code is not in `ok_codes` (`[0]` when left out): **failed**.
2. `finished` is given and was not printed: **did not finish**.
3. `warning` was printed: **finished, with errors in its log**.
4. Otherwise: **finished**.

These are plain text, looked for as they stand, and so is `started`, which only a tool that is watched may need (see
below). `facts` takes what follows a text up to the end of the line or a `|`. The descriptions that come with Library
Desk use regular expressions there; one that is added cannot, since a pattern can be written that never comes to an end.

### A tool that is watched

Its log is read from where the last run that was told ended, so it makes no difference whether every run writes a new
file or all of them go on in one. A run is over a minute after `finished` was written, or when nothing was written for
`quiet_minutes`. When it began is taken from the time at the start of its first line, if there is one in the form
`2026-01-31 04:00:00`; a container whose clock is in another time zone is allowed for. A tool that is run from here
as well is judged by what it reports, and its log adds nothing.

A tool that also writes between its runs, such as "still waiting" every hour, needs `started` in `result`: the text
its runs begin with. What stands between an end and that text is then no run, whatever it says. The same goes for a
tool that begins again within a minute of its end.

Without `started` a new file is a run. In a file that goes on, what comes after the end of a run is one when it holds
`finished` or `failed`, goes on for more than a minute, or comes after a silence longer than `quiet_minutes`; so a run
that breaks off at its first line is told too. A few words soon after an end are none.

## Findings

A tool can hand over findings, which then stand on the page beside those of the library check. It writes a JSON file to
the path in the environment variable `RESULT_FILE`:

```json
{
  "result": 1,
  "facts": [{"code": "folders", "label": "Folders", "value": 812}],
  "rows": [
    {"group": "folders", "id": "films/Old", "level": "medium", "title": "Old", "where": "films", "file": "films/Old",
     "link": {"url": "http://192.168.1.10:8080/folders/7"},
     "notes": [{"code": "empty", "name": "Empty", "text": "Nothing in it since 2024"}]}
  ]
}
```

`level` is `high` (replace), `medium` (look at) or `info`. `group` (letters, digits, `-` and `_`) and `id` (one line)
name the row and stay the same from run to run. Any text may also be one for each language:
`{"en": "Empty", "ar": "..."}`. A link is an address, or `{"server": "radarr", "path": "/movie/7"}` for the server
entered in the settings. Findings count only when the run ended well, and a file larger than 20 MB is left out. When a
count in `facts` that has a `code` falls by more than a fifth, the new findings wait until a person has said that the
number is right.

## What is in the container

`runner.sh` becomes the container's start command. Every few seconds it asks the desk whether there is something to do,
runs the command that stands in **its own** compose.yaml, and sends back what it prints. The desk sends the name of an
action and values for the variables listed there, never a command. The script needs `sh` with its usual small
programs, as every image with a Debian, Alpine or BusyBox in it has them, and one of `curl`, `wget` or `python3`.

Stopping a run ends the container, so that nothing the tool started is left behind; `restart: unless-stopped` brings it
back. The tool is asked to end and has twenty seconds for it, or six when Docker itself stops the container. When the desk
is away the tool finishes its work and reports afterwards, however long that takes; only a container that is stopped in
the meantime loses what it had to say.

Tried with dash, bash and BusyBox, each with curl, wget and python3, and in the images of Kometa and ImageMaid of
December 2026 - there with an empty configuration, so up to the point where they ask for Plex.
