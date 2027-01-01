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

// What there is more than one copy of: the versions side by side, what each of them has that the others have not, and where each
// came from. The page shows it and remembers what somebody thinks of it. A superfluous one can be put into the bin from here.

const TWICE = ['open', 'one', 'doubt', 'both', 'same', 'decided'], TWICE_ORDER = ['best', 'stays', 'same', 'doubt', 'extra'], TWICE_SIGN = { best: 'ok', stays: 'ok', same: 'same', doubt: 'ask', extra: 'off' };
const TWICE_PLAIN = ['server_knows', 'held', 'linked', 'both_names', 'same'];
const TWICE_KEY = /^[0-9a-f]{12}$/;

/** The data of a picture. Where nobody told that, it is the data of the whole file, and it says so. */
const copyData = (n, whole) => t(whole ? 'copy_data_whole' : 'copy_data', { n: digits(n, 1) }).replace(/(\d) /, '$1\u00a0');   // the number stays with its unit
/** The words for a reason or for a doubt, with the languages, sizes and numbers in them as this page writes them. */
function copyWords(text, server, { code, good, language, languages, hdr, cuts, bytes, year, minutes, episodes, has, other, ...rest } = {}) {
  const both = has?.whole && other?.whole, made = x => x?.codec === undefined ? x : [x.codec, copyData(x.rate, x.whole && !both)].filter(Boolean).join(' ');   // where it is so of both, the line below says it
  const says = { ...rest, name: titled(server), year: year && String(year), minutes: minutes && many('minutes', minutes), episodes: episodes && listed(episodes), has: made(has), other: made(other), language: language && tongue(language), languages: languages?.length && listed(languages.map(tongue)), hdr: hdr && listed(hdr.map(x => of('hdr', x))), cuts: cuts && listed(cuts.map(x => of('copy_cut', x))), bytes: bytes && measured(bytes).join(' ') };
  return woven(text, Object.fromEntries(Object.entries(says).filter(([, v]) => v || v === 0).map(([k, v]) => [k, () => bdi(number(v))])));
}
/** Why a version has its mark. Subtitles whose language nobody wrote down have a sentence of their own. What only says how it is has no sign of a doubt. */
const copyWhy = (c, v, w) => h('li', { class: w.good === false ? 'less' : '' }, w.good ? sign('ok', 'small') : w.good === false ? icon('fall') : sign(v.mark !== 'doubt' && TWICE_PLAIN.includes(w.code) ? 'odd' : 'ask', 'small'), h('p', {}, copyWords(w.languages && !w.languages.length ? of('copy_texts', w.code) : of('copy_why', w.code), c.server, w)));

/** What is compared, line by line: [{key, its name, what each version has there, whether all have the same}]. A line in which none has anything is left out. */
function copyLines(c) {
  const sides = v => v.width && v.height ? latin(`${v.width}\u00d7${v.height}`) : '', names = list => [...new Set(list)].map(x => x ? tongue(x) : t('copy_unnamed')), most = 5;
  const list = all => all.length > 0 && [capital(all.slice(0, most).join(t('comma'))), all.length > most && [' ', t('and_more', { count: number(all.length - most) })]];
  const lines = {
    picture: v => [h('b', {}, latin(v.picture)), sides(v) && h('small', {}, sides(v))],
    hdr: v => v.hdr.length > 0 && strung(v.hdr.map(x => latin(of('hdr', x)))),
    data: v => v.data && copyData(v.data, v.whole),
    language: v => list(names(v.sound.map(s => s.language))),
    sound: v => v.heard && [latin(v.heard), v.sound.some(s => s.lossless) && h('small', {}, t('down_is_lossless'))],
    subtitles: v => list(names(v.subtitles)),
    length: v => v.minutes && many('minutes', Math.round(v.minutes)),
    from: v => cameFrom(v.source, c.server),
    known: v => t(v.known ? 'copy_known' : v.known === false ? 'copy_unknown' : 'copy_known_unsure', { name: titled(c.server) }),
    torrents: v => v.torrents.length > 0 && h('ul', {}, v.torrents.map(x => h('li', {}, h('a', { class: 'link', href: '#/torrents/' + x.id, title: plainly(x.name) }, of('torrent_states', x.state)), ' ', origin(x)))),
    file: v => h('span', { class: 'rel', dir: 'ltr', title: plainly(v.path) }, plainly(v.name)) };
  return Object.entries(lines).map(([key, tell_]) => {
    const all = c.versions.map(tell_), says = all.map(x => h('p', {}, x || '').textContent), read = ['hdr', 'language', 'sound', 'subtitles'].includes(key);   // these Plex tells only when it is asked for one title
    return { key, name: key === 'known' ? titled(c.server) : of('copy_lines', key), all: all.map((x, i) => x || h('span', { class: 'faint' }, t(read && !c.versions[i].told ? 'not_read' : ['data', 'length'].includes(key) ? 'unknown' : 'copy_none'))), same: new Set(says).size < 2, none: !all.some(Boolean) };
  }).filter(line => !line.none);
}

/** The versions side by side, the best one first, and on a narrow page one below the other. The better value of a line has a
 *  sign and a word. The lines stand level with each other, and their names beside them are only for the eye: in each version
 *  they stand once more. */
function copyBeside(c) {
  const order = c.versions.map((v, i) => [v, i]).sort(([a], [b]) => TWICE_ORDER.indexOf(a.mark) - TWICE_ORDER.indexOf(b.mark)), lines = copyLines(c);
  const gain = (key, i) => c.verdict !== 'same' && (key === 'length' ? ['full', key] : [key]).filter(k => c.better[k]?.includes(i)).map(k => h('span', { class: 'tw-gain' }, icon('up'), of('copy_gains', k)));
  const beside = ({ beside: n }) => order.length > 2 && c.versions[n] && h('p', { class: 'xs faint' }, sentence('copy_beside', { what: c.versions[n].picture + t('comma') + measured(c.versions[n].size).join(' ') }));   // of three it has to be said which one has all that this one has
  return h('div', { class: 'tw-box' }, h('div', { class: 'tw' + (order.length > 2 ? ' many' : ''), css: { '--n': order.length, '--rows': lines.length + 2 } },
    h('div', { class: 'tw-names', 'aria-hidden': 'true' }, h('span'), h('span'), lines.map(l => h('span', { class: l.same ? 'same' : '' }, l.name))),
    order.map(([v, i]) => h('article', { class: 'tw-one ' + v.mark }, h('header', {}, h('h3', {}, TWICE_SIGN[v.mark] === 'same' ? icon('same') : sign(TWICE_SIGN[v.mark]), of('copy_mark', v.mark)), h('p', {}, latin(v.picture), t('comma'), size(v.size)), beside(v)),
      h('ul', { class: 'tw-why' }, v.why.map(w => copyWhy(c, v, w))),
      h('dl', {}, lines.map(l => h('div', { class: `${l.same ? 'same' : ''} of-${l.key}`.trim() }, h('dt', {}, l.name), h('dd', {}, l.all[i], gain(l.key, i)))))))));
}

const copyPiece = c => c.section === 'series' ? `S${String(c.season ?? 0).padStart(2, '0')}E${String(c.episode ?? 0).padStart(2, '0')}` : '';
const copyPictures = c => c.versions.map(v => v.picture).join(' + ');
/** One of them: what it is, what comes of comparing it in one sentence, the versions, and what somebody thinks of it. */
function oneCopy(c, back, decide, moved) {
  const more = c.versions.length > 2, act = (what, text, given) => button(text, () => decide(c, what), given), leads = c.verdict === 'doubt' && c.advice && c.advice !== 'wait';
  const free = c.verdict === 'one' && (c.frees > 0 ? phrase('copy_frees', { size: h('b', {}, size(c.frees)) }) : c.unknown > 0 && t('copy_frees_unknown'));
  return [wide(c.art), h('div', { class: 'in tw-in' }, h('a', { class: 'btn quiet small up', href: back }, icon('back'), t('back_list')),
    h('div', { class: 'top' }, toTitle(c.art, { 'aria-hidden': 'true', tabindex: -1 }, poster(c.art, c.title)), h('div', {}, h('h2', {}, toTitle(c.art, { class: 'plain-link' }, bdi(c.title))), h('p', { class: 'dim' }, strung([copyPiece(c) && latin(copyPiece(c)), c.name && bdi(c.name), !copyPiece(c) && c.year, c.min > 0 && many('minutes', c.min)])))),
    h('div', { class: 'tw-say ' + c.verdict }, c.verdict === 'same' ? icon('same') : sign(c.verdict === 'doubt' ? 'ask' : 'ok', 'large'), h('div', {}, h('p', {}, of('copy_verdict', c.verdict)), free && h('p', { class: 'dim' }, free),
      c.why.length > 0 && h('ul', {}, c.why.map(w => h('li', {}, copyWords(of('copy_doubt', w.code), c.server, w)))), c.advice && h('p', { class: 'dim' }, of('copy_advice', c.advice)))),
    c.decided && h('div', { class: 'tw-decided' }, sign('ok', 'small'), h('span', {}, of('copy_decided', c.decided === 'both' && more ? 'all' : c.decided), c.at > 0 && h('span', { class: 'faint' }, ' ', daySaid(c.at))), act('', of('copy_decide', 'back'), { class: 'btn small' })),
    copyBeside(c), copyGoes(c, moved),
    h('div', { class: 'row' }, c.plex && h('a', { class: 'btn' + (leads ? ' go' : ''), href: c.plex, target: '_blank', rel: 'noopener noreferrer' }, icon('play'), t('play_in_plex')), !c.decided && c.verdict !== 'same' && [act('both', of('copy_decide', more ? 'all' : 'both')), act('later', of('copy_decide', 'later'), { class: 'btn quiet' })]),
    h('p', { class: 'xs faint tw-only' }, t('twice_only')),
    (c.link || titleOf(c.art)) && h('footer', { class: 'whence' }, titleOf(c.art) && h('a', { class: 'link sm', href: titleOf(c.art) }, t('title_all')), c.link && h('a', { class: 'link sm', href: c.link, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, t('open_in', { name: titled(c.server) }))))];
}

async function copiesPage(mine, section, list = 'open', key = '') {
  const place = (...rest) => sectionPlace(section, 'copies', ...rest), at = (to, one) => one ? place(to, one) : to === 'open' ? place() : place(to), broad = () => innerWidth > 820;   // on a phone the list and the versions are two pages
  const asks = page => get('copies', { section, verdict: list === 'open' ? '' : list, page });
  /** One that an address leads to and that stands on no page of the list that is here, or null when it is not there any more. */
  const alone = async () => {
    try { const { copy } = await get('copies/' + key); return copy.section === section ? copy : null; } catch (error) { if (!['gone', 'section_off'].includes(error.code)) throw error; return null; }
  };
  let data, rows = [], led = null, before = '', leaves = 1, drawn = ['', ''];
  if (TWICE_KEY.test(list)) {   // only the key: from the page of a title
    [key, list] = [list, 'open'];
    led = await alone();
    if (mine !== turn) return;
    if (led) list = led.decided ? 'decided' : led.verdict === 'same' ? 'same' : 'open'; else { key = ''; tell(t('copy_gone')); }
    history.replaceState(null, '', at(list, key));
  }
  if (!TWICE.includes(list)) list = 'open';
  const top = h('div', { class: 'wrap' }), parts = sectionTabs(section, 'copies'), kinds = h('nav', { class: 'chips kinds', 'aria-label': t('twice_tab') }), notes = h('div', { class: 'tw-notes' }), shelf = h('div'), detail = h('div', { class: 'det' }), clear = h('div', { class: 'wrap' });
  const split = h('div', { class: 'md tw-md' }, h('div', { class: 'list' }, notes, shelf), detail);
  const all = () => led && !rows.some(c => c.key === led.key) ? [led, ...rows] : rows, chosen = () => all().find(c => c.key === key);

  const drawTop = () => {
    swap(top, noted(data), sectionHead(section));
    swap(kinds, data.plex && data.compared && TWICE.filter(name => data.counts[name] > 0 || name === list || name === 'open').map(name => h('a', { class: 'chip', href: at(name), 'aria-current': name === list && 'page' }, of('twice_list', name), h('span', { class: 'n' }, number(data.counts[name])))));
  };
  /** Above the list: what there is to gain, and in small words what is not known yet. */
  const drawNotes = () => {
    const { frees, left, unread: untold, lacks, compared, transmission } = data, here = ['open', 'one'].includes(list);
    drawnAnew(notes, [here && frees, left, untold, lacks, compared, transmission, new Date().toDateString()], () => [here && frees.size > 0 ? h('p', { class: 'tw-free' }, phrase('twice_frees', { size: h('b', {}, size(frees.size)) })) : h('p', {}, t('twice_intro')),
      here && frees.unknown > 0 && h('p', {}, sentence('twice_frees_unknown', { count: number(frees.unknown) })), !transmission && h('p', {}, t('twice_no_transmission'), gap(), h('a', { class: 'link', href: '#/app/transmission' }, t('connect_it'))),
      transmission && untold > 0 && h('p', {}, sentence('twice_torrents_unread', { count: number(untold) })), left > 0 && h('p', {}, sentence('twice_left', { count: number(left) })), lacks.includes('series') && h('p', {}, t('twice_lacks_series')), compared && h('p', { class: 'faint' }, sentence('twice_compared', { time: moment(compared) }))]);
  };
  const line = c => h('a', { href: at(list, c.key), 'aria-current': c.key === key && 'true', 'data-row': c.key }, silentPoster(c), h('span', {}, h('b', { dir: 'auto' }, c.title), h('span', { class: 'sm dim' }, strung([copyPiece(c) ? latin(copyPiece(c)) : c.year, latin(copyPictures(c))])),
    ['open', 'decided'].includes(list) && h('span', { class: 'sm comes' }, c.verdict === 'same' ? icon('same') : sign(c.verdict === 'doubt' ? 'ask' : c.verdict === 'one' ? 'off' : 'ok', 'small'), h('span', {}, list === 'decided' ? of('copy_decided', c.decided) : of('twice_list', c.verdict)))), c.frees > 0 && sized(c.frees));
  const drawList = () => {
    if (!key && broad() && all().length) key = all()[0].key;
    const rest = data.count - rows.length;
    swap(shelf, all().length ? [all().map(line), rest > 0 && button(many('down_more', Math.min(30, rest)), async () => {
      const more = await asks(leaves);
      if (mine !== turn) return;
      leaves++;
      rows = [...new Map([...rows, ...more.rows].map(c => [c.key, c])).values()];
      if (more.rows.length) data.count = more.count; else data.count = rows.length;
      drawList();
    }, { class: 'btn small more' })] : '');
  };
  const drawDetail = () => {
    const c = chosen(), now = [key, JSON.stringify(c) || ''];
    split.classList.toggle('open', !!location.hash.split('/')[4] && !!c);
    if (now[0] === drawn[0] && now[1] === drawn[1]) return;
    swap(detail, c ? oneCopy(c, at(list), decide, moved) : '');
    if (now[0] !== drawn[0]) detail.scrollTop = 0;
    drawn = now;
  };
  /** When there is nothing to compare, or nobody has compared anything yet. */
  const drawClear = () => {
    const none = !all().length, part = of('sections', section);
    split.hidden = none; clear.hidden = !none;
    const opening = (text, act) => h('div', { class: 'opening' }, h('h2', {}, t('twice_title')), h('p', {}, t('twice_intro'), gap(), text), h('div', { class: 'row' }, act));
    swap(clear, none && (!data.plex ? opening(t('twice_no_plex'), h('a', { class: 'btn go', href: '#/app/plex' }, t('connect_it'))) : !data.taken ? unread(data) : !data.compared ? data.reading ? bones(6) : opening(t('twice_not_read'), button(t('home_read_now'), async () => { await post('look'); await read(); }, { class: 'btn go' }))
      : section === 'series' && data.lacks.includes('series') ? h('div', { class: 'opening' }, h('h2', {}, part), h('p', {}, t('twice_lacks_series')))
        : calm(t('twice_none'), sentence('twice_compared', { time: moment(data.compared) }), list !== 'open' ? data.counts.open > 0 && h('a', { class: 'btn', href: at('open') }, of('twice_list', 'open'), h('span', { class: 'n faint' }, number(data.counts.open))) : data.counts.decided > 0 && h('a', { class: 'btn', href: at('decided') }, of('twice_list', 'decided')))));
  };
  const draw = () => { drawTop(); drawNotes(); drawList(); drawDetail(); drawClear(); };
  /** The one that was open is not there any more: the next one takes its place, or on a phone the list does. */
  const leave = from => {
    const left = all(), next = left[Math.min(Math.max(from, 0), left.length - 1)];
    key = broad() && next ? next.key : '';
    history.replaceState(null, '', at(list, key));
    return () => { if (!key && next) [...shelf.children].find(x => x.dataset.row === next.key)?.scrollIntoView({ block: 'center' }); };
  };
  const read = async () => {
    const first = await asks(0), now = JSON.stringify([first.rows, first.count]), from = all().findIndex(c => c.key === key), more = [];
    if (now !== before) for (let n = 1; n < Math.min(leaves, first.pages); n++) more.push(...(await asks(n)).rows);
    if (mine !== turn) return;
    data = first;
    if (now !== before) { rows = [...new Map([...first.rows, ...more].map(c => [c.key, c])).values()]; leaves = Math.min(leaves, first.pages); before = now; }
    led = key && !rows.some(c => c.key === key) ? await alone() : null;
    if (mine !== turn) return;
    const there = key && !chosen() && leave(from);
    draw();
    if (there) there();
  };
  /** After one went into the bin or came back: what is left is another group, or none any more. */
  const moved = async () => {
    if (mine !== turn) return;
    led = null; before = '';
    await read();
  };
  const decide = async (c, what) => {
    const from = all().findIndex(x => x.key === c.key), was = c.decided;
    await post('copies/decided', { key: c.key, what });
    tell(of('copy_decided', !what ? 'back' : what === 'both' && c.versions.length > 2 ? 'all' : what), t('undo'), async () => { await post('copies/decided', { key: c.key, what: was }); await renew(); });
    if (mine !== turn) return;
    rows = rows.filter(x => x.key !== c.key);
    led = null; before = '';
    const there = key === c.key && leave(from);
    draw();
    if (there) there();
    await read();   // the numbers of the other lists have changed too
  };

  await read();
  put(mine, top, parts, kinds, split, clear);
  if (mine !== turn) return;
  inView(parts);
  inView(kinds);
  shelf.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
  renewing(mine, read);
  let ticks = 0;
  every(5, mine, async () => { if (data.reading || ++ticks % 12 === 0) await read(); });
  /** Another one of the same list: the page stays, and the place in the list. */
  copiesPage.goes = (where, name, to = 'open', row = '') => {
    if (mine !== turn || where !== SECTIONS[section][0] || name !== 'copies' || to !== list || (row ? !all().some(c => c.key === row) : broad())) return false;
    const last = key;
    key = row;
    drawList(); drawDetail();
    count();
    if (broad()) return true;
    page.focus({ preventScroll: true });
    if (key) window.scrollTo(0, 0); else [...shelf.children].find(x => x.dataset.row === last)?.scrollIntoView({ block: 'center' });
    return true;
  };
}
copiesPage.goes = () => false;
