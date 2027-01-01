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

// The sections of the library: films, series, music and other videos. Each has one page with its parts in a row of tabs. Some
// of these parts are pages of their own, which show here only what belongs to the section.

const PARTS = { films: ['', 'all', 'fix', 'copies', 'sagas', 'tonight', 'down'], series: ['', 'all', 'fix', 'copies', 'down'], music: ['', 'artists', 'missing', 'down'], other: [''] };
const COUNTED = { films: 'films', series: 'series', music: 'artists', other: 'videos' };

async function sectionPage(mine, name, part = '', ...rest) {
  if (!about.sections?.[name]) { put(mine, sectionOff(name)); return; }
  try {
    if (name === 'other') { await videosPage(mine, part, ...rest); return; }
    if (!(await sectionKnows(name)).space.servers.includes(SECTIONS[name][2])) { put(mine, h('div', { class: 'wrap' }, sectionHead(name), sectionNeeds(name))); return; }
    if (/^\d{1,9}$/.test(part) && PARTS[name].includes('copies')) { await titlePage(mine, name, part, ...rest); return; }   // the number of one of its titles
    const pages = { all: titlesPage, fix: fixPage, copies: copiesPage, sagas: sagasPage, tonight: tonightPage, down: downPage, artists: musicPage, missing: musicPage }, open = PARTS[name].includes(part) ? part : '';
    await (pages[open] || sectionFirst)(mine, name, ...(pages[open] === musicPage ? [open] : rest));
  } catch (error) {
    if (error.code !== 'section_off' || mine !== turn) throw error;
    await switched();   // in another window
    if (mine !== turn) return;
    frame(SECTIONS[name][0]);
    put(mine, sectionOff(name));
  }
}

/** The page of a section that is switched off: what that means, and the way back. Nothing of what is in it stands here. */
const sectionOff = name => h('div', { class: 'wrap' }, heading(of('sections', name)), h('div', { class: 'opening' }, h('h2', {}, t('section_is_off')), h('p', {}, t('section_is_off_text')), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/settings' }, t('to_settings')))));
/** What stands there as long as the program is not connected that the titles come from. */
function sectionNeeds(name) {
  const id = SECTIONS[name][2];
  return h('div', { class: 'opening' }, h('h2', {}, of('section_needs', name)), h('p', {}, t('section_needs_text', { name: titled(id) })), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/app/' + id }, t('connect_it'))));
}
/** And where its program is connected, but was silent or not asked when the library was read: how much is there is not known, which is not the same as nothing. */
const sectionUnread = (name, read) => h('div', { class: 'opening' }, h('h2', {}, t('section_unread')), h('p', {}, t('section_unread_text', { name: titled(SECTIONS[name][2]) })), h('div', { class: 'row' }, button(t('home_read_now'), read, { class: 'btn go' })));
const sectionEmpty = name => h('div', { class: 'opening' }, h('h2', {}, t('section_empty')), h('p', {}, t('section_empty_text', { name: titled(SECTIONS[name][2]) })));

/** How much is in each section. It is kept for a minute, so that the line below the name stands there at once on the next
 *  part, and no longer than the sections and the connections stay as they are. `anew`: it is asked for all the same. */
const sectionHas = {}, sectionsAnew = () => { for (const name of Object.keys(sectionHas)) delete sectionHas[name]; };
/** The sections as they are now, when they were switched in another window. The pictures have other addresses since then. */
async function switched() {
  const { sections, art } = await api('GET', 'session');
  Object.assign(about, { sections, art });
  sectionsAnew();
}
async function sectionKnows(name, anew) {
  const had = sectionHas[name];
  if (!anew && had?.space.taken && !had.space.reading && had.space.servers.includes(SECTIONS[name][2]) && Date.now() - had.at < 60000) return had;
  const space = await get('space', { section: name }), { kinds } = space, rows = { films: [kinds['4K'], kinds['1080p'], kinds.less], series: [kinds.series], music: [kinds.music || [0, 0]] }[name];
  return sectionHas[name] = { at: Date.now(), space, count: rows.reduce((n, r) => n + r[0], 0), size: rows.reduce((n, r) => n + r[1], 0), lacks: space.music?.wished || 0, known: name !== 'music' || !!space.music };
}
/** How many there are, their size, and what is open: repairs, or songs that are not there. */
function sectionFigures(name) {
  const has = sectionHas[name], fixes = counts.fix_of?.[name], open = fixes > 0 ? ['fix', t('open_count', { count: number(fixes) })] : has?.lacks > 0 && ['missing', many('songs_lacking', has.lacks)];
  return has?.count > 0 ? [h('span', {}, many(COUNTED[name], has.count)), has.size > 0 && h('span', {}, size(has.size)), open && h('a', { class: 'link', href: sectionPlace(name, open[0]) }, open[1])] : [];
}
const sectionHead = (name, ...more) => h('div', { class: 'head of' }, h('div', {}, h('h1', {}, of('sections', name)), h('p', { class: 'figs', 'data-of': name }, sectionFigures(name))), more);

/** The parts of a section, each with the number that stood beside its name when it was a page of its own. */
const sectionTabs = (name, open) => h('nav', { class: 'tabs edged', 'aria-label': of('sections', name), 'data-of': name }, PARTS[name].map(part => h('a', { href: sectionPlace(name, ...(part ? [part] : [])), 'aria-current': part === open && 'page' },
  part === '' ? t('section_first') : part === 'all' ? of('section_all', name) : part === 'copies' ? t('twice_tab') : ['artists', 'missing'].includes(part) ? of('app_lists', part) : t(part), h('span', { class: 'n', 'data-n': part }, sectionTally(name, part)))));
function sectionTally(name, part) {
  const count = { fix: counts.fix_of?.[name], copies: counts.copies_of?.[name], sagas: counts.sagas, down: name ? counts.down_of?.[name] : counts.down }[part];
  return count > 0 ? number(count) : '';
}
/** The numbers above a section change together with those beside the pages. */
function sectionTell() {
  const line = page.querySelector('.figs');
  if (line) swap(line, sectionFigures(line.dataset.of));
  page.querySelectorAll('[data-n]').forEach(e => { e.textContent = sectionTally(e.closest('[data-of]').dataset.of, e.dataset.n); });
}
/** Where the downloads of a program stand: in its section, or on the page for all of them. */
const downPlace = server => { const name = shownSections().find(s => s !== 'other' && SECTIONS[s][2] === server); return name ? sectionPlace(name, 'down') : '#/down'; };
/** On a phone a row of tabs is longer than the screen. */
const inView = tabs => tabs.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });

// ---- how it stands

/** The first part of a section: what waits for a decision, what came last, and what it is made of. What there is none of is not drawn. */
async function sectionFirst(mine, name) {
  const top = h('div', { class: 'wrap' }), tabs = sectionTabs(name, ''), body = h('div', { class: 'wrap' }), link = (text, ...where) => h('a', { class: 'link sm end', href: sectionPlace(name, ...where), onclick: () => { if (where[0] === 'all') titleWords[name] = ''; } }, text);
  let data, has, rows = [], board = null, before = '', ticks = 0;
  const lists = name === 'music' && boardOf(mine, 'lidarr', now => { board = now; paint(); });
  const draw = async () => {
    [data, has, ...rows] = await Promise.all([get('today', { section: name }), sectionKnows(name, data?.reading), ...(name === 'series' ? ['newest', 'largest'].map(sort => get('titles', { section: name, sort })) : [])]);
    if (mine === turn) paint();
    if (lists && data.taken) lists.read().catch(error => { if (!(error instanceof Wrong)) throw error; });   // Lidarr may take its time, and the page does not wait for it
  };
  const paint = () => {
    const now = JSON.stringify([data.lanes, data.recent, data.silent, data.unheard, data.said, data.reading, data.far, data.taken, has.space.kinds, has.lacks, rows.map(r => r.rows), board?.lists, board?.silent]);
    if (now === before) return;
    const at = body.querySelector('.shelf')?.scrollLeft;
    before = now;
    swap(top, noted(data), sectionHead(name));
    swap(body, !data.taken || !has.count && data.reading ? unread(data) : !has.known ? sectionUnread(name, async () => { await post('look'); await draw(); }) : !has.count ? sectionEmpty(name) : [sectionLanes(), name === 'music' ? musicFirst() : [came(), h('div', { class: 'two sec' }, sectionMade(name, has.space.kinds, rows[0]), most())]]);
    if (at) body.querySelector('.shelf')?.scrollTo({ left: at, behavior: 'instant' });
  };
  const albums = () => board?.lists.find(l => l.id === 'missing')?.rows || [];
  const sectionLanes = () => homeLanes(data, name, albums().slice(0, 4).map(a => ({ art: 'l' + a.id, title: a.title }))) || h('p', { class: 'has well' }, sign('ok'), t('section_well'));
  const came = () => name === 'films' ? homeShelf(data.recent, [h('a', { class: 'link sm end', href: '#/films/tonight' }, t('pick_tonight')), link(of('section_all', name), 'all', 'any', 'newest')])
    : shelfOf(t('arrived_last'), rows[0].rows.filter(s => s.last).slice(0, 16), [link(of('section_all', name), 'all', 'any', 'newest')], s => [h('span', { class: 'sub' }, many('episodes', s.files), t('comma'), size(s.size)), h('span', { class: 'when' }, daySaid(Date.parse(s.last + 'T12:00') / 1000))]);
  /** The few that take the most room. */
  const most = () => {
    const films = name === 'films', large = (films ? has.space.largest : rows[1].rows).slice(0, 5);
    return large.length > 0 && h('section', {}, h('header', {}, h('h2', {}, t(films ? 'largest_heavy' : 'largest_large')), link(t('show_them'), 'all', 'any', 'largest')), h('ol', { class: 'tops' }, large.map(f => h('li', {}, silentPoster(f), h('div', {}, h('b', { class: 'name', dir: 'auto', title: f.title }, toTitle(f.art, { class: 'row-link' }, f.title)), h('span', { class: 'sub' }, films ? [f.year, t('comma'), latin(f.sharp)] : [many('episodes', f.files), f.share > 0 && [t('comma'), sentence('share_4K', { part: percent(f.share) })]])), sized(f.size)))));
  };
  const musicFirst = () => {
    const m = has.space.music, missing = albums();
    return [h('dl', { class: 'tallies sec' }, ['artists', 'followed', 'albums', 'songs'].map(k => h('div', {}, h('dt', {}, of('app_facts', k)), h('dd', {}, number(m[k])))), h('div', {}, h('dt', {}, of('app_facts', 'size')), h('dd', {}, sized(m.size, 'free')))), board && boardSilent(board, lists.read),
      shelfOf(of('app_lists', 'missing'), missing.slice(0, 16).map(a => ({ art: 'l' + a.id, title: a.title, by: a.sub, facts: a.facts })), [link(t('show_them'), 'missing')], a => [h('span', { class: 'sub name', dir: 'auto' }, a.by), a.facts[0]?.value > 0 && h('span', { class: 'when' }, daySaid(a.facts[0].value))], 'covers')];
  };
  await draw();
  put(mine, top, tabs, body);
  inView(tabs);
  renewing(mine, draw);
  every(5, mine, async () => { if (!data.taken || data.reading || has.space.reading || ++ticks % 12 === 0) await draw(); });
}

/** What a section is made of, by how sharp its files are, each with the way to those titles. The numbers are those of the
 *  list it leads to: a series counts as a whole there, whatever part of it is in 4K. `list`: what the list says of itself. */
function sectionMade(name, kinds, list) {
  const rows = (name === 'films' ? [['4K', 'q4'], ['1080p', 'q1'], ['less', 'qs']].map(([k, tint]) => [k, tint, kinds[k][1], kinds[k][0]]) : [['4K', 'q4'], ['less', 'qt']].map(([k, tint]) => [k, tint, list.sizes[k], list.qualities[k]])).filter(r => r[2] > 0), all = rows.reduce((n, r) => n + r[2], 0);
  return rows.length > 0 && h('section', {}, h('header', {}, h('h2', {}, t('section_made'))), h('div', { class: 'share', 'aria-hidden': 'true' }, rows.map(([, tint, bytes]) => h('i', { class: tint, css: { '--v': bytes / all } })), h('span', { hidden: true })),   // the disk has its mark in that place
    h('ul', { class: 'sums ways' }, rows.map(([k, tint, bytes, count]) => h('li', {}, h('a', { href: sectionPlace(name, 'all', k, 'largest'), onclick: () => { titleWords[name] = ''; } }, h('i', { class: tint, 'aria-hidden': 'true' }), h('span', {}, titleKind(name, k)), h('span', { class: 'sub' }, many(COUNTED[name], count)), sized(bytes))))));
}

// ---- every title

const TITLE_SORTS = ['title', 'newest', 'largest', 'rating'], VIDEO_SORTS = ['title', 'newest', 'longest', 'largest'];
const titleWords = { films: '', series: '', other: '' };   // what is searched for stays there when somebody comes back to the list, and not when a link names other titles
const titleKind = (name, kind) => name === 'series' ? of('series_kinds', kind) : kind === 'less' ? t('kind_less') : latin(kind);
const sortBy = (sorts, now, change) => opens(h('select', { class: 'inp', name: 'sort', 'aria-label': t('torrent_sort'), onchange: e => change(e.target.value) }, sorts.map(s => h('option', { value: s, selected: s === now }, t('torrents_by', { what: of('title_sorts', s) })))));

/** A long list of pictures. `ask` brings the rows from a place on, and `card` draws one. The next ones come when the end of
 *  the list is near, or are asked for with the button that stands there. `anew`: what begins at the top again, where more than the list has to be drawn for that. */
function gallery(mine, kind, ask, card, anew) {
  const list = h('ul', { class: 'titles ' + kind }), foot = h('div', { class: 'further' });
  let rows = 0, asks = 0, from;
  const near = new IntersectionObserver(seen => { if (seen.at(-1).isIntersecting) foot.querySelector('.btn:not([aria-busy])')?.click(); }, { rootMargin: '900px' });
  const read = async more => {
    const mark = ++asks, now = await ask(more ? rows : 0);
    if (mine !== turn || mark !== asks) return null;   // something else is searched for meanwhile
    if (more && (now.start !== rows || now.taken !== from)) return anew ? anew() : read(false);   // the library was read anew, and the rows may have moved
    from = now.taken;
    rows = now.start + now.rows.length;
    if (more) list.append(...now.rows.map(card)); else list.replaceChildren(...now.rows.map(card));
    const rest = now.rows.length ? now.count - rows : 0;
    near.disconnect();
    swap(foot, rest > 0 && button(many('down_more', Math.min(60, rest)), () => read(true), { class: 'btn quiet' }));
    if (rest > 0) near.observe(foot);
    return now;
  };
  return { list, foot, read };
}
/** A field to search with that waits until somebody has stopped writing. */
function seeking(name, change) {
  const field = h('input', { type: 'search', class: 'inp', placeholder: t('search'), 'aria-label': t('search'), value: titleWords[name], oninput: () => { titleWords[name] = field.value; clearTimeout(field.waits); field.waits = setTimeout(change, 300); } });
  return field;
}

/** Which title somebody opened from a long list, from where, and how many were there: whoever comes back from its page finds the list at that place. */
const titleLeft = { list: '', to: '', art: '', rows: 0 };
/** One title: its poster leads to its page, and a word on it to where it can be played, or else to the program that looks after it. */
function titleCard(f, name, sort) {
  const films = name === 'films', way = f.plex ? [f.plex, t('play_in_plex'), 'Plex'] : f.link && [f.link, t('open_in', { name: titled(SECTIONS[name][2]) }), titled(SECTIONS[name][2])];
  const inside = [silentPoster(f), h('b', { dir: 'auto', title: f.title }, f.title), h('span', { class: 'sub' }, films ? [h('b', { class: ['4K', '1080p'].includes(f.sharp) ? '' : 'warn' }, latin(f.sharp)), t('comma'), size(f.size)] : [many('episodes', f.files), t('comma'), size(f.size)]),
    h('span', { class: 'when' }, sort === 'newest' && (films ? f.added : f.last) ? daySaid(Date.parse(films ? f.added : f.last + 'T12:00') / 1000) : [f.year || '', sort === 'rating' && f.rating ? [t('comma'), t('rated', { rating: number(f.rating) })] : !films && f.share > 0 && [t('comma'), sentence('share_4K', { part: percent(f.share) })]])];
  return h('li', { class: 'film', 'data-art': f.art }, toTitle(f.art, { onclick: e => Object.assign(titleLeft, { list: location.hash, to: titleOf(f.art), art: f.art, rows: e.currentTarget.closest('ul').children.length }) }, inside), way && h('a', { class: 'to', href: way[0], target: '_blank', rel: 'noopener noreferrer', title: way[1], 'aria-label': `${f.title}${colon()}${way[1]}` }, way[2]));
}

async function titlesPage(mine, name, kind = '', sort = '') {
  const wish = { kind: kind === 'any' ? '' : kind, sort: TITLE_SORTS.includes(sort) ? sort : 'title' };
  const top = h('div', { class: 'wrap' }), tabs = sectionTabs(name, 'all'), kinds = h('div', { class: 'chips', role: 'group', 'aria-label': of('app_facts', 'quality') }), said = h('p', { class: 'sm dim found', role: 'status' }), none = h('div'), order = h('div');
  const all = gallery(mine, '', start => get('titles', { section: name, words: titleWords[name].trim(), quality: wish.kind, sort: wish.sort, start }), f => titleCard(f, name, wish.sort), () => look());
  let now = { taken: null, reading: false }, ticks = 0;
  const change = async given => {
    if (mine !== turn) return;   // somebody wrote a word and opened another page right after it
    Object.assign(wish, given);
    history.replaceState(null, '', sectionPlace(name, 'all', ...(wish.sort !== 'title' ? [wish.kind || 'any', wish.sort] : wish.kind ? [wish.kind] : [])));
    try { await look(); } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); }
  };
  const field = seeking(name, () => change()), sieve = h('div', { class: 'sieve' }, seek(field), kinds, order);
  const look = async () => {
    const data = await all.read(false);
    if (!data) return;
    now = data;
    const found = Object.entries(data.qualities), chip = (k, text, count) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(wish.kind === k), onclick: doing(() => change({ kind: k })) }, text, h('span', { class: 'n' }, number(count)));
    swap(top, noted(data), sectionHead(name));
    swap(kinds, chip('', t('tab_all'), found.reduce((n, [, count]) => n + count, 0)), found.filter(([k, count]) => count || k === wish.kind).map(([k, count]) => chip(k, titleKind(name, k), count)));
    swap(order, sortBy(TITLE_SORTS, wish.sort, s => change({ sort: s })));
    said.textContent = data.count && (titleWords[name].trim() || wish.kind) ? `${many(COUNTED[name], data.count)}${t('comma')}${measured(data.size).join(' ')}` : '';
    sieve.hidden = !data.all;
    swap(none, !data.taken ? unread(data) : !data.all ? sectionEmpty(name) : !data.count && h('div', { class: 'opening' }, h('p', {}, t('clean')), h('div', { class: 'row' }, button(of('section_all', name), async () => { field.value = titleWords[name] = ''; await change({ kind: '' }); }))));
  };
  /** Whether the library is being read, without touching the list. A new one is shown by itself unless somebody is further
   *  down in the old one: it would begin at the top, so they are asked first. */
  const stand = async () => {
    const { space } = await sectionKnows(name, true), newer = space.taken !== now.taken;
    if (mine !== turn) return;
    if (newer && window.scrollY < 200 && !all.list.contains(document.activeElement)) { await look(); return; }
    now = { ...now, reading: space.reading };
    swap(top, noted(space), newer && h('p', { class: 'notice' }, sign('ask', 'small'), h('span', {}, t('titles_newer'), gap(), button(t('titles_renew'), look, { class: 'btn small' }))), sectionHead(name));
  };
  await look();
  const back = titleLeft.list === location.hash && (leftPlace === titleLeft.to || leftPlace.startsWith(titleLeft.to + '/')) && titleLeft.art, there = () => back && all.list.querySelector(`[data-art="${back}"]`);
  for (let n = 0; back && !there() && all.list.children.length < titleLeft.rows && n < 40 && mine === turn && all.foot.hasChildNodes(); n++) await all.read(true);   // as far down as somebody was, and no further when it is not there any more
  put(mine, top, tabs, h('div', { class: 'wrap' }, sieve, said, none, all.list, all.foot));
  inView(tabs);
  if (there() && mine === turn) { there().scrollIntoView({ block: 'center', behavior: 'instant' }); there().querySelector('a').focus({ preventScroll: true }); }
  renewing(mine, stand);
  every(5, mine, async () => { if (!now.taken || now.reading || ++ticks % 12 === 0) await stand(); });
}

// ---- music, as Lidarr tells of it

async function musicPage(mine, name, part) {
  const top = h('div', { class: 'wrap' }), tabs = sectionTabs(name, part), body = h('div', { class: 'wrap' });
  const lists = boardOf(mine, 'lidarr', board => {
    const list = board.lists.find(l => l.id === part);
    swap(top, sectionHead(name, board.page && h('a', { class: 'btn quiet small', href: board.page, target: '_blank', rel: 'noopener noreferrer' }, icon('open'), t('open_in', { name: board.name }))));
    swap(body, boardSilent(board, lists.read), list && (list.rows.length || !board.silent) && lists.part(list, true));
  });
  await lists.read();
  put(mine, top, tabs, body);
  inView(tabs);
  renewing(mine, () => lists.read());
  every(10, mine, () => lists.read());
}

// ---- other videos

/** How long something runs, as players show it. */
const runs = seconds => [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map((n, i) => i ? String(n).padStart(2, '0') : n).join(':').replace(/^0:0?/, '');

/** They have no other program than Plex, and nothing in them is good or bad: so the list is all there is. */
async function videosPage(mine, library = '', sort = '') {
  const name = 'other', wish = { library, sort: VIDEO_SORTS.includes(sort) ? sort : 'title' };
  const top = h('div', { class: 'wrap' }), shelves = h('div', { class: 'chips', role: 'group', 'aria-label': t('plex_libraries') }), said = h('p', { class: 'sm dim found', role: 'status' }), none = h('div'), order = h('div');
  const card = f => {
    const face = poster(f.art, f.title);
    if (face.alt) face.alt = '';
    const inside = [h('span', { class: 'clip' }, face, f.seconds > 0 && h('span', { class: 'lab', dir: 'ltr' }, runs(f.seconds))), h('b', { dir: 'auto', title: f.title }, f.title), h('span', { class: 'when' }, [f.added > 0 && daySaid(f.added), f.size > 0 && size(f.size)].filter(Boolean).flatMap((x, i) => i ? [t('comma'), x] : [x]))];
    return h('li', { class: 'film' }, f.plex ? h('a', { href: f.plex, target: '_blank', rel: 'noopener noreferrer', title: t('play_in_plex') }, inside) : inside);
  };
  const all = gallery(mine, 'clips', start => get('videos', { library: wish.library, words: titleWords[name].trim(), sort: wish.sort, start }), card);
  const change = async given => {
    if (mine !== turn) return;
    Object.assign(wish, given);
    history.replaceState(null, '', sectionPlace(name, ...(wish.sort !== 'title' ? [wish.library, wish.sort] : wish.library ? [wish.library] : [])));
    try { await look(); } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); }
  };
  const field = seeking(name, () => change()), sieve = h('div', { class: 'sieve' }, seek(field), shelves, order);
  const look = async () => {
    const data = await all.read(false).catch(error => {   // an address from the days when this library was still chosen
      if (error.code !== 'section_off' || !wish.library) throw error;
      wish.library = '';
      return all.read(false);
    }), words = titleWords[name].trim();
    if (!data) return;
    wish.library = data.library;
    sectionHas[name] = { count: data.all };
    swap(top, sectionHead(name));
    swap(shelves, data.libraries.length > 1 && data.libraries.map(l => h('button', { type: 'button', class: 'chip', dir: 'auto', 'aria-pressed': String(l.id === data.library), onclick: doing(() => change({ library: l.id })) }, l.name)));
    swap(order, sortBy(VIDEO_SORTS, wish.sort, s => change({ sort: s })));
    said.textContent = (words || data.libraries.length > 1) && data.count ? many('videos', data.count) : '';   // of this library; above it stands how many there are in all
    sieve.hidden = !data.libraries.length;
    swap(none, !data.libraries.length ? h('div', { class: 'opening' }, h('h2', {}, t('videos_pick')), h('p', {}, t('videos_pick_text')), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/settings' }, t('to_settings')))) : !data.count && (words ? h('p', { class: 'dim empty' }, t('clean')) : sectionEmpty(name)));
  };
  try { await look(); }
  catch (error) {
    const mute = /^(server_|other_server$|key_refused$|not_let_in$)/.test(error.code);   // Plex is there and does not say anything of use
    if (error.code !== 'setup' && !mute) throw error;
    put(mine, h('div', { class: 'wrap' }, heading(of('sections', name)), mute ? boardSilent({ silent: error.code, name: 'Plex' }, show) : sectionNeeds(name)));
    return;
  }
  put(mine, top, h('div', { class: 'wrap' }, sieve, said, none, all.list, all.foot));
}
