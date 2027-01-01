# Security

## Reporting a vulnerability

**Not in a public issue, please.** Report it privately through GitHub -
[**Report a vulnerability**](https://github.com/AbdelmonemAwad/nas-mediacontrol/security/advisories/new),
on the Security tab - where it stays between you and the project, and the fix can be prepared before
anything is public. Without a GitHub account, write to **eg2@live.com**. Either way, include what
is affected, the version, how to reproduce it, and what you saw.

This is one person's project: expect an answer within days, not hours. A fix is made in a pull request
and the reporter credited in it, unless they ask not to be.

## What is supported

The newest release, and the newest version on `main`.

## Worth knowing

- The check holds an API key of Radarr and one of Sonarr while it runs. Such a key can do everything in
  that server. The check sends GET requests only, prints no key, and writes none; a way to make it do
  otherwise is a vulnerability.
- **NAS MediaControl keeps the keys** of Radarr, Sonarr and every other program it is given one of, and the login of
  Transmission, in files only its own account can read, because it works at night. They are as readable as that account's files are: an administrator of the machine can read them. The
  page never shows a key again, and a new address needs its key again.
- NAS MediaControl is made for the network at home and speaks plain HTTP: who can listen there can read the password
  as it is typed. Do not open its port to the internet. The password is kept as a scrypt hash; until one is
  chosen, the first visitor chooses it. After three wrong ones an address has to wait, longer each time; other
  addresses do not.
- What a tool or a repository says about itself is not trusted: no text of it becomes a line in a compose file, a
  pattern or a part of the page. A way to make it one is a vulnerability.
- **A project set up inside the app runs as the app itself** and can read what the app keeps, the keys among it.
  Nothing separates the two. So nothing is downloaded before somebody who is signed in asks for it, and for a project
  that does not ship with the app the password is asked for again. What ships is pinned to one commit; its packages come
  from PyPI in the versions the project names, without a checksum. *Update* takes the newest release as it is.
- The app changes something in another program only when a button is pressed, and asks before anything that replaces a file:
  before a download is taken in, and before another copy is chosen, which the server puts in the place of the present
  one when it has come. When a download is taken in, a file that came after the page was read is not
  replaced. A way to
  bring that about from another page, or without a session, is a vulnerability.
- **What may be the only copy of a title is deleted only after a second question.** That is a download, or a torrent together with its files, of
  which the library knows the title and has no file, or not for all of it. Radarr, Sonarr or Lidarr is asked for that right before, and Transmission
  once more after they answered, since a torrent of a private tracker can be added to the same files meanwhile. Of several at once these are left
  alone. A yes to this question overrules no other guard. Two limits: of a title nobody recognised the app cannot tell, and the question says so;
  and what it cannot look into counts as a copy, such as an archive in an archive, or where it does not see the download folder everything with the
  name of a film or a song. To take a torrent off the list and keep its files deletes nothing, so it is not asked there.
- **The Security page judges files by their names.** It finds signs and no viruses: a harmful file with a harmless name is not found, and
  where nothing is found nobody can say that all is well. Looked at are the files of every torrent in Transmission, those of hanging downloads by
  Usenet, the names in the archives of hanging downloads as far as the app can read them, and the names of films and episodes as
  Radarr and Sonarr told them at the last reading. Not looked at are what is in a file, the names of the music library, a download by Usenet
  that does not hang, and any folder none of these programs told of. The page names what is missing at the moment.
- That page reads and reports. It deletes, stops and leaves out nothing unless a button is pressed, and then by the same ways and with the same guards
  as the other pages. A way to get past a guard from there is a vulnerability. So is a file name that does more there than stand there as text; one
  that can still pass for another name is a mistake and belongs in an issue.
- What was found is kept in `threats.json` in the data folder: the name and size of the file, the title or release it belongs to, the tracker or indexer,
  the release group, the program that waits for it, the labels and the folder of the torrent, when it was found, what was done about it, and whether
  you trust it. The last 300 that have gone stay there as history. Beside that it holds the hashes of the torrents and the numbers of the
  downloads that were looked at. Names of a section that is switched off are in it as well. It is sent nowhere; look through it before you
  share it.
- **A file of the library is moved by the app in one case only**: a copy that is called superfluous, into the bin in the same shared folder, or back from it. Which
  file that is, is never taken from the request: it names one of the copies the app knows, and the app judges it anew and asks Plex, Radarr or Sonarr, and
  Transmission before it moves it. It is deleted only from the bin, one at a time, with a confirmation and its size, and only while the copy that stayed can be read. A way to move or delete
  any other file, to write over one, or to get a copy past one of these questions is a vulnerability. So is a file that is lost when the app ends in the middle.
  A copy that is called superfluous and has something the others lack is a mistake and belongs in an issue.
- **The right to write to the library belongs to the account of the package**, and whatever runs under it has that right too: a tool that was set up inside the app
  can change files there as well. Give it only for the shared folders whose copies you want to move, or not at all. The book of the bin, `bin.json` in the data folder, has
  the full paths of what was taken out and of what stayed.
- **The histories of Radarr and Sonarr can hold the key of an account at a tracker**: in the address a download was loaded from, in the number its site
  gave it, or behind the address of its page. The app takes the fields it needs by their names and never looks at the first two. Of the address of a page it
  keeps neither a sign-in nor what follows a `?` or a `#`, and it keeps no address at all when a key may stand in the path or before the name of the site. An error says only of what kind it
  is. Such a key in a file, an answer, a log or an error of the app is a vulnerability.
- Four files in the data folder are kept for the copies and the sources. `copies.json` has the films and episodes with more than one file: the full path and size of
  each, picture, sound, subtitles and length, and the address and the number of the Plex server, never its token. `torrent-files.json` has the hashes of the torrents
  and the sizes of their larger files. `origins.json` has for each file and each download its release, the site or indexer, the address of its page, the group, the
  program that loaded it, its number there, the labels of its torrent and the folder it lies in, when it came and what it replaced, the counts for each site, and the addresses of Radarr and Sonarr;
  during the first reading parts of it lie in the folder `origins`. `decided.json`, which has the other decisions as well, has the titles you keep or look at
  later. Names of a section that is switched off are in them too. They are sent nowhere; look through them before you share them.
- Posters come through the app, from an address that holds a secret word only the page is told. It is another one
  after *Sign out every device*, after a new password, and after a section was switched on or off.
- **A section that is switched off is hidden, not locked.** The app leaves it out of its own pages and answers, for everybody alike, and whoever
  is signed in can switch it on. The files, and what Plex, Radarr and the others show, stay as they are. A few things
  cannot be assigned to a section and may still name a title of it: the output of a tool and the files it hands out,
  a warning in the words of SABnzbd or Bazarr, the words with which a server refuses a question, and entries the log has from before 0.8.0. The
  names of the libraries of Plex stay where they are chosen. A few numbers still count it, without saying so: what a tool other than the
  library check counts, what SABnzbd has waiting beyond the first 60 downloads, and the space it takes, which is part of *Everything else*.
  **Suspicious files are counted on purpose**: in the menu, on Home, on the Security page and in the message in the morning. That page says how
  grave it is, the sign and the section, and nothing that leads to a name, and it does the same for a torrent that the settings keep out of
  the list. A title or a number of it that shows anywhere else is a mistake and belongs in an issue.
- Hiding a section takes nothing away from what protects the library: the guard of private trackers, the refusal to delete what
  lies in a library, and the check all see what is hidden. A way to get past one of them by switching a section off is a vulnerability.
- Of Plex only the libraries that were ticked are read, and the list of other videos only when their page is opened. Their titles stand in
  no file and no log, and a picture is given out only for a video a page was told of.
- A tool in a container runs the commands of its own compose file; the app sends the name of one of them and values for the variables listed there, never a
  command. A tool's token lets it report its own runs and nothing else. It stands in
  that compose file, so whoever can read the file has it; the tool's page makes a new one.
- The files for Kometa are given to whoever knows their address, which holds a secret word, since Kometa cannot
  sign in. They name titles.
- The app and the check send the keys to the addresses that were entered for them and to no other: a redirect is refused.
  A tool inside the app does with the keys it is given what its authors wrote.
  They go over plain HTTP when the address says `http`; keep that on a network you trust.
- The page lists titles and file names of your library, and the page of a title and that of its copies have full paths.
  `report.json` also has the full paths of the files it names, and what `--save` keeps has those of the whole library. They are
  written where you say and sent nowhere; look through them before you share them.
