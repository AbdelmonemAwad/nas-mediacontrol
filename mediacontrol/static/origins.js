/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
 * Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU
 * General Public License as published by the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version. It comes without any warranty; see the LICENSE file.
 */
'use strict';

// Where what is in the library came from: of how many files that is known, and what became of what each site brought. It counts
// and judges nobody.

async function sourcesPage(mine, part = '') {
  const own = ['films', 'series'].filter(s => about.sections?.[s]), section = own.length > 1 && own.find(s => SECTIONS[s][0] === part) || '', box = h('div', { class: 'wrap' });
  let data;
  const draw = async () => {
    data = await get('origins', { section });
    if (mine === turn) drawnAnew(box, [data, new Date().toDateString()], () => [noted(data), heading(t('origins'), t('origins_text')), own.length > 1 && h('nav', { class: 'which', 'aria-label': t('which_section') }, ['', ...own].map(s => h('a', { href: s ? '#/sources/' + SECTIONS[s][0] : '#/sources', 'aria-current': s === section && 'page' }, s ? of('sections', s) : t('tab_all')))), drawSources(data, section, own)]);
  };
  await draw();
  put(mine, box);
  renewing(mine, draw);
  let ticks = 0;
  every(5, mine, async () => { if (data.reading || data.histories.some(x => x.reading || !x.read) || ++ticks % 12 === 0) await draw(); });
}

/** How far each history is read. Without that nobody could tell whether a number is the whole of it. */
function sourcesRead(histories) {
  const line = x => {
    const name = titled(x.server);
    const known = x.read && sentence(x.since ? 'origins_read' : 'origins_read_all', { name, since: x.since && daySaid(x.since), when: moment(x.at) });
    if (x.reading) return [sign('runs', 'small'), x.all ? sentence('origins_reads', { name, done: number(x.done), all: number(x.all) }) : known || sentence('origins_begins', { name })];
    if (x.said) return [sign('ask', 'small'), [sentence('origins_failed', { name }), gap(), latin(x.said)]];
    return known ? [sign('ok', 'small'), known] : [sign('wait', 'small'), sentence('origins_unread', { name })];
  };
  return h('ul', { class: 'so-read' }, histories.map(x => { const [mark, text] = line(x); return h('li', {}, mark, h('div', {}, h('p', {}, text), x.reading && x.all > 0 && filled(100 * x.done / x.all))); }));
}

const SOURCE_TINTS = [['known', 'q4'], ['by_hand', 'qt'], ['before', 'qm'], ['no_site', 'q1'], ['rest', 'qo'], ['unread', 'qf']];
/** `own`: which of the two sections are switched on, of which this page can tell. */
function drawSources(data, section, own) {
  if (!data.histories.length) {
    const [title, text] = own.length ? firstStep(own.map(s => SECTIONS[s][2])) : ['', t('origins_off')];
    return [h('div', { class: 'opening' }, title && h('h2', {}, title), h('p', {}, text), h('div', { class: 'row' }, h('a', { class: 'btn go', href: own.length ? '#/apps' : '#/settings' }, t(own.length ? 'fix_connect' : 'to_settings')))), own.length > 0 && offLine(data.hidden, true)];
  }
  const { files } = data, told = SOURCE_TINTS.slice(0, 4).reduce((n, [k]) => n + files[k], files.unread), parts = SOURCE_TINTS.map(([k, tint]) => [k, tint, k === 'rest' ? Math.max(0, files.all - told) : files[k]]).filter(([, , n]) => n > 0), rows = [...data.rows, ...(data.nameless?.all > 0 || data.nameless?.has > 0 ? [data.nameless] : [])];
  const share = n => { const part = 100 * n / Math.max(files.all, told); return part < 1 ? hundredth(1, '', '<') : hundredth(Math.round(part)); };
  return [h('div', { class: 'two so-top' }, parts.length > 0 && h('section', {}, h('header', {}, h('h2', {}, t('origins_files'))), h('div', { class: 'share', 'aria-hidden': 'true' }, parts.map(([, tint, n]) => h('i', { class: tint, css: { '--v': n / Math.max(files.all, told) } })), h('span', { hidden: true })),
    h('ul', { class: 'sums' }, parts.map(([k, tint, n]) => h('li', {}, h('i', { class: tint, 'aria-hidden': 'true' }), h('span', {}, of('origins_kinds', k)), h('span', { class: 'sub' }, many('down_files', n)), share(n))))),
  h('section', {}, h('header', {}, h('h2', {}, t('origins_histories'))), sourcesRead(data.histories), h('p', { class: 'sm dim' }, t('origins_histories_text'), about.sections?.music && [gap(), t('origins_no_music')]))),
  rows.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('origins_sites'))), sourcesTable(rows, section)),
  data.few > 0 && h('p', { class: 'sm dim so-few' }, sentence('origins_few', { least: number(data.least), count: number(data.few) })), offLine(data.hidden, true)];
}

/** A site on each line. What there is to know stands below its numbers in words that count and do not accuse, and leads to
 *  just these downloads and findings. */
function sourcesTable(rows, section) {
  const names = of('origins_cols', 'site'), cols = ['all', 'has', 'replaced', 'last'], cell = (key, value, more = '') => h('div', { role: 'cell', class: `so-${key} ${more}`.trim() }, h('span', { class: 'so-name', 'aria-hidden': 'true' }, of('origins_cols', key)), value);
  const row = r => {
    const press = leadsWith(r.site || '-', section), hangs = Object.entries(r.hangs).sort((a, b) => b[1] - a[1]), waits = hangs.reduce((n, [, count]) => n + count, 0), count = (key, n) => sentence(key, { count: number(n), all: number(r.all) }), found = open => '#/security' + (open ? '' : '/gone');   // what left already stands under its own tab
    const notes = [r.danger > 0 && [sign('no', 'small'), h('a', { class: 'link', href: found(r.danger_open), onclick: press }, count('origins_danger', r.danger))], r.suspect > 0 && [sign('ask', 'small'), h('a', { class: 'link', href: found(r.suspect_open), onclick: press }, count('origins_suspect', r.suspect))],
      waits > 0 && [sign('odd', 'small th-quiet'), h('a', { class: 'link', href: section ? sectionPlace(section, 'down') : '#/down', onclick: press }, count('origins_waits', waits)), h('span', { class: 'faint' }, strung(hangs.slice(0, 3).map(([cause, n]) => [of('stuck', cause), ' ', h('span', { class: 'n' }, number(n))])))], r.failed > 0 && [sign('off', 'small'), h('span', {}, count('origins_broke', r.failed))]].filter(Boolean);
    return h('div', { role: 'row', class: 'so-row', 'data-row': 'site' + (r.site || '') }, h('div', { role: 'rowheader', class: 'so-site' }, r.site ? [origin(r), h('span', { class: 'faint' }, r.private ? t(r.guarded ? 'source_counts' : 'source_private') : r.kind === 'usenet' ? t('source_usenet') : '')] : h('span', {}, t('source_unknown'))),
      cell('all', [h('span', { class: 'n' }, sentence('has_parts', { have: number(r.came), all: number(r.all) })), filled(r.all ? 100 * r.came / r.all : 0, 'done')]), cell('has', number(r.has), 'n'), cell('replaced', number(r.replaced), r.replaced ? 'n' : 'n faint'), cell('last', r.last > 0 ? daySaid(r.last) : '\u2013'),
      notes.length > 0 && h('div', { role: 'cell', class: 'so-notes' }, h('ul', {}, notes.map(x => h('li', {}, x)))));
  };
  return h('div', { role: 'table', class: 'so', 'aria-label': t('origins_sites') }, h('div', { role: 'row', class: 'so-row so-head' }, h('div', { role: 'columnheader' }, names), cols.map(key => h('div', { role: 'columnheader', class: 'so-' + key }, of('origins_cols', key))), h('div', { role: 'columnheader', class: 'vh' }, of('origins_cols', 'notes'))), rows.map(row));
}
