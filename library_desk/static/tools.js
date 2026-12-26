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

// The tools: what each does, when it runs and what came of it; setting one up inside the desk; adding another.

async function start(tool, action) {
  if (action.effect === 'changes' && !await ask(t('confirm_changes', { action: action.label, changes: tool.changes || tool.about }), t('start'))) return false;
  if (action.effect === 'deletes' && !await ask(t('confirm_deletes', { name: tool.id }), t('start'), tool.id)) return false;
  await post('run', { id: tool.id, action: action.id, confirm: action.effect === 'deletes' ? tool.id : true });
  return true;
}
const busy = tool => ['running', 'starting', 'waiting'].includes(tool.state);
const stop = async tool => { if (tool.stop_warning && !tool.installing && !await ask(tool.stop_warning, t('stop'))) return; await post('stop', { id: tool.id }); };

function field(label, given, help) {
  const { options, class: more = '', ...rest } = given, looks = { ...rest, class: 'inp ' + more };
  const input = options ? h('select', looks, options.map(([value, text]) => h('option', { value, selected: value === given.value }, text))) : rest.rows ? h('textarea', looks) : h('input', looks);
  return h('label', {}, h('b', {}, label), help && h('span', { class: 'help' }, help), input);
}
const tick = (label, given, help) => h('label', { class: 'sw' }, h('span', {}, h('b', {}, label), help && h('span', { class: 'help' }, help)), h('input', { type: 'checkbox', role: 'switch', ...given }));
const copy = (text, label) => h('div', { class: 'copy' }, label && h('div', { class: 'sm dim' }, label), h('pre', { class: 'log' }, text), h('div', { class: 'row' }, button(t('copy'), async () => {
  const box = h('textarea', { class: 'ltr', readonly: true, value: text });   // the clipboard of the browser is closed to a page without https
  if (navigator.clipboard) await navigator.clipboard.writeText(text);
  else { document.body.append(box); box.select(); document.execCommand('copy'); box.remove(); }
  tell(t('copied'));
}, { class: 'btn small' })));

/** Somebody else's program is set up only by who knows the password, not by who happens to sit in front of the page. */
function sworn(text, yes) {
  return new Promise(done => {
    const word = h('input', { type: 'password', class: 'inp', autocomplete: 'current-password', required: true, 'aria-label': t('password') });
    const box = h('dialog', {}, h('form', { method: 'dialog', onsubmit: e => { e.preventDefault(); box.close('yes'); } }, h('p', {}, text), h('label', {}, h('b', {}, t('password')), word), h('div', { class: 'row' }, h('button', { class: 'btn go' }, yes), h('button', { type: 'button', class: 'btn', onclick: () => box.close('') }, t('cancel')))));
    box.addEventListener('close', () => { box.remove(); done(box.returnValue === 'yes' ? word.value : ''); });
    document.body.append(box);
    box.showModal();
  });
}

const PAINTS = ['#2f6f9f', '#7a5aa6', '#3d7a3d', '#8a6d1f', '#23707a', '#a3483b'], MARKS = { 'library-check': ['fix', '#0d5f52'], kometa: ['K', '#b4572e'], imagemaid: ['I', '#7a5aa6'] };
function badge(tool) {
  const [sign, paint] = MARKS[tool.id] || [tool.name[0].toUpperCase(), PAINTS[[...tool.id].reduce((n, c) => n + c.charCodeAt(0), 0) % PAINTS.length]];
  return h('span', { class: 'mark', css: { background: paint }, 'aria-hidden': 'true' }, sign.length > 1 ? icon(sign) : sign);
}
const DOTS = { live: 'l', good: '', warn: 'w', bad: 'b', soft: 'o' };
const dot = tool => h('span', { class: 'dot ' + (DOTS[TONE[tool.state] || 'soft']) });

/** One line about a tool: what it does now, or when it did it last and does it next. */
function lately(tool) {
  if (tool.installing) return t('installing', { step: tool.installing.step });
  if (!tool.on && tool.state === 'off') return t('not_used');
  if (tool.since) return sentence('running_since', { time: clock(tool.since) });
  if (['setup', 'waiting', 'not_connected', 'not_installed', 'unreadable', 'unread', 'look', 'down', 'up', 'unknown'].includes(tool.state) || !tool.last) return of('states', tool.state);
  return [of('states', tool.last.state), t('comma'), moment(tool.last.started || tool.last.asked)];
}

const canInstall = tool => tool.project && !tool.inside && !(tool.on && !['not_connected', 'not_installed', 'off'].includes(tool.state));

async function toolsPage(mine) {
  let before = '';
  const card = tool => h('li', { class: 'tool', 'data-row': tool.id }, h('div', { class: 'tt' }, badge(tool), h('div', {}, h('h3', {}, h('a', { href: '#/tool/' + tool.id }, bdi(tool.name))), h('span', { class: 'xs faint' }, tool.project ? latin(tool.project) : t('part_of_desk')))), h('p', { class: 'sm dim' }, tool.about),
    h('div', { class: 'ft' }, dot(tool), h('span', {}, lately(tool)), canInstall(tool) && !tool.installing && !busy(tool) && h('a', { class: 'btn small', href: '#/tool/' + tool.id }, t('install')), tool.next && h('span', { class: 'next' }, icon('clock'), next(tool.next))));
  const draw = async () => {
    const data = await get('home'), same = JSON.stringify({ ...data, now: 0, clock: 0 });
    if (mine !== turn || same === before) return;
    const waiting = data.tools.filter(canInstall), used = data.tools.filter(x => x.on && !waiting.includes(x)), rest = data.tools.filter(x => !x.on && !waiting.includes(x));
    const address = h('input', { class: 'inp ltr', name: 'address', placeholder: 'https://github.com/…', 'aria-label': t('address_github'), inputmode: 'url', required: true });
    if (page.querySelector('.addgit input:focus')) return;   // somebody is writing
    before = same;
    put(mine, h('div', { class: 'wrap' }, heading(t('tools'), t('tools_text'), h('div', { class: 'row only-phone' }, h('a', { class: 'btn small', href: '#/space' }, icon('disk'), t('space')), h('a', { class: 'btn small', href: '#/settings' }, icon('gear'), t('settings')))), h('ul', { class: 'tools' }, used.map(card)),
      waiting.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('ready_to_install'))), h('ul', { class: 'tools' }, waiting.map(card))),
      h('form', { class: 'addgit', onsubmit: e => { e.preventDefault(); go('#/add/' + encodeURIComponent(address.value.trim())); } }, h('div', {}, h('h3', {}, t('add_git')), h('p', { class: 'sm dim' }, t('add_git_text'))), address, h('button', { class: 'btn' }, t('read'))),
      rest.length > 0 && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('not_used'))), h('ul', { class: 'tools' }, rest.map(card)))));
  };
  await draw();
  every(5, mine, draw);
}

// ---- one tool

async function toolPage(mine, id) {
  let tool = await get('tool', { id });
  const top = h('div'), output = h('pre', { class: 'log', tabindex: '0' }), log = h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('output'))), output), runs = h('section', { class: 'sec' }), result = h('section', { class: 'result' });
  // The page is made for one state. In another one it is made anew, but not while somebody is filling something in.
  const shape = () => [tool.connected, tool.on, !!tool.fell, tool.kind, tool.inside?.version, tool.inside?.at, !!tool.installing].join(), made = shape();
  let drawn = '';
  const again = async () => {
    tool = await get('tool', { id });
    if (mine !== turn) return;
    if (shape() !== made && !page.querySelector('form.changed, form input:not([type=checkbox]):focus')) { show(true); return; }
    await draw();
  };
  const draw = async () => {
    const now = JSON.stringify({ ...tool, clock: 0 });
    if (now !== drawn) { drawn = now; drawTool(); }
    if (tool.kind === 'link' || !tool.on && tool.state === 'off' && !tool.installing) { log.hidden = true; return; }
    const said = await get('output', { id }), low = output.scrollTop + output.clientHeight > output.scrollHeight - 30;
    log.hidden = !said.text;
    if (output.textContent !== said.text) { output.textContent = said.text; if (low) output.scrollTop = output.scrollHeight; }
  };
  const drawTool = () => {
    const last = tool.last, runnable = tool.on && !busy(tool) && !tool.installing;
    swap(top, h('div', { class: 'head' }, badge(tool), h('div', {}, h('h1', {}, bdi(tool.name)), h('p', {}, tool.about)), h('div', { class: 'row end' }, busy(tool) && !(tool.state === 'running' && !tool.connected && !tool.installing) ? button([icon('stop'), t('stop')], async () => { await stop(tool); await again(); })
      : runnable && tool.actions.filter(a => a.offered).map((a, i) => button([!i && icon('play'), a.label], async () => { if (await start(tool, a)) await again(); }, { class: i ? 'btn' : 'btn go' })), tool.page && h('a', { class: 'btn', href: tool.page, target: '_blank', rel: 'noopener noreferrer' }, icon('open'), t('open_page')),
      !tool.on && !canInstall(tool) && button(t('turn_on'), async () => { await post('configure', { id, on: true }); await again(); }, { class: 'btn go' }))));
    const lines = tool.installing ? [1, 2, 3, 4].map(n => [n < tool.installing.step ? 'check' : n === tool.installing.step ? 'clock' : '', t('install_step_' + n), n === tool.installing.step ? latin(tool.installing.line.replace(/^step \d of 4: /, '')) : ''])
      : [...(last?.state === 'failed' ? last.facts : tool.facts).map(f => [last?.state === 'failed' ? 'cross' : 'check', f.label, bdi(number(f.value))]), tool.open > 0 && ['fix', h('a', { class: 'link', href: '#/fix' }, t('open_count', { count: number(tool.open) })), '']].filter(Boolean);
    swap(result, h('h2', {}, tool.installing ? t('installing_title', { name: tool.name }) : tool.since ? sentence('running_since', { time: clock(tool.since) }) : last ? [t('last'), ': ', moment(last.started || last.asked), last.started && last.ended ? [t('comma'), length(last.ended - last.started)] : ''] : t('never_ran')),
      !tool.installing && h('p', { class: 'dim' }, state(tool.state), last?.why ? [' ', of('why', last.why)] : '', tool.waits_for && [' ', sentence('waits_for', { name: tool.waits_for })], tool.slow && [' ', t('takes_long')]), lines.length > 0 && h('ul', { class: 'steps' }, lines.map(([sign, text, more]) => h('li', { class: sign === 'cross' ? 'ended' : sign ? '' : 'later' }, sign ? icon(sign) : h('i'), h('span', {}, text), h('span', { class: 'dim n' }, more)))));
    runs.hidden = tool.runs.length < 2;
    swap(runs, h('header', {}, h('h2', {}, t('history'))), h('div', { class: 'scroll' }, h('table', { class: 'cmp runs' }, tool.runs.map(r => h('tr', {}, h('td', {}, moment(r.started || r.asked)), h('td', {}, state(r.state)), h('td', {}, r.action === 'install' ? t('install_run') : r.action, ' ', h('span', { class: 'faint' }, of('by', r.by))),
      h('td', { class: 'dim' }, r.started && r.ended ? length(r.ended - r.started) : '', r.why ? ' ' + of('why', r.why) : '', r.exit ? ` (${r.exit})` : ''))))));
  };
  const form = (title, parts, save, given = {}) => {
    const said = h('p', { class: 'answer', role: 'status' }), touched = () => box.classList.add('changed');
    const box = h('form', { class: 'form', oninput: touched, onchange: touched, onsubmit: doing(async () => { await save(box.elements); box.classList.remove('changed'); said.className = 'answer good'; said.textContent = t('saved'); await again(); }, said) }, parts, h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save'))), said);
    return h('section', { class: 'part', ...given }, h('h2', {}, title), box);
  };
  const planned = tool.actions.filter(a => a.effect !== 'deletes'), plan = tool.schedule, here = clock(Date.now() / 1000), late = Math.abs(minutesOf(here) - minutesOf(tool.clock)), lives = tool.on && !tool.installing;
  const main = [result, tool.fell && h('section', { class: 'sec' }, h('header', {}, h('h2', {}, t('fell_title'))), h('p', {}, t('fell_text')), tool.fell.map(f => h('p', {}, t('fell_row', { label: f.label, was: number(f.was), now: number(f.now) }))),
      h('div', { class: 'row' }, button(t('take'), async () => { await post('held', { tool: id, accept: true }); await again(); }), button(t('drop'), async () => { await post('held', { tool: id, accept: false }); await again(); }))),
    tool.project && !tool.inside && !tool.installing && installPart(tool, again), log, runs,
    tool.files && h('details', { class: 'fold' }, h('summary', {}, t('files_title')), h('p', {}, t('files_text')), copy(tool.files.map(f => '      - url: ' + f).join('\n')), h('p', { class: 'dim sm' }, t('files_note'))),
    tool.ignore && h('details', { class: 'fold' }, h('summary', {}, t('import_title')), h('p', {}, t('import_text')), h('label', {}, t('import_choose'), ' ', h('input', { type: 'file', accept: '.json,application/json', onchange: async e => {
      try { tell(t('imported', { count: (await post('import', { tool: id, table: JSON.parse(await e.target.files[0].text()) })).count })); } catch (error) { tell(error instanceof Wrong ? error.message : of('errors', 'not_a_list')); }
      e.target.value = '';
    } }))),
    tool.compose && h('details', { class: 'fold', open: tool.on && !tool.connected && !tool.project }, h('summary', {}, t(tool.connected ? 'connected_title' : 'connect_title')), h('p', {}, t('connect_text')), h('ol', {}, [1, 2, 3].map(n => h('li', {}, t('connect_' + n)))), !tool.on && h('div', { class: 'row' }, button(t('turn_on'), async () => { await post('configure', { id, on: true }); await again(); })),
      h('div', { class: 'row' }, h('a', { class: 'btn small', href: '/runner.sh', download: 'runner.sh' }, t('download'))), copy(tool.compose, t('lines')), h('p', { class: 'dim sm' }, t('connect_note')), button(t('new_token'), async () => { if (await ask(t('new_token_ask'), t('new_token'))) { await post('token', { id }); show(); } }, { class: 'btn small quiet' })),
    tool.watch && h('details', { class: 'fold', open: !!tool.log }, h('summary', {}, t('log_title')), form('', [h('p', { class: 'dim' }, t('log_text')), field(t('log_path'), { name: 'log', value: tool.log, class: 'ltr', placeholder: '/volume1/docker/kometa/config/logs/meta.log' })], async f => { if (!tool.on) await post('configure', { id, on: true }); await post('configure', { id, log: f.log.value }); })),
    tool.published && h('details', { class: 'fold' }, h('summary', {}, t('published_title')), h('p', {}, t('published_text')), copy(tool.published))];
  const beside = [lives && tool.settings.length > 0 && form(t('tool_settings'), tool.settings.map(s => s.type === 'switch' ? tick(s.label, { name: s.key, checked: s.value === 'true' }, s.help)
      : field(s.label, { name: s.key, value: s.value, ...(s.type === 'choice' ? { options: s.choices.map(c => [c, c]) } : s.type === 'secret' ? { type: 'password', class: 'ltr', autocomplete: 'off', placeholder: s.set ? '••••••••' : '' } : { type: s.type === 'number' ? 'number' : 'text', min: s.min, max: s.max, dir: 'auto' }) }, [s.help, s.set ? ' ' + t('secret_set') : ''])),
      f => post('configure', { id, values: Object.fromEntries(tool.settings.map(s => [s.key, s.type === 'switch' ? f[s.key].checked : f[s.key].value])) })),
    lives && planned.length > 0 && form(t('schedule'), [tick(t('schedule_on'), { name: 'on', checked: plan.on }, late > 5 && late < 1435 ? t('clock_differs', { time: tool.clock, here }) : ''), planned.length > 1 && field(t('what'), { name: 'action', value: plan.action, options: planned.map(a => [a.id, a.label]) }), field(t('time'), { type: 'time', name: 'time', value: plan.time, required: true, class: 'n' }),
      h('fieldset', {}, h('legend', {}, t('days')), h('div', { class: 'days7' }, [0, 1, 2, 3, 4, 5, 6].map(d => h('label', {}, h('input', { type: 'checkbox', name: 'day' + d, checked: plan.days.includes(d) }), h('span', {}, of('weekdays', d))))))],
      f => post('configure', { id, schedule: { on: f.on.checked, action: planned.length > 1 ? f.action.value : planned[0].id, time: f.time.value, days: [0, 1, 2, 3, 4, 5, 6].filter(d => f['day' + d].checked) } })),
    tool.inside && !tool.installing && insidePart(tool, again),
    h('div', { class: 'part foot' }, tool.home && h('p', { class: 'sm link' }, out(tool.home, t('project'))), tool.written_for && h('p', { class: 'sm dim' }, t('written_for', { version: tool.written_for })), h('div', { class: 'row' }, tool.on && tool.kind !== 'program' && button(t('stop_using'), async () => { await post('configure', { id, on: false }); await again(); }, { class: 'btn small quiet' }),
      !tool.shipped && button(t('remove'), async () => { if (await ask(t('remove_ask', { name: tool.name }), t('remove'))) { await post('remove', { id }); go('#/tools'); } }, { class: 'btn small quiet bad' })))];
  put(mine, h('div', { class: 'wrap' }, h('a', { class: 'btn quiet small up show', href: '#/tools' }, icon('back'), t('tools')), top, h('div', { class: 'toolpage' }, h('div', {}, main), h('div', { class: 'beside' }, beside))));
  await draw();
  output.scrollTop = output.scrollHeight;
  every(tool.installing || busy(tool) ? 2 : 4, mine, again);
}
const minutesOf = text => Number(text.slice(0, 2)) * 60 + Number(text.slice(3, 5));

async function install(tool, newest) {
  let password;
  if (!tool.shipped && !(password = await sworn(t('install_ask_other', { name: tool.name }), t('install')))) return false;
  if (tool.shipped && !await ask(t(newest ? 'update_ask' : 'install_ask', { name: tool.name, repository: tool.recipe.repository }), t(newest ? 'update' : 'install'))) return false;
  await post('install', { id: tool.id, newest: !!newest, password });
  return true;
}
function installPart(tool, again) {
  const needs = tool.recipe.lacks;
  return h('section', { class: 'offer' }, h('h2', {}, t('install_title')), h('p', {}, t('install_text')), h('ul', { class: 'steps' }, [[t('install_from'), latin(tool.recipe.repository + (tool.recipe.version ? ' ' + tool.recipe.version : ''))], tool.recipe.uses.length && [t('install_reads'), latin(tool.recipe.uses.map(s => s[0].toUpperCase() + s.slice(1)).join(', '))], tool.recipe.changes && [t('tool_changes'), tool.recipe.changes]].filter(Boolean).map(([a, b]) => h('li', {}, icon('check'), h('span', {}, a), h('span', { class: 'dim' }, b)))),
    tool.on && tool.connected && h('p', { class: 'warn' }, t('install_twice')), h('div', { class: 'row' }, button(t('install'), async () => { if (await install(tool)) await again(); }, { class: 'btn go' })), needs.length ? h('p', { class: 'sm dim' }, t('install_needs', { name: needs.map(s => s[0].toUpperCase() + s.slice(1)).join(', ') })) : '');
}
function insidePart(tool, again) {
  const i = tool.inside;
  return h('section', { class: 'part' }, h('h2', {}, t('inside_title')), h('p', { class: 'sm dim' }, latin(i.version), t('comma'), size(i.size), t('comma'), moment(i.at)), !i.fits && h('p', { class: 'warn' }, t('install_again')), h('div', { class: 'row' }, !i.fits && button(t('install'), async () => { if (await install(tool)) await again(); }, { class: 'btn small go' }), button(t('update'), async () => { if (await install(tool, true)) await again(); }, { class: 'btn small' }),
    i.before && button(t('give_back', { version: i.before }), async () => { await post('give-back', { id: tool.id }); show(true); }, { class: 'btn small' }), button(t('uninstall'), async () => {
      const all = h('input', { type: 'checkbox' });
      if (!await ask([t('uninstall_ask', { name: tool.name }), h('label', { class: 'check' }, all, h('span', {}, t('uninstall_all')))], t('uninstall'))) return;
      await post('uninstall', { id: tool.id, everything: all.checked }); show(true);
    }, { class: 'btn small quiet bad' })));
}

// ---- add a tool

async function addPage(mine, given = '') {
  const rest = h('div'), said = h('p', { class: 'answer', role: 'status' });
  let asked = 0;   // an answer that comes late does not replace a form that was opened since
  const address = h('input', { name: 'address', class: 'inp ltr', required: true, placeholder: 'https://github.com/…', inputmode: 'url', value: given, 'aria-label': t('address_github') });
  const form = h('form', { class: 'addgit', onsubmit: doing(async () => {
    const n = ++asked;
    said.className = 'answer dim'; said.textContent = t('loading');
    const found = await post('read', { address: address.value });
    said.textContent = '';
    if (n !== asked) return;
    if (found.here) { go('#/tool/' + found.id); return; }
    rest.replaceChildren(found.ready ? readyForm(found) : handForm(found.id, found.description, t(found.description.inside ? 'guess_inside' : 'guess_text')));
  }, said) }, h('div', {}, h('h3', {}, t('add_git')), h('p', { class: 'sm dim' }, t('add_git_text'))), address, h('div', { class: 'row tight' }, h('button', { class: 'btn go' }, t('read')), button(t('by_hand'), async () => { asked++; rest.replaceChildren(handForm('', {}, '')); })));
  put(mine, h('div', { class: 'wrap' }, h('a', { class: 'btn quiet small up show', href: '#/tools' }, icon('back'), t('tools')), heading(t('add'), t('add_intro')), form, said, rest));
  if (given) form.requestSubmit();
}

async function added(id, name, description) {
  await post('add', { id, description });
  tell(t('added', { name }));
  go('#/tool/' + id);
}

const will = actions => h('div', {}, h('h3', {}, t('will_run')), h('table', { class: 'cmp' }, actions.map(a => h('tr', {}, h('td', {}, a.label), h('td', {}, h('code', { class: 'ltr' }, Array.isArray(a.command) ? a.command.join(' ').replace('{python}', 'python') : a.command)), h('td', {}, of('effects', a.effect))))), h('p', { class: 'dim sm' }, t('said_by_author')));

function readyForm(found) {
  const d = found.description, said = h('p', { class: 'answer', role: 'alert' }), id = h('input', { class: 'inp ltr', value: found.id, required: true }), actions = d.install ? d.install.actions : d.actions;
  return h('section', { class: 'sec narrow' }, h('header', {}, h('h2', {}, bdi(d.name))), h('p', {}, d.about), d.changes && h('p', {}, h('b', {}, t('tool_changes') + ': '), d.changes), h('p', {}, t('ready_text')), actions.length > 0 && will(actions),
    h('form', { class: 'form', onsubmit: doing(() => added(id.value.trim(), d.name, found.table), said) }, h('label', {}, h('b', {}, t('tool_id')), h('span', { class: 'help' }, t('tool_id_help')), id), said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('add_it')))));
}

function handForm(id, guess, intro) {
  const said = h('p', { class: 'answer', role: 'alert' }), inside = guess.inside || {}, kinds = guess.inside || !guess.name ? ['desk', 'container', 'watch', 'link'] : ['container', 'desk', 'watch', 'link'];
  const kind = h('select', { name: 'kind', class: 'inp', onchange: () => fit() }, kinds.map(k => h('option', { value: k }, of('kinds', k)))), help = h('p', { class: 'dim sm' });
  const only = (kinds, part) => { part.dataset.kinds = kinds; return part; }, repository = (guess.home || '').replace(/^https:\/\/github\.com\//, '');
  const parts = [
    field(t('tool_name'), { name: 'name', value: guess.name || '', required: true, maxlength: 60 }), field(t('tool_id'), { name: 'id', value: id, class: 'ltr', required: true, pattern: '[a-z][a-z0-9\\-]*' }, t('tool_id_help')),
    field(t('about'), { name: 'about', value: guess.about || '', required: true, maxlength: 300 }), only('container watch link', field(t('home_address'), { name: 'home', value: guess.home || '', class: 'ltr', inputmode: 'url' })),
    only('desk', field(t('repository'), { name: 'repository', value: inside.repository || repository, class: 'ltr', placeholder: 'owner/project', 'data-need': '1' })), only('desk', field(t('requirements'), { name: 'requirements', value: inside.requirements ?? 'requirements.txt', class: 'ltr' }, t('requirements_help'))),
    only('desk', field(t('command'), { name: 'line', value: inside.command || '', class: 'ltr', placeholder: 'python main.py', 'data-need': '1' }, t('command_help'))), only('desk', field(t('variables'), { name: 'variables', rows: 4, class: 'ltr', placeholder: 'PLEX_URL={plex_url}\nPLEX_TOKEN={plex_key}' }, t('variables_help'))),
    only('container', field(t('image'), { name: 'image', value: guess.image || '', class: 'ltr', 'data-need': '1' })), only('container', field(t('command'), { name: 'command', value: guess.command || '', class: 'ltr', 'data-need': '1' }, guess.awkward ? t('awkward') : '')),
    only('container desk', field(t('effect'), { name: 'effect', value: 'changes', options: ['none', 'changes', 'deletes'].map(e => [e, of('effects', e)]) }, t('effect_help'))), only('container desk', field(t('changes'), { name: 'changes', 'data-need': '1', maxlength: 300 })),
    only('watch', field(t('started_text'), { name: 'started', class: 'ltr', maxlength: 200 }, t('started_help'))), only('container desk watch', field(t('finished_text'), { name: 'finished', class: 'ltr', maxlength: 200 }, t('plain_text'))), only('container desk watch', field(t('failed_text'), { name: 'failed', class: 'ltr', maxlength: 200 }, t('plain_text'))),
    only('link container watch', field(t('page'), { name: 'page', class: 'ltr', inputmode: 'url', placeholder: 'http://192.168.1.10:8080' }))];
  const fit = () => {
    help.textContent = of('kinds_help', kind.value);
    for (const part of parts) {
      if (!part.dataset.kinds) continue;
      part.hidden = !part.dataset.kinds.split(' ').includes(kind.value);
      const input = part.querySelector('input, select, textarea');
      input.required = !part.hidden && (!!input.dataset.need || kind.value === 'link' && input.name === 'page');
    }
  };
  const form = h('form', { class: 'form', onsubmit: doing(async () => {
    const f = form.elements, table = { name: f.name.value, about: f.about.value }, k = kind.value;
    for (const key of k === 'desk' ? [] : ['home', 'page']) if (f[key].value.trim()) table[key] = f[key].value.trim();
    if (k !== 'link') table.result = Object.fromEntries((k === 'watch' ? ['started', 'finished', 'failed'] : ['finished', 'failed']).filter(n => f[n].value.trim()).map(n => [n, f[n].value.trim()]));
    if (k === 'watch') table.watch = { file: 'log' };
    if (k === 'container') Object.assign(table, { changes: f.changes.value, run: { in: 'container', image: f.image.value.trim() }, actions: [{ id: 'run', label: t('start'), command: f.command.value.trim(), effect: f.effect.value }] });
    if (k === 'desk') Object.assign(table, { changes: f.changes.value, home: 'https://github.com/' + f.repository.value.trim(), run: { in: 'desk' }, install: { repository: f.repository.value.trim(), requirements: f.requirements.value.trim(),
      env: Object.fromEntries(f.variables.value.split('\n').filter(l => l.includes('=')).map(l => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim()])) }, actions: [{ id: 'run', label: t('start'), command: f.line.value.trim(), effect: f.effect.value }] });
    await added(f.id.value.trim(), table.name, table);
  }, said) }, h('label', {}, h('b', {}, t('kind')), kind), help, parts, said, h('div', { class: 'row' }, h('button', { class: 'btn go' }, t('add_it'))));
  fit();
  return h('section', { class: 'sec narrow' }, intro && h('p', { class: 'dim' }, intro), form);
}

// ---- settings

async function settingsPage(mine) {
  const [data, log] = await Promise.all([get('settings'), get('journal')]);
  const section = (title, text, parts, save, more) => {
    const said = h('p', { class: 'answer', role: 'status' });
    const box = h('form', { class: 'form', onsubmit: doing(async () => { const words = await save(box.elements, said); if (words !== said) { said.className = 'answer good'; said.textContent = words || t('saved'); } }, said) }, parts, h('div', { class: 'row' }, h('button', { class: 'btn' }, t('save')), more && more(() => box.elements, said)), said);
    return h('section', { class: 'setting' }, h('div', {}, h('h2', {}, title), text && h('p', { class: 'dim sm' }, text)), box);
  };
  const languages = Object.entries(about.languages), PORTS = { radarr: 7878, sonarr: 8989, plex: 32400 };
  const server = name => {
    const s = data.servers[name], label = name[0].toUpperCase() + name.slice(1), films = h('fieldset', { hidden: name !== 'plex' });
    const offer = (rows, ticked) => films.replaceChildren(h('legend', {}, t('plex_films')), h('p', { class: 'help' }, t('plex_films_help')), ...rows.map(r => h('label', { class: 'check' }, h('input', { type: 'checkbox', name: 'film', value: r.id, checked: ticked.includes(r.id) }), h('span', { dir: 'auto' }, r.name))));
    if (name === 'plex') offer((s.films || []).map(f => ({ id: f, name: t('plex_number', { number: f }) })), s.films || []);
    const chosen = f => name === 'plex' ? { films: [...(f.film?.length === undefined ? [f.film].filter(Boolean) : f.film)].filter(x => x.checked).map(x => x.value) } : {};
    const test = async (f, said) => {
      said.className = 'answer dim'; said.textContent = t('loading');
      const found = await post('test', { server: name, url: f.url.value, key: f.key.value }), ticked = chosen(f).films;
      said.className = 'answer ' + (found.code === 'ok' ? 'good' : 'bad'); said.textContent = of('tests', found.code).replace('{detail}', found.detail);
      if (found.films) offer(found.films, ticked);
      return found;
    };
    return section(label, t('server_' + name), [field(t('server_url'), { name: 'url', value: s.url, class: 'ltr', inputmode: 'url', placeholder: 'http://127.0.0.1:' + PORTS[name] }),
      field(t(name === 'plex' ? 'plex_key' : 'server_key'), { name: 'key', type: 'password', class: 'ltr', autocomplete: 'off', placeholder: s.key_set ? '••••••••' : '' }, s.key_set ? t('key_set') : name === 'plex' ? t('plex_key_help') : ''), field(t('server_page'), { name: 'page', value: s.page, class: 'ltr', inputmode: 'url' }, t('server_page_help')), films],
      async (f, said) => { const kept = await post('settings', { [name]: { url: f.url.value, key: f.key.value, page: f.page.value, ...chosen(f) } }); f.key.value = ''; data.servers = kept.servers; await post('look');
        if (!f.url.value) return '';
        const found = await test(f, said);   // what was saved is tried at once, and what the server says stands below it
        if (name === 'plex' && found.films?.length && !chosen(f).films.length) return t('plex_none');
        said.prepend(t('saved') + '. ');
        return said; },
      (f, said) => button(t('test'), async () => { try { await test(f(), said); } catch (error) { said.className = 'answer bad'; said.textContent = error.message; } }));
  };
  put(mine, h('div', { class: 'wrap settings' }, heading(t('settings')), h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('language'))), h('div', { class: 'form' }, h('select', { class: 'inp', 'aria-label': t('language'), onchange: async e => { await post('settings', { language: e.target.value }); await speak(e.target.value); localStorage.setItem('desk-language', about.language); show(); } },
    languages.map(([id, name]) => h('option', { value: id, selected: id === about.language }, name))))),
    server('radarr'), server('sonarr'), server('plex'),
    section(t('space'), t('limit_text'), field(t('limit'), { name: 'limit', type: 'number', min: 50, max: 99, value: data.limit, class: 'n' }), f => post('settings', { limit: Number(f.limit.value) }).then(() => '')),
    section(t('collections'), t('collection_language_help'), field(t('collection_language'), { name: 'language', value: data.collection_language, options: languages }), f => post('settings', { collection_language: f.language.value }).then(() => '')),
    section(t('message'), t('message_text'), [tick(t('message_on'), { name: 'on', checked: data.message.on }), field(t('message_url'), { name: 'url', value: data.message.url, class: 'ltr', inputmode: 'url' }), field(t('time'), { name: 'time', type: 'time', value: data.message.time, required: true, class: 'n' })],
      f => post('settings', { message: { on: f.on.checked, url: f.url.value.trim(), time: f.time.value } }).then(() => ''), (f, said) => button(t('message_send_test'), async () => {
        await post('settings', { message: { on: f().on.checked, url: f().url.value.trim(), time: f().time.value } });
        const { sent } = await post('test-message'); said.className = 'answer ' + (sent ? 'good' : 'bad'); said.textContent = t(sent ? 'message_sent' : 'message_not_sent');
      })),
    section(t('reach'), '', [field(t('names'), { name: 'names', rows: 3, class: 'ltr', value: data.names.join('\n') }, t('names_help')), field(t('desk_address'), { name: 'address', value: data.address, class: 'ltr', placeholder: location.origin }, t('desk_address_help'))],
      f => post('settings', { names: f.names.value.split('\n'), address: f.address.value.trim() }).then(() => '')),
    section(t('access'), '', [password(t('old_password'), 'old'), password(t('new_password'), 'new')], async f => { enter(await post('password', { old: f.old.value, new: f.new.value })); f.old.value = f.new.value = ''; return t('changed_password'); }, () => [button(t('logout'), () => leave(false), { class: 'btn quiet' }), button(t('logout_everyone'), () => leave(true), { class: 'btn quiet' })]),
    h('section', { class: 'setting' }, h('div', {}, h('h2', {}, t('journal'))), h('details', { class: 'fold' }, h('summary', {}, t('show_them')), h('div', { class: 'scroll' }, h('table', { class: 'cmp' }, log.rows.map(r => h('tr', {}, h('td', {}, moment(r.at)), h('td', {}, of('journal_whats', r.what)), h('td', {}, bdi(r.tool || r.server || '')), h('td', {}, r.state ? of('states', r.state) : ''))))))),
    h('p', { class: 'sm dim' }, t('version', { version: about.version }), ' ', out('https://github.com/AbdelmonemAwad/plex-library-check', t('source')))));
}

async function leave(everyone) {
  await post('logout', { everyone });
  localStorage.removeItem('desk-session');
  session = '';
  about.signed_in = false;
  go('#/');
  show();
}
