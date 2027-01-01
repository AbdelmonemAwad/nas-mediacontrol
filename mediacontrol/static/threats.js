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

// Security: files whose names give away that they are not what somebody waits for, where they came from, and what can be done
// about them. The desk judges them by their names alone, so the page speaks of signs and never says that all is well.

const THREAT_TABS = ['open', 'odd', 'trusted', 'gone'], THREAT_PAGE = 60, THREAT_LOADS = 60000, THREAT_SIGN = { danger: 'no', suspect: 'ask', odd: 'odd' }, THREAT_TONE = { danger: 'bad', suspect: 'warn', odd: 'dim' };
/** How the page was left, for whoever comes back to a finding from its torrent. Whoever opens the page anew sees everything: a
 *  choice of last week must not hide what is dangerous today. */
const threatView = { state: 'open', section: '', site: '', page: 0 };

// ---- a name that may play tricks on whoever reads it

/** What nobody sees in a name, or what turns its letters round: many blanks in a row, one dot after the other, and signs that
 *  have no shape. Two of these join letters, in Persian and in small pictures, and change nothing else. */
const UNSEEN = /([\t\p{Zs}\u00ad\u115f\u1160\u200b\u2800\u3164\uffa0]{4,})|([._])\2{7,}|([\p{Cc}\p{Zl}\p{Zp}\u115f\u1160\u2800\u3164\uffa0]|(?![\u200c\u200d])\p{Cf})\3*/gu;
const unseen = ([all, blanks, dot, one]) => blanks ? `\u2423\u00d7${[...blanks].length}` : dot ? `${dot}\u00d7${all.length}` : `\u27e8U+${one.codePointAt(0).toString(16).toUpperCase().padStart(4, '0')}\u27e9${all.length > one.length ? `\u00d7${all.length / one.length}` : ''}`;
/** A name with all of that written out, where there is only room for text. */
const spelled = text => String(text).replace(UNSEEN, (...found) => unseen(found));
/** And for a name on any other page, only with what would turn the rest of the line. Names in Arabic have the other marks by right. */
const plainly = text => String(text).replace(/[\u202a-\u202e\u2066-\u2069]/g, one => unseen([one, '', '', one]));

/** A name in its parts: the folder it lies in, what stands before its true ending, that ending, and the blanks and dots behind
 *  it that a computer looks past. The desk takes them apart in the same way. */
function threatParts(file) {
  const cut = Math.max(file.lastIndexOf('/'), file.lastIndexOf('\\')) + 1, base = file.slice(cut), whole = base.replace(/[ .]+$/, '').replace(/\.(?:part|!qb|!ut|crdownload)$/i, '').replace(/[ .]+$/, ''), dot = whole.lastIndexOf('.');
  return dot >= 0 && /^\s*[a-z0-9]+(?:-ms)?\s*$/i.test(whole.slice(dot + 1)) ? [file.slice(0, cut), base.slice(0, dot), whole.slice(dot), base.slice(whole.length)] : [file.slice(0, cut), base, '', ''];
}
/** A part of a name as pieces for the page. None of the signs that turn letters gets into it. `brief`: what is very long is left out in the middle. */
function threatPieces(text, brief) {
  const out = [], plain = part => { const all = [...part]; return brief && all.length > 90 ? `${all.slice(0, 55).join('')}\u2026${all.slice(-30).join('')}` : part; };
  let from = 0;
  for (const found of text.matchAll(UNSEEN)) {
    if (found.index > from) out.push(plain(text.slice(from, found.index)));
    out.push(h('bdi', { class: 'th-sign', dir: 'ltr' }, unseen(found)));
    from = found.index + found[0].length;
  }
  if (from < text.length) out.push(plain(text.slice(from)));
  return brief && out.length > 16 ? [...out.slice(0, 8), '\u2026', ...out.slice(-8)] : out;
}
/** The name of a file as it truly is: always from left to right, with its true ending apart, so that nobody reads past it.
 *  `brief`: without the folder, unless the trick is in there or the file has no ending that could tell what it is. */
function threatName(file, brief) {
  const [folder, stem, ending, rest] = threatParts(file);
  return h('bdi', { class: 'th-name', dir: 'ltr' }, folder && (!brief || !ending || spelled(folder) !== folder) && h('span', { class: 'th-folder' }, threatPieces(folder, brief)), threatPieces(stem, brief), ending && h('b', { class: 'th-end', title: t('threat_ending') }, threatPieces(ending, brief)), rest && h('span', { class: 'faint' }, threatPieces(rest, brief)));
}

// ---- on the other pages

/** On the row of a download or a torrent: that something was found in it, with the way there. */
const threatMark = level => level in THREAT_TONE ? h('a', { class: `th-mark ${THREAT_TONE[level]}`, href: '#/security', title: t('threat_see') }, sign(THREAT_SIGN[level], 'small'), of('threat_levels', level)) : '';
/** What is open in a download or a torrent that somebody has opened, above everything else. */
function threatsHere(list) {
  const rows = (list || []).filter(r => r.state === 'open' && r.level !== 'odd'), most = 3;
  return rows.length > 0 && h('div', { class: 'th-here' + (rows[0].level === 'danger' ? ' th-danger' : ' th-suspect') }, h('ul', {}, rows.slice(0, most).map(r => h('li', { 'data-row': 'threat' + r.key, class: 'th-' + r.level }, sign(THREAT_SIGN[r.level]), h('div', { class: 'th-found' }, h('p', {}, h('b', { class: THREAT_TONE[r.level] }, of('threat_levels', r.level), colon()), threatName(r.file, true)), h('p', { class: 'sm dim' }, of('threat_signs', r.sign), t('full_stop'), r.level === 'danger' && [gap(), t('threat_shut')])),
    h('a', { class: 'btn small', href: '#/security/' + r.key }, t('threat_what_to_do'))))), rows.length > most && h('a', { class: 'link sm', href: '#/security' }, t('and_more', { count: number(rows.length - most) })));
}
/** The name of a file in a list of any other page: taken apart where something was found in it, or where it would fool the eye. */
const threatFile = (list, name) => list?.some(r => r.file === name) || plainly(name) !== name || /[\t\p{Zs}\u2800\u3164]{4}/u.test(name) ? threatName(name) : name;

// ---- the page

async function securityPage(mine, part = '') {
  const wanted = /^[0-9a-f]{12}$/.test(part) ? part : '', tabOf = d => d.state === 'open' && d.level === 'odd' ? 'odd' : d.state, tabPlace = s => '#/security' + (s === 'open' ? '' : '/' + s);
  let state = THREAT_TABS.includes(part) ? part : 'open', data = null, led = null, asks = 0, unfolded = false;   // led: the finding that an address leads to, which may stand on another page of the list
  const open = new Map(), chosen = new Map(), beside = new Set(), looked = new Map();   // looked: when each of those that are open was asked for last
  let told = new Map();
  if (wanted) {
    try { led = await get('threats/' + wanted); } catch (error) { if (!['gone', 'section_off'].includes(error.code)) throw error; tell(why(error.code)); }
    if (mine !== turn) return;
    if (led) { state = tabOf(led); open.set(wanted, led); }
  }
  if (!led || threatView.state !== state) Object.assign(threatView, { state, page: 0, ...ledWith() });
  const top = h('div'), scope = h('div'), tabs = h('nav', { class: 'tabs in', 'aria-label': t('security') }), which = h('div', { class: 'which', role: 'group', 'aria-label': t('which_section') }), from = h('div', { class: 'th-site' }), about_ = h('p', { class: 'th-about' }), whole = h('div', { class: 'th-whole' }),
    list = h('ul', { class: 'th-list' + (state === 'gone' ? ' th-past' : '') }), none = h('div'), foot = h('div', { class: 'tor-foot' }), whence = h('div'), left = h('div'), bar = h('div');

  const read = async () => {
    const n = ++asks;
    let now;
    try { now = await get('threats', { state, section: threatView.section, site: threatView.site, page: threatView.page }); } catch (error) {
      if (error.code !== 'section_off' || !threatView.section) throw error;
      Object.assign(threatView, { section: '', page: 0 });   // it was switched off in another window
      return read();
    }
    if (mine !== turn || n !== asks) return;
    const rows = now.rows.filter(r => r.named), says = new Map(rows.map(r => [r.key, JSON.stringify(r)])), moves = loading(), other = rows.filter(r => open.get(r.key) && told.has(r.key) && (told.get(r.key) !== says.get(r.key) || open.get(r.key).can.drop === 'busy' || moves.has(r.key)));
    data = now; told = says; threatView.page = now.page;
    if (led && (tabOf(led) !== state || says.has(led.key))) led = null;
    for (const key of chosen.keys()) if (!says.has(key)) chosen.delete(key);
    draw();
    for (const r of other) await look(r.key);   // one that is open follows what has changed about it, and what is still on its way
  };
  /** Of each torrent that is loading, one of its findings that are open: how far it is, Transmission is asked once a minute and not
   *  for each of them. One that is paused goes nowhere. */
  const loading = () => {
    const keys = new Map(), last = new Map(), when = key => looked.get(key) || 0;
    for (const [key, d] of open) if (d?.torrent?.part < 100 && d.torrent.state !== 'stopped' && d.state !== 'gone') {
      const id = d.torrent.hash;
      if (!keys.has(id) || when(key) < when(keys.get(id))) keys.set(id, key);   // each of them has its turn
      last.set(id, Math.max(last.get(id) || 0, when(key)));
    }
    return new Set([...keys].filter(([id]) => Date.now() - last.get(id) >= THREAT_LOADS).map(([, key]) => key));
  };
  const change = what => async () => { Object.assign(threatView, { page: 0 }, what); open.clear(); chosen.clear(); led = null; await read(); };
  /** One finding with all there is about it. One that is gone meanwhile closes. */
  const look = async key => {
    looked.set(key, Date.now());
    try {
      const d = await get('threats/' + key);
      if (open.has(key)) open.set(key, d);
      if (led?.key === key) led = d;
    } catch (error) {
      open.delete(key);
      if (led?.key === key) led = null;
      if (mine === turn) drawList();
      throw error;
    }
    if (mine === turn) drawList();
  };
  /** After something was done with one: that one first, since its row may stand in another list by now. */
  const anew = async key => { if (open.get(key)) await look(key).catch(error => { if (!(error instanceof Wrong)) throw error; }); if (mine === turn) await read(); };
  const turned = async r => {
    const shut = open.has(r.key);
    history.replaceState(null, '', shut ? tabPlace(state) : '#/security/' + r.key);   // whoever comes back from its torrent finds it open
    if (shut) { open.delete(r.key); drawList(); return; }
    open.set(r.key, null);
    drawList();
    await look(r.key);
  };

  // ---- what is done with one

  const trust = async (keys, on) => {
    const { done } = await post('threats/trust', { keys, on });
    tell(many(on ? 'threat_trusted' : 'threat_untrusted', done), t('undo'), async () => { await post('threats/trust', { keys, on: !on }); if (mine === turn) await (keys.length > 1 ? read() : anew(keys[0])); });
    for (const key of keys) { chosen.delete(key); if (keys.length > 1) open.delete(key); }
    await (keys.length > 1 ? read() : anew(keys[0]));
  };
  const leave = d => async () => { if (await torrentAct('files', [{ hash: d.torrent.hash }], { unwanted: [d.n] })) tell(t('threat_leave_done')); await anew(d.key); };
  const drops = d => () => drop([{ ...d.download, size: d.torrent?.size, release: d.release, title: d.known ? d.release : '' }], () => anew(d.key));
  const removes = d => async () => {
    if (!await ask([phrase('threat_remove_ask', { size: size(d.torrent.size) }), !d.known && [gap(), t('only_unknown')], h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, plainly(d.release))], t('torrent_remove'), '', true)) return;
    await torrentAct('remove', [{ hash: d.torrent.hash }], { files: true }, true);
    await anew(d.key);
  };
  const again = d => async () => { const { looked } = await post('threats/again', { key: d.key }); tell(t(looked ? 'threat_again_done' : 'threat_again_later')); await anew(d.key); };

  /** What can be done about it, each with what it means, and of what cannot be done the reason. */
  const acts = d => {
    const { can, torrent } = d, library = d.place === 'library', loads = !library && torrent?.part < 100, lines = [], held = new Map(), plain = { class: 'btn small' }, away = { class: 'btn small away' };
    const line = (name, text, act, given) => lines.push(h('li', {}, button(name, act, given), h('p', {}, text)));
    const not = (name, code) => { const reason = why(code, d.silent.find(x => x.code === code)?.detail); held.set(reason, [...held.get(reason) || [], name]); };   // what has the same reason is one line
    if (library) held.set(t('threat_in_library', { name: titled(SECTIONS[d.section]?.[2] || 'radarr') }), [t('threat_delete')]);
    else {
      if (!can.leave) line(t('threat_leave'), t('threat_leave_text'), leave(d), d.level === 'danger' ? { class: 'btn small go' } : plain);
      else if (loads) not(t('threat_leave'), can.leave);
      if (!can.drop) line(t('down_drop'), t('down_drop_text'), drops(d), away);
      else if (can.drop !== 'busy' && !can.remove) line(t('threat_remove'), t('threat_remove_text'), removes(d), away);
      else if (can.drop !== 'not_queued') not(t('down_drop'), can.drop);
      else not(t('threat_remove'), can.remove);
    }
    for (const [reason, names] of held) lines.push(h('li', {}, h('span', { class: 'th-not' }, sign('off', 'small'), h('span', {}, names.join(t('comma')))), h('p', {}, reason)));
    line(t(d.state === 'trusted' ? 'threat_untrust' : 'threat_trust'), t(d.state === 'trusted' ? 'threat_untrust_text' : 'threat_trust_text'), () => trust([d.key], d.state !== 'trusted'), plain);
    return [(d.level === 'odd' || can.drop && can.remove) && h('p', {}, t(d.level === 'odd' ? 'threat_do_nothing' : 'threat_closed')), h('ul', { class: 'th-acts' }, lines)];
  };
  const facts = d => {
    const out = [], torrent = d.torrent, [folder] = threatParts(d.file), fact = (name, value) => value && out.push(h('div', {}, h('dt', {}, name), h('dd', {}, value)));
    fact(t('threat_lies'), [of('threat_places', d.place), (d.in || folder) && h('bdi', { class: 'th-name faint', dir: 'ltr' }, threatPieces([d.in, folder.slice(0, -1)].filter(Boolean).join('/')))]);
    fact(t('row_size'), d.size !== null && size(d.size));
    fact(t(d.place === 'library' ? 'threat_title' : 'threat_release'), d.release && h('span', { class: 'wraps', dir: d.place === 'library' ? 'auto' : 'ltr' }, plainly(d.release)));
    fact(t('fact_source'), cameFrom({ ...d.source, group: d.source.group || d.group }, d.download?.server || SECTIONS[d.section]?.[2], { when: 0, page: torrent?.page || d.source.page }));
    fact(t('which_section'), d.section ? of('sections', d.section) : t('unsorted'));
    fact(t('threat_torrent'), torrent && [of('torrent_states', torrent.state), torrent.part < 100 && [' ', bdi(percent(torrent.part))], t('comma'), t('torrent_ratio', { ratio: digits(Number(torrent.ratio || 0), 2) })]);
    fact(t('fact_added'), d.added > 0 && moment(d.added));
    return h('dl', { class: 'facts' }, out);
  };
  const files = d => {
    const { rows, count } = d.files, mild = ['link', 'stub', 'disc'], mark = s => s ? sign(mild.includes(s) ? 'odd' : 'ask', mild.includes(s) ? 'small th-quiet' : 'small') : h('span'), fold = h('details', { open: beside.has(d.key), ontoggle: e => { if (e.target.open) beside.add(d.key); else beside.delete(d.key); } }, h('summary', {}, t('threat_others', { count: number(count) })), h('ul', { class: 'th-files' }, rows.map(f => h('li', {}, mark(f.sign), h('div', {}, f.sign ? threatName(f.name) : h('bdi', { class: 'th-name', dir: 'ltr' }, threatPieces(f.name)), f.sign && h('small', {}, of('threat_signs', f.sign))), f.size !== null && sized(f.size))), count > rows.length && h('li', { class: 'faint' }, h('span'), t('first_only', { count: number(rows.length) }))));
    return count > 0 && fold;
  };
  const panel = d => {
    if (!d) return h('p', { class: 'th-waits', role: 'status' }, sign('runs'), t('loading'));
    const gone = d.state === 'gone', keeper = d.torrent?.id && data.looked.transmission;
    return h('div', { class: 'th-case' }, h('div', { class: 'th-main' }, h('h4', {}, t('threat_means_head')), h('p', { class: 'th-means' }, of('threat_means', d.sign), gap(), of('threat_harmless', d.sign)), d.silent.length > 0 && h('div', {}, d.silent.map(x => h('p', { class: 'sm warn' }, because(x.code, x.detail)))),
      !gone && [h('h4', {}, t('log_do')), acts(d), h('div', { class: 'row' }, d.place !== 'library' && button([icon('again'), t('look_again')], again(d), { class: 'btn small quiet' }), keeper && h('a', { class: 'btn small quiet', href: '#/torrents/' + d.torrent.id }, icon('flow'), t('in_transmission')), d.download && h('a', { class: 'btn small quiet', href: downPlace(d.download.server) }, icon('down'), t('threat_to_downloads')), d.title && h('a', { class: 'btn small quiet', href: titlePlace(d.title.server, d.title.n) }, icon(d.title.server === 'radarr' ? 'film' : 'series'), t('title_all')))], files(d)),
      h('div', { class: 'th-side' }, facts(d), h('h4', {}, t('threat_history')), h('ol', { class: 'th-line-of-time' }, h('li', {}, h('time', {}, moment(d.first)), t('threat_found')), d.done.map(x => h('li', {}, h('time', {}, moment(x.at)), of('threat_done', x.what)))), d.more > 0 && h('p', { class: 'sm dim' }, many('threat_more', d.more))));
  };

  // ---- the parts of the page

  const level = r => h('span', { class: `th-level ${THREAT_TONE[r.level]}` }, sign(THREAT_SIGN[r.level], r.level === 'odd' ? 'th-quiet' : ''), of('threat_levels', r.level));
  const picks = () => state !== 'gone';
  const row = (r, i) => {
    const box = picks() && h('span');
    if (!r.named) return h('li', { class: 'th-veiled', 'data-row': 'veiled' + i }, h('div', { class: 'th-line' }, box, level(r), h('div', { class: 'th-what' }, h('p', { class: 'th-called' }, r.hidden === 'veil' ? t('threat_veiled') : r.section ? t('threat_hidden', { section: of('sections', r.section) }) : t('threat_hidden_some')), h('p', {}, of('threat_signs', r.sign))), h('div', { class: 'th-from' }, h('a', { class: 'link', href: r.hidden === 'veil' ? '#/torrents/settings' : '#/settings' }, t(r.hidden === 'veil' ? 'torrent_settings' : 'to_settings')))));
    const is = open.has(r.key), at = state === 'gone' ? r.gone : r.first;
    return h('li', { 'data-row': r.key, class: `th-${r.level}${is ? ' open' : ''}` }, h('div', { class: 'th-line' + (chosen.has(r.key) ? ' chosen' : '') }, box && choose(chosen, r.key, r, () => { drawList(); drawBar(); }, spelled(r.file)), level(r),
      h('div', { class: 'th-what' }, h('h3', { class: 'th-called' }, h('button', { type: 'button', 'aria-expanded': String(is), onclick: doing(() => turned(r)) }, threatName(r.file, !is))), h('p', {}, of('threat_signs', r.sign), r.place !== 'download' && [t('comma'), of('threat_in', r.place)]), r.release && !is && h('p', { class: 'th-of cut', dir: r.place === 'library' ? 'auto' : 'ltr', title: plainly(r.release) }, plainly(r.release)), state === 'gone' && r.done.length > 0 && !is && h('p', { class: 'th-ended' }, of('threat_done', r.done.at(-1).what))),
      h('div', { class: 'th-from' }, (r.place !== 'library' || r.source.site) && origin(r.source), h('span', {}, r.section ? of('sections', r.section) : t('unsorted'))), h('time', { title: moment(at) }, h('span', { class: 'vh' }, t(state === 'gone' ? 'threat_left' : 'threat_found'), ' '), daySaid(at)), icon('unfold')), is && panel(open.get(r.key)));
  };
  const drawTop = () => {
    const { danger, suspect } = data.counts.open, { torrents, downloads, unseen, library, library_at, transmission, not } = data.looked, blind = !torrents.looked && downloads <= unseen && !(library !== null && library_at), settled = Object.values(data.counts.trusted).some(Boolean);
    const some = torrents.waiting > 0 || not.includes('silent') || transmission && !torrents.looked;   // only a part of it was looked at
    drawnAnew(top, [danger, suspect, blind, some, transmission, settled], () => h('section', { class: 'th-say' + (danger ? ' th-danger' : suspect ? ' th-suspect' : '') }, danger || suspect ? sign(danger ? 'no' : 'ask', 'large') : icon('watch'), h('div', {},
      danger || suspect ? [h('h2', {}, danger > 0 && h('span', { class: 'bad' }, many('threat_danger', danger)), danger > 0 && suspect > 0 && t('comma'), suspect > 0 && h('span', { class: danger ? 'dim' : 'warn' }, many('threat_suspect', suspect))), h('p', {}, danger ? many('threat_do', danger) : many('threat_look', suspect), state !== 'open' && [gap(), h('a', { class: 'link', href: '#/security' }, t('threat_see'))])]
        : [h('h2', {}, t(blind ? 'threat_head_unread' : some ? 'threat_head_so_far' : settled ? 'threat_head_settled' : 'threat_head_none')), h('p', {}, t(!blind ? 'threat_none_text' : transmission ? 'threat_unread_text' : 'threat_connect_text')), blind && !transmission && h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/app/transmission' }, t('connect_it')))])));
  };
  /** What was looked at, in one line, and the rest of it behind: that nothing was found says only so much. */
  const drawScope = () => {
    const { torrents, at, downloads, unseen, library, library_at, transmission, not } = data.looked, looks = [torrents.looked > 0 && many('threat_scope_torrents', torrents.looked, { when: moment(at) }), downloads > unseen && many('threat_scope_downloads', downloads - unseen), library !== null && library_at && many('threat_scope_library', library, { when: moment(library_at) })].filter(Boolean), lacks = library !== null && !library_at ? ['library', ...not] : not;
    drawnAnew(scope, [data.looked, new Date().toDateString()], () => h('details', { class: 'th-scope', open: unfolded, ontoggle: e => { unfolded = e.target.open; } }, h('summary', {}, h('span', {}, [torrents.looked > 0 ? many('threat_looked', torrents.looked) : t(transmission ? 'threat_torrents_yet' : 'threat_no_torrents'), torrents.waiting > 0 && many('threat_waiting', torrents.waiting), t('threat_contents')].filter(Boolean).flatMap((x, i) => i ? [gap(), x] : [x])), h('span', { class: 'link' }, t('details'))),
      h('div', { class: 'two' }, looks.length > 0 && h('div', {}, h('h3', {}, t('threat_scope_done')), h('ul', {}, looks.map(x => h('li', {}, x)))), h('div', {}, h('h3', {}, t('threat_scope_not')), h('ul', {}, lacks.map(code => h('li', {}, of('threat_lacks', code))), torrents.waiting > 0 && h('li', {}, many('threat_waiting', torrents.waiting)), unseen > 0 && h('li', {}, many('threat_unseen', unseen))))),
      torrents.looked > 0 && h('div', { class: 'row' }, button([icon('again'), t('threat_all_again')], async () => { await post('threats/again', { all: true }); tell(t('threat_again_begun')); await read(); }, { class: 'btn small' }), h('span', { class: 'sm dim' }, t('threat_all_again_text')))));
  };
  const drawSieve = () => {
    const { open: o, trusted, gone } = data.counts, sum = c => c.danger + c.suspect + c.odd, n = { open: o.danger + o.suspect, odd: o.odd, trusted: sum(trusted), gone: sum(gone) };
    drawnAnew(tabs, n, () => THREAT_TABS.map(s => h('a', { href: tabPlace(s), 'aria-current': s === state && 'page' }, of('threat_states', s), h('span', { class: s === 'open' && o.danger ? 'n bad' : 'n' }, number(n[s])))));
    const kinds = [...Object.keys(SECTIONS), ''].filter(s => !data.hidden.includes(s) && (data.sections[s] > 0 || (s || '-') === threatView.section)).map(s => [s || '-', data.sections[s] || 0]);
    which.hidden = kinds.length < 2 && !threatView.section;
    drawnAnew(which, [kinds, data.sections, threatView.section], () => [['', Object.values(data.sections).reduce((all, n) => all + n, 0)], ...kinds].map(([s, count]) => h('button', { type: 'button', 'aria-pressed': String(threatView.section === s), title: s === '-' && t('unsorted_help'), onclick: doing(change({ section: s })) }, !s ? t('tab_all') : s === '-' ? t('unsorted') : of('sections', s), h('span', { class: 'n' }, number(count)))));
    const sites = [...new Set([...data.sites.map(s => s.site), ...(threatView.site ? [threatView.site] : [])])];
    from.hidden = sites.length < 2 && !threatView.site;
    drawnAnew(from, [sites, threatView.site], () => opens(h('select', { class: 'inp small', name: 'site', 'aria-label': t('fact_source'), onchange: e => change({ site: e.target.value })().catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }) }, ['', ...sites].map(s => h('option', { value: s, selected: s === threatView.site }, s === '-' ? t('source_unknown') : s || t('all_sources'))))));
  };
  const drawList = () => {
    const rows = [...(led ? [led] : []), ...data.rows], named = data.rows.filter(r => r.named), all = named.length > 0 && named.every(r => chosen.has(r.key));
    list.hidden = !rows.length;
    about_.textContent = state === 'open' ? '' : of('threat_tab_text', state);
    drawnAnew(whole, [picks() && named.length > 1, all, chosen.size], () => {
      if (!picks() || named.length < 2) return '';
      const box = h('input', { type: 'checkbox', class: 'box', checked: all, onchange: () => { for (const r of named) if (all) chosen.delete(r.key); else chosen.set(r.key, r); drawList(); drawBar(); } });
      box.indeterminate = !all && chosen.size > 0;
      return h('label', {}, box, t('choose_all'));
    });
    const still = d => d && { ...d, at: 0 };   // that it was asked for again is no change
    drawnAnew(list, [rows.map(still), [...open].map(([key, d]) => [key, still(d)]), [...chosen.keys()], new Date().toDateString()], () => rows.map(row));
  };
  const drawRest = () => {
    const sifted = threatView.section || threatView.site, first = data.page * THREAT_PAGE + 1, turn_ = by => async () => { await change({ page: data.page + by })(); window.scrollTo(0, 0); };
    drawnAnew(none, [data.count, led?.key, sifted], () => !data.count && !led && h('p', { class: 'th-none' }, sifted ? t('clean') : of('threat_empty', state), sifted && button(t('torrents_all'), change({ section: '', site: '' }), { class: 'btn small' })));
    drawnAnew(foot, [data.count, data.page, data.rows.length], () => data.pages > 1 && [h('span', { class: 'n' }, t('from_to', { from: number(first), to: number(first + data.rows.length - 1), all: number(data.count) })), h('span', { class: 'row' }, data.page > 0 && button(t('before_these'), turn_(-1), { class: 'btn small' }), data.page + 1 < data.pages && button(t('after_these'), turn_(1), { class: 'btn small' }))]);
    const table = (name, rows, called) => rows.length > 0 && h('table', { class: 'th-table' }, h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, name), h('th', { scope: 'col' }, t('threat_grave')), h('th', { scope: 'col' }, of('threat_levels', 'odd')))), h('tbody', {}, rows.map(x => h('tr', {}, h('th', { scope: 'row' }, called(x)), h('td', { class: x.count ? '' : 'faint' }, number(x.count)), h('td', { class: 'faint' }, number(x.odd))))));
    drawnAnew(whence, [data.sites, data.groups], () => data.sites.length + data.groups.length > 0 && h('section', { class: 'sec th-whence' }, h('header', {}, h('h2', {}, t('threat_whence')), h('a', { class: 'link sm end', href: '#/sources' }, t('origins'))), h('p', { class: 'sm dim' }, t('threat_whence_text')), h('div', { class: 'two' }, table(t('threat_site'), data.sites, x => origin({ site: x.site, private: x.private })), table(t('threat_group'), data.groups, x => latin(plainly(x.group))))));
    drawnAnew(left, data.hidden, () => offLine(data.hidden));
  };
  const drawBar = () => {
    const keys = [...chosen.keys()], on = state !== 'trusted';
    drawnAnew(bar, keys, () => keys.length > 0 && h('div', { class: 'bulk', role: 'region', 'aria-label': t('chosen') }, h('b', {}, many('chosen', keys.length)), h('div', { class: 'row' }, button(t(on ? 'threat_trust_these' : 'threat_untrust_these', { count: number(keys.length) }), () => trust(keys, on), { class: 'btn small' }), button(t('choose_none'), async () => { chosen.clear(); drawList(); drawBar(); }, { class: 'btn small quiet' }))));
  };
  const draw = () => { drawTop(); drawScope(); drawSieve(); drawList(); drawRest(); drawBar(); };

  await read();
  if (mine !== turn) return;
  put(mine, h('div', { class: 'wrap th-page' }, heading(t('security'), t('security_text')), top, scope, tabs, h('div', { class: 'th-sieve' }, which, from), about_, whole, list, none, foot, whence, left), bar);
  inView(tabs);
  if (led || wanted) list.querySelector(`[data-row="${wanted}"]`)?.scrollIntoView({ block: 'nearest' });
  renewing(mine, async () => { for (const key of [...open.keys()]) await look(key).catch(error => { if (!(error instanceof Wrong)) throw error; }); await read(); });
  every(10, mine, read);
}
