# The library check

A file can play well, carry the right name, and still be half of the film. Radarr and Sonarr hold what is needed to
notice: the length each file has, the length it should have, its audio languages, the day it arrived and the day it was
first shown. The check compares them, and changes nothing: it downloads and deletes nothing, and sends GET requests only.

NAS MediaControl runs it every night, once its schedule is switched on, and shows what it finds under **Repairs**, for the films and for
the series. It looks at both, also while one of them is [switched off](../README.md#sections) on the pages. It is also a program of its own, for the
command line.

[What it finds](#what-it-finds) · [What it cannot know](#what-it-cannot-know) · [How well it does](#how-well-it-does) · [From the command line](#from-the-command-line) · [Inside Plex](#inside-plex) · [Leaving files out](#leaving-files-out)

## What it finds

| Finding | Code | When |
|---|---|---|
| **Incomplete** | `short` | A film under 70 % of its listed length and at least 15 minutes short; under 86 % and 12 minutes is only *look at*, since another cut gives the same figure. An episode under 60 % and 6 minutes, or 80 % and 8 minutes for *look at*, of its listing **and** of the usual length of its season; with only one of the two known it is *look at*. |
| **Another episode** | `other_episode` | The file name carries the title of a different episode of the same series. |
| **Another series** | `other_series` | Every file of a season, five or more, runs 15 to 60 % longer than listed, all by about as much. Only *look at*: often the files belong to another series of the same name. |
| **Swapped names** | `swapped` | Two files carry each other's title. Only *look at*: both episodes are there, and it is often the listing that changed its order. |
| **Dub only** | `dub_only` | Every audio track names its language, and none is the original language. |
| **Too early** | `before_release` | The file arrived before the first showing. Alone it is only *look at*; with a fault found in the same episode it counts as certain. |
| **Unreadable** | `unreadable` | Radarr or Sonarr could read no length from the file. |
| **Too long** | `long` | A film over 1.7 times its listed length and at least 40 minutes longer. |
| **Dub first** | `dub_first` | The original language is there, but not as the first track. |
| **Two in one file** | `two_in_one` | An episode file about as long as two. |
| **Seasons with gaps** | | One or two aired episodes, or up to a third, missing from a season of which more than half is there. An episode counts as there when the file before it is long enough to hold both. |

Each file gets one of three levels: *replace*, *look at*, *good to know*.

Left alone, because nothing sure can be said: the length of films listed under 40 minutes and of specials, and
the sound of files with an unnamed track or with a language the program does not know.

## What it cannot know

- It does not watch the video. A wrong film of the right length, in the right language, passes.
- A film whose listed length is wrong is named although the file is right; see [Leaving files out](#leaving-files-out).

## How well it does

69 films of a real library with a short length had been reviewed by hand before. Of the 43 that were faulty, 37 were put
at *replace* and 6 at *look at*. Of the 26 that were right - mostly another cut, or a wrong listed length - 7 were put at
*replace* for their length and 19 at *look at*. So look at a file before you replace it, and leave out what is right.

## From the command line

Python 3.10 or newer, with nothing to install. On Linux or macOS:

```sh
git clone https://github.com/AbdelmonemAwad/nas-mediacontrol
cd nas-mediacontrol
export RADARR_URL=http://192.168.1.10:7878 RADARR_KEY_FILE=/path/to/radarr.key
export SONARR_URL=http://192.168.1.10:8989 SONARR_KEY_FILE=/path/to/sonarr.key
python3 -m library_check --out report
```

In PowerShell on Windows, set them with `$env:RADARR_URL = "http://192.168.1.10:7878"` and so on, and run
`py -m library_check --out report`.

Open `report/report.html`; `report/report.json` has the same findings for other programs, with the numbers and
full paths of the files. Either server may be left out. A key file is plain text and holds the API key from
the server's Settings, General; `RADARR_KEY` and `SONARR_KEY` take the key itself. `--lang ar` writes the page
in Arabic, right to left; the other languages are `de`, `es`, `fr`, `it`, `nl`, `pl`, `pt`, `ru`, `tr` and `zh`.

`--save DIR` keeps what was read, and `--load DIR` checks that copy again without the servers. `--result FILE`
writes the findings once more with every text in every language, for a program that shows them.

A server that is named and answers with no file at all stops the run, and nothing is written: after a restore, or
with a disk missing, an empty answer would otherwise take back everything found before.

## Inside Plex

`--kometa DIR` also writes `library_check_films.yml` and `library_check_shows.yml`: one collection each, "Needs
a look", with what is at the *replace* level. Name them under `collection_files` of the film and the series
library in [Kometa](https://kometa.wiki)'s own configuration, and the collection is updated at each of its
runs. When nothing is left at that level, the file tells Kometa to remove the collection. The collection's name
is in the language of `--lang`, or of `--kometa-lang` when that is given; another name is another collection, and
the first one stays in Plex until you remove it.

## Leaving files out

What you have looked at and found right goes into a JSON file given with `--ignore`, by the number Radarr
gives the film and Sonarr gives the episode file - `id` and `file_id` in `report.json` - with the codes of the
findings that are not faults:

```json
{"films": {"12": ["short"]}, "files": {"345": ["short", "before_release"]}}
```

Two more groups may stand beside them. `film_files` is by the number of the film's file, the `file_id` of a film in
`report.json`, so that a file put in its place is judged again. `gaps` is by series and season with the episodes
known to be missing, `{"gaps": {"3:1": [4]}}`; another one that goes missing is still named.
