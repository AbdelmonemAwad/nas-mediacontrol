# What was tested, and what was not

This page says what was run and with what. What is not named here was not tried.

## At every change

- More than 500 tests run the program from end to end against stand-ins of Radarr, Sonarr, Lidarr, Transmission, Prowlarr, Bazarr,
  Jackett, SABnzbd, slskd and Plex, on Python 3.10 and 3.14. Schedules run with a clock moved by hand, and the script that
  joins a tool in a container runs with dash, bash and BusyBox.
- The Synology package is built, taken apart, and started with its own scripts as an ordinary account: it starts, checks a stand-in
  Radarr and Sonarr, keeps what it found over a restart, says so when its port is taken, and leaves no process behind.
- Every text is there in all twelve languages, with every form its numbers take.

## By hand

- **The check** on the answers of a real Radarr 6.4 and Sonarr 4.0 with several thousand films and episodes, and against 69
  films that had been reviewed by hand: [how well it does](library-check.md#how-well-it-does).
- **The pages** in a current Chrome, light and dark, on a desktop and at the width of a phone, with an invented library, and in
  all twelve languages at four widths for texts that are cut or lie over each other. The findings of a real library were looked at
  in English and Arabic.
- **What it asks of the other programs**, reading only, against a real Transmission 4.1, Lidarr 3, Prowlarr 2.6, Bazarr
  1.6 and Jackett.
- **What it reads of a film**, against ffprobe with some 25 files made for it, and **what it unpacks**, against archives packed by WinRAR.
- **Kometa 2.5.5 and ImageMaid 1.3.0** were set up inside the app on Linux. ImageMaid ran to its end against an invented Plex. Kometa
  got as far as its check of the TMDb key, for which it had none.
- **The script that joins a tool in a container**, in the images of Kometa and ImageMaid with an empty configuration, so up to the
  point where they ask for Plex.
- **The two collection files**, read by Kometa 2.5.5 from a folder, made their collections in a real Plex.

## On a Synology NAS

On DSM 7.2.1, with a library of several thousand films:

- Versions 0.2.0, 0.3.0, 0.4.0, 0.6.0, 0.7.0 and 0.7.1 were installed through **Manual Install**, each over the one before. The
  sign-in, the servers, the schedule, what was found and what was left out all stayed.
- The nightly check ran by its schedule and took about 30 seconds.
- Films were taken into the library from the page, and Radarr had them in it afterwards. A search for a better copy listed what
  Radarr's indexers have.
- A torrent was started in Transmission from the page.
- With the right to the download folder, the length and sound of real downloads were read, an archive in 86 parts was recognised as
  whole and stored, and films in two parts and on two discs were named as such.

## New in 0.8.0

- One house with Radarr, Sonarr, Lidarr, Plex, Bazarr, SABnzbd, slskd and Transmission, all of them stand-ins. Each section was switched off in
  turn and every address that gives something out was asked: none named a title of it, and the other sections were still there. Before that a
  work of each kind had failed, something was put aside, and the check had counted films and episodes, so that there was something to leave
  out. A test fails when an address is added and not asked there.
- Torrents of films were added and stopped, downloads of films deleted, hidden and taken in, and one in SABnzbd paused. The log named each of them,
  and none once the films were switched off.
- After a new start with a Lidarr that did not answer, the torrents of the music were still left out.
- With a section switched off, a download inside the folder of a library was still not deleted, a torrent that shares its files with a private
  tracker was still guarded, and the check still counted everything.
- The list of other videos was read in pages of 60 from a stand-in of Plex, and no file of the app had one of their titles in it afterwards.
- The scripts of the pages ran in Node with a small made-up document against the test server: every page was opened, and hiding and
  putting back, searching, reading the library anew, switching a section and disconnecting a server were gone through. That shows whether the
  addresses, the parts of a page and the answers fit together, and nothing of how it looks. That document is not in the repository; the tests
  there run only the few functions that need no page.

- The pages were looked at in Chrome with an invented library: on a desktop, on a low screen and at the width of a phone, light and dark, in English,
  Arabic and French, with two and with all four sections. A script went through eight of them in all twelve languages at three widths and
  looked for texts that are cut or stand outside the page.

**Not done yet:** the new pages were not used with the keyboard alone or a screen reader, and not with a library of several thousand titles, with
other videos in a real Plex or with the figures of a real Lidarr.

## Not tried on real servers yet

- Everything that is [new in 0.8.0](#new-in-080).
- Taking in episodes and albums from the page.
- Unpacking and deleting a download.
- Most changes in Transmission besides starting a torrent, and any change in Lidarr, Prowlarr, Bazarr, Jackett or Plex from the page.
- SABnzbd and slskd.
- A tool set up inside the app on DSM, and a whole run of Kometa started from the page.
- The collection files read by Kometa from their address.

## The translations

The texts in the ten languages besides English and Arabic were compared with the English one by one up to 0.7.1, and have not yet been read by
anybody whose language it is. Corrections are welcome: each language is one file in `mediacontrol/i18n/` and one in `library_check/i18n/`.
