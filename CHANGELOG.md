# Changes

The newest version is at the top. A version is `x.y.z`; the number after the dash in the name of the Synology package only rises, since
DSM takes a package over another one by it. 0.7.1 is the first version with a release of its own.

## 0.11.0 - 2027-01-02

- **A superfluous copy can be taken out of the library.** Under the copies side by side stands **Move to the bin**, or the reason why one cannot go. The
  file is renamed inside its own shared folder, into `.mediacontrol-bin`, together with the subtitles and the pictures that are called like it. Nothing is copied.
- **The bin has a page**, which **Space** leads to: what was taken out and when, which copy stayed, and where each file was and is now. **Put back** brings it to its
  old place and never writes over what is there by now. **Delete for good** asks first, and goes for one copy at a time.
- **Right before a copy goes, everybody is asked anew**: the disk, Plex, Radarr or Sonarr, and Transmission. It stays when one of them does not answer, when a
  torrent has the same data, when somebody is watching it, when it has changed, or when the copy that stays cannot be read from beginning to end.
- **The last copy is not deleted.** Before a file in the bin is deleted for good, the copy that stayed is read once more. When that is gone or damaged, the file can
  only be put back.
- What is in the bin stands in a book of its own before anything is moved, so that an end of the app in the middle of it loses no file.
- The settings show what the app may do in the shared folders of the library. It needs read and write there for this, and for nothing else.
- **Space** tells what the superfluous copies take, and what the bin holds.

## 0.10.1 - 2027-01-01

What the first hours of 0.10.0 on a large library showed:

- **The list of the torrents arrives where Transmission is busy.** With a few thousand of them it hands out a long answer in small pieces, and after two and
  a half minutes the app gave up, so that the copies waited for what it would have said. Its answers are asked for packed now. That is about
  an eighth of the data.
- The torrents that are as large as one of the copies are asked for their files before all others.
- **Of two files with the same name and size, the app knows which one Radarr or Sonarr has**: the one that lies exactly where that says. This counts only
  where that server and Plex call the folders alike, which the other files show.
- The address of a site before the name of a film or an episode is not taken for a part of its title any more, also where a server has left only the words of
  it. The other names that Sonarr knows a series by count as its titles, and episodes that are numbered as "Cap.314" are understood.
- **A public site is not called a private tracker for a few torrents that carry the mark of one.** Most of those that came from it have to.

## 0.10.0 - 2027-01-01

- **Copies side by side.** Where Plex has more than one file of a film or an episode, **Copies**, a tab under **Films** and **Series**, shows what each
  of them has that the other one lacks: picture, sound, languages, subtitles and length, where it came from, whether a torrent still needs it, and
  whether Radarr or Sonarr knows it.
- **A copy is called superfluous only when another one that stays has everything it has**, and when each fact that is needed for this is known. Whatever
  is not certain is said to be so. Never superfluous are the copy a private tracker counts on, the only one with the original language, the only
  complete one, and one with another cut, with a commentary or with a language of its own. An episode in 1080p may stand beside one in 4K.
- A copy in several parts has only what each of its parts has, and a sound or subtitles that do not say their language are never taken for known.
- What would be free without the superfluous copies counts each file once, also one with two episodes, and is told only of files the app can see:
  another name on the disk would keep the space.
- **Nothing is removed in this version.** The page compares, and there is no address that deletes, moves or changes one of these files. You can
  say that you keep them, or look at them later. That counts for exactly these files: when one of them changes, they wait for a look again.
- Where Plex took two different films for one, the page says so and how they are split apart.
- **A page for each title**, with everything about it in one place: its files and what they are made of, where each came from and what it replaced, its
  torrents and downloads, what was found in it, its copies and its history. A series has its seasons and episodes there. **A poster now leads to that
  page** and no longer to Plex; the word on the poster does that.
- **Sources** in the menu counts which site the files of the library came from, and what became of what each site brought: still there, replaced
  since, dangerous, not taken in, broken off. For this the histories of Radarr and Sonarr are read once from the beginning, a part at a
  time with a pause, and after that only what is new. Music is not counted.
- Where something came from is said in the same words on all pages: the site, whether it is a private tracker, the group, and since when. Where nobody
  wrote it down, the page says why it is not known, and guesses nothing.
- **No key of an account is kept.** The entries of a history can have one in the address of a download. Only the fields that are needed are
  taken, by their names, and the address of a page is kept without anything that could be a key.
- Home has one quiet line with the number of copies to look at, and with the space that would be free without the superfluous ones.

## 0.9.2 - 2027-01-01

- **A file whose name has damaged letters does not stop the look at the torrents any more.** Transmission hands such a name on as it is, and the whole
  answer was thrown away for it, again and again. Now the letters that nobody can read are shown as "�", here and wherever else a
  server is read.
- When Transmission gives no answer for one torrent, whatever the reason, the others are looked at meanwhile.

## 0.9.1 - 2027-01-01

- The first look at the files of all torrents is done much sooner where Transmission is busy. It needs some seconds for every answer then, and
  that was taken for a sign to ask for fewer torrents at once, down to five. Now fewer are asked for only when an answer takes longer
  than half a minute. The pause after each answer is as long as before.
- Downloads that hang are looked at before all others.

## 0.9.0 - 2027-01-01

- **A page for security.** **Security** lists the files whose names are a sign of something harmful, such as a program that looks like a film or a
  text that asks for a password. It says where each one lies, where it came from, what the sign means and when it is harmless, and what
  can be done: leave the file out, delete the download, remove the torrent with its files, or trust it. Nothing is done by itself.
- It goes by names alone, in an archive by the list of what is in it. So it finds signs and no viruses, and where it finds nothing it says just that,
  and what was not looked at.
- Looked at are the files of every torrent, a few torrents at a time with a pause after each question; of the downloads that hang, those by
  Usenet and what lies in archives; and the names of films and episodes, as Radarr and Sonarr told them when the library was read last.
  The names of the music library are not.
- What is unusual and hardly ever does harm, such as a link beside a film or a player on a copy of a disc, has a tab of its own and is not
  counted. What you trust is not counted any more either, and what has gone stands in the history.
- The number of dangerous and suspicious files stands in the menu and in the message in the morning. A download or a torrent with one has a mark
  on its row, and Home has a line as long as one of them is dangerous. Those of a section that is switched off are counted too,
  and shown with the sign and the section but without any name.
- On these pages a name is written as it truly is: signs that turn its letters round or that nobody sees are spelled out, and where something was
  found the true ending stands apart.
- **The only copy of a title is not deleted by mistake.** When the library knows a title and has no file for it, or not for all of it, a complete
  download of it is deleted only after a second question, and so is a torrent together with its files. Of several at once these are left
  alone. Radarr, Sonarr or Lidarr is asked right before, and Transmission once more after they answered. Where nobody knows which title it is, the question says so.
- Torrents are not removed together with their files while Radarr, Sonarr or Lidarr does not tell what it waits for.

## 0.8.0 - 2027-01-01

- **Films, series, music and other videos have a page each**, and the menu is made of them. Repairs, film series, tonight and the downloads
  are parts of the section they belong to. **Downloads** is there for all of them together as well, and an address from before leads to the
  new place.
- **Settings**, **Sections** says which of them are shown. Films and series are. **Music and other videos are switched off at first**, also
  where music stood on the pages until now; a line there says so and leads to the switch.
- A section that is switched off is left out on every page: its titles and pictures, how many there are, its entries in the log, its torrents and its
  part of the message in the morning. What cannot be assigned to a section stays, and [SECURITY.md](SECURITY.md#worth-knowing) says what that is.
  Nothing is deleted or stopped, and the checks and the guards go on with everything. It is no lock.
- All films and all series can be looked through by their posters, with a search, an order and a filter for the quality.
- Music has its artists, the missing albums and what it takes on the disk, as Lidarr tells it. Lidarr alone is enough for that.
- Other videos are libraries of Plex that no catalogue knows, such as courses or home videos. They are read live from Plex, 60 at a time, and
  only those that are ticked. None of their titles is written to a file or a log. One that had been ticked among the films is no longer
  read for the evening.
- What was hidden among the downloads stands at the end of their page and can be put back there, and several that are hidden at once can be taken
  back right away. The line about what was not done is closed for the section it stands in, and not for the others.
- Repairs keeps the seasons with episodes missing apart from the files that are wrong.
- The torrents can be shown by section. What nobody can assign stands under *Unsorted* and is shown. Only as long as the server of a
  section that is switched off has never said which downloads are its own, it is counted and not named.
- A torrent that the settings keep out of the list could still be opened by its number, and its download stood on the page of the downloads. Both are
  closed.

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
