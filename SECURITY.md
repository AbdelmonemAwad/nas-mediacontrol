# Security

## Reporting a vulnerability

**Not in a public issue, please.** Report it privately through GitHub -
[**Report a vulnerability**](https://github.com/AbdelmonemAwad/plex-library-check/security/advisories/new),
on the Security tab - where it stays between you and the project, and the fix can be prepared before
anything is public. Without a GitHub account, write to **eg2@live.com**. Either way, include what
is affected, the version, how to reproduce it, and what you saw.

This is one person's project: expect an answer within days, not hours. A fix is made in a pull request
and the reporter credited in it, unless they ask not to be.

## What is supported

The newest version on `main`, and the newest release where there are releases.

## Worth knowing

- The check holds an API key of Radarr and one of Sonarr while it runs. Such a key can do everything in
  that server. It sends GET requests only, prints no key, and writes none; a way to make it do
  otherwise is a vulnerability.
- **Library Desk keeps the two keys** in files only its own account can read, because it starts the check at
  night. They are as readable as that account's files are: an administrator of the machine can read them. The
  page never shows a key again, and a new address needs its key again.
- Library Desk is made for the network at home and speaks plain HTTP: who can listen there can read the password
  as it is typed. Do not open its port to the internet. The password is kept as a scrypt hash; until one is
  chosen, the first visitor chooses it. After three wrong ones an address has to wait, longer each time; other
  addresses do not.
- What a tool or a repository says about itself is not trusted: no text of it becomes a line in a compose file, a
  pattern or a part of the page. A way to make it one is a vulnerability.
- It never downloads or runs the code of a tool. A tool in a container runs the commands of its own compose file;
  the desk sends the name of one of them. A tool's token lets it report its own runs and nothing else. It stands in
  that compose file, so whoever can read the file has it; the tool's page makes a new one.
- The files for Kometa are given to whoever knows their address, which holds a secret word, since Kometa cannot
  sign in. They name titles.
- The keys are sent to the addresses in `RADARR_URL` and `SONARR_URL` and to no other: a redirect is refused.
  They go over plain HTTP when the address says `http`; keep that on a network you trust.
- The page lists titles and file names of your library. `report.json` also has the full paths of the files it
  names, and what `--save` keeps has those of the whole library. They are written where you say and sent
  nowhere; look through them before you share them.
