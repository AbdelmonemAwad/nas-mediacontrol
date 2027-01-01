# NAS MediaControl on a Synology NAS

For DSM 7.2 on an x86_64 model. The package brings its own Python, needs no other package, and runs as an account of its
own, `librarydesk`, which can read none of your shared folders unless you allow it.

That account, the package's own name `LibraryDesk` and its folder come from the first name of this program. They stay as they
are, so that a newer version finds the settings and the rights of the one before.

## Install

1. Get `NAS-MediaControl-<version>-x86_64.spk` from
   [Releases](https://github.com/AbdelmonemAwad/nas-mediacontrol/releases/latest), or build it on Linux with
   `packaging/synology/build.sh`.
2. Package Center, **Manual Install**, choose the file. DSM says that the publisher is unknown: the package is not
   signed by Synology. Its sum is in the `.sha256` beside it.
3. Open **NAS MediaControl** from the main menu, or `http://<address of the NAS>:8780`, and choose a password **right
   away**: until one is chosen, whoever opens the page first chooses it.
4. Under **Apps**, enter the addresses and API keys of Radarr and Sonarr, and of any other program you want to see and
   control from here. When they run on the same NAS, use `http://127.0.0.1:<port>`, and enter the address you open them
   with under **Address for your browser**. Transmission wants the name and password of its own page.
5. Under **Tools**, **Library check**, press *Check now*. Then tick *Start by itself* under *Schedule*; until then the check runs only
   when you start it. 03:30 every night is filled in.

**A newer version** is installed the same way, over the one that is there. Settings, findings, history and the tools set up
inside the app stay. From 0.8.0 on, music is shown only once it is switched on: [Sections](#sections). From 0.9.0 on, the app goes through the
names of the files in your torrents, a few torrents at a time, which takes a while when there are thousands of them. The names of films and
episodes follow when the library is read the next time: [what it looks for](../README.md#suspicious-files). From 0.10.0 on, the histories of Radarr and
Sonarr are read once from the beginning, after the library was read, and the copies in Plex together with the library. Transmission is asked for the
files of its torrents a few at a time, so that in the first hours much under **Copies** is *not certain*: [why](../README.md#copies-and-sources).

If the page does not open, the firewall of DSM may be closed for it: Control Panel, Security, Firewall. Allow port 8780
for your home network only. The page speaks plain HTTP and is made for the network at home; do not forward the port on
the router.

Open the page by the address of the NAS or by its short name, such as `http://nas:8780` or `http://nas.local:8780`. Another name with a
dot in it, such as `nas.example.com`, is refused until it is entered in Settings under **Other names of this machine**.

Tools in containers come from another network, Docker's own. For them allow the subnet that Container Manager shows
under Network as well, or give the container `network_mode: host` and the address `http://127.0.0.1:8780`.

## Sections

Films, series, music and other videos have a page each, and **Settings**, **Sections** says which are shown. Films and series are switched on
at first; music and other videos are not, also after an update from a version that had music on its pages.

- **Music** needs Lidarr. Once it is switched on, the app reads the library anew and then knows how much there is.
- **Other videos** need Plex. Below the switch stand its libraries of that kind, those Plex keeps without a catalogue, such as courses or home
  videos. Tick the ones you want to see; the others are not read.

Switching a section off deletes and stops nothing, and it is no lock: [what it does and does not do](../README.md#sections).

## The download folder

Deleting, verifying and taking in are done by Transmission, Radarr, Sonarr and Lidarr themselves, so they work without any
right to your files. Three things need one: reading the real length, sound and picture of a download from its file,
unpacking an archive, and seeing the names in an archive for the page **Security**. For them let the account into the folder your
downloads arrive in: Control Panel, Shared Folder, that folder, Edit, Permissions, **System internal user**, `librarydesk`, read and
write. Settings then shows what it can reach.

- Unpacked files go into a folder of their own, `mediacontrol-unpacked`, beside the archive. The app removes only what it
  put there, once the file is in the library. The archive itself stays as it is, so sharing goes on.
- Without the right the app cannot tell a film from something that is only called like one. So it asks a second time before it deletes anything with
  the name of a film of which the library has no file.
- Only archives that are stored are unpacked, RAR 4, RAR 5 and ZIP, in one part or many: films are packed that way. One that
  is really compressed, or has a password, is named as such.
- A program in a container may call the folder by another name. Settings has a place for such names.

## The folder of the library

The app works without any right to it. Two things need one:

- **Read only**: whether two names are one and the same file. Without it, two files of the same size are *not certain* on the page **Copies**, and what would be free without a
  copy is not known.
- **Read and write**: to move a superfluous copy to the bin and to put it back. The bin is the folder `.mediacontrol-bin` at the top of the same shared folder, since a file
  can only be renamed inside one. Plex and Radarr leave out folders that begin with a dot, and a file `.plexignore` in it says the same to Plex.

The right is given in the same place: Control Panel, Shared Folder, the folder of the library, Edit, Permissions, **System internal user**, `librarydesk`. Settings shows
under **Rights to the library** what the app may do there. Tools that were set up inside the app run under the same account and have the same right.

- Sonarr may show `.mediacontrol-bin` among the folders it does not know, when the library is the top of a shared folder. Do not import it.
- The recycle bin of DSM has nothing to do with this one: what is deleted for good in the app does not go there.
- To get a file back without the app, move it with File Station. Each one lies in a folder with the date and a number, under the path it had.

## The collection inside Plex

The check writes two files Kometa can read. The tool's page shows their addresses; they go into Kometa's `config.yml`:

```yaml
libraries:
  Movies:
    collection_files:
      - url: http://192.168.1.10:8780/out/<secret word>/library-check/library_check_films.yml
  TV Shows:
    collection_files:
      - url: http://192.168.1.10:8780/out/<secret word>/library-check/library_check_shows.yml
```

If you used the check from the command line before, bring in its ignore file first (on the same page). Otherwise what
you had found right comes back into the collection.

## Tools set up inside the app

*Tools*, then *Install* on one that is ready, or the address of a Python project on GitHub. It needs a connection to
the internet, 3 GB of free space to begin with (Kometa takes up to 1 GB while it is set up and about 400 MB
afterwards), and some patience: on a line of 250 Mbit/s Kometa took most of an hour, because GitHub sends such an
archive slowly and one of its packages is large. What such a program may do is written in
[addons.md](addons.md#a-project-inside-the-app); read it before you add one that does not ship with the app.

ImageMaid looks into the folder Plex keeps its pictures in. Let the account read it: Control Panel, Shared Folder,
`PlexMediaServer`, Edit, Permissions, **System internal user**, `librarydesk`, read only.

Two Kometas at one Plex undo each other's posters. When yours runs in a container, leave it there and connect it, or stop
it for good before you set up another one here.

## Running Kometa and other tools in containers from the page

A tool in a container is connected with a few lines in its own compose.yaml, which its page shows. To take it back,
remove them. How the app and a tool work together is in [addons.md](addons.md).

To watch a tool without changing it, enter the path of its log, and let the account read that folder: Control Panel,
Shared Folder, Edit, Permissions, **System internal user**, `librarydesk`, read only.

## Where things are

| | |
|---|---|
| Settings, findings, history | `/var/packages/LibraryDesk/var/data` |
| Keys and the hash of the password, readable by the account only | `/var/packages/LibraryDesk/var/data/keys` |
| Tools set up inside the app, each with what it keeps | `/var/packages/LibraryDesk/var/data/addons/<tool>/inside` |
| What the page **Security** found, and what you trust | `/var/packages/LibraryDesk/var/data/threats.json` |
| What has more than one copy, and the sizes of the files in the torrents | `/var/packages/LibraryDesk/var/data/copies.json` and `torrent-files.json` |
| What is in the bin, where it was and which copy stayed | `/var/packages/LibraryDesk/var/data/bin.json` |
| Where the files came from, for **Sources** and the page of a title | `/var/packages/LibraryDesk/var/data/origins.json` |
| Log of the package | `/var/packages/LibraryDesk/var/desk.log` |
| What was asked for and what went wrong, as shown under **Log** | `/var/packages/LibraryDesk/var/data/deeds.log` and `faults.log` |

**Forgotten password:** stop the package, sign in over SSH as an administrator, run
`sudo rm /var/packages/LibraryDesk/var/data/keys/password.json`, and start the package again. Then choose a new password right away.
Everything else stays.

**Removing the package** also removes the `keys` folder. DSM keeps the rest of that folder, so that a later installation
finds its settings and what was found; an administrator can delete it once it is no longer wanted. After the removal it is found as `@appdata/LibraryDesk` on the volume the package was installed on.

## What was tested

What was tried on DSM 7.2.1, with which versions, and what was not: [testing.md](testing.md#on-a-synology-nas).
