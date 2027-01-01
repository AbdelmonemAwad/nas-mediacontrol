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

- Versions 0.2.0, 0.3.0, 0.4.0, 0.6.0, 0.7.0, 0.7.1, 0.8.0, 0.9.0, 0.9.1, 0.9.2 and 0.10.0 were installed through **Manual Install**, each over the one before. The
  sign-in, the servers, the schedule, what was found and what was left out all stayed.
- The nightly check ran by its schedule and took about 30 seconds.
- Films were taken into the library from the page, and Radarr had them in it afterwards. A search for a better copy listed what
  Radarr's indexers have.
- A torrent was started in Transmission from the page.
- The sections of 0.8.0 were opened with films and series switched on, and music and other videos off: each has its page, its posters and its
  numbers, and the torrents of what is switched off are only counted. An answer took less than 0.2 seconds, and that of the apps 1.4.
- With the right to the download folder, the length and sound of real downloads were read, an archive in 86 parts was recognised as
  whole and stored, and films in two parts and on two discs were named as such.
- Version 0.9.2 had looked through the names of the files of a few thousand torrents about four hours after it was installed.
- With 0.10.0 the history of Radarr, which goes back more than two years, was read in under two minutes and that of Sonarr after it. The page of the sources,
  the copies of films and of episodes, and the pages of a film and of a series were opened with what they really hold. More than a hundred
  films and episodes with several files were gone through one by one: no file was called superfluous, and several films that Plex had
  taken for another one were named as such. What was wrong there is put right in 0.10.1.

## New in 0.11.0

- The bin was tried with real files in a folder of its own: a film with its subtitles and an episode went there and came back, byte for byte, and what was deleted for good was
  asked for twice. Each reason to leave a copy where it is was there once, and after each refusal every file was looked at again: a torrent with its data at this place or
  the same data at another one, a server that is silent, another file in Radarr or Sonarr, a new copy in Plex, somebody who watches, a copy that stays but is
  hollow, too short or no film, a second name, a file that was replaced, and a disk that is full or forbids it.
- Twelve states that an end of the app in the middle of the three acts can leave were put together by hand, files and book. After the next start each file was at one of
  its two places, and the book said at which. The process itself was not killed for it.
- The page and the button were looked at in Chrome with an invented library, at the width of a desktop and of a phone, light and dark, in English and Arabic.

**Not done yet:** no copy was moved on a NAS so far. What the permissions of DSM, Plex and Sonarr make of the folder is known from their documentation only.

## New in 0.10.1

- Each of the corrections has a test that fails without it: an answer that comes packed, is cut off, is no such answer or opens to one without an end;
  two files that are called alike, with a server that calls the folders like Plex and with one that does not; addresses before a name, and
  titles that only look like one; and a public site with a torrent that carries the mark of a private one.
- How a busy Transmission hands out its list was measured on the NAS: packed it was half a megabyte instead of more than four, and nearly all of the
  time went into sending it. It took a minute once and six seconds another time.

**Not done yet:** the files of all torrents were not read on the NAS so far, so no copy was called superfluous there, and that verdict is
checked with made-up libraries only.

## New in 0.10.0

Everything here ran against the stand-ins, on Python 3.11, one part of the tests at a time. The whole suite was not run at once on that computer.

- **The copies**: each rule from both sides, so that what makes a copy superfluous and what forbids it was there once and missing once: a private
  tracker, the original language, another cut, a length that does not fit, a sound that does not say its language, two codecs, two films that Plex took
  for one, two names of one file, files with several episodes, and data of which nobody told how much is sound. Nine thousand made-up films and thirteen thousand episodes were read with no more questions than are
  allowed. Plex was silent, slow and answered in another shape, and the library was still read.
- After a second reading of the code more was tried: parts that are not alike, Cantonese beside Mandarin, commentaries in ten languages, a name without a
  year that is that of another film, and one file under two names of which only one says what is in it. Each was a case that was judged too boldly before.
- A file that stands in two groups was counted once. Of files that nobody could see the app did not say how much would be free.
- A decision counted for exactly the files it was made for. Torrents were asked for their files once, also with a start in between, and nobody was asked where there are no copies.
  While Transmission was silent, what nobody knew stayed a doubt.
- **No way to remove anything**: the tests look through the addresses of the app and the scripts of these pages. Only a decision and the wish to read
  the library anew are sent from there.
- **The sources**: a made-up history of 100,000 entries was read in pages, and after that only what was new. The reading was ended at any point and
  while it wrote, entries were added and deleted between two pages, answers broke off, and the database was put back to an older state: it went
  on where it had stopped, or began anew. An order to the same server came first each time.
- **No key**: an entry had one in every place where it can stand. It was in no file, no answer, no log and no error afterwards, also not when the
  server sent its question back as an error.
- **The page of a title**, with a file and without, for a film and for a series of more than 60 episodes in a season, and with a server that
  was silent or slow: what was read last stood there, and who did not answer was named. It gave the same cause for a download as the page of the downloads.
- Each section was switched off in turn and the new addresses were asked with the others: none named a title or a file of it. Torrents that are kept out of
  the list were not named either, also when they were gone and only the history knew them.
- Measured once with 22,000 made-up files: `origins.json` had 7.4 MB, was read in 0.3 seconds, and took about 19 MB of memory.
- The scripts of the pages ran in Node with a small stand-in for the browser, with answers of the test servers and with some written by hand. That shows
  what they say and do, and nothing of how they look. That stand-in is not in the repository.
- The pages were looked at in Chrome with an invented library, dark and light, in Arabic and English, on a desktop, on narrower windows and at the width of
  a phone: films with two, three and five copies, episodes, a film and a series with its seasons, and the sources. A script went through them in all
  twelve languages at three widths and looked for texts that are cut or stand outside the page.
- A torrent whose files or comment Transmission could not tell did not keep the others from being read. While it gave no answer for a whole day, it was asked
  about thirty times, with pauses that doubled up to an hour.

**Not done yet:** the pages were not used with the keyboard alone or a screen reader. What of it was seen on a NAS stands [above](#on-a-synology-nas).

## New in 0.9.0

Everything here ran against the stand-ins, except for the last point.

- **The rules** were run over names of good and of bad files, each exception from both sides: whole downloads of films, seasons, albums, books,
  comics and discs of which nothing is to be said, games and courses with films in them, names in Arabic, Hebrew,
  Persian, Chinese and Japanese, and names made to do harm, of any bytes, of 4,000 letters and 5,000 of them at once.
- **The look at the torrents**: each was asked for once and at most 40 together, those that hang and those a server waits for first. A
  Transmission that was slow was asked less often, one that was very slow or silent for fewer as well, and none while it was at something
  else. A torrent for which no answer came did not keep the others, and a name with bytes that are no letters was read all the same. A
  link that did not know its files yet was asked again. What was known and trusted was still there after a new start, a damaged
  `threats.json` was put aside, and the history ended at 300.
- Downloads by Usenet, the names in archives and the names of a library were looked at, and a download whose files nobody could see was told as such.
- Each section was switched off in turn, and torrents were kept out of the list, and every address that gives something out was asked again, the new
  ones among them: none named a file or a title of it, and the number stayed the same. Only an entry the log had from before a torrent
  was kept out of the list still had its name.
- A suspicious file in a torrent of a private tracker could neither be left out nor deleted, nor could its torrent be removed.
- **The only copy** of a film, of episodes and of an album was not deleted, alone without the second yes, and among several not at all; from the page
  of the downloads and from that of the torrents, and not while the server was silent. A disc, a whole archive and a film in halves counted
  as copies, and so did the image of a disc, an archive in an archive, a film of a kind the app does not know, and for an album a disc, a
  concert and rare kinds of sound. A sample, a fake, half of a film and a damaged archive did not, and could be deleted as before.
- A torrent of a private tracker that was added to the same files while the servers were asked kept them, on both pages. A queue that came late
  was no answer, and nothing was deleted by it.
- The scripts of the pages ran in Node with a small made-up document and with answers the app had given in its tests; a few answers were
  written by hand. Every button of the Security page was pressed there except *Delete the download*, which was pressed on the page of the
  downloads, and the questions before an only copy is deleted were answered. That shows whether the parts fit together, and nothing of how
  it looks. That document is not in the repository.
- The pages were looked at in Chrome with an invented library, on a desktop and at the width of a phone, dark and light, in Arabic and English: a
  file was trusted and that undone, findings were opened, and a film the library has no file of was deleted after both questions. A script went
  through the page in all twelve languages at three widths and looked for texts that are cut or stand outside the page.
- **The rules alone** were also run over the names in several thousand torrents of a real Transmission, in more than 100,000 files. One file was called
  dangerous, a program with the name of an episode, and a handful suspicious: none of them was a film, an episode or a song.
  Before that the menus of Blu-ray discs filled the list of what is unusual, and they are no longer named.

**Not done yet:** it was not used with the keyboard alone or a screen reader. On a NAS it looked through the torrents and showed what it found, and none of
what can be done about a finding was done there.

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

**Not done yet:** the new pages were not used with the keyboard alone or a screen reader, and not with other videos in a real Plex or with the
figures of a real Lidarr.

## Not tried on real servers yet

- A copy that is called superfluous, the bin for it, what can be done about a suspicious file, and of what is [new in 0.8.0](#new-in-080) the other videos and the
  figures of music.
- Taking in episodes and albums from the page.
- Unpacking and deleting a download.
- Most changes in Transmission besides starting a torrent, and any change in Lidarr, Prowlarr, Bazarr, Jackett or Plex from the page.
- SABnzbd and slskd.
- A tool set up inside the app on DSM, and a whole run of Kometa started from the page.
- The collection files read by Kometa from their address.

## The translations

The texts in the ten languages besides English and Arabic were compared with the English one by one up to 0.7.1, and have not yet been read by
anybody whose language it is. Corrections are welcome: each language is one file in `mediacontrol/i18n/` and one in `library_check/i18n/`.
