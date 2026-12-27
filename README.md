<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/readme/banner-light.svg">
  <img src="docs/images/readme/banner-light.svg" alt="NAS MediaControl - The films, series and music on your NAS, looked after from one page" width="100%">
</picture>

<p align="center">
  <a href="https://github.com/AbdelmonemAwad/nas-mediacontrol/releases/latest"><img alt="the newest release" src="https://img.shields.io/github/v/release/AbdelmonemAwad/nas-mediacontrol?style=flat-square&amp;label=release&amp;color=0c7f63"></a>
  <a href="https://github.com/AbdelmonemAwad/nas-mediacontrol/actions/workflows/checks.yml"><img alt="checks on main" src="https://img.shields.io/github/actions/workflow/status/AbdelmonemAwad/nas-mediacontrol/checks.yml?branch=main&amp;style=flat-square&amp;label=checks"></a>
  <a href="LICENSE"><img alt="licence: GPL-3.0-or-later" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-blue.svg?style=flat-square"></a>
  <a href="#requirements"><img alt="Synology DSM 7.2" src="https://img.shields.io/badge/DSM-7.2-0f7bd8.svg?style=flat-square"></a>
  <a href="#requirements"><img alt="Python 3.10 or newer" src="https://img.shields.io/badge/Python-3.10%2B-3776ab.svg?style=flat-square"></a>
  <a href="#screenshots"><img alt="twelve languages" src="https://img.shields.io/badge/languages-12-2da44e.svg?style=flat-square"></a>
</p>

<p align="center">
  <a href="README.ar.md">&#1575;&#1604;&#1593;&#1585;&#1576;&#1610;&#1577;</a> ·
  <a href="docs/synology.md">Synology guide</a> ·
  <a href="docs/library-check.md">Library check</a> ·
  <a href="docs/addons.md">Tools</a> ·
  <a href="docs/testing.md">What was tested</a> ·
  <a href="CHANGELOG.md">Changes</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

A file can play well, carry the right name, and still be half of the film. A better copy can have arrived weeks ago and
never have reached the library. **NAS MediaControl** finds both, puts them right with a button, and controls Plex, Radarr,
Sonarr, Lidarr, Transmission and the programs around them from the same page. It works with Radarr, Sonarr or both. It is a
package for Synology, and runs anywhere else with Python.

![The home page: the plan for the day, with the step that does most for the library first](docs/images/home.png)

<p align="center"><sub>Every film in these pictures is invented, and so are its poster and its tracker.</sub></p>

**Contents:** [What it does](#what-it-does) · [Screenshots](#screenshots) · [Requirements](#requirements) · [Install](#install) · [First steps](#first-steps) · [What the check finds](#what-the-check-finds) · [What it never does by itself](#what-it-never-does-by-itself) · [Security](#security) · [Tested, and not](#tested-and-not) · [Build from source](#build-from-source) · [Licence](#licence)

## What it does

- **A plan for the day.** Home names the step that does most for the library, the ones after it, and how many are done.
- **Finds what is wrong.** Every night, once you switch its schedule on, it compares what Radarr and Sonarr know of each file with
  what the file should be, and lists those that are cut short, only dubbed, another episode or unreadable. Films many people love,
  in a poor copy, are listed too.
- **Puts it right.** *Take it in* uses a better copy that has already arrived. *Find another copy* shows what the indexers have,
  the original language first. *My copy is fine* leaves a file out until it changes.
- **Deals with downloads that got stuck.** Films, series and music that never reached the library, sorted by the reason. Each
  can be looked into - its length, sound and picture beside those of your copy - and then taken in, unpacked, verified,
  recognised or deleted.
- **Controls Transmission**, nearly all of its settings included, and nine more programs: Radarr, Sonarr, Lidarr, Prowlarr,
  Bazarr, Jackett, SABnzbd, slskd and Plex. Radarr or Sonarr is needed to begin with, the others are optional.
- **Guards private trackers.** They punish whoever stops sharing, so their torrents are never paused, deleted, moved, verified
  or limited one by one.
- **Completes film series**, with the ones that lack a single part first.
- **Suggests something for tonight**, three films for the time and the mood you have.
- **Shows where the space went**, what came in each day, and how long the rest lasts at that pace.
- **Runs further tools.** Kometa and ImageMaid are set up inside the app, without a container; other Python projects from GitHub join
  with a short description, and tools in containers can be started or watched.
- **Says why.** One log has everything the app was asked to do and how it ended, another every fault, with the reason in plain
  words and what can be done about it.
- **Sends one message in the morning**, if you like, when something is new or a tool failed: counts and names of tools, no titles.

## Screenshots

<table>
  <tr>
    <td width="50%" valign="top"><b>Repairs</b> - each finding with what you have, what has arrived and what is wanted.<br><br><a href="docs/images/repairs.png"><img src="docs/images/repairs.png" alt="Repairs: a film that is only dubbed, beside the copy that has arrived"></a></td>
    <td width="50%" valign="top"><b>Downloads</b> - what never reached the library, by its reason, with the tracker it came from.<br><br><a href="docs/images/downloads.png"><img src="docs/images/downloads.png" alt="Downloads: four copies that are better than those in the library"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Torrents</b> - all of Transmission: search, filters, files, trackers, limits and settings.<br><br><a href="docs/images/torrents.png"><img src="docs/images/torrents.png" alt="Torrents: speeds, states and three torrents that need a look"></a></td>
    <td valign="top"><b>Apps</b> - what every program is doing, what is wrong with it, and its everyday actions.<br><br><a href="docs/images/apps.png"><img src="docs/images/apps.png" alt="Apps: seven programs with their state, and below them those not connected yet"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Film series</b> - which parts are missing, and a button that adds them to Radarr.<br><br><a href="docs/images/film-series.png"><img src="docs/images/film-series.png" alt="Film series that lack one part"></a></td>
    <td valign="top"><b>Space</b> - what takes it, what would free it, and what came in day by day.<br><br><a href="docs/images/space.png"><img src="docs/images/space.png" alt="Space: films, series and what is free, with a chart of fourteen days"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Log</b> - how every program answered in the last 24 hours, what was asked, and why something failed.<br><br><a href="docs/images/log.png"><img src="docs/images/log.png" alt="Log: one program does not answer, and one order failed with its reason"></a></td>
    <td valign="top"><b>Light as well as dark</b> - it follows your system.<br><br><a href="docs/images/home-light.png"><img src="docs/images/home-light.png" alt="The home page in the light scheme"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>On a phone</b> - the same pages, with the navigation at the thumb.<br><br><a href="docs/images/phone.png"><img src="docs/images/phone.png" alt="Home and downloads on a phone"></a></td>
    <td valign="top"><b>In twelve languages</b> - Arabic from right to left, Chinese (simplified), Dutch, English, French, German, Italian, Polish, Portuguese (Brazil), Russian, Spanish and Turkish.<br><br><a href="docs/images/home-ar.png"><img src="docs/images/home-ar.png" alt="The home page in Arabic"></a></td>
  </tr>
</table>

## Requirements

| | |
|---|---|
| **Synology** | A model with an Intel or AMD processor (`x86_64`) and DSM 7.2 or newer; it was tried on 7.2.1. Models with an ARM processor are not supported: the Python in the package is built for `x86_64` |
| **Anywhere else** | Python 3.10 or newer, and nothing to install. To set up tools inside the app: 3.10.12, 3.11.4 or newer, with `pip` |
| **To begin with** | Radarr, Sonarr or both, with their API keys. Everything else is optional |
| **Space** | About 16 MB to download. A tool set up inside the app needs 3 GB free to begin with |

## Install

### A. Synology package

The package brings its own Python, needs no other package and no container, and runs as an account of its own that can
read none of your shared folders unless you allow it.

1. Download `NAS-MediaControl-<version>-x86_64.spk` from [Releases](https://github.com/AbdelmonemAwad/nas-mediacontrol/releases/latest).
2. **Package Center**, **Manual Install**, choose the file. DSM says that the publisher is unknown, since Synology did not
   sign the package. Its SHA-256 sum is in the file beside it.
3. Open **NAS MediaControl** from the main menu, or `http://<address of the NAS>:8780`, and choose a password **right
   away**: until one is chosen, whoever opens the page first chooses it.

A newer version goes over the one that is there, the same way. The settings and everything it found stay. The whole guide, with the
download folder, the firewall and the collection inside Plex: **[docs/synology.md](docs/synology.md)**.

### B. Any other machine with Python

```sh
git clone https://github.com/AbdelmonemAwad/nas-mediacontrol
cd nas-mediacontrol
python3 -m mediacontrol --data /path/to/a/private/folder     # then http://localhost:8780
```

Choose a password **right away**: until one is chosen, whoever opens the page first chooses it, and the page answers your whole
network unless you add `--host 127.0.0.1`, which keeps it to this computer. `--port` takes another port. The keys of your servers are
kept in the data folder, so nobody else should be able to read it.

The program runs until you stop it with Ctrl+C. For the nightly check, let your system start it as a service. For a newer version, stop
it, run `git pull`, and start it again with the same `--data`.

## First steps

1. **Apps**: enter the address and the API key of Radarr and Sonarr, then those of any other program you want to see here.
   Transmission wants the name and password of its own page.
2. **Tools**, **Library check**: press *Check now* for the first run. Then tick *Start by itself* under *Schedule*; until then the check
   runs only when you start it. 03:30 every night is filled in.
3. **Repairs**: look at what it found. Nothing has changed yet.
4. To read the length and sound of a download from its file, or to unpack one, the app needs the right to your download folder. On
   Synology let the account `librarydesk` into it: [how](docs/synology.md#the-download-folder). Anywhere else it is the account that
   started the program.

## What the check finds

| Finding | When |
|---|---|
| **Incomplete** | The file is much shorter than the film or the episode is listed |
| **Dub only** | Every sound track names its language, and none is the original one |
| **Another episode**, **swapped names** | The file name carries the title of a different episode |
| **Another series** | A whole season runs longer than listed, all by about as much |
| **Too early** | The file arrived before the first showing |
| **Dub first** | The original language is there, but not as the first sound track |
| **Unreadable**, **too long**, **two in one file** | As the names say |
| **Seasons with gaps** | One or two episodes, or up to a third, are missing from a season that is otherwise there |

Each file gets one of three levels: *replace*, *look at*, *good to know*. It does not watch the video: a wrong film of the
right length, in the right language, passes. The exact limits, what is left alone, and how well it did on a library that had been
reviewed by hand are in [docs/library-check.md](docs/library-check.md).

The check is also a program of its own **for the command line**. It writes a page, a file for other programs, and through
[Kometa](https://kometa.wiki) a collection inside Plex: [how](docs/library-check.md#from-the-command-line).

## What it never does by itself

- **The check only reads.** It changes no file, and nothing in Radarr, Sonarr or Plex.
- **Nothing changes in another program without a button you pressed**, and what replaces or deletes a file asks first. For a film the
  question names the new file, and what is worse in it or not known.
- **An import copies, it never moves**, so sharing goes on. What Radarr, Sonarr or Lidarr replaces goes to its recycle bin. Without one
  it is gone for good, and the question says so.
- **A private tracker's torrent is left alone**, and so is any other that uses the same files. Only a speed limit for
  everything reaches it too. The settings of the torrents page can guard more trackers, or free one.
- **A disk that is missing makes a library look small and clean.** When the number of files falls by more than a fifth, the
  new findings wait until you say that it is right.
- **Tools do what their authors wrote.** The app says so before you start one that changes something. At a set time a tool starts
  without a question, but only once you have switched its schedule on.

## Security

- **Made for the network at home.** The page speaks plain HTTP: do not open its port to the internet.
- **You choose the password** on the first visit. It is kept as a scrypt hash. After three wrong ones an address has to
  wait, longer each time.
- **The keys of your servers** are kept in files only the app's own account can read, are never shown again, and go to the address they
  were entered for and to no other. No key gets into a log.
- **A tool set up inside the app runs as the app** and can read what it keeps, the keys among it. The password is asked for again before one
  that does not ship with the app is set up.
- **Of Plex only the libraries you tick are read.**
- **Nothing is loaded from elsewhere.** Posters come through the app, and the font is part of it.

More, and how to report a vulnerability: [SECURITY.md](SECURITY.md).

## Tested, and not

At every change more than 500 tests run the program against stand-ins of all ten programs, on Python 3.10 and 3.14, and the
Synology package is built, taken apart and started. On DSM 7.2.1 it looks after a library of several thousand films, and every version since
0.2.0 that was installed there went over the one before with its settings kept.

**Not tried on real servers yet:** taking in episodes and albums, unpacking and deleting a download, most changes in Transmission and
in the other programs, SABnzbd and slskd, setting up a tool inside the app on DSM, and a whole run of Kometa. The texts in the ten languages besides English
and Arabic have not been read by anybody whose language it is yet: corrections are welcome.

The whole account, with versions and numbers: [docs/testing.md](docs/testing.md).

## Build from source

The package is built on Linux, and the same commit gives the same file:

```sh
packaging/synology/build.sh && packaging/synology/check.py dist/*.spk
```

| Folder | What is in it |
|---|---|
| `mediacontrol/` | The app: its server, its pages in `static/`, its texts in `i18n/`, the tools it knows in `addons/` |
| `library_check/` | The nightly check, which also runs by itself |
| `packaging/synology/` | The package: how it is built, its scripts, and what checks it |
| `tests/` | The tests, with the stand-ins of the servers |
| `docs/` | The guides |

Both programs use Python's standard library and nothing else. How to change something: [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Copyright (c) 2026 Abdelmonem Awad. GNU General Public License, version 3 or later - see [LICENSE](LICENSE).

> [!NOTE]
> **Official source and credit.** This program is written by Abdelmonem Awad, and this repository is its official source. Use it,
> change it and share it under the GNU General Public License: every copy keeps the copyright lines, and whoever passes on a
> changed version says what was changed and gives its source under the same licence.

The font is IBM Plex Sans Arabic, under the SIL Open Font License. The package carries Python and its libraries, each with its own
licence text. Not affiliated with Synology, Plex, Radarr, Sonarr, Lidarr, Transmission or Kometa, whose names belong to their owners.
