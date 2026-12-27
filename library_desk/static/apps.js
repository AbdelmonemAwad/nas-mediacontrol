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

// The other programs: what each does now, and what can be done in it from here. The desk describes every board in the same
// shape, so one page draws them all.

const APPS = { transmission: ['T', '#a3323a'], radarr: ['R', '#8a6d1f'], sonarr: ['S', '#23707a'], lidarr: ['L', '#1f7a4a'], prowlarr: ['P', '#b4572e'], bazarr: ['B', '#7a4fa0'], jackett: ['J', '#4b5a63'], sabnzbd: ['S', '#8f6a00'], slskd: ['s', '#2f6f9f'], plex: ['P', '#9a6a12'] };
const TONED = { up: '', silent: 'b', refused: 'b', unset: 'o', asking: 'l' };
const seal = id => h('span', { class: 'mark', css: { background: APPS[id][1] }, 'aria-hidden': 'true' }, APPS[id][0]);

/** One number of a program, as its kind wants it. */
function told(f) {
  const shown = f.kind === 'size' ? size(f.value) : f.kind === 'speed' ? speed(f.value) : f.kind === 'time' ? (f.value ? moment(f.value) : '–') : f.kind === 'minutes' ? many('minutes', f.value) : f.kind === 'number' ? h('span', { class: 'n' }, number(f.value)) : ['status', 'net', 'privacy'].includes(f.id) ? of('app_values', f.value) : bdi(f.value);
  return h('span', { class: 'told' }, h('span', { class: 'dim' }, of('app_facts', f.id)), ' ', shown);
}

async function appsPage(mine) {
  let before = '';
  const card = a => h('li', { class: 'tool', 'data-row': a.id }, h('div', { class: 'tt' }, seal(a.id), h('div', {}, h('h3', {}, h('a', { href: a.id === 'transmission' && a.set ? '#/torrents' : '#/app/' + a.id }, bdi(a.name))), h('span', { class: 'xs faint' }, a.version ? latin(a.version) : ''))), h('p', { class: 'sm dim' }, of('app_about', a.id)), a.facts.length > 0 && h('div', { class: 'sm toldrow' }, a.facts.map(told)),
    h('div', { class: 'ft' }, h('span', { class: 'dot ' + TONED[a.state] }), h('span', {}, of('app_up', a.state)), a.problems > 0 && h('span', { class: 'warn' }, many('problems', a.problems)), a.set ? a.id === 'transmission' && h('a', { class: 'btn small', href: '#/app/transmission' }, t('connection')) : h('a', { class: 'btn small', href: '#/app/' + a.id }, t('connect_it'))));
  const draw = async () => {
    const data = await get('apps'), same = JSON.stringify(data);
    if (mine !== turn || same === before) return;
    before = same;
    const used = data.apps.filter(a => a.set), rest = data.apps.filter(a => !a.set);
    put(mine, h('div', { class: 'wrap' }, heading(t('apps'), t('apps_text')), used.length > 0 && h('ul', { class: 'tools' }, used.map(card)), rest.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('apps_rest'))), h('ul', { class: 'tools' }, rest.map(card)))));
  };
  await draw();
  every(10, mine, draw);
}

/** The address and the key of one program. What was saved is tried at once, and what the program says stands below it. */
function connection(id, servers, after) {
  const s = servers[id], login = id === 'transmission', plex = id === 'plex', kinds = ['movie', 'show', 'artist', 'photo', 'other'], shelves = h('fieldset', { hidden: !plex }), said = h('p', { class: 'answer', role: 'status' });
  /** The libraries of Plex by their kind. Films are told apart from the rest, since more than the page of Plex reads them. */
  const offer = (rows, ticked) => shelves.replaceChildren(h('legend', {}, t('plex_libraries')), h('p', { class: 'help' }, t('plex_libraries_help')), ...kinds.filter(k => rows.some(r => r.kind === k)).map(k => h('div', { class: 'kind' }, h('span', { class: 'sm dim' }, of('plex_kinds', k)), rows.filter(r => r.kind === k).map(r => h('label', { class: 'check' }, h('input', { type: 'checkbox', name: k === 'movie' ? 'film' : 'more', value: r.id, checked: ticked.includes(r.id) }), h('span', { dir: 'auto' }, r.name))))));
  const chosen = () => ['film', 'more'].map(name => [...shelves.querySelectorAll(`input[name=${name}]:checked`)].map(x => x.value));
  if (plex) {
    const known = [...(s.films || []), ...(s.more || [])];
    offer([...(s.films || []).map(f => [f, 'movie']), ...(s.more || []).map(f => [f, 'other'])].map(([f, kind]) => ({ id: f, kind, name: t('plex_number', { number: f }) })), known);
    if (s.url && s.key_set) get('plex-libraries').then(found => { if (found.libraries) offer(found.libraries, chosen().flat()); }, error => { if (!(error instanceof Wrong)) throw error; });
  }
  const given = () => {
    const f = box.elements, [films, more] = chosen(), ticked = plex ? { films, more } : {};
    return { url: f.url.value.trim(), key: f.key.value, page: f.page.value.trim(), ...(login && { user: f.user.value.trim() }), ...ticked };
  };
  const test = async () => {
    said.className = 'answer dim'; said.textContent = t('loading');
    const now = given(), busy = setTimeout(() => { said.textContent = t('test_slow'); }, 4000);
    let found;
    try { found = await post('test', { server: id, url: now.url, key: now.key, user: now.user }); } finally { clearTimeout(busy); }
    said.className = 'answer ' + (found.code === 'ok' ? 'good' : 'bad'); said.textContent = of('tests', found.code).replace('{detail}', found.detail);
    if (found.libraries) offer(found.libraries, [...now.films, ...now.more]);
    return found;
  };
  const box = h('form', { class: 'form', onsubmit: doing(async () => {
    const now = given(), kept = await post('settings', { [id]: now });
    box.elements.key.value = ''; servers[id] = kept.servers[id];
    if (!now.url) { said.className = 'answer good'; said.textContent = t('saved'); await after(); return; }
    const found = await test();
    if (plex && found.libraries?.length && !now.films.length && !now.more.length) { said.className = 'answer'; said.textContent = t('plex_none'); return; }
    said.prepend(t('saved') + '. ');
    if (['radarr', 'sonarr', 'plex'].includes(id)) await post('look');
    if (found.code === 'ok') await after();
  }, said) }, field(t('server_url'), { name: 'url', value: s.url, class: 'ltr', inputmode: 'url', placeholder: `http://127.0.0.1:${servers.ports[id]}` }), login && field(t('login_name'), { name: 'user', value: s.user || '', class: 'ltr', autocomplete: 'off' }, t('login_help')),
  field(t(login ? 'password' : id === 'plex' ? 'plex_key' : 'server_key'), { name: 'key', type: 'password', class: 'ltr', autocomplete: 'new-password', placeholder: s.key_set ? '••••••••' : '' }, s.key_set ? t('key_set') : id === 'plex' ? t('plex_key_help') : of('app_key', id)), field(t('server_page'), { name: 'page', value: s.page, class: 'ltr', inputmode: 'url' }, t('server_page_help')), shelves,
  h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('save')), button(t('test'), async () => { try { await test(); } catch (error) { if (!(error instanceof Wrong)) throw error; said.className = 'answer bad'; said.textContent = error.message; } }), s.url && button(t('disconnect'), async () => { if (!await ask(t('disconnect_ask', { name: servers.names[id] }), t('disconnect'))) return; await post('settings', { [id]: { url: '', key: '' } }); await after(); }, { class: 'btn quiet bad' })), said);
  return box;
}

async function appPage(mine, id) {
  if (!APPS[id]) { go('#/apps'); return; }
  const settings = await get('settings'), servers = { ...settings.servers, ports: settings.ports, names: settings.names_of }, name = servers.names[id];
  const back = h('a', { class: 'btn quiet small up show', href: '#/apps' }, icon('back'), t('apps')), after = async () => { counted = 0; show(true); };
  const wire = open => h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('connection')), h('p', { class: 'dim sm' }, of('app_about', id))), open);
  if (!servers[id].url) { put(mine, h('div', { class: 'wrap settings' }, back, h('div', { class: 'head' }, seal(id), h('div', {}, h('h1', {}, bdi(name)), h('p', {}, t('app_first', { name })))), wire(connection(id, servers, after)))); return; }
  let board, before = '';
  const where = {}, top = h('div'), lists = h('div'), fold = h('details', { class: 'fold' }, h('summary', {}, t('connection')), connection(id, servers, after));
  const act = (what, row, list) => button(of('app_acts', what.id), async () => {
    if (what.ask && !await ask(of('app_asks', `${id}_${what.id}`) === `${id}_${what.id}` ? t('app_ask', { act: of('app_acts', what.id), name: row ? row.title : name }) : of('app_asks', `${id}_${what.id}`).replace('{name}', row ? row.title : name), of('app_acts', what.id))) return;
    const { said } = await post('app', { app: id, act: what.id, id: row ? row.id : '', list: list || '', confirm: true });
    tell(said ? of('app_said', said) : t('act_done'));
    await read();
  }, { class: 'btn small' + (what.tone === 'go' ? ' go' : what.tone === 'bad' ? ' quiet bad' : '') });
  const row = list => r => h('li', { 'data-row': list.id + r.id }, h('div', {}, h('b', { dir: 'auto' }, r.title), r.state && h('span', { class: 'sm ' + (r.state.tone || 'soft') }, ' ', of('app_states', r.state.id)), r.sub && h('div', { class: 'xs faint', dir: 'auto' }, r.sub), r.facts.length > 0 && h('div', { class: 'xs toldrow' }, r.facts.map(told)), r.part !== null && r.part !== undefined && h('div', { class: 'bar' }, h('i', { class: 'q4', css: { width: r.part + '%' } }))),
    h('div', { class: 'row tight' }, r.acts.map(a => act(a, r, list.id)), r.on !== null && r.on !== undefined && h('label', { class: 'sw' }, h('input', { type: 'checkbox', role: 'switch', checked: r.on, 'aria-label': r.title, onchange: async e => { const box = e.target; try { await post('app', { app: id, act: 'switch', id: r.id, list: list.id, value: box.checked, confirm: true }); await read(); } catch (error) { if (!(error instanceof Wrong)) throw error; box.checked = !box.checked; tell(error.message); } } }))));
  const part = list => {
    const at = where[list.id] ||= { start: 0, words: '' }, turnTo = start => async () => { at.start = start; await read(list.id); };
    const words = list.words && h('input', { type: 'search', class: 'inp small', placeholder: t('search'), 'aria-label': t('search'), value: at.words, oninput: e => { at.words = e.target.value; at.start = 0; clearTimeout(at.wait); at.wait = setTimeout(() => { if (mine === turn) read(list.id).catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }); }, 350); } });
    return h('section', { class: 'sec', 'data-row': 'l' + list.id }, h('header', {}, h('h2', {}, of('app_lists', list.id)), h('span', { class: 'dim sm n' }, number(list.count)), h('div', { class: 'row tight end' }, words, list.acts.map(a => act(a, null, list.id)))), list.rows.length ? h('ul', { class: 'plain wide' }, list.rows.map(row(list))) : h('p', { class: 'dim' }, t('nothing_here')),
      list.count > list.rows.length && h('div', { class: 'row' }, h('span', { class: 'sm dim n' }, t('from_to', { from: number(list.start + 1), to: number(list.start + list.rows.length), all: number(list.count) })), list.start > 0 && button(t('before_these'), turnTo(Math.max(0, list.start - 60)), { class: 'btn small' }), list.start + list.rows.length < list.count && button(t('after_these'), turnTo(list.start + 60), { class: 'btn small' })));
  };
  const draw = () => {
    swap(top, h('div', { class: 'head' }, seal(id), h('div', {}, h('h1', {}, bdi(name)), h('p', {}, board.version ? t('version', { version: board.version }) : '')), h('div', { class: 'row end' }, board.acts.map(a => act(a)), board.page && h('a', { class: 'btn small quiet', href: board.page, target: '_blank', rel: 'noopener noreferrer' }, t('open_in', { name })))),
      board.silent && h('p', { class: 'notice' }, of('errors', board.silent).replace('{detail}', name)), board.problems.map(p => h('p', { class: 'notice' + (p.tone === 'bad' ? ' bad' : ''), dir: 'auto' }, p.text)), h('dl', { class: 'facts across' }, board.facts.map(f => h('div', {}, h('dt', {}, of('app_facts', f.id)), h('dd', {}, told(f).lastChild)))));
    swap(lists, board.lists.map(part));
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
    before = same; board = now; draw();
  };
  await read();
  put(mine, h('div', { class: 'wrap' }, back, id === 'transmission' && h('p', { class: 'row' }, h('a', { class: 'btn go', href: '#/torrents' }, t('torrents')), h('a', { class: 'btn', href: '#/torrents/settings' }, t('torrent_settings'))), top, lists, fold));
  renewing(mine, () => read());
  every(10, mine, () => read());
}
