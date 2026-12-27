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

// Transmission from here: all its torrents, one of them with its files, sources and limits, adding one, and its settings.

/** How the list was left. It stays so while one torrent is looked at. */
const flow = { state: 'all', site: '', label: '', words: '', sort: 'added', back: 1, start: 0 };
const STATES = ['all', 'loading', 'waits', 'sharing', 'stopped', 'checking', 'trouble', 'active'], SORTS = ['added', 'name', 'size', 'part', 'down', 'up', 'ratio', 'active', 'queue', 'site'];
const TORRENT_TONE = { loading: 'l', sharing: '', waits: 'w', checking: 'l', stopped: 'o' };
const select = (name, value, options, change, given = {}) => h('select', { class: 'inp small', name, 'aria-label': t('torrent_' + name), onchange: e => change(e.target.value), ...given }, options.map(([v, text]) => h('option', { value: v, selected: String(v) === String(value) }, text)));

/** Does something with torrents, by their hashes: a Transmission that was started again counts its torrents anew. Says what was left alone and why, and gives the number of those it was done with. */
async function torrentAct(what, rows, value, confirm = false) {
  const kept = [];
  let done = 0;
  for (const some of portions(rows, 500)) {
    const said = await post('torrents', { what, ids: some.map(r => r.hash), value, confirm });
    done += said.done;
    kept.push(...said.kept);
  }
  if (kept.length) tell([t('torrents_kept', { count: many('torrents', kept.length) }), ' ', why(kept[0].why)]);
  else if (what !== 'priority') tell(many('torrents_done', done));
  return done;
}
/** Taking torrents out: only from the list, or with what they brought. */
async function torrentRemove(rows) {
  const files = h('input', { type: 'checkbox' });
  if (!await ask([t('torrent_remove_ask', { count: many('torrents', rows.length) }), rows.length === 1 && h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, rows[0].name), h('label', { class: 'check' }, files, h('span', {}, t('torrent_remove_files'), ' ', size(rows.reduce((n, r) => n + r.size, 0))))], t('torrent_remove'))) return 0;
  return torrentAct('remove', rows, { files: files.checked }, true);
}
/** A dialog with fields. `read` makes of them what is wanted, or nothing when it is not whole. */
function form(title, fields, yes, read) {
  return new Promise(done => {
    let value = null;
    const said = h('p', { class: 'answer bad', role: 'alert' });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: async e => { e.preventDefault(); try { value = await read(e.target.elements); box.close('yes'); } catch (error) { if (!(error instanceof Wrong)) throw error; said.className = 'answer bad'; said.textContent = error.message; } } }, h('h2', {}, title), fields, said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, yes), h('button', { type: 'button', class: 'btn', onclick: () => box.close('') }, t('cancel')))));
    box.addEventListener('close', () => { box.remove(); done(value); });
    document.body.append(box);
    box.showModal();
  });
}
const labelsOf = text => text.split(/[,\u060c]/).map(x => x.trim()).filter(Boolean);
/** All of them get the same labels, so nothing is done as long as nobody has written any. */
function torrentLabels(rows) {
  const same = rows.every(r => r.labels.join() === rows[0].labels.join());
  let touched = false;
  return form(t('labels'), [field(t('labels'), { name: 'labels', class: 'ltr', value: same ? rows[0].labels.join(', ') : '', oninput: () => { touched = true; } }, [t('labels_help'), rows.length > 1 && [' ', t('labels_all')]])], t('save'), f => touched ? labelsOf(f.labels.value) : null);
}
const torrentMove = (rows, folder) => form(t('torrent_move'), [field(t('folder'), { name: 'folder', class: 'ltr', value: folder, required: true }), h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'data', checked: true }), h('span', {}, t('torrent_move_data')))], t('torrent_move'), f => ({ folder: f.folder.value.trim(), data: f.data.checked }));

/** A torrent comes as a link, or as a file that the browser reads. */
async function torrentAdd(folders, given) {
  const read = file => new Promise((done, failed) => { const r = new FileReader(); r.onload = () => done(String(r.result).split(',')[1] || ''); r.onerror = failed; r.readAsDataURL(file); });
  const known = h('datalist', { id: 'folders' }, folders.map(f => h('option', { value: f })));
  const all = await form(t('torrent_add'), [given ? h('p', { class: 'sm dim', dir: 'ltr' }, given.map(f => f.name).join(', ')) : [field(t('torrent_link'), { name: 'link', class: 'ltr', autocomplete: 'off', placeholder: 'magnet:?xt=…' }), field(t('torrent_file'), { name: 'file', type: 'file', accept: '.torrent', multiple: true })],
    field(t('folder'), { name: 'folder', class: 'ltr', list: 'folders', placeholder: t('folder_usual') }), known, field(t('labels'), { name: 'labels', class: 'ltr' }, t('labels_help')), h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'paused' }), h('span', {}, t('torrent_paused')))], t('torrent_add'), async f => {
    const files = given || [...f.file.files], link = given ? '' : f.link.value.trim();
    if (!files.length && !link) throw new Wrong(t('torrent_nothing'));
    const more = { folder: f.folder.value.trim(), labels: labelsOf(f.labels.value), paused: f.paused.checked }, out = [];
    if (link) out.push(await post('torrent-add', { link, ...more }));
    for (const file of files) out.push(await post('torrent-add', { file: await read(file), ...more }));
    return out;
  });
  const held = all?.find(x => x.held);
  if (all) tell(held || all.length === 1 ? t(held ? { name_taken: 'torrent_there', not_looked: 'torrent_unlooked' }[held.held] || 'torrent_held' : all[0].twice ? 'torrent_twice' : 'torrent_added', { name: `\u2068${(held || all[0]).name}\u2069` }) : many('torrents_done', all.length));
  return all;
}

const notSet = name => h('div', { class: 'wrap' }, heading(t('torrents'), t('torrents_text')), h('p', { class: 'dim' }, t('not_connected_yet', { name: titled(name) })), h('p', { css: { 'margin-top': '18px' } }, h('a', { class: 'btn go', href: '#/app/' + name }, t('connect_it'))));

async function torrentsPage(mine, id, tab) {
  if (id === 'settings') return torrentSettings(mine);
  if (id) return torrentPage(mine, id, tab);
  let data, live = {}, quiet = '';   // why Transmission said nothing at the last beat
  const chosen = new Map(), top = h('div'), tools = h('div'), list = h('ul', { class: 'tor' }), foot = h('div', { class: 'row' }), bar = h('div');
  const line = r => ({ ...r, ...live.rows?.find(x => x.hash === r.hash) });
  const row = given => {
    const r = line(given), moves = r.down > 0 || r.up > 0;
    return h('li', { 'data-row': r.id }, choose(chosen, r.hash, r, draw, r.name), h('div', {}, h('a', { class: 'name', dir: 'ltr', href: '#/torrents/' + r.id }, r.name), h('div', { class: 'xs meta' }, h('span', {}, h('i', { class: 'dot ' + (r.error ? 'b' : TORRENT_TONE[r.state]) }), ' ', of('torrent_states', r.state), r.stalled && r.state === 'loading' ? [t('comma'), t('torrent_stalled')] : ''), origin(r), r.labels.map(l => h('span', { class: 'tagged' }, latin(l))), r.error && h('span', { class: 'bad name', dir: 'auto' }, r.error))),
      h('div', { class: 'howfar' }, h('div', { class: 'bar' }, h('i', { class: r.part >= 100 ? 'q1' : 'q4', css: { width: r.part + '%' } })), h('span', { class: 'xs dim n' }, bdi(r.part + '%'), r.eta > 0 ? [t('comma'), ahead(r.eta)] : '')),
      h('div', { class: 'xs n moves' }, r.down > 0 && h('span', { class: 'good' }, '↓ ', speed(r.down)), r.up > 0 && h('span', {}, '↑ ', speed(r.up)), !moves && h('span', { class: 'faint' }, t('torrent_ratio', { ratio: Number(r.ratio).toFixed(2) }))), h('span', { class: 'sm n' }, size(r.size)),
      h('button', { type: 'button', class: 'round', title: t(r.state === 'stopped' ? 'start' : 'pause'), 'aria-label': t(r.state === 'stopped' ? 'start' : 'pause'), hidden: r.guarded && r.state !== 'stopped', onclick: doing(async () => { await torrentAct(r.state === 'stopped' ? 'start' : 'stop', [r]); await read([r]); }) }, icon(r.state === 'stopped' ? 'play' : 'pause')));
  };
  const change = what => async value => { Object.assign(flow, { [what]: value, start: 0 }); await read(); };
  const drawTop = () => {
    const total = 'down' in live ? live : { down: data.rows.reduce((n, r) => n + r.down, 0), up: data.rows.reduce((n, r) => n + r.up, 0) };
    const silent = data.silent || quiet;
    swap(top, silent && h('p', { class: 'notice' }, silent === 'key_refused' ? t('login_refused', { name: 'Transmission' }) : t('server_quiet', { name: 'Transmission' })), heading(t('torrents'), h('span', { class: 'n' }, '↓ ', speed(total.down || 0), '  ↑ ', speed(total.up || 0), live.free ? [t('comma'), t('free_space', { size: '' }), size(live.free)] : ''),
      h('div', { class: 'row' }, h('button', { type: 'button', class: 'btn small', 'aria-pressed': String(!!live.slow), title: t('slow_help'), onclick: doing(async () => { await post('torrent-settings', { values: { 'alt-speed-enabled': !live.slow } }); await pulse(); }) }, icon('slow'), t(live.slow ? 'slow_on' : 'slow_off')), h('a', { class: 'btn small', href: '#/torrents/settings' }, icon('gear'), t('settings')), button([icon('plus'), t('torrent_add')], async () => { if (await torrentAdd(data.folders)) await read(); }, { class: 'btn small go' }))));
  };
  const drawTools = () => {
    const words = h('input', { type: 'search', class: 'inp small', placeholder: t('search'), 'aria-label': t('search'), value: flow.words, oninput: () => { clearTimeout(words.wait); words.wait = setTimeout(async () => { flow.words = words.value; flow.start = 0; try { await read(); } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); } }, 350); } });
    const had = document.activeElement?.type === 'search' && tools.contains(document.activeElement) && document.activeElement;
    if (had) words.value = had.value;
    swap(tools, h('div', { class: 'chips', role: 'group', 'aria-label': t('torrent_state') }, STATES.filter(s => data.states[s] || s === 'all' || s === flow.state).map(s => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(flow.state === s), onclick: doing(() => change('state')(s)) }, of('torrent_filters', s), h('span', { class: 'n' }, number(data.states[s] || 0))))),
      h('div', { class: 'sieve' }, words, select('site', flow.site, [['', t('all_sources')], ...data.sites.map(([s, n, own]) => [s || '-', `${own ? '◆ ' : ''}${s || t('source_unknown')} (${n})`])], change('site')), data.labels.length > 0 && select('label', flow.label, [['', t('all_labels')], ...data.labels.map(([l, n]) => [l, `${l} (${n})`])], change('label')), select('sort', flow.sort, SORTS.map(s => [s, of('torrent_sorts', s)]), change('sort')),
        h('button', { type: 'button', class: 'round', title: t('turn_round'), 'aria-label': t('turn_round'), onclick: doing(() => change('back')(flow.back ? 0 : 1)) }, icon(flow.back ? 'falls' : 'rises'))));
    if (had) { const now = tools.querySelector('input[type=search]'); now.focus(); now.setSelectionRange(now.value.length, now.value.length); }
  };
  const drawBar = () => {
    const rows = [...chosen.values()], own = rows.filter(r => r.guarded), act = (what, name, given) => button(name, async () => { await torrentAct(what, rows); await read(rows); }, { class: 'btn small', ...given });
    swap(bar, rows.length > 0 && h('div', { class: 'bulk', role: 'region', 'aria-label': t('chosen') }, h('span', {}, many('chosen', rows.length), t('comma'), size(rows.reduce((n, r) => n + r.size, 0)), own.length > 0 && h('span', { class: 'sm dim' }, ' ', t('chosen_guarded', { count: number(own.length) }))), h('div', { class: 'row tight' }, act('start', t('start')), own.length < rows.length && act('stop', t('pause')), own.length < rows.length && act('verify', t('verify')), act('announce', t('announce')), act('top', t('to_top')),
      button(t('labels'), async () => { const labels = await torrentLabels(rows); if (labels) { await torrentAct('labels', rows, labels); await read(rows); } }, { class: 'btn small' }), own.length < rows.length && button(t('torrent_move'), async () => { const to = await torrentMove(rows, rows[0].folder); if (to) { await torrentAct('move', rows, to); await read(rows); } }, { class: 'btn small' }),
      own.length < rows.length && button(t('torrent_remove'), async () => { if (await torrentRemove(rows.filter(r => !r.guarded))) { chosen.clear(); await read(); } }, { class: 'btn small bad' }), button(t('choose_none'), async () => { chosen.clear(); draw(); }, { class: 'btn small quiet' }))));
  };
  const draw = () => {
    swap(list, data.rows.length ? data.rows.map(row) : h('p', { class: 'dim empty' }, data.taken || data.silent ? t('nothing_here') : of('app_up', 'asking')));
    const from = data.start + 1, to = data.start + data.rows.length;
    swap(foot, data.count > 0 && h('span', { class: 'sm dim n' }, t('from_to', { from: number(from), to: number(to), all: number(data.count) }), t('comma'), size(data.size)), data.start > 0 && button(t('before_these'), async () => { flow.start = Math.max(0, flow.start - 100); await read(); window.scrollTo(0, 0); }, { class: 'btn small' }), to < data.count && button(t('after_these'), async () => { flow.start += 100; await read(); window.scrollTo(0, 0); }, { class: 'btn small' }),
      data.rows.length > 0 && button(t('choose_page'), async () => { for (const r of data.rows) chosen.set(r.hash, r); draw(); }, { class: 'btn small quiet' }), data.veiled > 0 && h('span', { class: 'xs faint' }, t('veiled', { count: number(data.veiled) })));
    drawBar();
  };
  /** The list anew. What is known of the rows from the last beat is younger than it, but for those that were just `changed`. */
  const read = async (changed = []) => {
    const now = await get('torrents', flow);
    if (mine !== turn) return;
    if (now.set && now.taken && !now.silent) {   // what the list is narrowed to can be gone by now, and nobody could choose it away
      const lost = [flow.site && !now.sites.some(([s]) => (s || '-') === flow.site) && 'site', flow.label && !now.labels.some(([l]) => l === flow.label) && 'label'].filter(Boolean);
      for (const what of lost) flow[what] = '';
      if (lost.length) { await read(changed); return; }
      flow.start = now.start;
    }
    data = now;
    if (live.rows) live = { ...live, rows: live.rows.filter(x => !changed.some(r => r.hash === x.hash)) };
    if (!data.set) { put(mine, notSet('transmission')); return; }
    for (const r of data.rows) if (chosen.has(r.hash)) chosen.set(r.hash, r);
    drawTop(); drawTools(); draw();
  };
  /** What moves is asked for often, and only for the rows that are out; the whole list seldom. */
  const pulse = async () => {
    if (!data?.set) return;
    let now;
    try { now = await get('pulse', { ids: data.rows.map(r => r.id).join() }); } catch (error) {   // the list of the last reading stays
      if (!(error instanceof Wrong)) throw error;
      if (mine === turn && error.code) { quiet = error.code; drawTop(); }
      return;
    }
    if (mine !== turn) return;
    quiet = '';
    if (!data.taken || data.silent && !now.busy) { live = now; await read(); return; }   // the list is there by now, or it answers again
    if (now.busy) return;   // it is at a question of the desk that takes long, so what was known stays
    live = now;
    drawTop(); draw();
  };
  await read();
  if (mine !== turn || !data.set) return;
  put(mine, h('div', { class: 'wrap' }, top, tools, list, foot), bar);
  const over = e => { if (mine !== turn) { page.removeEventListener('dragover', over); page.removeEventListener('drop', fall); return; } if ([...e.dataTransfer.types].includes('Files')) e.preventDefault(); };
  const fall = async e => { if (mine !== turn) return; const files = [...e.dataTransfer.files].filter(f => f.name.toLowerCase().endsWith('.torrent')); if (!files.length) return; e.preventDefault(); if (await torrentAdd(data.folders, files)) await read(); };
  page.addEventListener('dragover', over); page.addEventListener('drop', fall);
  await pulse();
  let beats = 0;
  every(5, mine, async () => { beats += 1; await (beats % 12 ? pulse() : read()); });
}

// ---- one torrent

async function torrentPage(mine, id, tab = 'files') {
  let r, open = tab;
  const top = h('div'), tabs = h('div', { class: 'tabs in' }), box = h('div', { class: 'torbox' });
  const again = async anew => { const now = await get('torrent', { id }); if (mine !== turn || !anew && JSON.stringify(now) === JSON.stringify(r)) return; r = now; draw(); };
  const act = (what, value) => async () => { await torrentAct(what, [r], value); await again(true); };
  const files = () => {
    const set = (rows, what) => async () => { await torrentAct('files', [r], { [what]: rows.map(f => f.n) }); await again(true); };
    const all = r.file_rows, wish = f => !f.wanted ? 'unwanted' : f.priority > 0 ? 'high' : f.priority < 0 ? 'low' : 'normal';
    return [h('ul', { class: 'fileslist wide' }, all.slice(0, 400).map(f => h('li', { 'data-row': 'f' + f.n }, h('span', { class: 'name', dir: 'ltr', title: f.name }, f.name), h('span', { class: 'xs n dim' }, bdi((f.size ? Math.floor(100 * f.have / f.size) : 100) + '%')), h('span', { class: 'xs n' }, size(f.size)), r.guarded ? h('span', { class: 'xs dim' }, of('file_wish', wish(f))) : select('wish', wish(f), ['high', 'normal', 'low', 'unwanted'].map(w => [w, of('file_wish', w)]), w => doing(set([f], w))({ preventDefault() {}, currentTarget: page }))))), all.length > 400 && h('p', { class: 'sm dim' }, t('first_only', { count: 400 }))];
  };
  const sources = () => h('div', { class: 'scroll' }, h('table', { class: 'cmp runs' }, h('tr', {}, [t('fact_source'), t('seeds'), t('leeches'), t('last_answer'), t('next_question')].map(x => h('th', {}, x))), r.tracker_rows.map(x => h('tr', {}, h('td', {}, latin(x.site)), h('td', { class: 'n' }, x.seeds < 0 ? '–' : number(x.seeds)), h('td', { class: 'n' }, x.leeches < 0 ? '–' : number(x.leeches)), h('td', { class: x.ok ? '' : 'warn', dir: 'auto' }, x.last ? moment(x.last) : '–', x.said ? [t('comma'), x.said] : ''), h('td', {}, x.next ? moment(x.next) : '–')))));
  const peers = () => r.peer_rows.length ? h('div', { class: 'scroll' }, h('table', { class: 'cmp runs' }, h('tr', {}, [t('client'), t('part_there'), '↓', '↑', t('flags')].map(x => h('th', {}, x))), r.peer_rows.map(p => h('tr', {}, h('td', {}, latin(p.client)), h('td', { class: 'n' }, bdi(p.part + '%')), h('td', { class: 'n' }, p.down ? speed(p.down) : '–'), h('td', { class: 'n' }, p.up ? speed(p.up) : '–'), h('td', {}, latin(p.flags)))))) : h('p', { class: 'dim empty' }, t('no_peers'));
  const limits = () => {
    const l = r.limits, said = h('p', { class: 'answer', role: 'status' }), n = (name, value, unit) => field(t('limit_' + name), { name, type: 'number', min: 0, step: name === 'ratio' ? 'any' : '1', value: value ?? '', class: 'n', placeholder: t('no_limit') }, unit && t(unit));
    return h('form', { class: 'form narrow', onsubmit: doing(async () => { const f = box.querySelector('form').elements, v = name => f[name].value === '' ? null : Number(f[name].value); const value = { down: v('down'), ...(r.guarded ? {} : { up: v('up') }), ratio: f.endless.checked ? 'none' : v('ratio'), idle: v('idle'), peers: v('peers') || undefined }; const labels = labelsOf(f.labels.value); if (labels.join() !== r.labels.join()) await torrentAct('labels', [r], labels); const done = await torrentAct('limits', [r], value); if (!done) box.replaceChildren(); await again(true); if (!done) return; said.className = 'answer good'; said.textContent = t('saved'); }, said) },
      n('down', l.down, 'unit_speed'), !r.guarded && n('up', l.up, 'unit_speed'), n('ratio', l.ratio === 'none' ? null : l.ratio), h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'endless', checked: l.ratio === 'none' }), h('span', {}, t('limit_endless'))), n('idle', l.idle, 'unit_minutes'), n('peers', l.peers), field(t('labels'), { name: 'labels', class: 'ltr', value: r.labels.join(', ') }, t('labels_help')), h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save'))), said);
  };
  const TABS_OF = { files: [t('files'), files, r => r.file_rows.length], sources: [t('sources'), sources, r => r.tracker_rows.length], peers: [t('peers'), peers, r => r.peer_rows.length], limits: [t('limits'), limits, () => ''] };
  const draw = () => {
    const facts = [], fact = (name, value) => value && facts.push(h('div', {}, h('dt', {}, name), h('dd', {}, value)));
    fact(t('fact_source'), [origin(r), r.comment_page && [' ', h('a', { class: 'link sm', href: r.comment_page, target: '_blank', rel: 'noopener noreferrer' }, t('its_page'))]]);
    fact(t('row_size'), [size(r.size), r.left > 0 ? [' ', t('still_to_come'), ' ', size(r.left)] : '']);
    fact(t('fact_ratio'), [bdi(Number(r.ratio).toFixed(2)), t('comma'), t('given'), ' ', size(r.uploaded)]);
    fact(t('fact_shared'), r.secs.sharing > 0 && long(r.secs.sharing));
    fact(t('fact_added'), r.added && moment(r.added)); fact(t('fact_done'), r.done && moment(r.done)); fact(t('fact_folder'), h('span', { class: 'ltr sm wraps' }, r.folder));
    fact(t('labels'), r.labels.length > 0 && r.labels.map(l => h('span', { class: 'tagged' }, latin(l))));
    fact(t('fact_corrupt'), r.corrupt > 0 && size(r.corrupt)); fact(t('fact_error'), r.error && h('span', { class: 'bad', dir: 'auto' }, r.error));
    const still = r.state === 'stopped';
    swap(top, h('div', { class: 'head' }, h('div', {}, h('h1', { class: 'long', dir: 'ltr' }, r.name), h('p', {}, h('i', { class: 'dot ' + (r.error ? 'b' : TORRENT_TONE[r.state]) }), ' ', of('torrent_states', r.state), t('comma'), bdi(r.part + '%'), r.down > 0 && [t('comma'), '↓ ', speed(r.down)], r.up > 0 && [t('comma'), '↑ ', speed(r.up)], r.eta > 0 && [t('comma'), ahead(r.eta)]))),
      r.part < 100 && h('div', { class: 'bar' }, h('i', { class: 'q4', css: { width: r.part + '%' } })), r.guarded && h('p', { class: 'guard' }, icon('shield'), h('span', {}, t('guarded_text', { site: `\u2068${r.site}\u2069` }))),
      h('div', { class: 'row acts' }, (still || !r.guarded) && button([icon(still ? 'play' : 'pause'), t(still ? 'start' : 'pause')], act(still ? 'start' : 'stop'), { class: still ? 'btn small go' : 'btn small' }), r.state === 'waits' && button(t('start_now'), act('start_now'), { class: 'btn small go' }), !r.guarded && button(t('verify'), act('verify'), { class: 'btn small' }), button(t('announce'), act('announce'), { class: 'btn small' }), r.left > 0 && [button(t('to_top'), act('top'), { class: 'btn small' }), button(t('up'), act('up'), { class: 'btn small quiet' }), button(t('down_one'), act('down'), { class: 'btn small quiet' })],
        select('priority', r.priority, [[1, of('file_wish', 'high')], [0, of('file_wish', 'normal')], [-1, of('file_wish', 'low')]], v => doing(act('priority', Number(v)))({ preventDefault() {}, currentTarget: page })), r.left > 0 && h('label', { class: 'check sm' }, h('input', { type: 'checkbox', checked: r.in_order, onchange: e => doing(act('in_order', e.target.checked))({ preventDefault() {}, currentTarget: page }) }), h('span', {}, t('in_order'))),
        !r.guarded && button(t('torrent_move'), async () => { const to = await torrentMove([r], r.folder); if (to) await act('move', to)(); }, { class: 'btn small quiet' }), !r.guarded && button(t('torrent_remove'), async () => { if (await torrentRemove([r])) go('#/torrents'); }, { class: 'btn small quiet bad' })), h('dl', { class: 'facts across' }, facts));
    swap(tabs, Object.entries(TABS_OF).map(([name, [text, , count]]) => h('a', { href: `#/torrents/${id}/${name}`, 'aria-current': name === open && 'page', onclick: e => { e.preventDefault(); open = name; history.replaceState(null, '', `#/torrents/${id}/${name}`); draw(); } }, text, h('span', { class: 'n' }, number(count(r))))));
    if (open !== 'limits' || !box.querySelector('form')) swap(box, (TABS_OF[open] || TABS_OF.files)[1]());   // where somebody types, nothing moves
  };
  r = await get('torrent', { id });
  put(mine, h('div', { class: 'wrap' }, h('a', { class: 'btn quiet small up show', href: '#/torrents' }, icon('back'), t('torrents')), top, tabs, box));
  if (mine !== turn) return;
  draw();
  renewing(mine, () => again());
  every(6, mine, () => again());
}

// ---- the settings of Transmission

async function torrentSettings(mine) {
  let data = await get('torrent-settings');
  if (mine !== turn) return;
  if (!data.set) { put(mine, notSet('transmission')); return; }
  const hours = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`, DAYS = [1, 2, 4, 8, 16, 32, 64];
  const input = f => {
    const name = of('torrent_fields', f.id), help = f.unit ? of('units', f.unit) : '';
    if (f.kind === 'switch') return tick(name, { name: f.id, checked: f.value });
    if (f.kind === 'choice') return field(name, { name: f.id, value: f.value, options: f.of.map(v => [v, of('torrent_choices', v)]) });
    if (f.kind === 'time') return field(name, { name: f.id, type: 'time', value: hours(f.value), class: 'n' });
    if (f.kind === 'days') return h('fieldset', { name: f.id }, h('legend', {}, name), h('div', { class: 'days7' }, DAYS.map((bit, i) => h('label', {}, h('input', { type: 'checkbox', name: f.id + i, checked: !!(f.value & bit) }), h('span', {}, of('weekdays_short', String(i)))))));
    return field(name, { name: f.id, type: f.kind === 'number' ? 'number' : 'text', value: f.value, min: f.least, max: f.most, step: f.unit === 'ratio' ? 'any' : f.kind === 'number' ? '1' : null, class: f.kind === 'number' ? 'n' : 'ltr' }, help);
  };
  const value = (f, e) => f.kind === 'switch' ? e[f.id].checked : f.kind === 'time' ? e[f.id].value.split(':').reduce((n, x) => n * 60 + Number(x), 0) : f.kind === 'days' ? DAYS.reduce((n, bit, i) => n + (e[f.id + i].checked ? bit : 0), 0) : f.kind === 'number' ? Number(e[f.id].value) : e[f.id].value;
  const group = g => {
    const said = h('p', { class: 'answer', role: 'status' });
    const box = h('form', { class: 'form', onsubmit: doing(async () => { const values = {}; for (const f of g.fields) { const v = value(f, box.elements); if (v !== f.value) values[f.id] = v; } if (Object.keys(values).length) { data = await post('torrent-settings', { values }); g.fields = data.groups.find(x => x.id === g.id)?.fields || g.fields; } said.className = 'answer good'; said.textContent = t('saved'); }, said) }, g.fields.map(input), h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save')), data.acts.filter(a => (a === 'port-test') === (g.id === 'network') && (g.id === 'network' || g.id === 'blocklist')).map(a => button(of('torrent_fields', a), async () => { const { said: word } = await post('torrent-settings', { act: a }); said.className = 'answer'; said.textContent = of('torrent_said', word); }, {}))), said);
    return h('section', { class: 'setting' }, h('div', {}, h('h2', {}, of('torrent_groups', g.id)), h('p', { class: 'dim sm' }, of('torrent_groups_text', g.id))), box);
  };
  const lines = text => text.split('\n').map(x => x.trim()).filter(Boolean), said = h('p', { class: 'answer', role: 'status' }), guard = data.guard;
  const own = h('form', { class: 'form', onsubmit: doing(async () => { const f = own.elements; await post('settings', { guard: { more: lines(f.more.value), free: lines(f.free.value) }, veil: lines(f.veil.value) }); said.className = 'answer good'; said.textContent = t('saved'); }, said) }, field(t('guard_more'), { name: 'more', rows: 2, class: 'ltr', value: guard.more.join('\n') }, t('guard_more_help')), field(t('guard_free'), { name: 'free', rows: 2, class: 'ltr', value: guard.free.join('\n') }, t('guard_free_help')), field(t('veil'), { name: 'veil', rows: 2, class: 'ltr', value: data.veil.join('\n') }, t('veil_help')), h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save'))), said);
  put(mine, h('div', { class: 'wrap settings' }, h('a', { class: 'btn quiet small up show', href: '#/torrents' }, icon('back'), t('torrents')), heading(t('torrent_settings'), t('version', { version: data.version })), h('section', { class: 'setting' }, h('div', {}, h('h2', {}, icon('shield'), ' ', t('guard')), h('p', { class: 'dim sm' }, t('guard_text')), data.guarded.length > 0 && h('p', { class: 'sm' }, data.guarded.map(([s, n]) => h('span', { class: 'src own' }, icon('shield'), latin(s), ' ', h('span', { class: 'n dim' }, number(n)))))), own), data.groups.map(group), h('p', { class: 'sm dim' }, t('torrent_settings_text'))));
}
