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

// The downloads: what comes now, and what has come and is not in the library, with everything that can be done about it.

/** Where a download comes from. A site that keeps count of what its people share has a shield, and nothing of it goes from
 *  here; one that is only private has a lock. */
const origin = s => !s ? '' : h('span', { class: 'tag' + (s.guarded ? ' held' : ''), title: s.guarded ? t('source_guarded') : s.private ? t('source_private') : s.kind === 'usenet' ? 'Usenet' : null }, s.guarded ? icon('shield') : s.private && icon('lock'), s.site ? latin(s.site) : t(s.kind === 'usenet' ? 'source_usenet' : 'source_unknown'));
/** The same with all there is to say of it, in one line that reads alike wherever a file or a download stands: the site and
 *  whether it is a private one, who made it, since when it is here, and the way to its page. Where nobody knows the site, it says
 *  why. `server`: whose history tells it; `when` and `page`: 0 or another one where those stand elsewhere. */
function cameFrom(s, server = '', { when = s?.when, page = s?.page } = {}) {
  if (!s) return '';
  const why = !s.site && s.why && of('source_why', s.why);
  return h('span', { class: 'from' }, (!why || s.kind === 'usenet') && origin(s), why && h('span', {}, woven(why, { name: server && (() => bdi(titled(server))) })), s.private && h('span', {}, t(s.guarded ? 'source_counts' : 'source_private')),
    s.group && h('span', {}, sentence('source_group', { group: plainly(s.group) })), when > 0 && h('time', { title: moment(when) }, sentence('source_since', { when: daySaid(when) })), page && h('a', { class: 'link', href: page, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, t('down_its_page')));
}
/** A choice at the start of a row, for what is done with several at once. */
const choose = (chosen, key, value, draw, name) => h('label', { class: 'pickbox' }, h('input', { type: 'checkbox', class: 'box', 'aria-label': name, checked: chosen.has(key), onchange: e => { if (e.target.checked) chosen.set(key, value); else chosen.delete(key); draw(); } }));
/** The series somebody named for a download that nobody recognised stays named when it is looked into again. */
const named = d => d?.series ? { series: d.series } : {};
const why = (code, detail) => because(code, detail, 'cannot', 'errors');
/** A length of time that is long: how long something has been shared, or has stood still. */
const long = seconds => seconds < 5400 ? many('minutes_ahead', Math.max(1, Math.round(seconds / 60))) : seconds < 172800 ? many('hours', Math.round(seconds / 3600)) : many('days', Math.round(seconds / 86400));

/** The second question, for what may be all there is of a title. It is only asked about one alone, and the tick makes sure that nobody says yes in passing. */
const askOnly = detail => ask([t('only_ask'), detail && [gap(), t('only_lacks', { detail: `\u2068${detail}\u2069` })], h('label', { class: 'check' }, h('input', { type: 'checkbox', class: 'box', required: true }), h('span', {}, t('only_yes')))], t('drop_yes'), '', true);
const onlyCopy = (done, kept) => !done && kept.length === 1 && kept[0].why === 'only_copy';
/** Deleting is said in full before it is done: how many, how large, and that the library keeps what it has. Of one that nobody recognised the library can say nothing. */
async function drop(rows, then) {
  const size_ = rows.reduce((n, r) => n + r.size, 0), unknown = rows.some(r => r.copy ? r.copy === 'unknown' : !r.of && !r.title), block = h('input', { type: 'checkbox', class: 'box' }), again = h('input', { type: 'checkbox', class: 'box', onchange: () => { if (again.checked) block.checked = true; } });
  block.addEventListener('change', () => { if (!block.checked) again.checked = false; });
  if (!await ask([t('drop_ask', { count: many('downloads', rows.length) + (size_ > 0 ? ` (\u2068${measured(size_).join(' ')}\u2069)` : '') }), gap(), t('drop_keeps'), unknown && [gap(), t(rows.length === 1 ? 'only_unknown' : 'only_unknown_some')], rows.length === 1 && h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, plainly(rows[0].release)),
    h('label', { class: 'check' }, block, h('span', {}, t('drop_block'))), h('label', { class: 'check' }, again, h('span', {}, t('drop_again')))], t('drop_yes'), '', true)) return false;
  const kept = [];
  for (const some of portions(rows, 200)) {
    const send = more => post('drop', { rows: some.map(r => ({ server: r.server, n: r.n })), block: block.checked, again: again.checked, confirm: true, ...more });
    let done = await send();
    if (rows.length === 1 && onlyCopy(done.work.length, done.kept)) {
      if (!await askOnly(done.kept[0].detail)) return false;
      done = await send({ only: true });
    }
    follow(done.work);
    kept.push(...done.kept);
  }
  tell(kept.length ? [t('drop_kept', { count: many('downloads', kept.length) }), gap(), why(kept[0].why, kept[0].detail)] : t('drop_begun'));
  await then();
  return true;
}

/** The title and the year in the name of a release, for one that nobody has recognised. What cannot be split stays whole. */
function titleIn(release) {
  const found = /^(.{2,})[\s._([-]+((?:19[2-9]|20[0-4])\d)(?![\dx])/.exec(release) || /^(.{2,}?)[\s._-]+(?=S\d\d)/i.exec(release);
  return found ? [found[1].replace(/[._]+/g, ' ').trim(), found[2] || ''] : [release, ''];
}
/** How good the source of a picture is, by the names the servers have for it, and how it is written here. */
const SOURCES = [[/br-?disk/i, 0, 'Blu-ray Disc'], [/remux/i, 5, 'Remux'], [/bluray/i, 4, 'Blu-ray'], [/web-?dl/i, 3, 'WEB-DL'], [/webrip/i, 2, 'WEBRip'], [/hdtv/i, 1, 'HDTV'], [/dvd/i, 1, 'DVD']];
const sourceOf = quality => { const found = SOURCES.find(([like]) => like.test(quality)); return found ? { rank: found[1], name: found[2] } : { rank: 0, name: String(quality || '').replace(/-\d+p$/, '') }; };

const DEEDS_HERE = ['bring', 'take', 'unpack', 'drop', 'grab'], NOT_DONE = ['part', 'refused', 'failed', 'broken'];
/** How far somebody has read of what was not done, in each section: {section: the number of a deed}, with "" for what belongs
 *  to none. In versions before it was one number for all of them. */
function readSoFar() {
  const kept = JSON.parse(localStorage.getItem('desk-down-read')) || {};
  return typeof kept === 'number' ? Object.fromEntries(['', ...Object.keys(SECTIONS)].map(s => [s, kept])) : kept;
}
/** What was asked for within the last day and did not come about, or is worth a look, the last one first. The works tell it
 *  until the desk is started again, and the book of the desk after that. What was done later all the same is settled. */
function undone(works, book, read) {
  const part = (e, x) => x.section || e.section || Object.keys(SECTIONS).find(s => SECTIONS[s][2] === e.server) || '';
  const here = book.filter(e => DEEDS_HERE.includes(e.what)), done = new Set(), out = [], is = (what, title) => what + ' ' + title;
  for (const e of here) {   // the newest comes first
    for (const x of e.rows.length > 1 || e.rows.length && !e.title ? e.rows : [e]) {
      if (x.state === 'done') done.add(is(e.what, x.title));
      else if ([...NOT_DONE, 'odd'].includes(x.state) && e.n > (read[part(e, x)] || 0) && !done.has(is(e.what, x.title))) out.push({ what: e.what, title: x.title, state: x.state, code: x.code, detail: x.detail, at: e.end || e.at, server: e.server || SECTIONS[part(e, x)]?.[2] || '', deed: e.n });
    }
  }
  for (const w of works) {
    const at = out.findIndex(x => x.what === w.what && (x.title === w.title || !x.title && Math.abs(x.at - w.at) < 5));
    out.push({ ...w, state: at < 0 ? w.state : out[at].state, deed: at < 0 ? 0 : out.splice(at, 1)[0].deed });
  }
  const seen = new Set();
  return out.sort((a, b) => b.at - a.at).filter(x => { const one = is(x.what, x.title); return !seen.has(one) && seen.add(one); });
}

/** `section`: only its downloads. `common`: on the page for all of them, where one section after the other can be chosen; otherwise it is a part of that section. */
async function downPage(mine, section = '', common = false) {
  if (section && !shownSections().includes(section)) { put(mine, sectionOff(section)); return; }
  const own = section && SECTIONS[section][2], parted = shownSections().filter(s => PARTS[s].includes('down'));
  let before = '', data, { site } = ledWith(), allSites = false, undoneAll = false, moreNow = 0, last = null, book = [], asked = 0, ticks = 0;
  const open = new Set(['better']), taught = {}, chosen = new Map(), looked = new Map(), unfolded = new Set(), shown = {}, painted = {}, read = readSoFar();
  const top = h('div'), faults = h('div'), stuck = h('div'), active = h('div'), bar = h('div');
  const keyOf = r => r.server + r.n, films = r => r.server === 'radarr', FEW = 8, STEP = 40;
  const taking = r => films(r) && r.of && (r.unpacked || !['packed', 'disc', 'sample', 'done'].includes(r.cause));
  const show = async r => {
    const key = keyOf(r);
    if (looked.has(key)) { looked.delete(key); drawStuck(); return; }
    looked.set(key, null);
    if (['other', 'unread'].includes(r.cause)) unfolded.add(key + ' said');   // there the words of the server are all that is known
    drawStuck();
    try { looked.set(key, await get('examine', { server: r.server, n: r.n })); } catch (error) { looked.delete(key); drawStuck(); throw error; }
    if (mine === turn) drawStuck();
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
  const who = r => async () => { taught[keyOf(r)] = (await post('who', { server: r.server, n: r.n })).rows; drawStuck(); };
  const hide = r => decide('hidden', r.key, r.title || r.release, () => look(true));
  const bringOne = async r => {
    if (!r.file && r.doubt && !await ask([...beware(r, r.language), t('bring_all_the_same', { title: `\u2068${r.title}\u2069` })], t('bring_short'))) return false;
    return bring([{ n: r.n, of: r.of, file: r.file }], r.title, !!r.file, beware(r, r.language));
  };

  /** The answers to "which one is it?", each with what taking it in would mean. */
  const answers = r => {
    const known = taught[keyOf(r)];
    if (!known) return '';
    return h('div', { class: 'choices' }, known.length ? h('ul', {}, known.map(m => h('li', {}, h('span', {}, latin(m.title), ' ', h('span', { class: 'dim' }, m.year || '')), m.file ? h('span', { class: 'sm warn' }, sign('ask', 'small'), t('is_there_already')) : '',
      films(r) ? button(t('bring_as'), async () => { if (await bring([{ n: r.n, tmdb: m.tmdb, file: m.file }], m.title, !!m.file, beware({ ...m, release: r.release, sharp: r.sharp }, m.language))) delete taught[keyOf(r)]; }, { class: 'btn small' })
        : button(t('this_series'), async () => { looked.set(keyOf(r), await get('examine', { server: r.server, n: r.n, series: m.series })); delete taught[keyOf(r)]; drawStuck(); }, { class: 'btn small' })))) : h('p', { class: 'sm dim' }, t(films(r) ? 'taught_none' : 'taught_none_series')));
  };

  // ---- one download in its row

  const quietly = (name, more = '') => h('span', { class: `mk off ${more}`.trim(), 'aria-hidden': 'true' }, icon(name));
  /** The picture of the copy that is there, and that of the one that came. */
  const beside = r => !films(r) ? t('down_have_it') : !r.of ? t('down_fits_none') : !r.has ? t('down_no_copy') : r.has === r.sharp ? sentence('down_same_picture', { sharp: r.sharp }) : sentence('down_other_picture', { has: r.has, sharp: r.sharp });
  /** What is to be said of a download in few words: its sign, the words, and a line below them. */
  const verdict = r => {
    const name = titled(r.server), says = (mark, key, below, more = '') => [h('b', { class: more }, mark, h('span', {}, sentence('down_says_' + key, { server: name }))), h('span', {}, below)];
    if (r.busy) return [h('b', {}, sign('runs'), h('span', {}, t({ unpack: 'unpack_busy', drop: 'drop_busy' }[r.busy] || 'bring_busy'), r.part !== null && r.part !== undefined && [' ', bdi(percent(r.part))])), r.part !== null && r.part !== undefined && filled(r.part)];
    if (!r.right) return says(sign('ask'), 'other_tongue', r.languages.length ? foreign(r, r.language) : t('bring_unsaid'), 'warn');
    if (r.doubt) return says(sign('ask'), films(r) ? 'doubt' : 'doubt_other', t('down_doubtful'), 'warn');
    if (r.helps === 'sharper') return [h('b', {}, latin(r.has), icon('arrow'), h('span', { class: 'good' }, latin(r.sharp))), h('span', {}, t('down_sharper'))];
    if (r.helps === 'language') return says(sign('ok'), 'language', sentence('down_dub_only', { has: r.has }));
    if (r.helps === 'fault') return says(sign('ok'), 'fault', beside(r));
    if (r.cause === 'packed') return r.unpacked ? says(sign('ok'), 'unpacked', beside(r)) : says(quietly('crate'), 'packed', beside(r));
    if (r.cause === 'disc') return says(sign('odd'), 'disc', t('down_disc_below'));
    if (r.cause === 'sample') return says(sign('no'), 'sample', t('down_sample_below'));
    if (r.cause === 'done') return says(quietly('check'), 'done', t('down_done_below'));
    if (r.cause === 'worse') return says(quietly('same'), 'worse', beside(r));
    if (r.cause === 'other') return says(sign('ask'), 'other', h('span', { class: 'cut', dir: 'auto', title: r.said }, r.said), 'warn');
    if (r.cause === 'unread') return says(sign('ask'), 'unread', sentence('down_unread_below', { server: name }), 'warn');
    if (!r.of) return says(sign('ask'), 'unknown', t('down_fits_none'), 'warn');
    if (!films(r)) return says(sign('ask'), 'unsure', sentence('down_unsure_below', { server: name }), 'warn');
    return r.has ? says(quietly('same'), 'worse', beside(r)) : says(sign('ok'), 'sure', t(r.ready || !r.sure ? 'down_no_copy' : 'down_better_came'));
  };
  const about = r => {
    const release = plainly(r.release), [title, year] = r.title ? [r.title, r.year] : titleIn(release), more = [r.sub && [t('comma'), latin(r.sub)], r.server === 'sonarr' && r.season !== null && [t('comma'), t('season', { number: r.season })]].filter(Boolean);
    return h('div', { class: 'of' }, h('h4', {}, h('span', { class: 'cut', dir: 'auto', title }, title), more.length ? h('span', {}, more) : year ? h('span', { class: 'year' }, year) : ''), title !== release && h('div', { class: 'rel cut', dir: 'ltr', title: release }, release), h('div', { class: 'signs' }, threatMark(r.threat), origin(r.source), program(titled(r.server)), size(r.size)));
  };
  const blank = name => h('span', { class: 'p none', 'aria-hidden': 'true' }, icon(name));
  const face = r => r.art ? h('img', { class: 'p', src: picture(r.art, 'poster'), alt: '', loading: 'lazy', onerror: e => e.target.replaceWith(blank('play')) }) : blank('ask');

  const row = (g, r) => {
    const key = keyOf(r), is = looked.has(key), name = titleOf(r), box = chosen.has(key);
    r.cause = g.cause;
    return h('li', { 'data-row': key, class: is ? 'open' : '' }, h('div', { class: 'one' + (box ? ' chosen' : '') }, choose(chosen, key, r, () => { drawStuck(); drawBar(); }, name), face(r), about(r), (!is || r.busy) && h('div', { class: 'verdict' }, verdict(r)),
      h('div', { class: 'row' }, r.busy || is ? '' : taking(r) ? button(t('bring_short'), () => bringOne(r), { class: 'btn small' }) : films(r) && !r.of && ['title', 'unread', 'other'].includes(g.cause) ? button(t('who_is_it'), who(r), { class: 'btn small' }) : g.cause === 'packed' && !r.unpacked && button(t('unpack'), unpack(r), { class: 'btn small' }),
        button([is && icon('fold'), t(is ? 'fold' : 'examine')], () => show(r), { class: 'btn small quiet', 'aria-expanded': String(is) }), !r.busy && button(t('hide'), () => hide(r), { class: 'btn small quiet' }))), !is && answers(r), is && panel(r, looked.get(key)));
  };
  const titleOf = r => r.title || titleIn(plainly(r.release))[0];

  // ---- one download that is open

  const WORTHY = ['take', 'pieces', 'short', 'sharper', 'both', 'language', 'lossless', 'fault'];
  const speaks = (list, name) => !!list?.includes(name);
  /** The word of the server for what is best done with it, and more exactly where the page knows more. A film whose name says that it is only a
   *  sample is not called better than the one that is there before somebody could read the file. */
  const advised = (r, d) => d.advice === 'take' && films(r) && d.has ? 'short' : d.advice === 'take' && d.rows.some(x => x.has) ? 'pieces' : d.advice === 'sharper' && d.has?.spoken.length && r.language && !speaks(d.has.spoken, r.language) && speaks(d.new.spoken, r.language) ? 'both' : d.advice === 'who' && r.doubt && films(r) ? 'doubt' : d.advice === 'who' && !films(r) && r.of ? 'strange' : r.cause === 'sample' && !d.new?.sure ? 'sample' : d.advice === 'worse' && r.helps === 'fault' ? 'fault' : d.advice;
  /** What to do with one that is of no use is only said as far as it can be done from here. */
  const advice = (word, can) => of('advice_text', can.drop && ['broken', 'fake'].includes(word) ? word + '_held' : word === 'broken' && can.verify ? 'broken_drop' : word);
  const ADVICE = { who: 'ask', strange: 'ask', doubt: 'ask', unpack: 'ask', disc: 'odd', halves: 'odd', unknown: 'ask', wait: 'wait', sample: 'no', fake: 'no', broken: 'no' };

  /** What came beside the file of the library that it would replace, and what is different about it. */
  const versus = (r, d, good) => {
    const has = d.has, now = d.new, language = r.language, words = list => capital((list || []).map(tongue).join(t('list_comma'))) || t('unknown');
    const line = (name, mine, new_, differs) => h('tr', {}, h('th', { scope: 'row' }, name), has && h('td', {}, mine || t('unknown')), h('td', {}, new_ || t('unknown')), has && h('td', {}, differs));
    const gain = key => h('span', { class: 'gain' }, icon('up'), t('down_is_' + key)), loss = key => h('span', { class: 'loss' }, icon('fall'), t('down_is_' + key)), same = () => t('down_is_same'), other = () => t('down_is_other');
    const by = (a, b, more, less) => !a || !b ? '' : a > b ? gain(more) : a < b ? loss(less) : same(), rank = s => ({ '4K': 4, '1080p': 3, '720p': 2 }[s] || 1);
    const from = has && sourceOf(has.quality), to = sourceOf(now.quality), longer = has?.minutes && now.minutes ? Math.round(now.minutes) - Math.round(has.minutes) : null, larger = has ? (now.size || r.size) - has.size : 0;
    const heard = has && speaks(now.spoken, language) - speaks(has.spoken, language), equal = has && String([...now.spoken].sort()) === String([...has.spoken].sort());
    return h('table', { class: 'versus' + (has ? '' : ' alone') + (good ? ' better' : '') }, h('thead', {}, h('tr', {}, h('td'), has && h('th', { scope: 'col' }, t('have_now')), h('th', { scope: 'col' }, t('this_download')), has && h('th', { scope: 'col' }, t('down_difference')))),
      h('tbody', {}, line(t('row_sharp'), has && latin(has.sharp), latin([now.sharp, now.hdr && of('hdr', now.hdr)].filter(Boolean).join(' ')), has?.sharp && by(rank(now.sharp), rank(has.sharp), 'sharper', 'less_sharp')),
        line(t('row_sound'), has && words(has.spoken), words(now.spoken), has && (language && heard > 0 ? gain('original') : language && heard < 0 ? loss('no_original') : equal ? same() : has.spoken.length > 0 && now.spoken.length > 0 && other())),
        line(t('row_kind'), has && latin(from.name), to.name && latin(to.name), has && (to.rank === 5 && from.rank < 5 ? gain('lossless') : now.sharp === has.sharp && to.rank && from.rank ? by(to.rank, from.rank, 'better', 'worse') : to.name && from.name && (to.name === from.name ? same() : other()))),
        line(t('row_length'), has?.minutes && many('minutes', Math.round(has.minutes)), now.minutes ? many('minutes', Math.round(now.minutes)) : t('not_read'), longer !== null && (Math.abs(longer) < 3 ? same() : longer < 0 && d.film?.min && now.minutes < d.film.min * .85 ? h('span', { class: 'loss' }, icon('fall'), many('minutes', -longer)) : [longer > 0 ? '+' : '\u2212', many('minutes', Math.abs(longer))])),
        line(t('row_size'), has && size(has.size), size(now.size || r.size), has && bdi((larger < 0 ? '\u2212' : '+') + measured(Math.abs(larger)).join(' ')))));
  };

  const known = (r, d) => {
    const facts = [], torrent = d.torrent, media = d.media, path = d.path && d.path.endsWith('/' + r.release) ? d.path.slice(0, -r.release.length - 1) || '/' : d.path;
    const fact = (name, value) => value !== '' && value !== null && value !== undefined && facts.push(h('div', {}, h('dt', {}, name), h('dd', {}, value)));
    fact(t('fact_source'), cameFrom(d.source, r.server, { when: torrent ? 0 : d.source.when }));   // when the torrent was added stands below
    if (torrent) {
      fact(t('fact_state'), [of('torrent_states', torrent.state), torrent.part < 100 ? [' ', bdi(percent(torrent.part))] : torrent.secs > 3600 ? [t('comma'), t('for_time', { time: long(torrent.secs) })] : '']);
      fact(t('fact_ratio'), bdi(digits(Number(torrent.ratio || 0), 2)));
      fact(t('fact_seeds'), torrent.seeds === null ? '' : number(torrent.seeds));
      fact(t('fact_added'), torrent.added ? moment(torrent.added) : '');
      fact(t('fact_error'), torrent.error && h('span', { class: 'bad', dir: 'auto' }, torrent.error));
    }
    const tracks = media && (media.sound || []).map(s => h('span', {}, s.language ? capital(tongue(s.language)) : t('unknown'), ' ', latin([s.codec, s.channels > 2 ? `${s.channels - 1}.1` : s.channels ? `${s.channels}.0` : ''].filter(Boolean).join(' '))));
    if (tracks?.length) fact(t('fact_sound'), h('span', {}, tracks.slice(0, 8).flatMap((x, i) => i ? [t('comma'), x] : [x])));
    if (media?.texts?.length) fact(t('fact_texts'), [...new Set(media.texts.map(x => x.language ? tongue(x.language) : t('unknown')))].slice(0, 12).join(t('comma')));
    fact(t('fact_folder'), path && h('span', { class: 'wraps', dir: 'ltr', title: d.path }, path));
    return h('dl', { class: 'facts known' }, facts);
  };

  /** Episodes and songs: which file is which, and which of them go in. */
  const picks = d => { const picked = d.picked ||= new Set(d.rows.filter(x => x.fits).map(x => x.path)); return { picked, sum: d.rows.filter(x => picked.has(x.path)) }; };
  const heldBy = x => x.has ? x.has.files || [x.has.file] : [];
  const pieces = d => {
    if (!d.rows.length) return '';
    const { picked } = picks(d);
    return h('ul', { class: 'pieces' }, d.rows.map(x => h('li', {}, h('label', { class: 'pickbox' }, h('input', { type: 'checkbox', class: 'box', 'aria-label': plainly(x.name), checked: picked.has(x.path), disabled: !x.ids.length || !!d.can.take, onchange: e => { if (e.target.checked) picked.add(x.path); else picked.delete(x.path); drawStuck(); } })), h('b', { class: 'ltr' }, x.number || '\u2013'),
      h('div', {}, h('span', {}, x.what ? latin(x.what) : h('span', { class: 'dim' }, t('piece_unknown'))), h('div', { class: 'rel cut', dir: 'ltr', title: plainly(x.name) }, threatFile(d.threats, x.name)), x.why.map(w => h('div', { class: 'xs warn', dir: 'auto' }, w))), h('span', { class: 'sm' }, x.quality ? [latin([x.sharp !== x.quality && x.sharp, sourceOf(x.quality).name].filter(Boolean).join(' ')), t('comma')] : '', size(x.size)), h('span', { class: 'sm dim' }, x.has ? phrase('have_this', { what: [x.has.sharp ? [latin(x.has.sharp), t('comma')] : '', size(x.has.size)] }) : t('piece_new')))));
  };
  const takePieces = (r, d) => async () => {
    const { sum } = picks(d), old = [...new Set(sum.flatMap(heldBy))];
    if (!sum.length) return;
    if (old.length && !await ask([t('take_ask', { count: many(r.server === 'lidarr' ? 'songs' : 'episodes', old.length) }), gap(), t(d.bin ? 'bring_bin' : 'bring_no_bin', { server: titled(r.server) })], t('bring_yes'), '', !d.bin)) return;
    const { work } = await post('take', { server: r.server, n: r.n, series: d.series || undefined, files: sum.map(x => ({ path: x.path, ids: x.ids, has: heldBy(x) })), confirm: true });
    tell(t('bring_begun')); follow([work]); await look(true);
  };

  /** The way of a download into the library: looked into, unpacked, taken in. Each step has what came of it, when that was, and
   *  its button. Deleting stands apart at the end, or the reason why it is not done from here. */
  const way = (r, d) => {
    const can = d.can, busy = r.busy, word = advised(r, d), leads = WORTHY.includes(word), out = [], alone = !can.take && d.threats?.some(x => x.state === 'open' && x.level !== 'odd') && [gap(), sentence('threat_beside', { server: titled(r.server) })], when = at => at && (new Date(at * 1000).toDateString() === new Date().toDateString() ? bdi(clock(at)) : moment(at)), parts = d.crates.reduce((n, c) => n + c.parts, 0);
    let place = 0, next = 0;   // which step it is, and the one that is to be done now
    const step = (mark, name, at, text, acts, more = '') => { place++; out.push(h('li', { class: more }, h('h6', {}, !mark ? '' : mark === 'now' ? h('span', { class: 'at', 'aria-hidden': 'true' }, next = place) : typeof mark === 'string' ? sign(mark) : mark, h('span', {}, name), at && h('time', {}, at)), h('p', {}, text), acts && h('div', { class: 'row' }, acts))); };
    const quiet = { class: 'btn small quiet' }, plain = { class: 'btn small' }, lead = { class: 'btn go' }, count = many('down_files', d.files.count), cut = d.advice === 'broken' && d.new?.minutes && d.film?.min;

    step(['fake', 'broken', 'sample'].includes(word) ? 'no' : d.files.count || d.new?.sure ? 'ok' : 'ask', t('down_step_looked'), when(d.at),
      cut ? t('down_cut_short', { minutes: many('minutes', Math.round(d.new.minutes)), of: many('minutes', d.film.min) }) : d.new?.sure && d.new.minutes ? t('down_read_whole', { minutes: many('minutes', Math.round(d.new.minutes)) }) : d.files.from === 'disk' ? t('down_seen', { files: count }) : d.files.from ? t('down_told', { files: count, name: d.files.from === 'torrent' ? 'Transmission' : titled(r.server) }) : t('down_unseen'),
      [button(t('look_again'), () => again(r), quiet), d.torrent && !can.verify && button(t('verify'), async () => { await post('torrents', { what: 'verify', ids: [d.torrent.hash] }); tell(t('verify_begun')); await again(r); }, d.advice === 'broken' ? plain : quiet)]);

    const packed = busy === 'unpack' || d.unpacked || d.advice === 'unpack' || d.crates.length > 0 && can.unpack !== 'not_packed';
    if (packed) {
      const kind = d.crates.length && (size => d.crates[0].kind === 'zip' ? t('down_crate_zip', { size }) : many('down_crate_rar', parts, { size }))(`\u2068${measured(d.crates.reduce((n, c) => n + c.size, 0)).join(' ')}\u2069`), inner = d.crates.slice(0, 3).map(c => c.files[0] && h('span', { class: 'rel cut', dir: 'ltr', title: plainly(c.files[0].name) }, threatFile(null, c.files[0].name)));
      if (busy === 'unpack') step('runs', t('unpack_busy'), r.part !== null && r.part !== undefined && bdi(percent(r.part)), [kind, inner, filled(r.part || 0)]);
      else if (d.unpacked) step('ok', t('down_step_unpacked'), when(d.unpacked_at), sentence('down_unpacked', { size: measured(d.unpacked_size).join(' ') }), !can.unpack && button(t('unpack_again'), unpack(r), quiet));
      else if (!can.unpack) step('now', t('down_step_unpack'), '', [kind, inner], button(t('unpack'), unpack(r), lead), 'now');
      else step('ask', t('down_step_unpack'), '', [kind, gap(), why(can.unpack), inner]);
    }

    const waits = busy === 'unpack' || packed && !d.unpacked && !can.unpack && can.take === 'no_file', other = !can.who && button(t(films(r) ? (r.of ? 'other_film' : 'who_is_it') : 'which_series'), who(r), films(r) && r.of && word !== 'doubt' || d.rows.some(x => x.ids.length) ? quiet : plain);
    const replaced = data.bin === false ? 'down_replaces_gone' : 'down_replaces';
    if (['bring', 'take'].includes(busy)) step('runs', t('bring_busy'), '', t('down_goes_in'));
    else if (waits) step('wait', t('down_step_take'), '', t('down_after_unpack'), button(t(d.has ? 'down_in_place' : 'bring_it'), async () => {}, { 'aria-disabled': 'true' }));
    else if (can.take) step(['disc', 'halves', 'who'].includes(can.take) ? 'odd' : 'off', t('down_step_take'), '', !films(r) && can.take === 'no_file' && d.files.count ? t('down_pieces_none') : why(can.take), other);
    else if (!films(r)) {
      const { sum } = picks(d), some = d.rows.some(x => x.ids.length);
      step(some ? 'now' : 'ask', t('down_step_take'), '', [d.rows.length ? t(some && !sum.length ? 'down_pieces_choose' : some ? sum.some(x => x.has) ? 'down_pieces_replace' : 'down_pieces' : 'down_pieces_none') : of('advice_text', 'unknown'), some && alone],
        [some && button(t('take_pieces', { count: number(sum.length) }), takePieces(r, d), { class: sum.length && leads ? 'btn go' : 'btn', 'aria-disabled': sum.length ? undefined : 'true' }), other], 'now');
    } else if (!r.of) step('now', t('down_step_take'), '', t('down_say_which'), button(t('who_is_it'), who(r), lead), 'now');
    else step('now', t('down_step_take'), '', [d.has || r.file ? t(replaced) : t('down_adds'), alone], [button(t(d.has || r.file ? 'down_in_place' : 'bring_it'), () => bringOne(r), { class: leads ? 'btn go' : 'btn' }), other], 'now');

    if (busy === 'drop') step('runs', t('drop_busy'), '', t('drop_keeps'), '', 'off');
    else if (can.drop) step(['guarded', 'shared_guarded'].includes(can.drop) ? icon('shield') : busy ? '' : 'off', t(busy ? 'down_step_drop' : 'down_no_drop'), '', why(can.drop), '', 'off');
    else step('', t('down_step_drop'), '', d.frees ? sentence('down_frees', { size: measured(d.frees).join(' ') }) : t(d.frees === 0 ? 'down_frees_none' : 'down_drop_text'), button(t('down_drop'), () => drop([{ ...r, copy: d.copy }], () => look(true)), { class: 'btn small away' }), 'off');
    return h('ol', { class: 'way' }, out);
  };

  const panel = (r, d) => {
    const key = keyOf(r);
    if (!d) return h('p', { class: 'looks' }, sign('runs'), t('peek_wait'));
    const word = advised(r, d), said = key + ' said', inside = key + ' files';
    const fold = (name, text) => button([icon(unfolded.has(name) ? 'fold' : 'unfold'), h('span', {}, text)], async () => { if (!unfolded.delete(name)) unfolded.add(name); drawStuck(); }, { class: 'btn small quiet', 'aria-expanded': String(unfolded.has(name)) });
    return [threatsHere(d.threats), h('div', { class: 'case' }, h('div', { class: 'judged' }, ['worse', 'done'].includes(word) ? quietly(word === 'done' ? 'check' : 'same', 'large') : sign(ADVICE[word] || 'ok', 'large'), h('h5', {}, of('advice', word)), h('p', {}, word === 'doubt' ? sentence('down_took_it_for', { server: titled(r.server), title: r.title }) : ['who', 'strange'].includes(word) && d.can.who && !r.busy ? why(d.can.who) : word === 'strange' ? sentence('down_say_series', { server: titled(r.server) }) : advice(word, d.can))),
      d.silent.length > 0 && h('div', { class: 'quiet' }, d.silent.map(x => h('p', { class: 'sm warn' }, because(x.code, x.detail)))), d.new && versus(r, d, WORTHY.includes(word)), !films(r) && pieces(d), way(r, d), answers(r), known(r, d),
      h('div', { class: 'folds' }, d.said.length > 0 && fold(said, sentence('down_server_words', { server: titled(r.server), count: number(d.said.length) })), d.files.rows.length > 0 && fold(inside, t('files_in', { count: number(d.files.count) })), d.torrent && h('a', { class: 'link', href: '#/torrents/' + d.torrent.id }, t('in_transmission')),
        d.said.length > 0 && unfolded.has(said) && h('ul', { class: 'said' }, d.said.map(x => h('li', {}, bdi(x)))),
        d.files.rows.length > 0 && unfolded.has(inside) && h('ul', { class: 'inside' }, d.files.rows.map(f => h('li', {}, h('span', { class: 'cut', dir: 'ltr', title: plainly(f.name) }, threatFile(d.threats, f.name)), h('span', { class: 'faint' }, of('file_kinds', f.kind)), sized(f.size))), d.files.count > d.files.rows.length && h('li', { class: 'faint' }, t('first_only', { count: number(d.files.rows.length) })))))];
  };

  // ---- the parts of the page

  const group = g => {
    const faces = g.rows.filter(r => r.art).slice(0, 5), is = open.has(g.cause), sure = g.rows.filter(r => r.ready), rows = g.rows.slice(0, shown[g.cause] || FEW), rest = g.rows.length - rows.length, all = rows.every(r => chosen.has(keyOf(r))), some = !all && rows.some(r => chosen.has(keyOf(r)));
    const every_ = h('input', { type: 'checkbox', class: 'box', checked: all, onchange: () => { for (const r of rows) { r.cause = g.cause; if (all) chosen.delete(keyOf(r)); else chosen.set(keyOf(r), r); } drawStuck(); drawBar(); } });
    every_.indeterminate = some;
    return h('article', { class: 'grp' + (is ? ' open' : ''), 'data-row': g.cause }, h('header', {}, h('span', { class: 'fig' }, number(g.count)), h('div', {}, h('h3', {}, h('button', { type: 'button', 'aria-expanded': String(is), onclick: () => { if (!open.delete(g.cause)) open.add(g.cause); drawStuck(); } }, of('stuck', g.cause))), h('p', {}, of('stuck_text', g.cause))), h('span', { class: 'stack', 'aria-hidden': 'true' }, faces.map(r => poster(r.art))),
      sure.length > 0 && button(t('bring_sure', { count: number(sure.length) }), () => bring(sure.map(r => ({ n: r.n, of: r.of, file: 0 })), '', false), { class: 'btn small' }), sized(g.size), icon(is ? 'fold' : 'unfold')),
      is && h('div', { class: 'whole' }, h('label', {}, every_, t('choose_all')), g.cause === 'worse' && !site && button(t('hide_all'), async () => { if (!await ask(t('hide_all_ask', { count: many('downloads', g.count) }), t('hide'))) return; await post('hide', { cause: g.cause, section }); await look(true); }, { class: 'btn small quiet' })),
      is && h('ul', { class: 'dlist' }, rows.map(r => row(g, r))),
      is && (rest > 0 || g.count > g.rows.length) && h('div', { class: 'further' }, rest > 0 ? button(many('down_more', Math.min(rest, STEP)), async () => { shown[g.cause] = rows.length + STEP; drawStuck(); stuck.querySelector(`[data-row="${keyOf(g.rows[rows.length])}"] [aria-expanded]`)?.focus({ preventScroll: true }); }, { class: 'btn small quiet' }) : h('span', { class: 'sm dim' }, t('first_only', { count: number(g.rows.length) }))));
  };

  const drawTop = () => {
    const flow = data.speeds && h('div', { class: 'flow' }, [['fall', 'down_speed_down', data.speeds.down], ['up', 'down_speed_up', data.speeds.up]].map(([mark, says, n]) => h('span', { title: t(says) }, icon(mark), h('span', { class: 'vh' }, t(says)), speeding(n, 'free'))));
    swap(top, notice({ ...data, reading: false }), (common ? (...more) => heading(t('down'), '', more) : (...more) => sectionHead(section, more))(data.reading && data.taken && h('span', { class: 'reads', role: 'status' }, sign('runs', 'small'), t('down_reads_again')), flow, h('div', { class: 'row' }, data.transmission && h('a', { class: 'btn small', href: '#/torrents' }, icon('flow'), t('torrents')), Object.entries(data.pages).filter(([s]) => !own || s === own).map(([s, url]) => h('a', { class: 'btn small quiet', href: url, target: '_blank', rel: 'noopener noreferrer', title: t('open_in', { name: titled(s) }) }, latin(titled(s)), icon('open'))))));
  };

  /** One thing that was not done, or is worth a look: what, why, when, and the way to it. */
  const undoneLine = (u, more) => {
    const why_ = u.code && [['log_reasons', 'errors', 'cannot'].find(g => of(g, u.code) !== u.code)].filter(Boolean).map(g => of(g, u.code).replace('{detail}', u.detail ? `\u2068${detailed(u.code, u.detail)}\u2069` : ''))[0], title = `\u2068${u.title ? plainly(u.title) : many('downloads', 1)}\u2069`;
    const says = u.state === 'broken' ? t('down_unheard', { title }) : t(`${u.what}_${u.state === 'odd' ? 'odd' : 'failed'}`, { title, why: '' }).trim().replace(/\s*[:\uff1a]$/, why_ ? colon().trimEnd() : t('full_stop')), here = data.stuck.flatMap(g => g.rows.map(r => [g, r])).find(([, r]) => u.n ? r.server === u.server && r.n === u.n : r.server === u.server && [r.title, r.release].includes(u.title));
    const go_ = async () => {
      const [g, r] = here;
      open.add(g.cause);
      shown[g.cause] = Math.max(shown[g.cause] || FEW, g.rows.indexOf(r) + 1);
      const looks = looked.has(keyOf(r)) ? drawStuck() : show(r), there = stuck.querySelector(`[data-row="${keyOf(r)}"]`);
      there?.scrollIntoView({ block: 'start' });
      there?.querySelector('[aria-expanded]')?.focus({ preventScroll: true });
      await looks;
    };
    return [sign(u.state === 'odd' ? 'odd' : 'no'), h('p', {}, h('b', {}, says), why_ && [gap(), why_]), h('span', { class: 'end' }, h('time', {}, new Date(u.at * 1000).toDateString() === new Date().toDateString() ? bdi(clock(u.at)) : moment(u.at)), here ? button(t('down_look_at'), go_, { class: 'btn small quiet' }) : u.deed > 0 && h('a', { class: 'btn small quiet', href: '#/log/deeds/' + u.deed }, t('down_in_log')), more)];
  };
  const drawFaults = () => {
    const rows = undone(data.failed, book, read).filter(u => !own || u.server === own);
    if (rows.length < 2) undoneAll = false;
    swap(faults, rows.length > 0 && h('section', { class: 'fault', 'aria-label': t('work_left') }, h('div', {}, undoneLine(rows[0], [rows.length > 1 && button(t('down_all_undone', { count: number(rows.length) }), async () => { undoneAll = !undoneAll; drawFaults(); }, { class: 'btn small quiet', 'aria-expanded': String(undoneAll) }),
      h('button', { type: 'button', class: 'sq', title: t('clear_list'), 'aria-label': t('clear_list'), onclick: doing(async () => {
        const last = Math.max(0, ...book.map(e => e.n));   // only of what stood here: in another section it was not seen
        for (const s of section ? [section] : ['', ...parted]) read[s] = Math.max(read[s] || 0, last);
        localStorage.setItem('desk-down-read', JSON.stringify(read));
        await post('clear', { section });
        await look(true);
      }) }, icon('cross'))])),
      undoneAll && rows.slice(1, 40).map((u, i) => h('div', { 'data-row': 'u' + i }, undoneLine(u))), undoneAll && h('a', { class: 'btn small quiet', href: '#/log/deeds' }, t('down_open_log'))));
  };

  /** The groups drawn anew. When what had the focus is gone, as a button is once its work has begun, the focus goes to what folds
   *  the row, or the group when the row went too: nobody who works with the keys has to begin at the top again. */
  const drawStuck = () => {
    const had = document.activeElement, row = stuck.contains(had) && had.closest('[data-row]')?.dataset.row, cause = row && had.closest('article').dataset.row;
    drawGroups();
    if (row && document.activeElement === page) (stuck.querySelector(`[data-row="${row}"] [aria-expanded]`) || stuck.querySelector(`[data-row="${cause}"] [aria-expanded]`))?.focus({ preventScroll: true });
  };
  const drawGroups = () => {
    const all = data.stuck.reduce((n, g) => n + g.count, 0), bytes = data.stuck.reduce((n, g) => n + g.size, 0), of_all = data.sites.reduce((n, s) => n + s[1], 0), MOST = 5;
    const chip = (name, text, count, own) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(site === name), title: own ? t('source_guarded') : null, onclick: doing(async () => { site = name; await look(true); }) }, !!own && icon('shield'), text, h('span', { class: 'n' }, number(count)));
    const sites = data.sites.filter(([name], i) => allSites || i < MOST || data.sites.length === MOST + 1 || (name || '-') === site), far = data.far;
    if (own && !data.servers.includes(own)) { swap(stuck, sectionNeeds(section)); return; }
    if (!connected()) { swap(stuck, h('section', { class: 'calm' }, h('h2', {}, t('down_connect')), h('p', {}, t('down_connect_text')), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/apps' }, t('down_connect_go'))))); return; }
    if (!data.taken && data.reading) {   // nobody can say yet what a download is worth
      swap(stuck, h('section', { class: 'first' }, h('header', {}, h('h2', {}, t('lane_stuck'))), h('p', { class: 'reads', role: 'status' }, sign('runs'), h('span', {}, t('reading_first'), gap(), far?.all ? sentence('down_read_so_far', { done: number(far.done), all: number(far.all) }) : t('first_read'))), far?.all ? filled(100 * far.done / far.all) : '', bones(4)));
      return;
    }
    swap(stuck, of_all > 0 ? h('section', { class: data.stuck.some(g => g.count > 999) ? 'first wide' : 'first' }, h('header', {}, h('h2', {}, t('lane_stuck')), h('span', { class: 'sm dim' }, many('downloads', all), t('comma'), size(bytes)), data.sites.length > 1 && h('div', { class: 'chips', role: 'group', 'aria-label': t('fact_source') }, chip('', t('all_sources'), of_all), sites.map(([name, count, own]) => chip(name || '-', name ? latin(name) : t('source_unknown'), count, own)),
      data.sites.length > MOST + 1 && h('button', { type: 'button', class: 'chip', 'aria-expanded': String(allSites), onclick: () => { allSites = !allSites; drawStuck(); } }, icon(allSites ? 'fold' : 'unfold'), t(allSites ? 'down_fewer_sites' : 'down_more_sites')))),
        !data.transmission && h('p', { class: 'notice' }, h('span', {}, t('no_transmission_yet'), gap(), h('a', { class: 'link', href: '#/app/transmission' }, t('connect_it')))), data.stuck.map(group))
      : unheard().length ? h('p', { class: 'dim empty' }, t('queue_unheard', { names: listed(unheard().map(titled)) })) : calm(t('down_calm'), h('span', {}, t('down_calm_text'), last?.title && [gap(), sentence('down_last', { title: last.title, when: moment(last.at) })], last?.check && [gap(), t('down_next_check', { when: last.check })]), joined(data).includes('films') && (!own || section === 'films') && h('a', { class: 'btn', href: '#/films/tonight' }, t('down_to_tonight')), (section ? section !== 'music' : joined(data).some(s => ['films', 'series'].includes(s))) && h('a', { class: 'btn quiet', href: section ? sectionPlace(section, 'fix') : fixPlace() || sectionPlace(joined(data)[0], 'fix') }, t('down_to_fix'))));
  };
  const unheard = () => data.unheard.filter(s => !own || s === own);
  /** Whether there is a program whose downloads could stand here. Where every section is switched off, nobody is asked to connect one. */
  const connected = () => (own ? [own] : parted.length ? parted.map(s => SECTIONS[s][2]) : data.servers.filter(s => s !== 'plex')).some(s => data.servers.includes(s));

  const drawNow = () => {
    const rows = data.active.slice(0, FEW + moreNow), rest = data.active.length - rows.length, now = Date.now() / 1000;
    swap(active, connected() && (data.active.length + data.waits > 0 || data.taken && !unheard().length) && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('lane_now')), (data.active.length > 0 || data.waits > 0) && h('span', { class: 'sm dim' }, !data.waits ? many('downloads', data.active.length) : t(data.active.length ? 'down_waits' : 'down_only_waits', { downloads: many('downloads', data.active.length), count: number(data.waits) })), data.transmission && data.active.length + data.waits > 0 && h('a', { class: 'link sm end', href: '#/torrents' }, t('down_queue'))),
      rows.length ? h('ul', { class: 'going' }, rows.map(a => {
        const stands = a.still && now - a.still > 600, part = Math.floor(a.part);   // a moment without anything is none yet
        return h('li', { 'data-row': a.server + a.n }, face(a), about(a), filled(a.part, stands ? 'stuck' : ''), hundredth(part, 'free pc'), a.speed === null || a.speed === undefined ? h('span') : speeding(a.speed, 'pace'), h('span', { class: 'when' + (stands ? ' warn' : '') }, stands && sign('ask', 'small'), stands ? t('down_still', { time: long(now - a.still) }) : a.rest ? ahead(a.rest) : t('down_no_time')));
      })) : h('p', { class: 'dim' }, t('down_none')), rest > 0 && h('div', { class: 'further' }, button(many('down_more', Math.min(rest, STEP)), async () => { moreNow += STEP; drawNow(); }, { class: 'btn small quiet' }))));
  };

  const drawBar = () => {
    const rows = [...chosen.values()], own = rows.filter(r => r.source?.guarded), free = rows.filter(r => !r.source?.guarded), sure = rows.filter(r => taking(r) && !r.busy && !r.doubt && !r.file);
    swap(bar, rows.length > 0 && h('div', { class: 'bulk', role: 'region', 'aria-label': t('chosen') }, h('span', {}, h('b', {}, many('chosen', rows.length)), t('comma'), size(rows.reduce((n, r) => n + r.size, 0)), own.length > 0 && h('span', { class: 'sm dim' }, t('comma'), many('chosen_guarded', own.length))), h('div', { class: 'row' },
      sure.length > 0 && button(t('bring_these', { count: number(sure.length) }), async () => { await bring(sure.map(r => ({ n: r.n, of: r.of, file: 0 })), '', false); chosen.clear(); draw(); }, { class: 'btn small go' }), button(t('hide'), async () => { for (const r of rows) await post('decide', { what: 'hidden', key: r.key, title: r.title || r.release }); chosen.clear(); tell(t('hidden_these', { count: many('downloads', rows.length) }), t('undo'), async () => { for (const r of rows) await post('decide', { what: 'hidden', key: r.key, title: r.title || r.release, back: true }); await look(true); }); await look(true); }, { class: 'btn small' }),
      free.length > 0 && button(t('drop_these', { count: number(free.length) }), async () => { if (await drop(free, async () => { chosen.clear(); await look(true); })) draw(); }, { class: 'btn small away' }), button(t('choose_none'), async () => { chosen.clear(); draw(); }, { class: 'btn small quiet' }))));
  };

  /** What somebody has hidden here, with the way to take it back. It is asked for when it is opened, and then again whenever it is another number. */
  const drawAside = async () => {
    aside.hidden = !data.aside;
    swap(aside.firstChild, h('span', {}, t('aside'), ' ', h('span', { class: 'n faint' }, number(data.aside))));
    if (!aside.open || !data.aside) return;
    try {
      const { aside: rows } = await get('repair', { section, aside: 1 });
      if (mine === turn) swap(hiding, asideList(rows.filter(r => r.what === 'hidden'), () => look(true)));
    } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); }
  };
  /** The sections between which can be chosen: one whose program is not connected has no downloads. */
  const drawWhich = () => {
    const mixed = joined(data).filter(s => parted.includes(s));
    swap(which, mixed.length > 1 && h('nav', { class: 'which', 'aria-label': t('which_section') }, ['', ...mixed].map(s => h('a', { href: '#/down' + (s && '/' + SECTIONS[s][0]), 'data-of': s, 'aria-current': s === section && 'page' }, s ? of('sections', s) : t('tab_all'), h('span', { class: 'n', 'data-n': 'down' }, sectionTally(s, 'down'))))));
  };

  const draw = () => { drawTop(); drawFaults(); drawStuck(); drawNow(); drawBar(); };
  /** The book is only asked when something may have changed in it. */
  const leaf = async () => { asked = Date.now(); try { book = (await get('log', { book: 'deeds', all: 1, since: Math.floor(Date.now() / 1000) - 86400 })).rows; } catch (error) { if (!(error instanceof Wrong)) throw error; } };
  const look = async anew => {
    const from = site;
    const [now] = await Promise.all([get('downloads', { section, ...(site && { site }) }), anew || Date.now() - asked > 60000 ? leaf() : null]), same = JSON.stringify([now, book]);
    if (mine !== turn || from !== site) return;
    if (site && !now.sites.some(([name]) => (name || '-') === site)) { site = ''; await look(true); return; }   // the last one of that tracker is gone
    if (same === before && !anew) return;
    before = same; data = now; bring.bin = data.bin;
    if (!last && data.taken && !data.sites.length) {   // with nothing to decide the page tells what came last, and when it is looked for faults again
      const perhaps = what => what.catch(error => { if (!(error instanceof Wrong)) throw error; }), [today, check] = await Promise.all([perhaps(get('today', { section })), section === 'music' ? null : perhaps(get('tool', { id: 'library-check' }))]), one = today?.recent?.[0];
      if (mine !== turn) return;
      last = { title: one?.added ? one.title : '', at: one?.added ? Date.parse(one.added) / 1000 : 0, check: check?.on && check.next ? next(check.next) : '' };
    }
    const there = new Map(data.stuck.flatMap(g => g.rows.map(r => [keyOf(r), r])));
    for (const key of [...chosen.keys()]) if (there.has(key)) chosen.set(key, { ...there.get(key), cause: chosen.get(key).cause }); else if (!site) chosen.delete(key);
    // Only what is another one is drawn anew: the speeds change all the time, and whoever reads or marks something is not disturbed by them.
    const { active: going, speeds, waits, stuck: held, failed, aside: put_aside, ...rest } = data;
    for (const [name, what, act] of [...(common ? [['which', data.servers, drawWhich]] : []), ['aside', put_aside, drawAside], ['top', [speeds, rest], drawTop], ['faults', [failed, book, held], drawFaults], ['stuck', [held, rest, last], drawStuck], ['now', [going, waits, rest], drawNow]]) {
      const words = JSON.stringify(what);
      if (anew || painted[name] !== words) act();
      painted[name] = words;
    }
    swap(left, common && offLine(data.hidden, true));
    drawBar();
  };
  const left = h('div'), which = common && h('div'), hiding = h('div'), aside = folded('', false, hiding);
  aside.hidden = true;
  aside.addEventListener('toggle', () => { if (data) drawAside(); });
  const parts = !common && sectionTabs(section, 'down');
  put(mine, h('div', { class: 'wrap down' }, top, which), parts, h('div', { class: 'wrap down' }, faults, stuck, active, aside, left), bar);
  if (parts) inView(parts);
  const slow = setTimeout(() => { if (!data) { swap(top, common ? heading(t('down')) : sectionHead(section)); swap(stuck, bones(5)); } }, 250);
  try { await look(true); } finally { clearTimeout(slow); }
  renewing(mine, async () => { for (const key of [...looked.keys()]) await anew(key); await look(true); });
  every(5, mine, async () => { if (++ticks % 3 === 0 || data.stuck.some(g => g.rows.some(r => r.busy))) await look(); });   // what is being worked on is worth a closer look
}
