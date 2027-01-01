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

// The other programs: what each does now, and what can be done in it from here. The desk describes every board in the same
// shape, so one page draws them all.

/** The programs, each with its letter: no signs or colours of others. */
const APPS = { transmission: 'T', radarr: 'R', sonarr: 'S', lidarr: 'L', prowlarr: 'P', bazarr: 'B', jackett: 'J', sabnzbd: 'S', slskd: 's', plex: 'P' };
const APP_SIGNS = { up: 'ok', silent: 'no', refused: 'no', unset: 'off', asking: 'runs' }, APP_TINTS = { good: 'ok', bad: 'no', warn: 'ask', soft: 'wait' };
const seal = id => h('span', { class: 'mark', 'aria-hidden': 'true' }, APPS[id]);

/** One number of a program, as its kind wants it. */
const appValue = f => f.kind === 'size' ? sized(f.value, 'free') : f.kind === 'speed' ? speeding(f.value, 'free') : f.kind === 'time' ? (f.value ? moment(f.value) : '–') : f.kind === 'day' ? daySaid(f.value) : f.kind === 'minutes' ? many('minutes', f.value) : f.kind === 'number' ? h('span', { class: 'n' }, number(f.value)) : ['status', 'net', 'privacy'].includes(f.id) ? of('app_values', f.value) : bdi(f.value);
const told = f => h('span', { class: 'told' }, h('span', {}, of('app_facts', f.id)), ' ', appValue(f));

async function appsPage(mine) {
  let before = '';
  const row = a => h('li', { class: 'entry', 'data-row': a.id }, seal(a.id), h('div', {}, h('h3', {}, h('a', { href: a.id === 'transmission' && a.set ? '#/torrents' : '#/app/' + a.id }, bdi(a.name)), a.version && h('small', {}, latin(a.version))), h('p', { class: 'sm dim' }, of('app_about', a.id))),
    a.set && h('div', { class: 'nums' }, a.facts.map(told)), a.set && h('div', { class: 'stands' }, sign(APP_SIGNS[a.state]), h('div', {}, h('span', {}, a.state === 'silent' && W.app_silent[a.why] || of('app_up', a.state)), a.problems > 0 && h('small', { class: 'warn' }, many('problems', a.problems)))),
    h('div', { class: 'goes' }, !a.set ? h('a', { class: 'btn small', href: '#/app/' + a.id }, t('connect_it')) : a.id === 'transmission' ? h('a', { class: 'btn small quiet', href: '#/app/transmission' }, t('connection')) : icon('fwd')));
  const draw = async () => {
    const data = await get('apps'), same = JSON.stringify(data);
    if (mine !== turn || same === before) return;
    before = same;
    const away = a => ['silent', 'refused'].includes(a.state), used = data.apps.filter(a => a.set).sort((a, b) => away(b) - away(a)), rest = data.apps.filter(a => !a.set);   // who does not answer stands first
    put(mine, h('div', { class: 'wrap' }, heading(t('apps'), t('apps_text')), used.length > 0 && h('ul', { class: 'ledger' }, used.map(row)), rest.length > 0 && h('section', { class: used.length ? 'sec' : '' }, used.length > 0 && h('header', {}, h('h2', {}, t('apps_rest'))), h('ul', { class: 'ledger idle' }, rest.map(row)))));
  };
  await draw();
  every(10, mine, draw);
}

/** The address and the key of one program. What was saved is tried at once, and what the program says stands below it. */
function connection(id, servers, after) {
  const s = servers[id], login = id === 'transmission', plex = id === 'plex', kinds = ['movie', 'show', 'artist', 'photo', 'video', 'other'], shelves = h('fieldset', { hidden: !plex }), said = h('p', { class: 'answer', role: 'status' });
  /** The libraries of Plex by their kind. Films are told apart from the rest, since more than the page of Plex reads them, and so are the other videos, which have a section. */
  const offer = (rows, ticked) => shelves.replaceChildren(h('legend', {}, t('plex_libraries')), h('p', { class: 'help' }, t('plex_libraries_help')), ...kinds.filter(k => rows.some(r => r.kind === k)).map(k => h('div', { class: 'kind' }, h('span', { class: 'sm dim' }, of('plex_kinds', k)), rows.filter(r => r.kind === k).map(r => h('label', { class: 'check' }, h('input', { type: 'checkbox', name: { movie: 'film', video: 'video' }[k] || 'more', value: r.id, checked: ticked.includes(r.id) }), h('span', { dir: 'auto' }, r.name))))));
  const chosen = () => ['film', 'more', 'video'].map(name => [...shelves.querySelectorAll(`input[name=${name}]:checked`)].map(x => x.value));
  if (plex) {
    const known = [['films', 'movie'], ['videos', 'video'], ['more', 'other']].flatMap(([part, kind]) => (s[part] || []).map(f => [f, kind]));
    offer(known.map(([f, kind]) => ({ id: f, kind, name: t('plex_number', { number: f }) })), known.map(k => k[0]));
    if (s.url && s.key_set) get('plex-libraries').then(found => { if (found.libraries) offer(found.libraries, chosen().flat()); }, error => { if (!(error instanceof Wrong)) throw error; });
  }
  const given = () => {
    const f = box.elements, [films, more, videos] = chosen(), ticked = plex ? { films, more, videos } : {};
    return { url: f.url.value.trim(), key: f.key.value, page: f.page.value.trim(), ...(login && { user: f.user.value.trim() }), ...ticked };
  };
  const test = async () => {
    said.className = 'answer dim'; said.textContent = t('loading');
    const now = given(), busy = setTimeout(() => { said.textContent = t('test_slow'); }, 4000);
    let found;
    try { found = await post('test', { server: id, url: now.url, key: now.key, user: now.user }); } finally { clearTimeout(busy); }
    said.className = 'answer ' + (found.code === 'ok' ? 'good' : 'bad'); said.textContent = of('tests', found.code).replace('{detail}', found.detail);
    if (found.libraries) offer(found.libraries, [...now.films, ...now.more, ...now.videos]);
    return found;
  };
  const box = h('form', { class: 'form', onsubmit: doing(async () => {
    const now = given(), kept = await post('settings', { [id]: now });
    box.elements.key.value = ''; servers[id] = kept.servers[id];
    sectionsAnew();
    if (!now.url) { said.className = 'answer good'; said.textContent = t('saved'); tell(t('saved')); await after(); return; }
    const found = await test();
    if (plex && found.libraries?.length && !now.films.length && !now.more.length && !now.videos.length) { said.className = 'answer'; said.textContent = t('plex_none'); return; }
    said.prepend(t('saved'), t('full_stop'), gap());
    if (['radarr', 'sonarr', 'lidarr', 'plex'].includes(id)) await post('look');
    if (found.code === 'ok') { tell(said.textContent); await after(); }
  }, said) }, field(t('server_url'), { name: 'url', value: s.url, class: 'ltr', inputmode: 'url', placeholder: `http://127.0.0.1:${servers.ports[id]}` }), login && field(t('login_name'), { name: 'user', value: s.user || '', class: 'ltr', autocomplete: 'off' }, t('login_help')),
  field(t(login ? 'password' : id === 'plex' ? 'plex_key' : 'server_key'), { name: 'key', type: 'password', class: 'ltr', autocomplete: 'new-password', placeholder: s.key_set ? '••••••••' : '' }, s.key_set ? t('key_set') : id === 'plex' ? t('plex_key_help') : of('app_key', id)), field(t('server_page'), { name: 'page', value: s.page, class: 'ltr', inputmode: 'url' }, t('server_page_help')), shelves,
  h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('save')), button(t('test'), async () => { try { await test(); } catch (error) { if (!(error instanceof Wrong)) throw error; said.className = 'answer bad'; said.textContent = error.message; } }), s.url && button(t('disconnect'), async () => { if (!await ask(t('disconnect_ask', { name: servers.names[id] }), t('disconnect'), '', true)) return; await post('settings', { [id]: { url: '', key: '' } }); sectionsAnew(); await after(); }, { class: 'btn quiet bad' })), said);
  return box;
}

/** That a program is silent, with the way to ask it again. */
const silentLine = (board, read) => board.silent && h('li', {}, sign('no'), h('p', {}, h('b', {}, of('errors', board.silent).replace('{detail}', board.name))), button([icon('again'), t('retry')], () => read(), { class: 'btn small' }));
const boardSilent = (board, read) => board.silent && h('ul', { class: 'causes lined' }, silentLine(board, read));

/** The board of a program, for its own page and for the pages of the music, which show one of its lists each: what can be
 *  done with a row, a list with its search and its pages, and the reading. `draw` is called with the board when it is another one. */
function boardOf(mine, id, draw) {
  let board, before = '';
  const where = {};
  const act = (what, row, list) => button(of('app_acts', what.id), async () => {
    if (what.ask && !await ask(of('app_asks', `${id}_${what.id}`) === `${id}_${what.id}` ? t('app_ask', { act: of('app_acts', what.id), name: row ? row.title : board.name }) : of('app_asks', `${id}_${what.id}`).replace('{name}', row ? row.title : board.name), of('app_acts', what.id), '', what.tone === 'bad')) return;
    const { said } = await post('app', { app: id, act: what.id, id: row ? row.id : '', list: list || '', confirm: true });
    tell(said ? of('app_said', said) : t('act_done'));
    await read();
  }, { class: 'btn small' + (what.tone === 'go' ? ' go' : what.tone === 'bad' ? ' quiet bad' : ''), title: row && of('app_acts', what.id) + colon() + row.title });
  const row = list => r => h('li', { 'data-row': list.id + r.id }, h('div', {}, h('div', { class: 'named' }, h('b', { dir: 'auto' }, r.title || (list.id === 'playing' ? t('playing_elsewhere') : '')), r.state && h('span', { class: 'sm has' }, sign(APP_TINTS[r.state.tone] || 'wait', 'small'), of('app_states', r.state.id))), r.sub && h('div', { class: 'xs faint', dir: 'auto' }, r.sub), r.facts.length > 0 && h('div', { class: 'facts-in' }, r.facts.map(told)), r.part !== null && r.part !== undefined && filled(r.part)),
    h('div', { class: 'row' }, r.acts.map(a => act(a, r, list.id)), r.on !== null && r.on !== undefined && h('label', { class: 'sw' }, h('input', { type: 'checkbox', role: 'switch', checked: r.on, 'aria-label': r.title, onchange: async e => { const box = e.target; try { await post('app', { app: id, act: 'switch', id: r.id, list: list.id, value: box.checked, confirm: true }); await read(); } catch (error) { if (!(error instanceof Wrong)) throw error; box.checked = !box.checked; tell(error.message); } } }))));
  /** `alone`: the page is about nothing else, and says its name already. */
  const part = (list, alone) => {
    const at = where[list.id] ||= { start: 0, words: '' }, turnTo = start => async () => { at.start = start; await read(list.id); };
    const words = list.words && h('input', { type: 'search', class: 'inp small', placeholder: t('search'), 'aria-label': t('search'), value: at.words, oninput: e => { at.words = e.target.value; at.start = 0; clearTimeout(at.wait); at.wait = setTimeout(() => { if (mine === turn) read(list.id).catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }); }, 350); } });
    return h('section', { class: alone ? 'board alone' : 'sec board', 'data-row': 'l' + list.id }, h('header', {}, h('h2', { class: alone && 'vh' }, of('app_lists', list.id)), h('span', { class: 'dim sm n' }, alone && of('app_lists', list.id) + colon(), number(list.count)), h('div', { class: 'row end' }, words && seek(words), list.acts.map(a => act(a, null, list.id)))), list.rows.length ? h('ul', { class: 'plain wide' }, list.rows.map(row(list))) : h('p', { class: 'dim none' }, t(at.words ? 'clean' : 'nothing_here')),
      list.count > list.rows.length && h('div', { class: 'row pages' }, h('span', { class: 'sm dim n' }, t('from_to', { from: number(list.start + 1), to: number(list.start + list.rows.length), all: number(list.count) })), list.start > 0 && button(t('before_these'), turnTo(Math.max(0, list.start - 60)), { class: 'btn small' }), list.start + list.rows.length < list.count && button(t('after_these'), turnTo(list.start + 60), { class: 'btn small' })));
  };
  /** Every list keeps its own place, so one that was turned a page is asked for by itself and put among the others. */
  const read = async only => {
    const asked = only ? [only] : [''], moved = Object.entries(where).filter(([, at]) => at.start || at.words).map(([l]) => l);
    let now = only && board;
    for (const list of only ? asked : ['', ...moved]) {
      const got = await get('board', { app: id, ...(list && { list, start: where[list].start, words: where[list].words }) });
      now = now ? { ...now, lists: now.lists.map(l => got.lists.find(x => x.id === l.id && l.id === list) || l) } : got;
    }
    if (mine !== turn) return;
    const same = JSON.stringify(now);
    if (same === before) return;
    before = same; board = now; draw(board);
  };
  return { act, part, read };
}

async function appPage(mine, id) {
  if (!APPS[id]) { go('#/apps'); return; }
  const settings = await get('settings'), servers = { ...settings.servers, ports: settings.ports, names: settings.names_of }, name = servers.names[id];
  const back = h('a', { class: 'btn quiet small up show', href: '#/apps' }, icon('back'), t('apps')), after = async () => { if (mine !== turn) return; counted = 0; await show(true); page.focus({ preventScroll: true }); };
  const wire = open => h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('connection')), h('p', { class: 'dim sm' }, of('app_about', id))), open);
  if (!servers[id].url) { put(mine, h('div', { class: 'wrap' }, back, h('div', { class: 'head' }, seal(id), h('div', {}, h('h1', {}, bdi(name)), h('p', {}, t('app_first', { name })))), wire(connection(id, servers, after)))); return; }
  let board;
  const top = h('div'), lists = h('div'), fold = folded(t('connection'), false, connection(id, servers, after));
  const draw = now => {
    board = now;
    swap(top, h('div', { class: 'head' }, seal(id), h('div', {}, h('h1', {}, bdi(name)), h('p', {}, board.version ? t('version', { version: board.version }) : of('app_about', id))), h('div', { class: 'row end' }, id === 'transmission' && [h('a', { class: 'btn go', href: '#/torrents' }, t('torrents')), h('a', { class: 'btn', href: '#/torrents/settings' }, t('torrent_settings'))], board.acts.map(a => act(a)), board.page && h('a', { class: 'btn quiet' + (id === 'transmission' ? '' : ' small'), href: board.page, target: '_blank', rel: 'noopener noreferrer' }, icon('open'), t('open_in', { name })))),
      (board.silent || board.problems.length > 0) && h('ul', { class: 'causes lined' }, silentLine(board, read), board.problems.map(p => h('li', {}, sign(p.tone === 'bad' ? 'no' : 'ask'), h('p', { dir: 'auto' }, p.text)))),
      board.facts.length > 0 && h('dl', { class: 'tallies' }, board.facts.map(f => h('div', {}, h('dt', {}, of('app_facts', f.id)), h('dd', { class: ['time', 'text'].includes(f.kind) ? 'long' : '' }, appValue(f))))));
    swap(lists, board.lists.filter(l => l.rows.length || !board.silent).map(l => part(l)), offLine(board.hidden));   // an empty list of a program that is silent would say too much
  };
  const { act, part, read } = boardOf(mine, id, draw);
  await read();
  if (mine !== turn) return;
  put(mine, h('div', { class: 'wrap' }, back, top, lists, fold));
  fold.open = !!board.silent;   // then it is what one comes for
  renewing(mine, () => read());
  every(10, mine, () => read());
}
