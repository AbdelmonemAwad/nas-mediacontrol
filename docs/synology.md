# NAS MediaControl on a Synology NAS

For DSM 7.2 on an x86_64 model. The package brings its own Python, needs no other package, and runs as an account of its
own, `librarydesk`, which can read none of your shared folders unless you allow it.

That account, the package's own name `LibraryDesk` and its folder come from the first name of this program. They stay as they
are, so that a newer version finds the settings and the rights of the one before.

## Install

1. Get `NAS-MediaControl-<version>-x86_64.spk`: from the *package* run of a commit under Actions, or built on Linux with
   `packaging/synology/build.sh`.
2. Package Center, **Manual Install**, choose the file. DSM says that the publisher is unknown: the package is not
   signed by Synology. Its sum is in the `.sha256` beside it.
3. Open **NAS MediaControl** from the main menu, or `http://<address of the NAS>:8780`, and choose a password **right
   away**: until one is chosen, whoever opens the page first chooses it.
4. Under **Apps**, enter the addresses and API keys of Radarr and Sonarr, and of any other program you want to see and
   control from here. When they run on the same NAS, use `http://127.0.0.1:<port>`, and give the address your browser uses
   in the last field. Transmission wants the name and password of its own page.
5. Start the first check, and set its schedule.

**A newer version** is installed the same way, over the one that is there. Settings, findings, history and the tools set up
inside the app stay.

If the page does not open, the firewall of DSM may be closed for it: Control Panel, Security, Firewall. Allow port 8780
for your home network only. The page speaks plain HTTP and is made for the network at home; do not forward the port on
the router.

Tools in containers come from another network, Docker's own. For them allow the subnet that Container Manager shows
under Network as well, or give the container `network_mode: host` and the address `http://127.0.0.1:8780`.

## The download folder

Deleting, verifying and taking in are done by Transmission, Radarr, Sonarr and Lidarr themselves, so they work without any
right to your files. Two things need one: reading the real length, sound and picture of a download from its file, and
unpacking an archive. For them let the account into the folder your downloads arrive in: Control Panel, Shared Folder,
that folder, Edit, Permissions, **System internal user**, `librarydesk`, read and write. Settings then shows what it can reach.

- Unpacked files go into a folder of their own, `mediacontrol-unpacked`, beside the archive. The app removes only what it
  put there, once the file is in the library. The archive itself stays as it is, so sharing goes on.
- Only archives that are stored are unpacked, RAR 4, RAR 5 and ZIP, in one part or many: films are packed that way. One that
  is really compressed, or has a password, is named as such.
- A program in a container may call the folder by another name. Settings has a place for such names.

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
| Log of the package | `/var/packages/LibraryDesk/var/desk.log` |
| What was asked for and what went wrong, as shown under **Logs** | `/var/packages/LibraryDesk/var/data/deeds.log` and `faults.log` |

**Forgotten password:** stop the package, delete `keys/password.json` there as an administrator, start it again.

**Removing the package** also removes the `keys` folder. DSM keeps the rest of that folder, so that a later installation
finds its settings and what was found; an administrator can delete it once it is no longer wanted. After the removal it is found as `@appdata/LibraryDesk` on the volume the package was installed on.

## What was tested

At every change the package is built on Linux, taken apart, and started with its own scripts as an ordinary account: it
starts, checks a stand-in Radarr and Sonarr, keeps what it found over a restart, says so when its port is taken, and
leaves no process behind.
By hand: version 0.2.0 was installed on DSM 7.2.1 and checked a library of several thousand films there.
Versions 0.3.0 and 0.4.0 were then installed one over the other through **Manual Install**: the sign-in, the servers, the
schedule, what was found and what was left out all stayed.
**Not tested yet:** a tool set up inside the app on DSM, and the right to the download folder.
