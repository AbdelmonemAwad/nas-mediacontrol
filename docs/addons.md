# Describing a tool: addon.json

NAS MediaControl sets up, runs, watches or links other tools. What it needs to know about one stands in a short file, `addon.json`.
Put it into the repository of the tool, and the repository's address is enough to add it. For a tool of somebody else,
fill in the same things on the page *Add a tool*; the page then shows the file, for its author.

A repository cannot be run by its address alone. Nothing in it says for certain which command does the work, what that
command changes, and how it says that it failed. For a Python project the page proposes what it could read from the
files; a person corrects it, and nothing is downloaded before somebody presses *Install*.

## Four ways to join

| | What it needs | What you get |
|---|---|---|
| **Set up inside the app** (`"run": {"in": "desk"}` and `install`) | a Python project on GitHub | the same as below, without a container; updates and the way back |
| **Run from here** (`"run": {"in": "container", ...}`) | its own container, and a few lines in its compose.yaml | start, stop, schedule, output, history, findings |
| **Watched** (`"watch": {...}` and no `run`) | a log file the account `librarydesk` may read | when it ran, how it ended, its output |
| **Link** (`"page"` alone) | the address of its page | whether it is up, and the way to it |

## A project inside the app

```json
{
  "name": "Sweeper",
  "about": "Finds folders with nothing in them.",
  "changes": "It only counts.",
  "home": "https://github.com/someone/sweeper",
  "run": {"in": "desk"},
  "install": {
    "repository": "someone/sweeper", "requirements": "requirements.txt", "keep": ["config"],
    "env": {"PLEX_URL": "{plex_url}", "PLEX_TOKEN": "{plex_key}", "SWEEPER_DATA": "{data}"}
  },
  "actions": [{"id": "look", "label": "Look", "command": "python sweep.py --dry-run", "effect": "none"}],
  "settings": [{"key": "SWEEPER_TOKEN", "label": "Its own key", "type": "secret"}],
  "result": {"finished": "folders looked at"}
}
```

> [!WARNING]
> **What is set up here runs as the app itself.** On the NAS that is the account `librarydesk`, and there is no wall
> between the two: such a program can read everything the app keeps, the keys of Radarr, Sonarr and Plex among it, and
> everything that account may read. It is handed only the values its description names, but that is order, not
> protection. Set up what you trust. For the rest use a container.

*Install* gets the archive of the project from GitHub and its packages from PyPI, puts both into a folder of their own
and starts the tool once in a way that only makes it speak, when its description says how. Only then does it count as
installed. *Update* sets up the newest release beside the present one, which stays as the way back until the next
update. *Uninstall* removes both and keeps the tool's settings, its schedule and its own data for the next time; a tick
in the question deletes those as well, with its keys. For a project that does not ship with the app, the password is asked for again before anything is downloaded.

| Key of `install` | Meaning |
|---|---|
| `repository` | `owner/name` on GitHub. |
| `commit`, `version` | The full number of a commit, and the name shown for it. Without `commit` the newest release is taken, or the newest commit when there are no releases. |
| `requirements` | The place of its requirements file, if it has one. Other lists it names with `-r` or `-c` are read too. |
| `keep` | Folders in the project that the tool writes into. They outlive its updates. |
| `env` | Environment variables for each run. `{radarr_url}`, `{radarr_key}`, the same for `sonarr` and `plex`, and `{data}`, a folder of its own, are filled in. |

`command` begins with `python`. A setting may be a `secret` here: it is kept with the keys of the app and shown nowhere.

What cannot be set up: a project that is not Python, one that needs other programs beside it (`ffmpeg`, `git`), and one
with a package that has to be compiled, since there is no compiler on a NAS. Packages come as they are ready made for
the Python of the app; when a new version of the app brings another Python, the page asks to install the tool again.

*Kometa* and *ImageMaid* are described already, each at the release it was tried with. For Kometa the page writes the
configuration itself: badges for the rating, the genres and the resolution, and the collection with the findings of the
check. With a `config.yml` of your own, leave Kometa in its container and connect that.

## A tool in a container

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
| `settings` | Environment variables the page may set for a run. `type`: `text`, `number`, `choice` (with `choices`) or `switch`, and `secret` for a tool inside the app. A `default` (`true` or `false` for a switch) is what the page shows and what a run is given until something else is saved; without one, or when the field is emptied, the variable is not set and the tool uses its own. For a container, a name with KEY, TOKEN, PASS or SECRET in it is refused: secrets stay in it. |
| `schedule` | What is suggested: `action`, `time`, `days` (0 is Monday). Nothing starts by itself until it is switched on. |
| `alone` | `false` when it may run beside another tool. Otherwise it waits: two tools that change posters in Plex at once undo each other. |
| `limit_minutes` | After this long the page says that it takes longer than usual. A tool inside the app is ended after three times as long, and not before a day has passed, since one that hangs would keep the others waiting. A container is never stopped for its time. |
| `stop_warning` | One line shown before it is stopped. |
| `watch` | `file`: where its log is, inside its own folder. `quiet_minutes`: after so long without a new line a run is over; 60 when `finished` is given in `result`, otherwise 10. |
| `result` | See below. |
| `words` | Translations: `{"ar": {"English text": "..."}}`. In a repository they may stand beside the file, one for each language: `addon.ar.json`, `addon.de.json` and so on, with the two letters the app uses. |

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
below). `facts` takes what follows a text up to the end of the line or a `|`. The descriptions that come with the
app use regular expressions there; one that is added cannot, since a pattern can be written that never comes to an end.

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
entered in the settings. That server also says which [section](../README.md#sections) the row belongs to: `radarr` the films, `sonarr` the
series, `lidarr` the music. Only then can it be left out while the section is switched off; a row without such a link is
always shown. Findings count only when the run ended well, and a file larger than 20 MB is left out. When a count in
`facts` that has a `code` falls by more than a fifth, the new findings wait until a person has said that the number is
right.

## What is in the container

`runner.sh` becomes the container's start command. Every few seconds it asks the app whether there is something to do,
runs the command that stands in **its own** compose.yaml, and sends back what it prints. The app sends the name of an
action and values for the variables listed there, never a command. The script needs `sh` with its usual small
programs, as every image with a Debian, Alpine or BusyBox in it has them, and one of `curl`, `wget` or `python3`.

Stopping a run ends the container, so that nothing the tool started is left behind; `restart: unless-stopped` brings it
back. The tool is asked to end and has twenty seconds for it, or six when Docker itself stops the container. When the app
is away the tool finishes its work and reports afterwards, however long that takes; only a container that is stopped in
the meantime loses what it had to say.

Tried with dash, bash and BusyBox, each with curl, wget and python3, and in the images of Kometa and ImageMaid of
December 2026 - there with an empty configuration, so up to the point where they ask for Plex.
