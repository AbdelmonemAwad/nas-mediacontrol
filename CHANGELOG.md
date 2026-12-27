# Changes

The newest version is at the top. A version is `x.y.z`; the number after the dash in the name of the Synology package only rises, since
DSM takes a package over another one by it. 0.7.1 is the first version with a release of its own.

## 0.7.1 - 2026-12-27

- A film that came in several files, `CD1` and `CD2` or `Part 1` and `Part 2`, is known as such: the page says so and what to do, and no
  longer offers to take it in. The first part could be taken for the whole film before.
- A download of nothing but `.iso` files is named as a disc.
- What was tried and holds no single film is not offered again as one that can go in without a question.

## 0.7.0 - 2026-12-27

- The program is called **NAS MediaControl**. Until now it was Library Desk. DSM still knows the package as `LibraryDesk` and its
  account as `librarydesk`, so that a newer version finds the settings and rights of the one before. Without the package it is started
  with `python3 -m mediacontrol`.
- Unpacked files go into `mediacontrol-unpacked`. A folder `library-desk-unpacked` from before is no longer looked after.
- Ten new languages besides English and Arabic: Chinese (simplified), Dutch, French, German, Italian, Polish, Portuguese (Brazil),
  Russian, Spanish and Turkish. As before, the first visit takes the language of the browser when it is one
  of them. Numbers, dates and sizes follow the language.
- The Arabic texts were read again from beginning to end and corrected.
- A result of the nightly check that is too large to be read ends the run as failed and says why.

## 0.6.0 - 2026-12-27

- Home is a plan for the day: the step that does most for the library, the ones after it, and how many are done.
- Every page is drawn anew, on a phone as well, and the app has a new icon.
- The log shows how every program answered in each of the last 24 hours.
- An order can be taken back where that is possible.
- Films with a fault are no longer suggested for the evening.

## 0.5.0 - 2026-12-27

- Two logs: what the app was asked to do and how it ended, and every fault, each with its reason in plain words.
- A Transmission with thousands of torrents, which can take a minute for one answer, is no longer called unreachable.
- Every library of Plex can be chosen, series and music as well.

## 0.4.0 - 2026-12-27

- A finished download that never reached the library can be looked into, taken in, unpacked, verified, recognised or deleted, for
  films, series and music.
- Transmission is controlled from the app. Radarr, Sonarr, Lidarr, Prowlarr, Bazarr, Jackett, SABnzbd, slskd and Plex have a page each.
- Torrents of private trackers are guarded.

## 0.3.0 - 2026-12-27

- The library is on the pages: repairs with a button, film series, downloads, a film for tonight, and the space.
- Python projects from GitHub are set up inside the app. Kometa and ImageMaid ship with a recipe.

## 0.2.0 - 2026-12-26

- The first version that is an app: pages behind a password, the check every night with what is new since the last one, and a package for
  Synology DSM 7.2. Tools in containers, such as Kometa and ImageMaid, can be started or watched from it.
- The check names a whole season that may belong to another series, and two files that carry each other's title. An episode held in a
  double-length file no longer counts as missing.

## 0.1.0 - 2026-12-26

- The library check for the command line, with a page, a collection inside Plex and a list of what to leave out.
