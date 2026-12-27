# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
"""What the findings are written as: a page to read, JSON for other programs, and two collections for Kometa,
which puts them into Plex, where every client shows them."""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime

from .rules import HIGH, INFO, MEDIUM, RANK
from .words import in_order


def as_rows(films, series) -> list[dict]:
    rows = [{"type": "film", "id": f["id"], "tmdb": f.get("tmdb"), "title": f["title"], "year": f.get("year"), "where": "",
             "file_id": f.get("file_id"), "path": f.get("path"), "findings": found} for f, found in films]
    for s, files in series:
        rows += [{"type": "show", "id": s["id"], "tvdb": s.get("tvdb"), "slug": s.get("slug"), "title": s["title"], "year": s.get("year"), "path": r["path"],
                  "file_id": r["file_id"], "where": f"S{r['season']:02d}" + "".join(f"E{e:02d}" for e in r["episodes"]),
                  "findings": r["findings"]} for r in files]
    for row in rows:
        row["level"] = min((f["level"] for f in row["findings"]), key=RANK.get)
    return sorted(rows, key=lambda r: (RANK[r["level"]], r["type"], r["title"].lower(), r["where"]))


def write_json(path, rows, gaps, totals):
    made = datetime.now().astimezone().isoformat(timespec="seconds")
    _write(path, json.dumps({"made": made, "totals": totals, "rows": rows, "gaps": gaps}, ensure_ascii=False, indent=1))


def write_result(path, rows, gaps, totals, tongues):
    """The findings in a form that does not depend on this program: every text in each language of `tongues`, and
    for each row the group and number under which the ignore file knows it."""
    def each(say):
        return {t.language: say(t) for t in tongues}

    def link(server, path, value):
        return {"server": server, "path": f"/{path}/{value}"} if value else None

    out = [{"group": "files" if r["type"] == "show" else "film_files" if r["file_id"] else "films", "id": str(r["file_id"] or r["id"]),
            "level": r["level"], "title": r["title"], "where": r["where"] or str(r["year"] or ""), "file": _base(r["path"]),
            "link": link("sonarr", "series", r["slug"]) if r["type"] == "show" else link("radarr", "movie", r["tmdb"]),
            "notes": [{"code": f["code"], "name": each(lambda t: t.kind(f["code"])), "text": each(lambda t: t.explain(f))} for f in r["findings"]]} for r in rows]
    out += [{"group": "gaps", "id": f"{g['id']}:{g['season']}", "level": MEDIUM, "title": g["title"], "where": f"S{g['season']:02d}", "file": "",
             "link": link("sonarr", "series", g["slug"]),
             "notes": [{"code": " ".join(map(str, g["missing"])), "name": each(lambda t: t("gap_name")),
                        "text": each(lambda t: t("gap", season=g["season"], missing=t("comma").join(map(str, g["missing"])), of=g["of"]))}]} for g in gaps]
    facts = [{"code": code, "label": each(lambda t: t("count_" + code)), "value": totals[code]} for code in ("films", "episodes")]
    _write(path, json.dumps({"result": 1, "made": datetime.now().astimezone().isoformat(timespec="seconds"), "facts": facts, "rows": out}, ensure_ascii=False))


def _base(path):
    return os.path.basename((path or "").replace(chr(92), "/"))


def write_kometa(folder, rows, words):
    """One collection file for the films and one for the series, of what is at the HIGH level, by TMDb and TVDb
    number. With nothing at that level the collection is switched off, and Kometa removes it from Plex."""
    for kind, key, builder, name in (("film", "tmdb", "tmdb_movie", "library_check_films.yml"), ("show", "tvdb", "tvdb_show", "library_check_shows.yml")):
        bad = [r for r in rows if r["type"] == kind and r["level"] == HIGH and r.get(key)]
        numbers = list(dict.fromkeys(int(r[key]) for r in bad))
        text = "# Written by library_check: what is changed here is lost at its next run.\n"
        text += f"collections:\n  {_quoted(words('collection'))}:\n"
        if numbers:
            lines = [f"{r['title']} {r['where']}".strip() + words("colon") + words("comma").join(words.kind(f["code"]) for f in r["findings"] if f["level"] == HIGH)
                     for r in bad]
            text += f"    {builder}:\n" + "".join(f"      - {n}\n" for n in numbers)
            text += f"    sync_mode: sync\n    sort_title: \"!000 library check\"\n    summary: {_quoted(_clip(lines, words))}\n"
        else:
            text += "    schedule: never\n    delete_not_scheduled: true\n"
        _write(os.path.join(folder, name), text)


def _quoted(text):
    """A JSON string is a YAML string, but for a few characters YAML allows only when they are escaped."""
    return re.sub("[\x7f-\x9f\ufffe\uffff]", lambda m: f"\\u{ord(m.group()):04x}", json.dumps(text, ensure_ascii=False))


def _clip(lines, words, limit=1500):
    text = ""
    for i, line in enumerate(lines):
        if len(text) + len(line) > limit:
            return text + words("more", count=len(lines) - i)
        text += line + "\n"
    return text.strip()


def write_html(path, rows, gaps, totals, words):
    esc = html.escape
    parts = []
    for level in (HIGH, MEDIUM, INFO):
        some = [r for r in rows if r["level"] == level]
        body = "".join(
            f'<tr data-k="{" ".join(f["code"] for f in r["findings"])}"><th scope="row"><bdi>{esc(r["title"])}</bdi> '
            f'<span>{esc(r["where"] or str(r["year"] or ""))}</span></th><td>'
            + "<br>".join(f'<b>{esc(words.kind(f["code"]))}</b> {esc(words.explain(f))}' for f in r["findings"])
            + f'</td><td class="p"><bdi>{esc(_base(r["path"]))}</bdi></td></tr>' for r in some)
        parts.append(f'<details{"" if level == INFO else " open"}><summary>{esc(words.table["levels"][level])} <em>{len(some)}</em></summary>'
                     f'<div class="w"><table>{body}</table></div></details>')
    missing = "".join(f'<tr><th scope="row"><bdi>{esc(g["title"])}</bdi></th><td>'
                      + esc(words("gap", season=g["season"], missing=words("comma").join(map(str, g["missing"])), of=g["of"])) + "</td></tr>" for g in gaps)
    counts = {code: sum(any(f["code"] == code for f in r["findings"]) for r in rows) for code in words.table["kinds"]}
    chips = "".join(f'<button type="button" aria-pressed="false" data-f="{c}">{esc(words.kind(c))} {n}</button>' for c, n in counts.items() if n)
    values = {"lang": words.language, "dir": words("dir"), "title": esc(words("title")), "chips": chips, "parts": "".join(parts), "gapn": str(len(gaps)),
              "gapt": esc(words("gaps")), "gaps": missing,
              "intro": esc(words("intro", films=words.number(totals["films"]), episodes=words.number(totals["episodes"]), made=in_order(datetime.now().strftime("%Y-%m-%d %H:%M"))))}
    # One pass, so that a title which happens to hold a placeholder is left as it is.
    _write(path, re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], PAGE))


def _write(path, text):
    """Beside the target first, then swapped in: Kometa and a browser never read half a file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


PAGE = """<!doctype html>
<html lang="{{lang}}" dir="{{dir}}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title>
<style>
:root{color-scheme:light dark;--b:#fbfaf7;--t:#1d1f23;--m:#666b73;--l:#dddad2;--a:#9a4509}
@media(prefers-color-scheme:dark){:root{--b:#16181c;--t:#e9e7e2;--m:#9aa0a8;--l:#30343b;--a:#f0a35e}}
body{margin:0 auto;max-width:1100px;padding:28px 18px 60px;background:var(--b);color:var(--t);font:16px/1.7 "Segoe UI",Tahoma,sans-serif}
h1{font-size:1.7rem;margin:0}p{color:var(--m);margin:.2em 0 1.2em}
button{font:inherit;font-size:.9rem;margin-block-end:8px;margin-inline-end:6px;padding:3px 12px;border:1px solid var(--l);border-radius:6px;background:none;color:inherit;cursor:pointer}
button[aria-pressed=true]{border-color:var(--a);color:var(--a)}
details{border-top:1px solid var(--l);padding:10px 0}summary{cursor:pointer;font-weight:600;font-size:1.1rem}summary em{font-style:normal;color:var(--a)}
.w{overflow-x:auto}table{border-collapse:collapse;width:100%}
th,td{text-align:start;vertical-align:top;padding-block:8px;padding-inline-end:14px;border-top:1px solid var(--l);font-weight:400}
th{width:26%;font-weight:600}th span,.p{color:var(--m);font-weight:400;font-size:.88rem}.p{overflow-wrap:anywhere;width:32%}td b{color:var(--a);font-weight:600}
</style>
<h1>{{title}}</h1><p>{{intro}}</p><div>{{chips}}</div>
{{parts}}<details open><summary>{{gapt}} <em>{{gapn}}</em></summary><div class="w"><table>{{gaps}}</table></div></details>
<script>
let on = null;
const chips = document.querySelectorAll('[data-f]');
chips.forEach(b => b.onclick = () => {
  on = on === b.dataset.f ? null : b.dataset.f;
  chips.forEach(x => x.setAttribute('aria-pressed', x.dataset.f === on));
  document.querySelectorAll('details').forEach((d, i) => {
    const rows = [...d.querySelectorAll('tr[data-k]')];
    if (!rows.length) return;
    rows.forEach(r => r.hidden = on !== null && !r.dataset.k.split(' ').includes(on));
    const shown = rows.filter(r => !r.hidden).length;
    d.querySelector('em').textContent = shown;
    d.open = on === null ? i < 2 : shown > 0;
  });
});
</script></html>
"""
