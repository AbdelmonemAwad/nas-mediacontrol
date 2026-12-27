# Working on this

A page for the films, series and music on a NAS and for the programs that look after them, and the library check it runs,
whose result can be shown inside Plex.

## House rules

- **Pull requests, never a direct push to `main`**, and the checks green before a merge.
- **English** in code and documentation. The words of the pages and the collections are in
  `library_check/i18n/` and `mediacontrol/i18n/`, one file for each language, those of a tool in its
  `addon.<language>.json`, and the description in the Package Center in `packaging/synology/i18n/`; Arabic script
  belongs there and in `README.ar.md` only. Every text has to be there in every language: one you cannot write yet stands there in English
  until it follows.
- **A new language** is these files under its two letters, and one line in `packaging/synology/check.py` with the
  letters DSM has for it. Every form its numbers take has to be there (`counted`); the tests say which are missing.
- **Claim only what has been run.** A page says what was tested and with what, and says plainly what was
  not. "Should work" is not a state this project records.
- **Withdraw a wrong claim in the change that disproves it.**
- **The check only reads.** It changes nothing in Radarr, Sonarr, Plex or the library.
- **The app sends names, not commands.** What a tool's container runs stands in its own compose file.
- **A page is built from elements, never from markup in a text.** Titles and file names come from anywhere.
- **The standard library only.** It runs where Python is, with nothing to install.
- **A new check comes with a test of a file it must name and of a good file it must leave alone.**

Before a pull request:

```sh
python3 -m unittest discover -s tests -t .
python3 tools/check.py          # --write puts the licence and copyright lines into a new file
packaging/synology/build.sh && packaging/synology/check.py dist/*.spk     # on Linux, when the package changed
```

## Copyright, and what a contribution agrees to

The copyright in this repository is Abdelmonem Awad's, and the licence is in LICENSE. A licence is
permission; it does not move the copyright, and the copyright holder is the one who can change the
licence later. So that this stays so with more than one pair of hands, a contribution is taken on
these terms, and sending a pull request is agreeing to them:

- you wrote it, or have the right to give it;
- you give the copyright holder a perpetual, irrevocable, royalty-free right to use, change,
  relicense and distribute it, under this licence or any other, without owing you anything but
  what the licence already requires;
- you keep your own copyright and every right to use your own work elsewhere.

## Conduct, vulnerabilities and questions

Everyone here is held to the [Code of Conduct](CODE_OF_CONDUCT.md). A vulnerability goes to the
address in [SECURITY.md](SECURITY.md), not into an issue. A problem, an idea or a question goes into an
issue, a change through a pull request and its template.
