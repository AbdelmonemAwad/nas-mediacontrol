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

// The two books of the desk: what was asked of it and what came of that, and what went wrong and why.

const logged = { book: 'deeds', state: '', program: '', words: '', start: 0 };
const LOG_STATES = { deeds: ['runs', 'done', 'odd', 'part', 'refused', 'failed', 'broken', 'stopped'], faults: ['now', 'over', 'order'] };
const LOG_TONE = { runs: 'l', done: '', odd: 'w', part: 'w', refused: 'w', failed: 'b', broken: 'b', stopped: 'o' };

/** Why something ended as it did. The book has words of its own for some, the rest is said as everywhere on the page. */
function logReason(r) {
  const groups = r.tool ? ['log_reasons', 'why', 'errors', 'cannot'] : ['log_reasons', 'errors', 'cannot', 'why', 'app_said'], group = groups.find(g => of(g, r.code) !== r.code);
  return r.code && r.code !== 'other' && group ? of(group, r.code).replace('{detail}', r.detail || t('log_program')) : '';
}
const logHelp = (r, name) => of('log_help', r.code) === r.code ? '' : of('log_help', r.code).replaceAll('{name}', name || t('log_program'));
const lasted = seconds => seconds < 10 ? t('log_moment', { count: Number(seconds.toFixed(seconds < 1 ? 2 : 1)) }) : length(seconds);

/** What an entry is about, in one line. */
function logTitle(r, names) {
  if (!r.what) return [of('faults', r.code) === r.code ? of('faults', 'other') : of('faults', r.code), r.server && [t('comma'), bdi(names[r.server] || r.server)]];
  if (r.what === 'app') return [of('app_acts', r.act), t('comma'), bdi(names[r.server] || r.server)];
  if (r.what === 'run') return [bdi(names[r.tool] || r.tool), r.act_name && [t('comma'), r.act_name]];
  const about = r.what.startsWith('torrent') ? '' : names[r.tool] || names[r.server] || r.tool || r.server;
  return [of('deeds', r.what) === r.what ? of('deeds', 'other') : of('deeds', r.what), about && [t('comma'), bdi(about)]];
}
/** The name of what it was done with. A book is told by its own name. */
const logAbout = r => r.what === 'log_cleared' ? of('log_books', r.title) : r.title;
const logSays = (r, names) => logTitle(r, names).flat(9).filter(Boolean).map(x => x.textContent ?? x).join('');

/** One entry as lines of plain text, for the file and for whoever is asked for help. */
function logLines(r, names) {
  const day = at => new Date(at * 1000).toLocaleString('sv-SE'), kind = r.what ? of('log_states', r.state) : of('log_states', r.lasts && !r.over ? 'now' : 'over');
  return [`${day(r.at)}  #${r.n}  [${kind}]  ${logSays(r, names)}${r.title ? '  ' + logAbout(r) : ''}${r.count > 1 ? `  (${r.count})` : ''}`, r.code && `    ${t('log_reason')}: ${logReason(r) || r.code}`,
    `    ${[r.what || 'fault', r.code, r.detail, r.place, r.act, r.outcome, r.exit && 'exit ' + r.exit, r.times > 1 && 'x' + r.times, r.last && 'last ' + day(r.last), r.over && 'over ' + day(r.over), r.end && 'end ' + day(r.end), r.deed && 'operation ' + r.deed].filter(Boolean).join(' | ')}`,
    ...r.rows.map(x => `    - ${x.title}: ${of('log_states', x.state)}${x.code ? ' | ' + (logReason({ ...x, tool: '' }) || x.code) : ''}`)].filter(Boolean).join('\n');
}

async function logPage(mine, book, one) {
  if (LOG_STATES[book]) { if (book !== logged.book || one) Object.assign(logged, { book, state: '', program: '', words: '', start: 0 }); }
  let data, before = '', answers = '', asked = 0, wanted = Number(one) || 0;
  const open = new Set(wanted ? [wanted] : []), unfolded = new Set(), servers = h('div'), tools = h('div'), list = h('ul', { class: 'book' }), foot = h('div', { class: 'row' });
  const query = more => ({ book: logged.book, state: logged.state, program: logged.program, words: logged.words, start: logged.start, ...more });
  const change = async what => { Object.assign(logged, { start: 0 }, what); open.clear(); unfolded.clear(); await read(); };

  const drawServers = () => {
    const rows = Object.entries(data.servers);
    swap(servers, rows.length > 0 && h('section', { class: 'answers' }, h('h2', {}, t('log_servers')), h('ul', {}, rows.map(([id, a]) => {
      const broke = a.broke && a.broke.over && a.broke, name = data.names[id] || titled(id);
      return h('li', { 'data-row': id }, h('i', { class: 'dot ' + (a.code ? 'b' : a.at ? '' : 'o') }), h('div', {}, h('b', {}, h('a', { href: '#/app/' + id }, bdi(name))), ' ', h('span', { class: a.code ? 'bad' : 'dim' }, a.code ? of('faults', a.code) : a.at ? t('log_answers') : t('log_unasked')),
        h('div', { class: 'xs faint' }, a.code ? t('log_since', { at: moment(a.since) }) : a.usual !== null && a.at ? t('log_speed', { usual: lasted(a.usual), worst: lasted(a.worst) }) : a.at ? t('log_answered', { at: moment(a.at) }) : ''),
        broke && h('div', { class: 'xs faint' }, h('a', { class: 'link', href: `#/log/faults/${broke.n}` }, t('log_broke', { from: moment(broke.at), length: lasted(Math.max(1, broke.over - broke.at)) })))));
    }))));
  };
  const drawTools = () => {
    const had = document.activeElement?.type === 'search' && tools.contains(document.activeElement) && document.activeElement;
    const words = h('input', { type: 'search', class: 'inp small', placeholder: t('log_words'), 'aria-label': t('log_words'), value: had ? had.value : logged.words, oninput: () => { clearTimeout(words.wait); words.wait = setTimeout(() => { if (mine === turn) change({ words: words.value }).catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }); }, 350); } });
    swap(tools, h('div', { class: 'chips', role: 'group', 'aria-label': t('torrent_state') }, ['', ...LOG_STATES[logged.book]].filter(s => !s || data.states[s] || s === logged.state).map(s => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(logged.state === s), onclick: doing(() => change({ state: s })) }, of('log_states', s || 'all'), h('span', { class: 'n' }, number(data.states[s || 'all'] || 0))))),
      h('div', { class: 'sieve two' }, words, h('select', { class: 'inp small', name: 'program', 'aria-label': t('log_program'), onchange: e => change({ program: e.target.value }).catch(error => { if (!(error instanceof Wrong)) throw error; tell(error.message); }) }, h('option', { value: '' }, t('log_all_programs')), data.programs.map(p => h('option', { value: p, selected: p === logged.program }, data.names[p] || p)))));
    if (had) { const now = tools.querySelector('input[type=search]'); now.focus(); now.setSelectionRange(now.value.length, now.value.length); }
  };
  const fact = (name, value) => value && h('div', {}, h('dt', {}, t(name)), h('dd', {}, value));
  const more = r => {
    const name = data.names[r.server] || data.names[r.tool] || '', help = logHelp(r, name), took = r.end && r.end - r.at;
    return h('div', { class: 'peek' }, data.tools.includes(r.tool) && h('p', { class: 'todo' }, h('a', { class: 'link', href: '#/tool/' + r.tool }, t('log_tool', { name }))), help && h('p', { class: 'todo' }, h('b', {}, t('log_do')), ' ', help, r.server && data.servers[r.server] && [' ', h('a', { class: 'link', href: '#/app/' + r.server }, t('log_go', { name }))]),
      h('dl', { class: 'facts' }, fact('log_who', r.what && of('log_by', r.by)), fact(r.what ? 'log_begun' : 'log_first', h('span', { class: 'n' }, new Date(r.at * 1000).toLocaleString(place(), { dateStyle: 'medium', timeStyle: 'medium', hourCycle: 'h23' }))), fact('log_ended', r.what && r.end && moment(r.end)), fact('log_took', took > 0 && lasted(took)),
        fact('log_last', !r.what && r.times > 1 && moment(r.last || r.at)), fact('log_times', !r.what && r.times > 1 && number(r.times)), fact('log_over', !r.what && r.lasts && r.over && moment(r.over)), fact('log_number', h('span', { class: 'n' }, r.n)), r.deed && fact('log', h('a', { class: 'link', href: `#/log/deeds/${r.deed}` }, t('log_deed', { n: r.deed })))),
      r.rows.length > 0 && h('div', { class: 'did' }, h('h3', {}, t('log_parts')), h('ul', {}, r.rows.map(x => h('li', {}, h('i', { class: 'dot ' + LOG_TONE[x.state] }), h('div', {}, h('span', { class: 'name', dir: 'auto' }, x.title), h('div', { class: 'xs dim' }, of('log_states', x.state), x.code && logReason({ ...x, tool: '' }) && [t('comma'), logReason({ ...x, tool: '' })])))))),
      h('details', { class: 'fold', open: unfolded.has(r.n), ontoggle: e => { if (e.target.open) unfolded.add(r.n); else unfolded.delete(r.n); } }, h('summary', {}, t('log_technical')), copy(logLines(r, data.names))));
  };
  const row = r => {
    const reason = logReason(r) || (r.what === 'run' ? r.code : ''), shown = open.has(r.n), kind = r.what ? r.state : r.lasts && !r.over ? 'now' : 'over';
    return h('li', { 'data-row': r.n, class: shown && 'open' }, h('button', { type: 'button', class: 'line', 'aria-expanded': String(shown), onclick: () => { if (shown) open.delete(r.n); else open.add(r.n); draw(); } },
      h('i', { class: 'dot ' + (r.what ? LOG_TONE[r.state] : kind === 'now' ? 'b' : 'w') }), h('span', { class: 'what' }, h('b', {}, logTitle(r, data.names)), r.title && h('span', { class: 'name', dir: 'auto' }, logAbout(r)), r.count > 1 && h('span', { class: 'xs faint n' }, `× ${number(r.count)}`), reason && h('span', { class: 'why' }, reason)),
      h('span', { class: 'xs how' }, of('log_states', kind), r.times > 1 && h('span', { class: 'n faint' }, ` × ${number(r.times)}`)), h('span', { class: 'xs faint n when' }, moment(r.last || r.at)), icon('more')), shown && more(r));
  };
  const draw = () => {
    drawTools();
    swap(list, data.rows.length ? data.rows.map(row) : h('li', { class: 'dim empty' }, t(logged.book === 'faults' && !logged.words && !logged.program && !logged.state ? 'log_no_faults' : 'log_none')));
    const to = data.start + data.rows.length;
    swap(foot, data.count > data.rows.length && h('span', { class: 'sm dim n' }, t('from_to', { from: number(data.start + 1), to: number(to), all: number(data.count) })), data.start > 0 && button(t('before_these'), async () => { logged.start = Math.max(0, data.start - 50); await read(); window.scrollTo(0, 0); }, { class: 'btn small' }), to < data.count && button(t('after_these'), async () => { logged.start = to; await read(); window.scrollTo(0, 0); }, { class: 'btn small' }),
      data.count > 0 && button(t('log_save'), save, { class: 'btn small quiet' }), data.states.all > 0 && button(t('log_clear'), async () => { if (!await ask(t('log_clear_ask', { book: of('log_books', logged.book) }), t('log_clear'))) return; await post('log-clear', { book: logged.book, confirm: true }); tell(t('log_cleared')); await change({ state: '', program: '', words: '' }); }, { class: 'btn small quiet bad' }));
  };
  const save = async () => {
    const all = await get('log', query({ all: 1, start: 0 })), text = all.rows.map(r => logLines(r, all.names)).join('\n\n') + '\n', link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob(['\ufeff' + text], { type: 'text/plain;charset=utf-8' }));
    link.download = `library-desk-${logged.book}-${new Date().toLocaleDateString('sv-SE')}.txt`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  };
  const read = async () => {
    const n = ++asked, now = await get('log', query(wanted && { one: wanted }));
    if (mine !== turn || n !== asked) return;   // somebody has turned the page meanwhile
    logged.start = now.start;
    show(now);
    if (wanted) { list.querySelector(`[data-row="${wanted}"]`)?.scrollIntoView({ block: 'center' }); wanted = 0; }
  };
  /** Draws what is another one: whoever reads or marks something in an entry is not disturbed by the time of an answer. */
  const show = now => {
    const servers = JSON.stringify([now.servers, now.names]), rest = JSON.stringify([{ ...now, servers: Object.keys(now.servers) }, logged]);
    data = now;
    if (servers !== answers) drawServers();
    if (rest !== before) draw();
    answers = servers; before = rest;
  };
  const first = await get('log', query(wanted && { one: wanted }));
  if (mine !== turn) return;
  logged.start = first.start;
  put(mine, h('div', { class: 'wrap' }, heading(t('log'), t('log_intro')), servers, h('div', { class: 'tabs in', role: 'group', 'aria-label': t('log') }, Object.keys(LOG_STATES).map(b => h('a', { href: '#/log/' + b, 'aria-current': b === logged.book && 'page' }, of('log_books', b)))), tools, list, foot));
  show(first);
  if (wanted) { list.querySelector(`[data-row="${wanted}"]`)?.scrollIntoView({ block: 'center' }); wanted = 0; }
  if (logged.book === 'faults') { await post('log-seen'); counted = 0; count('log'); }
  every(8, mine, read);
}
