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

// Transmission from here: all its torrents, one of them with its files, sources and limits, adding one, and its settings.

/** How the list was left. It stays so while one torrent is looked at. */
const flow = { section: '', state: 'all', site: '', label: '', words: '', sort: 'added', back: 1, start: 0, last: null };   // last: the speeds as they were a moment ago
const STATES = ['all', 'loading', 'waits', 'sharing', 'stopped', 'checking', 'trouble', 'active'], SORTS = ['added', 'name', 'size', 'part', 'down', 'up', 'ratio', 'active', 'queue', 'site'];
/** What stands under one another in the list. Each of these puts it in its order; those that are names or places begin with the first. */
const TORRENT_COLUMNS = [['name', 'site', 'added', 'active'], ['part', 'queue'], ['down', 'up'], ['size', 'ratio']], FIRST_UP = ['name', 'site', 'queue'];
const select = (name, value, options, change, given = {}) => h('select', { class: 'inp small', name, 'aria-label': t('torrent_' + name), onchange: e => change(e.target.value), ...given }, options.map(([v, text]) => h('option', { value: v, selected: String(v) === String(value) }, text)));

// ---- what a torrent is called, and how it stands

const MADE_OF = /[ ._([-]+(?:\d{3,4}[pi]|[48]K(?=[ ._-](?:\d{4}p|UHD|HDR|DV|REMUX|BLU|WEB|HEVC|[HX][ .]?26))|UHD|REMUX|BLU-?RAY|(?:BD|BR|HD|DVD|WEB)-?RIP|WEB-?DL|WEB(?=[ .][HX][ .]?26|-(?:19|20)\d\d-)|[HP]DTV|FLAC|MP3|[HX][ .]?26[45]|HEVC|XVID)(?=[ ._)\]-]|$)/i;
/** A release name as a title, and apart from it what the release is made of. One that does not show where its title ends stays as it is. */
function torrentName(name) {
  const spoken = text => (/ /.test(name) ? text : text.replace(/(\d\.\d(?!\d)|[HX]\.26\d)|[._]+/gi, (all, kept) => kept || ' ')).trim();
  const title = text => spoken(text).replace(/[ ([-]+$/, ''), rest = text => spoken(text).replace(/[[\]()]+/g, ' ').replace(/ {2,}/g, ' ').replace(/^[ .-]+| $/g, '').replace(/ \.(?=\w+$)/, ' ');
  const part = name.match(/^(.+?)[ ._-]+(S\d{1,2}(?:[ ._-]?E\d{1,3}(?:-?E?\d{1,3})*)?(?:-S?\d{1,2})?)(?=[ ._)\]-]|$)(.*)$/i);
  if (part) return [`${title(part[1]).replace(/ ((?:19|20)\d\d)$/, ' ($1)')} ${part[2].toUpperCase()}`, rest(part[3])];
  const cut = name.search(MADE_OF), before = cut < 0 ? name : name.slice(0, cut), year = [...before.matchAll(/[ ._([-]+((?:19|20)\d\d)(?=[ ._)\]-]|$)/g)].pop();
  if (year?.index) return [`${title(name.slice(0, year.index))} (${year[1]})`, rest(name.slice(year.index + year[0].length))];
  return cut > 0 ? [title(before), rest(name.slice(cut))] : [name, ''];
}
const torrentTitle = r => { const [title, made] = torrentName(plainly(r.name)); return [h('b', { dir: 'auto' }, title), made && h('i', { dir: 'ltr' }, made)]; };
/** Where it comes from: with a shield when its tracker counts what is shared, with a lock when it is private and was chosen to be handled like any other. */
function torrentSite(r) {
  const mark = tagged(r.site || t('source_unknown'), r.guarded, r.guarded ? t('source_guarded') : r.private ? t('source_private') : null);
  if (r.private && !r.guarded) mark.prepend(icon('lock'));
  return mark;
}
const torrentLabel = text => h('bdi', { class: 'tor-label', title: text }, text);
const forLong = seconds => seconds < 5400 ? many('minutes_ahead', Math.max(1, Math.round(seconds / 60))) : seconds < 172800 ? many('hours', Math.round(seconds / 3600)) : many('days', Math.round(seconds / 86400));
const sinceThen = at => forLong(Math.max(60, Date.now() / 1000 - at));
/** The hours its tracker asks it to be shared, as far as they are known: [done, asked]. */
const torrentHours = r => r.asks > 0 && r.part >= 100 ? [Math.floor(r.shared / 3600), r.asks] : null;
const torrentMark = (r, more = 'small') => r.error ? sign('no', more) : r.state === 'loading' ? sign(r.stalled ? 'ask' : 'runs', more) : r.state === 'checking' ? sign('runs', more) : r.state === 'waits' ? sign('wait', more) : r.state === 'stopped' ? h('span', { class: 'tor-mark ' + more, 'aria-hidden': 'true' }, icon('pause')) : h('span', { class: 'tor-mark ' + more, 'aria-hidden': 'true' }, h('i', { class: 'dot' }));

/** The line of a torrent, and only while something is under way with it: what comes in, what waits for its turn, or the hours that are still to be shared. */
function torrentLine(r) {
  const hours = torrentHours(r);
  if (r.state === 'checking') return r.checked === null ? h('span', { class: 'fill sifts', 'aria-hidden': 'true' }) : filled(r.checked);   // until its turn comes there is nothing to count
  if (r.part < 100) return filled(r.part, r.error || r.stalled && r.state === 'loading' ? 'stuck' : r.state === 'loading' ? '' : 'waits');
  return hours && hours[0] < hours[1] ? filled(100 * hours[0] / hours[1], r.state === 'stopped' ? 'stuck' : 'done') : null;
}
/** The same in words: what it does, how long for, and how far it is. */
function torrentStands(r) {
  const hours = r.state !== 'checking' && torrentHours(r), owes = hours && hours[0] < hours[1], still = r.state === 'loading' && r.stalled;
  const more = r.error || r.state === 'checking' || owes ? '' : still ? r.active > 0 && t('for_time', { time: sinceThen(r.active) }) : r.eta > 0 && r.state === 'loading' ? ahead(r.eta) : hours ? t('torrents_enough') : r.state === 'sharing' && r.shared > 0 && t('for_time', { time: forLong(r.shared) });
  return { word: r.error ? t('torrents_wrong') : still ? t('torrent_stalled') : of('torrent_states', r.state), more, value: owes ? many('torrents_hours', hours[1], { done: number(hours[0]) }) : r.state === 'checking' ? r.checked !== null && bdi(percent(r.checked)) : r.part < 100 ? bdi(percent(r.part)) : '', says: hours && t('torrents_asks', { site: `\u2068${r.site}\u2069`, asks: many('hours', hours[1]) }) };
}

/** What an error means, and the one step that comes next. Transmission and the trackers say it in English of their own. */
const TORRENT_TROUBLES = [['data', /no data found|set location|no such file|missing|(?:path|file|folder|directory)\b.*not exist/i, 'verify'], ['damaged', /checksum|corrupt|verify local data/i, 'verify'], ['room', /no space left|disk (?:is )?full|not enough space/i, 'room'], ['rights', /permission denied|access is denied|read-only/i, 'start'],
  ['away', /response code (?:404|408|429|5\d\d)|timed? ?out|(?:could not|couldn't|failed to|unable to) (?:connect|resolve)|connection (?:failed|refused|reset)|unreachable|unavailable/i, 'announce'], ['unknown', /unregistered|not registered|unknown torrent|torrent (?:was |is |has been |does )?(?:not found|not exist|deleted|removed)|trumped|nuked/i, 'announce']];
const TORRENT_STEPS = { verify: ['check', 'verify'], announce: ['again', 'announce'], start: ['play', 'start'] };
function torrentTrouble(r) {
  const [kind, , wish] = TORRENT_TROUBLES.find(([, words]) => words.test(r.error)) || ['', null, 'announce'], idle = r.state === 'stopped';
  const step = wish === 'verify' && r.guarded ? 'start' : wish;   // what is guarded is not verified from here
  return { says: kind ? of('torrents_troubles', kind === 'data' && step === 'start' ? 'lost' : kind) : h('bdi', { dir: 'auto' }, r.error), step: step === 'room' ? step : step === 'start' && !idle ? 'announce' : step === 'announce' && idle ? 'start' : step };
}
/** The button for that step. `then` renews the page it stands on. */
function torrentStep(r, then) {
  const { step } = torrentTrouble(r);
  if (step === 'room') return h('a', { class: 'btn small', href: '#/space' }, icon('disk'), t('torrents_free'));
  return button([icon(TORRENT_STEPS[step][0]), t(TORRENT_STEPS[step][1])], async () => { await torrentAct(step, [r]); await then(); }, { class: 'btn small' });
}

/** One of the large readings above: a name, the figure with what belongs beside it, and a line about it. */
const torrentReading = (mark, name, figure, beside, note, more = '') => h('div', { class: more }, h('dt', {}, icon(mark), name), h('dd', {}, h('div', { class: 'tor-fig' }, figure, beside), h('p', {}, note)));
/** The speeds of the last ten minutes, `which` 1 for down and 2 for up. The line runs the way the page is read, breaks off where nobody asked, and is left out where nothing has moved. */
function torrentSpeeds(points, which) {
  if (!points.some(p => p[which] > 0)) return '';
  const most = Math.max(1, ...points.map(p => p[which])), rtl = document.documentElement.dir === 'rtl', runs = [];
  points.forEach((p, i) => { if (!i || points[i - 1][0] - p[0] > 60) runs.push([]); runs.at(-1).push([rtl ? p[0] : 600 - p[0], (35 - 33 * p[which] / most).toFixed(1)]); });
  const box = drawn('svg', { viewBox: '0 0 600 36', preserveAspectRatio: 'none', class: 'tor-line', 'aria-hidden': 'true' }), whole = runs.filter(r => r.length > 1);
  box.append(drawn('path', { class: 'area', d: whole.map(r => `M${r[0][0]} 36L${r.map(p => p.join(' ')).join('L')}L${r.at(-1)[0]} 36Z`).join('') }), drawn('path', { d: whole.map(r => 'M' + r.map(p => p.join(' ')).join('L')).join('') }));
  return box;
}

// ---- what is done with them

/** Does something with torrents, by their hashes: a Transmission that was started again counts its torrents anew. Says what was left alone and why, and gives the number of those it was done with. */
async function torrentAct(what, rows, value, confirm = false) {
  const kept = [];
  let done = 0;
  for (const some of portions(rows, 500)) {
    const send = more => post('torrents', { what, ids: some.map(r => r.hash), value, confirm, ...more });
    let said = await send();
    if (rows.length === 1 && onlyCopy(said.done, said.kept)) {
      if (!await askOnly()) return 0;
      said = await send({ only: true });
    }
    done += said.done;
    kept.push(...said.kept);
  }
  if (kept.length) tell([t('torrents_kept', { count: many('torrents', kept.length) }), gap(), because(kept[0].why, '', 'cannot', 'errors')]);
  else if (what !== 'priority') tell(many('torrents_done', done));
  return done;
}
/** Taking torrents out: only from the list, or with what they brought. With that, and of one whose title nobody knows, nobody can say whether the library has it. */
async function torrentRemove(rows) {
  const unknown = rows.some(r => r.known === false) && h('span', { class: 'sm warn', role: 'status', hidden: true }, t(rows.length === 1 ? 'only_unknown' : 'only_unknown_some')), files = h('input', { type: 'checkbox', class: 'box', onchange: () => { if (unknown) unknown.hidden = !files.checked; } });
  if (!await ask([t('torrent_remove_ask', { count: many('torrents', rows.length) }), rows.length === 1 && h('span', { class: 'name sm dim', dir: 'ltr', css: { display: 'block' } }, plainly(rows[0].name)), h('label', { class: 'check' }, files, h('span', {}, phrase('torrent_remove_files', { size: size(rows.reduce((n, r) => n + r.size, 0)) }))), unknown], t('torrent_remove'), '', true)) return 0;
  return torrentAct('remove', rows, { files: files.checked }, true);
}
/** A dialog with fields. `read` makes of them what is wanted, or nothing when it is not whole. What is on its way when the
 *  dialog is closed is waited for, and how it ended is said. */
function form(title, fields, yes, read) {
  return new Promise(done => {
    let value = null, sent = null;
    const said = h('p', { class: 'answer bad', role: 'alert' });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: async e => {
      e.preventDefault();
      if (sent) return;
      sent = (async () => read(e.target.elements))();
      try { value = await sent; box.close('yes'); }
      catch (error) { if (!(error instanceof Wrong)) throw error; said.className = 'answer bad'; said.textContent = error.message; }
      finally { sent = null; }
    } }, h('h2', {}, title), fields, said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, yes), h('button', { type: 'button', class: 'btn quiet', onclick: () => box.close('') }, t('cancel')))));
    box.addEventListener('close', async () => {
      box.remove();
      try { if (sent) value = await sent; } catch (error) { if (error instanceof Wrong) sorry(error); }
      done(value);
    });
    document.body.append(box);
    box.showModal();
  });
}
const labelsOf = text => text.split(/[,\u060c\uff0c\u3001]/).map(x => x.trim()).filter(Boolean);
/** All of them get the same labels, so nothing is done as long as nobody has written any. */
function torrentLabels(rows) {
  const same = rows.every(r => r.labels.join() === rows[0].labels.join());
  let touched = false;
  return form(t('labels'), [field(t('labels'), { name: 'labels', class: 'ltr', value: same ? rows[0].labels.join(', ') : '', oninput: () => { touched = true; } }, [t('labels_help'), rows.length > 1 && [gap(), t('labels_all')]])], t('save'), f => touched ? labelsOf(f.labels.value) : null);
}
const torrentMove = (rows, folder) => form(t('torrent_move'), [field(t('folder'), { name: 'folder', class: 'ltr', value: folder, required: true }), h('label', { class: 'check' }, h('input', { type: 'checkbox', class: 'box', name: 'data', checked: true }), h('span', {}, t('torrent_move_data')))], t('torrent_move'), f => {
  const folder = f.folder.value.trim();
  if (!/^(\/|[A-Za-z]:[\\/])/.test(folder)) throw new Wrong(of('errors', 'folder'));   // the desk would refuse it too, but with the dialog gone and what was written lost
  return { folder, data: f.data.checked };
});

/** A torrent comes as a link, or as a file that the browser reads. */
async function torrentAdd(folders, given) {
  const read = file => new Promise((done, failed) => { const r = new FileReader(); r.onload = () => done(String(r.result).split(',')[1] || ''); r.onerror = failed; r.readAsDataURL(file); });
  const known = h('datalist', { id: 'folders' }, folders.map(f => h('option', { value: f })));
  const all = await form(t('torrent_add'), [given ? h('p', { class: 'sm dim', dir: 'ltr' }, given.map(f => f.name).join(', ')) : [field(t('torrent_link'), { name: 'link', class: 'ltr', autocomplete: 'off', placeholder: 'magnet:?xt=…' }), field(t('torrent_file'), { name: 'file', type: 'file', class: 'tor-load', accept: '.torrent', multiple: true })],
    field(t('folder'), { name: 'folder', class: 'ltr', list: 'folders', placeholder: t('folder_usual') }), known, field(t('labels'), { name: 'labels', class: 'ltr' }, t('labels_help')), h('label', { class: 'check' }, h('input', { type: 'checkbox', class: 'box', name: 'paused' }), h('span', {}, t('torrent_paused')))], t('torrent_add'), async f => {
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

/** When Transmission is not connected yet. */
const notSet = name => h('div', { class: 'wrap' }, heading(t('torrents')), h('div', { class: 'tor-none' }, h('h2', {}, t('not_connected_yet', { name: titled(name) })), h('p', {}, t('torrents_unset_text')), h('div', { class: 'row' }, h('a', { class: 'btn go', href: '#/app/' + name }, t('connect_it')))));
/** What Transmission does instead of answering, and what can be done about it. */
const torrentSilence = code => { const known = of('torrents_silent', code) !== code; return [of('torrents_silent', known ? code : 'server_said'), of('log_help', known && code !== 'server_said' ? code : 'command_failed').replaceAll('{name}', 'Transmission')]; };
/** Asks it with the address and the key that are kept. The desk leaves one alone for a minute that did not answer, so the list comes back a little later. */
async function torrentKnock() {
  const kept = (await get('settings')).servers.transmission, said = await post('test', { server: 'transmission', url: kept.url, user: kept.user, key: '' });
  tell(said.code === 'ok' ? t('torrents_back') : said.code === 'not_this_server' && said.detail >= 500 ? of('torrents_silent', 'server_said') : of('tests', said.code).replace('{detail}', said.detail));
}
/** What stands on a page when nothing is known at all. One that refuses the login is not asked once more before that is put right. */
function torrentGone(code, note, again) {
  const [what, help] = torrentSilence(code), first = code !== 'key_refused', ways = [button(t('retry'), again, { class: first ? 'btn go' : 'btn quiet' }), h('a', { class: first ? 'btn quiet' : 'btn go', href: '#/app/transmission' }, t('connection'))];
  return h('div', { class: 'tor-none' }, h('h2', {}, sign('ask', 'large'), what), h('p', {}, help, note && [gap(), note]), h('div', { class: 'row' }, first ? ways : ways.reverse()));
}
/** The same while what was read before still stands there. */
const torrentQuiet = (code, at, again) => h('div', { class: 'notice tor-quiet' }, sign('ask'), h('div', {}, h('b', {}, torrentSilence(code)[0]), h('p', { class: 'dim' }, torrentSilence(code)[1], gap(), t('torrents_seen', { at: moment(at) }))), button(t('retry'), again, { class: 'btn small' }));
/** What was said about the last saving goes as soon as something else is written. */
const torrentUnsaid = e => { const said = e.target.form?.querySelector('.answer'); if (said) said.textContent = ''; };
const torrentsUp = () => h('a', { class: 'btn quiet small up show', href: '#/torrents' }, icon('back'), t('torrents'));
/** A page of one torrent, or of the settings, that could not be read. */
function torrentUnread(mine, error, title = t('torrents')) {
  if (error.code === 'setup') { put(mine, notSet('transmission')); return; }
  if (!(error instanceof Wrong) || error.code !== 'gone' && of('torrents_silent', error.code) === error.code) throw error;
  put(mine, h('div', { class: 'wrap tors' }, torrentsUp(), heading(title), error.code !== 'gone' ? torrentGone(error.code, '', show) : h('div', { class: 'tor-none' }, h('h2', {}, t('torrents_gone')), h('p', {}, t('torrents_gone_text')), h('div', { class: 'row' }, h('a', { class: 'btn', href: '#/torrents' }, t('torrents_all'))))));
}

/** New contents for a box, but only when they say something else than before: the page looks every few seconds, and whoever is about to press something is not to lose it. */
const torrentSaid = new WeakMap();
function drawnAnew(box, says, parts) {
  const key = JSON.stringify(says);
  if (torrentSaid.get(box) === key) return;
  torrentSaid.set(box, key);
  swap(box, parts());
}
const NEEDY = 4;   // of those with an error so many stand above the list

async function torrentsPage(mine, id, tab) {
  if (id === 'settings') return torrentSettings(mine);
  if (id) return torrentPage(mine, id, tab);
  let data = null, live = flow.last && Date.now() - flow.last.at < 60000 ? flow.last.live : {}, quiet = '', needy = [], asks = 0, stood = false, due = false, shown = new Map();   // quiet: why Transmission said nothing at the last beat
  const chosen = new Map(), top = h('div'), said = h('div'), readings = h('dl', { class: 'tor-read' }), tabs = h('div', { class: 'tabs in', role: 'group', 'aria-label': t('torrent_state') }), which = h('div', { class: 'which', role: 'group', 'aria-label': t('which_section') }), picks = h('div', { class: 'tor-picks' }), need = h('div'), heads = h('div', { class: 'tor-heads', role: 'group', 'aria-label': t('torrent_sort') }),
    list = h('ul', { class: 'tor', 'aria-label': t('torrents') }), none = h('div'), foot = h('div', { class: 'tor-foot' }), bar = h('div');
  const reading = () => !data || !data.taken && !data.silent, gone = () => !!data?.silent && !data.taken, narrow = () => !!(flow.words || flow.site || flow.label);
  const line = r => ({ ...r, ...live.rows?.get(r.hash) });
  const change = what => async value => { Object.assign(flow, { [what]: value, start: 0 }); await read(); };
  const order = async by => { Object.assign(flow, { back: flow.sort === by ? 1 - flow.back : FIRST_UP.includes(by) ? 0 : 1, sort: by, start: 0 }); await read(); };
  const words = h('input', { type: 'search', class: 'inp small', placeholder: t('torrents_search'), 'aria-label': t('torrents_search'), value: flow.words, oninput: () => { clearTimeout(words.wait); words.wait = setTimeout(async () => { if (mine !== turn) return; try { await change('words')(words.value); } catch (error) { if (!(error instanceof Wrong)) throw error; tell(error.message); } }, 350); } });
  const showAll = () => button(t('torrents_all'), async () => { Object.assign(flow, { section: '', state: 'all', site: '', label: '', words: '', start: 0 }); words.value = ''; await read(); });
  const adding = async given => { if (await torrentAdd(data?.folders || [], given)) await read(); };

  const drawTop = () => {
    const silent = data && (data.silent || quiet);
    drawnAnew(top, [live.slow, gone()], () => heading(t('torrents'), t('torrents_text'), !gone() && h('div', { class: 'row tor-top' }, h('button', { type: 'button', class: 'btn quiet', 'aria-pressed': String(!!live.slow), title: t('slow_help'), onclick: doing(async () => { await post('torrent-settings', { values: { 'alt-speed-enabled': !live.slow } }); await pulse(); }) }, icon('slow'), h('span', {}, t(live.slow ? 'slow_on' : 'slow_off'))),
      h('a', { class: 'btn quiet', href: '#/torrents/settings', title: t('torrent_settings') }, icon('gear'), h('span', {}, t('settings'))), button([icon('plus'), t('torrent_add')], () => adding(), { class: 'btn go' }))));
    drawnAnew(said, [silent, gone(), data?.taken], () => silent && !gone() && torrentQuiet(silent, data.taken, torrentKnock));
  };
  const drawReadings = () => {
    const off = !!data && !!(data.silent || quiet), known = off || 'down' in live, points = live.line || [], rough = () => h('div', { class: 'tor-rough', 'aria-hidden': 'true' }, h('span', { class: 'bone', css: { '--v': 46 } }), h('span', { class: 'bone', css: { '--v': 72 } }));
    const past = which => { const most = Math.max(...points.map(p => p[which])), time = forLong(points[0][0]); return most > 0 ? t('torrents_last', { time, most: `\u2068${paced(most).join(' ')}\u2069` }) : t('torrents_last_none', { time }); };
    const pace = (mark, name, which, value) => off ? torrentReading(mark, name, h('span', { class: 'dim' }, '–'), '', '') : known ? torrentReading(mark, name, speeding(value, 'free'), torrentSpeeds(points, which), points.length > 1 && past(which)) : h('div', {}, h('dt', {}, icon(mark), name), h('dd', {}, rough()));
    const left = (live.free || 0) - (data?.to_come || 0), room = h('div', { class: left < 0 ? 'low' : '' }, h('dt', {}, icon('disk'), t('torrents_room')), h('dd', {}, !known || reading() ? rough() : [h('div', { class: 'tor-fig' }, live.free && !off ? sized(live.free, 'free') : h('span', { class: 'dim' }, '–')), h('p', {}, off ? '' : !live.free ? t('torrents_room_unknown') : !data.to_come ? t('torrents_room_calm') : sentence(left < 0 ? 'torrents_room_short' : 'torrents_room_left', { size: measured(Math.abs(left)).join(' ') }))]));
    readings.hidden = gone();
    swap(readings, pace('fall', t('torrents_coming'), 1, live.down), pace('up', t('torrents_going'), 2, live.up), room);
  };
  const drawSieve = () => {
    tabs.hidden = picks.parentNode.hidden = gone() || !!data?.taken && !data.states.all;
    const kinds = Object.entries(data?.sections || {}).filter(([s, n]) => n > 0 || (s || '-') === flow.section).map(([s, n]) => [s || '-', n]), names = { '-': t('unsorted') };
    which.hidden = gone() || reading() || kinds.length < 2 && !flow.section;
    drawnAnew(which, [kinds, flow.section], () => [['', kinds.reduce((n, k) => n + k[1], 0)], ...Object.keys(SECTIONS).concat('-').flatMap(s => kinds.filter(k => k[0] === s))].map(([s, n]) => h('button', { type: 'button', 'aria-pressed': String(flow.section === s), title: s === '-' && t('unsorted_help'), onclick: doing(() => change('section')(s)) }, !s ? t('tab_all') : names[s] || of('sections', s), h('span', { class: 'n' }, number(n)))));
    drawnAnew(tabs, [reading(), data?.states, flow.state], () => STATES.filter(s => reading() || data.states[s] || s === 'all' || s === flow.state).map(s => h('button', { type: 'button', 'aria-pressed': String(flow.state === s), onclick: doing(() => change('state')(s)) }, of('torrent_filters', s), !reading() && h('span', { class: s === 'trouble' && data.states[s] ? 'n bad' : 'n' }, number(data.states[s] || 0)))));
    const site = ([s, n]) => h('option', { value: s || '-', selected: flow.site === (s || '-') }, `${s || t('source_unknown')} (${number(n)})`), sites = data?.sites || [], held = sites.filter(s => s[2]), open = sites.filter(s => !s[2]);
    const from = () => h('select', { class: 'inp small', name: 'site', 'aria-label': t('torrent_site'), onchange: e => change('site')(e.target.value) }, h('option', { value: '' }, t('all_sources')), held.length && open.length ? [h('optgroup', { label: t('guard') }, held.map(site)), h('optgroup', { label: t('torrents_open') }, open.map(site))] : sites.map(site));
    drawnAnew(picks, [reading(), data?.sites, data?.labels, flow.site, flow.label, flow.sort, flow.back], () => [opens(from()), (reading() || data.labels.length > 0) && opens(select('label', flow.label, [['', t('all_labels')], ...(data?.labels || []).map(([l, n]) => [l, `${l} (${number(n)})`])], change('label'))),
      h('div', { class: 'tor-order' }, opens(select('sort', flow.sort, SORTS.map(s => [s, t('torrents_by', { what: of('torrent_sorts', s) })]), change('sort'))), h('button', { type: 'button', class: 'sq', title: t('turn_round'), 'aria-label': t('turn_round'), onclick: doing(() => change('back')(1 - flow.back)) }, icon(flow.back ? 'falls' : 'rises')))]);
  };

  const about = (r, more) => h('div', { class: 'tor-who' }, h('a', { class: 'tor-name', href: '#/torrents/' + r.id, title: plainly(r.name) }, torrentTitle(r)), h('div', { class: 'tor-of' }, threatMark(r.threat), torrentSite(r), r.labels.map(torrentLabel), more));
  const row = r => {
    const { word, more, value, says } = torrentStands(r), idle = r.state === 'stopped', calm = r.state === 'sharing' && !r.down && !r.up && !r.error;
    return h('li', { 'data-row': r.id }, h('label', { class: 'tor-box' }, h('input', { type: 'checkbox', class: 'box', 'aria-label': plainly(r.name), checked: chosen.has(r.hash), onchange: e => { if (e.target.checked) chosen.set(r.hash, r); else chosen.delete(r.hash); drawHeads(); drawBar(); } })),
      about(r, [flow.sort === 'added' && r.added > 0 && h('span', { class: 'faint' }, moment(r.added)), flow.sort === 'queue' && h('span', { class: 'faint' }, t('torrents_turn', { number: number(r.queue + 1) })), r.error && h('p', { class: 'tor-why' }, torrentTrouble(r).says)]),
      h('div', { class: 'tor-far', title: says }, h('div', {}, torrentMark(r), h('b', {}, word), more && h('span', {}, more), value && h('span', { class: 'n' }, value)), torrentLine(r), r.error && torrentStep(r, () => read([r]))),
      h('div', { class: 'tor-rate' }, r.down > 0 && h('span', {}, icon('fall'), speeding(r.down)), r.up > 0 && h('span', {}, icon('up'), speeding(r.up)), calm && r.active > 0 && h('span', { class: 'still' }, h('span', {}, t('torrents_still')), ' ', h('span', {}, t('for_time', { time: sinceThen(r.active) })))),
      h('div', { class: 'tor-size' }, sized(r.size), r.state !== 'waits' && h('span', {}, t('torrent_ratio', { ratio: digits(Number(r.ratio), 2) }))),
      r.guarded && !idle ? h('span') : h('button', { type: 'button', class: 'sq', title: t(idle ? 'start' : 'pause'), 'aria-label': t(idle ? 'start' : 'pause'), onclick: doing(async () => { await torrentAct(idle ? 'start' : 'stop', [r]); await read([r]); }) }, icon(idle ? 'play' : 'pause')));
  };
  /** What a row says. One that says the same as before stays as it is, and with it whoever is about to press something there. */
  const says = r => JSON.stringify([r.id, r.name, r.threat, r.state, r.part, r.checked, r.stalled, r.error, r.guarded, r.private, r.site, r.labels, r.folder, r.size, r.asks, paced(r.down), paced(r.up), Number(r.ratio).toFixed(2), Math.floor(r.shared / 3600), r.eta > 0 && Math.round(r.eta / 60), r.active > 0 && !r.down && !r.up && sinceThen(r.active), flow.sort === 'added' && r.added, flow.sort === 'queue' && r.queue]);
  const drawRows = rows => {
    const now = new Map(rows.map(r => { const key = says(r), had = shown.get(r.hash); return [r.hash, had?.key === key ? had : { key, li: row(r) }]; })), next = [...now.values()].map(x => x.li), old = [...shown.values()];
    const same = shown.size === now.size && [...now.keys()].every((hash, i) => list.children[i] === shown.get(hash)?.li), other = same ? next.flatMap((li, i) => li === old[i].li ? [] : [[old[i].li, li]]) : [];
    if (!same || other.some(([was]) => was.contains(document.activeElement))) swap(list, next); else for (const [was, li] of other) was.replaceWith(li);
    shown = now;
    for (const [hash, { li }] of shown) li.querySelector('.box').checked = chosen.has(hash);
  };
  /** The first of those with an error stand above the list, as long as nobody has narrowed it. */
  const above = () => needy.map(line).filter(r => r.error);
  const listed = () => { const over = new Set(above().map(r => r.hash)); return data.rows.filter(r => !over.has(r.hash)).map(line); };
  const drawNeed = () => {
    const rows = above(), all = data?.states?.trouble || 0;
    drawnAnew(need, [rows.map(says), all], () => rows.length > 0 && h('section', { class: 'tor-need' }, h('h2', {}, t('torrents_need'), h('span', { class: 'n' }, number(all))), h('ul', {}, rows.map(r => h('li', { 'data-row': 'need' + r.id }, sign('no'), about(r, h('p', { class: 'tor-why', title: r.error }, torrentTrouble(r).says)), torrentStep(r, () => read([r]))))),
      all > rows.length && button(t('torrents_need_all', { count: number(all) }), () => change('state')('trouble'), { class: 'btn small quiet' })));
  };
  const drawHeads = () => {
    const rows = reading() ? [] : listed(), ticked = rows.length > 0 && rows.every(r => chosen.has(r.hash)), all = h('input', { type: 'checkbox', class: 'box', 'aria-label': t('choose_page'), title: t('choose_page'), checked: ticked, onchange: e => { for (const r of listed()) if (e.target.checked) chosen.set(r.hash, r); else chosen.delete(r.hash); draw(); } });
    all.indeterminate = chosen.size > 0 && !ticked;
    heads.hidden = !reading() && !rows.length;
    drawnAnew(heads, [rows.map(r => r.hash), ticked, chosen.size > 0, flow.sort, flow.back], () => [h('label', { class: 'tor-box' }, all), TORRENT_COLUMNS.map(names => h('div', {}, names.map(s => h('button', { type: 'button', 'aria-pressed': String(flow.sort === s), 'aria-label': of('torrent_sorts', s), title: t('torrents_by_help'), onclick: doing(() => order(s)) }, of('torrents_heads', s), flow.sort === s && icon(flow.back ? 'fall' : 'up'))))), h('span')]);
  };
  const drawBar = () => {
    const rows = [...chosen.values()], own = rows.filter(r => r.guarded), some = own.length < rows.length, act = (what, mark, name) => button([icon(mark), name], async () => { await torrentAct(what, rows); await read(rows); }, { class: 'btn small quiet' });
    const at = bar.querySelector('.tor-acts')?.scrollLeft;
    drawnAnew(bar, rows.map(says), () => rows.length > 0 && h('div', { class: 'bulk tor-bulk', role: 'region', 'aria-label': t('chosen') }, h('div', {}, h('b', {}, many('torrents_chosen', rows.length)), t('comma'), size(rows.reduce((n, r) => n + r.size, 0)), own.length > 0 && h('small', {}, icon('shield'), many(some ? 'torrents_chosen_kept' : 'torrents_chosen_all', own.length))),
      h('div', { class: 'tor-acts' }, act('start', 'play', t('start')), some && act('stop', 'pause', t('pause')), some && act('verify', 'check', t('verify')), act('announce', 'again', t('announce')), act('top', 'rises', t('to_top')), button([icon('tag'), t('labels')], async () => { const labels = await torrentLabels(rows); if (labels) { await torrentAct('labels', rows, labels); await read(rows); } }, { class: 'btn small quiet' }),
        some && button([icon('move'), t('torrent_move')], async () => { const to = await torrentMove(rows, rows[0].folder); if (to) { await torrentAct('move', rows, to); await read(rows); } }, { class: 'btn small quiet' }), some && button([icon('bin'), t('torrent_remove')], async () => { if (await torrentRemove(rows.filter(r => !r.guarded))) { chosen.clear(); await read(); } }, { class: 'btn small quiet bad' })),
      h('button', { type: 'button', class: 'sq', title: t('choose_none'), 'aria-label': t('choose_none'), onclick: () => { const last = list.querySelector('.box:checked'); chosen.clear(); draw(); last?.focus({ preventScroll: true }); } }, icon('cross'))));
    if (at && rows.length) bar.querySelector('.tor-acts').scrollLeft = at;   // on a phone it is moved to the side
  };
  /** What stands there when the list is empty: it is still being read, nothing answers, nothing fits, or there is nothing yet. */
  const drawNone = () => {
    const block = (title, text, ...more) => h('div', { class: 'tor-none' }, h('h2', {}, title), h('p', {}, text), h('div', { class: 'row' }, more));
    if (reading()) { drawnAnew(none, 'reading', () => [h('ul', { class: 'tor tor-bones', 'aria-hidden': 'true' }, [58, 71, 46, 64, 52, 69, 43].map(v => h('li', {}, h('span'), h('div', {}, h('span', { class: 'bone', css: { '--v': v } }), h('span', { class: 'bone', css: { '--v': v / 2 } })), h('div', {}, h('span', { class: 'bone', css: { '--v': 70 } }), h('span', { class: 'bone' })), h('div', {}, h('span', { class: 'bone' })), h('div', {}, h('span', { class: 'bone' })), h('span')))), h('p', { class: 'dim', role: 'status' }, t('torrents_reading'))]); return; }
    const all = data.states.all, named = flow.words && flow.state === 'all' && !flow.site && !flow.label;
    drawnAnew(none, [gone() && data.silent, !data.rows.length, all, flow.state, flow.words, narrow(), flow.section], () => gone() ? torrentGone(data.silent, t('torrents_asked_again'), torrentKnock)
      : data.rows.length ? '' : !all && !narrow() && !flow.section ? block(t('torrents_empty'), t('torrents_empty_text'), button([icon('plus'), t('torrent_add')], () => adding(), { class: 'btn' })) : flow.state === 'trouble' && !narrow() ? calm(t('torrents_fine'), t('torrents_fine_text'), showAll())
        : block(t(narrow() || !all ? 'torrents_none' : 'torrents_none_state'), named ? sentence('torrents_none_words', { words: flow.words }) : t(narrow() || !all ? 'torrents_none_text' : 'torrents_none_state_text'), showAll()));
  };
  const draw = () => {
    drawNeed(); drawHeads(); drawNone();
    drawRows(reading() ? [] : listed());
    list.hidden = !shown.size;
    const from = data ? data.start + 1 : 0, to = data ? data.start + data.rows.length : 0, turned = by => async () => { flow.start = Math.max(0, flow.start + by); await read(); window.scrollTo(0, 0); };
    drawnAnew(foot, [reading(), gone(), data?.count, data?.size, data?.veiled, counts.hidden, from, to, shown.size], () => !reading() && !gone() && [data.count > 0 && h('span', { class: 'n' }, data.count > data.rows.length ? t('from_to', { from: number(from), to: number(to), all: number(data.count) }) : many('torrents', data.count), t('comma'), size(data.size)), data.veiled > 0 && [h('span', { class: 'faint' }, many('veiled', data.veiled)), offLine(counts.hidden, true)], h('span', { class: 'row' }, shown.size > 0 && button(t('choose_page'), async () => { for (const r of listed()) chosen.set(r.hash, r); draw(); }, { class: 'btn small quiet tor-mid' }),
      data.start > 0 && button(t('before_these'), turned(-100), { class: 'btn small' }), to < data.count && button(t('after_these'), turned(100), { class: 'btn small' }))]);
    drawBar();
  };
  const drawAll = () => { drawTop(); drawReadings(); drawSieve(); draw(); };
  const stand = () => put(mine, h('div', { class: 'wrap tors' }, top, said, readings, which, tabs, h('div', { class: 'tor-sieve' }, seek(words), picks), need, heads, list, none, foot), bar);

  /** The list anew. What is known of the rows from the last beat is younger than it, but for those that were just `changed`. */
  const read = async (changed = []) => {
    const n = ++asks;
    due = true;
    if (live.rows) live = { ...live, rows: new Map([...live.rows].filter(([hash]) => !changed.some(r => r.hash === hash))) };
    if (flow.section in SECTIONS && !shownSections().includes(flow.section)) flow.section = '';   // it was switched off since
    const now = await get('torrents', { section: flow.section, state: flow.state, site: flow.site, label: flow.label, words: flow.words, sort: flow.sort, back: flow.back, start: flow.start });
    if (mine !== turn || n !== asks) return;   // somebody has asked for something else meanwhile
    if (!now.set) { data = now; put(mine, notSet('transmission')); return; }
    if (now.taken && !now.silent) {   // what the list is narrowed to can be gone by now, and nobody could choose it away
      const lost = [flow.site && !now.sites.some(([s]) => (s || '-') === flow.site) && 'site', flow.label && !now.labels.some(([l]) => l === flow.label) && 'label'].filter(Boolean);
      for (const what of lost) flow[what] = '';
      if (lost.length) { await read(changed); return; }
      flow.start = now.start;
    }
    let bad = [];
    if (now.states.trouble && flow.state === 'all' && !narrow() && !now.start) {
      bad = now.rows.filter(r => r.error);
      if (bad.length < Math.min(NEEDY, now.states.trouble)) bad = (await get('torrents', { section: flow.section, state: 'trouble', sort: flow.sort, back: flow.back })).rows || [];
      if (mine !== turn || n !== asks) return;
    }
    data = now; needy = bad.slice(0, NEEDY); due = false;
    for (const r of data.rows) if (chosen.has(r.hash)) chosen.set(r.hash, r);
    if (!stood) { stood = true; stand(); }
    drawAll();
  };
  /** What moves is asked for often, and only for the rows that are out; the whole list seldom. */
  const pulse = async () => {
    if (!data?.set) return;
    const n = asks;
    let now;
    try { now = await get('pulse', { ids: [...new Set([...needy, ...data.rows].map(r => r.id))].slice(0, 100).join() }); } catch (error) {   // the list of the last reading stays
      if (!(error instanceof Wrong)) throw error;
      if (mine === turn && error.code) { quiet = error.code; drawTop(); drawReadings(); if (gone()) await read(); }
      return;
    }
    if (mine !== turn) return;
    quiet = '';
    if (now.busy) { if (!data.taken) await read(); return; }   // it is at a question of the desk that takes long, so what was known stays
    live = { ...now, rows: n === asks ? new Map(now.rows.map(r => [r.hash, r])) : live.rows };
    flow.last = { at: Date.now(), live: { ...live, rows: undefined } };
    if (!data.taken || data.silent) { await read(); return; }   // the list is there by now, or it answers again
    drawTop(); drawReadings(); draw();
  };

  const slow = setTimeout(() => { if (mine === turn && !stood) { stood = true; stand(); drawAll(); } }, 200);   // the page stands before the first answer when that takes its time
  try { await read(); } finally { clearTimeout(slow); }
  if (mine !== turn || !data?.set) return;
  const over = e => { if ([...e.dataTransfer.types].includes('Files')) e.preventDefault(); };
  const fall = async e => { const files = [...e.dataTransfer.files].filter(f => f.name.toLowerCase().endsWith('.torrent')); if (!files.length) return; e.preventDefault(); await adding(files); };
  for (const [what, does] of [['dragover', over], ['drop', fall]]) page.addEventListener(what, does, { signal: leaving.signal });
  await pulse();
  let beats = 0;
  every(5, mine, async () => { beats += 1; await (beats % 12 && !due ? pulse() : read()); });
}

// ---- one torrent

async function torrentPage(mine, id, tab = 'files') {
  let r, open = tab, read = 0, lost = false;
  const said = h('div'), top = h('div'), tabs = h('div', { class: 'tabs in' }), box = h('div', { class: 'tor-box2' });
  const again = async anew => {
    if (lost) return;
    let now;
    try { now = await get('torrent', { id }); } catch (error) {
      if (mine === turn && error.code === 'gone') { lost = true; torrentUnread(mine, error); return; }
      if (mine === turn && error.code && of('torrents_silent', error.code) !== error.code) drawnAnew(said, error.code, () => torrentQuiet(error.code, read, () => again(true)));
      throw error;
    }
    if (mine !== turn || lost) return;
    read = Date.now() / 1000;
    drawnAnew(said, '', () => '');
    if (anew || JSON.stringify(now) !== JSON.stringify(r)) { r = now; draw(); }
  };
  const act = (what, value) => async () => { await torrentAct(what, [r], value); await again(true); };
  const atOnce = what => what({ preventDefault() {}, currentTarget: page });   // for a list or a tick, which are no buttons that could turn a ring
  const files = () => {
    const set = (rows, what) => async () => { await torrentAct('files', [r], { [what]: rows.map(f => f.n) }); await again(true); };
    const all = r.file_rows, wish = f => !f.wanted ? 'unwanted' : f.priority > 0 ? 'high' : f.priority < 0 ? 'low' : 'normal', own = r.name + '/', inside = all.every(f => f.name.startsWith(own));
    return [h('ul', { class: 'tor-files' }, all.slice(0, 400).map(f => {
      const name = inside ? f.name.slice(own.length) : f.name, cut = name.lastIndexOf('/') + 1, part = f.size ? Math.floor(100 * f.have / f.size) : 100, apart = threatFile(r.threats, name);
      return h('li', { 'data-row': 'f' + f.n, class: f.wanted ? '' : 'not' }, h('div', { class: 'tor-file', title: plainly(f.name) }, apart !== name ? apart : [cut > 0 && h('span', { class: 'faint' }, latin(name.slice(0, cut))), latin(name.slice(cut))]), h('div', { class: 'tor-part' }, part < 100 && f.wanted && filled(part, r.state === 'loading' ? '' : 'waits'), h('span', { class: 'n' }, part >= 100 ? sign('ok', 'small', t('fact_done')) : bdi(percent(part)))), sized(f.size),
        r.guarded ? h('span', { class: 'dim' }, of('file_wish', wish(f))) : opens(select('wish', wish(f), ['high', 'normal', 'low', 'unwanted'].map(w => [w, of('file_wish', w)]), w => atOnce(doing(set([f], w))))));
    })), all.length > 400 && h('p', { class: 'sm dim' }, t('first_only', { count: 400 }))];
  };
  const table = (heads, rows) => h('div', { class: 'scroll' }, h('table', { class: 'cmp runs tor-table' }, h('thead', {}, h('tr', {}, heads.map(x => h('th', { scope: 'col' }, x)))), h('tbody', {}, rows.map(row => h('tr', {}, row.map((x, i) => h('td', { 'data-name': heads[i] }, x)))))));   // on a phone each value stands beside its name
  const sources = () => table([t('fact_source'), t('seeds'), t('leeches'), t('last_answer'), t('next_question')], r.tracker_rows.map(x => [torrentSite({ ...r, site: x.site }), x.seeds < 0 ? '–' : number(x.seeds), x.leeches < 0 ? '–' : number(x.leeches),
    h('div', { class: 'tor-said' }, x.last > 0 && sign(x.ok ? 'ok' : 'ask', 'small'), h('span', { class: x.ok ? '' : 'warn' }, x.last ? moment(x.last) : '–', x.said ? [t('comma'), h('bdi', {}, x.said)] : '')), x.next ? moment(x.next) : '–']));
  const peers = () => r.peer_rows.length ? table([t('client'), t('part_there'), t('torrents_coming'), t('torrents_going'), t('flags')], r.peer_rows.map(p => [latin(p.client), bdi(percent(p.part)), p.down ? speed(p.down) : '–', p.up ? speed(p.up) : '–', latin(p.flags)])) : h('p', { class: 'dim empty' }, t('no_peers'));
  const limits = () => {
    const l = r.limits, said = h('p', { class: 'answer', role: 'status' }), n = (name, value, unit) => torrentSetting(t('limit_' + name), h('input', { class: 'inp n', name, type: 'number', min: 0, step: name === 'ratio' ? 'any' : '1', value: value ?? '', placeholder: '–' }), unit && of('units', unit));
    return h('form', { class: 'form tor-form', oninput: torrentUnsaid, onsubmit: doing(async () => { const f = box.querySelector('form').elements, v = name => f[name].value === '' ? null : Number(f[name].value); const value = { down: v('down'), ...(r.guarded ? {} : { up: v('up') }), ratio: f.endless.checked ? 'none' : v('ratio'), idle: v('idle'), peers: v('peers') || undefined }; const labels = labelsOf(f.labels.value); if (labels.join() !== r.labels.join()) await torrentAct('labels', [r], labels); const done = await torrentAct('limits', [r], value); if (!done) box.replaceChildren(); await again(true); if (!done) return; said.className = 'answer good'; said.textContent = t('saved'); }, said) },
      h('p', { class: 'dim sm' }, t('torrents_limits_text')), n('down', l.down, 'speed'), !r.guarded && n('up', l.up, 'speed'), n('ratio', l.ratio === 'none' ? null : l.ratio), tick(t('limit_endless'), { name: 'endless', checked: l.ratio === 'none' }), n('idle', l.idle, 'minutes'), n('peers', l.peers), h('div', { class: 'tor-wide' }, field(t('labels'), { name: 'labels', class: 'ltr', value: r.labels.join(', ') }, t('labels_help'))), h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('save'))), said);
  };
  const TABS_OF = { files: [t('files'), files, r => r.file_rows.length], sources: [t('sources'), sources, r => r.tracker_rows.length], peers: [t('peers'), peers, r => r.peer_rows.length], limits: [t('limits'), limits, () => ''] };
  const draw = () => {
    const facts = [], leads = (what, other) => ({ class: (trouble ? trouble.step === what : other) ? 'btn go' : 'btn' }), fact = (name, value) => value && facts.push(h('div', {}, h('dt', {}, name), h('dd', {}, value))), { word, more, value, says } = torrentStands(r), hours = torrentHours(r), still = r.state === 'stopped', trouble = r.error && torrentTrouble(r), whole = r.part >= 100 && !more && r.done > 0;
    fact(t('row_size'), hours && size(r.size));
    fact(t('fact_added'), r.added > 0 && moment(r.added)); fact(t('fact_done'), r.done > 0 && !whole && moment(r.done)); fact(t('fact_shared'), r.secs.sharing > 0 && !hours && (r.error || r.state !== 'sharing') && forLong(r.secs.sharing));
    fact(t('fact_source'), r.comment_page && h('a', { class: 'link', href: r.comment_page, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, t('its_page')));
    fact(t('fact_corrupt'), r.corrupt > 0 && size(r.corrupt)); fact(t('fact_folder'), h('span', { class: 'ltr wraps' }, r.folder));
    const fast = r.down > 0 || r.part < 100, pace = n => n > 0 ? speeding(n, 'free') : h('span', { class: 'dim' }, '–');
    const first = () => h('div', { class: 'tor-first' }, h('span', {}, t('torrent_priority')), opens(select('priority', r.priority, [[1, of('file_wish', 'high')], [0, of('file_wish', 'normal')], [-1, of('file_wish', 'low')]], v => atOnce(doing(act('priority', Number(v)))))));
    swap(top, h('div', { class: 'head tor-head' }, h('div', {}, h('h1', { title: plainly(r.name) }, torrentTitle(r)), h('div', { class: 'tor-of' }, torrentSite(r), r.labels.map(torrentLabel)))), threatsHere(r.threats),
      trouble && h('div', { class: 'tor-need one' }, h('ul', {}, h('li', {}, sign('no'), h('div', {}, h('p', { class: 'tor-why' }, trouble.says), typeof trouble.says === 'string' && h('p', { class: 'faint sm' }, h('bdi', { dir: 'auto' }, r.error))), trouble.step === 'room' && torrentStep(r)))),
      h('dl', { class: 'tor-read four' }, h('div', {}, h('dt', {}, t('fact_state')), h('dd', {}, h('div', { class: 'tor-fig words' }, torrentMark(r, 'large'), h('b', {}, word)), r.part < 100 || r.state === 'checking' ? torrentLine(r) : '', h('p', {}, (r.part < 100 || r.state === 'checking' && r.checked !== null) && [bdi(percent(r.state === 'checking' ? r.checked ?? r.part : r.part)), (more || whole) && t('comma')], more || (whole && t('torrents_whole', { at: moment(r.done) }))))),
        torrentReading(fast ? 'fall' : 'up', t(fast ? 'torrents_coming' : 'torrents_going'), pace(fast ? r.down : r.up), '', fast && r.up > 0 ? phrase('torrents_going_at', { speed: speed(r.up) }) : r.active > 0 && !r.down && !r.up && t('torrents_moved', { at: moment(r.active) })),
        torrentReading('flow', t('fact_ratio'), h('span', { class: 'q free' }, digits(Number(r.ratio), 2)), '', phrase('given', { size: size(r.uploaded) })),
        hours ? h('div', { title: says }, h('dt', {}, icon('clock'), t('torrents_share_hours')), h('dd', {}, h('div', { class: 'tor-fig' }, h('span', { class: 'q free' }, number(hours[0])), h('small', {}, many('torrents_of', hours[1]))), hours[0] < hours[1] && torrentLine(r), h('p', {}, hours[0] < hours[1] ? t('torrents_owed', { time: many('hours', hours[1] - hours[0]) }) : t('torrents_enough'))))
          : torrentReading('disk', t('row_size'), sized(r.size, 'free'), '', r.left > 0 ? phrase('still_to_come', { size: size(r.left) }) : '')),
      h('div', { class: 'tor-does' }, (still || !r.guarded) && button([icon(still ? 'play' : 'pause'), t(still ? 'start' : 'pause')], act(still ? 'start' : 'stop'), leads('start', still && !trouble)), r.state === 'waits' && button([icon('play'), t('start_now')], act('start_now'), { class: 'btn go' }), !r.guarded && button([icon('check'), t('verify')], act('verify'), leads('verify')), button([icon('again'), t('announce')], act('announce'), leads('announce')),
        !r.guarded && button([icon('move'), t('torrent_move')], async () => { const to = await torrentMove([r], r.folder); if (to) await act('move', to)(); }, { class: 'btn quiet' }), !(r.left > 0) && first(), !r.guarded && button([icon('bin'), t('torrent_remove')], async () => { if (await torrentRemove([r])) go('#/torrents'); }, { class: 'btn away' })),
      r.left > 0 && h('div', { class: 'tor-turn' }, first(), h('div', { class: 'row' }, [['top', 'to_top'], ['up', 'up'], ['down', 'down_one']].map(([what, name]) => button(t(name), act(what), { class: 'btn small quiet' }))), h('label', { class: 'tor-tick' }, h('input', { type: 'checkbox', class: 'box', checked: r.in_order, onchange: e => atOnce(doing(act('in_order', e.target.checked))) }), h('span', {}, t('in_order')))),
      r.guarded && h('p', { class: 'tor-guard' }, icon('shield'), h('span', {}, t('guarded_text', { site: `\u2068${r.site}\u2069` }))), h('dl', { class: 'facts across' }, facts));
    swap(tabs, Object.entries(TABS_OF).map(([name, [text, , count]]) => h('a', { href: `#/torrents/${id}/${name}`, 'aria-current': name === open && 'page', onclick: e => { e.preventDefault(); open = name; history.replaceState(null, '', `#/torrents/${id}/${name}`); draw(); } }, text, h('span', { class: 'n' }, number(count(r))))));
    if (open !== 'limits' || !box.querySelector('form')) swap(box, (TABS_OF[open] || TABS_OF.files)[1]());   // where somebody types, nothing moves
  };
  try { r = await get('torrent', { id }); } catch (error) { torrentUnread(mine, error); return; }
  read = Date.now() / 1000;
  put(mine, h('div', { class: 'wrap tors' }, torrentsUp(), said, top, tabs, box));
  if (mine !== turn) return;
  draw();
  renewing(mine, () => again());
  every(6, mine, () => again());
}

// ---- the settings of Transmission

/** One line of a form: what it is, and the field for it with its unit at the end. */
const torrentSetting = (name, input, unit, help) => h('label', { class: 'tor-set' }, h('span', {}, h('b', {}, name), help && h('span', { class: 'help' }, help)), h('span', { class: 'tor-ctl' }, input, h('span', {}, unit || '')));

async function torrentSettings(mine) {
  let data;
  try { data = await get('torrent-settings'); } catch (error) { torrentUnread(mine, error, t('torrent_settings')); return; }
  if (mine !== turn) return;
  if (!data.set) { put(mine, notSet('transmission')); return; }
  const minutes = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`, DAYS = [1, 2, 4, 8, 16, 32, 64];
  const input = f => {
    const name = of('torrent_fields', f.id), unit = f.unit ? of('units', f.unit) : '';
    if (f.kind === 'switch') return tick(name, { name: f.id, checked: f.value });
    if (f.kind === 'choice') return torrentSetting(name, opens(h('select', { class: 'inp', name: f.id }, f.of.map(v => h('option', { value: v, selected: v === f.value }, of('torrent_choices', v))))));
    if (f.kind === 'time') return torrentSetting(name, h('input', { class: 'inp n', name: f.id, type: 'time', value: minutes(f.value) }));
    if (f.kind === 'days') return h('fieldset', { name: f.id }, h('legend', {}, name), h('div', { class: 'days7' }, weekFrom().map(i => h('label', {}, h('input', { type: 'checkbox', name: f.id + i, checked: !!(f.value & DAYS[i]) }), h('span', {}, of('weekdays_short', String(i)))))));
    if (f.kind === 'number') return torrentSetting(name, h('input', { class: 'inp n', name: f.id, type: 'number', value: f.value, min: f.least, max: f.most, step: f.unit === 'ratio' ? 'any' : '1' }), unit);
    return h('div', { class: 'tor-wide' }, field(name, { name: f.id, type: 'text', value: f.value, class: 'ltr' }, unit));
  };
  const value = (f, e) => f.kind === 'switch' ? e[f.id].checked : f.kind === 'time' ? e[f.id].value.split(':').reduce((n, x) => n * 60 + Number(x), 0) : f.kind === 'days' ? DAYS.reduce((n, bit, i) => n + (e[f.id + i].checked ? bit : 0), 0) : f.kind === 'number' ? Number(e[f.id].value) : e[f.id].value;
  const part = (title, text, box, ...more) => h('section', { class: 'setting' }, h('div', {}, h('h2', {}, title), h('p', { class: 'dim sm' }, text), more), box);
  const group = g => {
    const said = h('p', { class: 'answer', role: 'status' }), lines = g.fields.map(f => { const line = input(f); if (f.with) line.classList.add('tor-under'); return line; });
    /** What counts only while something else is switched on stands back as long as that is off. */
    const calm = () => g.fields.forEach((f, i) => f.with && lines[i].classList.toggle('tor-rests', !box.elements[f.with]?.checked));
    const box = h('form', { class: 'form tor-form', onchange: () => calm(), onsubmit: doing(async () => { const values = {}; for (const f of g.fields) { const v = value(f, box.elements); if (v !== f.value) values[f.id] = v; } if (Object.keys(values).length) { data = await post('torrent-settings', { values }); g.fields = data.groups.find(x => x.id === g.id)?.fields || g.fields; } said.className = 'answer good'; said.textContent = t('saved'); }, said) }, lines, h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save')), data.acts.filter(a => (a === 'port-test') === (g.id === 'network') && (g.id === 'network' || g.id === 'blocklist')).map(a => button(of('torrent_fields', a), async () => { const { said: word } = await post('torrent-settings', { act: a }); said.className = 'answer'; said.textContent = of('torrent_said', word); }, { class: 'btn quiet' }))), said);
    calm();
    return part(of('torrent_groups', g.id), of('torrent_groups_text', g.id), box);
  };

  const lines = text => text.split('\n').map(x => x.trim()).filter(Boolean), said = h('p', { class: 'answer', role: 'status' }), guard = data.guard, held = h('div', { class: 'tor-held' });
  const drawHeld = () => swap(held, data.guarded.map(([s, n]) => h('span', {}, tagged(s || t('source_unknown'), true, t('source_guarded')), h('span', { class: 'n dim' }, many('torrents', n)))));
  const own = h('form', { class: 'form tor-form', onsubmit: doing(async () => { const f = own.elements; await post('settings', { guard: { more: lines(f.more.value), free: lines(f.free.value) }, veil: lines(f.veil.value) }); said.className = 'answer good'; said.textContent = t('saved'); data = { ...data, guarded: (await get('torrent-settings')).guarded || data.guarded }; if (mine === turn) { drawHeld(); drawHours(); } }, said) },
    [['more', guard.more, 'guard_more'], ['free', guard.free, 'guard_free'], ['veil', data.veil, 'veil']].map(([name, rows, words]) => h('div', { class: 'tor-wide' }, field(t(words), { name, rows: 2, class: 'ltr', value: rows.join('\n') }, t(words + '_help')))), h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save'))), said);

  // the hours each tracker asks for: the guarded ones stand there by themselves, another one is written below them
  const told = h('p', { class: 'answer', role: 'status' }), body = h('tbody'), others = h('datalist', { id: 'trackers' });
  let more = [], asks = { ...data.share_hours }, counts = new Map(data.guarded);
  const drawHours = () => {
    const known = [...new Set([...data.guarded.map(([s]) => s).filter(Boolean), ...Object.keys(asks)])], owned = new Map(data.guarded);
    const hours = (value, name, given) => h('td', {}, h('span', { class: 'tor-ctl' }, h('input', { class: 'inp n', type: 'number', min: 0, max: 10000, step: 1, value: value || '', placeholder: '–', 'aria-label': t('torrents_hours_of', { site: name }), ...given }), h('span', {}, t('torrents_hour'))));
    swap(body, known.map(site => h('tr', { 'data-row': site }, h('td', {}, tagged(site, owned.has(site), owned.has(site) ? t('source_guarded') : null)), h('td', { class: 'n dim' }, counts.has(site) ? number(counts.get(site)) : '–'), hours(asks[site], site, { oninput: e => { asks[site] = Number(e.target.value) || 0; } }))),
      more.map((x, i) => h('tr', { 'data-row': 'more' + i }, h('td', { colspan: 2 }, h('input', { class: 'inp ltr', value: x.site, placeholder: 'example.org', list: 'trackers', 'aria-label': t('torrents_other'), oninput: e => { x.site = e.target.value; } })), hours(x.hours, x.site || t('torrents_other'), { oninput: e => { x.hours = Number(e.target.value) || 0; } }))));
  };
  const share = h('form', { class: 'form tor-form', onsubmit: doing(async () => {
    const wanted = Object.fromEntries([...Object.entries(asks), ...more.map(x => [x.site.trim(), x.hours])].filter(([site, n]) => site && n > 0));
    asks = { ...(await post('settings', { share_hours: wanted })).share_hours }; more = [];
    if (mine !== turn) return;
    drawHours(); told.className = 'answer good'; told.textContent = t('saved');
  }, told) }, h('table', { class: 'tor-hours' }, h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, t('torrents_tracker')), h('th', { scope: 'col' }, t('torrents')), h('th', { scope: 'col' }, t('torrents_share_hours')))), body), others,
  h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save')), button([icon('plus'), t('torrents_other')], async () => { more.push({ site: '', hours: 0 }); drawHours(); body.lastChild.querySelector('input').focus(); }, { class: 'btn quiet' })), told);

  drawHeld(); drawHours();
  put(mine, h('div', { class: 'wrap settings tors', oninput: torrentUnsaid }, torrentsUp(), heading(t('torrent_settings'), t('version', { version: data.version })), part([icon('shield'), t('guard')], t('guard_text'), own, held), part([icon('clock'), t('torrents_share_hours')], t('torrents_share_text'), share), data.groups.map(group), h('p', { class: 'sm dim' }, t('torrent_settings_text'))));
  try {   // how many each tracker has, and which ones there are to choose from
    const { sites } = await get('torrents', {});
    if (mine !== turn || !sites?.length) return;
    counts = new Map(sites.map(([s, n]) => [s, n]));
    others.replaceChildren(...sites.filter(([s, , own]) => s && !own).map(([s]) => h('option', { value: s })));
    drawHours();
  } catch (error) { if (!(error instanceof Wrong)) throw error; }
}
