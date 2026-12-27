/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
 * Part of plex-library-check, https://github.com/AbdelmonemAwad/plex-library-check
 *
 * This program is free software: you can redistribute it and/or modify it under the terms of the GNU
 * General Public License as published by the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version. It comes without any warranty; see the LICENSE file.
 */
'use strict';

// The downloads: what comes now, and what has come and is not in the library, with everything that can be done about it.

/** Where a download comes from. A site that keeps count of what its people share has a shield: nothing of it goes from here. */
const origin = s => !s ? '' : h('span', { class: 'src' + (s.guarded ? ' own' : ''), title: s.guarded ? t('source_guarded') : s.private ? t('source_private') : s.kind === 'usenet' ? 'Usenet' : null }, s.guarded && icon('shield'), s.site ? latin(s.site) : t(s.kind === 'usenet' ? 'source_usenet' : 'source_unknown'));
const speed = n => bdi(n >= 2 ** 20 ? `${(n / 2 ** 20).toFixed(1)} MB/s` : `${Math.round(n / 1024)} KB/s`);
/** A choice at the start of a row, for what is done with several at once. */
const choose = (chosen, key, value, draw, name) => h('label', { class: 'pickbox' }, h('input', { type: 'checkbox', 'aria-label': name, checked: chosen.has(key), onchange: e => { if (e.target.checked) chosen.set(key, value); else chosen.delete(key); draw(); } }));
/** The series somebody named for a download that nobody recognised stays named when it is looked into again. */
const named = d => d?.series ? { series: d.series } : {};
const why = (code, detail) => because(code, detail, 'cannot', 'errors');

/** Deleting is said in full before it is done: how many, how large, and that the library keeps what it has. */
async function drop(rows, then) {
  const block = h('input', { type: 'checkbox' }), again = h('input', { type: 'checkbox', onchange: () => { if (again.checked) block.checked = true; } });
  block.addEventListener('change', () => { if (!block.checked) again.checked = false; });
  if (!await ask([t('drop_ask', { count: many('downloads', rows.length) }), ' ', size(rows.reduce((n, r) => n + r.size, 0)), '. ', t('drop_keeps'), rows.length === 1 && h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, rows[0].release),
    h('label', { class: 'check' }, block, h('span', {}, t('drop_block'))), h('label', { class: 'check' }, again, h('span', {}, t('drop_again')))], t('drop_yes'))) return false;
  const kept = [];
  for (const some of portions(rows, 200)) {
    const done = await post('drop', { rows: some.map(r => ({ server: r.server, n: r.n })), block: block.checked, again: again.checked, confirm: true });
    follow(done.work);
    kept.push(...done.kept);
  }
  tell(kept.length ? [t('drop_kept', { count: many('downloads', kept.length) }), ' ', why(kept[0].why, kept[0].detail)] : t('drop_begun'));
  await then();
  return true;
}

async function downPage(mine) {
  let before = '', data, site = '';
  const open = new Set(), taught = {}, chosen = new Map(), looked = new Map(), top = h('div'), active = h('div'), stuck = h('div'), bar = h('div');
  const keyOf = r => r.server + r.n, films = r => r.server === 'radarr';
  const taking = r => films(r) && r.of && !['packed', 'disc', 'sample', 'done'].includes(r.cause);
  const show = async r => {
    const key = keyOf(r);
    if (looked.has(key)) { looked.delete(key); draw(); return; }
    looked.set(key, null);
    draw();
    try { looked.set(key, await get('examine', { server: r.server, n: r.n })); } catch (error) { looked.delete(key); draw(); throw error; }
    if (mine === turn) draw();
  };
  /** One that is open is looked into again. What somebody chose in it stays, as long as it is about the same pieces and the same files of the library. */
  const anew = async key => {
    const d = looked.get(key);
    if (!d) return;
    try {
      const now = await get('examine', { server: d.server, n: d.n, ...named(d) }), is = x => JSON.stringify([x.ids, x.has]);
      now.was = new Map([...(d.was || []), ...d.rows.map(x => [x.path, is(x)])]);   // also from before a server fell silent
      if (d.picked) now.picked = new Set([...[...d.picked].filter(p => !now.rows.some(x => x.path === p)), ...now.rows.filter(x => now.was.get(x.path) === is(x) ? d.picked.has(x.path) : x.fits).map(x => x.path)]);
      if (looked.get(key) === d) looked.set(key, now);
    } catch (error) { if (!(error instanceof Wrong)) throw error; if (looked.get(key) === d) looked.delete(key); }
  };
  const again = async r => { await anew(keyOf(r)); await look(true); };
  const unpack = r => async () => { const { work } = await post('unpack', { server: r.server, n: r.n }); tell(t('unpack_begun')); follow([work]); await look(true); };
  const who = r => async () => { taught[keyOf(r)] = (await post('who', { server: r.server, n: r.n })).rows; draw(); };
  const bringOne = async r => {
    if (!r.file && r.doubt && !await ask([...beware(r, r.language), t('bring_all_the_same', { title: `\u2068${r.title}\u2069` })], t('bring_short'))) return false;
    return bring([{ n: r.n, of: r.of, file: r.file }], r.title, !!r.file, beware(r, r.language));
  };

  /** The answers to "which one is it?", each with what taking it in would mean. */
  const answers = r => {
    const known = taught[keyOf(r)];
    if (!known) return '';
    return h('div', { class: 'choices' }, known.length ? known.map(m => h('div', {}, h('span', {}, latin(m.title), ' ', h('span', { class: 'n dim' }, m.year || ''), m.file ? h('span', { class: 'sm warn' }, ' ', t('is_there_already')) : ''),
      films(r) ? button(t('bring_as'), async () => { if (await bring([{ n: r.n, tmdb: m.tmdb, file: m.file }], m.title, !!m.file, beware({ ...m, release: r.release, sharp: r.sharp }, m.language))) delete taught[keyOf(r)]; }, { class: 'btn small' })
        : button(t('this_series'), async () => { looked.set(keyOf(r), await get('examine', { server: r.server, n: r.n, series: m.series })); delete taught[keyOf(r)]; draw(); }, { class: 'btn small' }))) : h('p', { class: 'sm dim' }, t(films(r) ? 'taught_none' : 'taught_none_series')));
  };

  const worthy = d => ['take', 'sharper', 'language', 'lossless'].includes(d.advice);
  /** What is known about one download, beside the file of the library that it would replace. */
  const panel = (r, d) => {
    if (!d) return h('div', { class: 'peek' }, h('p', { class: 'dim' }, t('peek_wait')));
    const has = d.has, now = d.new || {}, facts = [], words = list => (list || []).map(tongue).join(t('comma')) || t('unknown');
    const line = (name, mine, new_, better) => h('tr', {}, h('td', {}, name), has && h('td', {}, mine || t('unknown')), h('td', { class: better > 0 ? 'ok' : better < 0 ? 'x' : '' }, new_ || t('unknown')));
    const rank = s => ({ '4K': 4, '1080p': 3, '720p': 2 }[s] || 1), language = r.language, speaks = (list, name) => list?.includes(name);
    const table = d.new && h('table', { class: 'cmp runs' }, h('tr', {}, h('th'), has && h('th', {}, t('have_now')), h('th', {}, t('this_download'))),
      line(t('row_sharp'), has?.sharp, now.sharp + (now.hdr ? ` · ${of('hdr', now.hdr)}` : ''), has ? Math.sign(rank(now.sharp) - rank(has.sharp)) : 0), line(t('row_kind'), has && latin(has.quality), now.quality && latin(now.quality), 0),
      line(t('row_sound'), has && words(has.spoken), words(now.spoken), has && language ? speaks(now.spoken, language) - speaks(has.spoken, language) : 0), line(t('row_length'), has?.minutes && many('minutes', Math.round(has.minutes)), now.minutes ? many('minutes', Math.round(now.minutes)) : t('not_read'), 0), line(t('row_size'), has && size(has.size), size(now.size || r.size), 0));
    const fact = (name, value) => value !== '' && value !== null && value !== undefined && facts.push(h('div', {}, h('dt', {}, name), h('dd', {}, value))), torrent = d.torrent;
    fact(t('fact_source'), [origin(d.source), d.source.page && [' ', h('a', { class: 'link sm', href: d.source.page, target: '_blank', rel: 'noopener noreferrer' }, t('its_page'))]]);
    if (torrent) {
      fact(t('fact_state'), [of('torrent_states', torrent.state), torrent.part < 100 ? [' ', bdi(torrent.part + '%')] : torrent.secs > 3600 ? [t('comma'), t('for_time', { time: long(torrent.secs) })] : '']);
      fact(t('fact_ratio'), bdi(Number(torrent.ratio || 0).toFixed(2)));
      fact(t('fact_seeds'), torrent.seeds === null ? '' : number(torrent.seeds));
      fact(t('fact_added'), torrent.added ? moment(torrent.added) : '');
      fact(t('fact_error'), torrent.error && h('span', { class: 'bad', dir: 'auto' }, torrent.error));
    }
    fact(t('fact_folder'), d.path && h('span', { class: 'ltr sm wraps' }, d.path));
    const media = d.media, tracks = media && (media.sound || []).map(s => h('span', {}, s.language ? tongue(s.language) : t('unknown'), ' ', latin([s.codec, s.channels > 2 ? `${s.channels - 1}.1` : s.channels ? `${s.channels}.0` : ''].filter(Boolean).join(' '))));
    if (tracks?.length) fact(t('fact_sound'), tracks.slice(0, 8).flatMap((x, i) => i ? [t('comma'), x] : [x]));
    if (media?.texts?.length) fact(t('fact_texts'), [...new Set(media.texts.map(x => x.language ? tongue(x.language) : t('unknown')))].slice(0, 12).join(t('comma')));
    const files = d.files.rows.length > 0 && h('details', { class: 'fold' }, h('summary', {}, t('files_in', { count: number(d.files.count) })), h('ul', { class: 'fileslist' }, d.files.rows.map(f => h('li', {}, h('span', { class: 'name', dir: 'ltr' }, f.name), h('span', { class: 'xs dim' }, of('file_kinds', f.kind)), h('span', { class: 'xs n' }, size(f.size))))));
    const said = d.said.length > 0 && h('details', { class: 'fold', open: true }, h('summary', {}, t('server_words', { server: titled(r.server) })), h('ul', { class: 'said' }, d.said.map(x => h('li', { class: 'sm', dir: 'auto' }, x))));
    const crates = d.crates.map(c => h('p', { class: 'sm' }, h('b', {}, t(c.kind === 'zip' ? 'crate_zip' : 'crate_rar', { parts: number(c.parts) })), ' ', c.files.slice(0, 3).map((f, i) => [i ? t('comma') : '', latin(f.name), ' ', h('span', { class: 'dim' }, size(f.size))])));
    return h('div', { class: 'peek' }, h('p', { class: 'advice ' + (worthy(d) ? 'good' : ['fake', 'broken'].includes(d.advice) ? 'bad' : 'dim') }, of('advice', d.advice === 'take' && d.rows.some(x => x.has) ? 'pieces' : d.advice)),
      h('div', { class: 'peek2' }, h('div', {}, table, crates), h('dl', { class: 'facts' }, facts)), d.silent.map(x => h('p', { class: 'sm warn' }, because(x.code, x.detail))), r.server !== 'radarr' && pieces(r, d), said, files, answers(r), acts(r, d));
  };

  /** Episodes and songs: which file is which, and which of them go in. */
  const pieces = (r, d) => {
    if (!d.rows.length) return '';
    const picked = d.picked ||= new Set(d.rows.filter(x => x.fits).map(x => x.path)), sum = d.rows.filter(x => picked.has(x.path)), held = x => x.has ? x.has.files || [x.has.file] : [], old = [...new Set(sum.flatMap(held))];
    return h('div', { class: 'pieces' }, h('ul', {}, d.rows.map(x => h('li', {}, h('label', { class: 'pickbox' }, h('input', { type: 'checkbox', 'aria-label': x.name, checked: picked.has(x.path), disabled: !x.ids.length || !!d.can.take, onchange: e => { if (e.target.checked) picked.add(x.path); else picked.delete(x.path); draw(); } })), h('b', { class: 'n ltr' }, x.number || '–'),
      h('div', {}, h('span', {}, x.what ? latin(x.what) : h('span', { class: 'dim' }, t('piece_unknown'))), h('div', { class: 'xs faint name', dir: 'ltr' }, x.name), x.why.map(w => h('div', { class: 'xs warn', dir: 'auto' }, w))), h('span', { class: 'sm' }, x.quality ? latin(x.quality) : '', t('comma'), size(x.size)), h('span', { class: 'sm dim' }, x.has ? [t('have_now'), ' ', x.has.sharp ? latin(x.has.sharp) : '', ' ', size(x.has.size)] : t('piece_new'))))),
      !d.can.take && button(t('take_pieces', { count: number(sum.length) }), async () => {
        if (!sum.length) return;
        if (old.length && !await ask([t('take_ask', { count: many(r.server === 'lidarr' ? 'songs' : 'episodes', old.length) }), ' ', t(d.bin ? 'bring_bin' : 'bring_no_bin').replaceAll('Radarr', titled(r.server))], t('bring_yes'))) return;
        const { work } = await post('take', { server: r.server, n: r.n, series: d.series || undefined, files: sum.map(x => ({ path: x.path, ids: x.ids, has: held(x) })), confirm: true });
        tell(t('bring_begun')); follow([work]); await look(true);
      }, { class: sum.length ? 'btn small go' : 'btn small', 'aria-disabled': sum.length ? undefined : 'true' }));
  };

  const acts = (r, d) => {
    const can = d.can, not = [...new Set([can.drop && `${t('no_drop')} ${why(can.drop)}`, (d.crates.length || d.advice === 'unpack') && can.unpack && can.unpack !== 'not_packed' && `${t('no_unpack')} ${why(can.unpack)}`, d.advice === 'who' && can.who && why(can.who), can.take && !['no_file', 'who'].includes(can.take) && `${t('no_take')} ${why(can.take)}`].filter(Boolean))];
    return [h('div', { class: 'row acts' }, films(r) && !can.take && r.of && button(t('bring_short'), () => bringOne(r), { class: worthy(d) ? 'btn small go' : 'btn small' }), !can.unpack && button(t(d.unpacked ? 'unpack_again' : 'unpack'), unpack(r), { class: d.unpacked ? 'btn small' : 'btn small go' }), !can.who && button(t(films(r) ? (r.of ? 'other_film' : 'who_is_it') : 'which_series'), who(r), { class: 'btn small' }),
      d.torrent && !can.verify && button(t('verify'), async () => { await post('torrents', { what: 'verify', ids: [d.torrent.hash] }); tell(t('verify_begun')); await again(r); }, { class: 'btn small' }), button(t('look_again'), () => again(r), { class: 'btn small quiet' }), d.torrent && h('a', { class: 'btn small quiet', href: '#/torrents/' + d.torrent.id }, t('in_transmission')),
      !can.drop && button(t('drop_one'), () => drop([r], () => look(true)), { class: 'btn small quiet bad' })), not.map(x => h('p', { class: 'xs faint' }, x))];
  };

  const row = (g, r) => {
    const key = keyOf(r), is = looked.has(key);
    r.cause = g.cause;
    return h('li', { 'data-row': key, class: is ? 'open' : '' }, choose(chosen, key, r, draw, r.title || r.release), poster(r.art, r.art ? '' : '…'), h('div', {}, r.title ? h('b', {}, latin(r.title), ' ', h('span', { class: 'n dim' }, r.year || '')) : h('b', { class: 'dim' }, t('nobody_knows')), r.sub && h('span', { class: 'sm dim' }, ' ', latin(r.sub)),
      h('div', { class: 'xs faint name', dir: 'ltr' }, r.release), h('div', { class: 'xs meta' }, origin(r.source), !films(r) && h('span', { class: 'dim' }, titled(r.server)), h('span', { class: 'n' }, r.sharp ? [r.sharp, t('comma')] : '', size(r.size))), r.has && !r.doubt && h('div', { class: 'sm ' + (r.helps ? 'link' : 'dim') }, t({ sharper: 'better_than', language: 'helps_language', fault: 'helps_fault' }[r.helps] || 'not_better', { has: r.has, language: tongue(r.language) })),
      r.doubt && h('div', { class: 'sm warn' }, t(films(r) ? 'bring_doubt' : 'doubt_other')), !r.right && h('div', { class: 'sm warn' }, foreign(r, r.language)), !is && answers(r)),
      r.busy ? h('span', { class: 'sm dim' }, t(r.busy === 'unpack' ? 'unpack_busy' : r.busy === 'drop' ? 'drop_busy' : 'bring_busy'), r.part ? [' ', bdi(r.part + '%')] : '') : h('div', { class: 'row tight' }, is ? '' : taking(r) ? button(t('bring_short'), () => bringOne(r), { class: r.ready ? 'btn small go' : 'btn small' }) : films(r) && !r.of && ['title', 'unread', 'other'].includes(g.cause) ? button(t('who_is_it'), who(r), { class: 'btn small' }) : g.cause === 'packed' && button(t('unpack'), unpack(r), { class: 'btn small' }),
        button(t(is ? 'fold' : 'examine'), () => show(r), { class: 'btn small quiet', 'aria-expanded': String(is) }), button(t('hide'), () => decide('hidden', r.key, r.title || r.release, () => look(true)), { class: 'btn small quiet' })), is && panel(r, looked.get(key)));
  };

  const group = g => {
    const faces = g.rows.filter(r => r.art).slice(0, 5), is = open.has(g.cause), sure = g.rows.filter(r => r.ready), all = g.rows.every(r => chosen.has(keyOf(r)));
    return h('article', { class: 'grp' + (is ? ' open' : ''), 'data-row': g.cause }, h('div', { class: 'about' }, h('div', {}, h('h3', {}, h('span', { class: 'n' }, number(g.count)), of('stuck', g.cause)), h('p', { class: 'sm dim' }, of('stuck_text', g.cause), ' ', h('span', { class: 'n' }, size(g.size)))), h('div', { class: 'fan5' }, faces.map(r => poster(r.art))),
      h('div', { class: 'row tight' }, sure.length > 0 && button(t('bring_sure', { count: sure.length }), () => bring(sure.map(r => ({ n: r.n, of: r.of, file: 0 })), '', false), { class: 'btn go' }), button(t(is ? 'fold' : 'show_them'), async () => { if (is) open.delete(g.cause); else open.add(g.cause); draw(); }, { 'aria-expanded': String(is) }))),
      is && h('div', { class: 'row tight grpacts' }, h('label', { class: 'check sm' }, h('input', { type: 'checkbox', checked: all, onchange: () => { for (const r of g.rows) { r.cause = g.cause; if (all) chosen.delete(keyOf(r)); else chosen.set(keyOf(r), r); } draw(); } }), h('span', {}, t('choose_all'))), g.cause === 'worse' && !site && button(t('hide_all'), async () => { if (!await ask(t('hide_all_ask', { count: many('downloads', g.count) }), t('hide'))) return; await post('hide', { cause: g.cause }); await look(true); }, { class: 'btn small quiet' })),
      is && h('ul', { class: 'rows' }, g.rows.map(r => row(g, r))), is && g.count > g.rows.length && h('p', { class: 'sm dim' }, t('first_only', { count: g.rows.length })));
  };

  const drawBar = () => {
    const rows = [...chosen.values()], own = rows.filter(r => r.source?.guarded), free = rows.filter(r => !r.source?.guarded), sure = rows.filter(r => taking(r) && !r.busy && !r.doubt && !r.file);
    swap(bar, rows.length > 0 && h('div', { class: 'bulk', role: 'region', 'aria-label': t('chosen') }, h('span', {}, many('chosen', rows.length), t('comma'), size(rows.reduce((n, r) => n + r.size, 0)), own.length > 0 && h('span', { class: 'sm dim' }, ' ', t('chosen_guarded', { count: number(own.length) }))), h('div', { class: 'row tight' },
      sure.length > 0 && button(t('bring_these', { count: number(sure.length) }), async () => { await bring(sure.map(r => ({ n: r.n, of: r.of, file: 0 })), '', false); chosen.clear(); draw(); }, { class: 'btn small go' }), button(t('hide'), async () => { for (const r of rows) await post('decide', { what: 'hidden', key: r.key, title: r.title || r.release }); chosen.clear(); tell(t('hidden_these', { count: many('downloads', rows.length) })); await look(true); }, { class: 'btn small' }),
      free.length > 0 && button(t('drop_these', { count: number(free.length) }), async () => { if (await drop(free, async () => { chosen.clear(); await look(true); })) draw(); }, { class: 'btn small bad' }), button(t('choose_none'), async () => { chosen.clear(); draw(); }, { class: 'btn small quiet' }))));
  };

  const draw = () => {
    const all = data.stuck.reduce((n, g) => n + g.count, 0), bytes = data.stuck.reduce((n, g) => n + g.size, 0), of_all = data.sites.reduce((n, s) => n + s[1], 0);
    const chip = (name, text, count, own) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(site === name), onclick: async () => { site = name; await look(true); } }, own && icon('shield'), text, h('span', { class: 'n' }, number(count)));
    swap(top, notice(data), heading(t('down'), t('down_text', { active: many('downloads', data.active.length), waits: many('downloads', data.waits) }), h('div', { class: 'row' }, data.transmission && h('a', { class: 'btn small', href: '#/torrents' }, t('torrents')), Object.entries(data.pages).map(([s, url]) => h('a', { class: 'btn small quiet', href: url, target: '_blank', rel: 'noopener noreferrer' }, t('open_in', { name: titled(s) }))))));
    swap(active, h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('lane_now')), h('span', { class: 'dim sm' }, many('downloads', data.active.length))), data.active.length ? h('ul', { class: 'dl' }, data.active.slice(0, 12).map(a => h('li', { 'data-row': a.server + a.n }, poster(a.art), h('div', {}, h('b', {}, latin(a.title || a.release)), a.server === 'sonarr' && a.season !== null && h('span', { class: 'dim' }, t('comma'), t('season', { number: a.season })), h('div', { class: 'xs meta' }, origin(a.source), h('span', { class: 'faint name', dir: 'ltr' }, a.release))), h('div', { class: 'bar' }, h('i', { class: 'q4', css: { width: a.part + '%' } })), h('span', { class: 'n' }, bdi(a.part + '%')), h('span', { class: 'sm dim n' }, ahead(a.rest))))) : h('p', { class: 'dim' }, t('down_none'))));
    swap(stuck, data.failed.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('work_left')), button(t('clear_list'), async () => { await post('clear'); await look(); }, { class: 'btn small quiet' })), h('ul', { class: 'plain' }, data.failed.map(j => h('li', { 'data-row': 'j' + j.id }, h('div', {}, ended(j)), h('span', { class: 'sm faint' }, moment(j.at)))))),
      of_all > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('lane_stuck')), h('span', { class: 'dim sm' }, many('downloads', all), t('comma'), size(bytes))), data.sites.length > 1 && h('div', { class: 'chips', role: 'group', 'aria-label': t('fact_source') }, chip('', t('all_sources'), of_all), data.sites.slice(0, 12).map(([name, count, own]) => chip(name || '-', name ? latin(name) : t('source_unknown'), count, own))),
        !data.transmission && h('p', { class: 'notice' }, t('no_transmission_yet'), ' ', h('a', { class: 'link', href: '#/app/transmission' }, t('connect_it'))), data.stuck.map(group)));
    drawBar();
  };
  const look = async anew => {
    const now = await get('downloads', site ? { site } : {}), same = JSON.stringify(now);
    if (mine !== turn) return;
    if (site && !now.sites.some(([name]) => (name || '-') === site)) { site = ''; await look(true); return; }   // the last one of that tracker is gone
    if (same === before && !anew) return;
    before = same; data = now; bring.bin = data.bin;
    const there = new Map(data.stuck.flatMap(g => g.rows.map(r => [keyOf(r), r])));
    for (const key of [...chosen.keys()]) if (there.has(key)) chosen.set(key, { ...there.get(key), cause: chosen.get(key).cause }); else if (!site) chosen.delete(key);
    draw();
  };
  put(mine, h('div', { class: 'wrap' }, top, stuck, active), bar);
  await look();
  renewing(mine, async () => { for (const key of [...looked.keys()]) await anew(key); await look(true); });
  every(15, mine, look);
}
/** A length of time that is long: how long something has been shared. */
const long = seconds => seconds < 5400 ? many('minutes_ahead', Math.max(1, Math.round(seconds / 60))) : seconds < 172800 ? many('hours', Math.round(seconds / 3600)) : many('days', Math.round(seconds / 86400));
