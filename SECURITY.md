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

- The program holds an API key of Radarr and one of Sonarr while it runs. Such a key can do everything in
  that server. The program sends GET requests only, prints no key, and writes none; a way to make it do
  otherwise is a vulnerability.
- The keys are sent to the addresses in `RADARR_URL` and `SONARR_URL` and to no other: a redirect is refused.
  They go over plain HTTP when the address says `http`; keep that on a network you trust.
- The page lists titles and file names of your library. `report.json` also has the full paths of the files it
  names, and what `--save` keeps has those of the whole library. They are written where you say and sent
  nowhere; look through them before you share them.
