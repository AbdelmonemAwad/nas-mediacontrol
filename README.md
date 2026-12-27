# NAS MediaControl

One page for the films, series and music on your NAS. It finds what is incomplete, only dubbed or another episode, and puts
it right with a button; deals with the downloads that never reached the library; controls Plex, Radarr, Sonarr, Lidarr,
Transmission and the other programs around them; and sets up and runs further tools. It is also a package for Synology.

The **library check** it runs every night is a program of its own, for the command line: it reads what Radarr and Sonarr
know and lists what is wrong on a page and, through Kometa, in a collection inside Plex. It changes nothing.

<p>
  <a href="https://github.com/AbdelmonemAwad/nas-mediacontrol/actions/workflows/checks.yml"><img alt="checks on main" src="https://img.shields.io/github/actions/workflow/status/AbdelmonemAwad/nas-mediacontrol/checks.yml?branch=main&amp;style=flat-square&amp;label=checks"></a>
  <a href="LICENSE"><img alt="licence: GPL-3.0-or-later" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-blue.svg?style=flat-square"></a>
</p>

A file can play well, carry the right name, and still be half of the film. Radarr and Sonarr hold what is
needed to notice: the length each file has, the length it should have, its audio languages, the day it
arrived and the day it was first shown. The library check compares them.

> [!NOTE]
> **Official source and credit.** This program is written by Abdelmonem Awad, and this repository is its
> official source. Use it, change it and share it under the GNU General Public License: every copy keeps
> the copyright lines, and whoever passes on a changed version says what was changed and gives its source
> under the same licence.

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

## What it does not do

- The check changes nothing: no file, and nothing in Radarr, Sonarr or Plex. It downloads and deletes nothing.
  NAS MediaControl changes something in another program only when you press a button, and asks again before one that replaces
  or deletes a file.
  Other tools do what they do; it says so before it starts one.
- It does not watch the video. A wrong film of the right length, in the right language, passes.
- A film whose listed length is wrong is named although the file is right; see [Leaving files out](#leaving-files-out).

## The page

Light or dark, for a phone or a desktop, in twelve languages: English, Arabic, Chinese (simplified), Dutch, French, German,
Italian, Polish, Portuguese (Brazil), Russian, Spanish and Turkish. The first visit takes the language of the browser, and the
settings change it.

- **Home.** A plan for the day: the step that does most for the library, the ones after it, and how many are done. Below it
  what waits, how the tools ran in the night, hour by hour, where the space went, and what came in last.
- **Repairs.** Each finding with its film, what you have and what is wanted. When a better copy has come already and Radarr did
  not take it, *Take it in* puts it in place of the present one, after a question that names the new file and what is
  worse in it or not known. Otherwise *Find a better one* shows what the indexers
  have, the original language first. *My copy is fine* leaves a file out until it changes, *Not now* for 30 days. Films
  many people love, in a poor copy, are listed too.
- **Film series.** Which parts are missing, those with one part missing first, and a button that adds it to Radarr.
- **Downloads.** Finished downloads of films, series and music that never reached the library, by their reason, each with the
  tracker it came from. *Look into it* opens one: what is in it, what the server says, its length, sound and picture beside
  those of your copy, and what is best done. From there it is taken in, unpacked, verified, recognised or deleted. Several
  films at once can be taken in, and several downloads of any kind hidden or deleted.
- **Torrents.** All of Transmission: search, filters by state, tracker and label, start, pause, verify, move, label, limit and
  remove; the files, trackers and peers of each; adding links and files; and its settings.
- **Apps.** Transmission, Radarr, Sonarr, Lidarr, Prowlarr, Bazarr, Jackett, SABnzbd, slskd and Plex: what each is doing,
  what is wrong with it, and its everyday actions. Every program is optional, and its key is typed in once. Of Plex, every
  library you tick is shown - films, series, music and photos - and one you leave out is never read.
- **Private trackers are guarded.** They punish whoever stops sharing. So a torrent of a private tracker, and any other one
  that uses the same files, is never paused, verified, deleted, moved or limited by the app. Only a speed limit for
  everything reaches it too. The settings of the torrents page can guard more trackers, or free one.
- **Tonight.** Three films you have for the time and the mood you have. With Plex in the settings and its film
  libraries ticked there, none you have seen.
- **Space.** What takes it, what came in each day, and how long it lasts at that pace.
- **Tools.** Python projects from GitHub are set up inside the app, without a container: Kometa and ImageMaid are described
  already, any other joins with a short description. Tools in containers are started, watched or linked. Those that
  change something run one after another: [docs/addons.md](docs/addons.md).
- **Logs.** One lists everything the app was asked to do and how it ended: done, done in part, not carried out or failed,
  with the reason in plain words, what can be done about it, and the server's own answer. The other lists every fault: a
  program that stopped answering, since when and until when, an answer that was an error, a fault in the app itself. Above
  them stands how every program answered in each of the last 24 hours. Both can be searched, saved as a text file and
  cleared. They stay on your machine, and no key or password gets into them.
- **What went wrong.** A tool that says it failed and still ends with code 0 is shown as failed. A run that missed its
  time, never finished or went silent is named. If you like, one message in the morning, with counts and no titles.
- **A disk that is missing** makes a library look small and clean: when the number of films or episodes falls by more
  than a fifth, the new findings wait until you say that it is right.

Plex has no place for pages of other programs, so it is a page of its own. On a Synology NAS it is a package:
[docs/synology.md](docs/synology.md). Anywhere else with Python 3.10 or newer; to set up tools inside it, 3.10.12, 3.11.4
or newer with `pip`:

```sh
python3 -m mediacontrol --data /path/to/a/private/folder     # then http://localhost:8780
```

## The check from the command line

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

### Inside Plex

`--kometa DIR` also writes `library_check_films.yml` and `library_check_shows.yml`: one collection each, "Needs
a look", with what is at the *replace* level. Name them under `collection_files` of the film and the series
library in [Kometa](https://kometa.wiki)'s own configuration, and the collection is updated at each of its
runs. When nothing is left at that level, the file tells Kometa to remove the collection. The collection's name
is in the language of `--lang`, or of `--kometa-lang` when that is given; another name is another collection, and
the first one stays in Plex until you remove it.

### Leaving files out

What you have looked at and found right goes into a JSON file given with `--ignore`, by the number Radarr
gives the film and Sonarr gives the episode file - `id` and `file_id` in `report.json` - with the codes of the
findings that are not faults:

```json
{"films": {"12": ["short"]}, "files": {"345": ["short", "before_release"]}}
```

Two more groups may stand beside them. `film_files` is by the number of the film's file, the `file_id` of a film in
`report.json`, so that a file put in its place is judged again. `gaps` is by series and season with the episodes
known to be missing, `{"gaps": {"3:1": [4]}}`; another one that goes missing is still named.

## What is tested

- The tests run the program from end to end against a stand-in Radarr and Sonarr, on Python 3.10 and 3.14,
  at every change.
- The program was run on the answers of a real Radarr 6.4 and Sonarr 4.0 with several thousand films and
  episodes, saved first and then served to it from the same computer, on Python 3.11.
- 69 films of that library with a short length had been reviewed by hand before. Of the 43 that were faulty,
  37 were put at *replace* and 6 at *look at*. Of the 26 that were right - mostly another cut, or a wrong
  listed length - 7 were put at *replace* for their length and 19 at *look at*. So look at a file before you
  replace it, and leave out what is right.
- NAS MediaControl: its schedules with a clock moved by hand, its requests, the script that joins a tool with dash, bash and
  BusyBox, and the finished Synology package, at every change. By hand: the pages in a current browser, in
  English and Arabic and at the width of a phone, with the findings of the library named above; and the images of Kometa and
  ImageMaid with an empty configuration.
- What the app does with downloads and with other programs: at every change, against stand-ins of Transmission, Lidarr,
  Prowlarr, Bazarr, Jackett, SABnzbd, slskd and Plex. Reading only, what it asks was also compared with the answers of a
  real Transmission 4.1, Lidarr 3, Prowlarr 2.6, Bazarr 1.6 and Jackett. What it reads of a film was held against ffprobe
  with some 25 files made for it, and what it unpacks against archives packed by WinRAR.
- The package on DSM 7.2.1: version 0.2.0 was installed and checked the library named above there, and versions 0.3.0 and
  0.4.0 were each installed over the one before. The sign-in, the servers, the schedule, what was found and what was left
  out all stayed, the pages read that library, and a search for a better copy listed what Radarr's indexers have.
- The two collection files, read by Kometa 2.5.5 from a folder, made their collections in a real Plex.
- **Not tested yet:** a tool set up inside the app on DSM, a file taken into a real Radarr, Sonarr or Lidarr from the
  page, a download deleted or unpacked on a real server, a change made in Transmission or one of the other programs from
  the page, SABnzbd, slskd and Plex themselves, the collection files read by Kometa from their address, and a whole run of
  Kometa started from the page. The texts in the ten languages besides English and Arabic have been compared with the
  English one by one, and not yet read by anybody whose language it is: corrections are welcome.

## Licence

Copyright (c) 2026 Abdelmonem Awad. GNU General Public License, version 3 or later - see [LICENSE](LICENSE);
Radarr and Sonarr are under version 3 of the same licence. Not affiliated with Plex, Radarr, Sonarr or Kometa, whose names belong
to their owners.
