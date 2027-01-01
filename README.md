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

**Contents:** [What it does](#what-it-does) · [Sections](#sections) · [Screenshots](#screenshots) · [Requirements](#requirements) · [Install](#install) · [First steps](#first-steps) · [What the check finds](#what-the-check-finds) · [Copies and sources](#copies-and-sources) · [Suspicious files](#suspicious-files) · [What it never does by itself](#what-it-never-does-by-itself) · [Security](#security) · [Tested, and not](#tested-and-not) · [Build from source](#build-from-source) · [Licence](#licence)

## What it does

- **A plan for the day.** Home names the step that does most for the library, the ones after it, and how many are done.
- **Keeps each kind in its place.** Films, series, music and other videos have a page each, and you choose which are
  [shown](#sections). All films and all series can be searched, sorted and filtered by quality.
- **Finds what is wrong.** Every night, once you switch its schedule on, it compares what Radarr and Sonarr know of each file with
  what the file should be, and lists those that are cut short, only dubbed, another episode or unreadable. Films many people love,
  in a poor copy, are listed too.
- **Puts it right.** *Take it in* uses a better copy that has already arrived. *Find another copy* shows what the indexers have,
  the original language first. *My copy is fine* leaves a file out until it changes.
- **Deals with downloads that got stuck.** Films, series and, once its section is switched on, music that never reached the library,
  sorted by the reason. Each can be looked into - its length, sound and picture beside those of your copy - and then taken in,
  unpacked, verified, recognised or deleted.
- **Controls Transmission**, nearly all of its settings included, and nine more programs: Radarr, Sonarr, Lidarr, Prowlarr,
  Bazarr, Jackett, SABnzbd, slskd and Plex. Radarr or Sonarr is needed to begin with, or Lidarr for music alone; the others are optional.
- **Guards private trackers.** They punish whoever stops sharing, so their torrents are never paused, deleted, moved, verified
  or limited one by one.
- **Names suspicious files**, such as a program that looks like a film, with where they came from and [what you can do](#suspicious-files).
- **Puts copies side by side.** Where Plex has more than one file of a film or an episode, it says what each has that the other one lacks, and
  [which one nobody would miss](#copies-and-sources). That one can go into a bin and come back from it.
- **Has a page for each title**, with its files and what they are made of, its torrents and downloads, what was found, and what happened with it.
- **Remembers where the files came from**, and what became of what each site brought.
- **Completes film series**, with the ones that lack a single part first.
- **Suggests something for tonight**, three films for the time and the mood you have.
- **Shows where the space went**, what came in each day, and how long the rest lasts at that pace.
- **Runs further tools.** Kometa and ImageMaid are set up inside the app, without a container; other Python projects from GitHub join
  with a short description, and tools in containers can be started or watched.
- **Says why.** One log has everything the app was asked to do and how it ended, another every fault, with the reason in plain
  words and what can be done about it.
- **Sends one message in the morning**, if you like, when something is new, a tool failed or a suspicious file was found: counts and names of
  tools, no titles and no names of files.

## Sections

Each kind of title is a place of its own in the menu. **Settings**, **Sections** says which of them are shown.

| Section | From | At first | What is in it |
|---|---|---|---|
| **Films** | Radarr | on | Overview, all films, repairs, copies, film series, tonight, downloads |
| **Series** | Sonarr | on | Overview, all series, repairs, copies, downloads |
| **Music** | Lidarr | off | Overview, artists, missing albums, downloads |
| **Other videos** | Plex alone | off | The libraries of Plex that no catalogue knows, such as courses or home videos, with a search and an order |

Below them stand **Downloads**, **Torrents**, **Space**, **Sources** and **Security** for all sections together, then **Apps**, **Tools**, **Log** and **Settings**.

- **What is switched off is left out on every page**: its titles and pictures, how many there are, its entries in the log, its torrents and its
  part of the message in the morning. On the pages for all sections together a line says so. What the app cannot assign to a section stays
  visible, such as a torrent without any sign of where it belongs, the output of a tool, or the words of an error.
- **Suspicious files are counted all the same.** **Security** cannot be switched off. Of a file in a section that is switched off it shows how grave it
  is, the sign and the section, and no name.
- **Nothing is deleted or stopped by it.** The files stay, the downloads go on, and the check at night and the guards see everything as before.
  Switched on again, the section is there as it was.
- **It is no lock.** Whoever can sign in can switch a section on, and Plex, Radarr and the others still show everything. Where a title or a number
  may show all the same: [SECURITY.md](SECURITY.md#worth-knowing).
- **Other videos are asked for while you look at them**, 60 at a time, and only from the libraries of Plex you tick below the switch.
  None of their titles is written to a file or a log.

## Screenshots

<table>
  <tr>
    <td width="50%" valign="top"><b>Films</b> - what needs you, what arrived last, and where the space goes. Series and music have a page like it.<br><br><a href="docs/images/films.png"><img src="docs/images/films.png" alt="Films: four groups that wait for a decision, and the films that arrived last"></a></td>
    <td width="50%" valign="top"><b>All films</b> - by their posters, with a search, an order and a filter for the quality.<br><br><a href="docs/images/all-films.png"><img src="docs/images/all-films.png" alt="All films as a wall of posters with quality and size"></a></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>Repairs</b> - each finding with what you have, what has arrived and what is wanted.<br><br><a href="docs/images/repairs.png"><img src="docs/images/repairs.png" alt="Repairs: a film that is only dubbed, beside the copy that has arrived"></a></td>
    <td width="50%" valign="top"><b>Downloads</b> - what never reached the library, by its reason, with the tracker it came from.<br><br><a href="docs/images/downloads.png"><img src="docs/images/downloads.png" alt="Downloads: four copies that are better than those in the library"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Torrents</b> - all of Transmission: search, filters, files, trackers, limits and settings.<br><br><a href="docs/images/torrents.png"><img src="docs/images/torrents.png" alt="Torrents: speeds, states and three torrents that need a look"></a></td>
    <td valign="top"><b>Apps</b> - what every program is doing, what is wrong with it, and its everyday actions.<br><br><a href="docs/images/apps.png"><img src="docs/images/apps.png" alt="Apps: eight programs with their state, and below them those not connected yet"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Film series</b> - which parts are missing, and a button that adds them to Radarr.<br><br><a href="docs/images/film-series.png"><img src="docs/images/film-series.png" alt="Film series that lack one part"></a></td>
    <td valign="top"><b>Space</b> - what takes it, what would free it, and what came in day by day.<br><br><a href="docs/images/space.png"><img src="docs/images/space.png" alt="Space: films, series and what is free, with a chart of fourteen days"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>A title</b> - each film and series has a page: its files, where each came from, and what happened to it.<br><br><a href="docs/images/title.png"><img src="docs/images/title.png" alt="The page of a series: a dangerous download, a second copy, the seasons and what happened"></a></td>
    <td valign="top"><b>Sources</b> - which site the library came from, and what became of what each site brought.<br><br><a href="docs/images/sources.png"><img src="docs/images/sources.png" alt="Sources: three sites with the number of downloads that came in, hang or had a dangerous file"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Sections</b> - a switch for each, in the settings.<br><br><a href="docs/images/sections.png"><img src="docs/images/sections.png" alt="Settings: films and series are switched on, music and other videos are off"></a></td>
    <td valign="top"><b>In twelve languages</b> - Arabic from right to left, Chinese (simplified), Dutch, English, French, German, Italian, Polish, Portuguese (Brazil), Russian, Spanish and Turkish.<br><br><a href="docs/images/films-ar.png"><img src="docs/images/films-ar.png" alt="The page of the films in Arabic"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>Log</b> - how every program answered in the last 24 hours, what was asked, and why something failed.<br><br><a href="docs/images/log.png"><img src="docs/images/log.png" alt="Log: one program does not answer, and one order failed with its reason"></a></td>
    <td valign="top"><b>Light as well as dark</b> - it follows your system.<br><br><a href="docs/images/home-light.png"><img src="docs/images/home-light.png" alt="The home page in the light scheme"></a></td>
  </tr>
  <tr>
    <td valign="top"><b>On a phone</b> - the same pages, with the navigation at the thumb.<br><br><a href="docs/images/phone.png"><img src="docs/images/phone.png" alt="Home and the films on a phone"></a></td>
    <td valign="top"><b>Tonight</b> - say how long you have and what you feel like, and it names three of your films.<br><br><a href="docs/images/tonight.png"><img src="docs/images/tonight.png" alt="Tonight: one film for two hours, and two others"></a></td>
  </tr>
</table>

## Requirements

| | |
|---|---|
| **Synology** | A model with an Intel or AMD processor (`x86_64`) and DSM 7.2 or newer; it was tried on 7.2.1. Models with an ARM processor are not supported: the Python in the package is built for `x86_64` |
| **Anywhere else** | Python 3.10 or newer, and nothing to install. To set up tools inside the app: 3.10.12, 3.11.4 or newer, with `pip` |
| **To begin with** | Radarr, Sonarr or both, with their API keys; for music alone Lidarr is enough. Everything else is optional |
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
2. **Settings**, **Sections**: films and series are shown. Switch on music or other videos if you want them here too; for other videos, tick below
   the switch which libraries of Plex they are.
3. **Tools**, **Library check**: press *Check now* for the first run. Then tick *Start by itself* under *Schedule*; until then the check
   runs only when you start it. 03:30 every night is filled in.
4. **Films**, **Repairs**, and the same under **Series**: look at what it found. Nothing has changed yet.
5. To read the length and sound of a download from its file, or to unpack one, the app needs the right to your download folder. On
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

## Copies and sources

**Copies**, a tab under **Films** and **Series**, lists what Plex has more than one file of. It needs Plex, and it looks only into those
libraries of films and series that you ticked for it. Each group has one of four verdicts:

![Copies: three copies of one film side by side, one marked as the best and two as superfluous, each with its reasons](docs/images/copies.png)

| Verdict | When |
|---|---|
| **One is superfluous** | Another copy that stays has everything this one has, and each fact that is needed for this is known |
| **Both are of use** | Each has something that the other one lacks |
| **Not certain** | The lengths are far apart, a sound does not say its language, a name tells of another film, or nobody knows yet whether a private tracker counts on one of them |
| **One file, two names** | Nothing would be free without one of them |

- **Never called superfluous** are the copy a private tracker counts on, the only one with the original language, the only complete one, and one with another
  cut, a commentary, or a sound or subtitles in a language of its own. An episode in 1080p is not superfluous beside one in 4K or a much larger one.
- **What nobody wrote down stays a doubt**: a sound or subtitles without a language, and a copy in several parts that are not alike. Cantonese and Mandarin are
  two languages. Variants of one language, such as the Portuguese of Brazil and of Portugal, are taken for one, and a commentary is known only by the name of its track.
- **What would be free** is told only of files the app can see, since another name on the disk would keep the space. Each file is counted once.
- **A superfluous copy can go into the bin.** The file stays on its disk, in the folder `.mediacontrol-bin` of the same shared folder, and **Put back** brings it to its
  old place. Room is gained only by **Delete for good** on the page of the bin, which **Space** leads to. The app needs
  [read and write](docs/synology.md#the-folder-of-the-library) in the shared folder for that, and the button says so when it has not.
- **It stays when anything speaks against it**: when Radarr, Sonarr, Plex or Transmission does not answer at that moment, when a torrent has the same data, when somebody is
  watching, or when the other copy cannot be read from beginning to end. Of a copy in several files the app moves none.
- **You can also say that you keep them**, or look at them later; when one of the files changes, they wait for a look again. Two different films Plex took for one are split apart in Plex, and the page says how.
- **It needs time at first.** Transmission is asked for the files of its torrents a few at a time, and until it is known which of them belong to a private
  tracker much is *not certain*. While Transmission is not connected that is so for nearly everything.
- **A poster leads to the page of its title**, and the word on it to Plex. That page says of each file where it came from: the site, the
  group, since when, and what it replaced.
- **Sources** counts that for the whole library, out of the histories of Radarr and Sonarr. The numbers are no judgement: a site that is asked more often
  brings more of everything. What nobody wrote down is *not known*, and a site with fewer than three downloads is only counted. Music is not in it.
- **Kept** in the data folder is what is needed for this, and no key of any server or tracker: [what exactly](SECURITY.md#worth-knowing).

## Suspicious files

**Security** goes by the names of files and by nothing else. So what it finds is a sign and no proof, and where it finds nothing that is no
promise that every file is harmless.

![Security: a program that looks like a film is opened, with what the sign means and what can be done](docs/images/security.png)

| Level | Which files |
|---|---|
| **Dangerous** | A program with the name of a film, a picture or a text. A name with a hidden sign that turns its letters round. Any other program or script in a download that came for one of the sections |
| **Suspicious** | A text or a link beside a film or an archive that speaks of a password, a codec or a player. A link with the name of a film. A document or a rare kind of archive that can hold a program, and a disc image that is too small to hold a film. A program beside a film in a torrent that belongs to no section |
| **Unusual**, not counted | A link or a web page beside a film, or where no film came. The programs on a copy of a disc. A text of a course that speaks of a player. A file that is called like a program and too small to be one. A program in a torrent that belongs to no section and has no film, since somebody wanted it |

- **Looked at**: the files of every torrent in Transmission, once each and a few torrents at a time, so that it stays free for you; of the downloads
  that hang, those by Usenet and the names in their archives; and the names of films and episodes, as Radarr and Sonarr told them when the library
  was read last.
- **Not looked at**: what is in the files, the names of the music library, and torrents while Transmission is not connected. The page says what is
  missing at the moment.
- **What you can do**: leave the file out while it is still loading, delete the download, remove the torrent with its files, or say that you trust
  it. What is not possible has its reason beside it: nothing in the library is deleted from here, and a private tracker's torrent stays.
- **Kept** in `threats.json` in the data folder is what was found, with its source, what was done about it and what you trust. It is sent nowhere.
  [What exactly](SECURITY.md#worth-knowing).

## What it never does by itself

- **The check only reads.** It changes no file, and nothing in Radarr, Sonarr or Plex.
- **Nothing changes in another program without a button you pressed**, and what replaces or deletes a file asks first. For a film the
  question names the new file, and what is worse in it or not known.
- **No copy goes by itself.** A superfluous one goes into the bin when you say so, and can be put back. It is deleted for good only from there, one at a
  time and after a question, and never while the copy that stayed is missing or cannot be read.
- **An import copies, it never moves**, so sharing goes on. What Radarr, Sonarr or Lidarr replaces goes to its recycle bin. Without one
  it is gone for good, and the question says so.
- **What may be the only copy of a title is not deleted in passing.** When the library knows the title and has no file for it, or not for all of it, the
  page asks a second time, and of several at once it leaves these alone. Of a title nobody recognised it cannot tell, and says so.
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
- **The key of an account at a tracker is not kept.** The histories of Radarr and Sonarr can have one in the address of a download. The app takes only the
  fields it needs, and that address is none of them.
- **A tool set up inside the app runs as the app** and can read what it keeps, the keys among it. The password is asked for again before one
  that does not ship with the app is set up.
- **Of Plex only the libraries you tick are read**, and the list of other videos only when you open their page.
- **A section that is switched off is hidden, not locked.** Whoever can sign in can switch it on again.
- **The page for suspicious files is no virus scanner.** It reads the names of files, and not what is in them.
- **Nothing is loaded from elsewhere.** Posters come through the app, and the font is part of it.

More, and how to report a vulnerability: [SECURITY.md](SECURITY.md).

## Tested, and not

At every change more than 500 tests run the program against stand-ins of all ten programs, on Python 3.10 and 3.14, and the
Synology package is built, taken apart and started. On DSM 7.2.1 it looks after a library of several thousand films, and every version from
0.2.0 to 0.10.1 that was installed there went over the one before with its settings kept.

**New and so far checked against the stand-ins only:** the list of other videos and the figures of music in 0.8.0, what the page for suspicious files
of 0.9.0 can do about them, with the second question for an only copy, and in 0.10.0 the verdict that a copy is superfluous, and
the bin of 0.11.0.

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
