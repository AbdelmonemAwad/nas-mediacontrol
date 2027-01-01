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

// The two books of the desk: what was asked of it and what came of that, and what went wrong and why.

const logged = { book: 'deeds', state: '', program: '', words: '', start: 0, along: false, all: {} };   // `all`: how many each book has, `along`: only the book is another one, and what is looked for stays
const LOG_STATES = { deeds: ['done', 'odd', 'part', 'refused', 'failed', 'broken', 'stopped', 'runs'], faults: ['now', 'over', 'order'] };
const LOG_SIGN = { runs: 'runs', done: 'ok', odd: 'odd', part: 'log-some', refused: 'log-kept', stopped: 'log-halt', failed: 'no', broken: 'log-torn', now: 'no', over: 'ok', order: 'log-kept' };   // each end has a shape of its own
const LOG_BY = { you: 'you', plan: 'clock', itself: 'tools', desk: 'self' };
const LOG_GONE = ['server_silent', 'server_slow', 'key_refused', 'not_let_in'];   // the program itself is out of reach, whatever it was asked
const LOG_MANY = 50;   // lines at a time, as the desk gives them
const LOG_SPANS = { day: 86400, week: 7 * 86400, all: 0 };

const logNow = () => Date.now() / 1000;
const logMark = state => sign(LOG_SIGN[state]);
/** What a record is sorted by: how an operation ended, and of an error whether it is still there. */
const logKind = r => r.what ? r.state : r.lasts && !r.over ? 'now' : 'over';
const lasted = seconds => seconds < 10 ? t('log_moment', { count: number(Number(Math.max(.01, seconds).toFixed(seconds < 1 ? 2 : 1))) }) : seconds >= 5400 && Math.round(seconds / 60) % 60 === 0 ? many('hours', Math.round(seconds / 3600)) : length(seconds);
/** A time of today without its day. */
const logClock = at => new Date(at * 1000).toDateString() === new Date().toDateString() ? clock(at) : moment(at);
const logExact = at => new Date(at * 1000).toLocaleString(place(), { dateStyle: 'long', timeStyle: 'medium', hourCycle: 'h23' });
/** Records by the day they are from, and the name of such a day. */
function logDays(rows) {
  const days = new Map();
  for (const r of rows) { const at = new Date(r.at * 1000), key = at.toDateString(); if (!days.has(key)) days.set(key, { at, rows: [] }); days.get(key).rows.push(r); }
  return [...days.values()];
}
const logBack = at => Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at).setHours(0, 0, 0, 0)) / 864e5);
const logDate = at => at.toLocaleDateString(place(), { weekday: 'long', day: 'numeric', month: 'long', ...(new Date() - at > 300 * 864e5 && { year: 'numeric' }) });
const logDay = (at, short) => [t('today'), t('yesterday')][logBack(at)] || (short ? at.toLocaleDateString(place(), logBack(at) < 7 ? { weekday: 'long' } : { day: 'numeric', month: 'long' }) : logDate(at));
/** The words of a group, with something else in the place of each name in brackets. */
const logPlain = nodes => [nodes].flat(9).filter(Boolean).map(x => x.textContent ?? x).join('');
const logName = (r, names) => names[r.server || r.tool] || (r.server ? titled(r.server) : r.tool) || t('name');
const logAct = r => r.act_name !== r.act && r.act_name;   // what a tool was told to do, when it has a name
const logTorrents = r => (r.what || '').startsWith('torrents_');

/** What was asked for, or what went wrong, as a sentence with the names in it. Without a name it is the general one. */
function logSentence(r, names) {
  const name = logName(r, names), torrents = logTorrents(r);
  if (!r.what) return r.server && of('log_faults', r.code) !== r.code ? woven(of('log_faults', r.code), { name: bdi(name) }) : of('faults', r.code) === r.code ? of('faults', 'other') : of('faults', r.code);
  const about = ['server_set', 'server_removed', 'test'].includes(r.what) ? r.server && [name, r.title].filter(Boolean).join(t('comma')) : r.what === 'log_cleared' ? of('log_books', r.title) : r.tool && !['aside', 'back'].includes(r.what) ? name
    : r.title || (r.count > 0 && !r.what.startsWith('threat') && (torrents ? many('log_torrents', r.count) : r.what === 'want' ? many('log_missing', r.count) : many('log_downloads', r.count)));
  const [group, plain, key] = r.what === 'app' ? ['log_acts', 'app_acts', r.act] : ['log_did', 'deeds', r.what], whole = of(group, key);
  if (whole !== key && (about || !whole.includes('{title}'))) return woven(whole, { title: h('bdi', { dir: 'auto' }, about || '') });
  return of(plain, key) === key ? of('deeds', r.what === 'app' ? 'app' : 'other') : of(plain, key);
}

/** The code that tells why, for one that ended in part by the first thing that was not done. */
const logCode = r => r.rows?.length && logGroup(r) === '' ? r.rows.find(x => !['done', 'odd'].includes(x.state) && logGroup({ ...x, what: r.what })) || r : r;
/** The group of words that has this code. The log has words of its own for some, the rest is said as everywhere on the page. */
const logGroup = r => r.code && r.code !== 'other' && (r.tool ? ['log_reasons', 'why', 'errors', 'cannot'] : ['log_reasons', 'errors', 'cannot', 'why', 'app_said']).find(g => of(g, r.code) !== r.code) || '';
function logReason(r, names) {
  const told = logCode(r), group = logGroup({ ...told, tool: r.tool });
  if (!group) return r.what === 'run' ? r.code : r.detail && r.code !== 'other' ? latin(r.detail) : '';
  if (!told.detail && ['server_said', 'reading'].includes(told.code)) return r.what ? of('faults', told.code) : '';   // of an error the title says it already
  const says = of(group, told.code), nameless = says.startsWith('{detail}') ? capital(t('the_program')) : t('the_program');
  return woven(says, { detail: bdi(LOG_GONE.includes(told.code) && r.server ? logName(r, names) : detailed(told.code, told.detail) || nameless) });
}
/** The second line of a record: how far it came and why, or what else is known of it. A file is read on another day, and `when` says its times in full. */
function logWhy(r, names, when = logClock) {
  if (r.what === 'settings' && (r.on?.length || r.off?.length)) return ['on', 'off'].filter(k => r[k]?.length).map(k => of('log_sections', k).replace('{names}', listed(r[k].map(s => of('sections', s))))).join(t('comma'));
  if (!r.what && r.lasts && LOG_GONE.includes(r.code)) {
    const to = r.over || r.last || logNow(), time = bdi(lasted(Math.max(1, (r.over || logNow()) - r.at)));
    return woven(t(r.over ? 'log_range' : 'log_range_now'), { from: bdi(when(r.at)), to: bdi(new Date(to * 1000).toDateString() === new Date(r.at * 1000).toDateString() ? clock(to) : when(to)), time });
  }
  if (!r.what && r.code === 'server_said' && r.server) return latin(r.detail);
  if (!r.what && r.code === 'wrong_password') return r.place && [t('log_place'), colon(), latin(r.place)];
  if (r.what === 'test' && r.state === 'done') return r.detail && woven(of('tests', 'ok'), { detail: latin(r.detail) });
  const why = logReason(r, names), all = Math.max(r.count, r.rows.length), done = logTorrents(r) ? all - r.rows.filter(x => x.state === 'refused').length : r.rows.filter(x => ['done', 'odd'].includes(x.state)).length;
  if (r.state === 'part' && all > 1) return logTorrents(r) && /guarded$/.test(logCode(r).code) ? sentence('log_some_guarded', { done: number(done), all: number(all) }) : [sentence('log_some', { done: number(done), all: number(all) }), gap(), why];
  return why;
}
/** What somebody can do about it. Nothing is an answer too. */
function logHelp(r, names) {
  if (!r.what && r.lasts && r.over) return t('log_do_over');
  if (r.what && r.state === 'runs') return t(r.usual && logNow() - r.at > 1.3 * r.usual ? 'log_do_late' : 'log_do_wait');
  const code = logCode(r).code, help = of('log_help', code);
  return code && help !== code ? help.replaceAll('{name}', logName(r, names)) + (r.server === 'transmission' && ['server_slow', 'test_slow'].includes(code) ? gap() + t('log_do_less') : '') : r.what && r.state === 'refused' ? t('log_do_refused') : ['part', 'failed', 'broken'].includes(r.what && r.state) ? t('log_do_again') : t('log_do_nothing');
}
const logStamp = at => new Date(at * 1000).toLocaleString('sv-SE');
const logTechnical = r => [r.what || 'fault', r.act, r.server || r.tool, r.code, r.detail, r.place, r.outcome, r.exit && 'exit ' + r.exit, r.before && 'before ' + r.before, r.times > 1 && 'x' + r.times, r.last && 'last ' + logStamp(r.last), r.over && 'over ' + logStamp(r.over), r.end && 'end ' + logStamp(r.end), r.deed && 'operation ' + r.deed, 'id ' + r.n].filter(Boolean).join('  ');

/** One record as lines of plain text, for the file and for whoever is asked for help. */
function logLines(r, names) {
  const why = logPlain(logWhy(r, names, logStamp)), took = r.what && r.end - r.at > 0 && lasted(r.end - r.at);
  return [`${logStamp(r.at)}  #${r.n}  [${of('log_states', logKind(r))}]  ${logPlain(logSentence(r, names))}${logAct(r) ? ` (${logAct(r)})` : ''}`, `    ${[`${t('log_program')}${colon()}${logName(r, names)}`, r.what && `${t('log_who')}${colon()}${of('log_by', r.by)}`, took && `${t('log_took')}${colon()}${took}`].filter(Boolean).join(' | ')}`,
    why && `    ${t('log_reason')}${colon()}${why}`, ...r.rows.map(x => `    - ${x.title}${colon()}${of('log_states', x.state)}${x.code ? ' | ' + (logPlain(logReason({ rows: [], ...x }, names)) || x.code) : ''}`), r.more?.length > 0 && `    ${t('log_before')}${colon()}${r.more.slice(0, 24).map(x => logStamp(x.at)).join(t('list_comma'))}${r.more.length > 24 ? t('comma') + t('and_more', { count: number(r.more.length - 24) }) : ''}`, `    ${logTechnical(r)}`].filter(Boolean).join('\n');
}
/** The same as a table. A cell that begins like a formula is one for the programs that open such files. */
function logTable(rows, names) {
  const cell = x => `"${String(x ?? '').replace(/^(?=[=+\-@\t])/, "'").replaceAll('"', '""')}"`;
  return [[t('log_number'), t('log_begun'), t('log_ended'), t('log_state'), t('log_happened'), t('log_reason'), t('log_program'), t('log_who'), t('log_times'), t('log_parts'), t('log_technical')],
    ...rows.map(r => [r.n, logStamp(r.at), (r.end || r.over) && logStamp(r.end || r.over), of('log_states', logKind(r)), logPlain(logSentence(r, names)) + (logAct(r) ? ` (${logAct(r)})` : ''), logPlain(logWhy(r, names, logStamp)), logName(r, names), r.what && of('log_by', r.by), r.times || 1, r.rows.map(x => `${x.title}${colon()}${of('log_states', x.state)}`).join(' | '), logTechnical(r)])].map(row => row.map(cell).join(number(1.5).includes(',') ? ';' : ',')).join('\r\n');   // where the comma stands in numbers, those programs expect the other sign
}
async function logCopy(text) {
  if (navigator.clipboard) await navigator.clipboard.writeText(text);
  else { const had = document.activeElement, box = h('textarea', { class: 'ltr', readonly: true, 'aria-hidden': 'true', value: text }); had.after(box); box.focus({ preventScroll: true }); box.select(); document.execCommand('copy'); box.remove(); had.focus({ preventScroll: true }); }   // the clipboard of the browser is closed to a page without https
  tell(t('copied'));
}

/** A day as 24 marks, the oldest first and the present hour last: the taller one is, the worse it was. */
function logHours(marks, says, empty = 'none') {
  const hour = Math.floor(logNow() / 3600) - 23;
  return h('span', { class: 'log-hours', role: 'img', 'aria-label': says }, marks.map((m, i) => h('i', { class: m || 'none', title: `${clock((hour + i) * 3600)} ${of('log_hour', m || empty)}` })));
}
function logHoursSaid(marks) {
  const often = kind => marks.filter(m => m === kind).length, away = often('away'), slow = often('slow');
  return [t('log_day'), away && t('log_day_away', { hours: many('hours', away) }), slow && t('log_day_slow', { hours: many('hours', slow) })].filter(Boolean).join(t('comma'));
}
/** The hours of the last day in which something happened. One that lasts was there from its beginning to its end, and one that came several times never stayed away for long. */
function logHoursOf(rows) {
  const marks = Array(24).fill(''), last = Math.floor(logNow() / 3600), set = at => { const i = 23 - last + Math.floor(at / 3600); if (i >= 0 && i < 24) marks[i] = 'fault'; };
  for (const r of rows) {
    const to = r.over || (r.lasts ? logNow() : r.last || r.at);
    set(r.at); set(to);
    if (r.lasts || r.times > 1) for (let at = Math.max(r.at, logNow() - 86400); at < to; at += 3600) set(at);
  }
  return marks;
}
/** The same thing again and again is one line: the newest stands for the others and counts them. */
function logGathered(rows) {
  const lines = new Map();
  for (const r of rows) {
    const key = JSON.stringify([logKind(r), r.what, r.code, r.detail, r.server, r.tool, r.act, r.title, r.place?.split(' #')[0]]), line = lines.get(key);
    if (line) line.more.push(r); else lines.set(key, { ...r, more: [] });
  }
  return [...lines.values()];
}

const logOften = rows => rows.reduce((n, r) => n + (r.times || 1), 0), logLast = rows => Math.max(...rows.map(r => r.last || r.at));

/** The shape of the page while it is read. */
const logWaiting = () => h('div', { class: 'wrap log-page' }, heading(t('log'), t('log_intro')), h('div', { class: 'log-pulse log-wait', 'aria-hidden': 'true' }, h('span', { class: 'bone', css: { '--v': 22 } }), h('div', { class: 'log-strip', css: { '--n': 7 } }, h('ul', { class: 'log-on' }, Array.from({ length: 7 }, () => h('li', {}, h('span', { class: 'bone', css: { '--v': 70 } }), h('span', { class: 'bone', css: { '--v': 40 } }), h('span', { class: 'bone' })))))), bones(6), h('p', { class: 'vh', role: 'status' }, t('loading')));

const logTaking = () => document.querySelector('.log-take[open]');
document.addEventListener('click', e => { const box = logTaking(); if (box && !box.contains(e.target)) box.open = false; });
document.addEventListener('keydown', e => { const box = e.key === 'Escape' && logTaking(); if (box) { box.open = false; box.querySelector('summary').focus(); } });

async function logPage(mine, book, one) {
  if (LOG_STATES[book] && (book !== logged.book || one)) Object.assign(logged, { book, state: '', start: 0 }, !logged.along && { program: '', words: '' });
  logged.along = false;
  let data, own = {}, kept = {}, before = '', answers = '', asked = 0, looks = 0, wanted = Number(one) || 0;
  const ours = logged.book;   // the book of this page: `logged` may already name the next one while this page still stands
  const open = new Set(wanted ? [wanted] : []), trying = new Set(), tried = {}, live = new Map(), other = ours === 'deeds' ? 'faults' : 'deeds';
  const servers = h('div'), tabs = h('div', { class: 'tabs in', role: 'group', 'aria-label': t('log') }), marks = h('div', { class: 'log-marks', role: 'group', 'aria-label': t('log_state') }), list = h('div', { class: 'log-book ' + ours }), foot = h('div', { class: 'log-foot' });
  const query = more => ({ book: ours, state: logged.state, program: logged.program, words: logged.words, start: logged.start, ...more });
  const quietly = what => { what().catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }); };
  const change = async what => { Object.assign(logged, { start: 0 }, what); open.clear(); drawTools(); list.setAttribute('aria-busy', 'true'); try { await read(); } finally { list.removeAttribute('aria-busy'); } };
  const sifted = () => logged.state || logged.program || logged.words;
  const everything = async () => { await change({ state: '', program: '', words: '' }); words.value = ''; if (document.activeElement === page) (marks.querySelector('button') || tabs.querySelector('[aria-current]'))?.focus(); quietly(count); };   // the button that asked for it is gone

  // ---- how the programs answer

  /** Asks a program whether it answers now, as its own page does, and lets the desk hear of it when it does. */
  const attempt = async id => {
    if (trying.has(id)) return;
    trying.add(id);
    try {
      const { url, user = '' } = own.servers[id], found = await post('test', { server: id, url, key: '', user });
      tried[id] = of('tests', found.code).replace('{detail}', detailed(found.code, found.detail));
      tell(`${logName({ server: id }, data.names)}${colon()}${tried[id]}`);
      if (found.code === 'ok') get('board', { app: id }).then(read, () => {});
    } finally { trying.delete(id); answers = before = ''; }
    await read();
  };
  const tryIt = (id, given) => button([icon('again'), t('log_try')], () => attempt(id), { class: 'btn small', 'aria-busy': trying.has(id) && 'true', ...given });
  const named = (id, a, kind) => h('h3', {}, sign(kind, 'small'), h('a', { href: '#/app/' + id }, bdi(logName({ server: id }, data.names))));
  const away = ([id, a]) => {
    const r = { server: id, code: a.code, rows: [] };
    return h('li', { 'data-row': id, class: a.code === 'server_silent' ? 'silent-now' : 'ask-now' }, h('div', { class: 'log-top' }, h('div', {}, named(id, a, a.code === 'server_silent' ? 'no' : 'ask'), h('span', { class: 'log-role' }, of('log_roles', id))), tryIt(id)), h('p', { class: 'log-since' }, woven(of('log_gone', a.code), { at: bdi(logClock(a.since)) })),
      h('p', {}, tried[id] || [a.at ? sentence('log_heard', { at: moment(a.at) }) : t('log_unheard'), gap(), logHelp(r, data.names)], a.broke && [gap(), h('a', { class: 'link', href: '#/log/faults/' + a.broke.n }, t('details'))]),
      logHours(a.hours, logHoursSaid(a.hours)), h('div', { class: 'log-span' }, h('span', {}, t('log_day_from')), h('span', {}, t('log_day_now'))));
  };
  const answering = ([id, a]) => {
    const back = [...a.hours].reverse(), slow = back[0] === 'slow', since = slow && (Math.floor(logNow() / 3600) - back.findIndex(m => m !== 'slow') + 1) * 3600, broke = a.broke, cut = a.hours.includes('away'), known = a.first ? logNow() - a.first : 0;
    const [figure, unit] = a.usual === null ? ['–', ''] : t('log_moment', { count: '\n' }).split('\n').map(x => x.trim() || number(Number(Math.max(.01, a.usual).toFixed(2))));
    return h('li', { 'data-row': id, class: slow ? 'slow' : '' }, named(id, a, slow ? 'odd' : a.at ? 'ok' : 'off'), h('span', { class: 'log-role' }, of('log_roles', id)), h('p', { class: 'log-pace', title: a.usual !== null && t('log_speed', { usual: lasted(a.usual), worst: lasted(a.worst) }) }, h('span', { class: 'n' }, figure), unit && h('small', {}, unit)), logHours(a.hours, logHoursSaid(a.hours)),
      h('p', { class: 'log-last' }, a.at ? t('log_answered', { time: length(Math.max(1, logNow() - a.at)) }) : t('log_unasked'), slow ? h('span', { class: 'warn' }, sentence('log_slow_since', { at: clock(since) })) : broke && broke.over ? h('a', { href: '#/log/faults/' + broke.n }, h('span', {}, t('log_cut', { day: logDay(new Date(broke.at * 1000), true) })), h('span', {}, sentence('log_cut_at', { at: clock(broke.at), time: lasted(Math.max(1, broke.over - broke.at)) })))
        : cut ? h('span', {}, t('log_cut_day')) : a.at > 0 && [h('span', {}, t('log_whole')), known > 3600 && h('span', {}, t('log_whole_for', { time: known < 172800 ? many('hours', Math.round(known / 3600)) : many('log_days', Math.floor(known / 86400)) }))]));
  };
  const drawServers = () => {
    const rows = Object.entries(data.servers).sort(([a], [b]) => Object.keys(APPS).indexOf(a) - Object.keys(APPS).indexOf(b)), gone = rows.filter(([, a]) => a.code), up = rows.filter(([, a]) => !a.code), well = up.filter(([, a]) => a.at).length;
    if (!rows.length) { swap(servers, h('section', { class: 'log-pulse none' }, h('h2', {}, t('log_no_programs')), h('p', { class: 'dim' }, t('log_no_programs_text')), h('a', { class: 'btn go', href: '#/apps' }, t('log_connect')))); return; }
    renew(servers, h('section', { class: 'log-pulse' }, h('header', {}, h('h2', {}, well === rows.length ? t('log_all_up') : many('log_up', rows.length).replace('{up}', well)), h('p', {}, t('log_day_help'))),
      h('div', { class: 'log-strip' + (gone.length > 1 ? ' several' : '') + (up.length > 7 ? ' rows' : ''), css: { '--n': up.length > 7 ? Math.ceil(up.length / 2) : Math.max(up.length, gone.length === 1 ? 1 : 5), '--m': gone.length % 3 ? 2 : 3 } }, gone.length > 0 && h('ul', { class: 'log-off' }, gone.map(away)), up.length > 0 && h('ul', { class: 'log-on' }, up.map(answering)))));
  };

  // ---- what the list is narrowed to

  const words = h('input', { type: 'search', class: 'inp small', placeholder: t('log_words'), 'aria-label': t('log_words'), value: logged.words, oninput: () => { clearTimeout(words.wait); words.wait = setTimeout(() => { if (mine === turn && words.value !== logged.words) quietly(async () => { await change({ words: words.value }); await count(); }); }, 350); } });
  const programs = h('select', { class: 'inp small', name: 'program', 'aria-label': t('log_program'), onchange: () => quietly(async () => { await change({ program: programs.value }); await count(); }) });
  const drawTools = () => {
    const ongoing = Object.values(data.servers).filter(a => a.code).length, all = { ...logged.all, [ours]: data.states.all }, offered = [['', t('log_all_programs')], ...data.programs.map(p => [p, data.names[p] || p]), ...(logged.program && !data.programs.includes(logged.program) ? [[logged.program, data.names[logged.program] || logged.program]] : [])], same = JSON.stringify(offered);
    swap(tabs, Object.keys(LOG_STATES).map(b => h('a', { href: '#/log/' + b, 'aria-current': b === ours && 'page', onclick: e => { logged.along = b !== ours && !e.ctrlKey && !e.metaKey && !e.shiftKey; } }, of('log_books', b), b in all && h('span', { class: 'n' }, number(all[b])), b === 'faults' && ongoing > 0 && all[b] !== 0 && h('i', { class: 'dot b', role: 'img', 'aria-label': `${t('log_going_on')}${colon()}${ongoing}`, title: `${t('log_going_on')}${colon()}${ongoing}` }))));
    if (programs.said !== same) { programs.said = same; programs.replaceChildren(...offered.map(([p, name]) => h('option', { value: p }, name))); }
    programs.value = logged.program;
    if (document.activeElement !== words) words.value = logged.words;
    swap(marks, (data.states.all > 0 || logged.state) && ['', ...LOG_STATES[ours]].filter(s => !s || data.states[s] || s === logged.state).map(s => h('button', { type: 'button', 'aria-pressed': String(logged.state === s), onclick: doing(() => change({ state: s })) }, s && logMark(s), of('log_states', s || 'all'), h('span', { class: 'n' }, number(data.states[s || 'all'] || 0)))));
  };
  /** How many the other book has of what is looked for. It is not known from the answer about this one. */
  /** A button can be gone after a renewal, like the one that tries a program which answers again: its row then keeps the focus. */
  const renew = (box, ...parts) => {
    const had = document.activeElement, row = box.contains(had) && had.closest('[data-row]')?.dataset.row;
    swap(box, ...parts);
    if (row && document.activeElement === page) [...box.querySelectorAll('[data-row]')].find(x => x.dataset.row === row)?.querySelector('a[href], button')?.focus({ preventScroll: true });
  };
  const count = async () => { const all = other === 'faults' ? (await gathered()).lines.length : (await get('log', query({ book: other, state: '', start: 0 }))).states.all; if (mine === turn) { logged.all[other] = all; drawTools(); } };

  // ---- one record

  const goes = r => { const past = logNow() - r.at; return !r.usual ? '' : past < r.usual ? sentence('log_goes', { usual: lasted(r.usual), left: length(Math.max(1, r.usual - past)) }) : sentence('log_goes_late', { usual: lasted(r.usual) }); };
  const share = r => Math.min(100, 100 * (logNow() - r.at) / r.usual);
  const tick = () => { for (const [r, took, line, bar] of live.values()) { took.textContent = length(Math.max(1, logNow() - r.at)); line.replaceChildren(...[goes(r)].flat()); if (bar) bar.firstChild.style.setProperty('--v', share(r)); } };
  const fact = (name, value) => value ? h('div', {}, h('dt', {}, t(name)), h('dd', {}, value)) : '';
  const ways = r => {
    const code = logCode(r).code, server = r.server && own.servers?.[r.server]?.url && r.server, gone = LOG_GONE.includes(code) || code?.startsWith('test_'), go = (href, name, sign) => h('a', { class: 'btn small', href }, icon(sign), name), page = server && (own.servers[server].page || own.servers[server].url);
    return [server && (gone && data.servers[server]?.code || code?.startsWith('test_')) && tryIt(server, { class: 'btn small go' }), server && gone && go('#/app/' + server, t('log_wire'), 'gear'),
      page && [...LOG_GONE, 'server_said', 'command_failed', 'end_unknown', 'sent_unheard'].includes(code) && !r.over && h('a', { class: 'btn small', href: page, target: '_blank', rel: 'noopener noreferrer', title: t('opens_new') }, icon('open'), t('log_open_app', { name: logName(r, data.names) })),
      data.tools.includes(r.tool) && go('#/tool/' + r.tool, t('log_tool', { name: logName(r, data.names) }), 'tools'), /guarded$/.test(code) ? go('#/torrents/settings', t('torrent_settings'), 'gear') : (logTorrents(r) || r.what === 'torrent_add') && go('#/torrents', t('torrents'), 'flow'), /^threat/.test(r.what) && go('#/security', t('security'), 'watch'), code === 'packed_room' && go('#/space', t('space'), 'disk'),
      ['bring', 'unpack', 'take', 'drop', 'hide', 'grab'].includes(r.what) && go(downPlace(r.server), t('down'), 'down'), r.code === 'reading' && go('#/', t('home'), 'home'), ['wrong_password', 'no_right', 'packed_right', 'message_not_sent'].includes(code) && go('#/settings', t('settings'), 'gear')];
  };
  const record = r => {
    const parts = r.rows.length > 1 || r.rows.length === 1 && (r.rows[0].title !== r.title || r.count > 1), took = r.end && r.end - r.at, technical = logTechnical(r), day = at => new Date(at * 1000).toDateString(), rest = logTorrents(r) && r.state === 'part' && r.rows.every(x => x.state === 'refused');
    const all = [r, ...(r.more || [])], times = logOften(all), name = bdi(logName(r, data.names)), its = data.servers[r.server] ? '#/app/' + r.server : data.tools.includes(r.tool) && '#/tool/' + r.tool;
    const head = name => h(r.what ? 'h4' : 'h3', {}, t(name));
    return h('div', { class: 'log-rec' }, h('div', { class: 'log-main' }, h('div', { class: 'log-do' }, head('log_do'), h('p', {}, logHelp(r, data.names)), h('div', { class: 'row' }, ways(r), button([icon('copy'), t('log_copy')], () => logCopy(logLines(r, data.names)), { class: 'btn small quiet' }))),
      parts && h('div', { class: 'log-each' }, head(Math.max(r.count, r.rows.length) > 1 ? 'log_parts' : 'log_happened'), h('ul', {}, r.rows.map(x => { const why = logReason({ rows: [], server: r.server, ...x }, data.names); return h('li', {}, logMark(x.state), h('div', {}, h('b', { dir: 'auto' }, x.title), h('span', {}, x.state === 'done' && !why ? of('log_states', 'done') : why || of('log_states', x.state)))); }), r.count > r.rows.length && h('li', {}, logMark(rest ? 'done' : 'odd'), h('div', {}, h('span', {}, rest ? t('log_rest') : t('and_more', { count: number(r.count - r.rows.length) })))))),
      r.more?.length > 0 && h('div', { class: 'log-each' }, head('log_before'), h('ul', { class: 'log-times' }, logDays(r.more.slice(0, 24)).map(({ at, rows }) => h('li', {}, h('span', {}, logDay(at)), h('div', { class: 'n' }, rows.map(x => h('span', {}, bdi(clock(x.at)), x.over && x.over - x.at > 0 && h('small', {}, sentence('log_cut_for', { time: lasted(x.over - x.at) })))))))), r.more.length > 24 && h('p', { class: 'xs dim' }, t('and_more', { count: number(r.more.length - 24) })))),
      h('dl', { class: 'log-facts' }, fact('log_number', h('span', { class: 'n' }, latin('#' + r.n))), fact(r.what ? 'log_begun' : 'log_first', bdi(logExact(r.what ? r.at : Math.min(...all.map(x => x.at))))), r.what && fact('log_ended', r.end ? bdi(day(r.end) === day(r.at) ? new Date(r.end * 1000).toLocaleTimeString(place(), { hourCycle: 'h23' }) : logExact(r.end)) : t('log_not_ended')), took > 0 && fact('log_took', lasted(took)),
        !r.what && times > 1 && fact('log_last', bdi(logExact(logLast(all)))), times > 1 && fact('log_times', number(times)), !r.what && r.lasts && r.over && fact('log_over', bdi(logExact(r.over))), r.what && fact('log_who', of('log_by', r.by)), fact('what', logAct(r) && bdi(logAct(r))), fact('log_program', its ? h('a', { class: 'link', href: its }, name) : name), r.place && ['login', 'wrong_password'].includes(r.what || r.code) && fact('log_place', latin(r.place)),
        r.deed && fact('log_operation', h('a', { class: 'link', href: '#/log/deeds/' + r.deed }, latin('#' + r.deed)))),
      h('div', { class: 'log-tech' }, button([icon('copy'), t('copy')], () => logCopy(technical), { class: 'log-tech-copy' }), h('code', { tabindex: 0, role: 'group', 'aria-label': t('log_technical') }, technical)));
  };
  const opener = (r, shown, ...inside) => h('button', { type: 'button', 'aria-expanded': String(shown), onclick: () => { if (shown) for (const x of [r, ...(r.more || [])]) open.delete(x.n); else open.add(r.n); draw(); } }, inside);
  const isOpen = r => open.has(r.n) || !!r.more?.some(x => open.has(x.n));
  const deed = r => {
    const shown = isOpen(r), runs = r.state === 'runs', took = h('span', { class: 'log-took n' }, r.end - r.at > 0 && lasted(r.end - r.at)), line = h('p', {}, runs ? goes(r) : logWhy(r, data.names) || r.rows.length === 1 && r.rows[0].title !== r.title && h('span', { class: 'faint', dir: 'auto' }, r.rows[0].title)), bar = runs && r.usual && filled(share(r));
    if (runs) live.set(r.n, [r, took, line, bar]);
    return h('li', { 'data-row': r.n, class: `is-${r.state}${shown ? ' open' : ''}` }, h('div', { class: 'log-line' }, h('time', { class: 'n', title: logExact(r.at) }, clock(r.at)), h('span', { class: 'log-end' }, logMark(r.state), of('log_states', r.state)), h('div', { class: 'log-what' }, opener(r, shown, logSentence(r, data.names), logAct(r) && h('small', {}, logAct(r))), line, bar),
      program(logName(r, data.names)), h('span', { class: 'log-by', title: of('log_by', r.by) }, icon(LOG_BY[r.by] || 'self'), h('span', {}, of('log_by', r.by))), took, icon('unfold')), shown && record(r));
  };
  const fault = r => {
    const shown = isOpen(r), kind = logKind(r), all = [r, ...r.more], times = logOften(all), hours = logHours(logHoursOf(all), t('log_when'), 'free');
    hours.addEventListener('click', () => hours.parentElement.querySelector('button').click());   // it lies above the button of the row, so that each hour can say when it was
    return h('li', { 'data-row': Math.min(...all.map(x => x.n)), class: `is-${kind}${shown ? ' open' : ''}` }, h('div', { class: 'log-line' }, h('span', { class: 'log-often n' }, number(times), h('small', {}, many('log_times', times))), h('div', { class: 'log-what' }, opener(r, shown, logSentence(r, data.names), logAct(r) && h('small', {}, logAct(r))), h('p', {}, logWhy(r, data.names))),
      program(logName(r, data.names)), hours, h('span', { class: 'log-end' }, logMark(kind), h('span', {}, of('log_states', kind), h('small', { class: 'n' }, moment(logLast(all))))), icon('unfold')), shown && record(r));
  };

  // ---- the list

  const heads = names => names.map(x => h('span', {}, x));
  const deeds = () => {
    const runs = data.rows.filter(r => r.state === 'runs'), titles = heads([t('log_asked'), t('log_program'), t('log_who'), t('log_took')]);
    const part = (name, date, rows, first) => h('section', {}, h('div', { class: 'log-date' }, h('h3', {}, name, date && h('small', { class: 'n' }, date)), first && titles), h('ul', {}, rows.map(deed)));
    return [runs.length > 0 && part(of('log_states', 'runs'), '', runs, true), ...logDays(data.rows.filter(r => r.state !== 'runs')).map(({ at, rows }, i) => part(logDay(at), logBack(at) < 2 ? logDate(at) : '', rows, !runs.length && !i))];
  };
  const faults = () => [h('div', { class: 'log-date' }, heads([t('log_times'), t('log_happened'), t('log_program'), t('log_when'), t('log_state')])), h('ul', {}, data.rows.map(fault))];
  const none = () => sifted() ? h('div', { class: 'log-none' }, h('h2', {}, t('log_none')), h('p', { class: 'dim' }, logged.words && !logged.state && !logged.program ? sentence('log_none_words', { words: logged.words }) : t('log_none_text')), button(t('log_show_all'), everything))
    : ours === 'faults' ? calm(t('log_no_faults'), t('log_no_faults_text'), h('a', { class: 'btn', href: '#/log/deeds' }, of('log_books', 'deeds'))) : h('div', { class: 'log-none' }, h('h2', {}, t('log_no_deeds')), h('p', { class: 'dim' }, t('log_no_deeds_text')), h('a', { class: 'btn', href: '#/' }, t('home')));
  const turnTo = start => async () => { logged.start = start(); open.clear(); await read(); window.scrollTo(0, 0); };
  const draw = () => {
    drawTools();
    live.clear();
    renew(list, h('h2', { class: 'vh' }, of('log_books', ours)), data.rows.length ? ours === 'deeds' ? deeds() : faults() : none());
    tick();
    const to = data.start + data.rows.length - data.ahead;
    swap(foot, data.count > to - data.start && h('span', { class: 'n' }, t('from_to', { from: number(data.start + 1), to: number(to), all: number(data.count) })), data.start > 0 && button(t('log_newer'), turnTo(() => Math.max(0, data.start - LOG_MANY)), { class: 'btn small' }), to < data.count && button(t('log_older'), turnTo(() => to), { class: 'btn small' }), data.left_out > 0 && offLine(data.hidden),
      data.rows.length > 0 && button([icon('bin'), of('log_clears', ours)], async () => { if (!await ask(t('log_clear_ask', { book: of('log_books', ours) }), of('log_clears', ours), '', true)) return; await post('log-clear', { book: ours, confirm: true }); tell(t('log_cleared')); await everything(); }, { class: 'btn small quiet bad' }));
  };

  // ---- taking it along

  const pick = (name, says, kinds, group) => h('fieldset', {}, h('legend', {}, says), kinds.map((k, i) => h('label', {}, h('input', { type: 'radio', name, value: k, checked: !i }), of(group, k))));
  const only = h('p', { hidden: true }, icon('heed'), h('span', {}, t('log_save_sifted')));
  const save = async () => {
    const f = taking.querySelector('form').elements, back = LOG_SPANS[f.span.value], csv = f.kind.value === 'csv', all = await get('log', query({ all: 1, start: 0, ...(back && { since: Math.floor(logNow()) - back }) }), true);
    if (!all.rows.length) { tell(t('log_save_none')); return; }
    const top = `${t('name')}\n${t('log')}${colon()}${[of('log_books', ours), of('log_spans', f.span.value), logStamp(logNow())].join(t('comma'))}\n\n`, names = { ...own.names_of, ...all.names }, text = csv ? logTable(all.rows, names) : top + all.rows.map(r => logLines(r, names)).join('\n\n');
    const link = h('a', { download: `nas-mediacontrol-${ours}-${logStamp(logNow()).slice(0, 10)}.${csv ? 'csv' : 'txt'}` });
    link.href = URL.createObjectURL(new Blob(['\ufeff' + text + (csv ? '\r\n' : '\n')], { type: `text/${csv ? 'csv' : 'plain'};charset=utf-8` }));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    taking.open = false; taking.firstChild.focus(); tell(t('log_saved'));
  };
  const taking = h('details', { class: 'log-take', ontoggle: () => { only.hidden = !sifted(); } }, h('summary', { class: 'btn' }, icon('down'), h('span', {}, t('log_save')), icon('unfold')), h('form', { onsubmit: doing(save) }, pick('span', t('log_save_span'), Object.keys(LOG_SPANS), 'log_spans'), pick('kind', t('log_save_kind'), ['text', 'csv'], 'log_kinds'), h('p', {}, icon('shield'), h('span', {}, t('log_save_safe'))), only, h('button', { class: 'btn go' }, t('log_save_go'))));

  // ---- reading

  /** What goes on comes first, also when it began so long ago that its place is on a later page. */
  const ahead = async now => {
    const here = new Set(now.rows.filter(r => r.state === 'runs').map(r => r.n));
    const more = logged.state || now.start || (now.states.runs || 0) <= here.size ? [] : (await get('log', query({ state: 'runs', start: 0 }))).rows.filter(r => !here.has(r.n));
    return { ...now, ahead: more.length, rows: [...more, ...now.rows] };
  };
  /** The whole book of the errors as lines, since the same one can come again on every page of it. The newest of it tell whether anything is new, and only then all of it is read. */
  const gathered = async () => {
    const about = query({ book: 'faults', state: '', start: 0 }), key = JSON.stringify([about.program, about.words]), now = await get('log', about), sum = JSON.stringify(now.states), last = r => Math.max(r.at, r.last || 0), goesOn = r => logKind(r) === 'now';
    const rows = kept.key === key && kept.sum === sum && now.rows.every(r => kept.rows.has(r.n)) ? kept.rows : new Map((now.states.all > now.rows.length ? (await get('log', { ...about, all: 1 })).rows : []).map(r => [r.n, r]));
    for (const r of now.rows) rows.set(r.n, r);
    kept = { key, sum, rows };
    return { now, lines: logGathered([...rows.values()].sort((a, b) => goesOn(b) - goesOn(a) || last(b) - last(a) || b.n - a.n)) };
  };
  const errors = async () => {
    const { now, lines } = await gathered(), kind = r => r.what ? 'order' : logKind(r), states = { all: lines.length }, fits = lines.filter(r => !logged.state || kind(r) === logged.state), at = wanted ? fits.findIndex(r => [r, ...r.more].some(x => x.n === wanted)) : logged.start, start = at > 0 && at < fits.length ? at - at % LOG_MANY : 0;
    for (const r of lines) states[kind(r)] = (states[kind(r)] || 0) + 1;
    return { ...now, states, start, ahead: 0, count: fits.length, rows: fits.slice(start, start + LOG_MANY) };
  };
  const look = async () => ours === 'faults' ? errors() : ahead(await get('log', query(wanted && { one: wanted })));
  const read = async () => {
    const n = ++asked, now = await look();
    if (mine !== turn || n !== asked) return;   // somebody has turned the page meanwhile
    logged.start = now.start;
    draws(now);
  };
  /** Draws what is another one: whoever reads or marks something in a record is not disturbed by the time of an answer. */
  const draws = now => {
    const pulse = JSON.stringify([now.servers, now.names]), rest = JSON.stringify([{ ...now, servers: Object.entries(now.servers).map(([id, a]) => id + a.code) }, logged]);
    data = { ...now, names: { ...own.names_of, ...now.names } };
    if (pulse !== answers && !trying.size) { drawServers(); answers = pulse; }
    if (rest !== before) draw(); else tick();
    before = rest;
    if (wanted) { const n = wanted, row = [...list.querySelectorAll('[data-row]')].find(x => x.dataset.row === String(n)) || list.querySelector('li.open'); wanted = 0; if (row) row.scrollIntoView({ block: 'center' }); else tell(t('log_no_record')); }
  };
  /** While it is read: the other book stays until this one is there, and only who comes from elsewhere sees the empty shape. */
  const slow = setTimeout(() => {
    const old = page.querySelector('.log-book');
    if (!old) { put(mine, logWaiting()); return; }
    old.setAttribute('aria-busy', 'true');
    for (const a of page.querySelectorAll('.log-over .tabs a')) if (a.getAttribute('href') === '#/log/' + ours) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    put(mine, ...page.childNodes);
  }, 220);
  let first;
  try { [first, own] = await Promise.all([look(), get('settings')]); } finally { clearTimeout(slow); }
  if (mine !== turn) return;
  logged.start = first.start;
  put(mine, h('div', { class: 'wrap log-page' }, heading(t('log'), t('log_intro'), taking), servers, h('div', { class: 'log-over' }, tabs, h('div', { class: 'log-sieve' }, seek(words), opens(programs))), marks, list, foot));
  draws(first);
  quietly(count);
  if (ours === 'faults') { await post('log-seen'); counted = 0; window.count('log'); }
  every(8, mine, async () => { await read(); if (++looks % 5 === 0) await count(); });
}
